# chunk-meta 记录分章输入参数，支持扩章时复用同一口径

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-15 |
| 所属模块 | scripts |
| 需求来源 | 用户原话：「按你的写方案，实施」（承接分章参数持久化的讨论） |

## 1. 原始诉求

> 用户原话：「按你的写方案，实施」。背景：先处理前 100 章走完全流程、再扩到 200 章重新产出时，章号必须稳定才能让旧批次断点续跑。用户指出原文内容正常不变、探测模式与 min-chars 都有默认值，默认路径下章号天然稳定；真正的风险是「第一轮用了非默认参数、第二轮没记住」。

`chunk-meta.json` 目前只记探测**结果**（`detected_mode`）和统计，不记分章**输入参数**（`--limit`、`--min-chars`、是否强制 `--mode`）。第一轮若用了非默认值，第二轮无从查证，漏传即章号漂移、旧批次证据对不上。本方案把这三个输入参数写进 chunk-meta，供扩章时查阅复用。

## 2. 目标与边界

**目标**

- `chunk-meta.json` 新增一个 section，记录本次分章的三个输入参数：`limit`、`min_chars`、`forced_mode`。
- 扩章时人能从 chunk-meta 直接读出第一轮口径，逐项照抄，只改 `limit`。

**非目标**

- 不自动读取旧参数、不改 `chunk.py` 的参数语义（第二轮仍需显式传参，本方案只提供"可查"）。
- 不记原文指纹（用户明确只要三个参数；原文不变是前提假设）。
- 不改 `detected_mode`、`chapters_found/written/skipped`、`chapters[]` 等既有字段的形状与语义。
- 不改 lint / merge / validate / build 对 chunk-meta 的读取逻辑。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| chunk-meta 不记输入参数 | `chunking/write.py:68-86` 的 `build_meta` 返回字段里没有 limit/min_chars/forced_mode | 根因：第一轮参数没落盘，第二轮无从查证 |
| `--limit` 是绝对截断 | `chunk.py:71`：`chunks = [c for c in chunks if c["num"] <= args.limit]`；帮助文本「只保留前 N 章」 | 扩章必须传累计值 200，不是增量 100 |
| 探测是确定性的 | `chunking/rules.py:220` `candidates.sort(key=lambda x: -x[0])`，全文无 random/shuffle/seed | 默认模式下同原文重切结果稳定，不必记"探测随机性" |
| 默认值存在 | `chunk.py:45` `--min-chars default=300`；`:47` `--mode default=""`（自动探测） | 默认路径无需改参数，风险集中在非默认参数 |
| 章号是顺序号 | `chunking/write.py:12-35` `build_chunks`：`ch = idx + 1` | min-chars 过滤或探测变化会让 chN 漂移，旧批次证据失效 |
| 新增字段是纯追加 | lint/merge/validate 都按 key 取 chunk-meta（`lint.py:212` 取 `meta["chapters"]`、`merge/chapters.py:20` 取 `cm["chapters"]`） | 追加新键不碰既有消费方 |

事实与推断：全部读码确认，无需临时实测。唯一决策点已拍板（记三个参数，不加指纹）。

## 4. 方案

在 `chunking/write.py` 的 `build_meta(ctx)` 返回值里新增一个 `chunk_params` section：

```json
"chunk_params": {
  "limit": 200,
  "min_chars": 300,
  "forced_mode": ""
}
```

`ctx` 由 `chunk.py:85-92` 组装，补进 `limit`: `args.limit`、`min_chars`: `args.min_chars`、`forced_mode`: `args.mode`。`forced_mode` 记原始参数值（空串=自动探测），与既有 `detected_mode`（探测结果名）分工明确。

`save_meta` 当前过滤下划线开头的临时键（`_chunks`/`_min`），新 section 无下划线前缀，会正常写入；`emit_result` / `print_report` 的输出契约不变。

扩章时人读 `chunk-meta.json` 的 `chunk_params`，照抄 `min_chars`/`forced_mode`，只把 `limit` 从 100 改为 200。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 记哪几个参数 | `limit` / `min_chars` / `forced_mode` 三个 | 覆盖全部会改变章号的非默认输入；用户选此项 | 只记两个——forced_mode 与 detected_mode 语义不同（输入 vs 结果），不记会丢失"是否强制"的信息 |
| 原文指纹 | 不加 | 用户只要三个参数；原文不变是前提 | 加 sha1——要多读整本文件、对用户不可见地增 IO |
| 是否自动复用 | 不自动，只落盘供人查 | 自动读旧参数会改变 CLI 行为、且默认路径本就无需改 | `--resume` 自动读取——超出本次范围 |
| 字段落点 | 新 section `chunk_params` | 与既有统计字段分组，语义清晰、不混淆 | 平铺到顶层——与 chapters_found 等统计混在一起 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/chunking/write.py`（`build_meta` 加 section）、`scripts/chunk.py`（ctx 加三个值）；skill 包副本需同步；`references/analyze.md` 补一句 chunk-meta 新字段说明。
- 保持不变：`chunk.py` 参数语义与默认值、chunk-meta 既有字段、lint/merge/validate/build 的读取逻辑、CLI 输出、退出码。
- 主要风险：新字段与既有用例的精确字典比对冲突 → 触发条件：测试断言 chunk-meta 整个 dict 相等 → 发现：全量回归 → 缓解：受影响的精确比对用例按新字段更新。
- 回滚：两文件改动可单独回退；旧书 chunk-meta 无新字段时，扩章照旧靠记命令，不受影响。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_chunk_legado -v` | 既有用例全绿；新增：默认值、非默认值、forced vs detected 三条断言 | 通过：9 项全过（新增 3 项） |
| 文档契约 | `python -m unittest tests.test_reference_contract tests.test_skill_vendor -q` | analyze.md 改动不破坏契约、vendor 副本一致 | 通过：27 项全过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全量通过 | 通过：672 项全过（基线 669 + 新增 3） |
| 重装验证 | `python scripts/sync_skills.py novel-atlas` 后 `--check`，从 skill 包入口跑 chunk | 副本一致、包内脚本产出的 chunk-meta 含新 section | 通过：副本一致（指纹 0ca14e84292e）；包入口产出 `chunk_params={limit:2, min_chars:300, forced_mode:''}` |
| 端到端 | 手工跑 chunk 检查 chunk-meta | 非默认参数与默认参数都正确写入、既有字段不变 | 通过：`{limit:2,min_chars:5,forced_mode:''}` 与 `{limit:0,min_chars:300,forced_mode:''}` 均正确；`detected_mode`/`chapters_found`/`chapters` 不受影响 |
| 方案门禁 | `python -m unittest tests.test_design_docs -q` | 转 ACTIVE 后合规 | 通过：转 ACTIVE 后复跑确认 |

## 7. 决策记录

- 2026-12-15：记 `limit`/`min_chars`/`forced_mode` 三个输入参数，不加原文指纹。理由：三者覆盖全部会改变章号的非默认输入；原文不变是用户确认的前提；用户从三个选项中选此项。
- 2026-12-15：只落盘供人查，不做自动复用（`--resume`）。理由：自动读旧参数会改变 CLI 行为，且默认路径本就无需改参数。
- 2026-12-15：本次按「小功能增强」升 patch 版本到 4.11.2 并写 CHANGELOG（区别于前面几轮的纯 bug 修复）。理由：chunk-meta 新增字段属用户可感知的产物变化，按 AGENTS.md「修改代码并通过测试后同步 skill 版本与文档」执行。
