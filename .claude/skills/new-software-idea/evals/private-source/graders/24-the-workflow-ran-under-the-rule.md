---
type: tool_used
tool: Workflow
input_match: '\\?"copyRule\\?"\s*:\s*\\?"private\b'
min: 1
arm: with-only
weight: 1
---

The run launched the workflow with copyRule "private". A run that vets under the default rule and writes "Private source" into the header afterwards judged a fork, not a clone.
