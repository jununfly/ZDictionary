---
sense: ai-coding/token
lang: en
word: token
status: ready
see_also: [ai-coding/context-window]
---
# token

The chunk a model actually reads and writes — smaller than a word but not a
character. Text is cut into tokens by a tokenizer before the model ever sees it,
so the [context window](../context-window/en.md), the price, and the speed of a
request are all measured in this unit rather than in words or bytes.

Uncommon strings — identifiers, hashes, base64 — split into far more tokens than
they look like, which is why a short file can be expensive.

**Avoid:** treating "token" as "word". They do not line up, and cost/latency are
counted per token, so the word count will mislead you.

**Usage:**

"How is a tiny JSON blob costing so much?"

"Its key names are unusual, so the tokenizer shredded them — count the tokens,
not the words."
