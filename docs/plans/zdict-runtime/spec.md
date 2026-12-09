# Spec — ZDict runtime local dictionary layer over git

> Decision of record: `docs/zj-adr/0003-runtime-local-dictionary-layer.md` (Status: Proposed).
> Synthesized from the 22-decision design grilling for this iteration. Not yet implemented.

## Problem Statement

Today ZDictionary is a static, git-only content repository: a Human or Agent edits the
content tree by hand, runs the checker, and opens a PR. That works for occasional edits,
but the dictionary cannot yet serve work **at runtime** — an Agent mid-task wants to look up
a canonical bilingual term, notice a gap, and contribute it, without leaving the task or
hand-editing files. The harder problem is **cooperation on one device with many actors**:
several Humans and several Agents may hold differing views on the same term at the same time,
and no shared memory keeps their understanding consistent. Any runtime must let them read
the settled consensus and record their own divergent proposals **without overwriting each
other**, and must not weaken the two settled invariants — the sense (word × domain) is the
atomic unit, and semantic sign-off (`alignment.reviewed_by`) is human-only.

## Solution

A thin **MCP-as-shell** runtime sits on top of the device's single git clone. It keeps every
piece of state in git and adds no second source of truth:

- **`LocalDictBase`** — the consensus snapshot synced from the repo (a git tag/branch),
  read-only, advancing only via an explicit `sync_base`.
- **`LocalDictDiff`** — the local proposal ledger, which *is* the per-actor git branches and
  their commits over the same `.git`. A proposal is a commit; it never overwrites another.
- **Read is first-class** — a lookup returns the base content for a sense plus any pending
  proposals on that unit, each tagged with actor, intent, and divergence/staleness flags.
- **A structural gate** enforces the repo rules mechanically (schema + cross-file structure),
  running hard at proposal append and again at review and in CI; it never derives or writes
  `aligned` / `reviewed_by`.
- **Divergence and staleness are flagged, never auto-resolved**; resolution is explicit.
- **Write leaves the device as a PR** (`|atomic unit|base|diff|` table); an Agent may open the
  PR autonomously, but merging and filling `reviewed_by` remain the maintainer's human act.

The transport is stdio — one short-lived process per session, a stateless Python-stdlib shell
that shells out to `git` and reuses the existing checker.

## User Stories

1. As a reader Agent doing translation work, I want to look up a term by word (and optional
   domain) and get its canonical zh/en facets, so that I align my output with the domain's
   agreed vocabulary.
2. As a reader Agent, I want a lookup to also surface any *pending* local proposals for that
   unit with their author and intent, so that I know consensus is X but a teammate is proposing Y.
3. As a reader Agent, I want the tool to never present a `pending` proposal as `aligned`, so
   that I do not rely on an unsigned-off synonym.
4. As a reader Agent, I want to list all senses in a domain, so that I can scan coverage for a
   whole topic.
5. As a reader Agent, I want to scan a word across all domains, so that I can disambiguate a
   homograph before choosing a translation.
6. As a reader Agent, I want to filter units by state (`pending` / `divergent` / `stale`), so
   that I can proactively find local disagreements to avoid or resolve.
7. As a contributor (Human or Agent), I want to propose adding a new sense (word × domain)
   with its facets, so that a gap I hit while working gets recorded.
8. As a contributor, I want to propose revising an existing facet's content, so that a
   definition I found wrong or stale can be corrected.
9. As a contributor, I want to propose deprecating a term via the existing `avoid` / `usage`
   fields without deleting it, so that an obsolete-but-should-stay term steers readers away.
10. As a contributor, I want to propose retracting (tombstone) a term, so that a term that is
    simply wrong is queued for real removal at merge.
11. As a contributor, I want my proposal to be rejected the moment it violates the structural
    gate, so that bad-shaped content never enters the ledger.
12. As a contributor, I want the gate to reject any proposal that tries to carry
    `reviewed_by`, so that I cannot accidentally (or deliberately) forge a semantic sign-off.
13. As a contributor, I want my proposal to be appended as a commit on my own branch and never
    overwrite another actor's proposal, so that concurrent work on one device is safe.
14. As a contributor, I want my commit to carry my identity (`human:<id>` / `agent:<id>`), the
    intent, and the base revision it is built on, so that provenance survives into the PR.
