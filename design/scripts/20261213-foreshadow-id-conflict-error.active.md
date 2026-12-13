# 同一个伏笔 id 指两件事从提示升成跨批错误

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #77 的后续；用户「修」（在两本本地书的数据也修完后升硬门禁） |

## 1. 原始诉求

> 上一轮把「同一伏笔 id 在不同批次指不同内容」做成 warning，理由是当时《蛊真人》有 24 处、判 error 会让真实书无法合并。用户要求把另外两本本地书也修掉，再按原计划升级成硬门禁。

三本书的 `out/` 批次现已按同一口径修完（`_b` 改名 + 同簇措辞统一）：《蛊真人》正式副本、`output/蛊真人` 旧副本、`output/凡人修仙传`。三本 `lint_batch --all` 都是 **0 错误 · 0 条伏笔冲突**，跨批检查里没有这类输入了。

## 2. 目标与边界

**目标**

- `check_cross_batch` 对同 id 多内容从 warning 改成 error，文案不变（保持可操作）。
- 跨批 error 不可被 `--allow-lint-errors` 跳过，`merge` 在合并前挡住；和「id 跨表重名」同级别。
- 三本本地书重跑 lint / merge / build 全部退出码 0。

**非目标**

- 不改伏笔归并算法、引用契约与 `foreshadow_id_map`。
- 不自动修数据：新书出现这类输入时只报错，由人决定留哪条、改哪个 id。
- 不改错误码体系（沿用 `cross_batch`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| warning 不阻断合并 | `lint.py` 的 `report.warn("cross_batch", ...)`；`merge/pipeline.py` 只对 `cross_errs` 调 `SystemExit(1)` | 同 id 指两件事仍能合并进 atlas，章节引用落到先出现的那条 |
| 三本书现已干净 | 修完后 `lint_batch --all --json`：《蛊真人》168 警告 / 55 跨批、`output/蛊真人` 同、`output/凡人修仙传` 306 警告 / 19 跨批，伏笔冲突 0、错误 0 | 升级不会挡住现有数据 |
| 同类问题已是 error | `check_cross_batch` 的「一个 id 对应多个地名」「id 跨表重名」都是 error | 同一 id 指两件事属于同级的数据身份冲突 |

## 4. 方案

- `novel_atlas/lint.py`：那一条 `report.warn` 改成 `report.err`，同时更新注释（去掉「判 warning 不判 error」的理由，写明跨批 error 不可跳过）。
- `scripts/lint_batch.py` 的模块 docstring：把「伏笔 id 同表多内容」加进跨批检查的 error 清单。
- `tests/test_foreshadow_id_map.py`：`test_same_id_different_content_warns` 改成断言 errors 里有一条；同内容用例保持无 error。
- 版本与文档：4.10.0、CHANGELOG、`ARCHITECTURE.md` 不需要改（错误码与 `lint_batch` 入口没变）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 升级时机 | 三本本地书都修完再升 | 避免升级当天就挡住现成的书 | 先升再逐个修：期间 merge 全红 |
| 错误文案 | 原样保留 | 文案里已写明「基 id 归先出现的那条 / 请给其中一条换一个 id」，可直接照做 | 改成泛化文案 |
| 级别 | error（与 id 撞车同级） | 都是身份冲突，warning 只能靠人看输出 | 保持 warning：数据修完后就失去意义 |

## 5. 影响范围、风险与回滚

- 影响：`novel_atlas/lint.py`、`lint_batch.py` 的 docstring、两份测试文件、版本与 CHANGELOG；`skills/novel-atlas/scripts/*` 由 `sync_skills.py` 重建。
- 保持不变：伏笔映射、引用契约、`atlas/` 结构、三本书的数据。
- 主要风险：还有未发现的本地书带同类输入 → 三本已知书都验过；其他书暴露后按同一清单修数据即可。
- 回滚：单个提交回退；不需要数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 全量通过；冲突用例断言 error | 通过：657 passed / 602 subtests（`test_same_id_different_content_is_an_error`） |
| 三本真实书 | 各跑 `lint_batch --all --json` 与 `merge` | 0 错误、0 条伏笔冲突；merge 退出码 0 | 通过：《蛊真人》100 批 0 错误 / 168 警告 / 跨批 55；`output/蛊真人` 同；`output/凡人修仙传` 80 批 0 错误 / 306 警告 / 跨批 19；三本伏笔冲突 0，`merge` → `mentions` → `merge` → `build` 全为 0 |
| 重装验证 | `sync_skills.py --check` → 解压 zip 复跑 `lint_batch --all` | 指纹零漂移，入口可用 | 通过：指纹 `0ff846bc0fea`（缺 0 · 旧 0 · 余 0）；zip 2.04 MB / 140 文件；解压后对《凡人修仙传》跑 `lint_batch --all` 得 0 错误 / 306 警告 / 跨批 19，与仓库一致 |

## 7. 决策记录

- 2026-12-13：用户「修」指先修 `output/` 下两本书，再按此前说好的升级成 error。
- 2026-12-13（书面自审）：`output/` 下三本书都是本地产物，本次只改 `out/` 与派生的 `atlas/`、`mentions.json`，仓库不新增数据文件。
- 2026-12-13：数据修复用同一个可复用脚本按 merge 的口径（相似度 >0.62，线索不同且 <0.92 不并）处理：《蛊真人》23 改名 / 11 措辞统一，`output/蛊真人` 23 改名 / 6 统一，`output/凡人修仙传` 5 改名 / 11 统一。改前 `out/` 与 `atlas/` 均备份为 `*.bak-before-ids/`。
- 2026-12-13：升级后三本书仍能通过，说明这份 error 是「修完数据才生效」的门禁；新书若出现同类输入，得先按清单修数据再合并。
