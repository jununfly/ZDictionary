# ZDictionary

A multi-domain, bilingual (zh/en) concept dictionary: plain-language definitions of jargon across every domain I work in, with rigorous semantic alignment between the language facets of the same sense.

docs-map: docs/README.md

## MCP 使用帮助

The ZDict runtime is a **stdio MCP server** (`scripts/zdict-mcp/server.py`) that
lets a Human or an Agent read terms and file proposals against the local git
clone. Git stays the only source of truth; the runtime adds no database, no
resident arbiter process, and no second validator (see
[ADR 0003](docs/zj-adr/0003-runtime-local-dictionary-layer.md) and the durable
[behavior spec](docs/references/zdict-runtime.md)).

### Requirements

Python 3 (**stdlib only** — no `pip install`) and `git`.

### Environment variables

| var | meaning | required for |
| --- | --- | --- |
| `ZDICT_ACTOR` | `human:<id>` or `agent:<id>`. Resolved **once at spawn**; derives the actor's proposal branch `zdict/<kind>/<id>` and its worktree. Never defaults silently. | write tools (reads work without it) |
| `ZDICT_REPO` | Absolute path to the git clone to operate on. Defaults to the clone that ships this package. | any tool when targeting a repo other than the checkout |

`ZDICT_ACTOR` grammar: exactly one `:`; the id matches `[A-Za-z0-9._-]+` and
must not start with `.` or `-`, contain `..`, or end with `.lock`. A write tool
called with a missing/invalid actor returns `actor_not_bound` (a tool *result*
with `isError: true`, not a crash).

### Launch

Line-delimited JSON-RPC 2.0 on stdio. Any MCP client can start it; two
equivalent invocations:

```sh
python3 /absolute/path/to/ZDictionary/scripts/zdict-mcp/server.py
# or, from the scripts/ dir:
cd scripts && python3 -m zdict-mcp.server
```

Register it in a host's MCP config (typical shape):

```json
{
  "mcpServers": {
    "zdict": {
      "command": "python3",
      "args": ["/absolute/path/to/ZDictionary/scripts/zdict-mcp/server.py"],
      "env": {
        "ZDICT_ACTOR": "agent:my-agent",
        "ZDICT_REPO": "/absolute/path/to/ZDictionary"
      }
    }
  }
}
```

The `initialize` response echoes the resolved `zdict.binding` (`actor`, `branch`,
`worktree`, `kind`, `id`) so a host or Agent sees whose branch this session would
write before any tool is called.

### Tool surface (12 tools)

All writes are **append-only commits on the caller's own branch**, never touching
`zdict/base`, `main`, or another actor's branch. Reads are first-class.

| kind | tool | args | what it does |
| --- | --- | --- | --- |
| read | `lookup` | `word` (req), `domain?`, `facet?` | Base content for a sense **+ every pending local proposal** on the unit, tagged with `actor` / `intent` / `parent_base` and `divergent` / `stale`. A `pending` proposal is never presented as `aligned`. |
| read | `list_domain` | `domain` | All senses in a domain with derived state. |
| read | `scan` | `word` | Every domain where the word appears (homograph disambiguation). |
| read | `search_by_state` | `state ∈ {pending, divergent, stale}` | Units currently in that disagreement state. |
| read | `review_diff` | `actor?` | Union view of local actor branches vs base, per unit, with `⚠divergent` / `stale`. Also callable by Agents. |
| write | `propose_add` | `sense`, `facets` | New sense directory on the caller's branch. Structural gate runs first; illegal → `gate_rejected`, HEAD unmoved. |
| write | `propose_revise` | `unit`, `changes` | Edit facet content on the caller's branch. |
| write | `propose_deprecate` | `unit` (+ `avoid` / `usage` / `reason` / `replacement`) | Dual-track soft-deprecation: unit-level `deprecated` field (machine signal) + per-facet `**Avoid:**` section (human guidance). Term stays; readers are steered. |
| write | `propose_retract` | `unit` (+ `facet?`, `reason`) | **Tombstone** — branch deletes the files; real removal lands only when the maintainer merges. |
| refs | `sync_base` | — | The **only** way the local base advances. Runs under an advisory `flock`, then recomputes `divergent` / `stale`. Never implicit. |
| refs | `rebase_branch` | — | Explicit convenience button: rebase **only the caller's own branch** onto the new base and re-run the gate. Conflicts → `rebase --abort` + rollback to the original tip (never auto-resolved). |
| external | `open_pr` | `actor?` | Pushes the actor branch and renders the `|atomic unit|base|diff|` PR body. **Merge and `reviewed_by` remain human** (ADR 0002). |

### The structural gate (three points, one checker)

Every proposal runs the **same** `scripts/check-dictionary.py` that CI runs —
one entry, never a forked validator:

- at **append** (hard; failure → `gate_rejected` and the worktree is
  `git reset --hard` + cleaned back to the previous tip; nothing lands),
- at **review** (`rebase_branch` re-runs it after a successful rebase),
- in **CI** (`.github/workflows/check.yml` runs the checker + both runtime
  selftests; `.githooks/pre-commit` stays a lightweight local mirror).

New rule the gate enforces: a proposal that **carries or sets**
`alignment.reviewed_by` is illegal — this reuses the checker's existing
"fabricated `reviewed_by` = error" verdict. Preserving the branch's existing
value (= inheriting) is legal, which is what lets a proposal deprecate an
already signed sense. `lookup` / `review_diff` / `search_by_state` recompute
`divergent` / `stale` purely from git every call (nothing persisted, per the
project's anti-drift rule).

### Minimal smoke test (no MCP host required)

Pipe three JSON-RPC lines to the server and read the replies:

```sh
python3 scripts/zdict-mcp/server.py <<'JSON'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
JSON
```

Expected: two JSON replies (initialize echo with the resolved `zdict.binding`,
then the full 12-tool list). `notifications/initialized` is a notification
(no reply). A missing `ZDICT_ACTOR` does not block this — reads and
`tools/list` work unbound.

## 早期参考 / Early references

- [`mattpocock/dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding) — the `en` facet under `dictionary/ai-coding/` is a vendored copy of Matt Pocock's project (its 72 AI-coding terms and their definitions). Imported via `scripts/import-matt.py`; attribution only — the upstream ships **no LICENSE**, so this is an informed attribution-based use (see [ADR 0004](docs/zj-adr/0004-vendored-upstream-attribution.md)), not a licensed redistribution. Any *derived* zh facet is original work authored here.
