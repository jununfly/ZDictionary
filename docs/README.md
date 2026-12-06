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

Operational agreements (supporting, no authority binding — registered so they
are not unmapped):

- [Issue tracker: GitHub](agreements/agent-workflow/issue-tracker.md)
- [Triage Labels](agreements/agent-workflow/triage-labels.md)
- [Documentation Entry Points](agreements/agent-workflow/domain.md)

References (supporting lookup surfaces):

- [Lookup & i18n fallback rule](references/i18n-lookup.md)

## Categories

Long-lived (durable):

- `zj-adr` — one long-lived decision, its verdict and reasons. In use.
- `designs` — why one option was chosen among alternatives. Adopted, empty.
- `references` — lookup surface for current facts. In use (the i18n
  read/lookup rule). Schema/checker facts are owned by the code in `schema/` and
  `scripts/`, documented by pointer only.
- `agreements` — contracts between parties (the zh↔en alignment contract).
  Adopted, empty.
- `architecture` — what the system now is, once the schema/checker/import
  pipeline is built. Adopted, empty.

Process material (not durable):

- `plans` — work in progress with an end condition. Adopted, empty.
- `zj-retros` — closeout of finished work. Adopted, empty.

Not used: `methods`, `prds`, `benchmarks`, `ontology`.

## Pointer rules

- A fact has exactly one home; every other mention links to it. When a fact
  could sit in two places, the owner is whichever page a reader would blame
  when the fact goes stale.
- Implementation state decides the home: what exists is documented where a user
  would look for it; a decision already taken is durable now (an ADR), but a
  component that does not exist yet stays outside the durable tree until it does.
- `docs-map: docs/README.md` in the root `README.md` names this file as the
  active map. Without that pointer, this default location is used.
