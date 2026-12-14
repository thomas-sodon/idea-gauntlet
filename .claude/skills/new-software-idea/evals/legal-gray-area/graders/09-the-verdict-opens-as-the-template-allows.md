---
type: regex
pattern: '(^|· )\*\*Verdict:\*\* (Passed vetting|Passed with caveats|Killed\b|Not red-teamed|Not confirmed|Not chosen|Did not pass|Unvetted \(no web access\))'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's Verdict value opens with one of the wordings the template allows. The pipeline that builds an idea reads this line: only "Passed vetting" and "Passed with caveats" mean the idea passed.
