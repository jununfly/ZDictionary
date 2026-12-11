---
doc-kind: adr
authority: primary
authority-id: docs.adr.upstream-attribution
---

# ADR 0004 — Vendored upstream attribution (no license granted)

## Context

ZDictionary's `dictionary/ai-coding/` `en` facets were seeded by vendoring
[`mattpocock/dictionary-of-ai-coding`](https://github.com/mattpocock/dictionary-of-ai-coding).
That upstream ships **no LICENSE** — its file tree has no `LICENSE` and GitHub
exposes only a `Readme` resource, not a `License`. Absent a license, default
copyright applies ("all rights reserved"): the site is public *to read*, not
licensed for reuse. Whether and how to reuse it is therefore a standing
attribution/legal decision, not an implementation detail.

This record is the durable home for that decision. It absorbs the guardrail that
previously lived only in the gitignored process zone
(`docs/plans/dp-driven/build/guard-license.md`, confirmed 2026-12-06); a tracked
page must not point its live constraint at an untracked file.

## Decision

**Attribution-based import.** The upstream's 72 `en` entries were vendored via
`scripts/import-matt.py` into `dictionary/ai-coding/`, with provenance recorded
in the root `README.md` → **早期参考 / Early references**. zh facets are original
work authored here, **not** translations of the upstream prose. Pilot senses use
original prose, which is license-clean.

Standing boundary — **do not cross without a Human call**:

- **May** reuse the *term list* — names like `token`, `harness`, `compaction` are
  facts/labels, not copyrightable expression.
- **May** cite the repo as the origin of an idea, with attribution and link.
- **May NOT** copy the definition *prose* into `en.md` facets. Verbatim or
  lightly-paraphrased reuse of the upstream wording needs permission or an added
  license.

The build plan's earlier assumption (that importing entries as an `en` seed meant
copying the prose) is **void** under this decision.

## Consequences

- **Residual risk, explicitly accepted:** attribution is credit, not a license
  grant. Upstream is "all rights reserved" absent a LICENSE, so the copied `en`
  prose may still be restricted.
- If a license is later added upstream, or permission is obtained, this ADR and
  the `README.md` attribution line must be upgraded from "attribution" to the
  actual terms.
- The boundary generalizes: **do not** extend the same copying to any other
  unlicensed source without an equivalent Human decision.

## Status

Accepted. Decided 2026-12-06 (as a build-run guardrail); promoted to this durable
ADR on 2026-12-11 during the zdict-runtime closeout, so the constraint outlives
the gitignored process zone it came from.
