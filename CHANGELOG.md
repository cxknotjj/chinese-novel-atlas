# 变更记录

本文件在**仓库根**，记录 `scripts/` 与 `skills/novel-atlas/` 的行为变更；安装包内不附带。

## 1.2.6 — 2026-12-01

### Fixed

- **cutoff 门禁统一**：`build_reader.py --cutoff` 不再要求 `--allow-partial`（cutoff 是显式副本模式），manifest 仍写 `publishable: false`，CLI 增加提示；`project.py --cutoff --reader` 同步不再要求该开关（参数保留兼容，已标废弃）。只有 data 自身 `coverage.chapters_done` 不足、又不 cutoff 时才需要 `--allow-partial`。实测：`build_reader --cutoff 5` 与 `project.py --cutoff 5 --reader` 均退出码 0、只写副本，manifest `publishable: false`。
- **`atlas_map.py audit` 空地图提示**：`places` 为空且 `map_layout.nodes` 为空时也告警（此前只有 `places` 非空才提醒，空地点档案会静默通过）；`references/map.md` 同步为「places 与 nodes 都为空会提醒」。
- **文档口径对齐**：`SKILL.md` 去掉不存在的「0 章通过」失败判据（短章写出 0 章且退出码 0 是正常边界）；`merge` lint 门禁的时间线改为 1.2.5 起；快速开始不再无条件 `--allow-partial`；`references/schema.md` 更正实体 `note` 建议（实体没有该字段，应写 `lore_by_ch` / 安全层）；`references/export.md`、`references/analyze.md` 重写 cutoff 与 `--allow-partial` 的关系。

### Changed

- 版本 1.2.6；`skills/novel-atlas/scripts/*` 与根 `scripts/*` 保持一致（`sync_skills.py --check` 归零）。

## 1.2.5 — 2026-12-01

### Fixed（1.2.0–1.2.2 记录的四项修复其实没进根脚本，本轮补回）

- **merge 的 lint 门禁**：`na_merge_pipeline.merge_book` 合并前逐批跑 `lint_batch.check`，有 error 打印批次和首 5 条错误后 `exit 1`；`scripts/merge.py` 补 `--allow-lint-errors`（逃生阀）。实测：把实体 `type` 改成 `bogus`（lint 1 error），merge 拒绝；加开关才写出 data.json。
- **`atlas_map.py audit` 的空节点提示**：`places` 非空但 `map_layout.nodes` 为空时给 warning「页面只会画底纸」（此前静默通过，`map.md` 与 1.2.1 记录对不上）。
- **`chunk.py` 的 Big5 识别**：改为按高频汉字命中率给「同一串字节的不同解码」打分，Big5 不再被 GB18030 抢先解成生僻字。实测 `big5.txt` → `编码 big5`、`chapter_zh 命中 3`、正文「林雲站在山門前」正常。
- **`chunk.py` 的 epub 标题**：读 xhtml 前整块丢弃 `<head>`，`<title>第1章…</title>` 不再抢 `<h1>` 的标题。实测 `book.epub` → `['试炼之1','试炼之2','试炼之3']`。

### Fixed（本轮新发现）

- `chunk.py` 编码探测加 UTF-8 快路径（合法 UTF-8 且无 NUL、可打印率 ≥95% 直接采用），修掉纯英文/ASCII 被 `utf-16` 解成“像汉字的字节”、再兜底切分的问题。六种输入复测：big5 / gb18030 / utf-16 / utf-8-sig / md / en 全部识别正确。
- `validate.py` 的「岛链偏少，海面会显得空」原来无条件触发，纯陆地地图也会被提醒（`project.py --cutoff` 因此带 1 条警告）；限定为存在 `sea` / `void` 区域时才判。
- `build_reader.py`、`project.py` 的 `-h` 在**安装包副本**里直接崩：help 文案是「未 100% 覆盖」，`%` 被 argparse 当格式符，报 `ValueError: unsupported format character`。仓库根脚本已是 `100%%`，本轮以根脚本重装后对齐；全部 CLI `-h` 现在 0 失败。

### Changed

- 版本 1.2.5；`skills/novel-atlas/scripts/*` 与根 `scripts/*` 保持一致（`sync_skills.py --check` 归零）。
- 说明：1.2.0 / 1.2.1 / 1.2.2 的上述四项修复此前只落在安装目录副本里，被 `sync_skills.py` 覆盖回根目录旧版；本轮直接改根脚本并同步，记录不再与代码脱节。

## 1.2.4 — 2026-12-01

### Fixed

- 没有 `map_layout` 时地图页写「未提供示意坐标，已回退拓扑视图」，但实际并不会自动切，用户看到的是空底纸；改成「这份数据没有 map_layout，节点无法定位；点下方按钮切到拓扑视图，或补齐示意坐标后重建」。
- 「示意地图过于稀疏」不再对小书误报：只有 `places` ≥ 5 且标注节点 < 5 才提示；地名本来只有三四个的样书画出全部节点不算稀疏。

### Added

- `examples/minimal/` 增加 `spatial.json`（东域 → 青云山 → 青云宗 / 落霞谷，含山脊、落霞溪、一条山路、两处建筑贴图），README 补拷贝步骤与期望值；样例的「地图」页不再是空底纸，能直接看到渲染效果。
- `validate.py` 新增「剧透」警告：`foreshadows[].content` 含「后来 / 后被 / 最终 / 结局 / 其实是 / 真相是」时报错，因为读者站只按 `plant_ch` 截断整条记录、不会改写文本；实体 `desc` 含同类措辞且没有 `desc_safe` / `desc_by_ch` 时同样告警（有安全层则不报，`map2` 那类老数据实测只报空壳那条）。

