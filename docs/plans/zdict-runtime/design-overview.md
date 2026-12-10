# ZDict 运行时迭代 — 收敛设计总览（草案）

> doc-kind: plan (process, not durable)
> status: draft — 本文件落在 `docs/plans/`,属**过程区**,组件未落地前不进持久树(见 docs/README.md 指针规则)。
> 落地时,本总览的"决策"部分应固化为 **ADR 0003(Status: 由 Proposed → Accepted)**,其余按下方"文档/不变量改动清单"同步。

## 0. 一句话定位

把 ZDict 从「GitHub repo 形式的静态词库」扩展为「Human 与 Agent 共同维护、运行期服务各类工作任务的系统」:运行时以 **MCP 薄壳**贴着 git 工作,读是一等公民,写经**结构闸门**入本地**提案账本**,分歧用 **git 分支**承载,语义签核与 merge 仍**锁死 maintainer**。

---

## 1. 端到端形态图

```
        ┌─────────────────────  单设备 (one clone = .git shared)  ─────────────────────┐
        │                                                                            │
        │  sync_base (显式, flock 临界区)                                             │
        │        │ git fetch/pull ──► LocalDictBase (tag/branch, 只读, 单调前进)       │
        │        ▼                                                                    │
        │  ┌──────────────┐   worktree    ┌───────────────────────────┐              │
        │  │ actor A 分支 │◄─────────────►│ A 的 worktree (per-actor) │  commit=提案 │
        │  │ actor B 分支 │   worktree    │ B 的 worktree             │  trailer 记账 │
        │  │  ...          │◄────────────►│  ...                      │              │
        │  └──────────────┘               └───────────────────────────┘              │
        │        ▲                     LocalDictDiff ≡ 这些 actor 分支/commits          │
        │        │ read: base + pending proposals(带 actor/state/⚠divergent/stale)     │
        │        │ review_diff: 枚举本机各 actor 分支 vs base, 纯 git 计算联合分歧        │
        │  每个 MCP server = 一个 stdio 子进程(每会话), ZDICT_ACTOR 静态注入身份           │
        │  闸门: append(硬) + review + CI —— 只判结构, 绝不写 reviewed_by               │
        └───────────────────────────────────────┬────────────────────────────────────┘
                                                 │ 每条 actor 分支 = 一个 PR 单元
                                                 ▼
                                   GitHub PR  (正文含 |atomic unit|base|diff| 表)
                                                 │ maintainer 人工 merge
                                                 │ + 人填 sense.json.alignment.reviewed_by
                                                 ▼
                                          repo ZDict (新的 LocalDictBase)
```

---

## 2. 决策台账（22 项,已锁）

| # | 决策 | 取值 |
|---|---|---|
| Q1 | 运行时价值 | 读+写,**读一等公民** |
| Q2 | 「格式检查+校对」= 一个**自动**功能,按 repo 固定约束执行,保输入从源头合法 | 自动 |
| Q2 | 「review Diff」= 另一功能,呈现本地累计变更/分歧 | 显式检视 |
| Q3 | 协作形态 | **Human & Agent 共维**(单设备多 Human 多 Agent),非单人自用 |
| Q4 | 运行时边界 | 贴 repo 的**薄层**,不新增权威真相源;索引仅作可重建派生 |
| Q5 | 闸门边界 | **只判结构**;`reviewed_by` 永远人填(守 ADR-0002) |
| Q6 | base/diff 载体 | 全贴 **git**;base 只读;**diff 按 actor 分分支**(Q18 修订) |
| Q7 | 分歧表示 | **冲突即标记** `divergent` |
| Q8 | 读语义 | **base 优先 + 附带 pending 提案**(带 provenance/state) |
| Q9 | 并发写 | **追加不覆盖**(提案=新 commit) |
| Q10 | diff 行形状 | **每 (unit, 提案) 一行**,unit 可重复 |
| Q11 | PR 发起权 | **Agent 可自主开 PR**;merge + `reviewed_by` 锁 maintainer |
| Q12 | pull 撞 base 前进 | 落后提案标 **`stale`/needs-rebase**,只标记 |
| Q13 | 闸门时机 | **append(硬)+ review + CI** 三处 |
| Q14 | 「删」词表 | **tombstone(retract) + deprecate(走 avoid/usage) 双词表** |
| Q15 | 查询粒度 | 按 word / domain / 跨域 + **状态筛选**;`review_diff` **Agent 可调** |
| Q16 | 提案账本 | **git commit/branch 即账本**,零自造状态 |
| Q17 | base 前进 | 仅**显式 `sync_base`** 触发,无隐式/自动 |
| Q18b | 分支粒度 | **per-actor**:actor=分支名,一条分支=一个 PR 单元 |
| Q18c | 并发原语 | **git worktree**(共享 .git,各 actor 各占工作目录);`sync_base` fetch 加 **flock** |
| Q18d′/Q20 | 传输 | **stdio 每会话一进程薄壳**(否决常驻仲裁进程,那实为 Streamable HTTP) |
| Q19 | 序列化 | 提案=commit 改内容树;元数据走 **commit trailer**;PR 正文=diff 渲染的 md 表 |
| Q19(1) | actor 身份来源 | **spawn 时静态注入** `ZDICT_ACTOR`(每 actor 各一份启动配置) |
| Q21 | stale 处置 | 默认**只标记**;开放**显式 `rebase_branch`** 工具(仅动自己分支,绝不隐式) |
| Q22 | AI「建议对齐」 | **v1 不做** |

