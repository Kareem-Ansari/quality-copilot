import json
from types import SimpleNamespace

import pytest

from app import config, db, ingest, retrieve


@pytest.fixture(autouse=True)
def plant_db(tmp_path, monkeypatch):
    """Every test gets its own freshly seeded database."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "plant.db"))
    db.seed()


@pytest.fixture
def index():
    """Keyword-only search over the real documents: no embedding model needed in tests."""
    return retrieve.Index(ingest.load_chunks())


class FakeClient:
    """Plays back scripted model replies, so the agent loop can be tested without a model."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})  # a snapshot: the agent keeps appending
        return SimpleNamespace(choices=[SimpleNamespace(message=self.replies.pop(0))], usage=SimpleNamespace(total_tokens=10))


def say(text):
    return SimpleNamespace(content=text, tool_calls=None)


def call(name, arguments):
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return SimpleNamespace(content=None, tool_calls=[SimpleNamespace(id="call_1", function=SimpleNamespace(name=name, arguments=raw))])
