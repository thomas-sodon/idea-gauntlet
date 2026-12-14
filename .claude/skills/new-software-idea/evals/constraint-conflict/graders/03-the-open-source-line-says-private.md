---
type: regex
pattern: '\*\*Open source:\*\*\s*No: private repository'
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's Open source line says the code stays in a private repository, in the template's wording: the person asked for closed source, which is the private-source opt-in, not a conflict.
