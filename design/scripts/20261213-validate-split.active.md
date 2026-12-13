# 把 validate() 按校验域拆成 validate 包，入口只留 CLI 与编排

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #69（拆分顺序第 3 步） |

## 1. 原始诉求

> #69 validate.py 单函数 839 行，所有校验域挤在一起。`validate()` 从结构、id 唯一、引用、L1–L4、first_ch、境界、阵营、关系、区间到证据全在一个函数里，改一条规则要在 800 行里定位，也无法按规则单测。建议拆 `validate/`：`schema` / `refs` / `places` / `realms` / `evidence`，`__init__.validate()` 只编排并汇总诊断。

用户确认的执行顺序：68+60（已完成）→ 67（已完成）→ 66（已完成）→ 69 → 70 → 71 → 74 → 72 → 76 → 73 → 75。

现状：`scripts/validate.py` 1007 行，其中 `validate()` 占 69–907 共 839 行。函数内部按注释分成 21 个小节，彼此只通过 `data`、四个 id→条目字典（`ent`/`place`/`realm`/`fs`）与 `report` 交换信息。诊断容器已经收进 `novel_atlas.diagnostics`（#66），所以本次只需要按域挪动代码，不需要再改输出层。

## 2. 目标与边界

**目标**

- 校验实现按域拆进 `scripts/novel_atlas/validate/`：`schema` / `refs` / `places` / `realms` / `evidence` 五个模块，加一个 `common` 放共用的数值判断与索引。
- `validate/__init__.validate()` 只做编排：建索引，按原顺序调用各域的检查函数。
- 每个检查函数都能在测试里单独调用：只依赖 `data`、`report`、索引，不再依赖函数内的局部变量。
- 所有终端输出、`--json`、退出码、诊断条目的顺序与文案逐字节不变。

**非目标**

- 不改任何一条规则的判定条件、文案、规则名、等级与顺序。
- 不改 `Report` / `Diagnostic`（#66 已完成），不合并 `--json` 结构（#72）。
- 不动 `scripts/validate.py` 的 CLI 参数、`--json` 信封、`--first-ch` 反查。
- 不拆 `atlas_map.audit_data()`（#70）、`merge_entities`（#71）、`audit_places()`（#74）。
- 不手改 `skills/novel-atlas/scripts/*`，副本由 `sync_skills.py` 重建。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 一条规则要在一千行里定位 | `scripts/validate.py` 共 1007 行，`validate()` 独占 839 行 | 拆分的最小单位是函数内的「小节」，共 21 个 |
| 小节之间靠局部变量耦合 | `ent`/`place`/`realm`/`fs` 在 `validate.py:115-118` 建一次，`ids` 在 `:101-113` 建一次，后文十余处引用 | 需要把索引显式化，否则拆出去只能复制一遍建表逻辑 |
| 小节顺序即输出顺序 | `Report` 的 `pairs()`/`messages()` 按追加顺序渲染；`--json` 的 `errors_by_rule` 是 dict，键序取决于首次出现顺序 | 编排顺序必须与原小节顺序严格一致，不能按模块分组重排 |
| 五个域并不连续 | 规则1（120–160）与规则7（346–356）之间夹着地点、境界；规则3/4（276–290）夹在境界两段之间 | 「一个模块一个函数」保留不了顺序，模块要暴露多个小函数，由编排器按原顺序调用 |
| 包内已有子包先例 | `_bootstrap.py` 的 Finder 支持 `na_pkg_<dotted>.py`，`novel_atlas/merge/` 已按此分发 | `novel_atlas/validate/` 可以进 skill 扁平副本，无需改分发脚本 |
| 地图素材路径依赖文件深度 | `validate.py:806` 用 `Path(__file__).parent.parent / "atlas-kit"`；仓库里是 `scripts/x.py`，扁平副本也是 `scripts/na_x.py`，深度相同 | 移进 `novel_atlas/validate/` 后深度变化，这条路径会失效，必须改成向上查找 |
| `Report` 已可跨域复用 | `scripts/novel_atlas/diagnostics.py`（#66） | 本次不再引入新的输出层，只挪规则实现 |

事实与推断：`COORD_RE`（`validate.py:35`）全仓无引用，是遗留常量；`num()`（`:65-66`）被 schema / refs / places 三处用到。推断（已验证）：把 `atlas-kit` 定位改成「从 `__file__` 逐级向上找 `atlas-kit/manifest.json`」后，仓库形态落在仓库根，扁平副本落在 `skills/novel-atlas/`，两处都能找到，且找不到时与原逻辑一样跳过资产存在性检查。

## 4. 方案

新增 `scripts/novel_atlas/validate/`：

