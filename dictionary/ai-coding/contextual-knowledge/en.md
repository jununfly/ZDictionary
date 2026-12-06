---
sense: ai-coding/contextual-knowledge
lang: en
word: Contextual knowledge
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/ai, ai-coding/attention-budget, ai-coding/context, ai-coding/context-window, ai-coding/hallucination, ai-coding/knowledge-cutoff, ai-coding/memory-system, ai-coding/model, ai-coding/parametric-knowledge, ai-coding/session, ai-coding/token, ai-coding/tool-result]
---
# Contextual knowledge

Facts the [agent](../agent/en.md) can read directly from the [context](../context/en.md) right now — the user's task, files the agent has read in, [tool results](../tool-result/en.md), [AGENTS.md](../agents-md/en.md) content loaded at [session](../session/en.md) start. Counterpart to [parametric knowledge](../parametric-knowledge/en.md): parametric is _recalled_ from the parameters; contextual is _read_ from the [window](../context-window/en.md). [Hallucinations](../hallucination/en.md) are much less common when the agent works from contextual knowledge — the answer is right in front of it, not dredged up from a blurred memory.

Of the two kinds of knowledge, only contextual knowledge is in your control. The parameters are frozen, so the only way to give the [model](../model/en.md) knowledge it lacks — an internal SDK, a library released after the [knowledge cutoff](../knowledge-cutoff/en.md), a decision made yesterday — is to put it in the context. A lot of practical [AI](../ai/en.md) coding work reduces to this: getting the right facts in front of the model at the moment it needs them.

When contextual and parametric knowledge conflict, the contextual usually wins. Paste the current API docs and the model follows them rather than its stale memory of the old API — though the old version can still bleed through, especially deep into a long session. If the agent keeps reverting to an outdated pattern despite the docs being loaded, that's parametric knowledge leaking past the contextual; restating the correction or moving it closer to the work helps.

Unlike parametric knowledge, contextual knowledge costs something to use. Everything loaded into the window spends [tokens](../token/en.md) and competes for the model's [attention budget](../attention-budget/en.md), so loading more is not automatically better — the aim is the relevant facts in the window, not all the facts.

_Reach for this term_ only when contrasting with parametric knowledge; otherwise just say **context**.

**Avoid:** "working memory" — contextual knowledge is what's in the window _now_; a [memory system](../memory-system/en.md) is what gets cross-session content into it. Different scales, don't conflate.

**Usage:**

"Why does it nail the API when I paste the docs and fabricate it when I don't?"

"With the docs in, it's contextual knowledge — reading off the page. Without, it's parametric and the rare endpoints blur."