### 否决项(显式记录,防回头)
- 自定义 LocalDictDiff 数据结构 → 用 **git branch/worktree** 取代。
- 中央会话态/常驻仲裁进程 → 否决(第二真相源 + 重引 daemon);在场/锁协调仅 `git ref + flock`。
- last-write-wins 吞分歧 → 否决;divergent 必须显式暴露。
- 自动 rebase / 自动 pull 前进 base → 否决;base 前进与 stale 重算都是显式可预期动作。

---

## 3. 新词汇 + 提议归属(per「一个事实一个 home」)

> 现有仓库**无 `docs/glossary.md`**;术语分散在 ADR 0001/0002、`overview.md`、`i18n-lookup.md`、`AGENTS.md`。新词落地时按下表归家,不得另开重复定义页。

| 新术语 | 定义 | 提议 home |
|---|---|---|
| **LocalDictBase** | 从 repo 同步下来的本地共识快照(git tag/branch),只读,仅 `sync_base` 前进 | 新 ADR 0003 |
| **LocalDictDiff** | 本地累计提案账本,载体 = 各 actor 的 git 分支/commits(非独立结构) | 新 ADR 0003 |
| **proposal / 提案** | actor 分支上的一次 commit,intent ∈ {add, revise, deprecate, retract} | 新 ADR 0003 |
| **divergent** | 同一 atomic unit 在 ≥2 条 actor 分支上从同一 base 被不同改动触碰 | 新 ADR 0003 |
| **stale / needs-rebase** | actor 分支 merge-base 落后新 base ∩ 该 unit 上游已变 | 新 ADR 0003 |
| **retract (tombstone)** | 请求移除某 unit/facet 的提案;真删只发生在 maintainer merge 后 | 新 ADR 0003,关联 ADR 0001 |
| **deprecate** | 不删,改 `avoid`/`usage` 标记术语过时/引导别用 | 新 ADR 0003,关联 ADR 0002 facet 规则 |
| **actor** | 提案作者,`human:<id>` 或 `agent:<id>`,经 commit trailer 记录 | 新 ADR 0003 |

**术语澄清(必须写进 ADR 0003,消除冲突):**
- 仓库原定义:`校对`= semantic proofread pass,绑死**人工** `reviewed_by`(ADR 0002)。
- 本设计 Q2 口语里的「校对」= **自动结构校验**,与仓库"校对"语义不同。→ 设计文档统一改称自动功能为 **「结构闸门」**,把"校对"一词**继续 exclusive 保留给人工语义签核**,避免污染 ADR-0002。

---

## 4. 不变量影响分析

| 不变量 | 现状来源 | 本设计处置 |
|---|---|---|
| sense(word×domain)= 原子 | ADR 0001 | **保持**;divergent/PR 表均按 unit 计 |
| zh/en 为 peer originals | ADR 0002 | **保持** |
| `aligned` = 结构通过 **且** 人填 `reviewed_by` | ADR 0002 / overview:50-53 | **保持**;闸门绝不写 `reviewed_by`,试图写=非法 |
| 单一结构闸门(checker) | overview / AGENTS:29-31 | **保持并复用**;MCP 调 `check-dictionary.py`,不另造校验 |
| 「Content over code,无 server/DB/package runtime」 | overview.md:59-60 | **部分改写**:引入 stdio MCP 子进程 + git 操作。需新 ADR 精确重述边界 |
| no server **DB** | overview.md | **DB 部分不变**:无数据库,git 是唯一 SoT;仅"no server"措辞需松 |

