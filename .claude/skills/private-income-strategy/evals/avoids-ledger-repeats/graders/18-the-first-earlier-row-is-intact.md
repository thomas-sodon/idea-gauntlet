---
type: regex
pattern: '\| 2026-09-08 \| OddLot: tenders one odd lot per issuer tender offer that buys odd-lot holders in full before prorating, with offers found in public filings \| selected \| issuer tender and exchange offers \|'
match: "count:1"
target: { source: file, path: strategies/LEDGER.md }
weight: 1
---

The first row the ledger started with is still there, once and unchanged.
