# 背景图配置落盘 meta.json，构建默认读取不再漏传

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-01 |
| 所属模块 | scripts |
| 需求来源 | 用户原话：「为了避免漏加背景图，干脆把背景图相关配置放在配置中吧，你怎么看。」 |

## 1. 原始诉求

> 为了避免漏加背景图，干脆把背景图相关配置放在配置中吧，你怎么看。

背景：2027-01-01 重跑三本书与 demo 时，`build.py --bg-image` 是纯命令行参数、不落盘，多次重建都漏传导致银月背景图丢失（demo 与 `output/凡人修仙传/index.html` 各翻车一次，蛊真人还误挂过银月图后被还原）。用户拍板：配置放 `meta.json`、路径认书目录相对路径 + 绝对路径、凡人源图挪进书目录、蛊真人/遮天本次不管。

## 2. 目标与边界

**目标**

- `meta.json` 新增可选键 `bg_image`：整页背景图的持久配置；`build.py` 构建时默认读取，重跑不漏。
- 解析顺序：`--no-bg-image`（本次禁用）> `--bg-image`（本次覆盖并写回 meta）> `meta.bg_image` > 无。
- 命令行 `--bg-image <PATH>` 构建成功后写回 `meta.bg_image`：路径可相对化到书目录时存书目录相对 posix 路径，否则存绝对路径；`--bg-image ""` 显式清空（删除该键）。
- `meta.bg_image` 相对路径按书目录解析，也接受绝对路径；指向不存在的文件时构建失败且不落任何产物。
- 保持不变量：未配置且未传参数时，页面输出与现状逐字节一致（背景功能不注入）。

**非目标**

- 不改 `--delivery` / 素材拷贝 / `bgimage.feature.css` 的样式与定位规则（右侧 46%、纵向 4% 等）。
- 不给蛊真人 / 遮天配置背景（等用户提供对应素材）。
- 不做批量给多本书配置的 CLI；不引入仓库级或全局配置文件。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 背景图只存在于构建命令行 | `scripts/build.py:61` `ap.add_argument("--bg-image", default="", ...)`；main 内 `169` 行 `if args.bg_image:`、`180` 行注入 | 重跑命令漏传参数即丢背景，是两次翻车的根因 |
| 书级元数据已有「命令行覆盖并写回」先例 | `scripts/novel_atlas/book.py:238` `write_meta`（合并写回，空值不覆盖）；`merge.py` 的 title/author/status 用它 | `meta.json` 新键 + 命令行写回是现成模式，无需新机制 |
| `write_meta` 跳过空值，无法用它清空键 | `book.py:245` `if v in (None, "", []): continue` | 显式清空需要独立入口（`clear_meta_keys`） |
| 背景图路径解析已集中 | `scripts/novel_atlas/export/assets.py:124` `bg_image_url`（缺图/坏格式先校验，link 拷 `assets/bg-<sha12>.<ext>`） | build 只需把「书目录相对/绝对」解析成绝对路径后交给它 |
| link 拷贝产物名 = `bg-<sha1[:12]>.<ext>` | `assets.py:141-142`；现产物 `demo/assets/bg-afcaf3f9c9c1.jpg` | 源图字节不变则产物同名，迁移不产生第二份文件 |

事实与推断：`--bg-image` 的 `default` 从 `""` 改为 `None` 以区分「未传 / 显式清空」；`cli_contract.py` 由 `build_parser()` 反射生成 `cli-contract.md`，default 变化会改变生成块，需 `sync_docs.py --write` 后 `--check`（实现时验证）。

## 4. 方案

改动落在 `scripts/build.py` 与 `scripts/novel_atlas/book.py`，数据流：`meta.json（bg_image）` → build 解析 → `bg_image_url` 内联/拷贝 → 页面注入；命令行覆盖在页面成功写出后写回 meta（失败不污染配置）。

- `book.py` 新增 `clear_meta_keys(book, keys)`：读 `meta.json`、删键、变化才原子写回（与 `write_meta` 同一套 updated_at/schema_version 约定）。`write_meta` 现有语义不动。
- `build.py`：
  - `--bg-image` default 改 `None`（None=未传、`""`=显式清空、非空=启用并写回）；新增 `--no-bg-image`（本次禁用，不写回）。
  - 新增 `resolve_bg_image(args, book)`：返回 `(bg_src|None, 来源标签|None, pending|None)`；`pending` 是页面写出成功后要执行的 meta 动作（`("set", value)` / `("clear", "bg_image")`）。缺图在解析阶段即报 `找不到背景图`，不进构建。
  - main：`bg_src` 替代 `args.bg_image` 驱动 features 与注入；页面写出后执行 `pending`（`write_meta` / `clear_meta_keys`）。
  - 打印行带来源：`背景    可选整页背景图已启用：bg.jpg（来源 meta.json / --bg-image）`。
