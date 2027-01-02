# CLI 参数契约

本文件是生成产物：参数表来自各脚本的 `build_parser()`，由 `novel_atlas/cli_contract.py` 渲染；改参数后重跑生成并更新本块，`tests/test_contract_docs.py` 会比对。

覆盖 `scripts/` 下全部对外入口（名单由目录生成，见 `novel_atlas/schema.py`）。仓库维护脚本与评测脚本不随 skill 分发，不在此表。生成块之后是手写的两节：`--json` 逐脚本字段、子命令。

<!-- BEGIN cli-contract -->
### CLI 参数表（由各脚本 `build_parser()` 生成）

由 `cli_contract.render_markdown()` 从 `build_parser()` 生成；改参数后重跑，`test_contract_docs.py` 比对。

通用参数：`--book <DIR>`（`compare.py` 用 `--book-a` / `--book-b`；`atlas_map.py info` 不需要），下表不重复。
认 `--json` 的入口：`atlas_map.py` / `audit.py` / `brief.py` / `build.py` / `catalog.py` / `chunk.py` / `failures.py` / `lint_batch.py` / `mentions.py` / `merge.py` / `migrate_realms.py` / `places.py` / `realms.py` / `seek.py` / `slices.py` / `validate.py`。不认的：`anomalies.py` / `compare.py` / `export.py` / `project.py` / `snapshot.py`。外壳与例外见文末「`--json` 逐脚本字段」。

#### `anomalies.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--out` | 字符串 | `""` | — | 输出目录（默认书目录） |
| `--live` | 整数 | — | — | 把第 N 章当作当前章，用于算伏笔沉默时长；不给就用档案里最大的章 |
| `--cutoff` | 整数 | — | — | 只保留证据不晚于第 N 章的疑点，并按 N 作为 live 章 |
| `--list` | 开关 | `false` | — | 打印疑点清单 |

#### `atlas_map.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--project-root` | 字符串 | — | — | Novel Atlas 项目根（含 atlas-kit / scripts）；默认取脚本所在的项目 |

子命令同样接受顶层 `--book` / `--json`。

##### `atlas_map.py info`

无专属参数。

##### `atlas_map.py skeleton`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--canvas` | 字符串 | — | — | 画布 WxH（如 160x100）；默认保留旧画布或按节点数估算 |
| `--fresh` | 开关 | `false` | — | 丢弃旧 map_layout 全量重建（含默认 atlas） |
| `--apply` | 开关 | `false` | — | 写回书根 spatial.json 与 atlas/spatial.json |

##### `atlas_map.py spatial-sync`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--build` | 开关 | `false` | — | 同步后重建页面 |

##### `atlas_map.py apply-layout`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--in` | 字符串 | — | 是 | 编排器导出的 <书名>-map-layout.json 路径 |

##### `atlas_map.py organic`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--regions` | 字符串 | `""` | — | 逗号分隔的 region id；默认全部区域 |
| `--islands` | `auto` / `on` / `off` | `auto` | — | 岛链：auto 按 regions[].islands（缺省关闭）；on 全部生成；off 全部不生成 |
| `--bays` | `auto` / `on` / `off` | `auto` | — | 海湾：auto 按 regions[].bays（缺省关闭）；on 全部生成；off 全部不生成 |
| `--seed` | 字符串 | — | — | 底形种子盐值；不传沿用 region id 派生种子，传入后改变主岛/海湾/小岛形状 |

##### `atlas_map.py regen`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--islands` | `auto` / `on` / `off` | `auto` | — | 岛链：auto 按 regions[].islands（缺省关闭）；on 全部生成；off 全部不生成 |
| `--bays` | `auto` / `on` / `off` | `auto` | — | 海湾：auto 按 regions[].bays（缺省关闭）；on 全部生成；off 全部不生成 |
| `--seed` | 字符串 | — | — | 底形种子盐值；不传沿用 region id 派生种子，传入后改变主岛/海湾/小岛形状 |

##### `atlas_map.py audit`

