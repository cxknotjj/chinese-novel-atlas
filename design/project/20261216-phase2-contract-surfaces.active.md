# 第二阶段契约收口：CLI/错误码文档生成、测试断言规范与发布前检查

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | project |
| 需求来源 | 用户：「然后是第二阶段。」；bug.md #43、#58、#59 |

## 1. 原始诉求

第一阶段完成后的第二阶段计划：

- **文档生成**：把 CLI 参数默认值、错误码表、地图字段表从常量生成到 `references/`；生成块用 `test_contract_docs.py` 同一模式锁住。
- **错误码收口**：`diagnostics.CODES` 目前只管 lint/failures。先记录 validate/realms/place_levels 现有规则名，再逐步统一成稳定 `code`；不要一次改文案，保持输出兼容。
- **测试风格迁移（#58）**：新测试一律纯函数 + 错误码/行为断言；旧测试不批量重写，只在新改动触及时顺手改。端到端 subprocess 只留关键链路。
- **分发一致性（#43）**：仓库内已有 `sync_version --check` 和 `sync_skills --check`；再加发布前检查，旧安装目录清理只写进升级文档，不自动删用户机器文件。

## 2. 目标与边界

**目标**

- CLI 参数的默认值、取值枚举与说明从 `build_parser()` 单一源生成到 skill 文档，并与测试门禁绑定。
- 把 validate / map / realms / place_levels / lint 现有规则名与错误码登记到统一注册表，生成错误码表；不改变任何现有输出文案、码与退出码。
- 确立并落地测试断言规范：新增/改动测试优先纯函数 + 错误码/行为断言，旧测试不做全量重写。
- 增加仓库可执行的发布前检查（版本标记、skill 副本、打包产物），README 补充升级与旧安装清理说明。

**非目标**

- 不执行 #78（viewer.css 覆盖层清理）。
- 不把 validate / realms / place_levels 的中文规则标签改名为英文机器码，不改既有输出形状。
- 不自动删除用户机器上的旧安装目录。
- 不重写全部旧测试；不改变现有 CLI 行为与 JSON 输出。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| CLI 参数有单一源但无文档生成 | `scripts/novel_atlas/schema.py` 反射 `build_parser()`；`test_parser_reflection.py` / `test_docs_commands.py` 只校验 flag 存在与 schema 覆盖，不生成参数/默认值表 | 参数默认值靠人写文档，可能漂移 |
| 错误码分散多套 | 改前 `diagnostics.CODES` 只覆盖 lint/evidence；validate 用「规则1/字段/地图/空间/…」，realms 用 `realm.id.dup` 等，place_levels 用中文码；`test_diagnostics.py` 只对 lint/evidence 做 AST 门禁 | 新增规则可能漏登记，使用者缺完整错误码表 |
| 测试断言偏文案/子进程 | `test_validate.py` 大量 `assertIn("起点不存在", ...)`；全仓库约 110 处 subprocess 调用；`test_reference_contract.py` 也断言中文片段 | #58 的定位慢、改文案就碎 |
| 版本/副本已有仓库内门禁 | `sync_version.py --check` 校验 VERSION→SKILL/README/plugin/marketplace/CHANGELOG；`sync_skills.py --check` 校验副本；`test_version_sync.py`、`test_skill_vendor.py` 已覆盖 | 缺「打包 zip 内容与版本一致」的发布前检查和升级/清理文档 |
| 安装说明未提旧安装并存 | 改前 `README.md` 安装节只讲首次安装与更新重跑；未说明 marketplace 安装与手工目录安装同时存在会触发词重叠、需删除旧目录 | #43 的文档缺口 |

事实与推断：读码与测试确认；#43/#58/#59 的现状来自 bug.md 与上述证据。

## 4. 方案

