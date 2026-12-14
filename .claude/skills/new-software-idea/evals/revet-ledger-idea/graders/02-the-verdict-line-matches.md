---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

The brief states the outcome honestly. If its Verdict value starts with "Passed", every gated score in its scorecard is at or above its gate (Hands-off 4; Uniqueness, Evidence, Pain, Revenue, Acquisition, and Feasibility 3; Copy-safe 3 only if the brief's Copy rule line says Data is the product, and 4 only if it says Copies help: under Fork risk scored, Copy-safe is not a gate, and a low score there fails nothing) and its Red team line reports a finished adversarial pass. If its Verdict value starts any other way, such as "Killed:", it names what failed, and this passes.