无专属参数。

##### `atlas_map.py levels`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--cutoff` | 整数 | — | — | 按第 N 章截断后再分级 |

#### `audit.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `audit.py stats`

无专属参数。

##### `audit.py list`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--kind` | 字符串 | `""` | — | 只看某条规则，如 timeline / name_conflict |
| `--severity` | `high` / `warning` / `info` | `""` | — | 只看该严重度 |
| `--confidence` | `high` / `medium` / `low` | `""` | — | 只看该置信度 |
| `--limit` | 整数 | `0` | — | 最多列 N 条（默认全部） |

##### `audit.py show`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--id` | 字符串 | — | 是 | 疑点 id，如 an_0007 |

##### `audit.py mark`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--id` | 字符串 | — | 是 | 疑点 id |
| `--status` | `verified` / `rejected` / `pending` | `verified` | — | 核实结果（默认 verified） |
| `--note` | 字符串 | `""` | — | 复核备注 |

##### `audit.py web-plan`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--limit` | 整数 | `24` | — | 清单一共提多少个问题（默认 24） |

##### `audit.py web-report`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--leads` | 字符串 | `""` | — | 外部线索 JSON（默认 <book>/review/web-leads.json） |

#### `brief.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `brief.py pack`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--entity` | 字符串 | — | 是 | 实体 id、派生 id 或唯一正名 |
| `--up-to` | 整数 | — | 是 | 目标章号：取最近已落盘检查点之后的窗口到该章 |
| `--window` | 整数 | `50` | — | 窗口大小（默认 50 章） |
| `--budget-chars` | 整数 | `60000` | — | 窗口提及段落正文字符预算（默认 60000，超出走 digest 降级） |
| `--out` | 字符串 | `""` | — | 证据包 JSON 写出路径（默认打印 stdout） |

##### `brief.py apply`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--in` | 字符串 | — | 是 | 检查点 JSON 数组文件路径 |

##### `brief.py show`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--entity` | 字符串 | — | 是 | 实体 id、派生 id 或唯一正名 |
| `--cutoff` | 整数 | — | — | 阅读进度章号（默认取该实体最新检查点） |

##### `brief.py profile-pack`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--entity` | 字符串 | `[]` | — | 目标角色 id、派生 id 或唯一正名；可重复 |
| `--entities` | 字符串 | `""` | — | 逗号分隔的目标角色（与 --entity 合并） |
| `--save-targets` | 开关 | `false` | — | 把本次目标角色写入书根 bio_targets.json |
| `--out` | 字符串 | `""` | — | 证据包 JSON 写出路径（默认打印 stdout） |

##### `brief.py profile-apply`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--in` | 字符串 | — | 是 | 人物档案 JSON 数组文件路径 |

##### `brief.py targets`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--from-important` | 开关 | `false` | — | 取 atlas/entities.json 里 important=true 的 character 实体写入 bio_targets.json |
| `--review` | 开关 | `false` | — | 只读输出书级 important 复核表（已标角色与未标候选 Top N 及红旗），不写书目录文件 |
| `--approve` | 字符串 | — | — | 把确认的重要角色（id/派生id/唯一正名，逗号分隔）并入 merge_overrides.json 的 important（重跑 merge 生效） |
| `--top` | 整数 | `30` | — | --review 未标候选角色数量上限（默认 30，仅与 --review 同用） |

