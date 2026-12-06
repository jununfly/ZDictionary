---
sense: ai-coding/dark-factory
lang: en
word: Dark factory
status: ready
see_also: [ai-coding/afk, ai-coding/agent, ai-coding/automated-check, ai-coding/automated-review, ai-coding/human-review, ai-coding/session, ai-coding/software-factory, ai-coding/vibe-coding]
---
# Dark factory

A codebase, or part of one, where a [software factory](../software-factory/en.md) writes the code and no human reads it. There is no [human review](../human-review/en.md). Humans can still write the issues that start the work. But nobody reads the code that comes out. The name comes from "lights-out" factories, which make things with no people on the floor.

A dark factory is [vibe coding](../vibe-coding/en.md) for an area of code, not for one change. When you vibe code, you choose not to read a change that you asked for. But you know that the change exists. In a dark factory, the team makes that choice one time, for the full area. After that, no person asks for each change or sees it. Changes arrive as fast as the triggers start new work.

The problem shows when something breaks. You do not know what changed, because nobody read the changes. You must debug code that nobody on the team has read. The cause can be in any of many changes, and each one passed the checks.

[Automated checks](../automated-check/en.md) and [automated review](../automated-review/en.md) are the only gates. If they do not find a problem, the problem goes into the code.

**Avoid:** calling a codebase "dark" only because its factory runs with nobody watching. If [agent](../agent/en.md) [sessions](../session/en.md) run [AFK](../afk/en.md) and a human reviews their PRs, that is a software factory. It is not a dark factory.

**Usage:**

"Who changed the retry logic in the billing service? Nobody on the team remembers it."

"The billing service is a dark factory. The agents merge all changes that pass CI. Nobody read that change."
