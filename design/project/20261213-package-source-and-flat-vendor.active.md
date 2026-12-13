# 仓库恢复真实包为唯一可编辑源，skill 扁平副本改为生成产物

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | project |
| 需求来源 | 用户「先做 1」：消灭包与扁平副本的两份真相 |

## 1. 原始诉求

当前仓库与 skill 都用扁平结构：`scripts/na_*.py` 是实际源码，`skills/novel-atlas/scripts/` 里再存一份同步副本。两份都可编辑，AI 只看得到局部上下文，改错副本或漏同步的风险长期存在；`scripts/_bootstrap.py` 的注释还写着「仓库里 novel_atlas 是普通的包目录」，与事实相反。

目标：仓库只保留一套可编辑源——真实包 `scripts/novel_atlas/`；skill 内的 `scripts/na_*.py`、`_bootstrap.py` 全部由 `sync_skills.py` 生成，文件头标注「生成，勿手改」，`--check` 按生成内容比对。入口脚本、CLI 名称、skill 安装后的行为不变。

## 2. 目标与边界

**目标**

- 仓库内 `scripts/na_*.py` 全部迁入 `scripts/novel_atlas/`，按 `na_pkg_*` / `na_merge_*` / `na_export_*` 还原包与子包。
- `sync_skills.py` 负责把包扁平化成 skill 需要的 `na_*.py`，并生成只在 skill 内使用的 `_bootstrap.py`。
- `sync_skills.py --check` 能发现生成副本被手改；仓库里不再有第二份可编辑实现。
- 入口脚本与测试的导入方式保持不变，CLI 行为与错误码不变。

**非目标**

- 不改任何业务逻辑、函数签名、错误码或数据格式。
- 不改动历史文档（CHANGELOG、已归档方案）里的旧路径引用。
- 不调整 skill 的两级目录限制，也不把真实包塞进 skill。
- 不顺手拆 `lint_batch.py` / `realms.py` 等大文件。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 仓库只有扁平模块 | `scripts/na_*.py` 共 30 个；`scripts/novel_atlas/` 不存在 | 包目录是导入期伪造的 |
| 导入靠 MetaPathFinder | `scripts/_bootstrap.py:23-54`；入口脚本与 52 个测试里大量 `import _bootstrap` | 真实包恢复后 bootstrap 可自然退回 no-op |
| 扁平文件已按包语义写相对导入 | `na_merge_pipeline.py:17-30` 用 `..batches` / `.chapters`；`na_export_common.py:8` 用 `..foreshadow_rules` | 迁入真实包后无需改 import |
| sync 目前只做原样复制 | `sync_skills.py:146-152` 把 `scripts/*.py` 逐文件复制 | 需要改为「入口脚本复制 + 包文件生成」 |
| SKILL.md 已声明 na_* 是内部模块 | `skills/novel-atlas/SKILL.md:138` | 生成副本仍叫 na_*，文档口径不用改 |
| 路径映射可机械推导 | `_bootstrap.py:5-8`、`:30-38` | `na_pkg_root`→`novel_atlas/__init__.py`；`na_merge_x`→`novel_atlas/merge/x.py`；`na_export_x`→`novel_atlas/export/x.py`；其余→`novel_atlas/x.py` |

## 4. 方案

1. 用 `git mv` 把 30 个 `na_*.py` 迁到 `scripts/novel_atlas/` 对应路径；`na_pkg_*.py` 改为各级 `__init__.py`。
2. `scripts/_bootstrap.py` 保留为兼容 shim：仓库里没有 `na_pkg_root.py` 时直接返回；skill 生成副本仍安装 Finder。更新模块注释，说明两种形态。
3. `sync_skills.py`：
   - 所有 `.py` 都由 `generated()` 渲染：入口脚本、`_bootstrap.py`、扁平模块统一加来源头，有 shebang 时保留在第一行；
   - `flatten_package()` 按固定映射生成 `na_*.py` 内容；
   - `plan()` 不再逐字节复制脚本，只保留非脚本资产；
   - `--check` 统一按生成内容比对，手改任何一个副本都会失败；
   - 生成内容保留原文件行尾与编码，避免无意义 diff。