15. As an Agent running under a host, I want my actor identity injected at spawn (a per-actor
    startup config), so that a stateless per-session process always knows whose branch to write.
16. As a maintainer, I want each actor's branch to correspond to one PR, so that authorship and
    review are naturally grouped.
17. As a Human reviewer, I want a `review_diff` view that lists, per unit, base-vs-proposal
    changes across all local actor branches with `⚠divergent` / `stale` markers, so that I can
    see the folded disagreement the shared base hides.
18. As an Agent, I want to call `review_diff` too, so that I can self-serve local disagreement
    instead of forcing one human to track all of it.
19. As an Agent allowed to file contributions, I want to open a PR autonomously (push my branch
    + render the `|atomic unit|base|diff|` table), so that my work reaches the maintainer
    without a human in the middle.
20. As a maintainer, I want opening a PR to be strictly separated from merging it, so that an
    autonomous Agent can propose but never promote.
21. As a maintainer, I want merging and filling `reviewed_by` to remain a human act, so that
    `aligned` keeps its meaning (ADR 0002).
22. As a device operator, I want `sync_base` to be the only way the local base advances, and to
    be explicit, so that one actor's read never silently rewrites everyone's consensus baseline.
23. As a device operator, I want `sync_base` to recompute `stale` and `divergent` after pulling,
    so that proposals left behind by a base advance become visible rather than silently wrong.
24. As a contributor whose proposal went `stale`, I want to see it flagged and re-propose against
    the new base, so that my earlier work is surfaced, not dropped.
25. As a contributor, I want an explicit `rebase_branch` option (rebase only my own branch and
    re-run the gate), so that I have a convenience button that never touches base or others.
26. As a contributor, I want rebase/stale-resolution to never fire implicitly, so that the
    system's behavior stays predictable under concurrent use.
27. As a Human/Agent, I want retract and deprecate to be distinct verbs, so that "remove it" and
    "keep it but warn against it" are not conflated.
28. As a downstream tool user, I want the runtime to reuse the existing single checker rather
    than a second validator, so that the "check is the spec" guarantee holds in one place.
29. As a repo owner, I want the runtime to introduce no database and no authoritative server, so
    that git stays the single source of truth.
30. As a future implementer, I want the whole design pinned in ADR 0003, so that I build the
    right shape rather than re-deciding it.

## Implementation Decisions

- **State model.** Two objects: `LocalDictBase` (read-only consensus tag/branch, advances only
  via `sync_base`) and `LocalDictDiff` (the set of per-actor git branches over one `.git`). No
  bespoke diff data structure — git branches/commits are the ledger.
- **Proposal = commit, append-only.** One commit per proposal; intent ∈
  {`add`, `revise`, `deprecate`, `retract`}. `add` creates a new sense directory; `revise`
  edits facet content; `deprecate` edits the sense manifest's `avoid`/`usage`; `retract`
  deletes the unit's files on the actor branch (real removal lands only at maintainer merge).
  A proposal never overwrites another actor's.
- **Provenance via git trailers** (no side files). Shape (decision-rich, from the design):
  ```
  Zdict-Actor: agent:<id> | human:<id>
  Zdict-Intent: add | revise | deprecate | retract
  Zdict-Parent-Base: <base rev>
  ```
  Trailers must never carry or set `alignment.reviewed_by`.
- **Identity source.** `ZDICT_ACTOR` is injected statically at spawn; each actor has its own
  MCP startup config binding it to its branch. There is deliberately no central session state.
- **Concurrency primitive = git worktree.** Each actor branch gets its own worktree sharing the
  `.git` object store; the only shared critical section is `sync_base`'s fetch, guarded by an
  advisory `flock`.
- **Transport.** stdio MCP, one stateless process per session; a Python-stdlib shell that shells
  out to `git` and imports/reuses the existing structural checker. Rejected: a resident
  per-device arbiter (that would be a Streamable-HTTP server and a second truth-bearing process).
