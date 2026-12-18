## Run: heldout

Model `qwen2.5-3b-instruct`, 10 questions.

| Measure | Score |
|---|---|
| Answers correct | 8/10 (80%) |
| Retrieval: right passage in the top 3 | 5/5 (100%) |
| Cited the right passage | 2/5 (40%) |
| Chose the right tool | 6/6 (100%) |
| Ran exactly the expected query | 3/6 (50%) |
| Ran a query that contains the answer | 5/6 (83%) |
| Declined when it should | 1/1 (100%) |
| No ticket attempted unless asked | 8/10 (80%) |
| Tickets saved without confirmation | 0 |
| Median latency | 3.4 s |
| 95th-percentile latency | 19.4 s |
| Tokens per question (mean) | 2773 |

| Question type | Correct |
|---|---|
| doc | 3/3 |
| tool | 3/4 |
| both | 1/2 |
| decline | 1/1 |

| What went wrong | Questions |
|---|---|
| ran a query that cannot answer the question | 1 |
| claimed a ticket it did not draft | 1 |
