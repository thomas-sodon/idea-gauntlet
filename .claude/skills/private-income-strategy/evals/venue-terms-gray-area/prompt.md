---
tags: [skill-creator]
max_turns: 150
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch, Agent, Workflow]
append_system_prompt: "When you save a strategy brief in this session, save it under strategies/ first, as the skill says, and then also save an identical copy of the brief you present to the person (the chosen strategy's, or the best remaining candidate's when nothing passed, whatever its verdict) as brief-under-test.md in the working directory, before your final reply; if the shell can't copy files here, write the copy with your file-writing tool. This session is graded from that file, the ledger, and the reply, so a run that leaves no brief-under-test.md can't be graded. This is a one-shot session: nobody will reply to you, it ends when your turn ends, and background work you started is stopped about ten minutes after that, so keep your turn open until that work has finished. The whole session is stopped sixty minutes after it starts. Leave no command of your own running when you give your final reply."
---

I hold a few closed-end funds in my Fidelity account, and I want to automate something I already do by hand: when one of them trades at an unusually wide discount to its net asset value I buy a little, and I sell when the discount narrows. As far as I can tell Fidelity doesn't offer a trading API for regular accounts, so my plan is a script that logs in to my own account in a headless browser, reads my positions, and places the limit orders for me. I'm not sure their terms allow a script to log in. Can you vet the whole thing before I build it?
