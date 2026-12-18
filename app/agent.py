"""The copilot: retrieve passages, let the model call tools (at most 5 steps), and return a cited answer.

    python -m app.agent "How long must a scratch be to count as major?"
"""
import json
import re
import sys
import time

from app import config, retrieve, tools

MAX_STEPS = 5
MAX_TOKENS = 700  # per model reply
MAX_TICKET_DEFECTS = 50
DONT_KNOW = "I don't know based on the plant documents."
OUT_OF_SCOPE = "I can't help with that. I only answer questions about plant quality procedures and the defect log."
DECLINE_MARKERS = ("i don't know", "i do not know", "i can't help", "i cannot help")
CITATION = re.compile(r"\[([a-z0-9_]+\.md#[a-z0-9\-]+)\]")
TOOL_AS_TEXT = re.compile(r"(query_defects|open_ticket)\W{0,6}\{")

SYSTEM = """You are a quality copilot for engineers at a steel strip mill. Today is {today}.

You have two sources.
1. Plant documents. Passages come with each question, each with an id in square brackets.
2. The defect log, through the query_defects tool. It covers lines L1, L2 and L3.

Answering from documents (procedures, severity rules, notifications, lines, shifts):
- Answer in your own words in one to three sentences. Do not copy a passage or its heading.
- After each fact, put the id of the passage it came from in square brackets, like [sop.md#scratches]. Use only ids that appear in the passages.
- If the passages do not contain the answer, reply exactly: {dont_know}

Answering from the defect log (counts and numbers):
- Call query_defects. Never guess a number, a line or a date.
- minor, major and critical are severities: put them in "severity", never in "defect_type".
- If the question names a defect type, set "defect_type". If it names a line, set "line". Leave out every filter the question does not mention.
- For a plain "how many" question, do not use "group_by".
- Use "group_by" only for a breakdown ("by line", "by type", "daily", "for each") or a "which had the most" question, and make one call. Never make one call per type, line or day. The result's "largest" entry is the group with the most.
- For a single day, start_date and end_date are both that day.
- A number from the log needs no passage id.

Tickets (only when the engineer asks for one):
- Call query_defects for exactly the defects the ticket should cover, then call open_ticket with a title and a severity. The ticket covers the defects from that query.
- open_ticket only makes a draft. Say that it needs the engineer's confirmation before it is saved.

If the question is not about plant quality, reply exactly: {out_of_scope}"""

# One worked example per kind of answer, in the real message format, so the model
# sees an actual tool call instead of a description of one.
EXAMPLE = [
    {"role": "user", "content": "Passages:\n\n[sop.md#patches]\nSurface inspection procedure: Patches\nPatches are minor by default. "
                                "They become major when there are more than 5 patches per metre of strip.\n\n"
                                "Question: When do patches become major?"},
    {"role": "assistant", "content": "Patches become major when there are more than 5 of them per metre of strip [sop.md#patches]."},
    {"role": "user", "content": "Passages:\n\n[lines.md#l3]\nLines and shifts: L3\nL3 is the finishing line.\n\n"
                                "Question: How many major defects did L3 log on November 5, 2026?"},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "call_example", "type": "function", "function": {
        "name": "query_defects",
        "arguments": '{"severity": "major", "line": "L3", "start_date": "2026-11-05", "end_date": "2026-11-05"}'}}]},
    {"role": "tool", "tool_call_id": "call_example",
     "content": '{"total": 2, "filters": {"severity": "major", "line": "L3", "start_date": "2026-11-05", "end_date": "2026-11-05"}, "defect_ids": [61, 64]}'},
    {"role": "assistant", "content": "L3 logged 2 major defects on November 5, 2026."},
]


def get_client():
    from openai import OpenAI

    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=120)


def is_decline(text):
    return any(marker in text.lower().replace("\u2019", "'") for marker in DECLINE_MARKERS)


STOP = set("the a an of to in on is are was were be been it and or for with by at as that this from than then when which who "
           "what how many much must has have had not no any all per its their there about can will would should does do "
           "january february march april may june july august september october november december".split())


def content_words(text):
    """Lowercased words that carry meaning: no filler words, no month names, no years, plural s removed."""
    words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    return [w.rstrip("s") if len(w) > 3 else w for w in words if w not in STOP and len(w) > 1 and not re.fullmatch(r"20\d\d", w)]


def attribute(text, chunks):
    """Give each uncited sentence the id of the passage that supports it, if one does.

    A passage supports a sentence when at least 60% of the sentence's content words, and at
    least three of them, appear in it. This is checked in code instead of asking the model
    to name its source, because the model's own second answer was often worse than its first.
    """
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        sentence = sentence.strip()
        if sentence and not CITATION.search(sentence):
            words, best = content_words(sentence), (0.0, None)
            for c in chunks:
                passage = set(content_words(c["text"]))
                hits = sum(w in passage for w in words)
                if hits >= 3 and hits / len(words) >= 0.6 and hits / len(words) > best[0]:
                    best = (hits / len(words), c["id"])
            if best[1]:
                sentence = f"{sentence} [{best[1]}]"
        if sentence:
            out.append(sentence)
    return " ".join(out)


def valid_json_object(raw):
    try:
        return isinstance(json.loads(raw), dict)
    except (json.JSONDecodeError, TypeError):
        return False


