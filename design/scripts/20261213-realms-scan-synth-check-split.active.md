# realms 的扫描/合成/校验/报告拆进 novel_atlas/realms，入口只留 CLI

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #72 |

## 1. 原始诉求

> `build_scan`、`synthesize`、`check` 与 CLI 共 1557 行；函数已较细，但模块边界仍是四件事。建议拆 `realms/scan.py`、`realms/synth.py`、`realms/check.py`，入口只留 CLI；文本工具与章节读取走公共层。

## 2. 目标与边界

**目标**

- `realms/frames.py`：元词汇、单位量词、各句式正则、定义句拆解（`enum_items` 等）。
- `realms/scan.py`：`load_chapters`、`new_stat/bump/add_edge`、`harvest_a/b`、数词族、`build_scan` 及家族构建。
- `realms/synth.py`：`realm_id`、`index_overrides`、`pending_adds`、`synthesize`。
- `realms/check.py`：`chapters_text`、`check`。
- `realms/io.py`：`read_scan` / `read_overrides` / `write_synthesized`；`realms/report.py`：`report` / `review`。
- 入口只留 argparse 与 `main()` 分派，仍再导出测试与 `migrate_realms.py` 用到的符号。

**非目标**

- 不改任何扫描/合成/校验逻辑、退出码、输出文案、JSON 结构。
- 不再造文本工具：`cn2int` / `iter_sentences` 等已在 `novel_atlas/textnum.py`，章节读取已在 `book.read_chapters`，本次只是继续用。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 单文件四件事 | `realms.py` 1430 行：常量 42–113、扫描 115–924、合成 925–1103、校验 1104–1266、CLI 1267–1430 | 边界清晰，可机械搬运 |
| 外部依赖入口符号 | `migrate_realms.py` 用 `R.synthesize` / `R.SCHEMA_VERSION` / 四个文件名常量；测试用 `build_scan` / `build_families` / `load_chapters` / `next_default_name` / `realm_id` | 入口需再导出 |
| 搬运易漏内部名字 | 首轮漏了 `Path`、`NUM/UNIT`、`SCHEMA_VERSION`、`QUOTE_RE`、`load_chapters`、`read_scan` | 用 AST 交叉检查补齐，见 §7 |
| 公共层已就位 | `textnum.py` 与 `book.read_chapters` 被 realms 直接使用 | 本次不需要新建公共模块 |

## 4. 方案

按上表切分，模块依赖单向：`frames → scan → synth → io → report`，`check` 依赖 `frames`/`scan`/`store`，入口只 import 包。
入口保留再导出：`SCHEMA_VERSION`、`OVERRIDES_SCHEMA`、`SCAN_FILE`、`OVERRIDES_FILE`、`REALMS_FILE`、`BACKUP_FILE`、`build_scan`、`build_families`、`load_chapters`、`next_default_name`、`realm_id`、`synthesize`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 常量与句式放哪 | 单独 `frames.py` | 扫描与校验都要用；混进 scan 会让 check 反向依赖扫描实现 | 放 scan.py：check→scan 反向耦合 |
| `io.py` 是否单列 | 是 | 三个文件读写既被 CLI 用，也被 report/测试用 | 放入口：入口又变厚 |
| 再导出范围 | 只导出外部实际用到的 12 个符号 | 保持入口可读，不做 `import *` | 全量转发：入口变成镜像 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/realms.py`（1430 → 132 行）、新增 `scripts/novel_atlas/realms/`、skill 副本、`migrate_realms.py`（不改代码，只依赖再导出）。
- 保持不变：扫描/合成/校验判定、`realms.scan.json` 与 `realms.json` 内容、CLI 退出码与文案。
- 主要风险：搬运漏名字 → 用真实书 `write` 与 HEAD 产物对比；AST 交叉检查补齐跨模块引用。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：61 passed + 15 subtests |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书对比 | 同左 | 除 `meta.book` 路径外一致 | 通过：逐字段对比仅 `meta.book`（两个临时目录）不同 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 288b394795ba；重装包 `review` 正常 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → 74 → 72 → … 排序修复；本条采用 bug #72 建议的拆分。
- 2026-12-13：首轮搬运漏 `Path` / `NUM` / `UNIT` / `SCHEMA_VERSION` / `QUOTE_RE` / `load_chapters` / `read_scan`，被测试逐个打回；随后写了一次 AST 交叉检查（模块顶层名 vs 各模块 Load 名）确认无遗漏，才继续。
