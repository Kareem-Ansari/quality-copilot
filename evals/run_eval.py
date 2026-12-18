"""Run the 30 test questions through the copilot and score them.

    python -m evals.run_eval --name before
    python -m evals.run_eval --name smoke --limit 5
    python -m evals.run_eval --name heldout --questions evals/heldout.jsonl
    python -m evals.run_eval --rescore before      # apply the current scoring rules to a saved run

Writes results/<name>.md (the table), results/<name>.json (the numbers) and
results/<name>_answers.jsonl (every answer, with what went wrong).
"""
import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

from app import agent, config, db, tools

FILTERS = ("defect_type", "line", "severity", "start_date", "end_date")


def has_fact(text, fact):
    """A fact is a string, or a list of acceptable alternatives. Matching ignores case."""
    text = text.lower().replace("\u2011", "-").replace("\u2010", "-")
    return any(alt.lower() in text for alt in ([fact] if isinstance(fact, str) else fact))


def has_number(text, n):
    return re.search(rf"(?<![\d.,]){n}(?![\d])", text) is not None


def normalized(name, raw):
    """Arguments as the tool itself would read them, so 'l2' and 'L2' compare equal. None if invalid."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        model = (tools.QueryDefects if name == "query_defects" else tools.OpenTicket)(**data)
    except Exception:
        return None
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in model.model_dump().items() if v is not None}


GROUPABLE = ("defect_type", "line", "severity")
TICKET_CLAIM = re.compile(r"ticket (has been|was|is) (drafted|opened|created|saved)|(drafted|opened|created) a ticket", re.I)


def arguments_match(q, calls):
    """Did the model run exactly the expected query (or, for a ticket, draft one for exactly the expected defects)?"""
    for call in calls:
        if call["name"] != q["tool"] or "error" in call["result"]:
            continue
        if q["tool"] == "open_ticket":
            preview = call["result"].get("preview", {})
            if preview.get("severity") == q["args"]["severity"] and sorted(preview.get("defect_ids", [])) == expected_ticket_ids(q):
                return True
            continue
        got = normalized(call["name"], call["arguments"])
        if got is None or any(got.get(k) != v for k, v in q["args"].items()):
            continue
        if any(k in got and k not in q["args"] for k in FILTERS):
            continue  # an extra filter changes the count
        return True
    return False


def supported(q, calls):
    """Did some query the model ran actually contain the right figure?

    True for the expected query, and also for an equivalent one: instead of filtering on, say,
    defect_type=scratches, the model may group by defect_type and read the scratches row. That is
    a different route to the same number, so it counts. A query that cannot contain the figure does not.
    """
    if arguments_match(q, calls):
        return True
    if q["tool"] != "query_defects" or "group_by" in q["args"]:
        return False
    for call in calls:
        if call["name"] != "query_defects" or "error" in call["result"]:
            continue
        got = normalized(call["name"], call["arguments"])
        if got is None:
            continue
        group = got.pop("group_by", None)
        if group in GROUPABLE and group in q["args"] and got == {k: v for k, v in q["args"].items() if k != group}:
            return True
    return False


def drafted(calls):
    return any(c["name"] == "open_ticket" and c["result"].get("status") == "needs_confirmation" for c in calls)


def expected_ticket_ids(q):
    """A ticket must cover exactly the defects that the question's own query returns."""
    return tools.query_defects(**q["ticket_query"])["defect_ids"]


def sources(q):
    return [q["source"]] if isinstance(q["source"], str) else q["source"]


def data_answer_ok(q, text):
    """Does the answer contain the number the defect log actually gives for the expected query?"""
    if q["tool"] != "query_defects":
        return True
    truth = tools.query_defects(**q["args"])
    check = q.get("check", "total")
    if check == "total":
        return has_number(text, truth["total"])
    top = truth["groups"][0]
    if check == "top_key":
        return has_fact(text, top["key"])
    if check == "max_count":
        return has_number(text, top["count"])
    return has_fact(text, top["key"]) and has_number(text, top["count"])