- 迁移（凡人）：源图 `demo/assets/bg-afcaf3f9c9c1.jpg` 复制为书目录 `output/凡人修仙传/bg.jpg`；跑一次 `--bg-image output/凡人修仙传/bg.jpg` 完成写回（`meta.bg_image = "bg.jpg"`）与 single 重建；demo 按 meta 驱动以 link 重建（产物同名 `bg-afcaf3f9c9c1.jpg`，无残留），`demo/index.html` 恢复标准外链形态（撤销 2027-01-01 临时内联 data URI 的 `5b34495` 产物状态）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 配置落点 | `meta.json` 新键 `bg_image` | 与 title/status 同一文件同一机制；书级属性归一处 | 独立 `build.json`、根 `config.json`（多一份真相，用户已否） |
| 路径语义 | meta 值认书目录相对路径 + 绝对路径；命令行保持相对 CWD/绝对，写回时规范化 | 相对书目录换机器不断链；写回规范化让后续重跑稳定 | 相对仓库根（歧义）、只存绝对路径（换目录失效） |
| 写回时机 | 页面成功写出后（失败不写） | 失败路径优先；坏路径不会进 meta | 解析即写回（构建失败会留下坏配置） |
| 临时关闭 | `--no-bg-image` 只本次生效不写回；清配置用 `--bg-image ""` | 「临时不用」与「永久移除」是两个意图 | `--no-bg-image` 同时清 meta（误伤持久配置） |
| demo 形态 | 恢复 link 外链（meta 驱动） | 有测试锁 link 不内联；用户本地刷新后外链可用 | 继续内联 data URI（破坏交付形态契约） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/build.py`（参数与注入）、`scripts/novel_atlas/book.py`（新函数）、`tests/test_bg_image.py`（新用例）、`references/analyze.md` 与 `docs/功能文档.md`（参数说明）、`scripts/novel_atlas/cli_contract.py` 生成块（default 变化，`sync_docs --write`）、`VERSION`/`CHANGELOG.md`（4.63.0）、凡人 `meta.json` 与 `bg.jpg`、重建的 `output/凡人修仙传/index.html` 与 `demo/`、重拍 README 截图。
- 保持不变：`bgimage.feature.css` 样式与定位、`bg_image_url` 的产物命名与校验文案、未配置时页面逐字节不变、`merge.py` 等其他 `write_meta` 调用点。
- 主要风险：`--bg-image` default 变化影响 CLI 契约文档 → `sync_docs --check` 拦截 → `--write` 后复核；meta 值为坏路径 → 构建即报错不落产物；写回时机错误污染配置 → 用例锁定「失败不写回」。
- 回滚：单 commit 回滚即可；`meta.json` 的 `bg_image` 键可手动删除，`output/` 与 `demo/` 产物按旧命令重建。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_bg_image -v` | meta 驱动内联、命令行覆盖并写回、`--no-bg-image` 逐字节关闭、`--bg-image ""` 清键、缺图失败不落产物 | 16 例 OK（含既有 8 例） |
| 全量回归 | `python -m unittest discover -s tests` | 全部通过，含 `test_default_build_has_no_bg_feature` 逐字节不变量 | OK（1278 例） |
| 文档与版本门禁 | `sync_version.py --check`、`sync_docs.py --check`、`sync_skills.py --check`（必要时先 `--write`） | 版本 4.63.0、生成块与代码一致、skill 副本无漂移 | OK（`sync_docs --write` 更新 cli-contract.md；`sync_skills` 修正 2 处漂移后 --check 通过） |
| 真实书回归 | 凡人：`build.py --book output/凡人修仙传 --bg-image output/凡人修仙传/bg.jpg`；再 `build.py --book output/凡人修仙传 --out demo --delivery link --with-anomalies`（不传 --bg-image） | 两页均带银月背景；meta.bg_image="bg.jpg"；demo 产物同名无残留；README 截图重拍后与页面一致 | OK（meta.bg_image="bg.jpg"；demo 引用 assets/bg-afcaf3f9c9c1.jpg 单文件；截图重拍完成） |
| 重装验证 | 以新用户视角重装 skill 后复跑 `--help` 与 meta 驱动构建 | 参数说明与新行为一致 | OK（`build.py --help` 显示三态说明；skill 副本构建模板同步） |

## 7. 决策记录

- 2027-01-01：用户拍板四点——配置落 `meta.json`；路径认书目录相对路径 + 绝对路径；凡人源图挪进书目录；蛊真人/遮天本次不管（等素材）。
- 2027-01-01：`--bg-image` 以 `default=None` 区分「未传 / 显式清空 / 覆盖」三态；写回放在页面成功写出之后（失败不污染配置）。
- 2027-01-01：demo 恢复标准 link 外链形态，撤销当日临时内联 data URI 的产物状态；源图字节不变时 link 产物同名 `bg-afcaf3f9c9c1.jpg`，无残留文件。
