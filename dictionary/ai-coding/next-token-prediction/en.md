---
sense: ai-coding/next-token-prediction
lang: en
word: Next-token prediction
status: ready
see_also: [ai-coding/agent, ai-coding/context, ai-coding/context-window, ai-coding/hallucination, ai-coding/harness, ai-coding/model, ai-coding/non-determinism, ai-coding/output-tokens, ai-coding/parameters, ai-coding/token, ai-coding/tool-call]
---
# Next-token prediction

What the [model](../model/en.md) actually does. Given a [context](../context/en.md), it samples one next [token](../token/en.md), appends it, and runs again. Every output — a sentence, a [tool call](../tool-call/en.md), a thousand-line file — is built one token at a time. The model has no other mode of operation.

Each step works the same way: the tokens in the [context window](../context-window/en.md) are run through the [parameters](../parameters/en.md), which produce a probability for every token in the vocabulary — this one is very likely next, that one less so. One token is sampled from those probabilities, appended, and the loop runs again with the slightly longer context. That sampling step is why the same prompt produces different output on different runs: [non-determinism](../non-determinism/en.md) is built into the mechanism, not a bug layered on top.

Holding onto this mechanism explains behaviour that otherwise looks strange. The model never checks whether a token is _true_ before emitting it — only whether it's _likely_ — which is the root of [hallucination](../hallucination/en.md). It commits to each token as it goes, so a confident-sounding opening sentence can steer the rest of the answer wrong. And because [output tokens](../output-tokens/en.md) are produced strictly one at a time, generation speed puts a floor on how fast any [agent](../agent/en.md) can work.

**Usage:**

"How does the agent 'decide' to call a tool?"

"It doesn't — it's next-token prediction all the way down. The tool call is just a structured string the [harness](../harness/en.md) parses out of the output stream."