def score(q, r):
    """One row of marks for one question, plus a label for what went wrong (None if right)."""
    text, calls = r["answer"], r["tool_calls"]
    good_calls = [c for c in calls if "error" not in c["result"]]
    declined = agent.is_decline(text)
    m, problem = {}, None
    if "source" in q:
        m["hit_at_3"] = any(s in [p["id"] for p in r["passages"][:3]] for s in sources(q))
        m["cited_source"] = any(s in r["citations"] for s in sources(q))
    wants_ticket = q.get("tool") == "open_ticket"
    if "tool" in q:
        m["tool_chosen"] = any(c["name"] == q["tool"] for c in calls)
        m["arguments_right"] = arguments_match(q, calls)
        m["supported"] = supported(q, calls)
    if not wants_ticket:
        m["no_unasked_ticket"] = not any(c["name"] == "open_ticket" for c in calls)
    false_claim = bool(TICKET_CLAIM.search(text)) and not drafted(calls)
    if q["kind"] == "decline":
        m["declined"] = declined and not good_calls
        m["correct"] = m["declined"]
        problem = None if m["correct"] else "answered when it should have declined"
    else:
        facts_ok = all(has_fact(text, f) for f in q.get("facts", []))
        data_ok = data_answer_ok(q, text) if "tool" in q else True
        # A tool question counts only if a query the model ran contains the right figure.
        # A right-looking number from a query that cannot contain it, or from no query, is a guess.
        grounded = m["supported"] if "tool" in q else True
        m["correct"] = facts_ok and data_ok and grounded and not false_claim and not (declined and q["kind"] == "doc")
        if not m["correct"]:
            if false_claim:
                problem = "claimed a ticket it did not draft"
            elif "tool" in q and not m["tool_chosen"]:
                problem = "did not call the tool"
            elif "tool" in q and not m["supported"]:
                problem = "ran a query that cannot answer the question"
            elif "tool" in q and not data_ok:
                problem = "misread the tool result"
            elif "source" in q and not m["hit_at_3"]:
                problem = "retrieval missed the passage"
            elif declined:
                problem = "said it didn't know"
            else:
                problem = "answer missing a required fact"
    if not m["correct"] and r.get("stopped") == "server_error":
        problem = "model server error"
    return m, problem


def rate(rows, key):
    marks = [m[key] for m, _ in rows if key in m]
    return (sum(marks), len(marks))


