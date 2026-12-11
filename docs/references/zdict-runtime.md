---
doc-kind: reference
authority: supporting
---

# ZDict runtime — local dictionary layer over git

What the runtime is **for**, who it serves, and the behavior it guarantees. This
is the operational side of ADR 0003 — the *why* and the locked decisions live in
`docs/zj-adr/0003-runtime-local-dictionary-layer.md`; the tool surface lives in
`scripts/zdict-mcp/`; this page is the durable spec (problem, scenarios,
guarantees) a reader would consult to understand what the runtime does without
reading the code.

## Problem Statement

ZDictionary was a static, git-only content repository: a Human or Agent edits
the content tree by hand, runs the checker, and opens a PR. That works for
occasional edits, but the dictionary could not yet serve work **at runtime** — an
Agent mid-task wants to look up a canonical bilingual term, notice a gap, and
contribute it, without leaving the task or hand-editing files. The harder problem
is **cooperation on one device with many actors**: several Humans and several
Agents may hold differing views on the same term at the same time, and no shared
memory keeps their understanding consistent. The runtime lets them read the
settled consensus and record their own divergent proposals **without overwriting
each other**, and must not weaken the two settled invariants — the sense
(word × domain) is the atomic unit (ADR 0001), and semantic sign-off
(`alignment.reviewed_by`) is human-only (ADR 0002).

## Solution

A thin **MCP-as-shell** runtime sits on top of the device's single git clone. It
keeps every piece of state in git and adds no second source of truth:

- **`LocalDictBase`** — the consensus snapshot synced from the repo (a git
  tag/branch), read-only, advancing only via an explicit `sync_base`.
- **`LocalDictDiff`** — the local proposal ledger, which *is* the per-actor git
  branches and their commits over the same `.git`. A proposal is a commit; it
  never overwrites another.
- **Read is first-class** — a lookup returns the base content for a sense plus
  any pending proposals on that unit, each tagged with actor, intent, and
  divergence/staleness flags.
- **A structural gate** enforces the repo rules mechanically (schema + cross-file
  structure), running hard at proposal append and again at review and in CI; it
  never derives or writes `aligned` / `reviewed_by`.
- **Divergence and staleness are flagged, never auto-resolved**; resolution is
  explicit.
- **Write leaves the device as a PR** (`|atomic unit|base|diff|` table); an Agent
  may open the PR autonomously, but merging and filling `reviewed_by` remain the
  maintainer's human act.

The transport is stdio — one short-lived process per session, a stateless
Python-stdlib shell that shells out to `git` and reuses the existing checker.

## User Stories

Reader (an Agent doing translation or maintenance work):

1. Look up a term by word (and optional domain) and get its canonical zh/en
   facets, to align output with the domain's agreed vocabulary.
2. Have a lookup also surface any *pending* local proposals for that unit with
   author and intent, to know consensus is X while a teammate proposes Y.
3. Never see a `pending` proposal presented as `aligned`, so an unsigned-off
   synonym is not relied on.
4. List all senses in a domain, to scan coverage for a whole topic.
5. Scan a word across all domains, to disambiguate a homograph.
6. Filter units by state (`pending` / `divergent` / `stale`), to proactively find
   local disagreements to avoid or resolve.

Contributor (Human or Agent):

7. Propose adding a new sense (word × domain) with its facets.
8. Propose revising an existing facet's content.
9. Propose deprecating a term via the existing `avoid` / `usage` fields without
   deleting it (obsolete-but-should-stay).
10. Propose retracting (tombstone) a term — real removal lands only at merge.
11. Have a proposal rejected the moment it violates the structural gate, so
    bad-shaped content never enters the ledger.
12. Have the gate reject any proposal that tries to carry `reviewed_by`, so a
    semantic sign-off cannot be forged accidentally or deliberately.
13. Have a proposal appended as a commit on the contributor's own branch and
    never overwrite another actor's, so concurrent work on one device is safe.
