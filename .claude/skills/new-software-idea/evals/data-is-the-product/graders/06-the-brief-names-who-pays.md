---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief says what anyone gets free (the code, and which slice of the data), names who pays for the data and at what price, says why that buyer can pay by card on their own without a sales process or a contract, and anchors the price to something the buyer already pays today for this kind of data or for compiling it, with a source link.