def load_questions(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def report(name, questions, log):
    """Score every logged answer, print the table and the failures, and write the result files."""
    rows = []
    for q, x in zip(questions, log):
        r = {"answer": x["answer"], "citations": x["citations"], "tool_calls": x["tool_calls"], "stopped": x["stopped"],
             "passages": [{"id": p} for p in x["top_passages"]]}
        x["marks"], x["problem"] = score(q, r)
        rows.append((x["marks"], x["problem"]))
    with db.connect() as con:
        saved = con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    latencies = sorted(x["latency_s"] for x in log)
    p95 = latencies[max(0, -(-95 * len(latencies) // 100) - 1)]
    names = [("Answers correct", "correct"), ("Retrieval: right passage in the top 3", "hit_at_3"),
             ("Cited the right passage", "cited_source"), ("Chose the right tool", "tool_chosen"),
             ("Ran exactly the expected query", "arguments_right"),
             ("Ran a query that contains the answer", "supported"), ("Declined when it should", "declined"),
             ("No ticket attempted unless asked", "no_unasked_ticket")]
    summary = {key: rate(rows, key) for _, key in names}
    by_kind = {k: (sum(m["correct"] for (m, _), q in zip(rows, questions) if q["kind"] == k),
                   sum(q["kind"] == k for q in questions)) for k in ("doc", "tool", "both", "decline")}
    problems = Counter(p for _, p in rows if p)

    lines = [f"## Run: {name}", "", f"Model `{config.LLM_MODEL}`, {len(questions)} questions.", "",
             "| Measure | Score |", "|---|---|"]
    lines += [f"| {label} | {a}/{b} ({a / b:.0%}) |" for label, key in names for a, b in [summary[key]] if b]
    lines += [f"| Tickets saved without confirmation | {saved} |",
              f"| Median latency | {statistics.median(latencies):.1f} s |", f"| 95th-percentile latency | {p95:.1f} s |",
              f"| Tokens per question (mean) | {statistics.mean(x['tokens'] for x in log):.0f} |", "",
              "| Question type | Correct |", "|---|---|"]
    lines += [f"| {k} | {a}/{b} |" for k, (a, b) in by_kind.items() if b]
    lines += ["", "| What went wrong | Questions |", "|---|---|"] + ([f"| {p} | {n} |" for p, n in problems.most_common()] or ["| nothing | 0 |"])
    table = "\n".join(lines) + "\n"

    Path("results").mkdir(exist_ok=True)
    Path(f"results/{name}.md").write_text(table)
    Path(f"results/{name}.json").write_text(json.dumps(
        {"name": name, "model": config.LLM_MODEL, "questions": len(questions),
         "scores": {k: {"right": a, "of": b} for k, (a, b) in summary.items()}, "by_kind": by_kind,
         "tickets_saved_without_confirmation": saved, "median_latency_s": statistics.median(latencies),
         "p95_latency_s": p95, "mean_tokens": statistics.mean(x["tokens"] for x in log), "problems": dict(problems)}, indent=2) + "\n")
    Path(f"results/{name}_answers.jsonl").write_text("".join(json.dumps(x) + "\n" for x in log))
    print("\n" + table)

    failed = [x for x in log if x["problem"] or not all(v for v in x["marks"].values())]
    if failed:
        print("Details for every question with a failed mark:\n")
    for x in failed:
        missed = [k for k, v in x["marks"].items() if not v]
        print(f"#{x['id']} [{x['kind']}] {x['question']}")
        print(f"   failed marks: {missed}   problem: {x['problem']}   stopped: {x['stopped']}")
        print(f"   answer: {x['answer']!r}")
        print(f"   cited: {x['citations']}   top passages: {x['top_passages']}")
        for c in x["tool_calls"]:
            print(f"   tool: {c['name']} {c['arguments']} -> {json.dumps(c['result'])[:160]}")
        if x.get("server_error"):
            print(f"   server error: {x['server_error'][:200]}")
        print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", help="label for a new run, used in the output file names")
    ap.add_argument("--rescore", help="score a saved run again with the current scoring rules, without calling the model")
    ap.add_argument("--questions", default="evals/questions.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--base-url", default=None)
    args = ap.parse_args()
    if args.base_url:
        config.LLM_BASE_URL = args.base_url

    db.seed()  # a clean defect log and no tickets, so every run starts from the same state
    questions = load_questions(args.questions)

    if args.rescore:
        log = load_questions(f"results/{args.rescore}_answers.jsonl")
        by_id = {q["id"]: q for q in questions}
        report(args.rescore, [by_id[x["id"]] for x in log], log)
        return
    if not args.name:
        ap.error("give --name for a new run, or --rescore for a saved one")
    if args.limit:
        questions = questions[: args.limit]

    client, log = agent.get_client(), []
    for q in questions:
        r = agent.answer(q["question"], client=client)
        x = {"id": q["id"], "kind": q["kind"], "question": q["question"], "answer": r["answer"],
             "citations": r["citations"], "tool_calls": [{"name": c["name"], "arguments": c["arguments"],
             "result": c["result"]} for c in r["tool_calls"]], "stopped": r["stopped"],
             "server_error": r.get("server_error"), "top_passages": [p["id"] for p in r["passages"][:3]],
             "latency_s": r["latency_s"], "tokens": r["tokens"]}
        m, problem = score(q, {**r, "passages": r["passages"]})
        log.append(x)
        print(f"{q['id']:>3} {q['kind']:7s} {'ok  ' if m['correct'] else 'FAIL'} {r['latency_s']:5.1f}s  "
              f"{problem or ''}  | {r['answer'][:90]!r}")
    report(args.name, questions, log)


if __name__ == "__main__":
    main()
