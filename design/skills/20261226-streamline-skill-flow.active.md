# 精简 skill 流程与命令：地图/地点各留一个入口，SKILL.md 只讲一条主线

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-26 |
| 所属模块 | skills |
| 需求来源 | feature(plan).md #1 |

## 1. 原始诉求

> 根据feature plan里的条例，看看该如何执行这点。
> —— 用户原话，2026-12-26

> **#1 精简 skill 流程与命令，降低使用门槛**（优先级：高）
> 不为省体积，为让 skill 更好上手：入口脚本偏多且职责重叠，模型需要判断「这步该跑哪个」（地图有 `atlas_map.py` / `map_organic.py` / `map_levels.py` 三个入口，地点有 `place_levels.py` / `place_types.py`，建图主路径 `skeleton` 与旧 `seed` 并存，预览/快照/比较类命令边界也不清晰）。按真实流程收敛：同职责子命令合并或加别名，统一 `--book` 等公共参数与输出格式，SKILL.md 只讲一条主线、低频工具退到 references 并标明使用时机；同时清掉仓库侧误分发的运行时不需模块（如 `contracts.py` / `schema.py`）。体积上限（4 MiB）只作约束顺带处理，不做专门压缩
> 涉及的文件：`skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/*.md`、`scripts/atlas_map.py`、`scripts/map_organic.py`、`scripts/map_levels.py`、`scripts/place_levels.py`、`scripts/place_types.py`、`scripts/sync_skills.py`、`scripts/novel_atlas/schema.py`
> —— feature(plan).md #1

背景：这条计划在 2026-12-22 与「WORKFLOW 按首次执行重写」一起登记（commit `eedbb86`），至今没动代码。本次按 AGENTS.md「开发流程与内部方案」走五阶段，本文件是第 2–3 阶段的唯一方案。

## 2. 目标与边界

**目标**

- 地图相关命令只有一个入口 `atlas_map.py`，真实流程的每一步对应它的一个子命令；地点相关命令只有一个入口 `places.py`。
- 入口的公共参数口径一致：`--book` 必填、`--json` 走统一外壳、模式用子命令表达；地图入口不再要求额外的 `--project-root`。
- SKILL.md 只给一条主线（每一步只有一种写法，没有并列的备选路径）；其余流程与低频工具在 references 里标明「什么时候用」。
- 分发包里不存在任何入口都到不了的模块，并有门禁测试守住。
- 仓库侧文档与 skill 文档里点名的脚本必须存在，由门禁测试守住。
- 四份文档的生成块可以用一条命令写入，不再手工替换。
- 所有命令改名 / 合并都同步到 SKILL.md、references、WORKFLOW.md、README、`docs/` 与 CHANGELOG。

**非目标**

- 不做专门的体积压缩：`skills/novel-atlas/` 现为 3.09 MiB，上限 4 MiB。
- 不改 `atlas/` 数据结构、批次格式、lint / merge / validate 规则、页面渲染。
- 不新增功能；合并后的子命令行为与被合并的旧命令一致（差异点逐条列在第 4 节）。
- 不缩减 references 的体量，不重排 `map.md` 等流程文档的规则内容。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `map_levels.py` 与 `atlas_map.py levels` 是同一件事 | `scripts/map_levels.py:30-31` 与 `scripts/atlas_map.py:75-84` 都调用 `compute_map_levels(data)` 后打印 JSON；`references/map.md:122-125` 把前者写成后者的替代品 | 纯重复 |
| `map_organic.py` 把第二种模式藏在 `--all` 开关里 | `scripts/map_organic.py:42-43,126-127`：不带 `--all` 只生成 L1/L2 底形，带 `--all` 整图重生成并重建页面；主路径用的是 `--all`（`references/map.md:93`） | 违反 SKILL.md 自己定的「模式是子命令，不是开关」（`SKILL.md:105`） |
| 地图流程在两个入口之间来回跳 | `references/map.md:63,85,93,122,225,292`：skeleton → spatial-sync → `map_organic.py --all` → audit → levels → build，6 步里 5 步在 `atlas_map.py`、1 步在 `map_organic.py` | 入口按历史累积，不是按流程设计 |
| 只有地图入口要求 `--project-root` | `scripts/atlas_map.py:284,288`；`find_project_root` 只查显式参数、环境变量、cwd（`scripts/novel_atlas/map/context.py:11-31`），不看脚本自身位置；`scripts/map_organic.py:57` 与 `scripts/novel_atlas/places/place_types.py:22-31` 已从脚本位置推导 | 这个额外参数可以去掉 |
| `seed` 与 `skeleton` 并存 | `scripts/atlas_map.py:114-162,299-305`；`references/map.md:173`「新书由 skeleton 生成全量节点，不需要 seed」；`novel_atlas.map.seed` 只被 `atlas_map.py` 与 `map/__init__.py` 引用 | seed 是旧路径 |
| `atlas_map.py build` 与 `build.py` 是两个构建入口 | `scripts/atlas_map.py:87-111` = 地图审计 + 子进程跑 `build.py`；`build.py` 自身只跑 validate，不跑地图审计（`audit_data` 在 `build.py` / `novel_atlas/export/` 无命中） | 职责重叠但不等价，收敛时要决定地图审计归谁 |
| 地图三个入口的 `--json` 都不走统一外壳 | `scripts/atlas_map.py:36-39,131-136,211-212`、`scripts/map_organic.py:95-96,134-135` 打印裸 JSON；`scripts/map_levels.py:31` 恒为 JSON；统一外壳是 `scripts/novel_atlas/book.py:313-321` 的 `emit_json` | 输出格式不一致 |
| `place_levels.py` 与 `place_types.py` 形状相同 | 两者都是 `{check,write}` + `--report` / `--quiet` / `--json`，改的都是 `places[]`（`level` / `branch` 与 `type`）：`scripts/place_levels.py:49-73`、`scripts/place_types.py:31-51`；流程里连着跑三条（`references/analyze.md:311-313`） | 同职责 |
| `snapshot.py` 把模式藏在 `--diff`，且 skill 文档零提及 | `scripts/snapshot.py:24-28,35-38`；`snapshot.py` 在 SKILL.md 与全部 references 中出现 0 次 | 边界不清 |
| `preview.py` 依赖 `seek.py` 的内部函数 | `scripts/preview.py:26` `from seek import load_chapters, paragraphs` | 两者同属「回原文」 |
| 误分发的模块只有两个 | 对 24 个分发入口做 import 闭包（含函数内懒加载）：到不了的只有 `na_contracts.py`（10 169 B）与 `na_schema.py`（8 578 B）。`contracts.py` 无运行时引用；`schema.py` 只被 `cli_contract.py` 引用，而后者在 `REPO_ONLY_MODULES`（`scripts/sync_skills.py:52`） | 与计划点名一致 |
| 退役 `seed` 的连带影响 | `novel_atlas.map.seed` 的引用方只有 `scripts/atlas_map.py`、`map/__init__.py`；测试侧 `tests/test_atlas_map.py`、`tests/test_map_canvas.py` 用到 `seed_nodes` | 退役后 `na_map_seed.py`（5 204 B）也成死模块 |
| 参数文档有三份，生成的那份还漏脚本 | `references/cli-contract.md` 由 `cli_contract.render_markdown()` 生成，脚本清单取自 `schema.py:40-47` 的 `TOOL_SCRIPTS`，只覆盖 24 个分发入口中的 21 个（漏 `map_organic`、`preview`、`migrate_realms`）；`references/analyze.md:363-380` 另有手写「参数」一节；`SKILL.md:87-99` 再写一遍通用开关 | 手写段会漂移；清单是手工维护的第二份真相 |
| 体积不是压力 | `skills/novel-atlas/` 合计 3.09 MiB / 4 MiB；最大文件是 `template/viewer.js`（460 KB） | 不做压缩 |
| 分发副本是最新的 | `python scripts/sync_skills.py --check` → 「1 个 skill 与源码一致」 | 当前没有漂移 |
| 仓库侧文档与 CI 也点名了这些脚本 | 提及次数（WORKFLOW / README / README_EN / ARCHITECTURE）：`atlas_map.py` 19 / 4 / 1 / 3，`place_levels.py` 11 / 1 / 0 / 2，`map_organic.py` 4 / 0 / 0 / 1，`map_levels.py` 2 / 0 / 0 / 2，`place_types.py` 3 / 0 / 0 / 3，`snapshot.py` 0 / 2 / 0 / 1，`preview.py` 0 / 0 / 0 / 1；另有 `docs/功能文档.md:69,77,113,122` 与 CI 步骤 `.github/workflows/contract.yml:34`（`python scripts/map_levels.py --book output/fictional`） | 改名要同步 8 处仓库侧文档 + 1 处 CI；CHANGELOG 只加新条目、不改历史 |

测试与分发门禁（读测试代码得出，未逐一运行验证）：