### Changed

- `README.md` 写明源码在仓库根 `scripts/` / `template/`，改完跑 `sync_skills.py`；直接改 Skill 安装目录里的副本会被下次同步覆盖（本轮就踩了：改好的 `validate.py` 被根目录旧版覆盖）。
- `references/schema.md`、`scripts/batch_template.md` 写明：`content` / `desc` 只写埋设章（`first_ch`）当时读者可见的信息，回收期真相放 `note`（不渲染）或 `desc_by_ch`。（1.2.6 更正：实体没有 `note` 字段，应放 `lore_by_ch` 或安全层。）
- `examples/minimal/` 的 6 条实体简介与那条伏笔正文按「首现章视角」重写（原文写了「后入内门」「后被用作阵眼」「后来做了阵眼」，读者在第 1 章就能看到第 5–9 章的事）；`batch-01.json` 同步，复现出的 `data.json` 与参考件一致。

## 1.2.3 — 2026-12-01

### Fixed

- **模板缺 `ATLAS_STAMP_BY_ID` 声明，所有新构建的页面整页空白**：`template/60-map-surface.js` 里直接 `ATLAS_STAMP_BY_ID[a.id] = a`，但常量从没声明过，浏览器报 `Uncaught ReferenceError: ATLAS_STAMP_BY_ID is not defined`，脚本停在第 3606 行，只剩顶栏和进度条。补 `const ATLAS_STAMP_BY_ID = Object.create(null);`，`sync_skills.py` 重新合并进 skill 的 `template/viewer.js`。
- `map.md` 常见故障补「打开页面一片空白」排查项（先看控制台报错，再用 `?view=home` / `?view=map` 验两个视图）。

### Changed

- `scripts/sync_skills.py`：把 `examples/` 认作 skill 自有文件。此前 `--check` 恒报「余 6」，`--prune` 会把样例一起删掉；现在 `--check` 归零。
- 变更记录从 `skills/novel-atlas/CHANGELOG.md` 移到仓库根 `CHANGELOG.md`；`SKILL.md`、`README.md` 的指针同步改成本文件（安装包不再附带）。

## 1.2.2 — 2026-12-01

### Fixed

- `chunk.py` 的 Big5 文件会被 GB18030 抢先解码成生僻字乱码、章节识别失败（`found=1`、标题“第 1 段”）。改为按高频汉字命中率给各编码打分后再选，Big5 现在能正确识别为 `big5` 并正常切章。
- `chunk.py` 读 epub 时把 `<head><title>` 也当正文，`<title>第1章</title>` 变成假章节标题，抢走真正的 `<h1>` 标题，导致章节 `title` 全为空。现在先整块丢弃 `<head>`。
- `chunk.py` 对纯英文（无汉字）文本不再报“无法识别编码”，退回 utf-8 继续切。

## 1.2.1 — 2026-12-01

### Added

- `atlas_map.py audit`：`places` 非空但 `nodes` 为空时给一条 warning（页面只会画底纸），不再静默通过。

### Fixed

- `map.md` / `web-contract.md`：`regions[]` 的 `id`、`name` 标为必填（原先只写 `polygon` / `layer`，照抄会撞上 `regions[0].name 不能为空`）。
- `map.md`：「最小结构」标注为骨架——`regions` / `nodes` 全空时审计通过但页面空白。
- `validate.py`：既无区域又无节点时，提示从「2D 视图只剩点」改为「地图页只有底纸」。

## 1.2.0 — 2026-12-01

### Added

- `examples/minimal/`：10 章样书 + `batch-01.json` / `realms.json` / `data.json` 参考产物 + README，装完即可空跑全流程。
- `merge.py --allow-lint-errors`：批次自检有 error 时强行合并的逃生阀。
- `SKILL.md`「跑通了长什么样」：merge / validate / build 的成功输出样例。

### Changed

- `merge.py` 合并前复查 `out/batch-*.json`，有 lint error 直接拒绝（退出码 1）。（该实现 1.2.0 时未真正进根脚本，1.2.5 补回。）
- `atlas_map.py audit` 对缺失 `map_layout` 从 error 改为 warning + 退出码 0（地图是可选字段）。
- 文档命令统一为单行，bash / PowerShell 可直接粘贴；补 Windows 的 `py` / `Copy-Item` 写法。

### Fixed

- `chunk.py` 全部章节短于 `--min-chars` 时给出明确提示并给出重跑命令（原先静默写出 0 章、退出码 0）。
- `project.py --reader` 失败时明确告知「只写了 data.json、页面未生成」，`analyze.md` 补 `--allow-partial`。
- `export.md`：`--format single` 实际是静态设定集（不含地图/八视图），`export --format reader` 只是 `build_reader.py` 的包装。
- `batch_template.md`：`chapters[].words` 必须取自 `chunk-meta.json`（±5%）。
- `schema.md`：补章节索引；`foreshadows[].status` 改为必填快照；疑点 `rule_error` 例外写明。

## 1.1.1

- skill 化发布：六个流程 + 内置 `atlas-kit` 素材与 `template`，装完即可运行，不需要 clone 仓库。
