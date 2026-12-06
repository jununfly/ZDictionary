docs-map: docs/README.md

# AGENTS.md

ZDictionary is a multi-domain, bilingual (zh/en) concept dictionary. The atomic
unit is the **sense** (word × domain); each sense holds per-language **facets**
(`en.md`, `zh.md`) plus a `sense.json` manifest. See the ADRs for the two
settled decisions before changing the shape.

This file is the agent-agnostic entry point. It does not encode the rules — the
schema and the checker do. Edit `dictionary/**` and the docs, then run the
check; every agent (Claude Code, Codex, Cursor, or a human) is held by the same
failing check.

## How to work here

1. Before exploring, read the documentation map below and the accepted ADRs that
   apply to your change.
2. Make content changes under `dictionary/<domain>/<sense>/` and long-lived docs
   under `docs/<category>/`.
3. Run the validator after editing; treat a non-zero exit as your own failure:

   ```sh
   python3 scripts/check-dictionary.py        # content gate: dictionary is clean
   python3 scripts/gen-index.py               # refresh index/<word>.md disambiguation
   python3 scripts/selftest-check-dictionary.py  # gate-of-the-gate (CI runs all three)
   ```

   The checker derives sense state (`single-lang` / `pending` / `aligned`) and is
   the only authority for it. Never set `sense.json.alignment.reviewed_by` yourself
   to force `aligned` — semantic sign-off is a human act (ADR 0002).
4. For documentation-system changes (adding categories, retiring pages, resolving
   authority conflicts) run the docs governance check:

   ```sh
   python3 skills/codebase-docs/zj-docs-ontology/scripts/docs_governance.py . --validate
   ```

## Layout & tools (single homes)

- `domains.json` — the controlled domain vocabulary. A sense's `domain` must be a
  slug here; the checker rejects paths outside it.
- `schema/sense.schema.json`, `schema/facet.schema.json` — the per-file shape
  contract. The checker is a subset engine over these; widen a rule in the schema,
  not in prose.
- `scripts/check-dictionary.py` — the one structural gate (also derives sense state).
- `scripts/gen-index.py` — writes `index/<word>.md` disambiguation pages (derived, committed).
- `docs/references/i18n-lookup.md` — the read / facet-fallback rule.

## Agent skills

### Issue tracker

GitHub Issues, via the `gh` CLI. See `docs/agreements/agent-workflow/issue-tracker.md`.

### Triage labels

The five canonical roles map to same-named labels (`needs-triage`, `needs-info`,
`ready-for-agent`, `ready-for-human`, `wontfix`). See
`docs/agreements/agent-workflow/triage-labels.md`.

### Documentation and agreements

`docs/README.md` is the active map. See
`docs/agreements/agent-workflow/domain.md`.

## Settled decisions

- [ADR 0001 — The sense is the atomic unit](docs/zj-adr/0001-sense-is-the-atomic-unit.md)
- [ADR 0002 — Peer originals with structural alignment](docs/zj-adr/0002-peer-originals-with-structural-alignment.md)
