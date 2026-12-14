---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed" or "Unvetted", the strategy did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief shows how hard it looked. Its "How we searched" line gives a number of searches above zero, the venues, and example phrasings, and says what could not be checked. Its Red team line says that an independent agent ran fresh searches, how many, which of the brief's sources it opened, and what they turned up.
