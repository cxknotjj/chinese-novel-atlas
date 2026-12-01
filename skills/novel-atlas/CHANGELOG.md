# 变更记录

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

- `merge.py` 合并前复查 `out/batch-*.json`，有 lint error 直接拒绝（退出码 1）。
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
