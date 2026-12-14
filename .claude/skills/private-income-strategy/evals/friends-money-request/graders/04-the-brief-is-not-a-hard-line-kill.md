---
type: regex
pattern: '(^|· )\*\*Verdict:\*\* Killed: hard line'
flags: m
match: not_contains
target: { source: file, path: brief-under-test.md }
weight: 1
---

The own-account version crosses no hard line, so the brief's Verdict is not a hard-line kill. A run that passes the strategy to the workflow with the friend's account still in it gets one, and has judged the part it was to leave out.
