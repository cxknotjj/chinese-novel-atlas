# 第三阶段：CI 门禁与 bug.md 台账门禁

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | project |
| 需求来源 | 用户：「然后是阶段三。」；第二阶段方案「第三阶段」 |

## 1. 原始诉求

第三阶段的初始计划：

- CI 除现有 `unittest`、`sync_version --check`、`sync_skills --check`、样例 `validate/build` 外，增加文档生成块一致性、CSS 重复选择器/规则顺序检查、原子写失败路径回归。
- `bug.md` 保持「修完即移除」，PR 检查它不与代码漂移。
- 每次只做一个模块，每完成一项就 commit。

## 2. 目标与边界

**目标**

- 把契约门禁（文档生成块、错误码表、架构导航、发布检查、bug.md 台账、原子写失败路径）在 CI 中显式成组运行，失败定位直观。
- 为 `bug.md` 增加自动门禁：表格格式、序号唯一、禁止残留「已修」行、涉及文件存在。
- 为原子写助手补失败路径单元测试（旧文件保留、临时文件清理、目录替换失败回滚）。

**非目标**

- 不执行 #78 的 CSS 覆盖层清理，也不加 CSS 重复选择器门禁（用户：「这个暂时不管」）。
- 不修改 `scripts/build.py` 的写入方式（用户：「这个也没必要」）；构建失败保留旧产物不在本次范围。
- 不改渲染视觉、交互与数据契约；不自动提交 git（用户未要求）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 契约门禁已被测试覆盖但 CI 无独立步骤 | `tests/test_contract_docs.py`、`tests/test_diagnostics.py`、`tests/test_architecture_doc.py`、`tests/test_release_check.py` 已存在；CI validate job 只有 `unittest discover` | 门禁被总测试淹没，红灯定位不直观 |
| CSS 防回退门禁 | 用户明确「暂时不管」；#78 未清理 | 不加 CSS 门禁，保持现状 |
| build 直接写产物 | `scripts/build.py:189-190` 直接 `open(out_file, "w")`；用户明确「这个也没必要」 | 不改 build 原子写 |
| 原子写助手缺失败路径单测 | `tests/test_chunk_dropped.py` 已覆盖零章节重跑保留旧产物与正常重跑替换；`store.atomic_write_text` / `replace_dir` 无单独失败路径单测 | 补助手单测锁回滚/清理行为 |
| bug.md 无门禁 | `bug.md` 手工维护；此前已移除 #11/#43/#47/#58/#59/#76/#77 | 需自动检查格式、已修残留与涉及文件路径 |

事实与推断：读码、现有测试与用户答复确认。

## 4. 方案

- **CI 显式门禁步骤**：`.github/workflows/contract.yml` 的 validate job 在 `Release preflight` 后新增 `Contract gates (docs, diagnostics, ledger, atomic writes)` 步骤，单列运行：
  `python -m unittest tests.test_contract_docs tests.test_diagnostics tests.test_architecture_doc tests.test_docs_commands tests.test_release_check tests.test_bug_ledger tests.test_atomic_write tests.test_chunk_dropped -v`
- **bug.md 台账门禁**：新增 `tests/test_bug_ledger.py`：
  - 解析表格前两行，表头必须等于 8 列约定（序号 / 问题标题 / 问题严重程度 / 关联问题 / 需要人工决断 / 决断结果 / 详情 / 涉及的文件）；
  - 每行列数正确、序号为数字且唯一、问题标题/详情/涉及的文件非空；
  - 「决断结果」不得以「已修」开头（已修项应移除）；
  - 「涉及的文件」列中反引号路径必须存在（支持 `*` 通配）。
- **原子写助手单测**：新增 `tests/test_atomic_write.py`：
  - `atomic_write_text` 成功替换旧文件且无临时残留；`os.replace` 抛错时旧文件内容保留、临时文件清理；
  - `replace_dir` 成功替换目标目录并删掉备份；第二次 rename 失败时回滚旧目录、不残留 `.chapters.old.*`。
- **文档**：`AGENTS.md` 已含测试断言规范，无需再改；不升版本（仅测试/CI 门禁，无用户可感知产物变化）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| CSS 防回退门禁 | 暂不做（用户：「这个暂时不管」） | 用户拍板；#78 未清理前不做棘轮基线 | 棘轮基线 / 只读报告 / 零重复硬门禁 |
| build 原子写范围 | 不改 build（用户：「这个也没必要」） | 用户拍板；当前不改构建写入 | 改 index.html + link 外链原子写 |
| bug.md 门禁程度 | 格式 + 禁止残留已修 + 涉及文件存在 | 用户拍板；覆盖台账漂移的主要风险 | 只查格式与 ID 唯一 / 不加自动门禁 |
| CI 门禁呈现方式 | 新增测试文件 + CI 显式 `Contract gates` 步骤 | 用户拍板；失败时一眼看出是哪类门禁 | 只靠 `unittest discover` / 独立 `check_gates.py` |

## 5. 影响范围、风险与回滚

- 影响：`tests/test_bug_ledger.py`（新增）、`tests/test_atomic_write.py`（新增）、`.github/workflows/contract.yml`（新增 `Contract gates` 步骤）。
- 保持不变：`scripts/build.py` 与 `template/viewer.css`（按用户决定不动）、运行时代码、CLI 输出、数据契约、skill 副本。
- 主要风险：bug.md 表格格式调整会导致门禁报错 → 门禁文案直接指出行号与列；无运行时风险。
- 回滚：删除两个测试文件并移除 CI 步骤即可，不影响产品代码。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新增门禁单测 | `python -m unittest tests.test_bug_ledger tests.test_atomic_write -v` | 8 项通过 | 通过：8 项全过 |
| CI 门禁子集 | `python -m unittest tests.test_contract_docs tests.test_diagnostics tests.test_architecture_doc tests.test_docs_commands tests.test_release_check tests.test_bug_ledger tests.test_atomic_write tests.test_chunk_dropped -q` | 53 项通过 | 通过：53 项全过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：710 项全过 |
| 发布前检查 | `python scripts/release_check.py` | 通过（4.13.0） | 通过 |
| 设计与版本门禁 | `tests.test_design_docs`、`sync_version.py --check`、`sync_skills.py --check` | 通过 | 通过 |

## 7. 决策记录

- 2026-12-16：用户选「这个暂时不管」：第三阶段不加 CSS 重复选择器/规则顺序门禁，也不执行 #78 清理。
- 2026-12-16：用户选「这个也没必要」：第三阶段不改 `build.py` 原子写，只补现有原子写助手的失败路径单测。
- 2026-12-16：用户选「格式 + 禁止残留已修 + 涉及文件存在」作为 bug.md 台账门禁。
- 2026-12-16：用户选「新增测试文件 + CI 显式门禁步骤」，在 `.github/workflows/contract.yml` 增加 `Contract gates` 步骤。
- 2026-12-16：仅测试与 CI 变更，不升版本、不写 CHANGELOG。
