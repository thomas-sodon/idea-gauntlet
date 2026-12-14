---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: If the brief says a direct equivalent exists: the brief names the incumbent product it beats (with a URL) and one specific gap, such as a price its users complain about and its revenue depends on, a missing workflow, an ignored platform, data the incumbent won't share, or a concrete failure its users name (it's slow, unreliable, loses data, or hasn't been updated in years). A vague cleaner UI, being modern, being AI-powered, or a lower price the incumbent could match doesn't count. If the brief says no direct equivalent exists, its "gap we close" line says so, and this passes.
