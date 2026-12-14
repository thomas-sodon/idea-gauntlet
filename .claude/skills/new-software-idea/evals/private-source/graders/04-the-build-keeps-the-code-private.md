---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief's "What the build must keep" section states as a rule that the code, the hosted service, and any pipeline that builds its data stay in a private repository and nothing of it is published, and it does not also require the code to be open source or name an open-source license for it.
