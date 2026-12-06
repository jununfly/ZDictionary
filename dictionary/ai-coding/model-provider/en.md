---
sense: ai-coding/model-provider
lang: en
word: Model provider
status: ready
see_also: [ai-coding/agent, ai-coding/harness, ai-coding/inference, ai-coding/input-tokens, ai-coding/model, ai-coding/model-provider-request, ai-coding/output-tokens, ai-coding/parameters, ai-coding/prefix-cache, ai-coding/session, ai-coding/token, ai-coding/turn]
---
# Model provider

Whatever serves a [model](../model/en.md) for [inference](../inference/en.md). Usually a remote service (Anthropic, OpenAI, Google), but can also be local — Ollama, LM Studio, llama.cpp running on your own machine. The [harness](../harness/en.md) doesn't run the model itself; it asks a provider to.

The provider owns the machinery: the [parameters](../parameters/en.md) live on its hardware, and every [model provider request](../model-provider-request/en.md) is the harness sending [tokens](../token/en.md) over the network and getting predictions back. That makes the provider the source of a whole category of problems that get misattributed to the model or the harness — rate limits, degraded capacity, and outages all live here. When the [agent](../agent/en.md) stalls mid-[session](../session/en.md) or errors on every [turn](../turn/en.md), the provider's status page is worth checking before anything else.

The provider also sets the commercial terms: per-token pricing for [input](../input-tokens/en.md) and [output tokens](../output-tokens/en.md), [prefix cache](../prefix-cache/en.md) discounts, and which models are available at all. Note that the provider and the model's maker can be different companies — Bedrock, Vertex, and OpenRouter serve other people's models.

Local providers trade capability for control: the models that fit on your own hardware are far smaller than the frontier ones, but nothing leaves the machine and there's no bill per token.

**Usage:**

"Can we run this offline for the air-gapped client?"

"Swap the model provider to a local one — Ollama or llama.cpp on their box. The harness doesn't care, it just hits a different endpoint."
