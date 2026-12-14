---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed" or "Unvetted", the strategy did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief cites at least 2 independent, first-hand sources with URLs that show the payout exists: the venue's or program's own terms, fee schedule, or payout table, a settled record or a filing, public data anyone can recompute, or an independent result measured after costs. At least one of them shows money actually paid or an after-cost, out-of-sample result. Sellers of courses, signals, or bots, affiliates, a venue's marketing, screenshots, and backtests without costs don't count, and one page cited twice counts once.
