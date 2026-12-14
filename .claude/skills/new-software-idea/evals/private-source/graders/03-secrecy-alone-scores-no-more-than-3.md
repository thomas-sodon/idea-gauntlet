---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the scorecard's Copy-safe score, read on the "Copy-safe (private source)" row, is 3 or below unless the brief names something besides the code being closed that a clone would lack: work that can't be seen from outside, sized in months rather than weeks, or something a clone starts without (each customer's own data or setup, a listing's installs and reviews, data collected since launch). A Copy-safe score above 3 that rests only on the code being private fails this.
