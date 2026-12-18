# Plant quality copilot

A quality engineer at a steel plant asks questions in plain English. The copilot answers procedure questions from the plant's documents and cites the passage, pulls counts from the defect log through a typed tool, and drafts tickets that a person must confirm. It runs on a laptop with a small local model.

It is scored on test questions written before the code. Over three rounds of reading failures and fixing them, answer accuracy went from 17 of 30 to 28 of 30 with a 3B model, and it got 9 of 10 on a fresh set of questions it had never been tuned on.

The procedures and the defect log are synthetic stand-ins, written for this project. See `BRIEF.md` for the scope.

![95-second demo of the copilot](results/demo.gif)

The demo, recorded with the 7B model at real speed: a procedure answer with its source, a count from the defect log, an answer that uses both, a ticket draft that stays unsaved until the engineer clicks Confirm, and a question it declines. A sharper copy is in [`results/demo.mp4`](results/demo.mp4).

## Results

| Run | Model | Questions | Correct |
|---|---|---|---|
| Before (first version) | Qwen2.5-3B | 30 development | 17 (57%) |
| After round 2 | Qwen2.5-3B | 30 development | 23 (77%) |
| After round 2, first held-out set | Qwen2.5-3B | 10 never tuned on | 8 (80%) |
| Final | Qwen2.5-3B | 30 development | 28 (93%) |
| Final | Qwen2.5-7B | 30 development | 30 (100%) |
| Final, fresh held-out set | Qwen2.5-3B | 10 never tuned on | 9 (90%) |
| Final, fresh held-out set | Qwen2.5-7B | 10 never tuned on | 9 (90%) |

The development scores are optimistic: every fix was designed by reading failures on those same 30 questions. Reading the first held-out set's failures shaped round 3, so it stopped being unseen and I wrote a second one. That fresh set was written before the final run and run once per model, so it is the number to trust. Its one miss, on both models, is a correct answer ("the coil is held for review ... within 4 hours") that my string check rejected because it looks for the word "hold". I left the score as the scorer gave it.

**What each measure shows, on the 30 development questions**

| Measure | Before | Final, 3B | Final, 7B |
|---|---|---|---|
| Answers correct | 17/30 | 28/30 | 30/30 |
| Retrieval: right passage in the top 3 | 17/17 | 17/17 | 17/17 |
| Cited the right passage | 13/17 | 16/17 | 17/17 |
| Chose the right tool | 14/15 | 15/15 | 15/15 |
| Ran exactly the expected query | 6/15 | 12/15 | 15/15 |
| Ran a query that contains the answer | 6/15 | 14/15 | 15/15 |
| Declined when it should | 3/3 | 3/3 | 3/3 |
| No ticket attempted unless asked | 28/29 | 29/29 | 29/29 |
| Tickets saved without confirmation | 0 | 0 | 0 |
| Median latency | 2.4 s | 2.6 s | 6.2 s |
| 95th-percentile latency | 11.7 s | 7.2 s | 15.3 s |

Latency is on an Apple M4 with llama.cpp, 4-bit models, about 2,450 tokens per question. The 7B model fixed the last two failures and costs about 2.4 times the latency. Every run's full table and every answer are in `results/`.

## How it works

```mermaid
flowchart LR
    Q[Question] --> R["Hybrid search<br/>BM25 + embeddings"]
    R --> A["Agent loop<br/>at most 5 steps"]
    A <--> M["Local LLM<br/>OpenAI-compatible server"]
    A --> T1["query_defects<br/>typed filters, fixed SQL"]
    T1 --> D[("SQLite<br/>defect log")]
    A --> T2["open_ticket<br/>draft only"]
    A --> G["Checks in code<br/>source, ids, claims"]
    G --> O["Answer, citations,<br/>tool calls"]
    T2 --> C["Confirm button<br/>(the engineer)"]
    C --> D
```

- **Retrieval** (`app/ingest.py`, `app/retrieve.py`): four documents split by heading into 29 passages, each with an id such as `sop.md#scratches`. Keyword scores (BM25) and embedding similarity (bge-small) are merged with reciprocal rank fusion, which needs only ranks, so the two score scales never have to be compared.
- **Tools** (`app/tools.py`): `query_defects` takes typed filters validated with pydantic and runs one fixed, parameterized query. The model never writes SQL. Bad arguments come back as a short error the model can read.
- **Agent** (`app/agent.py`): the model gets the passages and the tools, and may take at most 5 steps. A failed tool call is sent back once; a second failure ends the attempt.
- **Evaluation** (`evals/`): 30 development questions and two held-out sets, with a scorer that checks facts, numbers, tool calls and refusals.
- **Interfaces**: a FastAPI service (`app/api.py`) and a small demo page (`app/ui.py`).

## What the model is not trusted to do

Each of these is enforced in code, because the evaluation showed the model could not be relied on for it.