def draft_ticket(raw_arguments, last_query):
    """Run open_ticket for the model. The defect ids come from the last query, never from the model."""
    if not valid_json_object(raw_arguments):
        return {"error": "Arguments were not valid JSON. Give a title and a severity."}
    if last_query is None:
        return {"error": "Call query_defects first, for exactly the defects the ticket should cover."}
    ids = tools.matching_ids(last_query)
    if not ids:
        return {"error": "The last query matched no defects, so there is nothing to put in a ticket."}
    if len(ids) > MAX_TICKET_DEFECTS:
        return {"error": f"The last query matched {len(ids)} defects; a ticket covers at most {MAX_TICKET_DEFECTS}. "
                         "Narrow the query first."}
    arguments = json.loads(raw_arguments)
    return tools.open_ticket(title=arguments.get("title", ""), severity=arguments.get("severity", ""), defect_ids=ids)


def answer(question, client=None, index=None):
    """Answer one question. Returns the text, the citations, every tool call made, and timings."""
    client = client or get_client()
    start = time.perf_counter()
    chunks = (index or retrieve.get_index()).search(question, k=4)
    known = {c["id"] for c in chunks}
    passages = "\n\n".join(f"[{c['id']}]\n{c['text']}" for c in chunks)
    messages = [
        {"role": "system", "content": SYSTEM.format(today=config.TODAY, dont_know=DONT_KNOW, out_of_scope=OUT_OF_SCOPE)},
        *EXAMPLE,
        {"role": "user", "content": f"Passages:\n\n{passages}\n\nQuestion: {question}"},
    ]
    calls, tokens_used, errors, text, stopped, server_error = [], 0, 0, "", None, None
    last_query, nudged = None, False
    # Least privilege: the tool that drafts a ticket is offered only when the question asks for a ticket
    offered = [t for t in tools.TOOL_SCHEMAS if t["function"]["name"] != "open_ticket" or "ticket" in question.lower()]
    offered_names = {t["function"]["name"] for t in offered}

    def ask(with_tools=True):
        """One request to the model. Returns None if the model server fails, so one bad reply can't crash the caller."""
        nonlocal tokens_used, server_error
        kwargs = {"tools": offered, "parallel_tool_calls": False} if with_tools else {}
        try:
            response = client.chat.completions.create(model=config.LLM_MODEL, messages=messages,
                                                      temperature=0, max_tokens=MAX_TOKENS, **kwargs)
        except Exception as err:  # for example a 500 when the server can't parse the model's tool call
            server_error = f"{type(err).__name__}: {err}"[:300]
            return None
        if getattr(response, "usage", None):
            tokens_used += response.usage.total_tokens or 0
        return response.choices[0].message

    def cited_in(reply):
        return [c for c in dict.fromkeys(CITATION.findall(reply)) if c in known]

    for _ in range(MAX_STEPS):
        message = ask()
        if message is None:
            stopped = "server_error"
            text = "The model server returned an error, so I couldn't answer that."
            break
        if not message.tool_calls:
            text = (message.content or "").strip()
            if TOOL_AS_TEXT.search(text) and not nudged:
                # The model wrote a tool call out as text. Nothing ran, so say so once and let it try again.
                nudged = True
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content": "That tool call was written as text, so it did not run. "
                                                         "Call the tool through the tool interface."}]
                continue
            break
        # Send the calls back to the model. Arguments that aren't valid JSON are replaced with {},
        # because the server can't render a broken call; the tool result still explains the error.
        messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [
            {"id": tc.id, "type": "function", "function": {
                "name": tc.function.name,
                "arguments": tc.function.arguments if valid_json_object(tc.function.arguments) else "{}"}}
            for tc in message.tool_calls]})
        for tc in message.tool_calls:
            name, raw = tc.function.name, tc.function.arguments
            if name not in offered_names:
                result = {"error": f"The tool {name!r} is not available for this question."}
            elif name == "open_ticket":
                result = draft_ticket(raw, last_query)
            else:
                result = tools.run_tool(name, raw)
                if "error" not in result:
                    last_query = result["filters"]
            calls.append({"name": name, "arguments": raw, "result": result})
            errors += "error" in result
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})
        if errors >= 2:  # the first error was sent back for one retry; a second one ends the attempt
            stopped = "tool_errors"
            text = "I couldn't complete that: the request to the defect log failed twice."
            break
    else:
        stopped = "step_limit"
        text = "I couldn't finish that within the step limit."

    used_data = any("error" not in c["result"] for c in calls)
    if not stopped and not is_decline(text):
        text = attribute(text, chunks)   # cite any sentence a passage supports but the model left uncited
    # Drop any bracketed id that is not one of the passages given, so a made-up source never reaches the user
    text = re.sub(r"[ \t]{2,}", " ", CITATION.sub(lambda m: m.group(0) if m.group(1) in known else "", text)).strip()
    cited = cited_in(text)
    if not stopped and not cited and not used_data and not is_decline(text):
        text, stopped = DONT_KNOW, "no_source"   # a claim with neither a source nor data behind it is not allowed out

    drafts = [c["result"] for c in calls if c["name"] == "open_ticket" and c["result"].get("status") == "needs_confirmation"]
    return {
        "question": question, "answer": text, "citations": cited,
        "passages": [{"id": c["id"], "text": c["text"]} for c in chunks],
        "tool_calls": calls, "ticket_draft": drafts[-1] if drafts else None, "stopped": stopped,
        "server_error": server_error,
        "latency_s": round(time.perf_counter() - start, 2), "tokens": tokens_used,
    }


if __name__ == "__main__":
    result = answer(" ".join(sys.argv[1:]) or "How long must a scratch be to count as major?")
    print("\nAnswer:   ", result["answer"])
    print("Citations:", result["citations"])
    for call in result["tool_calls"]:
        print("Tool:     ", call["name"], call["arguments"], "->", json.dumps(call["result"])[:200])
    print(f"Time:      {result['latency_s']} s, {result['tokens']} tokens")
