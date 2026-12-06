---
sense: ai-coding/stateful
lang: en
word: Stateful
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/clearing, ai-coding/context, ai-coding/environment, ai-coding/handoff-artifact, ai-coding/harness, ai-coding/memory-system, ai-coding/model, ai-coding/parameters, ai-coding/session, ai-coding/smart-zone, ai-coding/stateless, ai-coding/tool-result, ai-coding/turn]
---
# Stateful

Carries information forward. A [session](../session/en.md) is stateful across [turns](../turn/en.md) — [context](../context/en.md) accumulates as the session runs, which is why long sessions drift into the [dumb zone](../smart-zone/en.md). An [agent](../agent/en.md) can be made stateful across **sessions** by adding a [memory system](../memory-system/en.md) that persists information into the [environment](../environment/en.md) and reloads it at the start of future sessions. The [model](../model/en.md) is never stateful; any apparent continuity is the [harness](../harness/en.md) re-feeding context. Counterpart to [stateless](../stateless/en.md).

Where state lives at each layer:

| Layer       | Stateful?       | How                                                                                                                    |
| ----------- | --------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Model       | Never           | [Parameters](../parameters/en.md) are frozen; it sees only what's in each request                                          |
| Session     | Across turns    | The harness appends every message and [tool result](../tool-result/en.md) to the context                                 |
| Harness     | Across sessions | Memory files, [AGENTS.md](../agents-md/en.md), [handoff artifacts](../handoff-artifact/en.md) — written down, reloaded later |
| Environment | Always          | Files persist whether or not any session is running                                                                    |

Each layer's statefulness is built by re-reading something stored a layer below: the session feels continuous because the harness re-sends the message history to the stateless model, and the agent remembers across sessions because the harness re-loads files from the environment. No state is ever stored in the model itself.

State isn't always wanted. Everything carried forward influences what comes next, so a wrong assumption made early in a session is carried forward too. [Clearing](../clearing/en.md) is the deliberate act of throwing session state away and starting from what's written down.

**Usage:**

"It remembered my preferences from yesterday — does that mean the model learned them?"

"No, the agent's stateful because the harness wrote them to a memory file and reloaded them at session start. The model itself saw nothing of yesterday."
