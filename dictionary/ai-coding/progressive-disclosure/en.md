---
sense: ai-coding/progressive-disclosure
lang: en
word: Progressive disclosure
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/attention-budget, ai-coding/context, ai-coding/context-pointer, ai-coding/harness, ai-coding/input-tokens, ai-coding/session, ai-coding/skill, ai-coding/token, ai-coding/turn]
---
# Progressive disclosure

Loading only the [context](../context/en.md) an [agent](../agent/en.md) needs right now, with [context pointers](../context-pointer/en.md) to the rest. Borrowed from UI design, where it means showing users only the controls relevant to their current task and hiding the rest behind a click.

The technique exists because context is a cost twice over. Every [token](../token/en.md) loaded up front is billed as [input tokens](../input-tokens/en.md) on every [turn](../turn/en.md), and every token spends [attention budget](../attention-budget/en.md) whether the agent needs it or not. An [AGENTS.md](../agents-md/en.md) stuffed with the full style guide, deployment runbook, and database conventions makes the agent worse at all of them — the instructions that matter for the current task are diluted by the ones that don't. The tell is an agent that ignores rules you know are in its context: they're in there, but buried.

Progressive disclosure inverts this. Keep the always-loaded layer small — a sentence per topic and a pointer to where the detail lives. The agent reads the style guide when it's writing a component, the deployment runbook when it's deploying, and neither when it's fixing a test. [Skills](../skill/en.md) are the pattern built into the [harness](../harness/en.md): a short description loaded every [session](../session/en.md), the full instructions only when triggered.

**Usage:**

"Should I dump the entire style guide into AGENTS.md?"

"No — progressive disclosure. Reference the style guide as a skill the agent loads when it actually needs to write a component. AGENTS.md pays the token cost every turn."