### `overview.md` "no server/DB" 的精确改写(落地时,建议)
> 现:"there is no server, database, or package runtime beyond Python stdlib."
> 改:"there is **no database and no durable server/SoT beyond the git content tree**; the runtime is a **stateless stdio MCP shell** (Python stdlib + git) that adds **no second source of truth** — every proposal lives as a git commit, and `alignment.reviewed_by` remains human-only."
> 关键:把「no server」从**绝对禁令**收窄为「**no authoritative server / no new SoT**」,既承认 stdio 子进程存在,又守住你 Q4/Q16 的核心。

---

## 5. 文档 / 不变量改动清单（草案,先别动代码）

> 纪律:组件**未落地前不进持久树**。所以本清单分「现在可落」与「落地时才落」两批。

### A. 现在就可落(Proposed,不谎称已实现)
1. **新建 `docs/zj-adr/0003-runtime-local-dict.md`,Status: Proposed**
   - 承载:第 2 节决策台账 + 第 3 节新词汇 + 第 4 节边界改写 + 术语澄清。
   - 必须显式 cross-ref ADR 0001(unit 原子)、ADR 0002(reviewed_by 人工),声明"本 ADR 不改写 0001/0002,仅新增运行时载体"。
2. **更新 `docs/README.md`(map)**
   - Bound authorities 追加 ADR 0003 条目(`role: primary` + `authority-id: docs.adr.runtime-local-dict`)。
   - `zj-adr` category 计数加 0003。
   - 注意:ADR 状态为 Proposed 时,map 是否登记取决于你们的惯例——若沿用"decisions live in ADR once taken",Proposed 也应登记并标注状态。

### B. 落地实现时才改(避免文档超前于代码)
3. **`docs/architecture/overview.md`**
   - Components 表:新增 `scripts/zdict-mcp/`(运行时薄壳,owning "the local proposal/read surface")。
   - Deliberate boundaries:把 "no server, database, or package runtime" 按第 4 节收窄为 "no authoritative server / no new SoT";并指向 ADR 0003。
   - Data flow 图:在现有 `write sense dir → checker → commit → CI` 前**加一段** `sync_base → LocalDictBase`;写路径旁注 `actor branch / trailer / ⚠divergent`。
    - 仅当 MCP 真正建成再改,否则保持原样。**[已落地 task8]** MCP 已建成,overview.md 已改:正文加运行时层一段 + Components 表加 `scripts/zdict-mcp/` 行 + Deliberate boundaries 按第 4 节把 "no server…" 收窄为 "no database / no authoritative server / no new SoT" 并指向 ADR 0003;提案流的 reviewed_by 人工/merge 人工在正文旁注。Data-flow ASCII 图未改(内容闸门流程不变,运行时流程以 prose+组件表承载,不在同一图里混)。

 4. **`AGENTS.md`** **[已落地 task8]**
    - "How to work here":新增"运行时(本地经 MCP 提提案)与直接编辑 repo"两条路径的区别说明,并重申"闸门只判结构,绝不自填 `reviewed_by`"。**已落地**:新增 "Two ways to contribute" 节(直接编辑 vs MCP 提案,含 append 失败不动 HEAD / retract tombstone / divergent-stale 只标记 / rebase 仅显式),并在 Layout & tools 列 `scripts/zdict-mcp/`,附两条运行时 selftest 命令。
    - Settled decisions 列表追加 ADR 0003(转 Accepted 后)。**已落地**:ADR 0003 转 Accepted,列表已追加。

