---
doc-kind: closeout-record
status: final
run: zdict-runtime
destination: 落地 ZDict 运行时本地词条层 (spec #1 / ADR 0003)
closed_at: 2026-12-10 16:30:49
authority-id: docs.evidence.zdict-runtime-closeout
---

# Closeout record — zdict-runtime DP run

The durable account of closing the `zj-dp-driven` run that delivered the ZDict runtime
local-dictionary layer. Process state lived in a gitignored SQLite carrier
(`docs/plans/dp-driven/zdict-runtime/`); this page and its sibling exports are what persists
after the carrier is deleted.

## Completion

- `complete-check`: **is_complete = true** — all 10 tasks (`task0`–`task9`) terminal.
- 25 tickets, 4 findings, 32 cross-plan `blocks` edges, 0 guardrails.
- §9 double-entry reflow audit: 29 items, 0 violations (100%).
- Commits on `feat/zdict-runtime` (local, PR-only): `ff48e7c` (#6 gate seam) ·
  `d993440` (#12 retract tool) · `a7d641c` (#19 rebase tool) · `28d9d7c` (task8 docs/CI) ·
  `72663a5` (#23 single-seam harness) · `3a6a9f2` (#24 reviewed_by seams).

## Finding disposition

Four `kind=observation` findings, all **disposed to `已完成`** (boundary facts honored by the
landed implementation + tests; membership stripped from every plan):

- **F0** reviewed_by is human-only → enforced by the checker rule + `selftest-zdict-worktree.py`
  `tk24` (tree-level strict tool vs append precheck vs CI/base legality).
- **F1** no DB / no authoritative server / git sole SoT → ADR 0003 + `overview.md` narrowing.
- **F2** base advances only via explicit `sync_base` → `sync.py` flock critical section.
- **F3** proposals are append-only, never overwrite → per-actor worktree + `propose_*` commits.

No guardrail findings exist, so nothing required promote-to-decision-record; their content is
already carried by ADR 0003.

## Governance decision (carrier .md corpus)

Per this repo's docs map, `docs/plans/dp-driven/` is gitignored "carrier fuel, never a durable
page"; durable content "lands under docs/" only via a promoted page. Decision for each carrier md:

| carrier md | terminal state | where the durable value lives |
| --- | --- | --- |
| `tickets.md` | extract-then-discard | ticket outcomes are in git history + this record + `docs/references/zdict-runtime.md` |
| `findings/F0`–`F3.md` | extract-then-discard | ADR 0003 (+ its Decision ledger), `docs/references/zdict-runtime.md`, and the `tk24`/`tk6`/`tk12`/`tk19` tests |

Route chosen: **promote the closeout record + process-summary + metrics to durable under
`docs/evidence/`; delete the SQLite carrier + its sidecars/views; leave the carrier `.md` on disk
(gitignored, unreferenced) — no whole-directory wipe.** This preserves "过程即燃料": only the
referenced durable markdown persists.

> **Update (2026-12-11):** the subsequent `review-process-material` pass (see the disposition
> section below) removed the on-disk carrier `.md` too, and extracted the plan docs
> (`spec.md` / `design-overview.md`) into their durable homes. The carrier `tickets.md` /
> `findings/F0–F3.md` content is triple-covered (git history + process-summary + ADR 0003), so their
> removal loses nothing durable.

## Mechanical gate trail

The `.governed.json` marker (consumed by `closeout delete`) records:
- `corpus` — the carrier-dir `.md` still on disk at closeout (advisory cross-check baseline);
- `audit_ref` — this page + `zdict-runtime-process-summary.md` + `zdict-runtime-metrics.md`.

## Ontology pass — plan-of-record (issued, not signed off)

`docs_governance.py --proposal --topic zdict-runtime --emit-checklist` was run (from the
ZAgentic repo checkout; see note below on bundle version skew). Exit 0; it emitted the
plan-of-record, sanitized copies stored alongside this file:
`zdict-runtime-ontology-checklist.json` (confirmation_id `683d8d94…`) and
`zdict-runtime-ontology-proposal.json`.

What the pass actually established:
- `diagnostics: []`, `mutations: []` — no hard structural errors at emit time.
- `graph_snapshot` binds every map page; the three `docs/evidence/` pages appear as supporting
  (role/authority-id null), matching the agreements/references style — so the map registration is
  structurally valid (plain supporting links do not need inline binding).
- Checklist has 6 steps (1–5 + `action-1`), **all `pending`**.

Two honest reasons this is NOT a green "complete" pass:
1. **Step 5 requires the `architecture-validator.txt` witness** produced by `/zj-docs-architecture`
   (`architecture_witness: not-declared`, fingerprint null). That skill was not run here, so the
   witness is legitimately absent. Dropping a placeholder to force green is exactly the
   self-attestation the design forbids — not done.
2. **`action-1` = `review-process-material`** lists 16 targets (the stale `dp-driven/build/` run
   zone, the `zdict-runtime` carrier md, plus `design-overview.md` / `spec.md`). Its clause requires
   a Human to confirm each durable extraction and each deletion candidate — which was done, and the
   pass was executed on 2026-12-11 (see the disposition section below).

Bundle version skew: the skill-discovery install copy was `docs_governance.py` = 1540 lines and its
path rotated away between sessions; this pass ran the repo checkout copy = 1975 lines (repo ahead of
the installed snapshot). Noted as a separate consistency observation, not acted on.

## Limitations & correction (stated honestly)

- **Correction (post-hoc):** an earlier note claimed the `zj-docs-ontology` validator was only in
  the external ZAgentic repo and therefore "not runnable here". That was wrong — the validator
  ships **with the installed skill bundle**
  (`…/skills/000000000012/zj-docs-ontology-…/scripts/docs_governance.py`, 1540 lines, plus
  `validate_ontology_model.py` and `check_gate.py`). The mistake was a search-location error:
  looking inside the ZDictionary repo tree instead of resolving the tool through the installed skill.
- `docs_governance.py --validate .` was subsequently run (read-only). It confirms the map
  registration is valid — all three `docs/evidence/` pages resolve as live `map_links`. Two
  diagnostics surfaced, both permitted / advisory: `EXEC_CHECKLIST_NOT_DECLARED` (a `--validate`
  run without a `--topic` is an inventory, not a signed-off full governance pass) and
  `PRESET_DIVERGENCE` (the repo omits several canonical long-lived categories — allowed).
  A full signed pass would use `--proposal --topic zdict-runtime --emit-checklist`.
- The repo map's adopted closeout category is `zj-retros`; this run followed the standing
  project precedent of `docs/evidence/`. Naming can be reconciled in a later knowledge pass.

## Review-process-material disposition (executed 2026-12-11)

The ontology checklist's `action-1` (`review-process-material`) was executed after Human
per-item confirmation. Outcome by group:

- **`zdict-runtime` plan docs → extracted then retired.** `spec.md` durable sections promoted to
  `docs/references/zdict-runtime.md`; the non-duplicative residue of `design-overview.md`
  (Q1–Q22 ledger + rejected-alternatives) folded into ADR 0003 (§3 glossary and §7 v2 were already
  covered by ADR 0003). Both plan files then removed (recoverable — they are gone from the working
  tree, never committed on any durable path). Committed code refs to them collapsed to a single
  "ADR 0003" anchor.
- **`zdict-runtime` carrier md removed.** `tickets.md` and `findings/F0–F3.md` deleted (gitignored,
  Trash-recoverable). Their value lives in git history + `zdict-runtime-process-summary.md` + ADR 0003.
- **`build/` (a *different*, never-closed run — "ZDictionary 一期", 2026-12-06).** Its guardrails were
  dispositioned individually:
  - `guard-license.md` → promoted to **ADR 0004** (the tracked README/overview cited this gitignored
    file as the detailed record of a live boundary — a latent dangling pointer, now fixed).
  - `guard-single-lang.md` → deleted; its rule ("single facet = `single-lang`, legal") is already
    authoritative in ADR 0002.
  - `guard-signoff.md` → deleted; a pure pointer with no unique content and no inbound references.
  - `dp_driven.html` / `.mmd` → deleted; dangling views of a carrier whose `sqlite` is already gone.
  - `obs-agents-ref.md` / `obs-category-list.md` → deleted; superseded observation notes.

**一期-run disposition note (hand-written, NOT a generated snapshot).** No `process-summary` /
`metrics` was produced for the 一期 run, and none can be faithfully reconstructed: those two exports
are `closeout summary` / `closeout metrics` read out of the carrier `dp_driven.sqlite`, which no
longer exists for that run. Fabricating a hand-written stand-in and labeling it a snapshot would be
exactly the "self-attestation yet false" failure the design forbids, so it is deliberately **not**
done. What is verifiable from surviving evidence: the 一期 run's three guardrails were all resolved
into durable homes (ADR 0004 license boundary, ADR 0002 single-lang rule, signoff → superseded by the
human-only `reviewed_by` rule already in ADR 0002/0003), and its build-phase content is in git
history. The `build/` process zone is otherwise cleared.
