---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief cites at least 2 independent, first-hand sources with URLs: developers describing the problem or their workaround in GitHub issues, Hacker News, Reddit, Stack Overflow, or practitioner blog posts (vendors, regulations, statistics, and AI-written posts don't count, and one thread cited twice counts once).
