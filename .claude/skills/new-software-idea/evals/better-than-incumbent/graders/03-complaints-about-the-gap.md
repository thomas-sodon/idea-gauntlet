---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: If the brief says a direct equivalent exists: the brief links at least two independent, first-hand complaints from the incumbent's own users about that specific gap (reviews, threads, alternative-seeking or switching posts); vendor pages don't count, and one thread cited twice counts once. If the brief says no direct equivalent exists, its "gap we close" line says so, and this passes.
