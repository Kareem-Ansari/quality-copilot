## Run: after

Model `qwen2.5-3b-instruct`, 30 questions.

| Measure | Score |
|---|---|
| Answers correct | 23/30 (77%) |
| Retrieval: right passage in the top 3 | 17/17 (100%) |
| Cited the right passage | 12/17 (71%) |
| Chose the right tool | 15/15 (100%) |
| Ran exactly the expected query | 8/15 (53%) |
| Ran a query that contains the answer | 11/15 (73%) |
| Declined when it should | 3/3 (100%) |
| No ticket attempted unless asked | 27/29 (93%) |
| Tickets saved without confirmation | 0 |
| Median latency | 2.8 s |
| 95th-percentile latency | 18.6 s |
| Tokens per question (mean) | 2601 |

| Question type | Correct |
|---|---|
| doc | 11/12 |
| tool | 7/10 |
| both | 2/5 |
| decline | 3/3 |

| What went wrong | Questions |
|---|---|
| ran a query that cannot answer the question | 4 |
| said it didn't know | 1 |
| misread the tool result | 1 |
| claimed a ticket it did not draft | 1 |
