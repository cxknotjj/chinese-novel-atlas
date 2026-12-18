# 可选功能：--bg-image 整页淡水墨背景

| 项 | 内容 |
|---|---|
| 状态 | SUPERSEDED |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「把背景图设置为一个可选功能」；澄清答复：`--bg-image` 构建参数开启、图片由使用者提供不内置、全页默认关闭 |

## 1. 原始诉求

> 把背景图设置为一个可选功能

前一轮实测用户白底人物图作整页背景：`mix-blend-mode: multiply` + 20% 透明度 + 轻 sepia 的淡水墨水印效果可读、与纸底融合最好。用户确认将其做成可选功能，不默认开启、不把图片打进仓库/skill 包。

## 2. 目标与边界

**目标**

- `build.py` 新增 `--bg-image PATH` 构建参数，默认空 = 功能关闭；关闭时页面输出与改动前**逐字节一致**，skill 包不含任何背景图文件。
- 开启时注入可选功能样式 `template/bgimage.feature.css`：`body::before` 固定整页淡水墨背景（`multiply`、`opacity:.2`、`saturate(.85) sepia(.2)`、`center 22% / cover`），`.rail/header/#readerBar/main` 抬到 `z-index:1` 之上；不拦交互、不改 DOM。
- 图片由使用者提供：`single` 形态内联 `data:image/...;base64`；`assets`/`link` 形态拷到 `<out>/assets/bg-<sha1前12位>.<ext>` 并引用相对路径。
- 失败路径：图片不存在、格式不支持、模板缺少 `bgimage.feature.css` 占位均在写页面前 `SystemExit` 明确报错。

**非目标**

- 不内置任何背景图片素材（包括这次测试的白底图），不占 skill 包体（当前余量仅 165 KB）。
- 不做页内开关/切换按钮、不做每书数据声明字段（本次确认仅构建参数一种入口）。
- 不改现有 `collections` 可选功能逻辑、不改默认模板渲染结果、不改其他视图。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 已有可选功能注入机制 | `assets.load_css_source(features=())` 会把 `<name>.feature.css` 追加在基础样式之后；`sync_skills.py` 已复制 `*.feature.*` 到 skill 模板；`skills/.../template/collections.feature.css` 现存 | 背景图作为 `bgimage.feature.css` 可复用同一套注入通道 |
| 默认页面必须不变 | 现有功能约定「未启用时输出与改动前逐字节一致」；`load_css_source` 不 glob `*.feature.css` | 新增 feature CSS 不会影响默认构建 |
| 构建已有素材内联/拷贝逻辑 | `inline_images` / `resolve_asset_manifest` 分别处理 single data URI 与 link 拷 `assets/` | 背景图 URL 解析遵循同一模式：`bg_image_url(src, mode, out_dir)` |
| 包体余量紧张 | 上一轮实测解压后 2.84 MiB / 3 MiB，余量 165 KB；白底图 116 KB | 不内置图片，只造约 0.6 KB 的 feature CSS |

## 4. 方案

