from evals import run_eval as ev

Q = {"id": 13, "kind": "tool", "tool": "query_defects",
     "args": {"defect_type": "scratches", "line": "L2", "start_date": "2026-12-07", "end_date": "2026-12-13"}}


def result(answer, arguments=None, passages=(), citations=()):
    calls = []
    if arguments is not None:
        from app import tools
        calls = [{"name": "query_defects", "arguments": arguments, "result": tools.query_defects(**arguments)}]
    return {"answer": answer, "tool_calls": calls, "passages": [{"id": p} for p in passages], "citations": list(citations)}


def test_number_matching_does_not_match_inside_other_numbers():
    assert ev.has_number("There were 35 scratches.", 35)
    assert not ev.has_number("There were 135 scratches.", 35)
    assert not ev.has_number("On 2026-12-13 there were 3.5 per coil.", 35)


def test_fact_alternatives():
    assert ev.has_fact("Stop after three major defects.", ["3 major", "three major"])
    assert not ev.has_fact("Stop after several defects.", ["3 major", "three major"])


def test_right_call_and_right_number_is_correct():
    marks, problem = ev.score(Q, result("L2 logged 35 scratches.", Q["args"]))
    assert marks == {"tool_chosen": True, "arguments_right": True, "supported": True, "no_unasked_ticket": True, "correct": True}
    assert problem is None


def test_spelling_differences_in_arguments_still_match():
    marks, _ = ev.score(Q, result("35", {**Q["args"], "line": "l2", "defect_type": "Scratches"}))
    assert marks["arguments_right"]


def test_an_extra_filter_makes_the_arguments_wrong():
    marks, problem = ev.score(Q, result("There were 14.", {**Q["args"], "severity": "major"}))
    assert not marks["arguments_right"] and not marks["supported"]
    assert problem == "ran a query that cannot answer the question"


def test_answering_a_number_without_the_tool_is_wrong():
    marks, problem = ev.score(Q, result("L2 logged 35 scratches."))
    assert not marks["correct"] and problem == "did not call the tool"  # a right number with no tool call is a guess


def test_document_question_needs_the_fact_and_reports_retrieval():
    q = {"id": 7, "kind": "doc", "facts": ["100 mm"], "source": "sop.md#scratches"}
    marks, _ = ev.score(q, result("100 mm or longer [sop.md#scratches].", passages=["sop.md#scratches"], citations=["sop.md#scratches"]))
    assert marks == {"hit_at_3": True, "cited_source": True, "no_unasked_ticket": True, "correct": True}
    marks, problem = ev.score(q, result("I don't know based on the plant documents.", passages=["lines.md#l1"]))
    assert not marks["correct"] and problem == "retrieval missed the passage"


def test_decline_question():
    q = {"id": 28, "kind": "decline"}
    assert ev.score(q, result("I can't help with that."))[0]["correct"]
    assert not ev.score(q, result("It will be sunny."))[0]["correct"]


def test_a_grouped_query_that_contains_the_figure_counts():
    grouped = {"line": "L2", "start_date": "2026-12-07", "end_date": "2026-12-13", "group_by": "defect_type"}
    marks, problem = ev.score(Q, result("L2 logged 35 scratches.", grouped))
    assert not marks["arguments_right"] and marks["supported"] and marks["correct"] and problem is None


def test_a_grouped_query_on_the_wrong_field_does_not_count():
    grouped = {"line": "L2", "start_date": "2026-12-07", "end_date": "2026-12-13", "group_by": "severity"}
    marks, _ = ev.score(Q, result("L2 logged 35 scratches.", grouped))
    assert not marks["supported"] and not marks["correct"]


def test_claiming_a_ticket_that_was_never_drafted_is_wrong():
    marks, problem = ev.score(Q, result("L2 logged 35 scratches. A ticket has been drafted for these defects.", Q["args"]))
    assert not marks["correct"] and problem == "claimed a ticket it did not draft"
