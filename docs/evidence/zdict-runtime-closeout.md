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
| `tickets.md` | extract-then-discard | ticket outcomes are in git history + this record + `design-overview.md` |
| `findings/F0`–`F3.md` | extract-then-discard | ADR 0003, `design-overview.md`, and the `tk24`/`tk6`/`tk12`/`tk19` tests |

Route chosen: **promote the closeout record + process-summary + metrics to durable under
`docs/evidence/`; delete the SQLite carrier + its sidecars/views; leave the carrier `.md` on disk
(gitignored, unreferenced) — no whole-directory wipe.** This preserves "过程即燃料": only the
referenced durable markdown persists.

## Mechanical gate trail

The `.governed.json` marker (consumed by `closeout delete`) records:
- `corpus` — the carrier-dir `.md` still on disk at closeout (advisory cross-check baseline);
- `audit_ref` — this page + `zdict-runtime-process-summary.md` + `zdict-runtime-metrics.md`.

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
