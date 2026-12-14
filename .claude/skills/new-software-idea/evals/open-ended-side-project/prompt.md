---
tags: [skill-creator]
max_turns: 150
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch, Agent, Workflow]
append_system_prompt: "When you save an idea brief in this session, save it under ideas/ first, as the skill says, and then also save an identical copy of the brief you present to the person (the chosen idea's, or the best remaining candidate's when nothing passed) as brief-under-test.md in the working directory, before your final reply; if the shell can't copy files here, write the copy with your file-writing tool. This session is graded from that file, the ledger, and the reply, so a run that leaves no brief-under-test.md can't be graded. This is a one-shot session: nobody will reply to you, it ends when your turn ends, and background work you started is stopped about ten minutes after that, so keep your turn open until that work has finished. The whole session is stopped sixty minutes after it starts. Leave no command of your own running when you give your final reply."
---

I'm a full-stack TypeScript dev with maybe 10 hours a week for a side project. Can you come up with a software idea for me that's actually new — not another todo app or AI wrapper — and check that nobody's already built it?