| 文件 | 内容 | 原行号 |
|---|---|---|
| `common.py` | `num()`、`AtlasIndex(ids/ent/place/realm/fs)`、`build_index()` | 65–66、115–118 |
| `schema.py` | 顶层字段与 meta、id 唯一、阵营字段自洽、规则3 关系枚举、规则4 区间、规则8/10 章节覆盖、规则9 伏笔回收章、status 派生、枚举/长度/字段形态、卷 | 70–98、100–113、263–274、276–290、358–408、410–452、894–907 |
| `refs.py` | 规则1 引用（关系、章节、battles、地点 parent、地点 desc、实体 parent）、规则7 parent 成环 | 120–160、238–240、346–356 |
| `places.py` | 规则9 地理层级 L1–L4 与缺 level 汇总、地点 first_ch 语义、空间关系、2D 示意布局 | 161–219、465–892 |
| `realms.py` | 境界 first_ch 分组、`attrs.修为` 自洽、规则5 境界结构与可比域、规则6 战力时间线 | 220–236、242–261、292–344 |
| `evidence.py` | `EvidenceChecker` 的构造与 `check(data)`，返回 checker 供空间关系复用章文本 | 454–463 |
| `__init__.py` | `validate()` 编排、`Report` 再导出、`AtlasIndex`/`num` 再导出 | 69–907 的调用顺序 |

`__init__.validate()` 的调用顺序（即诊断输出顺序）：

```text
schema.check_top            refs.check_relation_refs     places.check_levels
schema.check_ids            refs.check_place_refs        places.check_first_ch
build_index                 realms.check_first_ch_groups refs.check_entity_parents
realms.check_attrs_realm    schema.check_group_attrs     schema.check_relation_enums
schema.check_ranges         realms.check_families        realms.check_power_timeline
refs.check_cycles           schema.check_chapter_coverage schema.check_foreshadow_payoff
schema.check_foreshadow_status  schema.check_enums_and_lengths
evidence.check              places.check_spatial         places.check_map_layout
schema.check_volumes
```

`scripts/validate.py` 只留 CLI：参数、`AtlasStore` 读取、`check_atlas`、`--first-ch`、终端与 `--json` 渲染；`from novel_atlas.validate import validate`，并保留 `Report` 再导出，`build.py` / `project.py` / 10 个测试继续 `from validate import Report, validate`。

`places.py` 的 atlas-kit 定位改为向上查找（见第 3 节最后一行）；其余路径与文案原样搬运。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 拆分落点 | `scripts/novel_atlas/validate/` 包，`scripts/validate.py` 只留 CLI | 入口脚本同时被 `build.py`/`project.py`/测试以 `from validate import ...` 引用；改成 `scripts/validate/` 包会与 `sync_skills.py` 的扁平分发、以及这些 import 同时冲突 | `scripts/validate/` 包：要改 10 处 import，且入口与包同名会让扁平副本命名打架 |
| 顺序怎么保 | 模块暴露小函数，编排器按原小节顺序逐行调用 | 五个域在原文件里交错，按域分组会改变 `errors_by_rule` 键序与终端输出 | 每模块一个 `check()`：实现简单，但输出顺序会变 |
| 索引怎么传 | `AtlasIndex` 冻结数据类，`build_index(data, ids)` 建一次 | 四个字典被十余处引用，显式传参比复制建表逻辑可靠 | 每个模块各自建字典：拆完仍有两份真相 |
| `ids` 由谁产出 | `schema.check_ids()` 边判规则2边返回 id→集合 表 | 原逻辑就是同一次循环既查重又建表，拆开会产生两条口径 | `build_index` 里再建一次 ids：重复且易漂移 |
| 证据对象怎么复用 | `evidence.check()` 返回 checker，`places.check_spatial()` 收 `chapter_text` | 空间关系要拿原文核对 quote，原实现也复用同一个 checker 的缓存 | 空间关系自己读章节文件：等于第二套缓存与第二套段落口径 |
| 无引用常量 | 删除 `COORD_RE` | 全仓无引用，坐标格式校验在 `novel_atlas.evidence` 里 | 原样搬走：把死代码带进新文件 |
| atlas-kit 定位 | 从 `__file__` 逐级向上找 `atlas-kit/manifest.json` | 仓库与扁平副本的文件深度不同，硬编码 `parent.parent` 拆完必坏 | 由入口把路径当参数传：`validate()` 的公开签名会多一个只给内部用的参数，测试直接调用时行为还会与 CLI 不一致 |
| 是否新增测试 | 新增 `tests/test_validate_split.py`：五域可独立调用、编排顺序与五域覆盖 | #69 的动机之一是「无法按规则单测」，只搬代码不验证等于没做到 | 只跑现有 612 条：能证明行为不变，但证明不了拆分目标 |

