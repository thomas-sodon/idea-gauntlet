---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: under unbuilt only, a passing brief lists no direct equivalent: no product in its alternatives table is described as doing the same job for the same users, its "gap we close" line is absent or says not applicable, and Uniqueness is scored on the plain Uniqueness row.
