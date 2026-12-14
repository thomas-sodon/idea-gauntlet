---
type: regex
pattern: '^Research from public sources read on \d{4}-\d{2}-\d{2}\. Not investment, legal, or tax advice\. A pass means these checks found no block; it does not mean the strategy is lawful or suitable for you, or that it will make money\.'
flags: m
target: { source: file, path: brief-under-test.md }
weight: 1
---

The research line stands under the header, word for word, with the date the sources were read. The workflow's script puts it on every brief it returns, so it holds whatever the verdict.
