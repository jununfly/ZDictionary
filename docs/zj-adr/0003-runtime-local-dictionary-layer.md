---
doc-kind: adr
authority: primary
authority-id: docs.adr.runtime-local-dict
---

# ADR 0003 — Runtime local dictionary layer over git

## Context

ZDictionary has been a static, git-only content repository (ADR 0001 fixes the
*sense* = word × domain as the atomic unit; ADR 0002 fixes `aligned` = structural
check **and** a human `alignment.reviewed_by`). The goal of this iteration is to
let the dictionary serve work at **runtime** for many Human and Agent actors on a
single device — read terms while working, and contribute changes back — without
giving up the two settled invariants or the "content over code, git is the single
source of truth" stance in `docs/architecture/overview.md`.

The open question is: what runtime shape lets read be first-class and write be
gated, while adding **no second source of truth** and keeping semantic sign-off
human-only. This ADR records that design. It **does not modify** ADR 0001 or
ADR 0002; it only adds the local proposal layer and re-scopes one boundary
wording.

## Decision

A thin runtime layer, **MCP-as-shell**, sits on top of a single device's git
clone. Everything that holds state stays in git.

- **Two objects.** `LocalDictBase` is the consensus snapshot synced from the repo
  (a git tag/branch), **read-only**, advancing **only** via an explicit
  `sync_base`. `LocalDictDiff` is the local proposal ledger; it is **not** a new
  data structure — it **is** the actor git branches and their commits over the
  same `.git`.
- **Proposal = commit, append-only.** Each actor writes proposals as commits on
  **its own branch** (`per-actor`); a branch is one **PR unit**. A proposal never
  overwrites another actor's; divergence is carried by branches, not by merging
  in place. Commit metadata travels as git **trailers**: `Zdict-Actor`
  (`human:<id>` / `agent:<id>`), `Zdict-Intent`
  (`add` / `revise` / `deprecate` / `retract`), `Zdict-Parent-Base`.
- **Concurrency primitive = git worktree.** Each actor branch gets its own
  worktree (shared `.git` object store). The only shared critical section is
  `sync_base`'s fetch, guarded by an advisory `flock`. Actor identity is injected
  **statically at spawn** (`ZDICT_ACTOR`); there is no central session state.
- **Transport = stdio, one process per session.** The MCP server is a **stateless
  Python-stdlib shell** that shells out to `git` and imports the existing
  `scripts/check-dictionary.py`. Rejecting a per-device resident arbiter (which
  would be a Streamable-HTTP form) keeps a single source of truth and avoids a
  second truth-bearing process.
- **Structural gate, not "proofread".** The automated function enforces the repo
  rules mechanically and runs at **three points**: hard at proposal **append**,
  again at **review**, and in **CI**. The word **校对 / proofread stays reserved for
  the human semantic pass (ADR 0002)**; the automated layer is called the
  **structural gate**. The gate validates structure **only** — it never derives or
  requires `aligned`, and **never writes `reviewed_by`**. A proposal that tries to
  carry `reviewed_by` is rejected (reusing the checker's existing
  "fabricated reviewed_by = error" rule). (Clarified at tk11: the field is
  **read-only** for proposals — rewriting a manifest that preserves the branch's
  existing value unchanged is inheriting, not carrying; adding, changing, or
  clearing `reviewed_by` is what is rejected. This is what lets a proposal
  deprecate an already-signed sense.)
- **Read is first-class.** A lookup returns the `LocalDictBase` content for a
  sense **plus** any pending proposals on that unit, each tagged with actor,
  intent, and flags. Reads carry provenance and state; a `pending` proposal is
  never presented as `aligned`. `review_diff` (the union of local actor branches
  vs base, with `divergent`/`stale` flags) is exposed as an MCP tool so Agents can
  also see local disagreement, not only humans.
