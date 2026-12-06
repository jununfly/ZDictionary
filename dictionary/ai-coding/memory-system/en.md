---
sense: ai-coding/memory-system
lang: en
word: Memory system
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/clearing, ai-coding/context-pointer, ai-coding/context-window, ai-coding/environment, ai-coding/filesystem, ai-coding/harness, ai-coding/model, ai-coding/secondary-source, ai-coding/session, ai-coding/stateful, ai-coding/stateless, ai-coding/turn]
---
# Memory system

A system that attempts to make an [agent](../agent/en.md) [stateful](../stateful/en.md) across [sessions](../session/en.md). Persists information into the [environment](../environment/en.md) during a session and reloads it into the [context window](../context-window/en.md) at the start of future ones, so the agent carries continuity beyond the user [clearing](../clearing/en.md) the session.

A memory system has two halves. The write path: during a session, the agent records what it learned — a preference you stated, a fact about the project — as files in the environment. The read path: at session start, the [harness](../harness/en.md) loads those files, or an index of them, back into the context window. Many harnesses ship their own memory system — Claude Code's `/memory` is one — but you can also build one yourself: a directory of notes plus an instruction in [AGENTS.md](../agents-md/en.md) to consult it.

The same trade-offs as any always-loaded content apply. Memories accumulate, so most systems load a one-line index and leave the bodies behind [context pointers](../context-pointer/en.md) rather than inlining everything. And memories are [secondary sources](../secondary-source/en.md), so they drift: a fact recorded in March is loaded with equal confidence in June, after the project has moved on. A memory system needs pruning, the same way AGENTS.md does.

**Usage:**

"I keep having to re-tell it I'm on Postgres, not MySQL."

"Wire up a memory system — write what it learns to the [filesystem](../filesystem/en.md) on the first [turn](../turn/en.md), reload it at session start. The [model](../model/en.md) itself is [stateless](../stateless/en.md); the memory layer fakes continuity."