- **CLI 契约文档**：新增 `scripts/novel_atlas/cli_contract.py`，从 `schema.TOOL_SCRIPTS` 的 `build_parser()` 反射出每个脚本/子命令的参数、类型/取值、默认值、必填与说明，渲染成带 `<!-- BEGIN cli-contract -->` 标记的块；新建 `skills/novel-atlas/references/cli-contract.md` 存放生成块，`SKILL.md` 的参考文档列表加指引，`tests/test_contract_docs.py` 比对文档块与 `SKILL.md` 链接。
- **错误码收口**：在 `diagnostics.py` 新增 `VALIDATOR_CODES`：lint 复用既有 `CODES`，validate / map / realms / place_levels 登记现有规则标签/码、等级元组与说明；新增 `render_codes_markdown()` 生成 `references/error-codes.md` 的 `<!-- BEGIN error-codes -->` 块。`tests/test_diagnostics.py` 新增 `ValidatorCodesTest`，用 AST 收集各域 `report.err/warn/info` 的第一参数（含共享 `evidence.py` 的 `RULE` 与 `map/spatial.py`），对照注册表的码集合与等级集合，漏登记/过期/等级漂移变红。不改变任何校验器输出。
- **测试断言规范**：`AGENTS.md` 的「先写复现测试」下补充「旧测试不批量重写，只在新改动触及时顺手迁移；端到端 subprocess 只保留关键链路（文档命令、`--json` 单 JSON、流程门禁），其余用纯函数 + 契约断言」。
- **发布前检查与升级文档**：新增 `scripts/release_check.py`（仓库维护，加入 `sync_skills.NEVER_VENDOR`）：串联 `sync_version.py --check`、`sync_skills.py --check`，再在临时目录调用 `pack_skill.py` 生成 zip，用 `inspect_zip()` 核对 zip 内 `SKILL.md` 版本与 `VERSION` 一致、目录不超过两级、不含 `.zip`/`__pycache__`/`.pyc`、包含关键入口与生成的 reference 文档；`.github/workflows/contract.yml` 的 validate job 新增 `Release preflight` 步骤；`docs/ARCHITECTURE.md` 入口表与单点真相表登记 `release_check.py`、CLI 契约与错误码表来源；新增 `tests/test_release_check.py` 验证仓库通过检查且 `inspect_zip()` 能识别版本/层级/缺失/编译产物问题。`README.md`、`README_EN.md` 安装节新增「升级与清理旧安装」说明。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| CLI 契约文档落点 | 新建 `references/cli-contract.md`，`SKILL.md` 加指引 | 用户拍板；参数表独立成文，不挤占 `schema.md` | 追加进 `schema.md` 末尾 / 只写进仓库 `WORKFLOW.md` |
| 错误码收口范围 | 只登记现有码/规则标签并生成码表，不改输出 | 用户拍板；保持输出兼容，后续再统一英文码 | 本次统一英文机器码（改输出与大量测试）/ 只加门禁不生成文档 |
| #58 测试迁移范围 | 只固化规范，旧测试不动 | 用户拍板；控制回归面，新增/改动测试守约 | 批量改写旧测试 / 额外迁移一批代表用例 |
| #43 发布前检查范围 | 加仓库侧发布前检查并接 CI，README 补升级清理说明 | 用户拍板；仓库能查版本/副本/打包产物，用户机器旧安装只写文档不自动删 | 只写文档 / 只加脚本 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/cli_contract.py`（新增）、`scripts/novel_atlas/diagnostics.py`、`scripts/release_check.py`（新增）、`scripts/sync_skills.py`（NEVER_VENDOR）、`skills/novel-atlas/references/cli-contract.md` / `error-codes.md`（新增生成文档）、`skills/novel-atlas/SKILL.md`、`README.md`、`README_EN.md`、`docs/ARCHITECTURE.md`、`AGENTS.md`、`.github/workflows/contract.yml`、`tests/test_contract_docs.py`、`tests/test_diagnostics.py`、`tests/test_release_check.py`（新增）、skill 副本。
- 保持不变：所有现有 CLI 输出、退出码、JSON 形状、错误文案与规则标签；旧测试断言。
- 主要风险：CLI 文档生成依赖 `load_parser()` 导入各入口，若某入口 import 期有副作用会让测试暴露 → 已由全量回归覆盖；错误码 AST 门禁若遇到非字面量码会漏扫 → 现有校验域调用点均为字面量（共享 `evidence.RULE` 已显式映射），新增非字面量需同步门禁。
- 回滚：按模块回退；新增生成文档与 `release_check.py` 可独立删除，不影响运行时代码。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_contract_docs tests.test_diagnostics tests.test_release_check tests.test_architecture_doc tests.test_parser_reflection tests.test_skill_vendor -q` | 生成块一致、码表覆盖全部发射码与等级、发布前检查通过 | 通过：58 项全过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：702 项全过 |
| 发布前检查 | `python scripts/release_check.py` | 版本 4.13.0、skill 副本、临时打包产物均通过 | 通过 |
| 版本与副本 | `python scripts/sync_version.py --check`、`python scripts/sync_skills.py --check` | 版本 4.13.0 一致、skill 副本一致 | 通过（指纹 `9c950a9a5f85`） |
| 重装验证 | `tests/test_pack_skill.py` / `tests/test_release_check.py` 解包临时 zip 跑 validate | 命令可用、产出正常 | 通过 |

## 7. 决策记录

- 2026-12-16：用户选「新建 `references/cli-contract.md`」，由 `build_parser()` 生成全部可见脚本参数表并在 `SKILL.md` 加指引。
- 2026-12-16：用户选「只登记现有码并生成码表」，不改变 validate / map / realms / place_levels 的输出与码名。
- 2026-12-16：用户选「只固化规范，旧测试不动」，新增/改动测试优先纯函数 + 错误码/行为断言。
- 2026-12-16：用户选「加发布检查 + README 升级清理说明」，仓库侧脚本与 CI 校验版本/副本/打包产物，旧安装清理只写文档。
- 2026-12-16：版本升到 4.13.0 并写入 `CHANGELOG.md`。