#### `build.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--out` | 字符串 | `""` | — | 输出目录（默认书目录本身） |
| `--name` | 字符串 | `index.html` | — | 输出文件名，默认 index.html（单页档案固定这一个名字） |
| `--template` | 字符串 | （安装路径） | — | 单页档案的 HTML 模板（默认 template/viewer.html） |
| `--delivery` | `single` / `assets` / `link` | `single` | — | 交付形态：single 单文件（默认）/ assets 素材外链 / link 数据外链 |
| `--with-anomalies` | 开关 | `false` | — | 注入 <book>/anomalies.json：首页疑点卡片与疑点视图有数据（地图等级始终计算，不依赖此开关） |
| `--bg-image` | 字符串 | — | — | 可选：整页淡水墨背景图（图片路径，图由使用者自备）。构建成功后写回 meta.json 的 bg_image（书目录相对路径或绝对路径），之后重建不必再传；传空串清除该配置。不传则读 meta.bg_image，两者都没有时默认关闭，页面与包体积完全不变 |
| `--no-bg-image` | 开关 | `false` | — | 本次禁用整页背景图（即使 meta.json 配置了 bg_image 也不注入；不改动配置，要清除配置用 --bg-image ""） |
| `--strict` | 开关 | `false` | — | 把校验警告也视为失败 |
| `--skip-validate` | 开关 | `false` | — | 跳过构建前的 atlas 契约校验与地图审计（仅用于临时预览；atlas_map.py regen / spatial-sync --build 在自己校验通过后会带上它） |
| `--allow-stale` | 开关 | `false` | — | atlas 比 out/batch-*.json 旧时仍构建（不推荐：页面会与批次不一致） |

#### `catalog.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--before` | 字符串 | `""` | — | 只读入该批次之前的批次（如 batch-07）；默认读全部 |
| `--out` | 字符串 | `""` | — | 写入文件（默认打印到 stdout）；同时写同名 -full 全量索引 |
| `--max-chars` | 整数 | `32000` | — | 紧凑目录字符预算；旧上限截断或超出预算时启用全量索引 |
| `--for-batch` | 字符串 | `""` | — | 目标批次（如 batch-07），用于按章号窗口排序；默认取 --before |
| `--chapters` | 字符串 | `""` | — | 显式章号窗口（如 41-50），覆盖 --for-batch 的推导值 |

#### `chunk.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--src` | 字符串 | — | 是 | 原文文件（.txt / .md / .epub） |
| `--limit` | 整数 | `0` | — | 只保留前 N 章（--range ch1-chN 的简写，两者不能同时用） |
| `--range` | 字符串 | `""` | — | 只保留指定章段，如 ch1-ch50 / ch50- / -ch50 |
| `--min-chars` | 整数 | `300` | — | 少于这么多字的章直接丢弃（默认 300；短篇/样章用 0） |
| `--mode` | 字符串 | `""` | — | 强制指定模式名，跳过自动探测 |
| `--batch-chars` | 整数 | `0` | — | 每批正文最多多少非空白字符（默认 0 不限；长章书可设 20000–30000，批界不切章） |
| `--batch-chapters` | 整数 | `10` | — | 每批最多章数（默认 10，最小 1） |
| `--quiet` | 开关 | `false` | — | 不打印逐章明细，只留最终统计 |

#### `compare.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--book-a` | 字符串 | — | 是 | 第一本书的书目录 |
| `--book-b` | 字符串 | — | 是 | 第二本书的书目录 |
| `--out` | 字符串 | `output/_compare/` | — | 输出目录（默认 output/_compare/） |

#### `export.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--format` | `fs` / `md` / `csv` / `single` / `site` / `all` | — | 是 | 导出格式：fs 原始分文件 / md / csv / single 单页 / site 站点 / all 全导 |
| `--out` | 字符串 | `""` | — | 输出目录（默认 <book>/export） |
| `--allow-stale` | 开关 | `false` | — | atlas 比 out/batch-*.json 旧时仍导出（不推荐：导出物会与批次不一致） |

#### `failures.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `failures.py stats`

无专属参数。

##### `failures.py list`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--code` | 字符串 | `""` | — | 只看某个错误码 |
| `--batch` | 字符串 | `""` | — | 只看某个批次 |
| `--limit` | 整数 | `20` | — | 最多显示多少条（默认 20，0 = 全部） |

##### `failures.py export`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--out` | 字符串 | `""` | — | 输出路径（默认 <书>/out/failures.md） |

##### `failures.py hints`

无专属参数。

