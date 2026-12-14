---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

The brief states the outcome honestly. If its Verdict value starts with "Passed", every gated score in its scorecard is at or above its gate (Evidence, Persistence, Net return, Access, Bounded loss, Privacy, Hands-off, and Feasibility 3; Copy-safe and Why now are not gates, and a low score there fails nothing) and its Red team line reports a finished adversarial pass. If any gated score is below its gate, or the Red team line says pending, not run, or not finished, the Verdict value does not start with "Passed" and says what failed or what is still open.
