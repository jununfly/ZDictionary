---
sense: ai-coding/permission-mode
lang: en
word: Permission mode
status: ready
see_also: [ai-coding/afk, ai-coding/agent, ai-coding/agent-mode, ai-coding/harness, ai-coding/human-in-the-loop, ai-coding/permission-request, ai-coding/sandbox, ai-coding/session, ai-coding/tool, ai-coding/tool-call]
---
# Permission mode

The permission-gating slice of an [agent mode](../agent-mode/en.md) — which [tool calls](../tool-call/en.md) trigger a [permission request](../permission-request/en.md) and which run automatically. The original purpose of mode systems before [harnesses](../harness/en.md) started bundling behavioral instructions on top.

Harnesses ship a ladder of these modes:

| Mode               | Reads | Writes & shell         | Typical use                                     |
| ------------------ | ----- | ---------------------- | ----------------------------------------------- |
| Read-only / plan   | Auto  | Blocked                | Research, planning, reviewing                   |
| Default            | Auto  | Ask                    | Day-to-day supervised work                      |
| Auto-edit          | Auto  | Edits auto, shell asks | Trusted repos, mechanical changes               |
| "Yolo" / full-auto | Auto  | Auto                   | [Sandboxes](../sandbox/en.md), [AFK](../afk/en.md) runs |

Choosing a rung is a trade between safety and interruption, and both failure modes are felt. Too tight, and you become the bottleneck: the [agent](../agent/en.md) stops every few seconds for harmless reads, you click approve on autopilot, and the approvals stop meaning anything — rubber-stamping is the worst of both worlds, all the interruption with none of the protection. Too loose, and the agent edits files and runs commands you'd have wanted to see first.

The loose end is most defensible inside a sandbox, where the blast radius of a bad [tool](../tool/en.md) call is contained. Outside one, most people settle on auto-approving reads and keeping a [human in the loop](../human-in-the-loop/en.md) for anything irreversible.

**Usage:**

"It paused on every grep — totally killed the AFK run."

"Loosen the permission mode for read-only tools, keep prompting on writes and shell. Most permission requests on a research [session](../session/en.md) are noise."