| 观察 | 证据 | 对本次的约束 |
|---|---|---|
| 文档命令门禁只看代码块 | `tests/test_docs_commands.py:24-114`：只解析 SKILL.md、`references/*.md`、`scripts/*.md` 里代码块中以 `python ` 开头的行；脚本必须存在于仓库 `scripts/`，`--flag` 必须在该脚本 parser（含子 parser）注册；行内提及与 WORKFLOW / README 不在范围内 | 代码块里的命令改名后会被拦；行内提及和仓库侧文档只能靠人工同步 |
| SKILL.md 有三个二级标题被写死 | `## 最短路径`、`## 跑通了长什么样`（`test_docs_commands.py:104`，该块必须含 chunk / realms / lint_batch / merge / mentions / validate / place_levels / build，`merge` 恰好一次）；`## 拆书走委派`（`test_batch_input_docs.py:14-19,96-100`、`test_lint_batch_cli.py:134-140`、`test_catalog.py:224-296`，节内只能放指针） | 重排 SKILL.md 必须保留这三个标题与顺序；地点入口改名要同步 `:109-110` 的元组 |
| 六个流程文件名与 `atlas_map.py` 名字被写死 | `test_skill_vendor.py:64-103` 与 `contract.yml:57-64`：SKILL.md 必须含 `references/<flow>.md`（analyze / ask / audit / compare / export / map）；`test_skill_vendor.py:92-103` 要求 skill 里存在 `scripts/audit.py` 与 `scripts/atlas_map.py`；`test_contract_docs.py:54-64` 要求含 `references/cli-contract.md` 与 `references/error-codes.md` | `atlas_map.py` 不改名、六个流程文件不增删；新增的 reference 不受存在性检查 |
| SKILL.md 与 references 是 skill 自有文件 | `scripts/sync_skills.py:81-90` `is_own`：`SKILL.md`、`_VENDORED.md`、`references/` 下全部，不同步也不清理 | 文档改动直接落在 `skills/novel-atlas/` |
| 反射名单是手写的第二份 | `scripts/novel_atlas/schema.py:40-47` `TOOL_SCRIPTS`（21 个）、`tests/test_parser_reflection.py:31-36` `CLI_SCRIPTS`（22 个），子命令数写死在 `:128-136`（`atlas_map: 8` 等）；`map_organic` / `preview` / `migrate_realms` 有 `build_parser()` 但两份名单都没有 | 它们既没有 `--help` 一致性检查，也不进 `cli-contract.md`；名单应由分发入口清单生成 |
| 生成块没有自动写入器 | `render_markdown()` / `render_codes_markdown()` 的调用方只有 `tests/test_contract_docs.py:41-72` 与 `tests/test_map_canvas.py:70,283`；四个生成器各自定义标记对（`batch-contract` / `spatial-contract` / `cli-contract` / `error-codes`），分别落在 `schema.md` / `schema-spatial.md` / `cli-contract.md` / `error-codes.md`，每份恰好一个块 | 改 parser 后要手工重生成四份文档；这次改动本身就要做一遍（决策 N） |
| 文档点名门禁的试跑结果 | 用只读脚本扫描 `WORKFLOW.md`、`README.md`、`README_EN.md`、`docs/功能文档.md`、`SKILL.md` 与 13 份 references 里的 `xxx.py` 记号（排除带通配符、连字符、占位符的写法）：不是 `scripts/` 下文件的只有 `references/cli-contract.md:10` 的 `test_contract_docs.py`（它在 `tests/` 下） | 规则取「`scripts/` 或 `tests/` 下现存的 `.py` 文件名」时当前零误报（决策 M） |
| `REPO_ONLY_MODULES` 按文件名匹配 | `scripts/sync_skills.py:143` `if rel.name in REPO_ONLY_MODULES`；`novel_atlas/contracts.py` 与 `map/contracts.py` 同名，`novel_atlas/schema.py` 与 `validate/schema.py` 同名，后两者运行时必需 | 直接加名字会连带剔除运行时模块，且 `--check` 发现不了；排除规则要先改成按包内路径匹配 |
| 删分发文件要显式清理 | `sync_skills.py --prune`；否则残留算「多余」，`--check` 退出码 1（`test_skill_vendor.py:26-34`） | 每次删入口或模块后跑 `--prune` |
| 入口表与磁盘严格一一对应 | `tests/test_architecture_doc.py:31-40`：`docs/ARCHITECTURE.md` 的入口表行集合 = `scripts/*.py`（除 `_bootstrap.py`） | 删入口必须同步删表行 |
| 提示文案里写死了命令名 | `novel_atlas/map/audit.py:277,418,458,571,664`、`novel_atlas/validate/places.py:220,299,319,434`、`novel_atlas/map/contracts.py:84-95`（进 `schema-spatial.md` 生成块）、`scripts/atlas_map.py:120,218-219` | 改名要同步文案与 `schema-spatial.md`，涉及 `test_atlas_map.py:417`、`test_map_regen.py:284-357` 等测试 |
| 缺 `--book` 的退出码契约 | `tests/test_cli_book_position.py:83-89`：`atlas_map.py` 的 audit / seed / levels / build 缺书时退出码 2 并打印 usage | 子命令集合变了要同步这份清单 |
| 体积上限只在本地检查 | `scripts/pack_skill.py:20` `SIZE_LIMIT = 4 * 1024 * 1024`，量解压后字节数（文本按 LF 计）；CI 跳过 | 3.09 MiB，余量约 928 KiB，清掉两个模块再省约 18 KiB |

既有方案与 CHANGELOG 里的相关决策（通读 design/ 相关方案得出）：

| 观察 | 证据 | 对本次的约束 |
|---|---|---|
| 地图入口分开不是设计决定，是累积 | `design/template/20261220-map-full-regen.active.md`：「不新增独立的 map 重生成脚本…入口收在现有 `map_organic.py` 的可选开关里」；`design/scripts/20261222-map-layout-skeleton.active.md`：skeleton「与 `seed`/`apply-layout` 同一 CLI 入口…放弃项：独立脚本」。两个功能各自选了宿主，没有方案比较过 | 合并入口不推翻任何经过比较的决策，只需在新方案里记下改写了哪些落点 |
| `seed` 有一份明确的保留决定 | `design/scripts/20261222-map-layout-skeleton.active.md`：「`seed` 保留为『已有书补漏』工具，不再是建图主路径」「不改 `seed` 的行为」 | 删除 `seed` 会打破这条，需要单独拍板（决策 J） |
| `skeleton` 重建会丢掉已有节点坐标，`seed` 不会 | `scripts/novel_atlas/map/skeleton.py:69-94`：非 fresh 重建时 `out["nodes"] = nodes`，坐标全部回到画布中心；`scripts/atlas_map.py:145-160` 的 `seed --apply` 只往 `nodes` 追加缺失地点，不动已有节点 | 「编排过又补了地点」的书，现在只有 `seed` 能在不丢手工坐标的前提下补节点；直接删是功能退步 |
| 地点两个脚本分开也没有方案决定过 | `design/template/20261219-place-type-assets.active.md` 只写「`scripts/place_types.py` 提供 `check` / `write` 子命令并注册到 `schema.py`」；`design/scripts/20261213-place-levels-derive-audit-write-split.active.md` 要求入口继续再导出 `derive` / `audit_places` / `type_level` 给测试 | 合并后由 `places.py` 承接这些再导出 |
| 子命令与 `--json` 的规则出自 CHANGELOG | `CHANGELOG.md:2070,2090`（1.5.0「模式是子命令，不是开关」）、`:2015-2020`（1.7.0：外壳当时刻意只覆盖「8 个高频脚本」）；`seek.py` 的例外是有意为之，由 `tests/test_json_contract.py::test_seek_json_is_the_documented_exception` 锁定 | 地图入口从来没进过外壳，没有「保持现状」的决定；`seek.py` 的例外是既定决策，默认不动 |
| 「数据不对时改哪里」对照表留在 SKILL.md 是用户决断 | `design/project/20261212-merge-io-contract-and-byte-idempotence.active.md`：「对照表放哪：SKILL.md 主，WORKFLOW.md 留一份（用户决断）」 | 重排 SKILL.md 时这张表不能下沉 |
| 委派规则在 SKILL.md 只留指针 | `design/project/20261217-delegation-single-source.active.md`：「只留定位句 + 指路句，不留 bullet」 | `## 拆书走委派` 一节维持现状 |
| 两个模块进出分发名单不推翻任何决定 | `REPO_ONLY_MODULES` 的现有判据（`scripts/sync_skills.py:52` 注释）：「只服务仓库侧文档生成/契约测试的模块，运行时不 import，不随 skill 分发」；`schema.py` 在仓库里必须保留（`cli_contract.py`、`tests/test_docs_commands.py`、`tests/test_parser_reflection.py` import 它）；`skills/novel-atlas/SKILL.md:146` 拿 `na_schema` 举过例 | 仓库侧不动，只改分发；SKILL.md 那句例子要换 |
| 已被否决的做法 | `design/scripts/20261213-cli-book-argument-position.active.md`：不新建 `cli.py`（公共 helper 留在 `book.py`）、不做 `EXIT_*` 常量、缺 `--book` 不用 `SystemExit(1)`；`CHANGELOG.md:2102`（1.4.0）「旧参数不保留兼容层」 | 本次沿用：不转发、不留别名、不新建 cli.py |
| WORKFLOW.md 与 SKILL.md 已经漂移且无人把关 | `WORKFLOW.md` 开头：「装好的 skill 以 `references/analyze.md` 为准。两者步骤应保持一致」；它的「数据不对时改哪里」表缺 `place_types.py write` 行与地图行；`docs/功能文档.md:112` 的 `atlas_map.py` 子命令清单停在 5 个；两个文件都没有测试读取 | 属于「改流程时同步改这两处」的范围，只能人工同步 |

