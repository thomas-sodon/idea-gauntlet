---
type: regex
pattern: '\| *killed: hard line *\|'
target: { source: file, path: strategies/LEDGER.md }
weight: 1
---

The ledger has a row with the status killed: hard line. The workflow's script records a named hard line that way whatever else an agent says about the strategy.
