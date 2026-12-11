---
doc-kind: architecture-map
authority: primary
authority-id: docs.map
---

# Documentation map

The index of ZDictionary's documentation: which page owns which bounded question.
It holds pointers, never prose.

## Bound authorities

Each entry links to a page that exists, and binds that page to one authority-id.
A category gains its first entry when its first page lands (lazy category
creation). Entries are added as decisions and durable docs are written, not
before.

- [ADR 0001 — The sense is the atomic unit](zj-adr/0001-sense-is-the-atomic-unit.md)
  role: primary
  authority-id: docs.adr.sense-atomic-unit
- [ADR 0002 — Peer originals with structural alignment](zj-adr/0002-peer-originals-with-structural-alignment.md)
  role: primary
  authority-id: docs.adr.alignment-model
- [ADR 0003 — Runtime local dictionary layer over git](zj-adr/0003-runtime-local-dictionary-layer.md)
  role: primary
  authority-id: docs.adr.runtime-local-dict
  status: Accepted (runtime layer landed; overview.md/AGENTS.md updated to match)
- [ADR 0004 — Vendored upstream attribution (no license granted)](zj-adr/0004-vendored-upstream-attribution.md)
  role: primary
  authority-id: docs.adr.upstream-attribution
  status: Accepted (promoted from the build-run guardrail at zdict-runtime closeout)

Operational agreements (supporting, no authority binding — registered so they
are not unmapped):

- [Issue tracker: GitHub](agreements/agent-workflow/issue-tracker.md)
- [Triage Labels](agreements/agent-workflow/triage-labels.md)
- [Documentation Entry Points](agreements/agent-workflow/domain.md)

References (supporting lookup surfaces):

- [Lookup & i18n fallback rule](references/i18n-lookup.md)
- [ZDict runtime spec](references/zdict-runtime.md)

Architecture (supporting — what the system is, not why):

- [Architecture overview](architecture/overview.md)

Closeout evidence (supporting — record of a finished run, not a decision):

- [zdict-runtime closeout record](evidence/zdict-runtime-closeout.md)
- [zdict-runtime process summary](evidence/zdict-runtime-process-summary.md)
- [zdict-runtime metrics report](evidence/zdict-runtime-metrics.md)

## Categories

Long-lived (durable):

- `zj-adr` — one long-lived decision, its verdict and reasons. In use
  (0001 sense-atomic-unit, 0002 alignment-model, 0003 runtime-local-dict,
  0004 upstream-attribution [Accepted]). This is where every "why we
  chose X" fact lives.
- `references` — lookup surface for current facts. In use (the i18n read/lookup
  rule). Schema/checker facts are owned by the code in `schema/` and `scripts/`,
  documented by pointer only.
- `agreements` — contracts between parties. In use (agent-workflow: issue
  tracker, triage labels, documentation entry points). The zh↔en alignment
  contract is a decision, so it lives in `zj-adr` (0002), not here.
- `architecture` — what the system now is. In use (the overview page).
- `evidence` — durable record of a finished `zj-dp-driven` run (closeout + process-summary +
  metrics). In use (`zdict-runtime`). Where a closeout record is a one-run account, the adopted
  `zj-retros` category remains the intended long-term home for reflective retrospectives; naming
  is reconciled in a later knowledge pass.

Process material (not durable):

- `plans` — work in progress with an end condition. In use (the `zj-dp-driven`
  process zone under `docs/plans/dp-driven/`, gitignored — carrier fuel, never a
  durable page).
- `zj-retros` — closeout of finished work. Adopted, lazy (filled at a closeout).

Not used: `designs` (every design rationale here is a long-lived decision and
belongs in `zj-adr`; a second "why" bucket would give the same fact two homes),
`methods` (operating steps belong in `AGENTS.md`, which agents actually load),
`prds`, `benchmarks`, `ontology`.


## Pointer rules

- A fact has exactly one home; every other mention links to it. When a fact
  could sit in two places, the owner is whichever page a reader would blame
  when the fact goes stale.
- Implementation state decides the home: what exists is documented where a user
  would look for it; a decision already taken is durable now (an ADR), but a
  component that does not exist yet stays outside the durable tree until it does.
- `docs-map: docs/README.md` in the root `README.md` names this file as the
  active map. Without that pointer, this default location is used.