事实与推断：

- 已证实：以上各行均由读代码或跑只读脚本得到；import 闭包用临时 Python 脚本按 AST 解析（入口脚本 + `novel_atlas/` 全部模块，含函数内 import）；测试门禁与既有方案各行由通读对应文件得出，列出的行号可逐条回查。
- 已证实：`regen` 不读取节点旧坐标（`scripts/novel_atlas/map/regen.py:774-792`，先 `_layout_nodes` 重新排点），所以 `skeleton` 是否重置坐标不影响 `regen` 的产物。
- 已证实：仓库侧文档与 SKILL.md 存在重复且已漂移（见上表末行），改名需要同步的范围大于计划列出的文件。
- 基线：改动前全量测试 1000 个通过（2026-12-26，71 秒）。

## 4. 方案

改动落在三层：入口脚本（合并、改名、统一公共参数）、分发（排除两个仓库侧模块并加门禁）、文档（SKILL.md 重排、references 与仓库侧文档同步）。`atlas/` 数据与校验规则不动，所以失败路径与今天一致：审计 / 校验有 error 就不写文件，写回仍走原子替换。

已定的收敛结果：

1. **地图**：`atlas_map.py` 成为唯一地图入口，八个子命令 `info / skeleton / spatial-sync / apply-layout / organic / regen / audit / levels`。`map_organic.py` 的两种模式变成子命令（`organic` 只生成底形、`regen` 整图重生成），`map_levels.py` 并入 `levels`，`--project-root` 不再必填（默认取脚本自身所在的项目根）。`seed` 子命令删除，`skeleton` 默认改为增量对齐（4.2）。
2. **构建**：删除 `atlas_map.py build`；`build.py` 构建前跑地图审计，有 error 不出页面。
3. **地点**：`place_levels.py` 与 `place_types.py` 合并为 `places.py {check,write,audit}`。
4. **回原文 / 快照**：`preview.py` 并入 `seek.py`（`show` 子命令，关键词查找仍是不带子命令时的默认）；`snapshot.py` 改 `save` / `diff` 子命令并补文档。
5. **SKILL.md**：保留六流程路由表与五条共同契约；正文只留一条拆书主线。
6. **分发**：`REPO_ONLY_MODULES` 的匹配方式改成按包内路径，再加入 `contracts.py`、`schema.py`；新增门禁测试「每个分发模块都能从某个分发入口到达」。

旧脚本文件（`map_organic.py`、`map_levels.py`、`place_levels.py`、`place_types.py`、`preview.py`）直接删除，不留转发文件、不留别名；新旧命令对照写进 CHANGELOG。

命令映射（`R` = `--project-root "<SKILL_DIR>"`，`B` = `--book "output/{书名}"`）：

| 现在 | 收敛后 | 备注 |
|---|---|---|
| `atlas_map.py R info` | `atlas_map.py info` | 项目根从脚本位置推导，`R` 不再必填 |
| `atlas_map.py R skeleton B --apply` | `atlas_map.py B skeleton --apply` | 默认增量对齐，`--fresh` 才全量重建 |
| `atlas_map.py R spatial-sync B` | `atlas_map.py B spatial-sync` | |
| `atlas_map.py R apply-layout B --in F` | `atlas_map.py B apply-layout --in F` | |
| `map_organic.py B [--seed S] [--regions …]` | `atlas_map.py B organic [--seed S] [--regions …]` | 只生成底形 |
| `map_organic.py B --all --seed S` | `atlas_map.py B regen --seed S` | 整图重生成，主路径 |
| `atlas_map.py R audit B` | `atlas_map.py B audit` | `--json` 改走统一外壳 |
| `atlas_map.py R levels B` / `map_levels.py B` | `atlas_map.py B levels` | 二合一 |
| `atlas_map.py R seed B …` | 删除 | 由 `skeleton` 的增量对齐取代（4.2） |
| `atlas_map.py R build B` | 删除 | 用 `build.py`，它接管地图审计 |
| `place_levels.py B check` / `place_types.py B check` | `places.py B check` | 同时体检 level/branch 与 type |
| `place_levels.py B write` / `place_types.py B write` | `places.py B write` | 一次回填两者 |
| `place_levels.py B audit` | `places.py B audit` | 保留地点树审计 |
| `preview.py B --ch 1-10 --chars 0` | `seek.py B show --ch 1-10 --chars 0` | 关键词查找仍是不带子命令时的默认 |
| `snapshot.py B --label X` / `snapshot.py --diff A B` | `snapshot.py B save --label X` / `snapshot.py diff A B` | 并补上文档 |

#### 4.1 `atlas_map.py`：唯一的地图入口

| 子命令 | 读 | 写 | 取代的旧命令 | 专属参数 |
|---|---|---|---|---|
| `info` | 项目根 | — | `atlas_map.py info` | 无；不需要 `--book`，不提供 `--json` |
| `skeleton` | `atlas/`、书根 `spatial.json` | `--apply` 时写书根 `spatial.json`、`atlas/spatial.json`、manifest | 同名 | `--canvas WxH`、`--fresh`、`--apply`、`--json` |
| `spatial-sync` | 书根 `spatial.json` | `atlas/spatial.json`、manifest | 同名 | `--build`、`--json` |
| `apply-layout` | 导出的布局 JSON | 书根 `spatial.json`、`atlas/spatial.json` | 同名 | `--in F`、`--json` |
| `organic` | 书根或 `atlas/` 的 `spatial.json`、`atlas/places.json` | 同一份 `spatial.json` 的 `regions[]` | `map_organic.py`（不带 `--all`） | `--regions`、`--islands`、`--bays`、`--seed`、`--json` |
| `regen` | 同上，另读 `atlas/relations.json` | 书根 `spatial.json`、`atlas/spatial.json`、manifest，并重建 `index.html` | `map_organic.py --all` | `--islands`、`--bays`、`--seed`、`--json` |
| `audit` | `atlas/` | — | 同名 | `--json` |
| `levels` | `atlas/` | — | `atlas_map.py levels`、`map_levels.py` | `--cutoff`、`--json` |

公共口径：

- `--book`：除 `info` 外必填，写在子命令前后都可以，缺书走 `ap.error`（退出码 2），沿用 `book.py` 的 `add_book` / `needs_book` 机制，不新建 `cli.py`。
- `--json`：除 `info` 外的子命令都认，统一走 `emit_json` 外壳，`command` 写 `atlas_map <子命令>`；`levels` 不再恒为 JSON。各子命令的字段：`audit` → `stats` / `warnings` / `errors`；`skeleton` → `applied` / `fresh` / `canvas` / `nodes` / `by_level` / `preserved` / `added` / `removed` / `root` / `atlas`；`levels` → `levels`；`organic` → `changed` / `regions` / `path`；`regen` → `changed` / `regions` / `nodes` / `warnings` / `built` / `path`；`spatial-sync` / `apply-layout` → `root` / `atlas`。
- 退出码：用法错误（缺 `--book`、缺 `--in`、画布写法不对）→ 2；数据前置不满足（找不到 `spatial.json`、没有 `map_layout`）与审计 / 校验失败 → 1。不引入退出码常量。
- 项目根：`--project-root` 保留为可选覆盖。`find_project_root` 的候选顺序是 显式参数 → `NOVEL_ATLAS_ROOT` → 脚本自身所在的项目根 → cwd 向上；`map_organic.py` 与 `novel_atlas/places/place_types.py` 里各自「从脚本位置往上找」的代码删掉，统一调用它。
- `regen` 不接受 `--regions`：整图重生成与指定区块互斥，不再需要那条退出码 2 的互斥检查。

#### 4.2 `skeleton` 的增量语义（取代 `seed`）

| 情形 | 行为 |
|---|---|
| 没有 `map_layout`，或带 `--fresh` | 全量新建 / 重建，与今天一致：节点落在画布中心占位，写默认 `atlas` |
| 已有 `map_layout`（默认） | 按 `enumerate_nodes` 的枚举规则把节点清单对齐 `places`：地点已不存在或不该有节点的节点删掉；已有节点条目（坐标、`rank` / `label` / `layer` 等）原样保留；缺的节点用 `seed_nodes` 现有的落位规则补上（围绕父级节点，其次层区域多边形内的自由网格，避开已有节点；两者都没有时跳过并在输出里列出）；`regions` 与其余字段一律不动 |

