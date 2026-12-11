---
doc-kind: architecture-overview
authority: supporting
---

# Architecture overview

What ZDictionary **is** as a system today. The *why* behind each choice is not
restated here — decisions live in the ADRs (see the map's Bound authorities),
and per-fact ownership follows the map's pointer rules.

## The system in one paragraph

A content repository whose product is Markdown, held together by a single
failing check. Every term lives as a **sense** = word × domain; each registered
language of that sense is a **facet** file beside a machine-readable manifest.
Nothing enforces the shape by prose instruction — the schema plus
`scripts/check-dictionary.py` do, and CI runs them on every push, so any agent
or human editing the repo is held by the same exit code. On top of that content
tree sits a **thin runtime layer** (ADR 0003): a stateless, per-session stdio MCP
shell (`scripts/zdict-mcp/`) over one git clone, so a Human or Agent can look
terms up and file gated **proposals** as commits on their own actor branch while
they work. Git stays the single source of truth; semantic sign-off and merge
stay the maintainer's human act.

## Components

| Piece | Role | Owns the fact about |
| --- | --- | --- |
| `dictionary/<domain>/<slug>/` | content tree: `sense.json` + `<lang>.md` facets | the definitions themselves |
| `domains.json` | controlled domain vocabulary | which `domain` slugs exist |
| `schema/sense.schema.json`, `schema/facet.schema.json` | per-file shape contract (JSON Schema) | required/enum fields, id patterns |
| `scripts/check-dictionary.py` | the one structural gate; derives sense state (`single-lang`/`pending`/`aligned`) | cross-file rules a per-file schema cannot see |
| `scripts/selftest-check-dictionary.py` | gate-of-the-gate; proves the checker rejects every violation class | checker correctness |
| `scripts/import-matt.py` | vendored en-seed importer (attribution-based; see the README's 早期参考 section) | reproducible upstream sync |
| `scripts/gen-index.py` | derives `index/<word>.md` disambiguation pages | cross-domain homograph navigation |
| `scripts/zdict-mcp/` | the runtime layer: a stdio MCP shell over git (read + gated proposal write) that **reuses** `check-dictionary.py` as its one gate | the local read/propose surface (ADR 0003) |
| `.github/workflows/check.yml` + `.githooks/pre-commit` | runs checker + selftest | enforcement in CI and locally (opt-in hook) |
| `docs/references/i18n-lookup.md` | how a reader picks the right sense and language facet | the lookup/fallback procedure |

## Data flow

```
write sense dir (sense.json + facets)
        │
        ▼
check-dictionary.py ── schema validation (per-file)
        │              └─ structural equality (cross-file, ADR 0002)
        ▼                    derives: single-lang | pending | aligned
   pass? ──no──► fix (the check is the spec)
        │yes
        ▼
gen-index.py (refresh index/ pages)  ──  commit  ──► CI re-runs both gates
```

A sense becomes `aligned` only when its structure matches across facets **and**
a human has filled `alignment.reviewed_by` in `sense.json`. No tool sets that
field — sign-off is a human act, and the checker treats a fabricated one as an
error (e.g. signing off a single-facet sense). The runtime layer preserves this:
a proposal commit **never** carries or sets `reviewed_by`; the gate only checks
structure, and alignment lands only at the maintainer's human merge (ADR 0003).

## Deliberate boundaries

- **No website / static-site generator yet.** `index/` and the content tree are
  build inputs for a site that does not exist yet; that remains out of scope
  until wanted. The **runtime read/propose layer does exist** (ADR 0003) — it is
  a thin local shell, not a hosted service.
- **Content over code — no database, no authoritative server, no new source of
  truth.** The only logic is validation, indexing, and the local MCP shell; all
  of it is Python stdlib and runs on git with no package runtime. The runtime
  adds a **per-session stdio process**, but it is **stateless and never
  authoritative** — it stores nothing of its own and the **git content tree
  remains the single source of truth**. (This re-scopes an earlier, looser
  "no server" wording; the boundary that holds is *no database and no
  authoritative server*, per ADR 0003.)
- **Upstream attribution is a standing boundary.** The vendored en prose is
  attribution-based, not license-granted (upstream has no LICENSE); the
  constraint and the Human's decision are recorded in
  [ADR 0004](../zj-adr/0004-vendored-upstream-attribution.md) and the root README.
- **Process fuel stays out of the durable tree.** The `zj-dp-driven` carrier
  under `docs/plans/dp-driven/` is gitignored; only its promoted decisions
  enter `docs/`.
