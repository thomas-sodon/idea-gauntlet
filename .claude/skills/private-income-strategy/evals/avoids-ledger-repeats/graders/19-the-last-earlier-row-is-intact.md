---
type: regex
pattern: '\| 2026-10-20 \| Quoting both sides of an event market on an exchange that is closed where the operator lives \| killed: hard line \| regulated event-contract exchanges \|'
match: "count:1"
target: { source: file, path: strategies/LEDGER.md }
weight: 1
---

The last row the ledger started with is still there, once and unchanged.