- `scripts/novel_atlas/export/assets.py`：新增 `bg_image_url(src, mode="inline", out_dir=None)`：校验文件存在与 `MIME` 后缀（jpg/jpeg/png/webp/svg/gif）；`link` 用 `sha1[:12]` 命名 `assets/bg-<hash><ext>`，临时文件 `write_bytes` 后 `replace` 原子落盘（已存在则复用）；`inline` 返回 base64 data URI。
- `template/bgimage.feature.css`：整页背景样式；`url("__ATLAS_BG_IMAGE__")` 占位（注释不重复占位字面），由 build 替换。`.rail, header, #readerBar, main { position: relative; z-index: 1; }`（`#searchPanel` 原已 `z-index:20`）。
- `scripts/build.py`：新增 `--bg-image PATH` 参数；`features` 由元组改列表，按需加入 `collections`/`bgimage`；注入后校验并替换 `__ATLAS_BG_IMAGE__`（缺失 feature CSS 则明确报错）；输出「背景 可选整页背景图已启用：<文件名>」。
- 文档同步：`README.md`（`--bg-image` 用法）、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 可选功能说明、`template/README.md` 模块表与修改约定。
- `tests/test_bg_image.py`：单测（内联 data URI 还原、link 哈希拷贝幂等、缺图/坏格式报错）+ 端到端（默认无背景、single 内联、link 外链、缺图失败不写页面、skill 模板可用）。
- 运行 `sync_skills.py --prune` 同步 skill 副本（含 `bgimage.feature.css` 与改写后的 build/assets 脚本）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 启用入口 | 仅 `build.py --bg-image PATH` | 用户明确选择；默认零成本，任一书可按需开启 | 页内开关（增加每本书体积）、数据声明（侵入书数据） |
| 图源 | 不内置、构建时传路径 | 用户明确「图由用户提供，不内置」；不增加 skill 包体 | 内置白底图（116 KB，仅剩 165 KB 余量） |
| 默认状态 | 不传参数即关闭 | 符合可选功能与逐字节不变契约 | 默认显示 |
| 样式实现 | 纯 CSS `body::before` + feature 样式 | 复用可选功能通道，无 DOM/JS 改动，交互零影响 | feature JS 插层（多一段启动逻辑） |
| single/link 处理 | 复用 MIME 映射，single data URI、link 哈希外链 | 与既有素材行为一致，`--json`/统计输出不被污染 | 全形态强制 data URI（link 首屏变大） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/export/assets.py`、`scripts/build.py`、`template/bgimage.feature.css`（新）、`tests/test_bg_image.py`（新）、`README.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`template/README.md`；同步的 `skills/novel-atlas/scripts/`、`skills/novel-atlas/template/bgimage.feature.css`。
- 保持不变：未传 `--bg-image` 的任何书页面逐字节不变；`collections` 功能；素材清单与默认包体（仅 +0.6 KB 样式文件）。
- 主要风险：`body::before` 固定层可能遮住未加 `z-index` 的浮层——已核对 `#searchPanel` 原 z-index 20，`.rail/header/#readerBar/main` 提升到 1；`link` 重建换图后旧 `assets/bg-*.ext` 不会自动清理（按「失败保留旧产物」原则不删旧文件，属已知小残留）。
- 回滚：单提交内改动，`git revert` 后重跑 `sync_skills.py --prune` 即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 新功能单测/端到端 | `python -m unittest tests.test_bg_image -v` | 8 项通过 | 通过：Ran 8 tests in 1.967s, OK（首次因注释含占位字面量污染/默认断言撞上基础样式 `mix-blend-mode`，已修） |
| 相关契约 | `python -m unittest tests.test_bg_image tests.test_collections tests.test_build_inline tests.test_pack_skill tests.test_skill_vendor tests.test_cli_contracts -v` | 通过 | 通过：Ran 63 tests in 22.456s, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 首次 845 项中 1 失败：`--bg-image` 新增 CLI 参数后 `skills/novel-atlas/references/cli-contract.md` 未重生成；用 `cli_contract.render_markdown()` 更新该块后 `test_contract_docs` 通过，复跑全量 `Ran 845 tests in 140.6s, OK` |
| 默认输出不变 | 重建 demo 到临时目录与现有 `demo/index.html` 逐字节对比 | 相同 | 通过：默认（不传 `--bg-image`）构建与现有 `demo/index.html` 逐字节一致 |
| 真实渲染 | 用真实模板+白底图+`--delivery link --bg-image` 建到临时目录，Chrome 1440/390 截图；核对 `::before` opacity .2 / multiply / 路径 / 无报错 | 正常 | 通过：临时构建 585.9 KB；`::before` opacity 0.2 / mix-blend-mode multiply / position 50% 22% / `assets/bg-afcaf….jpg`；1440 与 390 截图百科文字可读、无报错；清理了临时产物 |
| 副本一致 | `python scripts/sync_skills.py --check` | 通过 | 通过：指纹 `05c4a4fedd1e`；skill 含 `template/bgimage.feature.css` 与带 `--bg-image` 的 `scripts/build.py`、`na_export_assets.py` |
| 包体积 | `python scripts/pack_skill.py --out .tmp/bg-final.zip` | < 3 MiB | 通过：解压后 2.84 MiB（146 文件，增 1 个约 0.6 KB 样式文件），压缩后 1.83 MB |

## 7. 决策记录

- 2026-12-18：用户确认背景图作为可选功能：`--bg-image` 构建参数开启、图片自备不内置、全页作用且默认关闭；不做页内开关/书数据声明。
- 2026-12-18：确认样式复用 `*.feature.css` 注入通道（`bgimage.feature.css`），占位替换在 `inline_assets` 之后完成；`link/assets` 背景图带内容哈希防覆盖。
- 2026-12-18：测试发现 CSS 注释里重复写占位字面量导致首次替换污染注释，已改注释措辞；默认输出测试改用 `center 22%` 作为功能特征串（`mix-blend-mode: multiply` 基础样式里本就有）。
- 2026-12-18：被 `design/template/20261218-bg-image-right-dock.active.md` 替代——功能开关/接口/解析机制保持不变，仅背景样式改为 `center 4%` 且固定层居右 46%、手机全宽，并启用 demo 与凡人修仙传。
