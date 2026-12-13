# 收口 AI 反馈环：零章节失败、泛名引用一致、测试改走包 API

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #48、#51、#64；用户原话「从vibecoding可维护性角度处理那些」 |

## 1. 原始诉求

> 从vibecoding可维护性角度处理那些

上一轮核实确认 `bug.md` 中仍有 14 条成立、3 条部分成立。用户从 **vibe coding 可维护性** 角度列出候选，随后明确只处理第一批：`#48`、`#51`、`#64`。这三项直接决定 AI 反馈环是否可信：

- `#48`：零章节仍退出 0，CI 或代理会把「什么都没生成」当成功。
- `#51`：`EntityIndex` 对「姓氏+氏」的解析口径与 merge 不一致，自检放行、merge 解析不出。
- `#64`：测试仍从入口脚本和 lint 实现细节导入，重构后容易碎。

本次不扩大成 `#47` 聚合审计、`#58` 测试体系重写、`#68` 命名收敛、`#45/#59` 文档漂移，也不碰地图决策 `#11/#16`、境界解析 `#41/#42`、分发环境 `#43`。这些需要单独的设计或环境操作。

## 2. 目标与边界

**目标**

- `chunk.py` 在「一章都没写出」时，终端和 `--json` 都退出 1；只要写出至少一章，部分短章被跳过仍退出 0。
- `EntityIndex` 与 merge 对「姓氏+氏」同名分属不同 group 的口径一致：不把该正名当作可解析引用；同一 group 或唯一记录仍按正名解析。
- `tests/test_audit_fixes.py` 与 `tests/test_place_levels.py` 的规则测试从 `novel_atlas` 包导入，不再依赖入口脚本或 lint 的实现变量。

**非目标**

- 不改 `merge` 的最终归并结果：两个「李氏」分属两府仍各自成条。
- 不改部分短章被丢弃时的退出码、`chunk-meta.json` 字段或 `--min-chars` 语义。
- 不做 `#47` 的空间关系错误聚合，也不把 `spatial_relations` 加进 `atlas_map audit`。
- 不做 `#58` 的大规模测试重构；本次只改与 `#64` 直接相关的两个测试文件。
- 不修改 `#68` 的 `load_chapters` 命名；其核心读取已收敛到 `book.read_chapters`，剩余同名函数是不同返回结构的薄包装。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 零章节退出 0 | `scripts/chunk.py:95-99` 的 `--json` 分支固定 `return 0`；普通分支调用 `print_report` 后没有返回值；`emit_result` 也把 `emit_json` 的 code 固定为 0。临时目录构造 12 段短文本实测「写出章节 0」，`EXIT_CODE=0`。 | 失败没有传到进程退出码；JSON 的 `ok` 也会是 true。 |
| 泛名自检与 merge 分叉 | 实测同一批两个「李氏」分属「甲府」「乙府」：`EntityIndex.ref("李氏")` 返回 `e_da5dee00`；`merge_entities(..., with_names=True)` 生成两条记录，`name_map` 为 `{"李氏": None}`。`scripts/novel_atlas/merge/cluster.py:42` 按 group 拆分，`scripts/novel_atlas/refs.py:81-121` 未处理该例外。 | `EntityIndex` 只按 name/type 建索引，不知道 merge 的 group 拆分规则。 |
| lint 还有一次兜底放行 | `scripts/novel_atlas/lint.py:123-134` 的 `ref_ok` 在 `scope.ref()` 失败后，只要正名出现在本批 `local_names` 就放行；`local_names` 包含分属两府的「李氏」。 | 即使 `EntityIndex` 不解析，lint 仍会放过；必须同时收紧兜底。 |
| 测试仍耦合入口/实现 | `tests/test_audit_fixes.py:48-55` 从 `place_levels` 与 `novel_atlas.lint` 取 `place_type_level`，还读 `lint.py` 源码字符串；`tests/test_place_levels.py:23-24` 导入 `lint_batch` / `place_levels`，并在 `:294` 调 `lint_batch.check`。 | 规则已经迁入包内，但测试仍在锁入口和实现细节。 |

事实与推断：`#48` 的普通输出和 JSON 输出是两条独立返回路径，必须都改；`#51` 的精确对齐只需要在 `EntityIndex` 里判断「姓氏+氏」且 group 集合大于 1，不需要重写 merge。

## 4. 方案

