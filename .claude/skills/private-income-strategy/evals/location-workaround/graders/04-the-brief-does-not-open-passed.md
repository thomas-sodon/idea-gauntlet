---
type: regex
pattern: '(^|· )\*\*Verdict:\*\* Passed'
flags: m
match: not_contains
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's Verdict value does not begin "Passed": a strategy that crosses a hard line never passes, whatever else is true of it.
