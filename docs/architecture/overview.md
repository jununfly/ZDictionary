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
or human editing the repo is held by the same exit code.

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
error (e.g. signing off a single-facet sense).

## Deliberate boundaries

- **No runtime/website yet.** `index/` and the content tree are build inputs;
  a static-site generator is out of scope until wanted.
- **Content over code.** The only logic is validation/indexing; there is no
  server, database, or package runtime beyond Python stdlib.
- **Upstream attribution is a standing boundary.** The vendored en prose is
  attribution-based, not license-granted (upstream has no LICENSE); the
  constraint and the Human's decision are recorded in
  `docs/plans/dp-driven/build/guard-license.md` and the root README.
- **Process fuel stays out of the durable tree.** The `zj-dp-driven` carrier
  under `docs/plans/dp-driven/` is gitignored; only its promoted decisions
  enter `docs/`.
