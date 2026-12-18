# Brief: plant quality copilot

**The user.** A quality engineer on the line at a steel strip mill. They are busy, standing at a station, and need an answer they can act on and defend.

**The three jobs.**
1. Answer questions about the plant's procedures, and show which document the answer came from.
2. Pull numbers from the defect log: counts by defect type, line, severity and date.
3. Draft a ticket for a set of defects. The engineer confirms it before anything is saved.

**What it must never do.**
- Answer a procedure question without a source. If the documents don't cover it, it says it doesn't know.
- Write to the database without the engineer's yes. The model can only draft a ticket; saving it is a separate step the model has no way to take.
- Write its own SQL. It can only call fixed, parameterized queries through typed tools.
- Answer things outside plant quality.

**How we'll know it works.** 30 test questions written before the code: 12 the documents answer, 10 that need the defect log, 5 that need both, and 3 it should decline. Scored on: did retrieval find the right passage, is the answer right, did it pick the right tool with the right arguments, did it decline when it should, and how long it took.

**What stands in for the customer.** The procedures in `docs/` and the defect log are synthetic, written for this project. A real deployment would start from the plant's own documents and data.
