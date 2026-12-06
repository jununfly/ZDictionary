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
   python3 scripts/check-dictionary.py
   ```

   (The checker is scaffolded during the build phase; until it exists the docs
   governance check below is the one that is live.)
4. For documentation-system changes (adding categories, retiring pages, resolving
   authority conflicts) run:

   ```sh
   python3 skills/codebase-docs/zj-docs-ontology/scripts/docs_governance.py . --validate
   ```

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
