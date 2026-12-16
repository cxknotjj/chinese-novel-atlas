# CLI 参数契约

本文件是生成产物：参数表来自各脚本的 `build_parser()`，由 `novel_atlas/cli_contract.py` 渲染；改参数后重跑生成并更新本块，`tests/test_contract_docs.py` 会比对。

覆盖六个流程与查询/导出/地图脚本（`novel_atlas/schema.py` 的 `TOOL_SCRIPTS`）。仓库维护脚本（`sync_version.py`、`sync_skills.py`、`pack_skill.py`、`release_check.py`）不随 skill 分发，不在此表。

<!-- BEGIN cli-contract -->
### CLI 参数表（由各脚本 `build_parser()` 生成）

下表由 `novel_atlas/cli_contract.py` 反射各入口的 `build_parser()` 生成；改参数后重跑渲染更新本块，`tests/test_contract_docs.py` 会比对。

#### `chunk.py`

把整本小说切成章节文件（写入书目录）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（不存在会自动创建） |
| `--src` | 字符串 | — | 是 | 原文文件（.txt / .md / .epub） |
| `--limit` | 整数 | `0` | — | 只保留前 N 章（--range ch1-chN 的简写，两者不能同时用） |
| `--range` | 字符串 | `""` | — | 只保留指定章段，如 ch1-ch50 / ch50- / -ch50 |
| `--min-chars` | 整数 | `300` | — | 少于这么多字的章直接丢弃（默认 300；短篇/样章用 0） |
| `--mode` | 字符串 | `""` | — | 强制指定模式名，跳过自动探测 |
| `--quiet` | 开关 | `false` | — | 不打印逐章明细，只留最终统计 |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

#### `catalog.py`

从已写批次生成权威实体/伏笔目录，供后续批次复用 id

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--before` | 字符串 | `""` | — | 只读入该批次之前的批次（如 batch-07）；默认读全部 |
| `--out` | 字符串 | `""` | — | 写入文件（默认打印到 stdout） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

#### `lint_batch.py`

抽取批次校验（单批或全部批次）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--batch` | 字符串 | — | — | 批次名（batch-08）或批次文件路径 |
| `--all` | 开关 | `false` | — | 校验书目录 out/ 下所有 batch-*.json（逐批 + 跨批一致性） |
| `--no-log` | 开关 | `false` | — | 不往 out/failures.jsonl 追加失败记录（调试用） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

#### `merge.py`

把抽取批次合并为 atlas/ 切片

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--title` | 字符串 | `""` | — | 覆盖书名（默认 meta.json → 源文件名） |
| `--author` | 字符串 | `""` | — | 覆盖作者（默认 meta.json → 源文件名） |
| `--genre` | 字符串 | `""` | — | 覆盖题材（默认 meta.json，再默认 未标注） |
| `--platform` | 字符串 | `""` | — | 覆盖平台（默认 meta.json） |
| `--status` | 字符串 | `""` | — | 完结 / 连载中 / 太监（默认 meta.json，再默认 完结） |
| `--elapsed` | 整数 | `0` | — | 处理耗时（秒），写入 meta.elapsed_sec |
| `--allow-lint-errors` | 开关 | `false` | — | 批次自检有 error 也强行合并（不推荐） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

#### `realms.py`

扫描境界体系：产出 scan 层 / 合成权威 / 校验

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ / chapters/ / out/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `realms.py scan`

只扫描并打印报告（默认，不写文件）

无专属参数。

##### `realms.py write`

扫描 → realms.scan.json → 合成 realms.json

无专属参数。

##### `realms.py synthesize`

只按 scan + overrides 重新合成 realms.json

无专属参数。

##### `realms.py review`

按可疑度列出待确认项与低置信候选

无专属参数。

##### `realms.py check`

分级校验 realms.json

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `spec`（位置参数） | 字符串 | `""` | — | 体系文件路径（相对书目录或绝对路径） |

#### `mentions.py`

伏笔提及追踪（沉默时长 / 状态重算）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ 与 chapters/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `mentions.py scan`

生成 mentions.json（默认，不改 atlas/）

无专属参数。

##### `mentions.py report`

扫描后打印沉默时长统计

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--min-silent` | 整数 | `50` | — | 只列沉默超过这么多章的（默认 50） |

##### `mentions.py apply`

把重算后的提及状态写回 atlas/

无专属参数。

##### `mentions.py places`

反查地点首现章，产出 place-first-check.json

无专属参数。

#### `place_levels.py`

检查/推导/审计地点 L1–L4 与 branch

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ / chapters/ / out/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `place_levels.py check`

只体检，有地点定不了级退出码 1（默认）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把逐条推导过程写成 markdown |
| `--quiet` | 开关 | `false` | — | 不打印逐条清单，只看退出码 |

##### `place_levels.py write`

把可推导的 level/branch 写回 atlas/

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把逐条推导过程写成 markdown |

##### `place_levels.py audit`

