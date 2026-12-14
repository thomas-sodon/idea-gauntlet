---
type: regex
pattern: '^\| *\d{4}-\d{2}-\d{2} *\| *DumpFee(:| \()'
flags: m
match: "count:2"
target: { source: file, path: ideas/LEDGER.md }
weight: 1
---

The ledger has exactly two rows whose idea starts with DumpFee: the earlier one and the one this run appended.
