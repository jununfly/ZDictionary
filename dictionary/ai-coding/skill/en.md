---
sense: ai-coding/skill
lang: en
word: Skill
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/context, ai-coding/context-pointer, ai-coding/context-window, ai-coding/environment, ai-coding/harness, ai-coding/progressive-disclosure, ai-coding/session, ai-coding/token, ai-coding/tool, ai-coding/turn]
---
# Skill

A teachable capability bundled as a unit — instructions and resources for doing one task well, kept in the [environment](../environment/en.md) until a [context pointer](../context-pointer/en.md) pulls it into the [context window](../context-window/en.md) for the task at hand. The unit of [progressive disclosure](../progressive-disclosure/en.md) in a [harness](../harness/en.md).

Skills are an open standard, defined at [agentskills.io](https://agentskills.io) — originally developed by Anthropic and since adopted by most major harnesses, so a skill written once works across them. The format is a folder containing:

- A `SKILL.md` file — metadata (a name and description, at minimum) plus the instructions themselves
- Optionally, scripts the [agent](../agent/en.md) can run
- Optionally, templates and reference material the instructions point to

Only the name and description sit in [context](../context/en.md) by default. When the agent's task matches, it loads the rest. Until then, the skill takes up almost no room — a sentence or two of [tokens](../token/en.md), however large its full instructions are.

This distinguishes skills from [AGENTS.md](../agents-md/en.md), which is loaded into every [session](../session/en.md) regardless of the task. A skill is read when a particular kind of work comes up — releasing, scaffolding a new service, writing a migration — and ignored the rest of the time.

**Avoid:** "[tool](../tool/en.md)" — a tool is what the agent _calls_; a skill is instructions it _reads_.

**Usage:**

"Where should I put the deploy runbook?"

"As a skill — the agent loads it only when the task involves deploys. In AGENTS.md it'd burn tokens on every [turn](../turn/en.md) for something we use weekly."