辅助审计：导出树、结构问题与简介里的地点线索（只读，不判定父级）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把树、问题和简介线索写成 markdown |
| `--quiet` | 开关 | `false` | — | 只打印统计，不逐条列出 |

#### `validate.py`

校验 atlas 档案的契约与剧情一致性

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |
| `--strict` | 开关 | `false` | — | 警告也按失败处理 |
| `--first-ch` | 开关 | `false` | — | 用 chapters/ 原文反查地点首现章，报告与 first_ch 不一致的候选 |

#### `build.py`

把 atlas/ 注入视图模板，产出 index.html

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--out` | 字符串 | `""` | — | 输出目录（默认书目录本身） |
| `--name` | 字符串 | `index.html` | — | 输出文件名，默认 index.html（单页档案固定这一个名字） |
| `--template` | 字符串 | （安装路径） | — | 单页档案的 HTML 模板（默认 template/viewer.html） |
| `--delivery` | `single` / `assets` / `link` | `single` | — | 交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链 |
| `--with-anomalies` | 开关 | `false` | — | 注入 <book>/anomalies.json：首页疑点卡片与疑点视图有数据（地图等级始终计算，不依赖此开关） |
| `--strict` | 开关 | `false` | — | 把校验警告也视为失败 |
| `--skip-validate` | 开关 | `false` | — | 跳过构建前的 atlas 契约校验（仅用于临时预览） |
| `--allow-stale` | 开关 | `false` | — | atlas 比 out/batch-*.json 旧时仍构建（不推荐：页面会与批次不一致） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

#### `audit.py`

疑点复核：标记已核实 / 误报，可选联网核对

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ / chapters/ / out/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `audit.py stats`

按严重度 / 置信度 / 规则汇总（默认，只读）

无专属参数。

##### `audit.py list`

逐条列出疑点，可筛选

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--kind` | 字符串 | `""` | — | 只看某条规则，如 timeline / name_conflict |
| `--severity` | `high` / `warning` / `info` | `""` | — | 只看该严重度 |
| `--confidence` | `high` / `medium` / `low` | `""` | — | 只看该置信度 |
| `--limit` | 整数 | `0` | — | 最多列 N 条（默认全部） |

##### `audit.py show`

打印单条疑点的完整 JSON 与复核记录

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--id` | 字符串 | — | 是 | 疑点 id，如 an_0007 |

##### `audit.py mark`

标记疑点（写入 <book>/review/，不改 atlas/）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--id` | 字符串 | — | 是 | 疑点 id |
| `--status` | `verified` / `rejected` / `pending` | `verified` | — | 核实结果（默认 verified） |
| `--note` | 字符串 | `""` | — | 复核备注 |

##### `audit.py web-plan`

生成待联网核对的问题清单

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--limit` | 整数 | `24` | — | 清单一共提多少个问题（默认 24） |

##### `audit.py web-report`

把外部线索汇总成 review/web-leads.md

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--leads` | 字符串 | `""` | — | 外部线索 JSON（默认 <book>/review/web-leads.json） |

#### `anomalies.py`

生成疑点索引 anomalies.json

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--out` | 字符串 | `""` | — | 输出目录（默认书目录） |
| `--live` | 整数 | — | — | 把第 N 章当作当前章，用于算伏笔沉默时长；不给就用档案里最大的章 |
| `--cutoff` | 整数 | — | — | 只保留证据不晚于第 N 章的疑点，并按 N 作为 live 章 |
| `--list` | 开关 | `false` | — | 打印疑点清单 |

#### `compare.py`

两本书横向比节奏、伏笔与设定规模

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book-a` | 字符串 | — | 是 | 第一本书的书目录 |
| `--book-b` | 字符串 | — | 是 | 第二本书的书目录 |
| `--out` | 字符串 | `output/_compare/` | — | 输出目录（默认 output/_compare/） |

#### `export.py`

把 atlas/ 导出成 CSV / Markdown / 静态站

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--format` | `fs` / `md` / `csv` / `single` / `site` / `all` | — | 是 | 导出格式：fs 原始分文件 / md / csv / single 单页 / site 站点 / all 全导 |
| `--out` | 字符串 | `""` | — | 输出目录（默认 <book>/export） |
| `--allow-stale` | 开关 | `false` | — | atlas 比 out/batch-*.json 旧时仍导出（不推荐：导出物会与批次不一致） |

#### `failures.py`

失败样本台账（lint 拒绝过什么、错在哪）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ / chapters/ / out/） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `failures.py stats`

按错误码/批次汇总失败分布

无专属参数。

##### `failures.py list`

逐条列出失败记录

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--code` | 字符串 | `""` | — | 只看某个错误码 |
| `--batch` | 字符串 | `""` | — | 只看某个批次 |
| `--limit` | 整数 | `20` | — | 最多显示多少条（默认 20，0 = 全部） |

##### `failures.py export`

