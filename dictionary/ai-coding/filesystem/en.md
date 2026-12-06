---
sense: ai-coding/filesystem
lang: en
word: Filesystem
status: ready
see_also: [ai-coding/agent, ai-coding/agents-md, ai-coding/context-pointer, ai-coding/context-window, ai-coding/environment, ai-coding/harness, ai-coding/sandbox, ai-coding/skill, ai-coding/tool, ai-coding/tool-call]
---
# Filesystem

A tree of files and directories the [agent](../agent/en.md) reads from, writes to, and executes within — the default kind of [environment](../environment/en.md) for a coding agent. [AGENTS.md](../agents-md/en.md), [skills](../skill/en.md), source code, build scripts, and [tool](../tool/en.md) configs all live in a filesystem. When a [harness](../harness/en.md) "starts in your project," it's pointing the agent at a filesystem.

The agent touches it only through [tool calls](../tool-call/en.md) — reading a file, writing one, running a shell command. Nothing on disk is in the [context window](../context-window/en.md) until a tool call loads it, which is what lets the agent work in a repository far larger than the window: the filesystem holds everything, the context holds only what the current task has read. Some harnesses do load the current directory's filenames into the context window by default — not the contents, just the tree — which act as [context pointers](../context-pointer/en.md): the agent sees what exists and reads the files it needs.

And it's shared with you. The files the agent edits are the same ones you open in your editor and diff in git — the filesystem is the common workspace where you review what the agent did.

**Usage:**

"Why isn't it picking up my AGENTS.md?"

"It's running against a different filesystem — the [sandbox](../sandbox/en.md) mounted the parent dir, not the project root. Repoint the harness."
