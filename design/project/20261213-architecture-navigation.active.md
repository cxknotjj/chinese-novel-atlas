# 补一份 AI 可用的架构导航：入口→模块→产物加四张改动地图

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | project |
| 需求来源 | bug.md #59 |

## 1. 原始诉求

> bug 59：文档与实现漂移，且缺少给 AI 的架构导航……建议能生成的（字段表、错误码表、CLI 参数）从常量生成，其余用测试锁住关键句；再补一份短架构地图（入口→模块→产物、加一条 lint 规则要改哪几处）。

现状：仓库有 `WORKFLOW.md`（面向作者的阶段流程）、`skills/novel-atlas/references/*.md`（面向使用 skill 的 agent，讲命令怎么用），但没有一份面向**改这个仓库的 AI** 的地图。七次入口拆分（70–76）后，`scripts/` 下 26 个入口只做命令分发，规则全在 `scripts/novel_atlas/` 的 8 个子包里；这个结构对新进入的 AI 不透明，只能靠 grep 反推。

## 2. 目标与边界

**目标**

- `docs/ARCHITECTURE.md` 一份，读者是改仓库的 AI，回答三个问题：数据怎么流、某件事该改哪几个文件、哪个事实的唯一定义在哪。
- 入口清单与代码同步：新增入口漏登记时测试失败。
- 四张任务卡覆盖最高频的改动类型：加 lint 规则、加 CLI 参数、加地图字段、加 atlas 域。

**非目标**

- 不改任何 CLI 行为、数据结构、渲染逻辑。
- 不复制 `WORKFLOW.md` 的写作流程与 `references/` 的命令用法，只放链接。
- 不做自动生成的字段表/错误码表（属 bug 59 的前半句，单独立项）。
- 不进 skill 分发包：终端用户不需要内部结构。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 26 个入口只做命令分发，规则在包内 | `wc -l scripts/*.py`：最大入口 `build.py` 235 行、`atlas_map.py` 201 行；包内 `merge/` 14 个模块、`validate/` 6 个 | 入口→模块的映射无法从文件名推断，必须查 import |
| 无架构文档 | `ls docs/` 只有 `功能文档.md` 与 `screenshots/`；`references/` 只有 `map-research.md` | 59 的「缺导航」成立 |
| 枚举与错误码已集中，但没人知道 | `novel_atlas/enums.py`（实体类型/关系类型/概念类别/阵营/地理分支）、`diagnostics.py` 的 `CODES` 共 58 个 | 单点真相已存在，缺索引 |
| 引用解析已统一 | `refs.py` 的 `EntityIndex`，`lint.py:19` 与 `merge/pipeline.py:119-150` 共用 | 67 已解决，导航要写清这一点，防止再写第二套 |
| 入口参数挂载不统一 | `atlas_map.py` 的 `--book` 挂 4 处，其余入口 1 处 | 57 仍未解决，导航只如实标注，不在本次修 |

事实与推断：入口清单可由目录扫描得到（可靠）；「某类改动要动哪几处」需要人工按当前代码总结（推断，随实现变化，因此要配测试锁入口、其余靠评审）。

## 4. 方案

新增 `docs/ARCHITECTURE.md`，五节：

1. **数据流水线**：`原文 → chapters/ → out/batch-*.json → atlas/*.json → site/index.html`，每条箭头标谁写、谁读、失败停在哪。
2. **入口→模块→产物**：26 个入口一张表，标「写作流程 / 查询辅助 / 发布维护」三类，以及委托的包模块、读写的产物。
3. **改动地图**：四张任务卡，按顺序列出要改的文件。
4. **单点真相表**：枚举、错误码、层级规则、引用解析、中文数字与句式、书目读写的唯一来源。
5. **目录职责**：每个子包一句话。

`AGENTS.md` 顶部加一行指针（`改代码前先读 docs/ARCHITECTURE.md`），不复制内容。

新增 `tests/test_architecture_doc.py`：
- 每个 `scripts/*.py`（排除 `_bootstrap.py`）必须在文档中出现；
- 文档里以 `novel_atlas/…py` 形式给出的路径必须真实存在。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 位置 | `docs/ARCHITECTURE.md` | 读者是仓库内 AI 与开发者，不是 skill 终端用户；`AGENTS.md` 放约束，地图独立成文避免互相稀释 | 并入 `AGENTS.md`（会过长）；放 `skills/references/`（随包分发无必要） |
| 粒度 | 只写「改哪几处」，不写「为什么这样分层」 | 设计理由易随实现变化，是漂移高发区；任务卡只描述文件顺序，稳定得多 | 写完整设计说明（更长、更快过时） |
| 防过时 | 只加「入口必须登记」一条测试 | 入口增删是最高频的结构变化；模块职责描述无法可靠自动校验 | 全量生成（字段表/错误码表另立项） |
| 与 57 的关系 | 本次只标注现状，不统一 CLI | 57 是独立改动，混进来会让本方案无法单独回滚 | 顺手统一 `--book` 挂载 |

## 5. 影响范围、风险与回滚

- 影响：新增 `docs/ARCHITECTURE.md`、`tests/test_architecture_doc.py`；`AGENTS.md` 加一行指针。
- 保持不变：所有入口脚本、包模块、数据产物、CLI 参数与退出码、skill 分发包内容。
- 主要风险：文档写成目录树式罗列 → 可发现性差 → 用「任务卡优先、目录职责压到最后一节一句话」规避；入口清单漏项 → 由新测试拦住。
- 回滚：删除两个新文件、撤销 `AGENTS.md` 一行，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `pytest tests/test_architecture_doc.py -q` | 26 个入口全部登记；表内路径存在 | 通过：5 passed。另做负向验证——删掉 `chunk.py` 行并把一个模块路径改成不存在，结果 2 failed 并精确点名 `chunk.py` 与 `enums_gone.py`，恢复后 5 passed |
| 全量 | `pytest tests -q` | 无失败 | 通过：625 passed + 583 subtests（新增 5 条） |
| 文档门禁 | `pytest tests/test_design_docs.py -q` | 本方案通过 | 通过：25 passed |
| 真实书产物 | 不改代码、无需重跑；核对文档提到的产物在 `output/蛊真人` 真实存在 | 除需运行才产生的 `review/` 外全部命中 | 通过：`chapters/`、`chunk-meta.json`、`front-matter.txt`、`out/batch-*.json`、`out/failures.jsonl`、`merge-log.json`、`realms.scan.json`、`realms.json`、`anomalies.json`、`index.html` 均在；`review/` 需跑 `audit` 后才有（`review/web.py:153` 确认落点），`atlas/` 15 个域与文档一致 |
| 重装验证 | `sync_skills.py --check` | 指纹不变（本次不进 skill 包） | 通过：指纹 08fa4226da24，与改动前一致 |

## 7. 决策记录

- 2026-12-13：用户确认按建议执行——位置 `docs/ARCHITECTURE.md`、粒度只写「改哪几处」、加「入口必须登记」测试。
- 2026-12-13：范围收窄为 bug 59 的后半句（架构导航）；前半句「字段表/错误码表从常量生成」不在本次，避免一份方案做两件事。