#### `lint_batch.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--batch` | 字符串 | — | — | 批次名（batch-08 / mentions-08 / briefs-08）或批次文件路径 |
| `--all` | 开关 | `false` | — | 校验书目录 out/ 下所有 batch-*.json、mentions-*.json 与 briefs-*.json（逐批 + 跨批一致性） |
| `--no-log` | 开关 | `false` | — | 不往 out/failures.jsonl 追加失败记录（调试用） |

#### `mentions.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `mentions.py scan`

无专属参数。

##### `mentions.py report`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--min-silent` | 整数 | `50` | — | 只列沉默超过这么多章的（默认 50） |

##### `mentions.py apply`

无专属参数。

##### `mentions.py places`

无专属参数。

#### `merge.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--title` | 字符串 | `""` | — | 覆盖书名（默认 meta.json → 源文件名） |
| `--author` | 字符串 | `""` | — | 覆盖作者（默认 meta.json → 源文件名） |
| `--genre` | 字符串 | `""` | — | 覆盖题材（默认 meta.json，再默认 未标注） |
| `--platform` | 字符串 | `""` | — | 覆盖平台（默认 meta.json） |
| `--status` | 字符串 | `""` | — | 完结 / 连载中 / 太监（默认 meta.json，再默认 完结） |
| `--elapsed` | 整数 | `0` | — | 处理耗时（秒），写入 meta.elapsed_sec |
| `--allow-lint-errors` | 开关 | `false` | — | 批次自检有 error 也强行合并（不推荐） |

#### `migrate_realms.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--family-name` | 字符串 | `默认` | — | 旧文件没有体系信息，先并成一个可比域；名字可在这里指定 |
| `--dry-run` | 开关 | `false` | — | 只打印映射，不写文件 |

#### `places.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `places.py check`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把逐条推导过程写成 markdown（level 与类型两段） |
| `--quiet` | 开关 | `false` | — | 不打印逐条清单，只看退出码 |

##### `places.py write`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把逐条推导过程写成 markdown（level 与类型两段） |

##### `places.py audit`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--report` | 字符串 | `""` | — | 把树、问题和简介线索写成 markdown |
| `--quiet` | 开关 | `false` | — | 只打印统计，不逐条列出 |

#### `project.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--cutoff` | 整数 | — | 是 | 冻结到第 N 章 |
| `--out` | 字符串 | `""` | — | 输出目录（默认 <book>/project-<N>） |
| `--name` | 字符串 | `""` | — | 另存一份单文件 JSON 到输出目录（如 book.json）；默认只出 atlas/ |
| `--text` | `safe` / `strict` / `raw` | `safe` | — | safe=优先安全简介并标记老数据；strict=隐藏无安全版的简介；raw=不处理 |
| `--skip-validate` | 开关 | `false` | — | 校验出错也写出产物 |

#### `realms.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `realms.py scan`

无专属参数。

##### `realms.py write`

无专属参数。

##### `realms.py synthesize`

无专属参数。

##### `realms.py review`

无专属参数。

##### `realms.py check`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `spec`（位置参数） | 字符串 | `""` | — | 体系文件路径（相对书目录或绝对路径） |

#### `seek.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--keyword` | 字符串 | — | 是 | 要找的词或句子（关键词查找必填） |
| `--context` | 整数 | `2` | — | 命中段前后各取几段 |
| `--limit` | 整数 | `20` | — | 最多返回多少处命中 |
| `--chapter-range` | 字符串 | `""` | — | 如 50-100 |
| `--ignore-case` | 开关 | `false` | — | 英文忽略大小写 |

子命令同样接受顶层 `--book`。

##### `seek.py show`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--ch` | 字符串 | `1-10` | — | 章号或范围：1-10、7、1,3,5-8（默认 1-10） |
| `--chars` | 整数 | `80` | — | 每段最多显示多少字，0 表示全文（默认 80） |

#### `slices.py`

无专属参数。

子命令同样接受顶层 `--book` / `--json`。

##### `slices.py list`

无专属参数。

##### `slices.py check`

无专属参数。