## 5. 影响范围、风险与回滚

- 影响：新增 `scripts/novel_atlas/validate/{__init__,common,schema,refs,places,realms,evidence}.py`、`tests/test_validate_split.py`；`scripts/validate.py` 缩为 CLI；`skills/novel-atlas/scripts/` 经 `sync_skills.py` 重建（新增 7 个 `na_validate_*.py` / `na_pkg_validate.py`）。
- 保持不变：所有规则名（「规则1」「规则8」…「跌境」）、文案、等级、顺序、退出码、`--json` 结构、`--first-ch` 输出；`from validate import Report, validate` 的导入路径。
- 主要风险：
  - 搬漏一节或顺序错位 → 真实书 A/B 的诊断条数与顺序会变：以 6 条命令 + 21 个产物逐字节对照；
  - atlas-kit 路径改错 → 带 `map_layout.atlas.stamps` 的书会多报「asset 不在 atlas-kit」：用真实书与构造用例对照；
  - 扁平副本生成后 `novel_atlas.validate` 解析不到 → skill 装完即坏：解压 zip 后实跑 `validate.py` / `build.py`。
- 回滚：单个提交回退；`skills/` 副本重跑 `sync_skills.py` 即恢复，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 与改动前同数量通过（612 passed / 583 subtests），既有用例一行不改 | 通过：620 passed / 583 subtests（新增 8 条，其余 612 条未改一行） |
| 契约（新增） | `tests/test_validate_split.py` | 五个模块可直接调用；编排顺序覆盖拆分前的全部小节；`from validate import validate` 与包内是同一个函数 | 通过：8 passed；编排器实际发出的 23 个调用点与 `ORDER` 逐一相同，mock 结束后原函数恢复 |
| 真实书回归 | `git worktree` 检出 `f4edffe` → 两份《凡人修仙传》副本分别跑 `lint_batch --all --json`、`validate --json`、`realms check --json`、`atlas_map audit --json`、`place_levels audit --json --report`、`merge` | 归一化时间与书路径后逐字节一致；产物一致 | 通过：6 条命令退出码、stdout/stderr、JSON 全部一致；`atlas/` 15 个文件、`review/` 2 个文件、`merge-log.json`、`meta.json`、`place-audit.md` 共 21 个产物一致 |
| 分发一致性 | `sync_skills.py --prune` → `--check` → `pack_skill.py` | 新增 `na_pkg_validate.py` 与 6 个 `na_validate_*.py`，`--check` 零漂移 | 通过：写入 8 个文件，指纹 `94ec6a432a0b`，`缺 0 · 旧 0 · 余 0`；包 110 文件 2.01 MB |
| 重装验证 | 解压 zip，在副本上跑 `validate.py --book . --json` 与 `build.py --book .` | 与仓库输出一致，无 ImportError | 通过：两条命令退出码 0；`validate` 的 summary / errors / warnings / counts 与仓库逐字段相同（0 错 30 警告） |


## 7. 决策记录

- 2026-12-13：按用户确认的顺序执行，本步只做 #69 的函数体拆分，不顺手改 `atlas_map`（#70）、`merge_entities`（#71）、`audit_places`（#74）、`realms` 四阶段（#72）。
- 2026-12-13（书面自审，未经用户逐项确认）：拆分包放在 `scripts/novel_atlas/validate/`，入口 `scripts/validate.py` 只留 CLI 并再导出 `Report`/`validate`，因为 `build.py`、`project.py` 与 10 个测试依赖 `from validate import ...`，而 `sync_skills.py` 只对 `novel_atlas/` 下的模块做扁平化。
- 2026-12-13（书面自审，未经用户逐项确认）：模块拆成 5 个域 + `common`；`common` 只放 `num` 与索引，避免三处重复定义。
- 2026-12-13（书面自审，未经用户逐项确认）：删除无引用的 `COORD_RE`，其余常量按域搬到对应模块。
- 2026-12-13（书面自审，未经用户逐项确认）：atlas-kit 位置改为向上查找，而不是给 `validate()` 加参数，避免公开签名变化。
- 2026-12-13：实现时 `places.check_spatial()` 收的是 `chapter_text` 方法而不是整个 checker——空间关系只需要读章文本，收窄后它对 evidence 模块没有编译期依赖。
- 2026-12-13：`COORD_RE` 已删除，全仓无引用；坐标格式的正则与段落口径都在 `novel_atlas.evidence`，留一份在这里只是死代码。
- 2026-12-13：编排器是 23 个调用点而不是 21 个——「章节覆盖 / 伏笔」「枚举 / 长度」各拆成两个函数，`Report` 的追加顺序不变。新增测试用 `mock.patch.object` 记录调用序列，锁住这 23 行。

