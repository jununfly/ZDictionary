---
sense: ai-coding/parameters
lang: en
word: Parameters
status: ready
see_also: [ai-coding/context, ai-coding/context-window, ai-coding/inference, ai-coding/knowledge-cutoff, ai-coding/model, ai-coding/next-token-prediction, ai-coding/parametric-knowledge, ai-coding/session, ai-coding/stateless, ai-coding/token, ai-coding/training]
---
# Parameters

The numbers inside a [model](../model/en.md) — often billions of them — tuned during [training](../training/en.md). Everything the model "knows" lives in them. Training sets them; [inference](../inference/en.md) uses them unchanged. Also called _weights_.

Mechanically, the parameters are what turn input into output. [Next-token prediction](../next-token-prediction/en.md) is a giant calculation: the [tokens](../token/en.md) in the [context window](../context-window/en.md) go in, get multiplied through the parameters, and a prediction for the next token comes out. There is no database of facts inside the model, no code lookup table — just these numbers, arranged so that the calculation tends to produce useful output. Facts the model can recite from training, like a standard library API, are [parametric knowledge](../parametric-knowledge/en.md): stored in the parameters, not retrieved from anywhere.

The detail worth internalising is that parameters are frozen after training. Nothing you do in a [session](../session/en.md) changes them — no correction you make, no codebase you show it, no mistake it learns from. Every session runs on the same numbers. This is why the model is [stateless](../stateless/en.md), why its built-in knowledge stops at the [knowledge cutoff](../knowledge-cutoff/en.md), and why anything project-specific has to arrive via [context](../context/en.md) instead. The only way parameters change is more training — which produces, in effect, a different model.

**Usage:**

"Can we fine-tune it on our codebase?"

"That'd update the parameters — different model afterwards. For one project it's almost always cheaper to load the codebase as context than to retrain."
