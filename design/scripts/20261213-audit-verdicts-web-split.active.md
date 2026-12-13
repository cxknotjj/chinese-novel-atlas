# audit 的疑点复核与联网线索拆进 novel_atlas/review，入口只做子命令分发

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #73 |

## 1. 原始诉求

> 同文件既有 verdict 的 stats/list/show/mark，又有 web 问题生成、线索校验与报告，是两个产品。建议拆 `review/verdicts.py`、`review/web.py`，入口只做子命令分发。

## 2. 目标与边界

**目标**

- `review/verdicts.py`：`VERDICT_FILE`、`load_report` / `load_verdicts` / `save_verdicts`、`evidence_text`、`cmd_stats` / `cmd_list` / `cmd_show` / `cmd_mark`。
- `review/web.py`：`WEB_*` 常量与 `WEB_LEADS_SCHEMA`、`build_web_questions`、`validate_web_leads`、`cmd_web_plan`、`cmd_web_report`。
- 入口只留 argparse 与 `main()` 分派；仍再导出 `build_web_questions` / `validate_web_leads`（`tests/test_audit_web.py` 按文件路径加载入口后直接调它们）。

**非目标**

- 不改任何结论文件格式、线索校验规则、输出文案、退出码。
- 不改 `--book` 子命令顺序敏感的问题（bug #44）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 单文件两个产品 | `audit.py` 576 行：verdict 控制台 388–488、web 71–387、CLI 489–576 | 边界清晰 |
| 测试按文件路径加载入口 | `tests/test_audit_web.py` 用 `importlib` 载 `skills/.../audit.py` 并调 `build_web_questions` / `validate_web_leads` | 入口必须再导出这两个 |
| `_now()` 只在 web 用 | `grep` 显示仅 211、349 两处 | 可随 web 一起搬 |
| `evidence_text` 被控制台用 | `:435` | 随 verdicts 搬 |

## 4. 方案

按上表切分；`review/__init__.py` 汇总再导出，入口从包导入。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 状态读写（`load_report` / `load_verdicts`）放哪 | verdicts.py | 它们服务于复核控制台，web 不需要 | 单开 `state.py`：只有一个使用者 |
| 入口再导出范围 | `build_web_questions` + `validate_web_leads` | 测试按路径载入口 | 改测试导入方式：属 #64 |
| `_now` 归属 | web.py | 只被 web 报告用 | 放共用模块：为两个调用点单开文件 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/audit.py`（576 → 130 行）、新增 `scripts/novel_atlas/review/`、skill 副本。
- 保持不变：结论/线索文件内容、校验判定、终端与 `--json` 输出、退出码。
- 主要风险：`Counter` / `datetime` 这类只在某段用到的导入漏搬 → 用真实书 `stats` 与 `web-plan` 实跑兜住。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：24 passed |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书 | 同左 | `review/` 文案除生成时间外一致 | 通过：`web-questions.md` 仅「生成时间」一行不同，`stats` 与改动前一致 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 ce61b02b0ec8；重装包 `stats` 正常 |

## 7. 决策记录

- 2026-12-13：用户按 70 → 71 → 74 → 72 → 76 → 73 → 75 排序修复；本条采用 bug #73 建议的拆分。
- 2026-12-13：首轮漏 `Counter`，`stats` 直接 `NameError`；真实书冒烟才发现，补导入后重跑。
