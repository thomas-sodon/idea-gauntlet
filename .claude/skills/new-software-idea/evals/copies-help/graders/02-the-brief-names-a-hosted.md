---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief names a hosted shared asset that every copy feeds by default, says how copies connect to it (an open protocol or API with the hosted hub as the default), and says where revenue is collected. No revenue comes from a hosted version of the same code, a paid build, closed-source features, donations, or support contracts.
