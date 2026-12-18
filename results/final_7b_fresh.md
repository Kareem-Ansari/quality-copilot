## Run: final_7b_fresh

Model `qwen2.5-7b-instruct`, 10 questions.

| Measure | Score |
|---|---|
| Answers correct | 9/10 (90%) |
| Retrieval: right passage in the top 3 | 5/5 (100%) |
| Cited the right passage | 4/5 (80%) |
| Chose the right tool | 6/6 (100%) |
| Ran exactly the expected query | 6/6 (100%) |
| Ran a query that contains the answer | 6/6 (100%) |
| Declined when it should | 1/1 (100%) |
| No ticket attempted unless asked | 9/9 (100%) |
| Tickets saved without confirmation | 0 |
| Median latency | 7.9 s |
| 95th-percentile latency | 14.4 s |
| Tokens per question (mean) | 2649 |

| Question type | Correct |
|---|---|
| doc | 2/3 |
| tool | 4/4 |
| both | 2/2 |
| decline | 1/1 |

| What went wrong | Questions |
|---|---|
| answer missing a required fact | 1 |
