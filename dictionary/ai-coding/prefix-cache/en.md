---
sense: ai-coding/prefix-cache
lang: en
word: Prefix cache
status: ready
see_also: [ai-coding/cache-tokens, ai-coding/harness, ai-coding/input-tokens, ai-coding/model-provider, ai-coding/model-provider-request, ai-coding/session, ai-coding/system-prompt, ai-coding/token, ai-coding/turn]
---
# Prefix cache

The [provider](../model-provider/en.md)-side store that lets consecutive [model provider requests](../model-provider-request/en.md) skip re-processing a shared prefix. When the start of a request matches the start of a recent one — same [system prompt](../system-prompt/en.md), same history up to some point — the provider reuses its prior work and bills those [tokens](../token/en.md) as [cache tokens](../cache-tokens/en.md) at a much lower rate.

The cache pays off because sessions grow append-only. Every request re-sends the whole history as [input tokens](../input-tokens/en.md) (see that entry for why), and in a normal [session](../session/en.md) the history only changes at the end — each request is the previous one plus a few new messages. The provider processes the long shared beginning once, stores the result, and picks up from where the prefix ends. Without the cache, a 50-[turn](../turn/en.md) session would pay to re-process turn one fifty times.

Caches also expire. How long an entry stays warm varies per model provider — typically minutes, not hours. Leave a session idle past the window and the next request rebuilds the prefix at full price once before caching resumes. This is mostly a [harness](../harness/en.md) builder's concern; as a user, the visible effect is that requests after a long pause cost more than the ones before it.

**Usage:**

"Why did the bill spike halfway through the session?"

"Harness started injecting the current time into the system prompt every turn. Prefix cache breaks at the first changed token, so every request after that billed at full rate."