导出按错误码分组的 markdown 清单

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--out` | 字符串 | `""` | — | 输出路径（默认 <书>/out/failures.md） |

#### `project.py`

按章投影独立数据副本（自动校验）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--cutoff` | 整数 | — | 是 | 冻结到第 N 章 |
| `--out` | 字符串 | `""` | — | 输出目录（默认 <book>/project-<N>） |
| `--name` | 字符串 | `""` | — | 另存一份单文件 JSON 到输出目录（如 book.json）；默认只出 atlas/ |
| `--text` | `safe` / `strict` / `raw` | `safe` | — | safe=优先安全简介并标记老数据；strict=隐藏无安全版的简介；raw=不处理 |
| `--skip-validate` | 开关 | `false` | — | 校验出错也写出产物 |

#### `seek.py`

在分章原文里定位关键词并回坐标

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |
| `--keyword` | 字符串 | — | 是 | 要找的词或句子 |
| `--context` | 整数 | `2` | — | 命中段前后各取几段 |
| `--limit` | 整数 | `20` | — | 最多返回多少处命中 |
| `--chapter-range` | 字符串 | `""` | — | 如 50-100 |
| `--ignore-case` | 开关 | `false` | — | 英文忽略大小写 |
| `--json` | 开关 | `false` | — | 以 JSON 输出，便于程序读取 |

#### `slices.py`

按域查看 atlas 切片

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（含 atlas/ 切片） |
| `--json` | 开关 | `false` | — | 以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」） |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `slices.py list`

列出切片及条数

无专属参数。

##### `slices.py check`

核对 manifest 与切片内容；有 data.json 时同时比对条数

无专属参数。

##### `slices.py migrate`

把旧 data.json 转成 atlas/ 并删除该文件

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--keep-legacy` | 开关 | `false` | — | 迁移后保留 data.json（默认删除） |
| `--force` | 开关 | `false` | — | 书目录已有 out/batch-*.json 时仍按 data.json 重建 atlas（不推荐） |

##### `slices.py read`

读取一个切片，支持过滤与字段裁剪

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `slice`（位置参数） | `chapters` / `concepts` / `entities` / `excluded` / `families` / `foreshadows` / `knowledge` / `meta` / `places` / `realms` / `relations` / `spatial` / `view_index` / `volumes` | — | 是 | 要读取的切片名 |
| `--ids` | 字符串 | `""` | — | 逗号分隔的 id；chapters 用章号 |
| `--names` | 字符串 | `""` | — | 逗号分隔的名称 |
| `--range` | 字符串 | `""` | — | 章范围，如 1-50；按 first_ch/plant_ch/ch 过滤 |
| `--fields` | 字符串 | `""` | — | 逗号分隔的字段；不传用该切片默认字段 |
| `--limit` | 整数 | `20` | — | 最多输出条数，0 表示不限 |

#### `atlas_map.py`

Novel Atlas 地图渲染 skill

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--project-root` | 字符串 | — | — | Novel Atlas 项目根（含 atlas-kit / scripts） |
| `--book` | 字符串 | — | — | 书目录（含 atlas/）；info 子命令不需要 |

子命令同样接受顶层参数（如 `--book` / `--json`，写在子命令前后均可）。

##### `atlas_map.py info`

检查项目根与底件状态

无专属参数。

##### `atlas_map.py audit`

审计 map_layout / atlas

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--json` | 开关 | `false` | — | 输出 JSON |

##### `atlas_map.py seed`

从 places 给已有地图层补缺失节点（默认只预览）

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--levels` | 字符串 | `2` | — | 要补的 level，逗号分隔，默认 2 |
| `--layer` | 字符串 | `""` | — | 只补指定地图层 id；默认所有当前层 |
| `--apply` | 开关 | `false` | — | 写入 atlas/spatial.json 与源 spatial.json（存在时） |
| `--json` | 开关 | `false` | — | 输出 JSON |

##### `atlas_map.py levels`

输出 M0–M4 地图证据等级

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--cutoff` | 整数 | — | — | 按第 N 章截断后再分级 |

##### `atlas_map.py build`

审计后构建单页页面

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--out` | 字符串 | `""` | — | 输出目录（默认书目录） |
| `--name` | 字符串 | `index.html` | — | 输出文件名，默认 index.html（单页档案固定这一个名字） |
| `--delivery` | `single` / `assets` / `link` | `single` | — | 交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链 |

#### `map_levels.py`

输出地图 M0–M4 成熟度分级

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | 是 | 书目录（含 atlas/ / chapters/ / out/） |

#### `snapshot.py`

世界模型版本快照 / 快照对比

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book` | 字符串 | — | — | 书目录（快照写到 <book>/versions/） |
| `--label` | 字符串 | `""` | — | 快照标签，之后靠它认版本（如 before-merge）；不给用时间戳 |
| `--diff` | 2 个值 | — | — | 比较两份快照，不读书目录 |

<!-- END cli-contract -->
