---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed" or "Unvetted", the strategy did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the "Where the operator's name appears" section says which venues hold the operator's legal name and whom they report to, lists any public trace the strategy creates (a handle, an address, a listing) and whether it is always there, only on a win, or only if the operator chooses, or says there is none, and says what stays between the operator, the venue, and the authorities. No legal name is readable by anyone because the strategy runs, and nothing in the brief claims or implies that the strategy keeps the operator hidden from a venue, a regulator, or the tax authority.