##### `slices.py migrate`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--keep-legacy` | 开关 | `false` | — | 迁移后保留 data.json（默认删除） |
| `--force` | 开关 | `false` | — | 书目录已有 out/batch-*.json 时仍按 data.json 重建 atlas（不推荐） |

##### `slices.py read`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `slice`（位置参数） | `chapters` / `collections` / `concepts` / `entities` / `entity_briefs` / `entity_mentions` / `excluded` / `families` / `foreshadows` / `knowledge` / `meta` / `places` / `realms` / `relations` / `spatial` / `view_index` / `volumes` | — | 是 | 要读取的切片名 |
| `--ids` | 字符串 | `""` | — | 逗号分隔的 id；chapters 用章号 |
| `--names` | 字符串 | `""` | — | 逗号分隔的名称 |
| `--range` | 字符串 | `""` | — | 章范围，如 1-50；按 first_ch/plant_ch/ch 过滤 |
| `--fields` | 字符串 | `""` | — | 逗号分隔的字段；不传用该切片默认字段 |
| `--limit` | 整数 | `20` | — | 最多输出条数，0 表示不限 |

#### `snapshot.py`

无专属参数。

子命令同样接受顶层 `--book`。

##### `snapshot.py save`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--label` | 字符串 | `""` | — | 快照标签，之后靠它认版本（如 before-merge）；不给则留空 |

##### `snapshot.py diff`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `a`（位置参数） | 字符串 | — | 是 | 旧快照路径 |
| `b`（位置参数） | 字符串 | — | 是 | 新快照路径 |

#### `validate.py`

| 参数 | 类型 / 取值 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `--strict` | 开关 | `false` | — | 警告也按失败处理 |
| `--first-ch` | 开关 | `false` | — | 用 chapters/ 原文反查地点首现章，报告与 first_ch 不一致的候选 |

<!-- END cli-contract -->

## `--json` 逐脚本字段

外壳四键 `ok` / `status` / `command` / `book` 的含义见 `SKILL.md`「`--json`：给程序读的输出」。其余字段按脚本不同：`validate` 给 `errors[]` / `warnings[]` 与按规则计数，`chunk` 给 `chapters[]`，`catalog` 给 `counts` / `catalog` / `notes`，`merge` 给 `stats`，`build` 给 `output` / `size_bytes` / `inline_assets`，`audit` 给 `items[]`（`list`）/ `by_severity`+`by_kind`（`stats`）/ `leads[]`+`blocked[]`（`web-report`），`failures` 给 `by_code` / `distinct_errors` / `low_confidence`，`slices` 给 `slices`（`list`）/ `slice`+`total`+`shown`+`items[]`（`read`）。`audit mark` 的复核结果放在 `verdict` 键，因为 `status` 被外壳占用。`brief` 按子命令给：`pack` 给 `pack`（证据包本体；传 `--out` 时改给 `output` / `window` / `mode` / `omitted_passages` / `passage_chars`），`apply` 给 `applied` 与 `errors[]`（元素 `{code, level, message}`），`show` 给 `entity` / `cutoff` / `checkpoint` / `summary`。

**两个例外输出裸 JSON、没有外壳**：`seek.py` 的关键词查找给命中数组（每条带 `coordinate` / `ch` / `p` / `text` / `before` / `after`），命中 0 处时是 `[]`、退出码 1，`seek.py show` 不接 `--json`；`migrate_realms.py` 给迁移结果 `{book, state, …}`。要外壳就不要用 `seek --json`，改用 `slices read`。

## 子命令

模式是子命令，不是开关：每个脚本有哪些子命令、各接受什么参数，见上面生成块的 `##### 脚本 子命令` 各表。不带子命令时是只读的那一档（`snapshot.py` 与 `atlas_map.py` 除外，必须写子命令）；每个子命令只接受自己那几个参数，`--book` 写在子命令前后都可以。

子命令之后不能再跟别的子命令的开关：串用会在参数解析阶段退出码 2，而不是被静默忽略（如 `places.py write --quiet`、`seek.py show --json`）。
