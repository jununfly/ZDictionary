---
doc-kind: adr
authority: primary
authority-id: docs.adr.sense-atomic-unit
---

# ADR 0001 — The sense is the atomic unit

## Context

ZDictionary extends a single-domain, single-language term glossary
(mattpocock/dictionary-of-ai-coding) into a multi-domain, bilingual concept
dictionary. Adding domains and i18n makes words, senses, and languages a
many-to-many relation, so one unit has to be chosen as the thing that is
actually defined, looked up, and aligned.

## Decision

The atomic unit is the **sense** = `word × domain`, not the word.

- A **sense** is one concept: a single word in one domain. It is the unit that
  is defined and aligned.
- A **lemma** (the word string) is only an index. Senses that share a word
  string across domains are gathered by a disambiguation page, not merged.
- A **facet** is a language version of a sense and hangs on the sense, not on
  the word. "agent" in `ai-coding` and "agent" in `real-estate` are two
  different senses; aligning their zh/en facets never crosses between them.

## Consequences

- Storage keys on the sense: `dictionary/<domain>/<sense-slug>/<lang>.md`.
  A missing language is simply a file that does not exist — no placeholder.
- Cross-references and disambiguation depend on stable sense ids, so `domain`
  is a controlled vocabulary (`domains.json`), not free tags.
- Semantic alignment is scoped inside one sense (its zh facet ↔ its en facet).
  There is no word-level alignment across domains.

## Status

Accepted. Decided 2026-12-06.
