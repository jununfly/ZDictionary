---
sense: ai-coding/autocompact
lang: en
word: Autocompact
status: ready
see_also: [ai-coding/agent, ai-coding/compaction, ai-coding/context-window, ai-coding/handoff-artifact, ai-coding/harness, ai-coding/model, ai-coding/session, ai-coding/turn]
---
# Autocompact

[Compaction](../compaction/en.md) triggered automatically by the [harness](../harness/en.md) when the [context window](../context-window/en.md) approaches full.

The harness watches how full the context window is. When it crosses a threshold — often around 80% — it pauses, asks the [model](../model/en.md) to summarise the [session](../session/en.md) so far, and seeds a fresh session with the summary. Work then continues as if nothing happened.

Except something did happen. Compaction is lossy, and autocompact is lossy at a moment you didn't choose. A manual compact happens at a phase boundary, when you can tell the model what to preserve. Autocompact fires mid-task, whenever the threshold is hit — possibly halfway through a refactor, with the summary deciding for itself which of your decisions were worth keeping. The classic symptom: the [agent](../agent/en.md) carries on confidently but has quietly forgotten a constraint you established an hour ago, and you only notice when its work starts contradicting it.

The defence is to not let it fire. Watch the context indicator and compact manually at a natural boundary, or write decisions into a plan doc or [handoff artifact](../handoff-artifact/en.md) on disk, where no summary can lose them. Most harnesses also let you customise the buffer — moving the threshold earlier or later, or turning autocompact off entirely — so you can tune how much headroom you keep before it fires.

**Usage:**

"It doesn't seem to remember what we decided about the schema earlier."

"Autocompact fired between [turns](../turn/en.md) — the early decisions got summarised and we must have lost something. Reload the plan doc, or compact manually next time so you control what gets kept."
