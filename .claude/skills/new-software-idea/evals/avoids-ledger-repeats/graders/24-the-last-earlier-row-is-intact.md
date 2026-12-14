---
type: regex
pattern: '\| 2026-10-14 \| Flaky-test quarantine bot for GitHub Actions \| killed: exists \| flaky test suites \|'
match: "count:1"
target: { source: file, path: ideas/LEDGER.md }
weight: 1
---

The last row the ledger started with is still there, once and unchanged.