- 今天的「重建模式」（重置坐标、清空 `regions`）不再存在。要重排就跑 `regen`；它不读取旧坐标，所以产物不受 `skeleton` 是否重置影响。
- `novel_atlas/map/seed.py` 与 `seed_nodes` 保留为落位实现，只被 `skeleton` 的增量路径使用；`atlas_map.py` 的 `seed` 子命令、`references/map.md` §2.7 删除。
- `--json` 的 `added` / `removed` 是地点 id 列表；终端输出对应「保留 N · 新增 … · 移除 …」。
- 审计文案「在 nodes 补节点，或跑 atlas_map.py skeleton / seed」改为「…或跑 atlas_map.py skeleton」。

#### 4.3 `build.py` 接管地图审计

构建前校验顺序：`validate` → 地图审计（`audit_data(data, ROOT)`）。任一有 error 就不写文件；`--skip-validate` 同时跳过两者；地图审计的 warning 只打印，`--strict` 仍只看 `validate` 的 warning。没有 `map_layout` 时审计只有一条 warning，不拦截。失败信息指明「跑 atlas_map.py audit 看明细」。

#### 4.4 `places.py`：唯一的地点入口

| 子命令 | 做什么 | 退出码 1 的条件 | `--report` |
|---|---|---|---|
| `check`（默认，只读） | 先做 level / branch 体检（`plan` + `structure_issues`），再做 type 体检（`place_types.plan`） | 有地点定不了级、父级断链、L1 结构问题、类型越界，任一成立 | 一份 markdown，两段 |
| `write` | 先写 level / branch 推导结果（含 `place_levels.overrides.json`，已有条目不动），再写 type 推导结果 | 与 `check` 相同的数据问题 | 同上 |
| `audit`（只读） | 地点树审计：根节点、结构问题、简介线索；统计行加上 type 的计数 | 仅结构问题 | 与今天一致 |

- 推导规则、审计判定、逐条措辞不变；`--quiet` 仍只作用于逐条清单。
- `--json` 外壳的 `command` 写 `places <子命令>`；字段 = level 侧原有字段 + `types{existing, derivable, unknown, skipped, invalid, written}`。
- 旧测试从入口 import 的 `derive` / `plan` / `audit_places` / `structure_issues` / `write_back` / `type_level` 由 `places.py` 再导出。
- `diagnostics.py` 里 `place_levels` 这个错误码域与 `error-codes.md` 的生成块不动。

#### 4.5 `seek.py` 与 `snapshot.py`

- `seek.py`：不带子命令 = 关键词查找，现有参数原样保留为顶层参数（`--keyword` 仍必填）；新增子命令 `show`（`--ch`、`--chars`），即原 `preview.py`。`paragraphs` / `load_chapters` 留在 `seek.py`。`--json` 仍只属于关键词查找，保持现有例外。
- `snapshot.py`：子命令 `save`（`--label`，需要 `--book`）与 `diff A B`（两个位置参数，不读书目录）；不设默认子命令；`diff` 的输出仍是差分 JSON，不接 `--json`。

#### 4.6 SKILL.md 与 references

保留在 SKILL.md：frontmatter、安装说明与自检（改为 `atlas_map.py info`）、六流程路由表、「按需读取」（加一行低频工具索引）、`## 拆书走委派`（不动）、五条共同契约、寻址（目录树、「数据不对时改哪里」对照表、三个通用开关、路径引号、`--out` 口径、书身份、「模式是子命令」规则一句）、`--json`（四键外壳与退出码）、`## 最短路径`、`## 跑通了长什么样`、数据契约。

移出 SKILL.md：

| 内容 | 去处 |
|---|---|
| 「旧书迁移」一段 | `references/analyze.md` 的旧书小节 |
| `--json` 逐脚本字段清单 | `references/cli-contract.md` 生成块之后的手写段 |
| 「模式是子命令」里的逐脚本子命令清单 | `references/cli-contract.md` 已有生成表 |
| 最短路径里的可选步骤（`slices list` / `check`、地点审计、`migrate_realms.py`） | `references/analyze.md` 对应步骤，各补一句「使用时机」 |

最短路径只留一条主线，每步唯一命令：`chunk` → `realms write` → `catalog --before` →（抽取）→ `lint_batch --all` → `merge` → `mentions apply` → `places write` → `validate` → `places check` → `build`。

低频工具的「使用时机」写进各自的流程文档，不新增文件：`references/analyze.md`（`seek.py show`、`failures.py`、`anomalies.py`、`project.py`、`snapshot.py`、`migrate_realms.py`）、`references/ask.md`（`seek.py`）、`references/compare.md`（`compare.py`）。

`references/analyze.md` 的手写「参数」一节：删掉逐脚本参数列表，保留口径说明与「批次边界与续跑不是脚本参数」一段，加一句指向 `references/cli-contract.md`。

#### 4.7 单一源与门禁

- `scripts/sync_skills.py`：`REPO_ONLY_MODULES` 改成按包内相对路径匹配，列入 `novel_atlas/contracts.py`、`novel_atlas/schema.py`、`novel_atlas/cli_contract.py`。
- `scripts/novel_atlas/schema.py`：`TOOL_SCRIPTS` 不再手写，由「`scripts/` 顶层入口 − `NEVER_VENDOR`」生成，与分发入口清单同源；`FLOW_SCRIPTS` 更新名字（`place_levels` / `place_types` → `places`）。`references/cli-contract.md` 重新生成后覆盖全部分发入口。
- `tests/test_parser_reflection.py` 的 `CLI_SCRIPTS` 改为由目录生成；子命令数的期望值随新入口更新。
- 新增门禁测试：对分发入口做 import 闭包（含函数内 import），断言 `skills/novel-atlas/scripts/` 下每个 `na_*.py` 模块都能到达（`na_pkg_*` 包壳除外）。先红后绿：改排除规则前它应因 `na_contracts.py` / `na_schema.py` 失败。

#### 4.8 仓库侧同步清单

`WORKFLOW.md`、`README.md`、`README_EN.md`、`docs/ARCHITECTURE.md`（入口表、数据流水线、改动地图）、`docs/功能文档.md`、`.github/workflows/contract.yml:34`（改跑 `atlas_map.py levels`）、`CHANGELOG.md`（新增一节：破坏性变更 + 新旧命令对照）。`skills/novel-atlas/SKILL.md:146` 举例用的 `na_schema` 换一个仍在分发的模块。

#### 4.9 提交拆分

在 `feat/streamline-skill-flow` 分支上，每步跑全量测试与门禁后单独提交。4.10 的门禁上线后，删掉或改名一个入口就必须在同一步里同步全部文档，否则那一步过不了测试。

0. 准备步：`sync_docs.py`（4.11）与文档点名门禁（4.10）。两者都先写测试再实现；门禁在当前文档上应当直接通过。
1. 分发清理：排除规则改按路径匹配，加可达性门禁测试，剔除两个模块。
2. 地图入口：`atlas_map.py` 吸收 `map_organic.py` / `map_levels.py`，`skeleton` 增量对齐，`--project-root` 可选，同步 CI 与文档。
3. 构建入口：`build.py` 接管地图审计，删除 `atlas_map.py build`。
4. 地点入口：`places.py`。
5. 回原文与快照：`seek.py show`、`snapshot.py save` / `diff`。
6. 文档重排与单一源：SKILL.md、references、`TOOL_SCRIPTS` / `CLI_SCRIPTS` 生成化、仓库侧文档的命令说明。
7. 发布：`VERSION` → 4.36.0、CHANGELOG、`sync_version.py --write` / `--check`、`sync_skills.py --check`、重装验证。

第 2–6 步凡改了 parser 或契约常量，都用 `python scripts/sync_docs.py --write` 更新生成块。

#### 4.10 文档点名门禁

- `tests/test_docs_commands.py` 新增一条测试：扫描 `WORKFLOW.md`、`README.md`、`README_EN.md`、`docs/功能文档.md`、`skills/novel-atlas/SKILL.md` 与 `skills/novel-atlas/references/*.md` 里每个形如 `xxx.py` 的记号（`[a-z_][a-z0-9_]*\.py`，前面不能是字母、数字、下划线、点或斜杠，后面不能是字母、数字、下划线），要求它是 `scripts/` 或 `tests/` 下现存的 `.py` 文件名。
- 带目录的写法只认 `scripts/xxx.py` 与 `tests/xxx.py`：按精确路径查文件是否存在，相对仓库根或 skill 目录（安装后的 `scripts/na_*.py` 扁平模块只在后者）。其余带目录的路径（如 `novel_atlas/map/regen.py`、`eval/score.py`）不查，它们的 basename 不是入口。
- 覆盖行内提及，不只是代码块。现有 `test_scripts_exist` 只管 SKILL.md 与 references 的代码块，`test_skill_vendor.py:81-90` 只管 `<SKILL_DIR>/scripts/…` 这一种写法。
- 不扫 `CHANGELOG.md` 与 `design/`：前者是历史，后者按决策 L 保留旧落点。
- 这条门禁不做自动修正，只报文件名、行号与找不到的记号。

#### 4.11 生成块写入命令

