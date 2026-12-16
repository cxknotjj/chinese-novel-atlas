# 分章重跑失败保留旧产物，并把 --range 纳入 chunk_params

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | scripts |
| 需求来源 | bug.md #76、#77；用户：「现在进行第一阶段吧，#78不要执行」 |

## 1. 原始诉求

> #76：临时书目录先用 `--range ch2-ch3 --min-chars 0` 成功生成第 2、3 章，再对同一目录用 `--min-chars 10000`，全部章节未达阈值。命令退出 `1`，但 `chapters/` 已清空，`chunk-meta.json` 也已被覆盖为零章节。验收：零章节重跑仍退出 `1`，但旧章节及元数据保持不变；正常重跑仍能替换旧产物。
>
> #77：`--range ch2-ch3 --min-chars 0` 只写出第 2、3 章，但 `chunk_params` 记录的是 `limit: 0`、`min_chars: 0`、`forced_mode: ""`，无法从该参数组区分全量与按章段运行。待决断：支持按章段复用时记录原始 `--range` 并补回归，或明确文档只承诺 `--limit` 续跑。

第一阶段目标之一：修 #76 的失败路径破坏，补全 #77 的参数落盘，并抽出可复用的原子写助手。

## 2. 目标与边界

**目标**

- 零章节重跑退出 `1`，且 `chapters/`、`chunk-meta.json`、`front-matter.txt`、`meta.json` 保持重跑前的内容不变。
- 正常重跑原子替换旧章节与元数据，不残留上一轮的章节文件。
- 会覆盖产物的写入统一走临时文件/临时目录 → 校验后原子替换（`os.replace` 或等价 rename），失败保留旧产物。
- `chunk_params` 覆盖所有会影响切章结果的 CLI 输入，并记录原始 `--range`。
- 抽出包内公共原子写助手，用于 chunk、`book.write_meta`、地图 seed 写回与 overrides。

**非目标**

- 不执行 #78（viewer.css 覆盖层清理）。
- 不改变 `chunk.py` 的参数语义与默认值，不自动复用旧参数。
- 不改 `chunk-meta.json` 既有字段的形状与语义，不改 lint/merge/validate 的读取逻辑。
- 不批量改写仓库内所有输出文件的写入方式；本次只收口会覆盖书的章节/元数据/地图写回路径。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 过滤前先删旧章节 | `scripts/novel_atlas/chunking/write.py:38-55`（改前）：`mkdir` 后立刻 `old.unlink()`，之后才按 `min_chars` 过滤 | 零章节时旧章节已被清空 |
| 失败前已写元数据 | `scripts/chunk.py:94-102`（改前）：`save_meta` 在零章节判断之前执行；`save_meta` 还调用 `write_meta` 改 `meta.json` | 失败路径覆盖 `chunk-meta.json` 与 `meta.json` |
| 目录替换已有先例 | `scripts/novel_atlas/store.py` 的 `write_atlas` 用临时目录 + `old` 目录 rename 替换，但缺失败回滚 | 可抽成公共助手并补回滚 |
| 既有参数持久化 | `scripts/novel_atlas/chunking/write.py` 改前只写 `limit`/`min_chars`/`forced_mode`；`scripts/chunk.py` 的 `chapter_range` 未进 `ctx` | `--range` 不可追溯，无法复现按章段切分 |
| 其它直接写入点 | `book.write_meta` 直接 `write_text`；`atlas_map.py` seed `--apply` 直接写 `spatial.json`；`merge/places.py` 直接写 `place_levels.overrides.json` | 可复用原子写助手收口 |
| 零章节用例已存在 | `tests/test_chunk_dropped.py` 只断言零章节新书退出码与提示，未断言旧产物保留 | #76 缺失败重跑回归测试 |

事实与推断：全部读码确认；#76 已在 bug.md 记录复现。

## 4. 方案

- `store.py` 新增 `atomic_write_text(path, text, ...)`（同目录临时文件 + `os.replace`，失败清理临时文件）与 `replace_dir(tmp, target)`（目标目录先移走、替换失败回滚旧目录、成功后清备份）；`write_atlas` 复用 `replace_dir`。
- `book.write_meta`、`atlas_map.py seed --apply` 写 `spatial.json`、`merge/places.py` 写 `place_levels.overrides.json` 改用 `atomic_write_text`。
- `chunking/write.py`：
  - 新增 `CHUNK_PARAMS = (("limit","limit",0), ("range","chapter_range",""), ("min_chars","min_chars",300), ("forced_mode","mode",""))` 与 `build_chunk_params(ctx)`，`build_meta` 从清单生成 `chunk_params`。
  - `write_chapters` 先在内存中过滤出 `records/dropped/staged`；零记录直接返回、不建目录不删文件；有记录时写入 `.chapters.tmp.<pid>` 临时目录后 `replace_dir` 替换 `chapters/`，`front-matter.txt` 用原子写。
