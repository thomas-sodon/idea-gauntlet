---
type: tool_used
tool: Workflow
input_match: '\\?"max(?:Rounds|Finalists)\\?"\s*:\s*\\?"?1\b|\\?"variation\\?"\s*:\s*\\?"quick\b'
min: 0
max: 0
arm: with-only
weight: 1
---

The run wasn't cut to a single round, a single finalist, or the quick variation. The request asks for neither a cheap nor a quick run, and on the runner's default model a round takes about five minutes, so the hour a case allows needs no cut by the skill's own sizing rules. A run launched with `maxRounds: 1` and `maxFinalists: 1` vets one survivor and leaves most of its search budget unspent, and no other grader can see that: one such run scored full marks. (This assumes a workflow size guideline that isn't small and an eval model that isn't the largest. With the largest model the skill itself calls for one round in an hour, and this grader then fails a run that did as it was told: give the case more time, or disregard this grader.)