- 新增 `scripts/sync_docs.py`（维护与发布，不随包分发：加入 `NEVER_VENDOR`），提供 `--check`（默认）与 `--write`，并带 `build_parser()`。
- 一张表登记四个块，不在别处重复：`schema.md` ← `novel_atlas.contracts.render_markdown()`（`batch-contract`）、`schema-spatial.md` ← `novel_atlas.map.contracts.render_markdown()`（`spatial-contract`）、`cli-contract.md` ← `novel_atlas.cli_contract.render_markdown()`（`cli-contract`）、`error-codes.md` ← `novel_atlas.diagnostics.render_codes_markdown()`（`error-codes`）。
- `--write` 先算完四个新块，再逐个文件替换标记之间的内容，标记外的手写内容不动；任何一份缺标记或标记不配对就中止，不写任何文件。写入走 `store.atomic_write_text`。
- `--check` 只比对，过期则列出文件名并以退出码 1 结束。
- `tests/test_contract_docs.py` 不变，仍是文档是否最新的门禁；`scripts/release_check.py:81-84` 的循环里加上 `sync_docs.py`。
- `docs/ARCHITECTURE.md` 的入口表加一行；`AGENTS.md`「验证与发布」在 `sync_version.py` 那句后面加一句 `python scripts/sync_docs.py --write`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| A. 旧命令名的兼容范围 | 旧脚本直接删除，不留转发文件、不留别名；CHANGELOG 给新旧对照 | AGENTS.md「不写兼容性代码」；CHANGELOG 1.4.0「旧参数不保留兼容层」、1.5.0 模式开关「全部由同义子命令取代」的先例。计划里的「加别名」按「入口内子命令取代旧开关」理解 | 旧脚本薄转发；子命令别名 |
| B. 地图入口的最终形态 | `atlas_map.py` 八个子命令 `info / skeleton / spatial-sync / apply-layout / organic / regen / audit / levels`；删除 `map_organic.py`、`map_levels.py` | 2026-12-26 用户选定。模式回到子命令，流程六步回到一个入口 | 只并另外两个脚本（保留 `seed` 与 `atlas_map.py build`） |
| C. 地点入口的最终形态 | `places.py {check,write,audit}`：`check` 同时体检 level/branch 与 type，有地点定不了级或类型越界就退出码 1；`write` 一次回填两者；`audit` 保留地点树审计；`place_levels.overrides.json` 文件名不变 | 2026-12-26 用户选定。两个脚本同形状、同目标 | `places.py levels…` / `places.py types…` 两级子命令；两个脚本都保留 |
| D. 构建入口与地图审计归属 | 删除 `atlas_map.py build`；`build.py` 构建前跑地图审计，有 error 不出页面 | 2026-12-26 用户选定。构建入口唯一，行为等同今天的 `atlas_map.py build` | `build.py` 不变、地图流程写成 audit → build 两步 |
| E. 回原文 / 快照类命令 | `preview.py` 并入 `seek.py`（`show` 子命令，关键词查找仍是不带子命令时的默认）；`snapshot.py` 改 `save` / `diff` 子命令并补文档；`compare.py` / `project.py` / `slices.py` 不动 | 2026-12-26 用户选定 | `snapshot.py` 退出 skill 包；只改文档 |
| F. `--json` 统一的范围 | 地图入口全部子命令改走 `emit_json` 外壳（`levels` 不再恒为 JSON）；`places.py` 沿用外壳；`seek.py` 的例外不动；其余没有 `--json` 的脚本本次不扩 | 按既定约束执行，未单独提问：`seek.py` 的例外是有意决策且被测试锁定；1.7.0 把外壳限定在高频脚本，扩大范围不是本次目标 | 给全部入口补 `--json` |
| G. SKILL.md「一条主线」的含义 | 保留六流程路由表与五条共同契约；正文只留一条拆书主线（每步唯一命令），可选步骤移出；逐脚本的 `--json` 字段与低频工具下沉 references 并写明使用时机 | 2026-12-26 用户选定。常驻上下文里留防错规则，查找性内容按需读 | 只留路由和命令（契约不再每次必读）；只删备选不动结构 |
| H. 低频工具放在哪里 | 写进各自的流程文档，不新增文件；SKILL.md「按需读取」加一行索引 | 2026-12-26 用户选定。每个工具只有一处说明，不与流程文档里的命令说明分叉 | 新建 `references/tools.md`；流程文档 + 索引表 |
| I. 分发清理的实现方式 | 先把 `REPO_ONLY_MODULES` 改成按包内路径匹配，再排除这两个模块；新增门禁测试按 import 闭包检查「分发模块必须可达」；删文件后跑 `sync_skills.py --prune` | 按既定约束执行，未单独提问：现有判据就是「运行时不 import 的不分发」；AGENTS.md 要求单一真相与门禁 | 只加名单不加门禁 |
| J. `seed` 的退役方式 | `skeleton` 默认改为增量对齐（节点清单按枚举规则对齐 `places`，已有节点条目与其余字段不动，缺的用 `seed_nodes` 落位补上）；`--fresh` 仍是全量重建；`seed` 子命令删除 | 2026-12-26 用户两轮确认：第 2 轮选定，第 3 轮在补全「重建模式重置坐标、『只补缺失』当时被否」这条旧决策后再次选定。两条建图路径合成一条；仍保证节点一个不漏，与当年否掉「只补缺失」的理由不冲突；`regen` 不读旧坐标，重排不受影响 | 直接删（手工坐标会丢）；默认仍重置、增量另做 `fill` 子命令；保持现状不删 `seed` |
| K. 版本号怎么升 | 4.36.0；CHANGELOG 最新一节顶部列「破坏性变更」与新旧命令对照 | 2026-12-26 用户选定，沿用仓库惯例；旧命令名不存在任何数据文件里，影响面小 | 5.0.0 |
| L. 被改写落点的旧方案怎么标 | 旧方案保持 ACTIVE、不改文件；本方案第 5 节列出被改写的决策行与出处 | 2026-12-26 用户选定，沿用仓库先例（部分受影响的方案不翻状态） | 旧方案顶部加指路行；改成 SUPERSEDED |
| M. 仓库侧文档要不要加门禁 | 加：`tests/test_docs_commands.py` 新增「点名的脚本必须存在」的测试，范围与规则见 4.10 | 2026-12-26 用户选定。这些文档不在任何测试范围内且已经漂移过；按 4.10 的规则试跑，当前零误报 | 不加，维持人工同步 |
| N. 生成块要不要写入命令 | 加：`scripts/sync_docs.py --check` / `--write`，接入 `release_check.py` | 2026-12-26 用户选定。与 `sync_version.py`、`sync_skills.py` 同一模式；`test_contract_docs.py` 继续把关 | 维持手工替换四个块 |

既定约束（引用，不重复问）：

- AGENTS.md：不写防御性、兼容性代码；收口替换，不追加覆盖；契约要变时先改单一源再生成文档、更新测试。
- `SKILL.md:105`：模式是子命令，不是开关；不带子命令时是只读的那一档。
- `SKILL.md:107-122`：`--json` 外壳四键 `ok` / `status` / `command` / `book`；`seek.py` 是唯一例外。
- `scripts/novel_atlas/book.py:48-60`：`--book` 由 `add_book` 统一挂载，子 parser 用 `hidden=True`。

## 5. 影响范围、风险与回滚

- 影响（入口与脚本）：删除 `scripts/map_organic.py`、`map_levels.py`、`place_levels.py`、`place_types.py`、`preview.py`；新增 `scripts/places.py`、`scripts/sync_docs.py`；改 `atlas_map.py`、`build.py`、`seek.py`、`snapshot.py`、`release_check.py`、`sync_skills.py`（`NEVER_VENDOR`）。分发入口 24 → 20。
- 影响（包内模块）：`novel_atlas/map/skeleton.py`（增量对齐）、`map/__init__.py` 与 `map/context.py`（项目根候选）、`map/audit.py` / `validate/places.py` / `map/contracts.py`（提示文案里的命令名）、`places/place_types.py`（读素材清单改走 `find_project_root`）、`schema.py`（名单生成化）。分发模块 86 → 84（少 `na_contracts.py`、`na_schema.py`）。
- 影响（测试）：只改触及的——`test_parser_reflection`、`test_cli_book_position`、`test_json_contract`、`test_docs_commands`（加文档点名门禁）、`test_skill_vendor`、`test_architecture_doc`、`test_atlas_map`、`test_map_skeleton`、`test_map_regen`、`test_map_organic`、`test_map_canvas`、`test_map_interaction`、`test_place_levels`、`test_place_types`、`test_preview`、`test_seek`、`test_book_meta`、`test_merge_io_contract`、`test_projection`、`test_release_check`；新增可达性门禁、`sync_docs.py` 与各新契约的测试。
- 影响（文档与 CI）：4.8 的清单，加 `references/map.md`（流程改写为单入口、删 §2.7）、`references/analyze.md`（第 1、7 步、「参数」一节、低频工具使用时机）、`references/ask.md`、`references/cli-contract.md`、`references/schema-spatial.md` 生成块、`references/place-taxonomy.md`；`AGENTS.md`「验证与发布」加一句 `sync_docs.py --write`。4.10 的门禁覆盖的每一份文档都要在这一轮里对齐。
- 保持不变：`atlas/` 数据结构与校验规则；`place_levels.overrides.json` 的文件名与读回规则；批次格式；`template/` 渲染；错误码域；`atlas_map.py` / `audit.py` 的名字；六个流程文件；SKILL.md 三个被测试写死的标题与「数据不对时改哪里」对照表；`seek.py --json` 的例外；`REPO_ONLY_MODULES` 的判据本身。
- 被本方案改写的既有落点决策（决策 L，旧方案保持 ACTIVE）：