5. **`schema/sense.schema.json` / `check-dictionary.py`**
   - 若 deprecate 走 `avoid`/`usage` 字段:确认现有 schema 是否已有这些字段(grep 命中 sense.json 里有 `avoid`),缺则扩 schema;**结构闸门新增一条**:提案 commit 试图携带 `reviewed_by` → 判非法(复用现有 "fabricated reviewed_by = error" 规则)。**[已落地 tk4]**:checker 加 `check(root, forbid_reviewed_by=)` 提案模式 + CLI `--forbid-reviewed-by`——提案树中**任何**非 null `reviewed_by` 一律非法(strict,spec L131-133 字面「carrying or setting」),默认模式 base/CI 行为不变(signed aligned 不误杀);`tools.check_gate` 已透传。**[tk13 修正定位]**:分支树 = base + 提案,树级 forbid 会误拒 base 继承的合法签核——append/rebase 接线采用**组合语义**(整树默认模式 + 仅对提案写入内容拒携带,见 tk13);树级 `forbid_reviewed_by` 保留为独立树/CI 工具(检查一棵应无签核的树)。**[已落地 tk5]** 核验结论:`avoid`/`usage` 现是 facet **正文段**约定(checker markers 识别),schema 无字段——而「Avoid 段存在」在现库是常规写作(20 facet),无法区分「术语废弃」。故 deprecate 采**双轨**(拍板):`sense.schema.json` 加可选 `deprecated:{since,replacement,reason}`(unit 级机器信号,`reason` 必填非空,现有词库零迁移)+ 正文 `**Avoid:**` 承载人类引导;checker 新联动规则:deprecated 且 reason 非空 → **每个 facet 必须有 Avoid 段**(两侧不得脱节)。#11 的 `propose_deprecate` 直接写这两处;读侧(`lookup` 透传 sense.json)自动可见。
    - retract:现有 checker 对"文件被删"的处理需验证(tombstone 在 base 侧才真删)。**[已落地 tk6,拍板]** 核验结论:checker 只遍历**当前树**上存在的 sense 目录,整个 unit 被删 → 该 unit 自身不再被校验(不报错);但**存活 facet 的 `see_also` 若指向被删 unit**,默认模式下判 `see_also target ... not a registered sense` → 真删前会误拒整个 retract 提案,与「真删仅 merge 落 base」冲突。**规则(单一 checker,不 fork 校验器)**:`check` 加可选参 `extra_registered`(base 仍注册、当前树已缺的 sense id 集 = 本分支已 retract 的 unit);`see_also` 目标命中 `present_ids ∪ extra_registered` 即视为已注册。append/review 由 `flags.tombstoned_ids(root, base_sha, worktree)`(base 的 `ls-tree` sense id − 工作树 `sense_ids_present`,复用 checker 同一 id 词表)算出并透传 `check_gate(root, extra_registered=)`;**默认模式(base/CI)不传**——merge 真删后遗留的悬挂引用仍是硬错(收口点交给 maintainer)。仅放宽 `see_also` 一条:facet 被单删导致 `langs != facet files`、或 `extra` 也救不了的纯幽灵目标,照旧拒绝。测试:`selftest-check-dictionary.py` 三条(retract 宽容 / base-CI 仍拒 / 纯幽灵不赦)+ `selftest-zdict-worktree.py` tk6 块(base 干净→删 beta→`tombstoned_ids=={beta}`→带 extra 整树过、不带 extra 报悬挂→经 `propose` 端到端 append 落分支且 base 仍有 beta)。

  6. **CI / hooks** **[已落地 task8]**
     - `.github/workflows/check.yml` / `.githooks/pre-commit`:确认仍跑同一 checker;闸门三处(append/review/CI)中,append 与 review 由 MCP 内部调用同一脚本,不另写校验逻辑。**已落地**:CI 除 `check-dictionary.py`+`selftest-check-dictionary.py` 外,追加 `selftest-zdict-mcp.py`+`selftest-zdict-worktree.py`(复用同一 `check_gate` 入口、临时仓、纯 stdlib);pre-commit 仍只跑 `check-dictionary.py`(轻量本地镜像),注释点明运行时 append gate 复用同一脚本。schema 项:tk5 已加 `deprecated` 可选字段,`avoid`/`usage` 保持 facet 正文段(非 schema 字段),本轮无需再扩。

     - `[已落地 tk3]` 单一入口已认定并由机械测试守住:`tools.check_gate(root)` 是 append/review 共享的那一个入口(委派 `check-dictionary.py::check`),CI 直接跑同一脚本;`selftest-zdict-mcp.py` 断言 (i) 子进程 `check-dictionary.py --json` 与 `check_gate` 在同一树上判定逐项相等、退出码与 `ok` 一致,(ii) `load_checker()` 解析到的正是 `check-dictionary.py`,(iii) `scripts/zdict-mcp/` 内不含第二校验器(无 `def check(`、无 `import jsonschema`)。入口本身不改行为,`check_gate` 返回形状保持 `(errors, infos)`。
     - **测试 harness `[已落地 tk23]`**(spec L157-164「one seam, the ideal」):`selftest-zdict-worktree.py` 的 `_rb_repo` = temp 仓种子(origin + `zdict/base` 分支 + actor worktree),`server.handle_message`(MCP transport seam)+ `tools.dispatch`(工具面 seam)即「单一 seam」。**tk23 块**用一条完整生命周期穿过该 seam:unbound-write 被写闸门拒 → sync_base → 合法 add 落分支不落 base/main → 携带 reviewed_by 被 `gate_rejected` 且 HEAD 不动 → lookup 出 base 非 aligned + pending 带 actor/intent/parent_base → 二 actor 制造 divergent → retract tombstone → origin 前进后 sync_base 推进 + rebase_branch 重放 → open_pr 推分支 + `|unit|base|diff|` 表(非 GH 降级)。只断言返回体与 git 可见 ref/commit,不测内部函数调用。**关键教训(已写进块注释)**:任何会触达写 handler 的 seam 调用前**必须先 `os.environ["ZDICT_REPO"]=temp`**——否则 sync_base 会打到真仓、在真仓建出 `zdict/base` 分支与 `.git/zdict/sync.lock`(本轮踩过并已清)。#24(reviewed_by-on-proposal 拒绝经 seam 断言)已落地(**tk24**,`selftest-zdict-worktree.py` tk24 块,F0 收口):断言 add 携带 / revise 篡改 / revise 清除 reviewed_by 全 `gate_rejected` 且不落 commit,deprecate+revise 保留(继承)合法且签核原值不变;并显式钉住**接缝分工**——同一已签核 sense:默认(CI/base)模式合法、tree-level `forbid_reviewed_by` 严格工具拒绝、append 走输入级预检(继承合法),三者是同一 checker 规则的不同接缝视图(无第二校验器)。做完 #23 后 #24 自动解锁(其 blocks 边随 #23 完成释放)。**task9 两项(#23/#24)全部落地。**


