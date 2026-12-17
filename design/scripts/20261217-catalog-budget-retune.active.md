# 上调目录预算并补全子 agent 分派路径

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「18000字符有点少了吧，另外这个catalog是全量注入给子agent吗」 |

## 1. 原始诉求

> 用户认为 18,000 字符的紧凑目录默认预算偏小，并追问目录是否全量注入给子 agent。核查确认没有全量注入：代码只写 `catalog.md` 与 `catalog-full.md`，子 agent 读紧凑目录、必要时 grep 全量索引。用户选择把默认预算调到 32k，并在分派指令里明确两个目录文件的路径。

`20261217-catalog-budgeted-context.active.md` 已交付压缩视图 + 全量索引，但默认预算按旧输出体量取保守值，实体可见量偏低；同时「分派指令必须自包含」的清单没有列目录路径，子 agent 可能不知道去哪里读目录。

## 2. 目标与边界

**目标**

- 默认预算从 18k 上调到 32k，真实书的地点与未回收伏笔全部可见，实体可见量明显增加。
- `SKILL.md` 与 `analyze.md` 的「分派指令必须自包含」清单明确 `catalog.md` 与 `catalog-full.md` 路径。
- 不改变「紧凑目录 + 全量索引、按需 grep、不改 lint」的既定设计。

**非目标**

- 不改截断策略、排序规则、CLI 参数名或 atlas / 批次契约。
- 不把全量索引注入子 agent 上下文；它仍只在磁盘上供 grep。
- 不改之前的真实书产物、`demo/` 或其他功能。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 18k 下实体可见量偏低 | 本机实测：凡人修仙传 243/714 实体、蛊真人 253/1344 实体；地点与伏笔分别 217/217、264/348（蛊真人伏笔未全显） | 预算过保守，用户判断成立 |
| 32k 明显改善 | 同一测量：32k 时凡人 621/714 实体、蛊真人 576/1344 实体，两本书的地点与伏笔全部可见 | 32k 是提示词体积与可用性的合理折中 |
| 没有全量注入 | `catalog.py` 只写文件；`analyze.md:209` / `SKILL.md:46` 的分派清单只列模板、输出与自检命令，没有目录路径 | 需要补文档，而不是改代码注入逻辑 |
| 旧方案已 ACTIVE 并提交 | `design/scripts/20261217-catalog-budgeted-context.active.md`，提交 `5ba2f86` | 行为与流程变更必须另起方案，旧方案改 SUPERSEDED |

事实与推断：预算数值来自本机真实书运行，不是文档里的稳定事实；不把易变数字写进手册，只通过测试锁定默认值。

## 4. 方案

1. `scripts/catalog.py` 的 `DEFAULT_MAX_CHARS` 由 18,000 改为 32,000；CLI 契约生成块随之更新。
2. `skills/novel-atlas/SKILL.md` 与 `skills/novel-atlas/references/analyze.md` 的「分派指令必须自包含」条目补上 `catalog.md` 与同名 `-full` 索引的绝对路径要求，并强调全量索引不注入、只用 grep。
3. 新增测试锁定默认值与两份文档的分派清单；`sync_skills.py` 同步生成副本。
4. 新方案验收后转 ACTIVE，旧方案改名 `.superseded.md` 并注明被本方案替代；`bug.md` #79 的方案引用改指向本方案。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 默认预算 | 32,000 字符 | 用户 2026-12-17 确认；地点与伏笔全显，实体可见量约为旧默认的两倍多 | 24k：实体仍偏少；保持 18k：用户已认为太小 |
| 子 agent 目录获取 | 文档补路径，代码不注入 | 用户 2026-12-17 确认；保持提示词体积可控 | 把全量索引塞进分派 prompt：回到 4–6 万字符膨胀问题 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/catalog.py`、`tests/test_catalog.py`、`skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/analyze.md`、`skills/novel-atlas/references/cli-contract.md`、skill 生成副本、两份方案文档与 `bug.md`。
- 保持不变：截断触发条件、排序、参数名、`catalog-full.md` 的生成方式、lint/validate/merge、atlas 与页面。
- 主要风险：32k 让每次目录提示词约翻倍 → 属于用户明确接受的权衡；文档路径写错 → 由新增文档测试与干净包验证发现。
- 回滚：回滚本次提交即可；不写 atlas、不改批次，不需要数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 新增默认预算与文档路径测试后先跑 `tests.test_catalog` | 旧实现失败 | 通过：2 failures（18k ≠ 32k、分派清单缺 `catalog-full.md`） |
| 单元 / 契约 | `python -m unittest tests.test_catalog.py tests.test_contract_docs.py -q` | 默认 32k；两份文档分派清单含目录路径；CLI 契约同步 | 通过：18 项 OK |
| 真实书回归 | 对凡人修仙传、蛊真人、`output/fictional`、`output/遮天` 跑默认 `catalog.py` | 短书输出仍不变；长书地点与伏笔全部可见，紧凑目录不超过 32k | 通过：fictional / 遮天逐字节不变；凡人修仙传 31,967 字符、地点 217/217、伏笔 237/237；蛊真人 31,989 字符、地点 222/222、伏笔 348/348；头部哈希与全量索引一致 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：748 tests OK |
| 重装验证 | 打包解压 skill 到临时目录，跑短书与长书 `catalog.py` | 新默认值在干净包内生效，全量索引仍写出 | 通过：包 144 文件 / 1.81 MB；短书 319 字符、长书 31,969 字符，两份全量索引写出；`sync_skills.py --check` 指纹 6383d404e999、`sync_version.py --check` 4.14.0、`release_check.py` 通过 |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认 32k 默认预算（否掉 24k 与保持 18k），并确认在分派指令里补 `catalog.md` / `catalog-full.md` 路径；全量索引仍不注入，只按需 grep。
- 2026-12-17（结案）：所有验证通过；旧方案 `20261217-catalog-budgeted-context.active.md` 改为 SUPERSEDED，由本方案承接默认值与分派文档调整。