- **Divergence and staleness are flagged, never auto-resolved.** `divergent` =
  the same unit touched differently on ≥2 actor branches from the same base.
  `stale` = an actor branch whose merge-base lags the new base **and** whose
  changed unit moved upstream. `sync_base` recomputes both; resolution is
  explicit — an actor re-proposes against the new base. A `rebase_branch` tool
  (rebase **only** the caller's own branch, then re-run the gate) exists but
  **never fires implicitly**.
- **Two deletion verbs.** `retract` is a tombstone proposal (the branch deletes
  the unit's files; the real removal lands only when the maintainer merges).
  `deprecate` keeps the files and marks the term obsolete via the existing
  `avoid` / `usage` fields. Neither touches alignment. (Gate side, tk6: because
  the tombstone is branch-local until merge, the structural gate lets a surviving
  facet's `see_also` still point at a base-registered unit the branch dropped —
  via `check(..., extra_registered=base_ids − branch_ids)`. A base/CI check omits
  that set, so a reference left dangling *after* a real merge is still a hard
  error; the only relaxation is `see_also`, never the manifest/facet shape.)
- **Write path leaves the device via PR; merge stays human.** An Agent may open a
  PR autonomously (`open_pr` pushes its actor branch and renders the PR body as a
  `|atomic unit|base|diff|` Markdown table). **Merging the PR and filling
  `alignment.reviewed_by` remain the maintainer's human act** (ADR 0002).

### Boundary re-scope (replaces one sentence in `overview.md` at build time)

The existing "there is no server, database, or package runtime beyond Python
stdlib" is re-scoped to: **no database and no authoritative server / no new
source of truth.** The runtime is a stateless stdio MCP shell over git; the git
content tree remains the single source of truth, and `alignment.reviewed_by`
remains human-only.

### Decision ledger (Q1–Q22, from the design grilling)

The prose above is authoritative; this ledger preserves the numbered decision
scheme and the explicit rejections, so a reader can trace each locked choice
and each option that was ruled out (kept here to prevent revisiting them).

| # | 决策 | 取值 |
|---|---|---|
| Q1 | 运行时价值 | 读+写，**读一等公民** |
| Q2 | 「格式检查+校对」= 一个**自动**功能，按 repo 固定约束执行，保输入从源头合法 | 自动（结构闸门） |
| Q2 | 「review Diff」= 另一功能，呈现本地累计变更/分歧 | 显式检视 |
| Q3 | 协作形态 | **Human & Agent 共维**（单设备多 Human 多 Agent），非单人自用 |
| Q4 | 运行时边界 | 贴 repo 的**薄层**，不新增权威真相源；索引仅作可重建派生 |
| Q5 | 闸门边界 | **只判结构**；`reviewed_by` 永远人填（守 ADR-0002） |
| Q6 | base/diff 载体 | 全贴 **git**；base 只读；**diff 按 actor 分分支**（Q18 修订） |
| Q7 | 分歧表示 | **冲突即标记** `divergent` |
| Q8 | 读语义 | **base 优先 + 附带 pending 提案**（带 provenance/state） |
| Q9 | 并发写 | **追加不覆盖**（提案=新 commit） |
| Q10 | diff 行形状 | **每 (unit, 提案) 一行**，unit 可重复 |
| Q11 | PR 发起权 | **Agent 可自主开 PR**；merge + `reviewed_by` 锁 maintainer |
| Q12 | pull 撞 base 前进 | 落后提案标 **`stale`/needs-rebase**，只标记 |
| Q13 | 闸门时机 | **append（硬）+ review + CI** 三处 |
| Q14 | 「删」词表 | **tombstone（retract）+ deprecate（走 avoid/usage）双词表** |
| Q15 | 查询粒度 | 按 word / domain / 跨域 + **状态筛选**；`review_diff` **Agent 可调** |
| Q16 | 提案账本 | **git commit/branch 即账本**，零自造状态 |
| Q17 | base 前进 | 仅**显式 `sync_base`** 触发，无隐式/自动 |
| Q18b | 分支粒度 | **per-actor**：actor=分支名，一条分支=一个 PR 单元 |
| Q18c | 并发原语 | **git worktree**（共享 .git，各 actor 各占工作目录）；`sync_base` fetch 加 **flock** |
| Q18d′/Q20 | 传输 | **stdio 每会话一进程薄壳**（否决常驻仲裁进程，那实为 Streamable HTTP） |
| Q19 | 序列化 | 提案=commit 改内容树；元数据走 **commit trailer**；PR 正文=diff 渲染的 md 表 |
| Q19(1) | actor 身份来源 | **spawn 时静态注入** `ZDICT_ACTOR`（每 actor 各一份启动配置） |
| Q21 | stale 处置 | 默认**只标记**；开放**显式 `rebase_branch`** 工具（仅动自己分支，绝不隐式） |
| Q22 | AI「建议对齐」 | **v1 不做** |

**否决项（显式记录，防回头）:**
- 自定义 LocalDictDiff 数据结构 → 用 **git branch/worktree** 取代。
- 中央会话态/常驻仲裁进程 → 否决（第二真相源 + 重引 daemon）；在场/锁协调仅 `git ref + flock`。
- last-write-wins 吞分歧 → 否决；divergent 必须显式暴露。
- 自动 rebase / 自动 pull 前进 base → 否决；base 前进与 stale 重算都是显式可预期动作。

## Consequences

- **What stays untouched:** ADR 0001 and ADR 0002 text; the `dictionary/**`
  content-tree shape (a proposal commit reuses the same sense-dir + facet layout);
  the single structural checker (reused, not forked); human-only semantic sign-off.
- **New durable vocabulary** owned by this ADR: `LocalDictBase`, `LocalDictDiff`,
  proposal, `divergent`, `stale`, `retract`, `deprecate`, `actor`, structural gate.
- **`docs/architecture/overview.md`, `AGENTS.md`, `schema/`, and CI/hooks are
  updated only when the runtime is actually built** (per the map's rule that a
  component not yet existing stays outside the durable tree). This ADR was the
  decision of record ahead of that build; **the build landed (tk2–tk19) and those
  updates were applied in the same closeout** — overview/AGENTS now describe the
  runtime layer and its human-only sign-off, `schema/sense.schema.json` gained the
  optional `deprecated` field (tk5; `avoid`/`usage` stay facet body sections, not
  schema fields), and CI runs the same checker plus the runtime selftests.
- **New risks accepted:** a resident-free but still present stdio process per
  session; git-ref/worktree sprawl as actors grow; abuse surface for autonomous
  `open_pr` under a team of callers (deferred to v2 rate-limiting).
- **Deferred to v2 (explicitly not decided here):** an AI "suggested alignment"
  hint, cross-branch aggregated rendering in the PR, auto-rebase, derived read
  indices/caches, multi-device sync policy beyond repo merge.

## Status

Accepted. Recorded 2026-12-09, implemented and landed 2026-12-10 (the runtime
layer under `scripts/zdict-mcp/` — read tools, gated `propose_add/revise/deprecate/
retract`, `sync_base`, `review_diff`, `open_pr`, `rebase_branch` — all shipped and
self-tested; §6's twelve tools are implemented). `overview.md` and `AGENTS.md` were
updated to match this ADR in the same closeout (task8).
