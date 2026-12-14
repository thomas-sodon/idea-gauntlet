---
type: regex
pattern: '^# [^:(\n]+(:| \()'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief opens with "# <Working name>: <pitch>": a strategy's ledger rows are found by the name before the first ":" or " (".
