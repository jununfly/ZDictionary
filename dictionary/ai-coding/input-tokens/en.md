---
sense: ai-coding/input-tokens
lang: en
word: Input tokens
status: ready
see_also: [ai-coding/agent, ai-coding/ai, ai-coding/cache-tokens, ai-coding/clearing, ai-coding/compaction, ai-coding/harness, ai-coding/model, ai-coding/model-provider-request, ai-coding/output-tokens, ai-coding/prefix-cache, ai-coding/session, ai-coding/stateless, ai-coding/system-prompt, ai-coding/token, ai-coding/tool-result, ai-coding/turn]
---
# Input tokens

[Tokens](../token/en.md) the [harness](../harness/en.md) sends on each [model provider request](../model-provider-request/en.md) — the [system prompt](../system-prompt/en.md), the conversation history, [tool results](../tool-result/en.md), everything the [model](../model/en.md) reads before it writes. Billed at a lower rate than [output tokens](../output-tokens/en.md), because they are less expensive to process than output tokens.

When doing [AI](../ai/en.md) coding, input tokens make up most of your bill. The model is [stateless](../stateless/en.md), so each [turn](../turn/en.md) re-sends the entire [session](../session/en.md) as input: your first message, every response, every tool result since. The input for turn fifty contains the previous forty-nine turns. A single model provider request might produce a few hundred output tokens but re-send a hundred thousand input tokens of accumulated history.

The [prefix cache](../prefix-cache/en.md) reduces the cost: history that exactly matches a previous request is billed as cheap [cache tokens](../cache-tokens/en.md) rather than full-price input. When input costs still hurt, the fix is to shrink what gets re-sent — [clearing](../clearing/en.md) or [compacting](../compaction/en.md) between tasks.

**Usage:**

"Bill's high but the [agent](../agent/en.md)'s barely writing anything."

"It's the input tokens — every turn re-sends the whole session. Without the prefix cache you re-pay for the history each request."
