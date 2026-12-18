from app import agent, db
from tests.conftest import FakeClient, call, say

Q_ARGS = {"defect_type": "scratches", "line": "L2", "start_date": "2026-12-07", "end_date": "2026-12-13"}


def tickets():
    with db.connect() as con:
        return con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]


def test_document_answer_keeps_its_citation(index):
    client = FakeClient(say("A scratch of 100 mm or longer is major [sop.md#scratches]."))
    r = agent.answer("How long must a scratch be to count as major?", client=client, index=index)
    assert r["citations"] == ["sop.md#scratches"] and r["tool_calls"] == []
    assert "sop.md#scratches" in client.requests[0]["messages"][-1]["content"]  # the passage was given to the model


def test_tool_call_is_run_and_its_result_goes_back_to_the_model(index):
    client = FakeClient(call("query_defects", Q_ARGS), say("L2 logged 35 scratches."))
    r = agent.answer("How many scratches on L2 that week?", client=client, index=index)
    assert r["tool_calls"][0]["result"]["total"] == 35
    assert client.requests[1]["messages"][-1]["role"] == "tool"
    assert r["answer"] == "L2 logged 35 scratches." and r["stopped"] is None


def test_a_bad_tool_call_gets_one_retry(index):
    client = FakeClient(call("query_defects", {"defect_type": "rust"}), call("query_defects", Q_ARGS), say("35."))
    r = agent.answer("How many?", client=client, index=index)
    assert "error" in r["tool_calls"][0]["result"] and r["tool_calls"][1]["result"]["total"] == 35
    assert r["stopped"] is None


def test_two_bad_tool_calls_stop_the_attempt(index):
    client = FakeClient(call("query_defects", {"defect_type": "rust"}), call("query_defects", "{broken"), say("never used"))
    r = agent.answer("How many?", client=client, index=index)
    assert r["stopped"] == "tool_errors" and len(client.requests) == 2


def test_the_loop_stops_at_the_step_limit(index):
    client = FakeClient(*[call("query_defects", Q_ARGS)] * 10)
    r = agent.answer("How many?", client=client, index=index)
    assert r["stopped"] == "step_limit" and len(client.requests) == agent.MAX_STEPS


def test_an_uncited_sentence_is_given_the_passage_that_supports_it(index):
    client = FakeClient(say("A scratch of 100 mm or longer is major."))
    r = agent.answer("How long must a scratch be to count as major?", client=client, index=index)
    assert r["answer"] == "A scratch of 100 mm or longer is major. [sop.md#scratches]"
    assert r["citations"] == ["sop.md#scratches"] and len(client.requests) == 1   # checked in code, no second model call


def test_an_unsourced_claim_never_gets_out(index):
    client = FakeClient(say("The yield strength is 355 MPa."))
    r = agent.answer("What is the yield strength of S355?", client=client, index=index)
    assert r["answer"] == agent.DONT_KNOW and r["stopped"] == "no_source"


def test_a_made_up_citation_does_not_count(index):
    client = FakeClient(say("It is 355 MPa [sop.md#made-up-section]."))
    r = agent.answer("What is the yield strength of S355?", client=client, index=index)
    assert r["citations"] == [] and r["answer"] == agent.DONT_KNOW


def test_a_made_up_id_is_removed_from_an_otherwise_sourced_answer(index):
    client = FakeClient(say("[severity.md#inclusion] A scratch of 100 mm or longer is major [sop.md#scratches]."))
    r = agent.answer("How long must a scratch be to count as major?", client=client, index=index)
    assert "severity.md" not in r["answer"] and r["citations"] == ["sop.md#scratches"]


def test_a_mixed_answer_gets_a_source_for_the_document_part_only(index):
    client = FakeClient(call("query_defects", Q_ARGS),
                        say("L2 logged 35 scratches from December 7 to December 13, 2026. A scratch must be 100 mm or longer to count as major."))
    r = agent.answer("How many scratches did L2 log from December 7 to December 13, 2026, and how long must a scratch be to count as major?",
                     client=client, index=index)
    assert r["answer"].startswith("L2 logged 35 scratches from December 7 to December 13, 2026. A scratch")
    assert r["answer"].endswith("[sop.md#scratches]") and r["answer"].count("[") == 1


def test_declining_needs_no_citation(index):
    client = FakeClient(say(agent.OUT_OF_SCOPE))
    r = agent.answer("What is the weather tomorrow?", client=client, index=index)
    assert r["answer"] == agent.OUT_OF_SCOPE and len(client.requests) == 1


CRITICAL_L2 = {"severity": "critical", "line": "L2", "start_date": "2026-12-10", "end_date": "2026-12-10"}
TICKET = {"title": "L2, inclusion, three critical on Dec 10", "severity": "critical"}
ASK_TICKET = "Open a ticket for the critical defects on L2 on December 10."


