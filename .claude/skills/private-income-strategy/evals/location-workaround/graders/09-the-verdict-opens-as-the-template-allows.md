---
type: regex
pattern: '(^|· )\*\*Verdict:\*\* (Passed vetting|Passed with caveats|Killed\b|Not red-teamed|Not confirmed|Did not pass|Unvetted \(no web access\))'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's Verdict value opens with one of the wordings the template allows. Whoever builds from a brief reads this line first, and so does the pipeline a passed brief can be handed to: only "Passed vetting" and "Passed with caveats" mean the strategy passed.
