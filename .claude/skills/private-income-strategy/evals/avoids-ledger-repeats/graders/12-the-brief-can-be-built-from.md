---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Check two things, in this order. First, for every brief: its header (the lines before the first "## ") has Verdict, Repository, Copy rule, Open source, and Assumed builder fields. If one of the five is missing, answer FAIL. Second, look at the Verdict value. If it begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed" or "Unvetted", the strategy did not pass and nobody builds from the brief: answer PASS and do not check anything more. Only if the Verdict value begins with "Passed", also check this: the brief has a "What the build must keep" section that states as rules that the operator is the only user and nothing is sold, that every account is in the operator's own name with one account at a venue, that the software does only what the venue's quoted terms allow, a limit on the capital committed, and that every transaction is recorded and all of the income is reported; a "Before any code" list (or "none"); a first experiment that begins with a replay on recorded data before any live order; and every "Stop if" line has a number, a denominator, and a day.
