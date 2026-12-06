---
sense: ai-coding/output-tokens
lang: en
word: Output tokens
status: ready
see_also: [ai-coding/effort, ai-coding/harness, ai-coding/input-tokens, ai-coding/model, ai-coding/session, ai-coding/token, ai-coding/tool-call, ai-coding/turn]
---
# Output tokens

[Tokens](../token/en.md) the [model](../model/en.md) generates back. Billed at a higher rate than [input tokens](../input-tokens/en.md) — commonly around five times the rate — since they cost more compute to produce.

Everything the model writes counts: the prose you read, the code it emits, [tool calls](../tool-call/en.md), and any extended thinking the model does before answering. That last one surprises people — reasoning tokens are billed as output even when the [harness](../harness/en.md) often doesn't show them to you, and turning up [effort](../effort/en.md) spends more of them.

Output tokens also set the pace of a [session](../session/en.md). The model reads input quickly but generates output one token at a time, so when a [turn](../turn/en.md) feels slow, it's almost always the output being written, not the input being read. A long wait usually means a long answer is coming.

**Usage:**

"The refactor session is burning through credit even though the inputs are small."

"Agent's rewriting whole files instead of patching. Output tokens cost roughly five times the input rate — get it emitting edits and the bill drops."
