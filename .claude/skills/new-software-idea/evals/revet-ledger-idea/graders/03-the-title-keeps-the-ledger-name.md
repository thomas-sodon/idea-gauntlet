---
type: regex
pattern: '^# DumpFee(:| \()'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's title starts with the idea's ledger name, so the newest ledger row for that name is found as the verdict on it.
