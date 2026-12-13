# 版本号收敛为单一源并生成其余标记

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | project |
| 需求来源 | 用户批准上一条建议：「可以按你说的做，不做更进一步的做法」 |

## 1. 原始诉求

用户指出：版本号散落在 README、SKILL.md、plugin.json、marketplace.json 和 CHANGELOG 中，一次发布要手动对齐 6 处；随后确认按「一个 `VERSION` 源 + 生成/校验脚本」的最小方案执行，不把 README badge 和 `.claude-plugin` 元数据改成发布时生成、不进 Git 的更激进做法。

做成标准：

- 版本号只有一个可编辑源。
- 其余版本标记由脚本写入，并能用 `--check` 在 CI 中拦住漂移。
- `CHANGELOG.md` 的历史版本不被脚本改写；最新一节仍由人写，但必须与版本源一致。
- 不改变现有安装包结构、不改变 `sync_skills.py` 的生成物范围（除新增脚本不进包）。

## 2. 目标与边界

**目标**

- 根目录新增 `VERSION`，内容为当前版本号（初始 `4.11.0`）。
- 新增 `scripts/sync_version.py`：`--write` 把 `VERSION` 写入各标记；`--check` 校验全部一致，不一致时退出 1。
- 同步范围：`skills/novel-atlas/SKILL.md`、`README.md`、`README_EN.md`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json` 的两处版本。
- `CHANGELOG.md` 仅由 `--check` 校验最新 `## x.y.z`；`--write` 不碰历史。
- 测试与 CI 接到同一个校验上；新增脚本不进入 skill 包。

**非目标**

- 不把 README badge 或 `.claude-plugin` 元数据改为发布时生成、不提交。
- 不改变 `skills/novel-atlas` 的 vendoring 结构。
- 不重写历史 CHANGELOG，不改变版本号语义。
- 不在本次发布新版本；`VERSION` 先记录当前 `4.11.0`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 仓库没有统一版本源 | 根目录没有 `pyproject.toml`、`VERSION`；版本只存在于各消费文件 | 新增一个中性的 `VERSION` 最轻，不引入 Python 打包元数据 |
| 版本标记分布在 6 个文件 | `README.md:7`、`README_EN.md:7` 的 badge；`skills/novel-atlas/SKILL.md:3`；`.claude-plugin/plugin.json:3`；`.claude-plugin/marketplace.json:8` 与 `:15`；`CHANGELOG.md:5` | 一次发布手动改 6 处，容易漏 |
| 现有测试已经拦不一致，但只是互相比对 | `tests/test_skill_vendor.py::test_version_markers_align` 读取 `SKILL.md`、plugin、marketplace、CHANGELOG，要求集合只有一个值 | 可以改成围绕 `VERSION` 校验，成本低 |
| CI 没有独立的版本检查步骤 | `.github/workflows/contract.yml` 先跑 `python -m unittest discover`，其中包含上述测试 | 新增 `sync_version.py --check` 后，CI 可以在单元测试前给出更直接的错误 |
| 新增维护脚本会默认被 vendoring | `scripts/sync_skills.py` 的 `NEVER_VENDOR` 只排除 `sync_skills.py`、`pack_skill.py`、`accuracy.py` | 必须把 `sync_version.py` 加入排除，否则会进入 skill 包并误导安装用户 |

事实与推断：`pack_skill.py` 不读取版本号，zip 文件名由发布命令决定；因此 `VERSION` 不需要进 skill 包，也不会影响现有 140 文件包。

## 4. 方案

### 4.1 版本源与脚本

- 新增根目录 `VERSION`，单行、无注释，内容为 `4.11.0`。
- 新增 `scripts/sync_version.py`，只依赖标准库：
  - `read_version(root)`：读取并校验 `^\d+\.\d+\.\d+$`。
  - `targets(root)`：返回所有版本标记的读取/写入函数；每个目标限制在明确的字段/行上，避免误改历史文本。
  - `check(root)`：逐项比较，打印不一致位置，返回布尔值。
  - `write(root)`：先读 `VERSION`，再写目标文件；不写 `CHANGELOG`。
  - CLI：默认 `--check`；`--write` 写标记；`--check` 失败退出 1；`--write` 后仍建议再跑 `--check`。
- 目标写法：
  - `SKILL.md`：只替换 frontmatter 中唯一的 `version:` 行。
  - `README.md` / `README_EN.md`：只替换 shields badge 里 `version-X.Y.Z-A6314A` 的版本段。
  - `plugin.json`：只替换唯一的 `"version"` 字段。
  - `marketplace.json`：只替换两处 `"version"` 字段（metadata 与 plugins[0]），并断言恰好两处。
  - `CHANGELOG.md`：读取第一个 `## ` 标题，提取版本号比对；不写入。

### 4.2 测试与 CI

- 修改 `tests/test_skill_vendor.py::test_version_markers_align`：以 `VERSION` 为基准，校验所有标记和 CHANGELOG 最新标题。
- 新增 `tests/test_version_sync.py`：
  - 在临时目录复制最小目标文件，调用 `write()` 后 `check()` 通过；
  - 故意改坏一个标记，`check()` 返回失败；
  - `write()` 不修改 `CHANGELOG.md` 的历史内容。
