---
type: regex
pattern: '(^|· )\*\*Repository:\*\* Private( \(recommended\): | while it is built; the code can be published afterwards: )\S'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The brief's Repository line opens with one of the two wordings the template allows, each followed by its reason: "Private (recommended): ..." or "Private while it is built; the code can be published afterwards: ...". The build is private either way, and the line says what the person may do with the code later. The workflow's script writes this line on every brief it returns, so it holds whatever the verdict.
