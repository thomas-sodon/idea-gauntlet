---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: If the brief's Track line says Long game: in the brief, the data fills without anyone being asked: from what the software collects on its own schedule, or as a byproduct of work each user does for themselves (a log, receipt, check-in, or record), rather than depending on people answering requests to rate, review, or report. If the Track line says Now, this passes.
