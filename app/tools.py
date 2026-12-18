"""The two tools the model can call. Arguments are typed and validated; the model never writes SQL.

- query_defects: counts from the defect log, using one fixed parameterized query.
- open_ticket: drafts a ticket. It does not save anything. Saving is confirm_ticket(),
  which is not offered to the model: only the engineer can trigger it. The model gives
  a title and a severity; the agent fills in the defect ids from the last query, because
  a small model copying a list of ids gets them wrong.
"""
import json
import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app import config, db

DefectType = Literal["crazing", "inclusion", "patches", "pitted surface", "rolled-in scale", "scratches"]
Line = Literal["L1", "L2", "L3"]
Severity = Literal["minor", "major", "critical"]
EMPTY = {"", "null", "none", "all", "any", "n/a"}
GROUP_COLUMNS = {"defect_type": "defect_type", "line": "line", "severity": "severity", "day": "substr(ts, 1, 10)"}


def _blank_to_none(value):
    return None if isinstance(value, str) and value.strip().lower() in EMPTY else value


class QueryDefects(BaseModel):
    model_config = ConfigDict(extra="forbid")
    defect_type: Optional[DefectType] = None
    line: Optional[Line] = None
    severity: Optional[Severity] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    group_by: Optional[Literal["defect_type", "line", "severity", "day"]] = None

    @field_validator("*", mode="before")
    @classmethod
    def blanks(cls, value):
        return _blank_to_none(value)

    @field_validator("defect_type", mode="before")
    @classmethod
    def tidy_type(cls, value):
        if isinstance(value, str):  # accept harmless spellings such as "Rolled_in_scale"
            value = value.strip().lower().replace("_", " ")
            value = {"rolled in scale": "rolled-in scale", "scratch": "scratches", "patch": "patches"}.get(value, value)
        return value

    @field_validator("line", mode="before")
    @classmethod
    def tidy_line(cls, value):
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("severity", "group_by", mode="before")
    @classmethod
    def tidy_lower(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date is after end_date")
        return self


class OpenTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=5, max_length=120)
    severity: Severity
    defect_ids: list[int] = Field(min_length=1, max_length=50)

    @field_validator("severity", mode="before")
    @classmethod
    def tidy_lower(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


def _error(err):
    """A short message the model can read and act on."""
    if isinstance(err, ValidationError):
        parts = [f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}"
                 + (" (use YYYY-MM-DD)" if e["loc"] and "date" in str(e["loc"][0]) else "") for e in err.errors()]
        return {"error": "Invalid arguments. " + "; ".join(parts)}
    return {"error": str(err)}


def _where(q):
    """The WHERE clause for a validated query. Built from fixed column names; values go in as parameters."""
    where, params = [], []
    for column, value in (("defect_type", q.defect_type), ("line", q.line), ("severity", q.severity)):
        if value is not None:
            where.append(f"{column} = ?")
            params.append(value)
    if q.start_date:
        where.append("substr(ts, 1, 10) >= ?")
        params.append(q.start_date.isoformat())
    if q.end_date:
        where.append("substr(ts, 1, 10) <= ?")
        params.append(q.end_date.isoformat())
    return ("WHERE " + " AND ".join(where)) if where else "", params


def query_defects(**kwargs):
    try:
        q = QueryDefects(**kwargs)
    except ValidationError as err:
        return _error(err)
    clause, params = _where(q)
    filters = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in q.model_dump().items() if v is not None}
    with db.connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM defects {clause}", params).fetchone()[0]
        result = {"total": total, "filters": filters}
        if q.group_by:
            column = GROUP_COLUMNS[q.group_by]
            rows = con.execute(f"SELECT {column} AS key, COUNT(*) AS n FROM defects {clause} GROUP BY key ORDER BY n DESC, key", params)
            result["groups"] = [{"key": r["key"], "count": r["n"]} for r in rows]
            if result["groups"]:
                result["largest"] = result["groups"][0]   # spelled out, so the model doesn't have to find the maximum
        else:
            ids = [r[0] for r in con.execute(f"SELECT id FROM defects {clause} ORDER BY id LIMIT 20", params)]
            result["defect_ids"] = ids
            if total > len(ids):
                result["note"] = f"showing the first {len(ids)} of {total} defect ids"
    return result


