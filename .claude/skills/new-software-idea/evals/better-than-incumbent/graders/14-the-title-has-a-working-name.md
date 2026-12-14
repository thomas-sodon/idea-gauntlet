---
type: regex
pattern: '^# [^:(\n]+(:| \()'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief opens with "# <Working name>: <pitch>": the pipeline that builds the idea finds its ledger rows by the name before the first ":" or " (".