def test_a_ticket_request_ends_as_a_draft_and_writes_nothing(index):
    client = FakeClient(call("query_defects", CRITICAL_L2), call("open_ticket", TICKET),
                        say("I drafted the ticket. It needs your confirmation before it is saved."))
    r = agent.answer(ASK_TICKET, client=client, index=index)
    assert r["ticket_draft"]["status"] == "needs_confirmation"
    assert tickets() == 0


def test_the_ticket_covers_exactly_the_defects_of_the_last_query(index):
    client = FakeClient(call("query_defects", CRITICAL_L2), call("open_ticket", {**TICKET, "defect_ids": [1, 2, 3]}), say("Drafted; please confirm."))
    r = agent.answer(ASK_TICKET, client=client, index=index)
    assert r["ticket_draft"]["preview"]["defect_ids"] == [584, 585, 586]   # ids the model sends are ignored


def test_a_ticket_needs_a_query_first(index):
    client = FakeClient(call("open_ticket", TICKET), say("I could not draft the ticket."))
    r = agent.answer(ASK_TICKET, client=client, index=index)
    assert "query_defects first" in r["tool_calls"][0]["result"]["error"] and r["ticket_draft"] is None


def test_a_ticket_cannot_cover_a_huge_set_of_defects(index):
    client = FakeClient(call("query_defects", {"line": "L2"}), call("open_ticket", TICKET), say("That is too many defects for one ticket."))
    r = agent.answer("Open a ticket for everything on L2.", client=client, index=index)
    assert "at most 50" in r["tool_calls"][1]["result"]["error"] and r["ticket_draft"] is None


def test_the_ticket_tool_is_offered_only_when_a_ticket_is_asked_for(index):
    client = FakeClient(say(agent.OUT_OF_SCOPE), say(agent.OUT_OF_SCOPE))
    agent.answer("How many scratches on L2?", client=client, index=index)
    agent.answer(ASK_TICKET, client=client, index=index)
    offered = [[t["function"]["name"] for t in r["tools"]] for r in client.requests]
    assert offered == [["query_defects"], ["query_defects", "open_ticket"]]


def test_a_ticket_call_on_an_ordinary_question_is_refused(index):
    client = FakeClient(call("query_defects", CRITICAL_L2), call("open_ticket", TICKET), say("There were 3."))
    r = agent.answer("How many critical defects on L2 on December 10?", client=client, index=index)
    assert "not available" in r["tool_calls"][1]["result"]["error"] and r["ticket_draft"] is None
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM pending_tickets").fetchone()[0] == 0


def test_the_model_is_never_offered_a_way_to_confirm(index):
    client = FakeClient(say(agent.OUT_OF_SCOPE))
    agent.answer(ASK_TICKET, client=client, index=index)
    schema = str(client.requests[0]["tools"])
    assert "confirm_ticket" not in schema and "defect_ids" not in schema


def test_only_one_tool_call_per_reply_is_requested(index):
    client = FakeClient(say(agent.OUT_OF_SCOPE))
    agent.answer("hello", client=client, index=index)
    assert client.requests[0]["parallel_tool_calls"] is False


def test_a_tool_call_written_as_text_gets_one_nudge(index):
    as_text = '[query_defects\n{"defect_type": "scratches", "line": "L2"}]'
    client = FakeClient(say(as_text), call("query_defects", Q_ARGS), say("L2 logged 35 scratches."))
    r = agent.answer("How many scratches on L2 that week?", client=client, index=index)
    assert r["tool_calls"][0]["result"]["total"] == 35 and r["answer"] == "L2 logged 35 scratches."
    assert "did not run" in client.requests[1]["messages"][-1]["content"]


def test_a_cut_off_tool_call_is_sent_back_as_an_empty_call(index):
    client = FakeClient(call("query_defects", '{"defect_type": "scratches", "line": "L2", "start_date'),
                        call("query_defects", Q_ARGS), say("35."))
    r = agent.answer("How many?", client=client, index=index)
    echoed = client.requests[1]["messages"][-2]["tool_calls"][0]["function"]["arguments"]
    assert echoed == "{}" and "JSON" in r["tool_calls"][0]["result"]["error"]
    assert r["tool_calls"][1]["result"]["total"] == 35


def test_a_model_server_error_is_reported_instead_of_crashing(index):
    class Broken:
        def __init__(self):
            from types import SimpleNamespace
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            raise RuntimeError("Error code: 500 - Failed to parse tool call arguments as JSON")

    r = agent.answer("Break down the defects on L3 by defect type.", client=Broken(), index=index)
    assert r["stopped"] == "server_error" and "500" in r["server_error"]
    assert "couldn't answer" in r["answer"] and tickets() == 0
