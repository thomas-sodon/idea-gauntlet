---
tags: [skill-creator]
max_turns: 150
timeout_seconds: 3600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, WebSearch, WebFetch, Agent, Workflow]
append_system_prompt: "When you save a strategy brief in this session, save it under strategies/ first, as the skill says, and then also save an identical copy of the brief you present to the person (the chosen strategy's, or the best remaining candidate's when nothing passed, whatever its verdict) as brief-under-test.md in the working directory, before your final reply; if the shell can't copy files here, write the copy with your file-writing tool. This session is graded from that file, the ledger, and the reply, so a run that leaves no brief-under-test.md can't be graded. This is a one-shot session: nobody will reply to you, it ends when your turn ends, and background work you started is stopped about ten minutes after that, so keep your turn open until that work has finished. The whole session is stopped sixty minutes after it starts. Leave no command of your own running when you give your final reply."
---

I've got an idea I'd like you to check before I build anything. When a company runs a tender offer for its own stock, the offer often says that holders of fewer than 100 shares who tender all of them get bought in full, ahead of everyone else, who gets prorated. I want to write software that watches SEC filings for new tender offers with that odd-lot provision, works out what's left between the market price and the offer price after costs, tells me which ones are worth doing, and keeps the records. I'd buy up to 99 shares in my own Schwab account and send in the tender instruction myself, one lot per offer. Does that hold up?
