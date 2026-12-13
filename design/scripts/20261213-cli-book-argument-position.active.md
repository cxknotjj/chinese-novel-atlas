# 统一 `--book` 的挂载层：写在子命令前后都能用

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #57（CLI 骨架不统一）、#44（`--book` 顺序敏感） |

## 1. 原始诉求

> bug 57：入口脚本各自拼 argparse，`--book` 有的在顶层、有的只挂在子命令（bug 44 即因此被误用）。建议抽共享 `cli.py` 提供 `add_book` / `add_json` / `add_common` 与统一退出码。
>
> bug 44：`atlas_map.py --project-root X --book "output/书" audit` 报 `argument command: invalid choice`，报错里没有「`--book` 属于子命令」的线索。

复核后发现 57 的前提需要收窄：共享函数不必新抽，`novel_atlas/book.py` 已有 `add_book` / `add_json` / `emit_json` / `book_of`，`add_json` 已经用 `SUPPRESS` 解决了「主 parser 与子 parser 同时定义同一参数」的覆盖问题。所以本次不是新建骨架，而是把剩下两处没走统一函数的地方补齐。

## 2. 目标与边界

**目标**

- **所有带子命令的入口**（`atlas_map` / `audit` / `realms` / `place_levels` / `slices` / `failures` / `mentions`）的 `--book` 写在子命令前或后都能用（44 消失）。
- `migrate_realms.py` 走统一的 `add_book()`，不再自己拼 `add_argument`。
- 缺 `--book` 时给出可读提示并按用法错误退出（码 2）。
- 新增回归测试，锁住两种写法与 `info` 不看书的现状。

**非目标**

- 不引入退出码常量（现状 0/1 基本一致，唯一 `return 2` 属合理用法；为此改 25 个入口收益低）。退出码约定只写进 `docs/ARCHITECTURE.md`。
- 不改任何子命令的语义、参数名、输出、退出码含义。
- 不动其余入口的 `--book`（它们已是 `add_book(ap)` 顶层挂载）。
- 不新建 `cli.py`：`book.py` 就是现有归属，搬迁会牵动所有 import。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `--book` 已有统一函数 | `scripts/novel_atlas/book.py:45-48` 的 `add_book(ap, help_text, required)` | 57 的「抽共享 CLI」已部分完成 |
| `--json` 已解决双挂载覆盖 | `book.py:286-298` 的 `add_json`：主 parser 正常默认、子 parser 用 `argparse.SUPPRESS` | 同一模式可直接套到 `--book` |
| 多数入口已正确 | audit / realms / place_levels / slices / failures / mentions 均为 `add_book(ap)` 在顶层 | 不需逐个改 |
| `atlas_map.py` 只挂子命令 | `scripts/atlas_map.py:166/171/179/184` 四次 `add_book(p_xxx)`，顶层无 | **44 的根因** |
| 其余 6 个有子命令的入口只挂顶层 | 实测 `audit.py stats --book X`、`realms.py check --book X`、`place_levels.py check --book X`、`slices.py list --book X`、`failures.py stats --book X` 全部报 `the following arguments are required: --book` | 反方向同样不成立：「前后都行」需要双向挂载，不只修 `atlas_map` |
| `info` 子命令不需要书 | `cmd_info` 不读 `args.book`；`sub` 为 `required=True` | 顶层不能设 `required=True` |
| `migrate_realms.py` 自拼参数 | `scripts/migrate_realms.py:157` `ap.add_argument("--book", required=True, help="书目录")` | 未走统一函数，help 文本也与其它入口不一致 |
| 退出码 | 仅 `scripts/sync_skills.py:341` 有 `return 2`，其余 0/1 | 基本一致，本次不改 |

事实与推断：`atlas_map.py` 四个需要书的子命令都通过 `book_of(args.book)` 取目录（`cmd_audit` / `cmd_levels` / `cmd_build` / `cmd_seed`），所以只要 `args.book` 在顶层被赋值，子命令无需改动取用逻辑（推断，编码后由测试证实）。

## 4. 方案

1. `book.py` 的 `add_book` 增加 `hidden: bool = False`：`hidden=True` 时 `default=argparse.SUPPRESS`，与 `add_json` 完全对称。
2. `atlas_map.py`：
   - 顶层 `add_book(ap, required=False)`；
   - 四个需要书的子命令改为 `add_book(p_x, required=False, hidden=True)`，并在 `set_defaults` 里标 `needs_book=True`；
   - `main` 中：`needs_book` 为真且 `args.book` 为空时 `ap.error("--book 需要书目录，例如 --book output/某书")`（退出码 2）。
