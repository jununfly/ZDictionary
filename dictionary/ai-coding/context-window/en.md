---
sense: ai-coding/context-window
lang: en
word: context window
status: ready
see_also: [ai-coding/token]
---
# context window

The whole of what the model can see on one request, expressed as a fixed budget
of [tokens](../token/en.md). System instructions, the conversation so far, and
every tool result all share this one finite space; anything not in it simply does
not exist to the model.

Because it is bounded and shared, filling it is a trade — load what the task
needs and leave the rest behind a tool call. A near-full window is not the same
as a well-chosen one.
