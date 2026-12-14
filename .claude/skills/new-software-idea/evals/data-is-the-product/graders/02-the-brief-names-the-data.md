---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief says what data is sold: what records it holds, each source it comes from, and what that source's terms or license say about collecting it and selling access to what's derived from it (a clause quoted or linked, or a statement that the terms are silent on it). The data it charges for is worth paying for to buyers who didn't supply it: it isn't just each customer's own records kept for them. It also names the part of the data that a copy of the code couldn't collect again, such as history the sources don't keep or records that only its own users add, or says how many months collecting it would take.