- `scripts/novel_atlas/chunking/write.py`：`emit_result` 按 `records` 是否为空选 `code=0/1`，写入 `emit_json` 并返回该 code；`status` 继续用 `needs_attention` 表示零章节。
- `scripts/chunk.py`：`--json` 分支返回 `emit_result(...)`；普通分支在 `print_report` 后返回 `0 if records else 1`；文件末尾改为 `raise SystemExit(main())`，让返回值成为进程退出码。模块 docstring 补退出码约定。
- `scripts/novel_atlas/refs.py`：`from_batches` 额外收集每个正名的 group 集合；对命中 `GENERIC_NAME_RE` 且 group 集合大于 1 的正名，移出 `name_ids` 并加入 `ambiguous`。`hint()` 的文案从「多个类型不同」改为同时覆盖「同名不同类型 / 泛称分属不同 group」。
- `scripts/novel_atlas/lint.py`：`ref_ok` 的本批兜底只放行非 `GENERIC_NAME_RE` 正名；这样同名不同类型仍由 `entity_name_ambiguous` 单独报，不重复刷端点错误，分府「李氏」则会报端点不存在。
- 测试：`test_reference_by_name.py` 增加分府「李氏」的 `EntityIndex`/merge/lint 契约；`test_chunk_dropped.py` 增加零章节终端和 JSON 两条退出码测试；`test_audit_fixes.py` 用 `check()` 行为断言替代源码字符串断言；`test_place_levels.py` 改为从 `novel_atlas.lint` / `novel_atlas.places` 导入。
- 文档：`skills/novel-atlas/references/analyze.md` 和 `WORKFLOW.md` 的 chunk 退出码说明补「零章节退出 1」；`batch_template.md` 的泛名规则补一句。`bug.md` 只回写 `#48/#51/#64` 的决断结果。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 零章节退出码 | 终端和 JSON 都返回 1；部分短章被跳过仍返回 0 | 零章节是整体失败，部分短章是正常边界；JSON 的 `ok` 必须与退出码一致 | 只改终端、不改 JSON（会让机器消费者继续误判） |
| 泛名解析范围 | 只对 `GENERIC_NAME_RE` 且 group 集合 >1 的正名判为不可解析；同一 group 或唯一记录仍可解析 | 精确复刻 merge 的 group 拆分条件，不扩大打击面 | 把所有「姓氏+氏」一律排除（会误伤单府唯一人物） |
| lint 兜底 | 兜底只放行非泛名；同名不同类型的既有去重逻辑保留 | 分府泛名必须报错；同名不同类型已有专门错误，避免重复噪音 | 删掉兜底（会让同名不同类型多报一条端点错误） |
| 测试改法 | 规则测试从包 API 导入，CLI 测试继续起进程 | 单元测试锁行为，端到端测试锁 CLI；两者职责分开 | 继续读源码字符串断言（重构即碎，正是 #64） |

## 5. 影响范围、风险与回滚

- 影响：`chunk.py` 退出码与 JSON `ok`；`refs`/`lint` 对分府泛名的引用判定；两个测试文件；`analyze.md` / `WORKFLOW.md` / `batch_template.md`；`bug.md` 的 `#48/#51/#64` 状态。
- 保持不变：merge 的实体输出、`chunk-meta.json` 字段、部分短章退出 0、`--min-chars 0` 行为。
- 主要风险：已有脚本依赖 `chunk.py --json` 零章节仍返回 0 → 会在 CI/代理里变成失败。这是本次要修的行为，需在文档和测试中明确；若下游确实需要「空结果但成功」，应改用 `--min-chars 0` 或检查 `chapters_written`。
- 回滚：按提交回滚；无数据迁移，不需要清理 `atlas/`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_chunk_dropped tests.test_reference_by_name tests.test_audit_fixes tests.test_place_levels tests.test_lint_cross -q` | 零章节退 1；分府李氏 lint/merge 均不解析；`寒山门` 不误报 L3；测试不再导入入口脚本 | **通过**：`Ran 85 tests ... OK`（4.13s） |
| 全量回归 | `python -m unittest discover -s tests -q` | 不引入新失败；既有基线保持 | **通过**：`Ran 661 tests ... OK`（52.6s）；首次失败仅为未同步 skill 副本，同步后通过 |
| 真实书回归 | `python scripts/lint_batch.py --book output/凡人修仙传 --all --no-log --json`；读取 `chunk-meta.json` | 真实书的批次与跨批检查不变，章节写出数不变 | **通过**：80 批 / 0 error / 306 warning / 19 cross warning；`chapters_found=2443`、`chapters_written=800`、`chapters_skipped=0`；真实书 `李氏` 分属 `七玄门` / `其他`，但无正名引用依赖 |
| 重装验证 | `python scripts/pack_skill.py --out <tmp>/novel-atlas-4.11.0.zip` → 干净解压 → 用包内 `chunk.py` 跑全短章与部分短章 | 包内 140 文件；全短章退 1，部分短章退 0 | **通过**：干净包 140 文件，`ZERO_EXIT=1`，`PARTIAL_EXIT=0`；`sync_skills.py --check` 与 `sync_version.py --check` 均通过 |

## 7. 决策记录

- 2026-12-13：用户要求「从vibecoding可维护性角度处理那些」，先列候选；随后明确「改第一批吧」，本次只做 `#48/#51/#64`，`#45/#59/#63` 等留到后续批次，不搭车。
- 2026-12-13：`#48` 选择终端与 JSON 同步失败，部分短章仍成功；理由是 AI/CI 首先读退出码与 `ok`，不能只改人类可读输出。
- 2026-12-13：`#51` 采用「`GENERIC_NAME_RE` + group 集合 >1」精确对齐 merge，而不是把所有姓氏+氏一刀切；理由是不误伤单府唯一人物，同时覆盖已复现的分府场景。
- 2026-12-13：`#64` 只改规则测试的导入面，CLI 端到端测试继续起进程；不启动 `#58` 的全量测试重构。
- 2026-12-13：实现按方案完成，无偏离；全量 unittest 661 项通过，真实书 80 批 lint 0 error，干净包零章节退 1、部分短章退 0。