4. 更新引用旧路径的当前文档与测试（仅限仍然有效的文档与断言）；历史 CHANGELOG/方案不改。
5. 验证：全量 pytest；`sync_skills.py --check`；解压 zip 后按新用户视角跑一个入口；真实书 `lint_batch --all` 对比错误集合。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 包位置 | `scripts/novel_atlas/` | 入口脚本运行时 `sys.path[0]` 就是 scripts/，无需改启动方式 | 仓库根包：直接 `python scripts/x.py` 找不到 |
| `_bootstrap.py` | 仓库保留 no-op shim | 56 个入口与 52 个测试的 `import _bootstrap` 不用动，风险最小 | 全删：要改所有入口与测试，纯机械噪声 |
| 生成文件标记 | Python 注释头，覆盖全部 `.py` | 让 AI/人一眼知道不能改；避免「入口脚本没头所以能改」的误判 | 只标扁平模块：入口副本仍可能被误改 |
| 历史路径引用 | 不改 | CHANGELOG 是历史记录，改写会失真 | 全量替换：制造大 diff 且无收益 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/**`（新增）、`scripts/_bootstrap.py`、`scripts/sync_skills.py`、`tests/*` 中引用旧路径的断言、`skills/novel-atlas/scripts/**`（全部重新生成）。
- 风险一：扁平生成映射漏文件 → `--check` 的「缺/余」会暴露；先跑 `--list` 对数量。
- 风险二：相对导入在真实包下语义变化 → 用全量 pytest 与真实书回归兜底。
- 风险三：skill 内仍残留旧 `na_*` → 同步时加 `--prune`。
- 回滚：整体 revert 本次提交；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 导入契约 | `pytest tests/test_skill_vendor.py tests/test_cli_contract.py -q` | 真实包与 skill 副本导入一致；所有生成脚本带来源头 | 20 passed |
| 全量回归 | `.venv/Scripts/python -m pytest -q` | 全绿 | 587 passed，583 subtests passed |
| 同步契约 | `sync_skills.py --check`，再手改入口脚本副本验证能报 | 零漂移；手改即失败 | 手改 `lint_batch.py` 后 `缺 0 · 旧 1`、退出码 1；恢复后零漂移（指纹 `6854f419cb7d`） |
| 打包安装 | `pack_skill.py` 后解压，按 SKILL.md 跑 `lint_batch` 与真实书 | 与仓库行为一致 | 包 97 文件 2.00 MB；仓库与 skill 跑《凡人修仙传》均为 80 批 0 error / 306 warning / 19 跨批 warning |

## 7. 决策记录

- 2026-12-13：创建 WIP。结构、映射与兼容方式已从 `_bootstrap.py` 与 `sync_skills.py` 推导。
- 2026-12-13：用户确认两项：仓库保留 `_bootstrap.py` 作为 no-op shim；旧扁平文件立即删除，不留兼容转发。
- 2026-12-13：实现中修正一处隐藏假设：`novel_atlas/schema.py` 原按「自身目录即 CLI 目录」找入口脚本，迁入包后改为按目录名判断，兼容仓库与 skill 两种形态。
- 2026-12-13：验证完成，方案转 ACTIVE。纯结构调整，无用户可感知行为变化，按「不改变业务行为的小型重构」不升版本、不写 CHANGELOG。
- 2026-12-13：用户指出「只有 na_ 有生成头」不一致；确认 `na_` 前缀语义（内部模块）保持不变，改为所有 skill 内 `.py` 统一渲染并加来源头，shebang 保留第一行，新增 `test_generated_scripts_are_marked` 兜底。