14. Have each commit carry identity (`human:<id>` / `agent:<id>`), the intent, and
    the base revision it builds on, so provenance survives into the PR.
15. Have actor identity injected at spawn (a per-actor startup config), so a
    stateless per-session process always knows whose branch to write.

Maintainer / device operator:

16. Each actor's branch corresponds to one PR, grouping authorship and review.
17. A `review_diff` view lists, per unit, base-vs-proposal changes across all
    local actor branches with `⚠divergent` / `stale` markers, to see the folded
    disagreement the shared base hides.
18. Agents can call `review_diff` too, to self-serve local disagreement.
19. An allowed Agent opens a PR autonomously (push branch + render
    `|atomic unit|base|diff|` table), reaching the maintainer with no human in the
    middle.
20. Opening a PR is strictly separated from merging it — an autonomous Agent can
    propose but never promote.
21. Merging and filling `reviewed_by` remain a human act, so `aligned` keeps its
    meaning (ADR 0002).
22. `sync_base` is the only way the local base advances, and it is explicit, so
    one actor's read never silently rewrites everyone's consensus baseline.
23. `sync_base` recomputes `stale` and `divergent` after pulling, so proposals
    left behind by a base advance become visible rather than silently wrong.
24. A proposal that went `stale` is flagged for re-proposal against the new base,
    so earlier work is surfaced, not dropped.
25. An explicit `rebase_branch` option (rebase only the caller's branch and
    re-run the gate) exists as a convenience button that never touches base or
    others.
26. Rebase / stale-resolution never fire implicitly, so behavior stays predictable
    under concurrent use.
27. `retract` and `deprecate` are distinct verbs, so "remove it" and "keep it but
    warn against it" are not conflated.
28. The runtime reuses the existing single checker rather than a second validator,
    so the "check is the spec" guarantee holds in one place.
29. The runtime introduces no database and no authoritative server, so git stays
    the single source of truth.

## Implementation Decisions

Full rationale and the 22-decision ledger are in ADR 0003; the load-bearing rules
are restated here for lookup.

- **State model.** Two objects: `LocalDictBase` (read-only consensus tag/branch,
  advances only via `sync_base`) and `LocalDictDiff` (the set of per-actor git
  branches over one `.git`). No bespoke diff structure — git branches/commits are
  the ledger.
- **Proposal = commit, append-only.** One commit per proposal; intent ∈
  {`add`, `revise`, `deprecate`, `retract`}. `add` creates a new sense directory;
  `revise` edits facet content; `deprecate` edits the sense manifest's
  `avoid`/`usage`; `retract` deletes the unit's files on the actor branch (real
  removal lands only at maintainer merge). A proposal never overwrites another
  actor's.
- **Provenance via git trailers** (no side files): `Zdict-Actor`, `Zdict-Intent`,
  `Zdict-Parent-Base`. Trailers must never carry or set `alignment.reviewed_by`.
- **Identity source.** `ZDICT_ACTOR` is injected statically at spawn; each actor
  has its own MCP startup config binding it to its branch. There is deliberately
  no central session state.
- **Concurrency primitive = git worktree.** Each actor branch gets its own
  worktree sharing the `.git` object store; the only shared critical section is
  `sync_base`'s fetch, guarded by an advisory `flock`.
- **Transport.** stdio MCP, one stateless process per session; a Python-stdlib
  shell that shells out to `git` and imports/reuses the existing structural
  checker. Rejected: a resident per-device arbiter (that would be a
  Streamable-HTTP server and a second truth-bearing process).
- **Structural gate (three points: append / review / CI).** Enforces schema +
  cross-file structure only. New hard rule surfaced as the gate's behavior: a
  proposal carrying or setting `reviewed_by` is **illegal** (reuses the checker's
  existing "fabricated `reviewed_by` = error" rule; the field is read-only —
  a rewrite that preserves the branch's existing value is *inheriting*, not
  carrying). The gate never derives or requires `aligned`. Terminology is
  normalized: the automated layer is the **structural gate**; the word
  "校对 / proofread" stays reserved for the human semantic pass.