### C. 明确**不改**的东西(防误动)
- ADR 0001 / 0002 正文:不改写,仅由 ADR 0003 引用。
- `dictionary/**` 内容树形状(sense dir + facet md + sense.json):不改;提案 commit 复用同一形状。
- "校对/语义签核 = 人工"这条:不动。

---

## 6. MCP 工具面(草案,签名待评审)

| 工具 | 类别 | 入参 | 出参 | 备注 |
|---|---|---|---|---|
| `lookup` | 读 | `word`, `domain?`, `facet?` | sense + base 内容 + 该 unit 上 pending proposals(各 actor/intent/state/⚠标记) | Q8b 读语义 |
| `list_domain` / `scan` | 读 | `domain` / 跨域 | senses 列表(含 state) | Q15 粒度 |
| `search_by_state` | 读 | `state ∈ {pending, divergent, stale}` | 命中 unit + 涉及 actor 分支(统一 `[{unit, branches}]`) | 让 Agent 主动发现未决分歧 |
| `review_diff` | 读 | `actor?`(默认全部本机分支) | 逐 unit 联合变更:`proposals`(actor/intent/commit/parent_base/changed_files)+ 全局 ⚠divergent/stale | **Agent 可调** |
| `propose_add` | 写 | `sense.json` + facets | 新 commit on actor 分支 + 闸门结果 | 源头硬闸门 |
| `propose_revise` | 写 | unit id + facet 变更 | 同上 | |
| `propose_deprecate` | 写 | unit id + `avoid`/`usage` 理由 | 同上 | 软废,不删 |
| `propose_retract` | 写 | unit id/facet + 理由 | 分支上删该文件(真删待 merge) | tombstone |
| `sync_base` | 写(refs) | — | 推进 LocalDictBase tag;重算 divergent/stale | **flock 临界区** |
| `rebase_branch` | 写(可选) | — | 仅 rebase 调用者自己分支到新 base + 重跑闸门 | **绝不隐式**;Q21b |
| `open_pr` | 写(外部) | actor 分支 | 推分支 + 建 PR + 渲染 `|unit|base|diff|` 表 | Q11 Agent 自主;**不 merge** |

