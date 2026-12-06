---
sense: ai-coding/harness
lang: en
word: Harness
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/compaction, ai-coding/context, ai-coding/context-window, ai-coding/filesystem, ai-coding/model, ai-coding/model-provider-request, ai-coding/session, ai-coding/system-prompt, ai-coding/tool, ai-coding/tool-call, ai-coding/tool-result, ai-coding/turn]
---
# Harness

Everything around the [model](../model/en.md) that turns it into an [agent](../agent/en.md): [tools](../tool/en.md), [system prompt](../system-prompt/en.md), [context-window management](../context-window/en.md), permissions, hooks. **Claude.ai** and **Claude Code** run on the same model but behave differently because their harnesses differ.

The model itself only does one thing: take text in, produce text out. It can't read a file, run a command, or remember the last [turn](../turn/en.md). The harness supplies all of that. It assembles the [context](../context/en.md) for each [model provider request](../model-provider-request/en.md), executes the [tool calls](../tool-call/en.md) the model asks for, feeds the [tool results](../tool-result/en.md) back in, stores the [session](../session/en.md) history, asks you for permission before risky actions, and decides when to [compact](../compaction/en.md). The agent loop — model proposes, harness executes, repeat — is run by the harness.

This matters for diagnosis. When behaviour differs between two products, or between yesterday and today, the model is often not the variable — the harness is. A different system prompt, a different set of tools, a changed permission default, or a new context-management strategy all change behaviour without any change to the model. It also means the harness is where most of your configuration lives: [AGENTS.md](../agents-md/en.md) files, permission settings, and hooks are all instructions to the harness, not the model.

Examples: Claude Code, Cursor, Codex CLI — and Claude.ai, which is a chat harness rather than a coding one.

**Usage:**

"Same model, why is Claude Code editing files and Claude.ai just answering questions?"

"Different harnesses — Claude Code has [filesystem](../filesystem/en.md) tools, a different system prompt, and a permission layer. The model isn't the variable here."
