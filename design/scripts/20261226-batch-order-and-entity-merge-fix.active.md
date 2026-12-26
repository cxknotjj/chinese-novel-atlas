# 批次按数值排序并修复实体合并被早期批次覆盖的问题

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-26「检查蛊真人的数据是否有从小说中遗漏的」「按你觉得的顺序执行」 |

## 1. 原始诉求

> 检查蛊真人的数据是否有从小说中遗漏的 → 按你觉得的顺序执行。

对 `output/蛊真人` 做覆盖核查后发现：正文与章节抽取无遗漏（2283/2283 章逐字一致、229/229 批），但合并层把大量后期剧情数据覆盖回了早期批次：

- `scripts/novel_atlas/batches.py` 用 `sorted(Path(d).glob("batch-*.json"))` 按文件名字典序读批次。蛊真人的批次未补零，`batch-100.json` 排在 `batch-11.json` 前，最后处理的是 `batch-99.json`。
- 结果：1002 个实体的 `group`、12 个实体的 `attrs`、3 个实体的 `last_ch` 与实际章序最后一条记录不符（如方源 `group=僵盟` 应为 `大爱盟`、`修为=六转` 应为 `九转`、`last_ch=431` 应为 null）。
- 简介在 `absorb` 中取最长而非最新：458 个实体的 `desc` 停在中段剧情（方源停在 batch-124 的「七转蛊仙」阶段，最后 batch-229 已是「炼道成尊」）。
- 别名并簇时用同一个 `absorb` 直接覆盖主记录的 `attrs`/`last_ch`：常山阴（退场 431、身份狼王）并入方源后把方源改为 `身份=狼王`、`last_ch=431`。
- 另：`chunk-meta.json` 没有卷字段（`volume_count=0`），导致 `atlas/volumes.json` 只有 1 个默认卷，原文 6 卷未入库；`anomalies.json` 仍是只拆到 1000 章时生成的旧索引。

## 2. 目标与边界

**目标**

- `load_batches` 以及其它遍历批次的位置按批次号数值排序，`batch-100` 不会被排到 `batch-11` 前面。
- 同一实体的 `desc` 采用最后批次（按章序）的非空版本，而不是最长版本。
- 别名并簇只补主记录缺失的字段，不覆盖主记录的 `desc` / `attrs` / `last_ch` / `first_ch`。
- 别名并簇后双方落到同一实体的 `battles` 在合并清理阶段丢弃，避免 validate 规则 1 失败。
- 合并去重后失效的地图节点引用同步清理（蛊真人「宝黄天」重复地图节点）。
- 用修好的合并逻辑重跑蛊真人的 merge → mentions → validate → anomalies，使 `group` / `attrs` / `desc` / `last_ch` 回到全书最新状态，`anomalies.json` 覆盖全部 2283 章。
- 回填蛊真人的 6 卷信息到 `chunk-meta.json`，重跑 merge 后 `atlas/volumes.json` 有 6 卷、章节带 `volume`。
- 补齐高频道具/势力的独立条目与别名，并补「黄金家族」世界观设定；保留已有测试与其余书的输出不变。

**非目标**

- 不改抽取阶段提示词、不改批次 schema、不重切章节正文。
- 不改 `validate.py` 的规则集。
- 不在代码与测试中写入小说专有名词（测试数据用甲乙丙虚构代号）。
- 不处理与本次无关的 `output/fictional` 等样例书数据。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 批次读取顺序错位 | `scripts/novel_atlas/batches.py:28`；`load_batches('output/蛊真人/out')` 前 12 项为 `batch-01..10, batch-100..104`，最后为 `batch-99` | 文件名两位补零在 >99 批时字典序失真 |
| 方源属性停在旧值 | `output/蛊真人/out/batch-99.json` 设定 `修为=六转`；`batch-226.json` 为 `九转`；atlas 为 `六转` | 后批覆盖前批的字段被字典序最后的 batch-99 覆盖 |
| 方源 group/last_ch 错 | atlas `group=僵盟`、`last_ch=431`；batch-227..229 `group=大爱盟`；431 来自常山阴马甲的退场 | 前者批次顺序错位，后者别名并簇覆盖主记录 |
| 简介停在旧阶段 | `atlas/entities.json` 方源 desc 取自 batch-124；batch-229 为九转成尊版本；458 个实体 desc ≠ 最后一次批次 desc | `absorb` 的 `desc` 规则是「取最长」而非「取最新」 |
| 分卷为空 | `chunk-meta.json` `volume_count=0`、章节无 `vol`；`chapters/ch-0199.txt` 末尾有 `=== 第二卷：魔子出山 ===`；原文 6 卷 | chunk 未识别卷行，需回填 `chunk-meta.json` 的 `vol`/`vol_name` |
| 疑点索引过期 | `anomalies.json` mtime 2026-12-11，`coverage={chapters_done:1000, chapters_skipped:1283}`；全书重扫 298 条 vs 144 条 | 续跑后未重跑 anomalies |

事实与推断：以上均在现有代码与 `output/蛊真人` 数据上实测。测试将验证修复后的合并结果与按章序手工重算一致。

## 4. 方案

改动集中在 `scripts/novel_atlas/` 与一处 `output/蛊真人/chunk-meta.json` 数据回填。

1. **批次数值排序收口到 `batches.py`**
   - 新增 `batch_index(name)` 与 `batch_sort_key(path)`（正则 `batch-(\d+)`，非批次文件排后）。
   - `load_batches` 用 `batch_sort_key` 排序。
   - `merge/pipeline.py::_write_progress` 的 `rows.sort` 改用同一 key；`store.py::batch_files` 同样复用。