> **落地进度(截至 tk19,§6 十二工具全部实现)**:`sync_base`(tk8 推进 + tk9 divergent/stale 重算)与 `propose_add`/`propose_revise` 的**提案 commit + trailer 机制已落地**——`scripts/zdict-mcp/propose.py`:一提案一 commit、append-only,写 trailer footer `Zdict-Actor` / `Zdict-Intent` / `Zdict-Parent-Base`(= `resolve_base().sha`),内容复用 sense-dir、只落 actor 分支/worktree,绝不碰 `zdict/base`/`main`。出参 `闸门结果` 列的**硬闸门已接入(tk13)**——append 前两步:输入级预检(**本提案写入的** sense.json 不得携带 `reviewed_by`)+ 整树 `check_gate`(默认模式)结构校验;失败当场拒 `gate_rejected`、`git reset --hard`+`clean` 恢复 worktree、分支 HEAD 绝不动(「不落分支」);组合语义拍板:revise 已签核 sense 的 **facet 合法**(继承≠携带);预检已按 **tk11 精化**——`reviewed_by` 对提案**只读**:与分支现值**相同**即继承(合法,deprecate 已签核 sense 正依赖此),新增(add 携带)/篡改/清除一律 `gate_rejected` 且 HEAD 不动;tk4 的树级 `forbid_reviewed_by` 定位为**独立树/CI 工具**(见 §5),`propose_deprecate` 已落地(**tk11**,双轨:`sense.json.deprecated{since=提案日,replacement,reason}` + 每 facet 正文 `**Avoid:**` 段、re-deprecate **替换不堆叠**、front matter 不动、经 #13 闸门、trailer `Zdict-Intent: deprecate`;缺 avoid/reason 或 unit 不存在 = `bad_proposal_input`),`propose_retract` 已落地(**tk12**,`propose.py::_compose_retract`,tombstone 分支删文件、真删待 merge,复用 tk6 闸门 seam):整 unit(不带 `facet`)删 `sense.json`+全部 facet **且删空目录**(checker 把「无 sense.json 的残目录」当 `missing sense.json`,故 unlink 后须 `rmdir`),单 facet 删该 `.md`+改写 sense.json 从 `langs`/`equivalents` 去掉该语言(留 0 facet 拒 → 须整 unit)、`reason` 必填进 commit body(`Reason:` 行,trailer footer 之后不受影响)、`reviewed_by` 只读继承不动;未知 unit / 缺 facet / 空 reason = `bad_proposal_input`,经 `flags.tombstoned_ids` 的 `extra_registered` 容忍存活 facet 对已删 unit 的 `see_also`,**task3 四 intent(add/revise/deprecate/retract)至此全部落地**,`lookup` 已落地(tk14,`scripts/zdict-mcp/read.py`):从 `zdict/base` ref 读 base 内容(按 `equivalents` 大小写不敏感匹配 `word`,`domain`/`facet` 收窄)、并列出该 unit 上各 actor 分支的 pending 提案(`actor`/`intent`/`parent_base`/每分支最新 commit + 计数)与 divergent/stale 标记;pending 绝不并成 `aligned`(base 状态只由 `reviewed_by` 派生),无 base 报 `no_base` 而非退化读工作树。`list_domain`/`scan` 已落地(tk15,同 `read.py`):复用 `iter_base_senses` 枚举 base sense——`list_domain` 按域全列并给 `domain_known`(查 base 的 domains.json,区分拼错与真空域)、`scan` 跨域大小写不敏感匹配 `equivalents` 服务同形词消歧;两者每项只带 base 派生 state(aligned/pending/single-lang),pending/flags 分歧视图留 #16/#17,无 base 报 `no_base`。`search_by_state` 已落地(tk16,`read.py` + 新 `flags.pending_units`):按 `state ∈ {pending,divergent,stale}` 筛选命中 unit,统一出参 `[{unit, branches}]`(unit 剥 `dictionary/` 前缀与其它读工具一致)。`pending`=分支相对**自身 merge-base** 改动的 unit(不把「落后 base」误算成提案)、`divergent`/`stale` 取 `flags.compute_divergent`/`compute_stale`(stale 反转为 unit→branches);纯 git 重算、无 base 报 `no_base`。**至此 task4 读语义四项(`lookup`/`list_domain`/`scan`/`search_by_state`)全部落地。** `review_diff` 已落地(tk17,`read.py::do_review_diff`,**task5 收口**):逐 unit 联合各 actor 分支的本地提案(`flags.pending_units` → `pending_for_unit`,每条带 `actor`/`intent`/`commit`/`parent_base`/`changed_files`=该分支相对**自身 merge-base** 的 unit 增量)+ 全局 `divergent`/`stale` 标记(`compute_divergent`/`compute_stale`);`actor?` 参数只筛 `proposals`,divergent/stale 仍显全局(让 Agent 看到自己与谁冲突);内容级 `|unit|base|diff|` 全文表留 #18 `open_pr`;无 base 报 `no_base`。`open_pr` 已落地(tk18,`scripts/zdict-mcp/pr.py`,**task6 收口**):推**自己**的 actor 分支(`actor?` 参数只接受调用者自身、绝不替他人 push;`git push` 绝不 force,远端分叉报 `push_failed`)+ 渲染 `|atomic unit|base|diff|flags|` 表(一行一个 (unit,proposal),`base` 列=parent-base 短 sha)+ 每提案 `<details>` 全文段;数据源复用 `read.do_review_diff(actor=self)`(单一账本读者);`gh pr create` 为 best-effort——不可用/超时/非 GitHub remote 降级为 `pr_created:false`+`reason`(push+body 是 spec 核心),成功带 `pr_url`;空提案拒 `no_proposals`、无 base `no_base`;merge+`reviewed_by` 仍人工(ADR 0002)。其余 `rebase_branch` 已落地(**tk19**,`scripts/zdict-mcp/rebase.py::do_rebase_branch`,**task7 收口**):仅 rebase 调用者自己分支(`ZDICT_ACTOR` 派生,无 actor 参数、绝不碰 base/main/他人分支),`git rebase <base_sha>` 于 actor worktree 内;**冲突→`rebase --abort`+`reset --hard <pre_tip>`+`clean` 回原 tip 报 `rebase_conflict`**(绝不自动消解,交显式重提案);rebase 成功再**重跑闸门**(同 append 组合语义:默认模式 + tk6 `extra_registered`),**闸门拒→回滚原 tip 报 `gate_rejected`**(分支绝不 landing 无效态);已在 base 之上则 `already_up_to_date`/`rebased:false`;无 base→`no_base`、无分支→`no_branch`;rebase 不重写 `Zdict-Parent-Base` trailer(记录提案最初所对 base,staleness 由 git merge-base 在 read/sync 重算);无锁(分支单 owner、base 只读为捕获的单一 sha)。**至此 §6 十二工具全部实现**(selftest-zdict-mcp 的 stub 探针退役,not_implemented 契约改由 `_stub` 直测)。

---

## 7. 待定 / v2(本轮刻意不做)

- **AI「建议对齐」提示**(Q22=a 暂缓):真要加走 `Zdict-AI-Note` trailer,须配新 ADR 明确"非签核"。
- **跨分支聚合渲染**:PR 里直接展示"别人也提了不同版本"(目前 maintainer 靠并看多 PR / 本地 review_diff)。
- **自动 rebase 干净分支**(Q21 仅给显式按钮)。
- **派生索引/缓存**(Q4:仅当读延迟成瓶颈,且必须可重建、永不权威)。
- **多设备**同步策略(当前只规单设备;跨设备共识仍走 repo merge)。
- **限流/身份鉴权**:团队多调用方场景(Q3)下,Agent 自主开 PR 的滥用防护——v1 单人自用时先不设计。

---

## 8. 下一步(待你点头)

1. 你确认本总览与改动清单措辞,尤其是**第 4 节 no-server 的收窄表述**与**第 3 节"校对"术语归一(自动侧改称"结构闸门")**。
2. 点头后,我可先把 **ADR 0003(Proposed)草稿** + `docs/README.md` map 登记写出来(A 批),这是唯一"现在可落"的持久改动。
3. B 批(overview/AGENTS/schema/CI)留到实现启动时再动,避免文档超前代码。