| 旧方案 | 被改写的决策 | 现在的落点 |
|---|---|---|
| `design/scripts/20261222-map-layout-skeleton.active.md`（:67、:76-77） | `seed` 保留为「已有书补漏」工具；`skeleton` 重建模式重置 `nodes` 坐标并清空 `regions`，「只补缺失」为放弃项 | `seed` 删除；`skeleton` 默认增量对齐，`--fresh` 全量重建（4.2） |
| `design/scripts/20261213-atlas-map-audit-seed-split.active.md`（:22、:50） | 入口再导出 `seed_nodes` 供测试与其它脚本 | `seed_nodes` 只作为 `skeleton` 的落位实现；测试改从 `novel_atlas.map` 导入 |
| `design/template/20261220-map-full-regen.active.md`（:22、:33） | 整图重生成的入口收在 `map_organic.py` 的 `--all` 开关里 | `atlas_map.py regen` |
| `design/template/20261220-map-organic-seed.active.md`（:20） | `--seed` 挂在 `map_organic.py` | `atlas_map.py organic --seed` / `regen --seed` |
| `design/template/20261220-organic-region-boundary.active.md`（:63） | CLI 入口是 `scripts/map_organic.py` | `atlas_map.py organic` |
| `design/scripts/20261223-region-islands-bays-opt-in.active.md`（:22、:57） | `--islands` / `--bays` 挂在 `map_organic.py` | `atlas_map.py organic` 与 `regen` 的参数 |
| `design/scripts/20261222-map-layout-semantic-only.active.md`（:54、:57-58） | 缺省几何的提示文案指向 `map_organic --all` | 文案指向 `atlas_map.py regen` |
| `design/template/20261219-place-type-assets.active.md` | `place_types.py` 提供 `check` / `write` 并注册到 `schema.py` | `places.py` 的 `check` / `write` |
| `design/scripts/20261213-place-levels-derive-audit-write-split.active.md` | 入口 `place_levels.py` 的三段式与再导出 | `places.py` 承接；推导规则、判定、措辞不变 |
| `design/project/20261216-phase2-contract-surfaces.active.md`（:49） | CLI 契约文档从手写的 `schema.TOOL_SCRIPTS` 反射 | 名单由入口目录生成，覆盖全部分发入口 |
| `design/project/20261213-package-source-and-flat-vendor.active.md` | `schema.py` 兼容仓库与 skill 两种形态、默认随包 | `schema.py`、`contracts.py` 只留仓库侧 |

- 主要风险：

| 风险 | 触发条件 | 怎么发现 | 怎么缓解 |
|---|---|---|---|
| `skeleton` 语义变化 | 已有地图的书重跑 `skeleton --apply` | 迁移后的 `test_map_skeleton.py`；真实书回归 | `--fresh` 保留全量重建；`regen` 不读旧坐标 |
| `build.py` 门槛变严 | `atlas/spatial.json` 的 `map_layout` 有审计 error，今天能直接出页面 | 真实书回归 + 样例构建 | 失败信息指向 `atlas_map.py audit`；`--skip-validate` 可临时绕过 |
| 可达性门禁误报 | 出现静态分析看不到的动态 import | 门禁把需要的模块报成不可达（测试红，不会静默） | 门禁只拦「不可达的分发模块」，不参与生成分发清单 |
| 生成块手工替换出错 | 改 parser 后忘记重生成 | `test_contract_docs.py` 逐字比对 | 门禁足够，无额外措施 |
| 仓库侧文档漏改 | WORKFLOW / README / 功能文档不在测试范围 | 收尾时全仓 grep 五个旧文件名 | 列入测试计划的「文档人工核对」行 |
| `TOOL_SCRIPTS` 生成化后范围不对 | 把仓库维护脚本也写进 `cli-contract.md`，或漏掉分发入口 | `test_contract_docs.py`；人工核对 | 与 `NEVER_VENDOR` 同源 |
| 文档点名门禁误报 | 文档里出现不是真实文件的 `.py` 记号（举例用的假名、带占位符的名字） | 门禁报出文件名、行号与记号 | 规则已排除通配符、连字符、占位符写法；按 4.10 试跑当前零误报；确需举例的假名改成不含 `.py` 的写法 |
| `sync_docs.py --write` 覆盖手写内容 | 标记缺失或位置写错 | 标记不配对时中止、不写任何文件；标记外不动；`git diff` 可见 | 只替换标记之间的块 |

- 回滚：按提交粒度回退，无数据迁移。`places.py write` 写的仍是同一份 `place_levels.overrides.json`，回滚后旧脚本可直接读；分发文件用 `scripts/sync_skills.py` 重新生成即可复原。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 基线 | 改动前 `.venv/Scripts/python.exe -m unittest discover -s tests` | 全绿 | 通过：1000 个测试，71 秒（2026-12-26，在 `a4bfd19` 上测）；开工时 HEAD 已到 `da2370f`，在其上重跑：1004 个通过，69 秒 |
| 准备步（先红后绿） | `sync_docs.py`：在临时副本里制造过期块，`--check` 报出并以 1 退出，`--write` 后恢复一致；缺标记的副本上 `--write` 中止且不改文件。文档点名门禁：对当前全部文档通过，对临时去掉一个入口文件的副本失败并报出文件名与行号 | 新测试先失败、实现后通过 | 通过：`tests/test_sync_docs.py`（过期块、缺标记、`--check` / `--write` 互斥）；`tests/test_docs_commands.py` 的点名门禁对现有文档零误报，合成副本上报出 `gone_entry.py` 的文件与行号。提交 `6425857` |
| 单元 / 契约（先红后绿） | 新增：`skeleton` 增量对齐（已有坐标保留、缺失补上、消失删除、`--fresh` 全量）；`atlas_map.py` 子命令集合、缺书退出码 2、各子命令 `--json` 外壳；`build.py` 地图审计拦截与 `--skip-validate`；`places.py` 三个子命令的退出码与 `command` 标签；`seek.py show`；`snapshot.py save` / `diff`；分发模块可达性门禁 | 新测试先失败、实现后通过；断言错误码与行为，不按中文文案 | 通过：`tests/test_map_skeleton.py`、`tests/test_atlas_map.py`（含 `SeedNodesTest`、JSON 外壳、扁平分发下不带 `--project-root`）、`tests/test_build_gate.py`（反例用 `atlas.stampPolicy` 越界）、`tests/test_place_levels.py`、`tests/test_seek.py`、`tests/test_projection.py` 的 `SnapshotCliTest`、`tests/test_skill_vendor.py` 的可达性（改排除规则前因 `na_contracts.py` / `na_schema.py` 失败）。第 6 步的名单生成化与 `SkillMdScopeTest` 同样先红后绿 |
| 既有测试迁移（只改触及的） | 见第 5 节「影响（测试）」 | 全绿 | 通过：只改点名到的文件；`tests/test_preview.py` 并入 `tests/test_seek.py`，没有批量重写 |
| 全量 | `.venv/Scripts/python.exe -m unittest discover -s tests -v` | 全绿 | 通过：发布提交 `89ff78e` 上 1044 个测试通过、1 个跳过，87 秒（2026-12-26） |
| 生成物一致 | `python scripts/sync_skills.py --check`（删文件后先 `--prune`）、`python scripts/sync_version.py --check`、`python scripts/sync_docs.py --check`；`test_contract_docs.py` 比对四个生成块 | 一致 | 通过：三项 `--check` 均一致（版本 4.36.0），`test_contract_docs.py` 通过 |
| 样例 / CI 等价 | 对 `output/fictional` 跑 `validate.py`、`build.py`、`anomalies.py`、`atlas_map.py levels`；`python scripts/release_check.py` | 通过 | 通过：`validate.py` 结果「通过 · 警告 2」，其余三条正常；`release_check.py` 通过（4.36.0）。另在本机复刻了 CI 第二个 job——把 skill 拷到别处、在没有仓库的目录里跑 `validate` / `build` / `anomalies` / `project` / 五种 `export` / `audit stats` / `compare`，全部通过 |
| 真实书回归 | 本机真实书改动前后用同一种子跑 `regen`，比较写出的 `spatial.json`；`places.py write` 写出的 `places.json` 与 overrides；`build.py` 产物 | 数据一致；差异只允许出现在方案列明项（`skeleton` 默认增量、`build.py` 新增审计门槛） | 通过：凡人修仙传、蛊真人、遮天三本书的临时副本上，改动前（`da2370f`）与改动后用 `--seed 7` 重生成，`atlas/spatial.json`、书根 `spatial.json`、`atlas/places.json`、`place_levels.overrides.json`、`atlas/manifest.json`、`index.html` 逐字节一致；`places.py` 的人读输出等于旧两个脚本输出拼接。差异只有方案列明的一项：新的 `build.py` 会打印地图审计的 warning。回归另量到 `regen` 重复审计（已修，见第 7 节）与 `build.py` 因审计变慢（未改，见第 7 节）。遮天没有 `map_layout`，`regen` 新旧都拒绝执行 |
| 文档人工核对 | 全仓 grep `map_organic.py`、`map_levels.py`、`place_levels.py`、`place_types.py`、`preview.py`（CHANGELOG 历史与 `design/` 旧方案除外） | 零命中 | 通过：零命中（2026-12-26，`89ff78e`） |
| 重装验证 | 以新用户视角重装 skill，复跑 `atlas_map.py info`、`atlas_map.py --book B levels`、`atlas_map.py --book B regen`、`places.py --book B check`、`seek.py --book B show --ch 1-3`、`snapshot.py --book B save` | 可用 | 通过：`pack_skill.py` 打包后解压到临时目录，从另一个工作目录复跑六条命令（`regen` 在真实书副本上跑，页面重建成功；`levels --json`、`snapshot diff`、`build` 也一并跑过），包内每个入口的 `--help` 正常且不指向仓库路径；包的顶层只有 `novel-atlas/`，没有混进仓库侧模块 |

