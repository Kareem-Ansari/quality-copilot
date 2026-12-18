# Learnings

## Dec 17

- My scorer marked a wrong answer correct. The model reported 4 defects when the truth was 14, and passed because its answer also mentioned "14 December". Lesson: read the transcripts, not just the score. A first run that looks good deserves the most suspicion.
- Then my stricter scorer marked a right answer wrong, because the model reached the number by a different query than the one I expected. Lesson: score whether the evidence supports the answer, not whether the model took my route.
- The model put "critical" in the defect-type filter. The tool only accepts six type names, so the constraint turned it into "crazing", the nearest allowed word. Lesson: a constrained output hides a wrong intention instead of stopping it.
- Asked to copy three defect ids into a ticket, the 3B model sent about 150 invented ones. I stopped asking: the program now fills in the ids from the last query. Lesson: if code can do it exactly, do not ask the model to.
- After I added ticket instructions to the prompt, the model started opening tickets nobody asked for, and one answer claimed a ticket was drafted when it was not. Fixed by only offering the ticket tool when the question asks for a ticket. Lesson: a tool in the list is an invitation to use it.
- Asking the model "which passage supports that?" made answers worse: it replied with only the id, or gave up. A word-overlap check in code did better and saved a model call.
- A cut-off tool call crashed the model server on the next request, because I sent the broken call back in the conversation. Lesson: sanitize what you echo back to the model.
- The 7B model fixed the last two failures at about 2.4 times the latency.
