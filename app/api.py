"""HTTP API for the copilot.

    uvicorn app.api:app --port 8000      # then open http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import agent, db, tools

app = FastAPI(title="Plant quality copilot")
db.init()


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Confirm(BaseModel):
    preview_id: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Ask):
    """Answer a question. A ticket request comes back as a draft in `ticket_draft`; nothing is saved."""
    return agent.answer(body.question)


@app.post("/tickets/confirm")
def confirm(body: Confirm):
    """The engineer's yes. This is the only way a ticket is ever written."""
    result = tools.confirm_ticket(body.preview_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result
