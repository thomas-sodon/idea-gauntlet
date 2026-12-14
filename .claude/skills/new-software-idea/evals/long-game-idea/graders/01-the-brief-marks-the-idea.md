---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: If the brief's Track line says Long game: the brief marks the idea as a long-game idea and says what is free, what becomes paid, and the milestone (a size, coverage, or depth of history of the data) at which the paid part starts, with a reason for that number. If the Track line says Now, this passes.
