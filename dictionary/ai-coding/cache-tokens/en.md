---
sense: ai-coding/cache-tokens
lang: en
word: Cache tokens
status: ready
see_also: [ai-coding/harness, ai-coding/input-tokens, ai-coding/model, ai-coding/model-provider, ai-coding/model-provider-request, ai-coding/prefix-cache, ai-coding/session, ai-coding/stateless, ai-coding/system-prompt, ai-coding/tool-result, ai-coding/turn]
---
# Cache tokens

[Input tokens](../input-tokens/en.md) the [provider](../model-provider/en.md) has cached from a previous [model provider request](../model-provider-request/en.md) so it doesn't have to re-process them. When consecutive requests share a prefix, the provider reuses the work via its [prefix cache](../prefix-cache/en.md) and bills the cached portion at a much lower rate. The lever that makes long [sessions](../session/en.md) affordable — without it, every [turn](../turn/en.md) re-pays for the whole history.

The reason this matters is how sessions are billed. The [model](../model/en.md) is [stateless](../stateless/en.md), so every request resends the entire conversation — [system prompt](../system-prompt/en.md), every message, every [tool result](../tool-result/en.md) — as input tokens. By turn fifty, each request carries fifty turns of history, and you'd pay full rate on all of it, every time. The cache changes the maths: tokens the provider has already processed in an identical prefix are billed as cache tokens, often at a tenth of the input rate or less. On a long session, most of what you send is cache tokens, and the bill stays sane.

An example shows when tokens are cached and when they're not. Each letter stands for a block of conversation content; each request sends the conversation so far:

| Request sends | Cached  | Billed at full rate | Why                                               |
| ------------- | ------- | ------------------- | ------------------------------------------------- |
| `AB`          | nothing | `AB`                | First request — nothing to match against          |
| `ABC`         | `AB`    | `C`                 | `AB` is an exact prefix of the previous request   |
| `ABCD`        | `ABC`   | `D`                 | Prefix still intact                               |
| `AXCD`        | `A`     | `XCD`               | An edit changed `B` to `X`; the match fails there |

The cache is fragile in a specific way: it matches exact prefixes. If anything changes earlier in the conversation — the [harness](../harness/en.md) reorders content, a timestamp updates, a file's representation shifts — the cache misses from that point onward and everything after it is billed at full input rate. Caches also expire after a few minutes of inactivity, so a session resumed after a long pause re-pays its history once. When a session's cost jumps without an obvious cause, compare cache tokens to input tokens in the usage report — a broken cache shows up there first.

**Usage:**

"Cost on long sessions is brutal — eight bucks for a refactor."

"Check the cache tokens. If the harness is reordering the system prompt or files between turns, the prefix breaks and you re-pay full input rate every request."
