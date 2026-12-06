---
sense: ai-coding/context-window
lang: en
word: Context window
status: ready
see_also: [ai-coding/attention-budget, ai-coding/clearing, ai-coding/compaction, ai-coding/harness, ai-coding/memory-system, ai-coding/model, ai-coding/model-provider-request, ai-coding/session, ai-coding/system-prompt, ai-coding/token, ai-coding/tool-call, ai-coding/tool-result]
---
# Context window

Everything the [model](../model/en.md) sees on each [model provider request](../model-provider-request/en.md). Finite, model-specific, and the _only_ surface through which the model perceives anything.

It's a single sequence of [tokens](../token/en.md): the [system prompt](../system-prompt/en.md), the conversation so far, every [tool result](../tool-result/en.md) the [harness](../harness/en.md) has fed back in. If something is in that sequence, the model can use it; if it isn't, the model doesn't know it exists — not your codebase, not the file you edited yesterday, not the instruction you gave three sessions ago. Anything outside the window has to be brought in, usually via a [tool call](../tool-call/en.md), before it can affect anything.

Finite means it fills up. Every turn appends more — your messages, the model's responses, tool results — and a long [session](../session/en.md) will eventually hit the limit, forcing [compaction](../compaction/en.md) or [clearing](../clearing/en.md). It also means everything in the window competes: each token you load is one less available for the rest, and content you didn't need still occupies the model's [attention](../attention-budget/en.md). The practical stance is to treat the window as a budget — load what the task needs, leave the rest out.

**Avoid:** "memory" — the context window is working state and doesn't persist across sessions. [Memory](../memory-system/en.md) is a separate concept layered on top.

**Usage:**

"Can I just paste the whole monorepo into the prompt?"

"The context window's 200k tokens — that's maybe a fifth of the repo. Pick the files the task touches, leave the rest behind a tool call."
