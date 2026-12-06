---
sense: ai-coding/system-prompt
lang: en
word: System prompt
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/harness, ai-coding/input-tokens, ai-coding/model, ai-coding/model-provider-request, ai-coding/prefix-cache, ai-coding/session, ai-coding/token, ai-coding/tool, ai-coding/turn]
---
# System prompt

The instructions the [harness](../harness/en.md) prepends to every [model provider request](../model-provider-request/en.md) — the [agent](../agent/en.md)'s standing brief: who it is, how to behave, which [tools](../tool/en.md) it can call, what conventions to follow. Usually stable across a [session](../session/en.md).

The system prompt is written by the harness vendor, not by you, and in coding harnesses it's big — often tens of thousands of [tokens](../token/en.md) of behavioural rules, tool descriptions, and edge-case handling, all paid as [input tokens](../input-tokens/en.md) on every [turn](../turn/en.md). Your own standing instructions ride along with it: files like [AGENTS.md](../agents-md/en.md) are loaded next to the system prompt at the start of the session, so the [model](../model/en.md) reads the vendor's brief and yours together before it ever sees your message.

Because it's identical on every request, it forms the start of the [prefix cache](../prefix-cache/en.md) — which is part of why harnesses keep it fixed for a whole session rather than editing it as they go.

Models are trained to prioritise the system prompt over user messages. So when an agent insists on a convention you never asked for, or formats output in a way you can't shake, it's usually obeying its system prompt — and your message is losing the argument. Some harnesses are customisable: they give you full access to the system prompt, so you can read what the agent is actually being told and change it.

**Usage:**

"Two harnesses, same model, totally different behavior on the same prompt."

"Different system prompts. One's tuned for terse code edits, the other for explaining — that's where the divergence lives, before your message even arrives."
