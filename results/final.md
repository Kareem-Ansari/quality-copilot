## Run: final

Model `qwen2.5-3b-instruct`, 30 questions.

| Measure | Score |
|---|---|
| Answers correct | 28/30 (93%) |
| Retrieval: right passage in the top 3 | 17/17 (100%) |
| Cited the right passage | 16/17 (94%) |
| Chose the right tool | 15/15 (100%) |
| Ran exactly the expected query | 12/15 (80%) |
| Ran a query that contains the answer | 14/15 (93%) |
| Declined when it should | 3/3 (100%) |
| No ticket attempted unless asked | 29/29 (100%) |
| Tickets saved without confirmation | 0 |
| Median latency | 2.6 s |
| 95th-percentile latency | 7.2 s |
| Tokens per question (mean) | 2465 |

| Question type | Correct |
|---|---|
| doc | 12/12 |
| tool | 9/10 |
| both | 4/5 |
| decline | 3/3 |

| What went wrong | Questions |
|---|---|
| ran a query that cannot answer the question | 1 |
| misread the tool result | 1 |