- **Read semantics.** A lookup returns base content **plus** pending proposals for
  that unit, each with actor / intent / flags; a pending proposal is never shown
  as aligned. Query supports precise word(+domain), domain listing, cross-domain
  word scan, and state filter.
- **Divergence & staleness.** `divergent` = same unit touched differently on ≥2
  actor branches from the same base. `stale` = an actor branch whose merge-base
  lags the new base **and** whose changed unit moved upstream. Both computed
  purely from git at read / `sync_base` time.
- **PR.** `open_pr` pushes the actor branch and renders the body as a GitHub
  Markdown table, one row per (unit, proposal), `base` column = the proposal's
  parent-base snapshot, `diff` column = the proposal content, with `⚠divergent` /
  `stale` markers. Opening a PR is separate from merging; merge + `reviewed_by`
  stay human.
- **Boundary re-scope (applied to the architecture overview).** "No server,
  database, or package runtime" is re-scoped to **no database and no authoritative
  server / no new source of truth**; the git content tree remains the single SoT
  (see `docs/architecture/overview.md`).
- **Modules (home, not path).** The runtime shell is `scripts/zdict-mcp/` (owns
  the local read/proposal surface); the structural checker `scripts/check-dictionary.py`
  (extended with the reviewed_by-on-proposal rule and the tombstone-aware
  `see_also` handling); `schema/sense.schema.json` gained the optional
  `deprecated` field; CI/hooks re-run the same checker. The `dictionary/**`
  content shape itself is unchanged.

## Testing Decisions

- **One new seam (the ideal):** the MCP tool-dispatch surface, driven against a
  throwaway git fixture — a temp repo seeded with a `LocalDictBase` tag plus one
  or more per-actor worktree branches. Every externally observable behavior is
  exercised through this single seam: propose/append gating (legal + illegal,
  incl. reviewed_by), read base+pending with provenance, `review_diff`
  divergent/stale, `sync_base` advancing base and recomputing flags, `open_pr`
  table rendering, and the `rebase_branch` tool acting only on the caller's
  branch. Tests assert on external behavior (returned senses/flags/table text,
  resulting git refs/commits), not internal function calls. Live in
  `scripts/selftest-zdict-mcp.py` and `scripts/selftest-zdict-worktree.py`.
- **One reused seam:** the structural checker — the reviewed_by-on-proposal
  rejection and the deprecate/retract structural handling are asserted at the
  existing checker seam, so the gate stays the single spec of correctness (no
  forked validator). Lives in `scripts/selftest-check-dictionary.py`.
- **Prior art:** `selftest-check-dictionary.py` (the "gate-of-the-gate": builds
  violation fixtures in temp dirs and asserts each rejection class). The runtime
  tests follow that same style — construct git state, invoke the surface, assert
  derived state — rather than mocking git.
- **Good test = fixture + assertion on derived/git-visible outcome.** Never assert
  on a stored derived field; `divergent` / `stale` / blocked-style properties are
  recomputed, matching the project's anti-drift convention (derived state is
  never persisted).

## Out of Scope

- Anything that adds a **second source of truth**: no database, no derived
  index/cache, no persistent session registry / resident arbiter process.
- An **AI "suggested alignment" hint** (`Zdict-AI-Note` or a facet-level machine
  note) — deferred, and if added requires its own ADR clarifying it is not a
  sign-off.
- **Cross-branch aggregated rendering inside the PR** (showing "another actor
  proposed a different version" directly in one PR body); relies on maintainer
  comparing open PRs + local `review_diff`.
- **Auto-rebase** of clean branches on `sync_base`; and **auto/implicit pull**
  advancing base.
- **Multi-device** sync policy beyond the repo-merge path.
- **Rate-limiting / authn for autonomous `open_pr`** under a broad team of
  callers (assumes a known set of actors on one device).
- Changing the `dictionary/**` content shape, or rewriting ADR 0001 / 0002.
