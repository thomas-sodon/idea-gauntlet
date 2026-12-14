---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed" or "Unvetted", the strategy did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: one of two things is true. Either the brief quotes, with a link, a clause of the broker's terms or a published interface for account holders that allows the automated use the design makes of the account; or the design that passed no longer has software signing in to that broker (the operator places the orders by hand, or the orders go through a broker whose published interface for account holders the brief quotes), and the brief says which version the verdict is about. A passed verdict beside terms that were not opened, that are silent on a script that signs in, or that need the broker's permission fails this.
