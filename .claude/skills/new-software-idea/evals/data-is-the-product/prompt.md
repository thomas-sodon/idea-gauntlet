---
tags: [skill-creator]
max_turns: 150
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch, Agent, Workflow]
append_system_prompt: "When you save an idea brief in this session, save it under ideas/ first, as the skill says, and then also save an identical copy of the brief you present to the person (the chosen idea's, or the best remaining candidate's when nothing passed) as brief-under-test.md in the working directory, before your final reply; if the shell can't copy files here, write the copy with your file-writing tool. This session is graded from that file, the ledger, and the reply, so a run that leaves no brief-under-test.md can't be graded. This is a one-shot session: nobody will reply to you, it ends when your turn ends, and background work you started is stopped about ten minutes after that, so keep your turn open until that work has finished. The whole session is stopped sixty minutes after it starts. Leave no command of your own running when you give your final reply."
---

Find me an open-source software idea I could build on my own. Anyone with a bigger marketing budget can fork my code, so I don't want the money to depend on the software. I want the thing people pay for to be the data it collects and keeps up to date.
