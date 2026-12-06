---
sense: ai-coding/dx
lang: en
word: DX
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/ax, ai-coding/context-window, ai-coding/environment, ai-coding/session, ai-coding/stateful, ai-coding/stateless, ai-coding/tool-result]
---
# DX

Developer experience — how easy a codebase and its toolchain make it for humans to do good work. Good DX is fast feedback, clear error messages, documentation that answers the question you actually have, and setup that works on the first try. The term long predates AI coding; it's in this dictionary mainly as the contrast for [AX](../ax/en.md).

DX is the interaction between the human and the codebase — nothing more. The main difference between the two audiences is that humans are [stateful](../stateful/en.md) and agents are [stateless](../stateless/en.md). A human learns the codebase once and carries that knowledge into every day after, which is why poor DX is survivable: they route around slow CI by batching their pushes, around missing docs by asking in Slack once, around confusing structure by remembering where things live. The workarounds accumulate, and a team ends up productive in a codebase that fights them.

[Agents](../agent/en.md) face the same codebase with none of that accumulation. Stateless across [sessions](../session/en.md), an agent re-learns the codebase from scratch every time — it benefits from the fast test suite and the clear error messages, but anything it figured out yesterday is gone unless it was written into the [environment](../environment/en.md), which the agent only perceives through [tool results](../tool-result/en.md). That's the gap AX names: the parts of DX that survive when the developer is an agent, plus concerns humans don't have, like keeping the [context window](../context-window/en.md) free.

The overlap means DX investment often improves AX for free — strict types, fast tests, and predictable structure help both. The divergence means it doesn't always: a beautiful onboarding doc helps a human for a week and an agent not at all unless it's reachable from [AGENTS.md](../agents-md/en.md).

**Usage:**

"Our DX is fine — new hires are productive in a week."

"Productive because someone sits with them for that week. The agent doesn't get that week; check the AX separately."
