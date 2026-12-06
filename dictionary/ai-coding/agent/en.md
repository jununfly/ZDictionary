---
sense: ai-coding/agent
lang: en
word: agent
status: ready
see_also: [ai-coding/context-window]
---
# agent

A model placed inside a harness that gives it tools, instructions, and a
[context window](../context-window/en.md), so it can take turns and act — not
just answer. Claude Code, Cursor and the like are agents; the model alone is not.

The useful habit is to keep "agent" and "model" separate: when behaviour changes
without the model changing, it was the harness around the agent that moved.
