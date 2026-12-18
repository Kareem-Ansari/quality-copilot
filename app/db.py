"""The plant database: a synthetic defect log plus tickets.

    python -m app.db        # (re)create plant.db with the seeded defect log
"""
import random
import sqlite3
from datetime import date, datetime, time, timedelta

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS defects (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL,      -- local time, ISO 8601
    line        TEXT NOT NULL,
    coil_id     TEXT NOT NULL,
    defect_type TEXT NOT NULL,
    severity    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ts  TEXT NOT NULL,
    title       TEXT NOT NULL,
    severity    TEXT NOT NULL,
    defect_ids  TEXT NOT NULL       -- JSON list of defect ids
);
CREATE TABLE IF NOT EXISTS pending_tickets (
    preview_id  TEXT PRIMARY KEY,   -- a drafted ticket waiting for the engineer's yes
    created_ts  TEXT NOT NULL,
    title       TEXT NOT NULL,
    severity    TEXT NOT NULL,
    defect_ids  TEXT NOT NULL
);
"""

# How often each defect type shows up on each line, and how severe it tends to be
TYPE_WEIGHTS = {
    "L1": [2, 3, 4, 3, 5, 3],
    "L2": [3, 4, 3, 2, 2, 4],
    "L3": [1, 2, 5, 2, 1, 6],
}
SEVERITY_WEIGHTS = {  # minor, major, critical
    "crazing": [8, 2, 0], "inclusion": [0, 8, 2], "patches": [8, 2, 0],
    "pitted surface": [0, 8, 2], "rolled-in scale": [0, 8, 2], "scratches": [6, 4, 0],
}


def connect(path=None):
    con = sqlite3.connect(path or config.DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init(path=None):
    with connect(path) as con:
        con.executescript(SCHEMA)


def seed(path=None, seed_value=0):
    """Fill the defect log with a fixed, reproducible set of rows for 1 Nov to 14 Dec 2026."""
    rng = random.Random(seed_value)
    rows, day = [], date(2026, 11, 1)
    while day <= date(2026, 12, 14):
        for line in config.LINES:
            picks = [(rng.choices(config.DEFECT_TYPES, TYPE_WEIGHTS[line])[0], None) for _ in range(rng.randint(3, 7))]
            if line == "L2" and date(2026, 12, 7) <= day <= date(2026, 12, 13):
                picks += [("scratches", None)] * rng.randint(3, 5)   # a planted week of roll damage on L2
            if line == "L2" and day == date(2026, 12, 10):
                picks += [("inclusion", "critical")] * 3             # a planted bad day
            for defect_type, forced in picks:
                severity = forced or rng.choices(config.SEVERITIES, SEVERITY_WEIGHTS[defect_type])[0]
                ts = datetime.combine(day, time(rng.randint(6, 21), rng.randint(0, 59)))
                coil = f"{line}-{day:%m%d}-{rng.randint(1, 40):02d}"
                rows.append((ts.isoformat(timespec="minutes"), line, coil, defect_type, severity))
        day += timedelta(days=1)
    rows.sort()
    with connect(path) as con:
        con.executescript("DROP TABLE IF EXISTS defects; DROP TABLE IF EXISTS tickets; DROP TABLE IF EXISTS pending_tickets;")
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO defects (ts, line, coil_id, defect_type, severity) VALUES (?, ?, ?, ?, ?)", rows)
    return len(rows)


if __name__ == "__main__":
    print(f"Seeded {seed()} defects into {config.DB_PATH}")
