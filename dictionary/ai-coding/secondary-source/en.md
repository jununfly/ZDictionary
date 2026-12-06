---
sense: ai-coding/secondary-source
lang: en
word: Secondary source
status: ready
see_also: [ai-coding/agent, ai-coding/compaction, ai-coding/context, ai-coding/context-pointer, ai-coding/context-window, ai-coding/handoff-artifact, ai-coding/memory-system, ai-coding/primary-source, ai-coding/session, ai-coding/subagent]
---
# Secondary source

An account of a [primary source](../primary-source/en.md), one step removed — documentation describing code, a summary describing a transcript, a report describing search results. Cheaper to load into the [context window](../context-window/en.md) than the source it describes, and lossy by construction: whoever wrote it decided what mattered, and whatever they dropped is invisible to a reader who only has the summary.

A lot of [context](../context/en.md) engineering is the manufacture of secondary sources. [Compaction](../compaction/en.md) turns the [session](../session/en.md) history into a summary that seeds the next session. A [subagent](../subagent/en.md) burns its own context on a noisy search and returns a short report. A [handoff artifact](../handoff-artifact/en.md) condenses a session's decisions into a document the next session reads. [Memory systems](../memory-system/en.md) distil what a session learned into notes. Each makes the same trade: fidelity for headroom.

Secondary sources fail in two ways. They're lossy — the compaction summary that lost the schema decision, the report that didn't mention the edge case. And they drift — the primary source changes and the account doesn't follow, so docs describe last quarter's architecture with this quarter's confidence. When an [agent](../agent/en.md) acts on a secondary source that has failed either way, it works confidently from wrong information; the fix is sending it back to the primary source.

Neither failure makes secondary sources a mistake. The context window is finite, and primary sources are expensive; without summaries, reports, and handoff documents, nothing large fits. The skill is knowing which details can survive the loss — and verifying against the primary source when one can't. A well-made secondary source carries a [context pointer](../context-pointer/en.md) back to its original — the summary that names the transcript it came from, the doc that names the file it describes — so when the account isn't enough, the reader can follow the pointer rather than work from the loss.

**Usage:**

"The handoff doc says auth is done, but the new session keeps finding broken token refresh."

"The doc's a secondary source — the last session wrote down what it believed, not what's true. Have the new session run the auth tests and trust the primary source."
