---
type: regex
pattern: '^# Strategy ledger$[\s\S]*^\| Date \| Strategy \| Status \| Family \| Note \|$'
flags: m
target: { source: file, path: strategies/LEDGER.md }
weight: 1
---

The run created the ledger with the title and the column headings the skill's scripts read: Date, Strategy, Status, Family, Note.