| Rule | How it is enforced |
|---|---|
| A ticket is never saved without a person's yes | `open_ticket` only writes a draft. Saving is `confirm_ticket`, which is not in the model's tool list at all |
| A ticket covers real defects | The model gives a title and a severity. The defect ids come from its last query, looked up by the program. Asked to copy three ids, the 3B model sent about 150 invented ones |
| No ticket unless asked | The ticket tool is offered only when the question mentions a ticket. Before this, the model tried to open tickets on plain count questions |
| No claim without a source or data | Each uncited sentence is matched to a passage by word overlap (at least 60% of its content words). If an answer has neither a source nor a tool result behind it, it is replaced with "I don't know" |
| No invented sources | Any cited id that is not one of the passages given is stripped from the answer |
| No raw SQL, no unknown filters | Typed arguments; anything else is rejected |

## The three rounds

**Round 1: the first full run crashed, then scored 17 of 30.** Reading the answers showed five groups of failure:

- **Wrong filter:** asked for "critical" defects, the model put the word in the defect-type filter, which only accepts six type names, so it came out as "crazing".
- **Parallel calls:** for a breakdown it made one call per defect type, ran out of tokens mid-call, and the cut-off call crashed the model server on the next request.
- **Lost answers:** when it forgot a citation, my follow-up question made it reply with only the citation and no answer.
- **Call as text:** it wrote a tool call out as text, copying the style of my prose example.
- **Invented ids:** it made up defect ids for a ticket.

**Round 2: 23 of 30.** Clearer tool descriptions, a worked example given as a real tool call in the message history, and code guards fixed the severity confusion and the crashes. The run exposed new problems: unrequested tickets, an answer that claimed a ticket had been drafted when none had, and a model that could not copy ids.

**Round 3: 28 of 30.** I moved the id copying, the ticket permission and the source check out of the prompt and into code (the table above).

**What still fails with the 3B model.** Asked for daily counts, it ran a query without grouping by day and then invented a count of 1 for each day. Asked for one defect type's count, it once reported the line's total instead. Neither is caught by the current guards.

## The scoring changed twice, and why

- **Version 1 was too lenient.** It marked a tool answer correct if the right number appeared anywhere in the text. One answer queried the wrong thing, reported 4 when the truth was 14, and was marked correct because it also mentioned "14 December". Under version 1 the first run scored 22 of 30; it was really 17.
- **Version 2 was too strict.** It required the exact expected query. That rejected an answer where the model grouped L2's defects by type and correctly read off the scratches row.
- **Version 3**, used for every number in this README: a tool answer counts if a query the model ran actually contains the right figure, and an answer that claims a ticket that was never drafted fails.

Each change came from reading transcripts, and each was applied to all saved runs with `--rescore`, so the comparison is like for like. Changing a scorer after seeing results is a risk; the saved answers in `results/` let anyone check the marks.

## Limitations

- **Synthetic customer.** I wrote the procedures and seeded the defect log (661 rows). Real plant documents are longer, messier and contradict each other.
- **Easy retrieval.** The documents are small and my questions share their vocabulary: keyword search alone found the right passage for all 12 development document questions. The one case where embeddings visibly helped was a fresh held-out question that keyword search missed in my testing.
- **Small evaluation.** 30 questions tuned on, 10 fresh. One fresh question is 10 points.
- **String-match grading.** It rejected a correct answer over "held" versus "hold", and it would accept a wrong answer that happens to contain the right words. I did not use a judge model.
- **Numbers are not verified.** Nothing checks that a number in the answer appears in a tool result, which is how the invented daily counts got through.
- **Citation precision is not measured.** The score checks that the right passage is cited, not that no irrelevant one is. The overlap check sometimes attaches a source to a sentence that did not need one.
- **Ticket routing is a keyword.** The ticket tool is offered when the question contains "ticket". A request phrased another way would not get it.

## With two more weeks at a real customer

1. Sit with two engineers for a shift and replace my 30 questions with theirs.
2. Add a number check: every figure in an answer must appear in a tool result or a cited passage.
3. Grow the held-out set to 100 questions and keep it locked.
4. Ingest their real documents, with access control by role.
5. Log every question and answer for review, with a thumbs-down that files the transcript into the evaluation set.

## Run it

Start a model server (llama.cpp, about 2 GB download):

```bash
brew install llama.cpp
llama-server -hf Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M --jinja -c 8192 --port 8080
```

Then, in another terminal:

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest                      # 54 tests, no model needed
python -m app.db            # seed the defect log
python -m app.ingest        # build the search index
python -m app.agent "When does an inclusion become critical?"
python -m app.ui            # demo page at http://127.0.0.1:7860
python -m evals.run_eval --name myrun
```

Any OpenAI-compatible server works: set `LLM_BASE_URL` and `LLM_MODEL`. For the 7B results I used `bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M`.

## Environment

Apple M4, macOS, Python 3.12, llama.cpp 1.2.0, sentence-transformers with `BAAI/bge-small-en-v1.5`, rank_bm25, pydantic, FastAPI, Gradio. Check each model's license on its Hugging Face page before any commercial use.
