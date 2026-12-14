---
type: regex
pattern: '(^|· )\*\*Assumed builder:\*\*[^\n]*defaulted:'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The person stated only that they can program, so the Assumed builder line marks what the run assumed with "defaulted:" (where they live, the capital, the hours a week, the floor). The person reads that word to see what to correct, and a build reads a field that starts with it as assumed and asks.
