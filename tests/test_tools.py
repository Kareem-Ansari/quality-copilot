from app import db, tools


def tickets():
    with db.connect() as con:
        return con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]


def test_seed_is_reproducible():
    first = tools.query_defects()["total"]
    db.seed()
    assert tools.query_defects()["total"] == first == 661


def test_query_counts_match_the_log():
    result = tools.query_defects(severity="critical", line="L2", start_date="2026-12-10", end_date="2026-12-10")
    with db.connect() as con:
        truth = con.execute("SELECT COUNT(*) FROM defects WHERE severity='critical' AND line='L2' AND ts LIKE '2026-12-10%'").fetchone()[0]
    assert result["total"] == truth == len(result["defect_ids"])


def test_group_by_adds_up_to_the_total():
    result = tools.query_defects(line="L3", start_date="2026-12-01", end_date="2026-12-14", group_by="defect_type")
    assert sum(g["count"] for g in result["groups"]) == result["total"]


def test_harmless_spellings_are_accepted():
    a = tools.query_defects(defect_type="Rolled_in_scale", line="l1", severity="")
    b = tools.query_defects(defect_type="rolled-in scale", line="L1")
    assert a["total"] == b["total"] > 0


def test_unknown_defect_type_returns_a_readable_error():
    assert "defect_type" in tools.query_defects(defect_type="rust")["error"]


def test_bad_date_returns_a_readable_error():
    assert "YYYY-MM-DD" in tools.query_defects(start_date="Dec 7")["error"]


def test_dates_in_the_wrong_order_are_rejected():
    assert "after" in tools.query_defects(start_date="2026-12-10", end_date="2026-12-01")["error"]


def test_the_model_cannot_pass_sql():
    assert "error" in tools.query_defects(sql="DROP TABLE defects")
    assert "error" in tools.query_defects(defect_type="scratches'; DROP TABLE defects;--")
    assert tools.query_defects()["total"] == 661


def test_open_ticket_only_drafts():
    draft = tools.open_ticket(title="L2, inclusion, three critical", severity="critical", defect_ids=[1, 2])
    assert draft["status"] == "needs_confirmation"
    assert tickets() == 0


def test_confirm_saves_once():
    draft = tools.open_ticket(title="L2, inclusion, three critical", severity="critical", defect_ids=[1, 2])
    saved = tools.confirm_ticket(draft["preview_id"])
    assert saved["status"] == "saved" and tickets() == 1
    assert "error" in tools.confirm_ticket(draft["preview_id"])
    assert tickets() == 1


def test_open_ticket_rejects_ids_that_are_not_in_the_log():
    assert "99999" in tools.open_ticket(title="L1, scratches, test", severity="major", defect_ids=[99999])["error"]


def test_open_ticket_has_no_confirm_argument():
    assert "error" in tools.open_ticket(title="L1, scratches, test", severity="major", defect_ids=[1], confirm=True)
    assert tickets() == 0


def test_run_tool_handles_bad_json_and_unknown_tools():
    assert "JSON" in tools.run_tool("query_defects", "{not json")["error"]
    assert "Unknown tool" in tools.run_tool("confirm_ticket", "{}")["error"]