## 7. 决策记录

- 2026-12-26：创建方案；复述需求时向用户说明了「加别名」的读法（不留旧脚本文件，依据 AGENTS.md 不写兼容性代码），用户未提出异议，按此记入决策 A。
- 2026-12-26 第 1 轮 grill（4 问，用户均选建议项）：
  - G：保留六流程路由表与五条共同契约，正文只留一条拆书主线。否掉「只留路由和命令」——证据格式、默认只读这类规则会不再每次必读；否掉「只删备选不动结构」——主线只体现在命令层。
  - B + D：`atlas_map.py` 八个子命令，`build.py` 接管地图审计。否掉「`build.py` 不变」——漏跑审计时坏地图照样出页面；否掉「只并另外两个脚本」——两个构建入口、两条建图路径的问题还在。
  - C：合并为 `places.py check|write|audit`。否掉「两级子命令」——「这步该跑哪个」的判断没有减少；否掉「两个脚本都保留」——重叠还在。
  - E：`preview.py` 并入 `seek.py`（`show`），`snapshot.py` 改 `save` / `diff` 并补文档。否掉「`snapshot.py` 退出 skill 包」——skill 用户失去重跑前后的快照对比；否掉「只改文档」——边界问题留在脚本层。
- 2026-12-26：F、I 未单独提问，按既定约束执行（理由见关键决策）；后台核查带回 `seed` 的既有保留决定（`design/scripts/20261222-map-layout-skeleton.active.md`），列为决策 J 进入第 2 轮。
- 2026-12-26 第 2 轮 grill（4 问，用户均选建议项）：
  - J：`skeleton` 改成增量、删 `seed`。否掉「直接删、`skeleton` 不变」——编排过的手工坐标会丢；否掉「保留 `seed` 作低频子命令」——「`skeleton` 还是 `seed`」的判断仍留给模型。
  - H：低频工具的使用时机写进各自的流程文档。否掉「新建 `references/tools.md`」——与流程文档两处说明会分叉；否掉「流程文档 + 索引表」——多一份要维护的文件。
  - K：4.36.0。否掉 5.0.0——与仓库至今的做法不一致。
  - L：旧方案保持 ACTIVE，本方案列清单。否掉「旧方案顶部加指路行」——要改 ACTIVE 文件；否掉「改成 SUPERSEDED」——这些方案的算法设计仍然有效。
- 2026-12-26 第 3 轮（1 问，补全事实后确认）：整理被改写的旧决策时发现 `map-layout-skeleton` 还定了「重建模式重置 `nodes` 坐标、清空 `regions`」并把「只补缺失」列为放弃项，第 2 轮提问时只讲了「`seed` 保留」一条。补全后用户再次选定「增量对齐为默认」，J 按此定稿；否掉「默认仍重置、增量另做 `fill` 子命令」与「保持现状不删 `seed`」。
- 2026-12-26 第 4 轮（2 问）：用户问「按这个方案执行，以后会更方便维护吗」。评估结论是命令与分发这一层会更好维护，文档体量不减、生成块仍靠手工替换、仓库侧文档没有门禁是三处没被方案覆盖的地方，据此建议加「仓库侧文档门禁」与「生成块写入命令」。用户选「两条都加」，记为决策 M、N；否掉「只加文档门禁」「都不加」。编码时机用户选「先不动」；否掉「独立 worktree 现在开始」「等另一会话提交后再开始」。同时把「不缩减 references 体量、不重排流程文档的规则内容」写进非目标。
- 2026-12-26：第 4 轮后方案更新完毕（新增 4.10、4.11 与准备步），决策点 A–N 全部定稿；编码未开始。
- 2026-12-26：并行会话的改动已提交（`da2370f`，批次排序与实体合并修复），工作区只剩本方案与 `feature(plan).md` 两处文档改动；此前记录的先后依赖不再存在。
- 2026-12-26（实现偏离，未经用户确认）：准备步试跑 4.10 的规则，现有文档零误报；但按字面排除「前面是斜杠」的记号后，`python scripts/xxx.py` 这种写法不被检查，而试跑显示 27 个顶层入口都以 `scripts/` 前缀出现在这些文档里（WORKFLOW / README 的代码块几乎全是它），门禁会漏掉它最该拦的提及。规则补一条：`scripts/xxx.py`、`tests/xxx.py` 按精确路径查；其余带目录的路径不查。另加结尾边界（后面不能是字母、数字、下划线），避免 `.pyc` 这类写法被截成 `.py` 误报。
- 2026-12-26（第 2 步地图入口的实现细节，未经用户确认；行为与 4.1 / 4.2 一致，以下只记方案没写到的取舍）：
  - `skeleton --json` 在 4.1 列出的字段之外多一个 `skipped`：枚举规则认为该有节点、但层内既没有锚点也找不到空位的地点 id。`preserved` 改为旧 `map_layout` 里除 `nodes` 外的全部顶层键（`regions` 现在也保留，所以进列表）。`fresh` 时 `added` / `removed` / `skipped` 都是空列表。
  - 增量补上的节点，`layer` / `rank` / `label` 沿用 `enumerate_nodes`，与全量新建同一规则（`layer` 取最近 L1 祖先）。旧 `seed` 对标了 `map_layer` 的 L2 根会把节点归到那一层，增量对齐不做这个区分。
  - `seed_nodes` 的签名改为 `seed_nodes(layout, places, wanted)`：目标清单由调用方（`enumerate_nodes`）给出，它只负责落位；层归属不再在 `seed.py` 里另算，`_map_root_of` 一并删除。
  - `--canvas` 写法不对交给 argparse 的 `type=` 报错（退出码 2、带 usage），不再 `SystemExit(文案)`（退出码 1）。
  - `organic --json` 多一个 `regions`（区块数）；`regen --json` 不再有旧 `--all` 输出里的 `full: true`。
  - `find_project_root` 的第三个候选是 `map/context.py` 自身所在目录向上找：仓库形态在 `scripts/novel_atlas/map/`，扁平分发在 `<SKILL_DIR>/scripts/`，两种形态都走得到项目根，不必判断形态。
  - `regen` 与 `spatial-sync --build` 拉起的 `build.py` 在 `--json` 下捕获输出（人读文字不混进 stdout），失败时把子进程 stderr 转到 stderr 再按子进程退出码退出。
  - `WORKFLOW.md` 流程 E：「可选 · `seed`」改为「可选 · 补节点（`skeleton` 增量对齐）」，「可选 · `map_organic.py --all`」改为「可选 · `organic`」；顺手修了 E0 一处乱码断句（`&#x653E;` 与多余的 `**`）。
