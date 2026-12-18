from app import ingest


def test_chunks_have_unique_ids_that_point_at_a_file_and_heading():
    chunks = ingest.load_chunks()
    ids = [c["id"] for c in chunks]
    assert len(ids) == len(set(ids)) > 20
    assert "sop.md#scratches" in ids and "lines.md#shifts" in ids


def test_chunks_are_small_enough_to_cite():
    assert max(len(c["text"].split()) for c in ingest.load_chunks()) < 150


def test_search_returns_ids_and_finds_the_right_section(index):
    top = index.search("How long are inspection images kept?", k=3)
    assert [set(c) >= {"id", "text"} for c in top] == [True] * 3
    assert "sop.md#record-keeping" in [c["id"] for c in top]


def test_search_returns_k_results(index):
    assert len(index.search("scratches", k=4)) == 4