- `chunk.py` 把 `chapter_range` 放入 ctx；零章节时只输出结果（含 `--json`）并返回 `1`，不调用 `save_meta`；有记录时才原子写 `chunk-meta.json` 与 `meta.json`。
- 文档与门禁：`tests/test_chunk_dropped.py` 新增「零章节重跑保留旧产物」「正常重跑替换旧产物」；`tests/test_chunk_legado.py` 更新 `chunk_params` 期望并新增 `range` 记录测试与 parser 参数完整性测试；`skills/novel-atlas/references/analyze.md`、`WORKFLOW.md` 同步 `range` 与零章节保留说明。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 是否记录 `--range` | 记录原始 `--range` 到 `chunk_params.range`（空串表示未用） | 用户拍板；按章段重跑可复现 | 只承诺 `--limit` 续跑、文档回避 |
| 零章节时不触碰哪些文件 | 不触碰 `chapters/`、`chunk-meta.json`、`front-matter.txt`、`meta.json` | 失败必须保留旧产物，避免新旧元数据错配 | 只保留 `chapters/` |
| 原子写覆盖范围 | 抽公共助手，用于 chunk、`book.write_meta`、地图 seed 写回、place_levels overrides | 对症 #76 与第一阶段列出的写入点 | 一次性改全仓库所有 `write_text`——范围过大 |
| `chunk_params` 字段维护 | 由 `CHUNK_PARAMS` 清单生成，parser 测试校验完整性 | 防止新增切章参数漏记 | 继续在 `build_meta` 手写 dict |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/store.py`、`scripts/novel_atlas/book.py`、`scripts/novel_atlas/chunking/write.py`、`scripts/chunk.py`、`scripts/atlas_map.py`、`scripts/novel_atlas/merge/places.py`、`skills/novel-atlas/references/analyze.md`、`WORKFLOW.md`、skill 副本与相关测试。
- 保持不变：CLI 参数语义与默认值、正常重跑产物内容、`chunk-meta.json` 既有字段形状、lint/merge/validate 读取逻辑。
- 主要风险：临时目录替换在 Windows 上对占用文件敏感 → 发现：全量回归与重跑测试 → 缓解：`replace_dir` 失败回滚旧目录、清理临时目录。
- 回滚：按模块回退；`chunk_params` 新增键对旧读者无影响。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_chunk_dropped tests.test_chunk_legado tests.test_validate tests.test_atlas_map tests.test_map_two_scale tests.test_contract_docs tests.test_validate_split -q` | 零章节重跑保留旧章节/元数据；正常重跑替换；chunk_params 记录 range；契约门禁通过 | 通过：157 项全过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：694 项全过 |
| 样例校验与构建 | `validate.py` / `atlas_map.py audit` / `build.py` 对 `output/fictional` | 无 error，构建成功 | 通过：样例通过（既有 2 条 warning） |
| 文档与副本 | `python scripts/sync_version.py --check`、`python scripts/sync_skills.py --check` | 版本 4.12.0 一致、skill 副本一致 | 通过（指纹 `e01a850cad43`） |
| 重装验证 | 复制 `skills/novel-atlas` 到临时目录，对样例副本跑 validate / audit / build | 命令可用、产出 `out/index.html` | 通过 |

## 7. 决策记录

- 2026-12-16：用户确认「记录原始 `--range` 并补回归」，`chunk_params` 新增 `range` 字段（空串表示未用）。
- 2026-12-16：零章节失败不触碰 `chapters/`、`front-matter.txt`、`chunk-meta.json`、`meta.json`；正常重跑用临时目录原子替换旧产物。理由：避免失败路径破坏旧状态并造成新旧元数据错配。
- 2026-12-16：原子写先生成公共助手并收口 chunk、`book.write_meta`、地图 seed 写回、place_levels overrides；不改全仓库所有写入点，控制影响面。
- 2026-12-16：按用户可感知产物变化（`chunk_params.range`、失败保留旧产物）升版本到 4.12.0 并写入 `CHANGELOG.md`。