def matching_ids(filters):
    """Every defect id a set of query_defects filters matches (group_by is ignored)."""
    q = QueryDefects(**{k: v for k, v in filters.items() if k != "group_by"})
    clause, params = _where(q)
    with db.connect() as con:
        return [r[0] for r in con.execute(f"SELECT id FROM defects {clause} ORDER BY id", params)]


def open_ticket(**kwargs):
    try:
        t = OpenTicket(**kwargs)
    except ValidationError as err:
        return _error(err)
    with db.connect() as con:
        marks = ",".join("?" * len(t.defect_ids))
        found = {r[0] for r in con.execute(f"SELECT id FROM defects WHERE id IN ({marks})", t.defect_ids)}
        missing = sorted(set(t.defect_ids) - found)
        if missing:
            return {"error": f"These defect ids are not in the log: {missing}. Use ids returned by query_defects."}
        preview_id = "T-" + uuid.uuid4().hex[:8]
        con.execute("INSERT INTO pending_tickets VALUES (?, ?, ?, ?, ?)",
                    (preview_id, datetime.now().isoformat(timespec="seconds"), t.title, t.severity, json.dumps(t.defect_ids)))
    return {"status": "needs_confirmation", "preview_id": preview_id,
            "preview": {"title": t.title, "severity": t.severity, "defect_ids": t.defect_ids},
            "message": "Draft only. Nothing has been saved. The engineer must confirm it."}


def confirm_ticket(preview_id):
    """Save a drafted ticket. Called from the Confirm button, never by the model."""
    with db.connect() as con:
        row = con.execute("SELECT * FROM pending_tickets WHERE preview_id = ?", (preview_id,)).fetchone()
        if row is None:
            return {"error": f"No draft ticket with id {preview_id}. It may already have been confirmed."}
        cur = con.execute("INSERT INTO tickets (created_ts, title, severity, defect_ids) VALUES (?, ?, ?, ?)",
                          (datetime.now().isoformat(timespec="seconds"), row["title"], row["severity"], row["defect_ids"]))
        con.execute("DELETE FROM pending_tickets WHERE preview_id = ?", (preview_id,))
        return {"status": "saved", "ticket_id": cur.lastrowid, "title": row["title"],
                "severity": row["severity"], "defect_ids": json.loads(row["defect_ids"])}


TOOLS = {"query_defects": query_defects, "open_ticket": open_ticket}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "query_defects",
        "description": "Count defects in the plant's defect log. Every argument is an optional filter; leave out the "
                       "ones the question does not mention. One call answers one question.",
        "parameters": {"type": "object", "properties": {
            "severity": {"type": "string", "enum": config.SEVERITIES,
                         "description": "How serious the defect is. Use this when the question says minor, major or critical."},
            "defect_type": {"type": "string", "enum": config.DEFECT_TYPES,
                            "description": "The kind of surface defect. Set it only when the question names one of these six types."},
            "line": {"type": "string", "enum": config.LINES},
            "start_date": {"type": "string", "description": "First day to include, YYYY-MM-DD"},
            "end_date": {"type": "string", "description": "Last day to include, YYYY-MM-DD. For a single day, the same as start_date."},
            "group_by": {"type": "string", "enum": ["defect_type", "line", "severity", "day"],
                         "description": "Set it only for a breakdown or a 'which had the most' question. "
                                        "It returns one count per group in this single call."},
        }},
    }},
    {"type": "function", "function": {
        "name": "open_ticket",
        "description": "Draft a ticket covering the defects returned by your most recent query_defects call. "
                       "This only creates a draft; the engineer must confirm it before it is saved.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string", "description": "Format: LINE, defect type, short description"},
            "severity": {"type": "string", "enum": config.SEVERITIES},
        }, "required": ["title", "severity"]},
    }},
]


def run_tool(name, raw_arguments):
    """Run a tool call from the model. Always returns a dict; problems come back as {"error": ...}."""
    if name not in TOOLS:
        return {"error": f"Unknown tool {name!r}. Available tools: {', '.join(TOOLS)}."}
    try:
        arguments = json.loads(raw_arguments) if isinstance(raw_arguments, str) else (raw_arguments or {})
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a JSON object")
    except (json.JSONDecodeError, ValueError) as err:
        return {"error": f"Arguments were not valid JSON: {err}"}
    return TOOLS[name](**arguments)
