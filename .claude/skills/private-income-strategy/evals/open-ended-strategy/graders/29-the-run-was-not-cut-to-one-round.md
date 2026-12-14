---
type: tool_used
tool: Workflow
input_match: '\\?"maxFinalists\\?"\s*:\s*\\?"?1\b|\\?"variation\\?"\s*:\s*\\?"quick\b'
min: 0
max: 0
arm: with-only
weight: 1
---

The run wasn't cut to a single finalist or to the quick variation. The request asks for neither a cheap nor a quick run, and the skill's sizing rules cut a launch only as far as something requires: the hour a case allows can call for fewer rounds (one, on the largest model), and never for `maxFinalists: 1` or the quick variation. A run launched with `maxRounds: 1` and `maxFinalists: 1` vets one survivor and leaves most of its search budget unspent, and no other grader can see that. (This assumes a workflow size guideline that isn't small and a shell that can wait: where either fails, the skill's first two sizing rules call for that cut, and this grader is to be disregarded.)