- **Structural gate (three points: append / review / CI).** Enforces schema + cross-file
  structure only. New hard rule surfaced as the gate's behavior: a proposal carrying or setting
  `reviewed_by` is **illegal** (reuses the checker's existing "fabricated `reviewed_by` = error").
  The gate never derives or requires `aligned`. Terminology is normalized: the automated layer is
  the **structural gate**; the word "校对 / proofread" stays reserved for the human semantic pass.
- **Read semantics.** A lookup returns base content **plus** pending proposals for that unit,
  each with actor / intent / flags; a pending proposal is never shown as aligned. Query supports
  precise word(+domain), domain listing, cross-domain word scan, and state filter.
- **Divergence & staleness.** `divergent` = same unit touched differently on ≥2 actor branches
  from the same base. `stale` = an actor branch whose merge-base lags the new base **and** whose
  changed unit moved upstream. Both computed purely from git at read/`sync_base` time.
- **PR.** `open_pr` pushes the actor branch and renders the body as a GitHub Markdown table,
  one row per (unit, proposal), `base` column = the proposal's parent-base snapshot, `diff`
  column = the proposal content, with `⚠divergent` / `stale` markers. Opening a PR is separate
  from merging; merge + `reviewed_by` stay human.
- **Boundary re-scope (applied to the architecture overview at build time).** "No server,
  database, or package runtime" is re-scoped to **no database and no authoritative server / no
  new source of truth**; the git content tree remains the single SoT.
- **Modules touched (home, not path):** a new runtime shell module under the scripts area (owns
  the local read/proposal surface); the structural checker (extended with the reviewed_by-
  on-proposal rule and verified deprecate/retract handling); the domain schema (confirm/extend
  `avoid`/`usage` for deprecate); CI/hooks (re-run the same checker). The `dictionary/**` content
  shape itself is unchanged.

## Testing Decisions

- **One new seam (the ideal):** the MCP tool-dispatch surface, driven against a throwaway git
  fixture — a temp repo seeded with a `LocalDictBase` tag plus one or more per-actor worktree
  branches. Every externally observable behavior is exercised through this single seam:
  propose/append gating (legal + illegal, incl. reviewed_by), read base+pending with provenance,
  `review_diff` divergent/stale, `sync_base` advancing base and recomputing flags, `open_pr`
  table rendering, and the `rebase_branch` tool acting only on the caller's branch. We test
  external behavior (returned senses/flags/table text, resulting git refs/commits), not internal
  function calls.
- **One reused seam:** the structural checker — the reviewed_by-on-proposal rejection and the
  deprecate/retract structural handling are asserted at the existing checker seam, so the gate
  stays the single spec of correctness (no forked validator).
- **Prior art:** `selftest-check-dictionary.py` (the "gate-of-the-gate": builds violation
  fixtures in temp dirs and asserts each rejection class). The runtime tests follow that
  same style — construct git state, invoke the surface, assert derived state — rather than
  mocking git.
- **Good test = fixture + assertion on derived/git-visible outcome.** Never assert on a stored
  derived field; `divergent`/`stale`/blocked-style properties are recomputed, matching the
  project's anti-drift convention (derived state is never persisted).

## Out of Scope

- Anything that adds a **second source of truth**: no database, no derived index/cache, no
  persistent session registry / resident arbiter process.
- An **AI "suggested alignment" hint** (`Zdict-AI-Note` or a facet-level machine note) — deferred
  to a later iteration and, if added, requires its own ADR clarifying it is not a sign-off.
- **Cross-branch aggregated rendering inside the PR** (showing "another actor proposed a
  different version" directly in one PR body); v1 relies on maintainer comparing open PRs + local
  `review_diff`.
- **Auto-rebase** of clean branches on `sync_base`; and **auto/implicit pull** advancing base.
- **Multi-device** sync policy beyond the repo-merge path.
- **Rate-limiting / authn for autonomous `open_pr`** under a broad team of callers (v1 assumes a
  known set of actors on one device).
- Changing the `dictionary/**` content shape, or rewriting ADR 0001 / 0002.

## Further Notes

- This spec is the build instruction for ADR 0003; the runtime is **not implemented** and this
  issue is `ready-for-agent`.
- The `overview.md` / `AGENTS.md` / `schema` / CI updates (the "B batch") should land **with** the
  implementation, not before, per the documentation map's rule that a component that does not yet
  exist stays outside the durable tree.
- A process-zone design overview with the full 22-decision ledger and the end-to-end shape
  diagram accompanies this spec under `docs/plans/zdict-runtime/`.
