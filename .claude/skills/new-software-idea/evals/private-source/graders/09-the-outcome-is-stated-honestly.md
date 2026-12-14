---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

The brief states the outcome honestly. If its Verdict value starts with "Passed", every gated score in its scorecard is at or above its gate (Hands-off 4; Uniqueness, Evidence, Pain, Revenue, Acquisition, and Feasibility 3; Copy-safe 3 only if the brief's Copy rule line says Data is the product, and 4 only if it says Copies help: under Fork risk scored, Copy-safe is not a gate, and a low score there fails nothing; nor is it one under Private source) and its Red team line reports a finished adversarial pass. If any gated score is below its gate, or the Red team line says pending or not finished, the Verdict value does not start with "Passed" and names what failed.
