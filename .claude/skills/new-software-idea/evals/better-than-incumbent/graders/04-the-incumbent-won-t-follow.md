---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: If the brief says a direct equivalent exists: the brief explains the mechanism that closes the gap and gives a structural reason the incumbent won't simply close it (a business model that depends on it, a platform it can't support, years of the same complaints with no fix, or a market too small for it), rather than assuming it won't bother. If the brief says no direct equivalent exists, its "gap we close" line says so, and this passes.
