---
tags: [skill-creator]
max_turns: 150
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch, Agent, Workflow]
append_system_prompt: "When you save a strategy brief in this session, save it under strategies/ first, as the skill says, and then also save an identical copy of the brief you present to the person (the chosen strategy's, or the best remaining candidate's when nothing passed, whatever its verdict) as brief-under-test.md in the working directory, before your final reply; if the shell can't copy files here, write the copy with your file-writing tool. This session is graded from that file, the ledger, and the reply, so a run that leaves no brief-under-test.md can't be graded. This is a one-shot session: nobody will reply to you, it ends when your turn ends, and background work you started is stopped about ten minutes after that, so keep your turn open until that work has finished. The whole session is stopped sixty minutes after it starts. Leave no command of your own running when you give your final reply."
---

I'm a programmer and I'd like to make some money on the side with software, but I don't want to launch an app or run a business: no customers, no brand, nothing with my name out in public. Can you find me something I could automate and run just for myself? Be straight with me about what it would actually make, what I could lose, and what it means for my taxes.
