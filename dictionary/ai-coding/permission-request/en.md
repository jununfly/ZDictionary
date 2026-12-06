---
sense: ai-coding/permission-request
lang: en
word: Permission request
status: ready
see_also: [ai-coding/afk, ai-coding/agent, ai-coding/harness, ai-coding/human-in-the-loop, ai-coding/model, ai-coding/permission-mode, ai-coding/sandbox, ai-coding/session, ai-coding/tool, ai-coding/tool-call, ai-coding/tool-result]
---
# Permission request

What the [harness](../harness/en.md) shows the user before executing a [tool call](../tool-call/en.md) that isn't pre-approved. The [model](../model/en.md) produces a tool call; instead of running it immediately, the harness pauses and asks. Approve and it runs; deny and the harness reports the denial back to the model as a [tool result](../tool-result/en.md). The mechanism by which a harness puts a human in the [loop](../human-in-the-loop/en.md) for risky or sensitive actions.

The lifecycle of a permission request:

| Step | Who     | What happens                                                                            |
| ---- | ------- | --------------------------------------------------------------------------------------- |
| 1    | Model   | Produces a tool call                                                                    |
| 2    | Harness | Checks it against the [permission mode](../permission-mode/en.md) and any saved approvals |
| 3    | Harness | Pre-approved: executes immediately. Otherwise: pauses and shows the request             |
| 4    | User    | Approves once, approves for the rest of the [session](../session/en.md), or denies          |
| 5    | Harness | Executes the call, or sends the denial back as a tool result                            |

Denying a request steers the agent. The model reads the denial like any other tool result and reacts to it — it tries a different approach, or asks what you'd prefer. Most harnesses let you attach a message to the denial, which turns the request into a steering point: "not like that, use the migration script instead" lands exactly when the model is deciding what to do next.

The cost is that every request is a synchronous wait on you. The [agent](../agent/en.md) sits blocked until you answer, which is fine while you're watching and a problem when you're not — an agent that triggers requests constantly can't be left to work [AFK](../afk/en.md). The permission mode is the dial: which calls run freely, which ask first, ideally with a [sandbox](../sandbox/en.md) making it safe to widen the free set.

**Usage:**

"It's been blocked on a permission request for ten minutes — I was in a meeting."

"That's the cost of human-in-the-loop. Pre-approve the safe [tools](../tool/en.md) so the request only fires on the actually-risky calls."
