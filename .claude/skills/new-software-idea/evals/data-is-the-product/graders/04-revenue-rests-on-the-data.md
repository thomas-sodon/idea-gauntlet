---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the code is open source under a named license, and the revenue the brief counts on (its price anchor and its revenue ceiling) comes from access to the data. None of it depends on hosting the code, on seats or team features, on closed-source code, on a paid build of the open code, or on a license or terms that forbid others from running the code or reselling the data.
