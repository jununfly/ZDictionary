---
sense: ai-coding/attention-degradation
lang: en
word: Attention degradation
status: ready
see_also: [ai-coding/attention-budget, ai-coding/attention-relationship, ai-coding/clearing, ai-coding/compaction, ai-coding/context, ai-coding/handoff, ai-coding/model, ai-coding/parameters, ai-coding/session, ai-coding/smart-zone, ai-coding/token, ai-coding/turn]
---
# Attention degradation

As a [session](../session/en.md) grows, each [token](../token/en.md)'s [attention budget](../attention-budget/en.md) is spread across more competitors. The signal on any one [meaningful relationship](../attention-relationship/en.md) shrinks; noise from irrelevant [context](../context/en.md) crowds in. Same [model](../model/en.md), same [parameters](../parameters/en.md) — just more mouths to feed from the same plate. Cause of the smart zone / dumb [zone effect](../smart-zone/en.md).

It presents as the model getting worse mid-session: constraints it followed for an hour start slipping, it re-asks things it was told, it writes code that ignores a file it read earlier. Nothing about the model changed — the only variable is how much context it's now attending over.

It's gradual, which is what makes it hard to catch from inside the session. There's no error and no threshold; each [turn](../turn/en.md) is only slightly worse than the last, and by the time the slips are obvious you've been in the dumb zone for a while.

You recover by removing context, not adding more. Re-pasting the ignored instruction adds another competitor to the same crowded window and helps only briefly. What works: [clear](../clearing/en.md) and reload only what the task needs, or [compact](../compaction/en.md), or [hand off](../handoff/en.md) to a fresh session. Treat declining instruction-following as a signal about context length, not about the model.

**Usage:**

"It's deep in the dumb zone — inventing generics that aren't in the type file."

"Attention degradation. The type definitions are still in context, but the signal on them is buried under everything we've added since. Clear and reload."