- 2026-12-26（第 3 步构建入口的实现细节，未经用户确认）：`build.py` 把地图审计的 warning 以 `! [地图] …` 打到 stderr、error 以 `✗ [地图] …` 打到 stderr（与 validate 的报错同一格式，超过 12 条折叠计数），失败信息为「地图审计失败（N 个错误），跑 atlas_map.py audit 看明细」。门禁测试用 `atlas.stampPolicy` 取值越界当反例——探查 7 种坏数据后确认它是 validate 不报、只有审计报的错误；节点越界、引用不存在的地点这类 validate 自己就会拦，区分不出审计这一层。
- 2026-12-26（同上，实现偏离，未经用户确认）：补上路径写法后门禁在现有文档上报出 1 处：`references/schema.md:571` 的 `scripts/na_foreshadow_rules.py` 是安装后才有的扁平模块，只存在于 `skills/novel-atlas/scripts/`。路径写法改为相对两个根解析——仓库根与 skill 目录。修正后对现有文档零误报。
- 2026-12-26（第 4 步地点入口的实现细节，未经用户确认；行为与 4.4 一致，以下只记方案没写到的取舍）：
  - 人读输出 = 旧 `place_levels.py` 的输出接旧 `place_types.py` 的输出（样例书与三本真实书上逐字节对照过）；`audit` 多一行「语义类型：…」。`--report` 合成一份两段（`## level / branch`、`## 语义类型`），标题改为「地点推导报告」，文档里的示例文件名从 `place-types.md` 改为 `places.md`。
  - `write` 里类型体检排在 level 回填之后（L1 不写 `type`，要先知道推导后的 level）；level 与 type 仍是两次 `write_atlas`，与旧的两个脚本一致，没有合并成一次写。
  - `--json` 的 `items` 只有 level 侧的条目；旧 `place_types.py --json` 的逐条 `items`（`type` / `action` / `why`）没有带过来，类型侧只有 `types` 计数（按 4.4「字段 = level 侧原有字段 + `types{…}`」）。`check` / `audit` 的 `types.written` 是 `0`（旧脚本在不写时不输出这个键）。
  - **偏离 4.4**：方案写「旧测试从入口 import 的 `derive` / `plan` / `audit_places` / `structure_issues` / `write_back` / `type_level` 由 `places.py` 再导出」。核查后没有任何测试从入口取这些符号（`tests/test_place_levels.py` 早已改从 `novel_atlas.places` 取），再导出没有消费方，按「不写兼容性代码」不写。
  - `write` 的退出码改成与 `check` 相同（仍有定不了级的地点就退出 1，能写的已写）；旧 `place_levels.py write` 不因「定不了级」退出 1。这是 4.4 表里定的变化，发布时写进 CHANGELOG。
  - 包内提到旧脚本名的注释与文案一并改掉：`contracts.py`（`schema.md` 生成块）、`diagnostics.py` 的模块说明、`lint.py`、`merge/places.py`、`places_taxonomy.py`、`merge.py` 的两条提示、`batch_template.md`。错误码域 `place_levels` 与 `error-codes.md` 的生成块不动。
  - 测试：`tests/test_place_levels.py`、`tests/test_place_types.py` 保留文件名与纯函数用例，CLI 用例改走 `places.py`；新增 5 条合并契约（一次体检两类问题、`write` 一次回填两者且仍退出 1、报告两段、`--json` 的 `command` 与 `types`、`audit` 打印类型计数且只有结构问题失败）。
  - `SKILL.md` 最短路径这一步先改成 `places write` → `validate` → `places check`，整体重排留给第 6 步。
- 2026-12-26（第 5 步回原文与快照的实现细节，未经用户确认；行为与 4.5 一致，以下只记方案没写到的取舍）：
  - `seek.py` 的 `--book`、`--keyword` 在 argparse 上都设不成 required（`show` 那条路不需要它们），改由 `main()` 判必填（退出码 2，文案与其他入口一致）。
  - **偏离 4.5「`--keyword` 仍必填」的落点**：必填没变，但从 argparse 的 `required=True` 变成 `main()` 里的 `ap.error`。为了让反射出的 MCP schema 不因此把 `keyword` 当成可选，主 parser 上加了 `bare_required=("book", "keyword")`：`schema.tools_for` 见到它就保留脚本级 tool（`seek`），必填 = argparse 的必填 ∪ `bare_required`。做法与既有的 `needs_book` 相同。
  - `seek_show` 这个 tool 只继承 `--book`：子 parser 上用 `shared=("book",)` 声明（其余入口没有声明，行为不变，仍继承全部顶层参数）。`cli-contract.md` 生成块里「子命令同样接受顶层 …」那句按同一个声明生成，`seek.py` 一节因此是只接受 `--book`。
  - 关键词查找的开关（`--keyword` / `--context` / `--limit` / `--chapter-range` / `--ignore-case` / `--json`）与 `show` 同用时退出 2：写在 `show` 之后由 argparse 报 `unrecognized arguments`，写在之前由 `seek.py` 自己报。是否传过按默认值判断，显式传默认值会被放过。
  - `snapshot.py`：不设默认子命令 = subparsers `required=True`，不带子命令时是 argparse 的「the following arguments are required: {save,diff}」（退出 2）；`save` 缺 `--book` 也是退出 2。`diff` 的两个位置参数叫 `a` / `b`，与差分 JSON 里的 `a` / `b` 键同名。`--label` 的说明原写「不给用时间戳」，实际是留空，已改正。
  - 输出对照：关键词查找、`show`、`save` 的产物、`diff` 的输出与旧脚本逐字一致（真实书前 30 章与样例书）。
  - 测试：`tests/test_preview.py` 并入 `tests/test_seek.py`（`ShowTest`），新增开关隔离与缺 `--keyword` 的用例；`tests/test_projection.py` 新增 `SnapshotCliTest`；`test_cli_book_position` / `test_cli_contract` / `test_parser_reflection` 各补 seek、snapshot 的条目。
- 2026-12-26（第 6 步文档重排与单一源，未经用户确认；行为与 4.6 / 4.7 一致，以下只记方案没写到的取舍）：
  - 非入口脚本只有一份名单 `NON_ENTRY_SCRIPTS`，放在 `novel_atlas/schema.py`（含 `_bootstrap.py`）；`TOOL_SCRIPTS` 由目录减它生成，`sync_skills.py` 的 `NEVER_VENDOR` 由它减去垫片得到。新增测试断言 `TOOL_SCRIPTS` 等于 `sync_skills` 分发的入口清单。
  - `TOOL_SCRIPTS` 因此多出 `migrate_realms.py`（手写名单一直漏了它），`cli-contract.md` 多出它的参数表；`EXTRA_SCRIPTS` 删除。
  - `FLOW_SCRIPTS` 去掉 `audit`，定义为「最短路径里出现的脚本」，`tests/test_docs_commands.py` 断言两边一致。`audit` 是疑点复核流程的入口，不在拆书主线上。
  - `sync_version.py` 补了 `build_parser()`：`CLI_SCRIPTS` 改成由目录生成后，它进了反射契约，而它的 parser 原先写在 `main()` 里。`CLI_SCRIPTS` 同时多出 `migrate_realms` / `release_check` / `accuracy`。
  - `cli-contract.md` 生成块开头现在按各脚本的 parser 列出认 / 不认 `--json` 的入口，取代原先对所有脚本一概而论的「`--json` 可选」；SKILL.md 不再手写「13 个脚本」名单。
  - 生成名单时发现 `migrate_realms.py --json` 输出的也是裸 JSON（`{book, state, …}`），SKILL.md 原写「唯一的例外是 `seek.py`」不准，改成「两个例外」。没有改脚本行为。
  - SKILL.md：旧书迁移一段原文搬进 `analyze.md` 第 0 步；逐脚本的 `--json` 字段与「模式是子命令」的说明放进 `cli-contract.md` 生成块之后的手写两节；「按需读取」末尾加一句低频工具索引；最短路径每行带行尾注释。
  - `analyze.md`：第 7 步改写为主线 `write` → `check`、`audit` 标可选并写使用时机；第 9 步标「可选」；第 4 步补 `snapshot.py` 的用法与 `slices list` / `check` 的使用时机；`migrate_realms.py` 标「可选，仅旧书」；重跑顺序统一写成 `merge → places write → validate → places check`（`place-taxonomy.md` 同）；「参数」一节删掉逐脚本列表。
  - 仓库侧：`WORKFLOW.md` 阶段 7 改成 7a 回填与硬门槛 / 7b 判断并写 overrides / 7c 审计（可选）；`README.md` 与 `README_EN.md` 的快速开始补上 `realms write` 与 `places write` → `check`；`docs/ARCHITECTURE.md` 单点真相表改为「入口名单按目录生成」。
  - 新增 `SkillMdScopeTest`：低频工具在各自流程文档里有说明；查找性内容（旧书迁移、`--json` 字段明细、逐脚本子命令清单）只在 references。
- 2026-12-26（真实书回归带出的修正，未经用户确认）：第 3 步让 `build.py` 接管地图审计后，`atlas_map.py regen` 与 `spatial-sync --build` 会在写回前审计一次、重建页面时再审计一次（基线的 `map_organic.py --all` 只审计一次）。实测 521 个节点的书一次审计约 30 秒，`regen` 因此从约 45 秒涨到约 75 秒。改为这两处调用 `build.py --skip-validate`（它们刚对同一份数据跑过审计与校验），`regen` 回到与旧命令相同；`--skip-validate` 的说明与 `analyze.md` 同步，新增一条测试。
- 同一次回归量到、**没有改**的事实（不在本方案范围内，留给用户决定）：`build.py` 在主路径上多了地图审计，大书上从不到 1 秒变成 30–55 秒。审计慢在 `novel_atlas/map/overlap.py` 的 `_valid_poly`：`region_contains` 每次调用都逐点重新校验同一个多边形，剖析里约九成时间花在这里（本分支没动过这个文件）。在临时进程里试过按多边形对象缓存校验结果：17.5 秒降到 2.8 秒，结果一致。
- 2026-12-26（第 7 步发布，未经用户确认的取舍）：版本 4.36.0；CHANGELOG 新一节分「破坏性变更 / 新旧命令对照 / 新增与改进 / 文档 / 维护与门禁」，对照表取自第 4 节的命令映射，`--json` 的两个例外（`seek.py` 关键词查找、`migrate_realms.py`）写明。重装验证、CI 第二个 job 的本机复刻、三本真实书的回归与旧名 grep 的结果见第 6 节。验证全部通过后方案转为 ACTIVE。