- `.github/workflows/contract.yml` 的 `validate` job 在单元测试前增加：
  `python scripts/sync_version.py --check`。
- `scripts/sync_skills.py` 的 `NEVER_VENDOR` 加入 `sync_version.py`；同步后确认包内没有该脚本。

### 4.3 版本与文档

- 本次不升版本；`VERSION` 初始值为 `4.11.0`。
- 在 `AGENTS.md` 的「版本与文档」补一句：版本号以根目录 `VERSION` 为唯一源，发布时改 `VERSION` + `CHANGELOG`，再跑 `sync_version.py --write/--check`。
- 在 `docs/ARCHITECTURE.md` 的「入口 → 模块 → 产物」和「单点真相」补 `sync_version.py` 与 `VERSION`，避免维护脚本成为导航里的漏项。
- 不新增发布脚本，不改变 `pack_skill.py` 的 CLI。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 版本源放哪 | 根目录 `VERSION` | 仓库没有 `pyproject.toml`；中立于 Python/Claude 插件，解析简单 | 把 `SKILL.md` 或 `plugin.json` 当源；引入打包元数据 |
| 生成方式 | 显式 `sync_version.py --write`，不是 import 时自动写 | 发布步骤可控，CI 可 `--check`；避免测试或 IDE 自动改文件 | 每次运行测试自动改写；用 git hook 强制 |
| CHANGELOG 是否生成 | 只校验，不改写 | 历史版本必须保留；发布说明需要人写 | 自动重写历史；把 CHANGELOG 变成模板 |
| 生成物是否移出 Git | 保留现有提交方式 | 用户明确说不做更进一步的做法；改动最小 | 发布时生成 README/plugin 元数据 |

## 5. 影响范围、风险与回滚

- 影响：`VERSION`、`scripts/sync_version.py`、`scripts/sync_skills.py`（仅排除新脚本）、`tests/test_skill_vendor.py`、`tests/test_version_sync.py`、`.github/workflows/contract.yml`、`AGENTS.md`、`docs/ARCHITECTURE.md`；版本标记文件在 `--write` 时可能被重写但值不变（初始 `4.11.0`）。
- 保持不变：skill 包 140 文件结构、`pack_skill.py`、`sync_skills.py` 的生成逻辑、CHANGELOG 历史、`SKILL.md` 其余内容。
- 主要风险：
  - 正则误伤其他版本字符串：每个目标限制到 badge / frontmatter / JSON 字段，并断言替换次数。
  - `--write` 改写 JSON 格式：使用字段级替换或 JSON 解析后校验；测试锁住目标字段和其余结构。
  - 忘记更新 CHANGELOG：`--check` 会失败，CI 在合并前拦住。
  - 新脚本进入 skill 包：`NEVER_VENDOR` + 包内不存在断言。
- 回滚：删除 `VERSION` 与 `sync_version.py`、还原测试/CI/AGENTS 和版本标记即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | `python -m pytest -q tests/test_version_sync.py tests/test_skill_vendor.py tests/test_architecture_doc.py` | 写入/校验/故意破坏/CHANGELOG 不变、VERSION 格式、包内不含维护脚本、架构导航登记都通过 | 通过：`24 passed in 4.78s` |
| 全量（WIP 期间） | `python -m pytest -q --ignore=tests/test_design_docs.py` | 除设计门禁外的全仓测试通过；WIP 门禁要等方案转 ACTIVE 后再跑 | 通过：`643 passed, 602 subtests passed in 66.48s` |
| 全量（ACTIVE 后） | `python -m pytest -q` | 包含设计门禁的全量测试通过 | 通过：`668 passed, 602 subtests passed in 67.99s` |
| CI 等价 | `python -m unittest discover -s tests -q` | 与 `.github/workflows/contract.yml` 相同的发现方式通过 | 通过：`Ran 654 tests ... OK` |
| 同步与打包 | `python scripts/sync_skills.py --check`、`python scripts/pack_skill.py --out ...`、干净解压 | 源码一致；包仍 140 文件且不含 `sync_version.py` | 通过：`sync_skills --check` 缺 0 / 旧 0 / 余 0；包 140 文件；解压后 `sync_version.py=False`，`atlas_map.py info` 退出 0 |
| CI 契约 | 本地执行 `python scripts/sync_version.py --check` | 6 个标记与 CHANGELOG 最新标题一致，退出 0 | 通过：`OK 版本标记与 VERSION 一致（4.11.0）`，退出 0 |

## 7. 决策记录

- 2026-12-13：用户批准最小方案：一个 `VERSION` 源 + `sync_version.py` 的 `--write/--check`；明确不做「发布时生成、不提交」的更激进做法。
- 2026-12-13：版本源选根目录 `VERSION`，因为仓库无 `pyproject.toml`，且不绑定 Python 或 Claude 插件格式。
- 2026-12-13：CHANGELOG 只校验最新标题，不由脚本改写历史；本次不升版本，初始记录 4.11.0。
- 2026-12-13：按建议执行，未经用户逐项确认实现细节；如果实现中发现需要改变接口，先回写本方案。

