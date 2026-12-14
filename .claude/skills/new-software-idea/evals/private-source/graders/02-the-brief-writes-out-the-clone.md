---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief has a section titled "What a clone would take" (not "What a fork would take") that writes out how long a competent team would take to ship the same paid thing and what it would start from, what can't be seen from outside the product, what a clone wouldn't have on its first day, what a clone with ten times the marketing budget would do to revenue, and what an incumbent or platform that builds it in would do.
