# Process summary

- destination: 落地 ZDict 运行时本地词条层 (spec #1 / ADR 0003)
- is_complete: True

## Tasks

| id | name | status | completed_at |
| --- | --- | --- | --- |
| 0 | 运行时骨架与 actor 身份（stdio MCP + worktree 布局） | 已完成 | 2026-12-09 20:43:28 |
| 1 | 结构闸门（复用 checker + reviewed_by-on-proposal 拒绝） | 已完成 | 2026-12-10 14:41:32 |
| 2 | LocalDictBase 与 sync_base（显式、flock、重算） | 已完成 | 2026-12-09 21:13:47 |
| 3 | 提案账本 = commit + trailer（append-only 四意图） | 已完成 | 2026-12-10 15:00:48 |
| 4 | 读语义（base + pending / list / scan / search_by_state） | 已完成 | 2026-12-10 00:33:25 |
| 5 | review_diff（Agent 可调联合分歧视图） | 已完成 | 2026-12-10 09:20:06 |
| 6 | open_pr（渲染 |unit|base|diff| + 推分支建 PR） | 已完成 | 2026-12-10 11:15:43 |
| 7 | stale 处置 / rebase_branch 显式工具 | 已完成 | 2026-12-10 15:17:53 |
| 8 | B 批文档与 CI 联动（overview/AGENTS/schema/CI） | 已完成 | 2026-12-10 15:31:50 |
| 9 | 测试（temp-git fixture，单 seam 驱动 MCP 工具面） | 已完成 | 2026-12-10 16:19:22 |

## Cross-plan blocks (§3.6 F2 商图边)

| edge_id | from (kind#id @ plan) | to (kind#id @ plan) |
| --- | --- | --- |
| 0 | ticket#0 @ 0 | ticket#1 @ 0 |
| 1 | ticket#1 @ 0 | ticket#2 @ 0 |
| 2 | ticket#2 @ 0 | ticket#7 @ 2 |
| 3 | ticket#3 @ 1 | ticket#4 @ 1 |
| 4 | ticket#1 @ 0 | ticket#10 @ 3 |
| 5 | ticket#7 @ 2 | ticket#10 @ 3 |
| 6 | ticket#5 @ 1 | ticket#11 @ 3 |
| 7 | ticket#10 @ 3 | ticket#11 @ 3 |
| 8 | ticket#6 @ 1 | ticket#12 @ 3 |
| 9 | ticket#10 @ 3 | ticket#12 @ 3 |
| 10 | ticket#4 @ 1 | ticket#13 @ 3 |
| 11 | ticket#10 @ 3 | ticket#13 @ 3 |
| 12 | ticket#7 @ 2 | ticket#14 @ 4 |
| 13 | ticket#10 @ 3 | ticket#14 @ 4 |
| 14 | ticket#14 @ 4 | ticket#15 @ 4 |
| 15 | ticket#9 @ 2 | ticket#16 @ 4 |
| 16 | ticket#14 @ 4 | ticket#16 @ 4 |
| 17 | ticket#9 @ 2 | ticket#17 @ 5 |
| 18 | ticket#10 @ 3 | ticket#17 @ 5 |
| 19 | ticket#17 @ 5 | ticket#18 @ 6 |
| 20 | ticket#9 @ 2 | ticket#19 @ 7 |
| 21 | ticket#13 @ 3 | ticket#19 @ 7 |
| 22 | ticket#13 @ 3 | ticket#20 @ 8 |
| 23 | ticket#4 @ 1 | ticket#21 @ 8 |
| 24 | ticket#5 @ 1 | ticket#22 @ 8 |
| 25 | ticket#2 @ 0 | ticket#23 @ 9 |
| 26 | ticket#10 @ 3 | ticket#23 @ 9 |
| 27 | ticket#14 @ 4 | ticket#23 @ 9 |
| 28 | ticket#4 @ 1 | ticket#24 @ 9 |
| 29 | ticket#23 @ 9 | ticket#24 @ 9 |
| 30 | ticket#7 @ 2 | ticket#8 @ 2 |
| 31 | ticket#8 @ 2 | ticket#9 @ 2 |

## Finding multi-membership (§3.4)

| finding_id | plans | status |
| --- | --- | --- |
| 0 | - | 已完成 |
| 1 | - | 已完成 |
| 2 | - | 已完成 |
| 3 | - | 已完成 |

## Ticket materialization (§7 Q1 derived_from_finding + parent_id + §2 ref)

| ticket_id | ref | derived_from_finding | parent_id | task_id | status |
| --- | --- | --- | --- | --- | --- |
| 0 | gh#1 | - | - | 0 | 已完成 |
| 1 | gh#1 | - | - | 0 | 已完成 |
| 2 | gh#1 | - | - | 0 | 已完成 |
| 3 | gh#1 | - | - | 1 | 已完成 |
| 4 | gh#1 | - | - | 1 | 已完成 |
| 5 | gh#1 | - | - | 1 | 已完成 |
| 6 | gh#1 | - | - | 1 | 已完成 |
| 7 | gh#1 | - | - | 2 | 已完成 |
| 8 | gh#1 | - | - | 2 | 已完成 |
| 9 | gh#1 | - | - | 2 | 已完成 |
| 10 | gh#1 | - | - | 3 | 已完成 |
| 11 | gh#1 | - | - | 3 | 已完成 |
| 12 | gh#1 | - | - | 3 | 已完成 |
| 13 | gh#1 | - | - | 3 | 已完成 |
| 14 | gh#1 | - | - | 4 | 已完成 |
| 15 | gh#1 | - | - | 4 | 已完成 |
| 16 | gh#1 | - | - | 4 | 已完成 |
| 17 | gh#1 | - | - | 5 | 已完成 |
| 18 | gh#1 | - | - | 6 | 已完成 |
| 19 | gh#1 | - | - | 7 | 已完成 |
| 20 | gh#1 | - | - | 8 | 已完成 |
| 21 | gh#1 | - | - | 8 | 已完成 |
| 22 | gh#1 | - | - | 8 | 已完成 |
| 23 | gh#1 | - | - | 9 | 已完成 |
| 24 | gh#1 | - | - | 9 | 已完成 |

## Finding derivation (§3.5 形态② finding→finding / 形态③ finding→task)

| source_finding | target_kind | target_id |
| --- | --- | --- |

## Guardrail findings / 护栏型发现 (§3.5 — promote to durable decision record)

| finding_id | status | md_path |
| --- | --- | --- |
