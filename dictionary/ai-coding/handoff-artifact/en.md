---
sense: ai-coding/handoff-artifact
lang: en
word: Handoff artifact
status: ready
see_also: [ai-coding/agent, ai-coding/clearing, ai-coding/compaction, ai-coding/context, ai-coding/environment, ai-coding/handoff, ai-coding/model, ai-coding/primary-source, ai-coding/secondary-source, ai-coding/session, ai-coding/spec, ai-coding/stateless, ai-coding/ticket]
---
# Handoff artifact

A document used as the carry mechanism for a [handoff](../handoff/en.md) — written to the [environment](../environment/en.md) by one [session](../session/en.md) to be read by another. [Specs](../spec/en.md), [tickets](../ticket/en.md), and plan docs are all handoff artifacts.

The reason to write one: the [model](../model/en.md) is [stateless](../stateless/en.md), so nothing in a session survives [clearing](../clearing/en.md) it. Decisions, constraints, half-finished plans — all gone with the [context](../context/en.md) that held them. The environment persists. Writing the important state into a file moves it somewhere the next session can read it back from.

The artifact is a [secondary source](../secondary-source/en.md) — an account of the session's work, not the work itself. That's what makes it small enough to brief a fresh session, and also why it can mislead one: it records what the writing session believed, and anything it left out or got wrong is invisible to the reader. Where a claim matters, the next session should verify it against the [primary source](../primary-source/en.md) — the code, the tests — rather than inherit it.

A good artifact is written to be read into a session that has zero context. Concrete file paths rather than "the file we discussed". What was decided and why, so the next session doesn't relitigate it. What's done and what's left. It helps to tell the writing session where the artifact is headed: "write a handoff doc for a fresh session that knows nothing about this work".

The alternative carry mechanism is [compaction](../compaction/en.md), which summarises in-memory. The artifact has two advantages: it lives on disk where you can read and correct it before anything depends on it, and it can be reused — the same spec can brief five parallel sessions.

**Usage:**

"How do I split this between the planning [agent](../agent/en.md) and the implementing one?"

"Have the planner write a handoff artifact — file paths, decisions, constraints. The implementer's session opens with a pointer to the artifact and works from it as its brief."
