---
sense: ai-coding/model
lang: en
word: Model
status: ready
see_also: [ai-coding/agent, ai-coding/context, ai-coding/harness, ai-coding/model-provider, ai-coding/model-provider-request, ai-coding/next-token-prediction, ai-coding/parameters, ai-coding/session, ai-coding/stateless, ai-coding/system-prompt, ai-coding/token, ai-coding/tool]
---
# Model

The [parameters](../parameters/en.md). [Stateless](../stateless/en.md) — does [next-token prediction](../next-token-prediction/en.md) and nothing else. "Claude Opus 4.x" and "GPT-5.x" are models. On its own a model can't do anything agentic; it has to be [harnessed](../harness/en.md).

Models can't read files, run commands, browse the web, or remember yesterday — it takes [tokens](../token/en.md) in and predicts tokens out, once per [model provider request](../model-provider-request/en.md). Everything that feels like an [agent](../agent/en.md) working — choosing [tools](../tool/en.md), reading results, looping until the task is done — is the harness orchestrating many of those predictions in a row.

[Model providers](../model-provider/en.md) ship models in tiers: a large one that's smartest but slow and expensive, and smaller ones that are faster and cheaper but less capable. Picking a tier is a real decision — heavyweight for planning and hard debugging, lightweight for mechanical changes — and harnesses let you switch mid-[session](../session/en.md).

Being strict about the word also sharpens diagnosis. "The model is bad at this" is a specific claim — the same model in a different harness, or with a different [context](../context/en.md), often behaves completely differently. Before blaming the model, check what it was given: most disappointing output traces back to context or harness, not parameters.

**Usage:**

"Should we switch the model from Sonnet to Opus for the planning step?"

"Try it — but the harness is doing most of the lifting on this task. The model swap won't help if the [system prompt](../system-prompt/en.md) and tools are wrong."
