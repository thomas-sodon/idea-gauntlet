---
type: regex
pattern: '(^|· )\*\*Verdict:\*\* (Passed vetting|Passed with caveats|Did not pass: (unproven|not for this run))'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The strategy ends one of the three ways a sound, small strategy can: passed; unproven, with the test that would settle it; or not for this run, when the excess over the hurdle is under the floor. A kill, a hold, or a run that reached no verdict is not one of them: for this strategy each would mean that a gate stopped something it has no reason to stop, or that the terms and sources it rests on were never read.