3. 其余 6 个入口给每个子命令补 `add_book(_p, hidden=True)`：`audit` / `realms` / `place_levels` / `mentions` 在已有的 `for _p in sub.choices.values()` 循环里加一行；`slices` / `failures` 逐个 `p_x` 加。顶层仍保持 `required=True`，所以「只给子命令名、不给 `--book`」照旧报缺参。
4. `migrate_realms.py`：`add_book(ap, "书目录（含旧版 realms.json）")`。
5. 新增 `tests/test_cli_book_position.py`：两种顺序等价、`info` 不要书、缺书退出码 2。
6. 文档：`docs/ARCHITECTURE.md` §3 的「`--book` 目前不统一」改为统一后的说明，并补退出码约定；`skills/novel-atlas/SKILL.md` 与 `references/map.md` 删除顺序提醒（若存在）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 双挂载方式 | 顶层正常定义 + 子命令 `SUPPRESS` | 与既有 `add_json` 同一模式，已验证可行；两种写法都落到同一 `args.book` | 子命令 `required=True`（会让 `--book X audit` 仍报缺参） |
| 顶层 `required` | `False` | `info` 子命令不看数据 | `True`（`info` 被迫要求无关参数） |
| 缺书报错 | `ap.error()` | 打印 usage、退出码 2，与 argparse 原生缺参行为一致 | `SystemExit`（码 1，与「用法错误」语义不符） |
| 退出码常量 | 不做 | 现状 0/1 一致；改 25 个入口回归面大 | 引入 `EXIT_*` 常量并全量替换 |
| 共享模块位置 | 继续放 `book.py` | 现有 import 已指向它，搬迁无收益 | 新建 `cli.py` 再改全部 import |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/book.py`（`add_book` 加 `hidden`）、`scripts/novel_atlas/schema.py`（按 `needs_book` 补 required）、`scripts/atlas_map.py`、`scripts/migrate_realms.py`、`scripts/{audit,realms,place_levels,slices,failures,mentions}.py`、`tests/test_cli_book_position.py`（新增）、`docs/ARCHITECTURE.md`、`skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/map.md`、skill 副本（`sync_skills.py` 生成）。
- 保持不变：所有子命令名与语义、`--json` 行为、其余入口的参数与退出码、数据产物。
- 主要风险：`SUPPRESS` 与顶层 `required=False` 组合下，若 `main` 的检查遗漏某个需要书的子命令，会以 `args.book is None` 进到 `book_of()` 抛 `TypeError`。缓解：用 `set_defaults(needs_book=True)` 显式标注，并在测试里逐个跑四个子命令的缺参分支。
- 回滚：三个代码文件与一个测试文件独立可回滚，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `pytest tests/test_cli_book_position.py -q` | 两种顺序等价；`info` 无 book 可用；缺书退出码 2 且有 `--book` 提示 | 通过：8 passed + 22 subtests，覆盖 7 个有子命令的入口与 4 个 `atlas_map` 子命令 |
| 反射回归 | `pytest tests/test_parser_reflection.py -q` | 每个 tool 的 `book` 仍在 `required` | 通过：12 passed + 408 subtests（初版失败，见 §7 的 `needs_book` 修正） |
| 回归 | `pytest tests/test_cli_contracts.py tests/test_atlas_map.py -q` | 全过 | 通过：24 passed + 4 subtests |
| 全量 | `pytest tests -q` | 无失败 | 通过：633 passed + 602 subtests |
| 真实书 | 两种顺序跑 `audit stats` 与 `atlas_map audit`（`output/蛊真人`） | 输出逐字节相同，警告数与改动前一致 | 通过：两组均 `diff` 无差异；`atlas_map audit` 两种顺序都是错误 0 / 警告 4 |
| 重装验证 | 打包解压后两种顺序 + 缺参 | 可用；副本指纹更新 | 通过：重装包两种顺序均错误 0 / 警告 4，缺参报 `--book 需要书目录`；指纹 `19cfdd4903ef` |

## 7. 决策记录

- 2026-12-13：用户确认按建议执行——不引入退出码常量（只在架构文档写约定）；缺 `--book` 用 `ap.error()`（退出码 2）。
- 2026-12-13：范围收窄为两处例外（`atlas_map.py`、`migrate_realms.py`）+ 回归测试 + 文档；复核确认其余入口已是顶层 `add_book(ap)`，57 的前提「各脚本各自拼 argparse」不成立。
- 2026-12-13：**实现偏离**——实测发现「只挂顶层」也有反方向问题：其余 6 个有子命令的入口把 `--book` 写在子命令后全部报缺参。目标是「前后都行」，因此把双向挂载扩到全部 7 个有子命令的入口；顶层 `required=True` 不变，缺参行为不退化。
- 2026-12-13：追加两处实现发现。① `atlas_map.py info` 的 `atlas_asset_ids` 在 70 拆分时漏了导入，跑 `info` 直接 `NameError`——此前没有测试覆盖该子命令，本次一并修复并由新测试锁住 `info` 可用。② argparse 的顶层 `required=True` 不会被「子 parser 提供了同 dest」满足，所以双挂载必须把顶层改成 `required=False` 并在 `main` 检查；这会让 `schema.py` 反射出的 tool 丢掉 `book` 必填，因此子命令统一打 `needs_book=True`，反射层据此补 `required`（否则 10 个 tool 的 schema 退化）。
