---
doc-kind: adr
authority: primary
authority-id: docs.adr.alignment-model
---

# ADR 0002 — Peer originals with structural alignment

## Context

ADR 0001 fixes the sense as the unit that gets aligned. The question left open
is how strictly a sense's language facets (zh, en) must relate. The registration
rule — "log whichever language you have clarified" — means the two facets are
written independently, so alignment cannot mean "one is a translation of the
other."

## Decision

zh and en facets are **peer originals** (either may be written first), aligned
by a two-part rule:

- `aligned` = structural check passes **and** a human has signed off the
  semantic equivalence.
- Structural equivalence is mechanical, so it is enforced by the checker
  whenever a sense has two or more facets: identical required sections, the
  same `see_also` sense-id targets, and each facet's `word` equal to the sense
  manifest's `equivalents[lang]`.
- Semantic equivalence ("词元" means "token" in this domain) cannot be
  computed, so it lives in a human sign-off on the sense manifest
  (`alignment.reviewed_by`), not in prose.

A sense with a single facet is in state `single-lang` — legal, and **not**
reported as un-aligned.

## Consequences

- Alignment is a property of a sense, recorded in `sense.json`; per-facet
  `status` only tracks draft/ready.
- The checker, not an Agent rule file, is what enforces structure — so any
  Agent or human editing the repo is held by the same failing check.
- The cost of peer originals is that semantic drift needs human review to
  catch; the mechanical layer only guarantees the facets have the same shape and
  point at the same senses.

## Status

Accepted. Decided 2026-12-06.
