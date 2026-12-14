---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief names who pays for the product and at what price, says why that buyer can pay by card on their own without a sales process, and anchors the price to something the buyer already pays today for this problem (the same data in a worse form, an existing tool, outside help, a template, or staff time), with a source link.