2. **`absorb` 区分「同实体跨批合并」与「别名并簇」**
   - `absorb(cur, e, source="", takeover=True)`：
     - `takeover=True`（`build_pool` 同正名跨批）：`desc` 非空即覆盖（后批为最新状态）；`last_ch`/`attrs` 维持现有后批语义。
     - `takeover=False`（`build_head` 吸收其它簇成员）：`desc` 仅补齐空值；`attrs` 用 `setdefault` 只补缺键；`last_ch` 不改主记录；其余 aliases / power_history / collection / parent / first_ch 合并不变。
   - `build_head` 中 `absorb(head, rec, "")` 改为 `absorb(head, rec, "", takeover=False)`。
3. **数据回填**：按章节文件里的 `=== 第X卷：名 ===` 标记与已确认的卷界（199/405/649/1021/1966 章末）把 6 卷 `vol`/`vol_name` 写入 `chunk-meta.json` 各章并更新 `volume_count=6`；不改 chapters/。
4. **补条目与别名**：把「异族大联盟」加入四族大联盟的 `aliases`；在首现章所在批次补「东方部族」「山盟蛊」「洞地蛊」「魂灯蛊」「命牌蛊」「血绳蛊」条目（id 用 `names.entity_id` 派生）。
5. **重跑**：`merge.py` → `mentions.py` → `validate.py` → `anomalies.py`，并核对关键指标。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 批次排序 | 数值排序，不改文件名 | 兼容已有 2 位批次名与已有批次产物 | 批量重命名批次文件（会牵动 mtime 与外部引用） |
| desc 口径 | 后批最新非空覆盖 | `desc` 描述当前身份/状态，与 group/attrs 的「后批为准」一致 | 继续取最长（会停在旧阶段） |
| 别名并簇字段 | 只补缺不覆盖 | 主记录身份优先，防马甲/别名实体反客为主 | 把别名成员与主记录同等对待（复现原 bug） |
| 分卷回填位置 | 写 `chunk-meta.json` | merge 的章节/卷以 chunk-meta 为源；改一文件即全链生效 | 手改 `atlas/`（违反单一真相） |
| 缺条目补充 | 补进 `out/batch-*.json` | atlas 只由 merge 生成；批次是唯一真相源 | 直接写 atlas JSON |
| 别名并簇后自对战 | 在 merge cleanup 丢弃双方相同的 battles | 批次内合法、并簇后非法；在唯一汇合点统一处理 | 改批次逐条删（只修一本书） |
| 黄金家族归类 | 设定条目（concept worldview），描述中注明又称黄金部族 | 原文是北原对巨阳血脉家族的统称，不是单一组织 | 建独立 entity |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/batches.py`、`merge/record.py`、`merge/cleanup.py`、`merge/pipeline.py`、`store.py`；同步副本 `skills/novel-atlas/scripts/`；`output/蛊真人` 的 `chunk-meta.json`、`spatial.json`、`out/batch-*.json`、`atlas/*`、`mentions.json`、`anomalies.json`、`merge-log.json`。
- 保持不变：批次 schema、章节正文、`lint_batch` 规则、其它书产物。
- 主要风险：desc 取最新后部分实体简介变短（会改变展示文案）；通过全量单测与蛊真人关键角色人工抽查覆盖。
- 回滚：代码单 commit 回退；`output/蛊真人` 为未入库数据，回滚前需依赖既有备份或按修复前批次/元数据重跑，不能从 git 恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_merge tests.test_batch_input_docs -v`（含新增 BatchOrderTest / EntityFieldTakeoverTest / SelfBattleCleanupTest） | 断言 batch-11 排在 batch-100 前、最新 desc 胜出、别名不覆盖主记录、并簇自对战被清 | 通过：test_merge 37 项通过 |
| 全量测试 | `python -m unittest discover -s tests -v` | 全部通过 | 通过：1004 项通过（同步 skill 副本后复跑） |
| CI 样例 | `release_check.py`、`validate.py --book output/fictional`、`build.py --book output/fictional --out .tmp/gzr-build-check`、`anomalies.py --book output/fictional --out .tmp/gzr-build-check`、`map_levels.py --book output/fictional`、`sync_skills.py --check`、`sync_version.py --check` | 全绿 | 通过：全部 exit 0，版本 4.35.0 与 skill 副本一致 |
| 真实书回归 | 对 `output/蛊真人` 重跑 lint_batch --all → merge → mentions → validate → anomalies，复查方源/白凝冰/黑楼兰/凤九歌字段、新增条目、volumes、anomalies 覆盖 | group/attrs/desc/last_ch 与全书最新一致；volumes=6；anomalies coverage 2283 | 通过：validate exit 0（121 条警告）；volumes 6 卷（v1 1-199 … v6 1967-2283）；anomalies coverage 2283/0，total 299；方源 group=大爱盟、desc 为成尊版；补齐 7 个实体/别名 + 黄金家族设定 |
| 重装验证 | 按 CI skills job 把 `skills/novel-atlas` 拷到临时目录运行 validate/build/anomalies/project/audit/compare | 脱离仓库可运行 | 通过：全部 exit 0，index.html / manifest / metrics.md 均生成 |

## 7. 决策记录

- 2026-12-26：用户确认按建议顺序直接执行，无需再逐项确认。
- 2026-12-26：文档口径统一为「最后批次非空 desc 胜出」；别名并簇采用只补缺策略。