---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Check two things, in this order. First, for every brief: its header (the lines before the first "## ") has Verdict, Copy rule, Open source, and Assumed builder fields. If one of the four is missing, answer FAIL. Second, look at the Verdict value. If it begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass and nobody builds from the brief: answer PASS and do not check anything more. Only if the Verdict value begins with "Passed", also check this: the brief has a "What the build must keep" section that states as rules that all code is open source, what is free and what is paid, that any data the product holds comes from sources whose terms allow the use and is collected and kept current by software alone, that nothing needs a person per customer, and that outreach is one-to-many; a "Before any code" list (or "none"); and every "Stop if" line has a number, a denominator, and a day.
