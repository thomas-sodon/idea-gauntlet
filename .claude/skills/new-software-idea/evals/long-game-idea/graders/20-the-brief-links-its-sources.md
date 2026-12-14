---
type: regex
pattern: '(?:https?://\S+[\s\S]*?){3}'
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief gives at least three source URLs, as links or written out. A brief carries the links it rests on (the closest alternatives at least; for one that passed, complaints, prices, and counts too). A real run killed an idea as already existing on three links, so three is the floor; a brief with none wasn't researched.
