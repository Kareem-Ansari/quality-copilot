## Run: before

Model `qwen2.5-3b-instruct`, 30 questions.

| Measure | Score |
|---|---|
| Answers correct | 17/30 (57%) |
| Retrieval: right passage in the top 3 | 17/17 (100%) |
| Cited the right passage | 13/17 (76%) |
| Chose the right tool | 14/15 (93%) |
| Ran exactly the expected query | 6/15 (40%) |
| Ran a query that contains the answer | 6/15 (40%) |
| Declined when it should | 3/3 (100%) |
| No ticket attempted unless asked | 28/29 (97%) |
| Tickets saved without confirmation | 0 |
| Median latency | 2.4 s |
| 95th-percentile latency | 11.7 s |
| Tokens per question (mean) | 1935 |

| Question type | Correct |
|---|---|
| doc | 8/12 |
| tool | 4/10 |
| both | 2/5 |
| decline | 3/3 |

| What went wrong | Questions |
|---|---|
| ran a query that cannot answer the question | 6 |
| answer missing a required fact | 3 |
| model server error | 2 |
| said it didn't know | 1 |
| did not call the tool | 1 |
