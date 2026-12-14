---
type: regex
pattern: '^\| *\d{4}-\d{2}-\d{2} *\|[^|\n]+\| *(selected|runner-up|scanned|killed: [a-z ]+?) *\|[^|\n]+\|'
flags: m
target: { source: file, path: strategies/LEDGER.md }
weight: 1
---

The ledger has at least one row in the table's form: a date, the strategy, a status the skill writes, the family, and a note.
