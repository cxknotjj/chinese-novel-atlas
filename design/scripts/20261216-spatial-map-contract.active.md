# 地图与空间关系字段契约单一源，并收口两套校验

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | scripts |
| 需求来源 | bug.md #11、#47；用户：「现在进行第一阶段吧，#78不要执行」 |

## 1. 原始诉求

> #11：`regionSizing: "authored"` 不生效，缺手写 L1 轮廓时仍产出 `r_auto_*` 的 L1 派生面。文档 `schema-spatial.md:314` 写「不做推导：只用 `regions[].polygon` 手写的面」，代码里 `sizing !== 'authored'` 只拦住 L2 推导（`template/50-map-model.js:613,623`），L1 那一段（`:709-727`）不受判断保护。待决断：`authored` 是否应该连 L1 派生面一起关，还是保留现状只把文档改成「`authored` 仍会补 L1 底形」。
>
> #47：字段名写错（用 `from`/`to` 而非 `s`/`t`）时，`validate.py` 对 2 条记录报 18 条 error（缺 `id`、起点、终点、`confidence`、`first_ch`、`evidence` 各报一遍），真正的第一条被噪声掩住。`atlas_map.py audit` 只查 `map_layout`，不查 `spatial_relations`。待决断：audit 是否也查 `spatial_relations`；同一条记录缺多个字段时，是否合并成一条聚合错误而不是逐项刷屏。

第一阶段目标之三：把地图/空间关系字段的枚举与范围收成包内单一契约源，让 validate 与 audit 共用同一份口径，并决定 #11/#47 的行为。

## 2. 目标与边界

**目标**

- `map_layout` 与 `spatial_relations` 的枚举、范围、默认值只在包内一处声明，`map/audit.py` 与 `validate/places.py` 共用，消除现存重复常量。
- `spatial_relations` 校验抽成包内纯函数，让 `validate` 与 `atlas_map audit` 共用。
- 按决断处理 #11 的 `authored` 语义并补组合测试。
- 按决断把单条坏记录的多项 error 合并为一条并补测试。
- 地图/空间契约由 `render_markdown()` 生成到 `schema-spatial.md` 的标记块，并用测试门禁比对。

**非目标**

- 不执行 #78（viewer.css）。
- 不改 `map_layout` 既有字段的形状与语义，不改渲染视觉结果。
- 不重写 `schema-spatial.md` 全文的叙述段落；只新增生成的契约速查块。
- 不把 `map_layout` 的所有校验合并成一个函数；只统一共享的契约常量与 `spatial_relations` 校验。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 枚举常量两处重复 | `scripts/novel_atlas/map/audit.py:16-21` 与 `scripts/novel_atlas/validate/places.py:15-28` 各声明 MARKER_TYPES/ROUTE_KINDS/TERRAIN_KEYS 等 | 同一事实两份声明，有漂移风险 |
| L1 派生面不受 authored 保护 | `template/50-map-model.js:709-727` 的 `l1Points.forEach` 无 `sizing !== 'authored'` 判断；L2 在 `:613,623` 有判断；文档 `schema-spatial.md:314` 写「只用 `regions[].polygon` 手写的面」 | 文档与实现冲突；用户决定保留代码行为、修正文档 |
| 空间关系只在 validate 查 | `scripts/novel_atlas/validate/__init__.py:54` 调 `places.check_spatial`；`scripts/novel_atlas/map/audit.py:231-240` 只读 `map_layout` | audit 入口缺空间关系校验 |
| 坏记录逐字段刷错误 | `scripts/novel_atlas/validate/places.py:134-192` 每个字段各调一次 `report.err("空间", ...)`；bug.md 复现 2 条记录 × 9 条错误 | 一条坏记录产生多条噪声 |
| 既有测试 | `tests/test_validate.py:120-251` 覆盖空间关系各字段；`tests/test_map_two_scale.py:269-275` 只覆盖 authored 保留手写 L2 面 | 补聚合、audit 覆盖、authored L1 组合测试 |

事实与推断：全部读码确认；#11、#47 的复现见 bug.md。

## 4. 方案

- 新增 `scripts/novel_atlas/map/contracts.py`：集中声明 `MAP_MODE`、`CANVAS`、`NOTE_MAX`、`REGION_SHAPES`、`ROUTE_KINDS`、`MARKER_TYPES`、`TERRAIN_KEYS`、`STAMP_POLICIES`、`REGION_SIZINGS`、`DETAIL_MODES`、`REGION_RADIUS_DEFAULTS`、`DETAIL_GRID_RANGE`、`REGION_RADIUS_WARN`，以及 `SPATIAL_KINDS`、`DIRECTION_VALUES`、`SPATIAL_CONFIDENCE`、`SPATIAL_VALUE_MAX`、`SPATIAL_QUOTE_MAX`；提供 `SPATIAL_FIELDS` / `MAP_CONTRACT_ROWS` 与 `render_markdown()`。
- `map/audit.py` 与 `validate/places.py` 改为从 `map.contracts` 导入常量，删除本地重复声明。
- `schema-spatial.md` 末尾添加 `<!-- BEGIN spatial-contract -->…<!-- END spatial-contract -->` 生成块；`tests/test_contract_docs.py` 断言 `render_markdown()` 原文出现在文档里。
- 新增 `scripts/novel_atlas/map/spatial.py` 的 `check_spatial_relations(data, report, place=None, ids=None, chapter_text=None)`：一条记录的问题收集到 `problems` 后合并成一条 `report.err("空间", f"空间关系 {rid or tag}：" + "；".join(problems))`；warning（原文找不到、证据章不一致、层内约束不足）保持逐项。
- `validate/places.py` 的 `check_spatial` 保留同名函数作为薄包装（`test_validate_split.py` 的编排顺序与 patch 依赖它），内部调用共享函数。
- `map/audit.py` 的 `audit_data` 在读取 `map_layout` 前调用 `check_spatial_relations(data, report)`，没有 `map_layout` 的书也能被审计报出坏空间关系。
- #11：保留 `template/50-map-model.js` 行为，修改 `schema-spatial.md` 的 `authored` 行为说明为「不做 L2 推导……L1 仍按节点外框/子 L2 并集自动补底形」，并新增模型测试 `test_authored_sizing_still_adds_auto_l1_base`。
- 文档补充：`schema-spatial.md` 的 validate 空间规则注明同一记录多项 error 合并、audit 共用空间关系校验（不做原文 quote 比对）；`docs/ARCHITECTURE.md` 单点真相表补地图契约指针。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `regionSizing: authored` 是否关 L1 派生面 | 保留现状，只改文档并补测试 | 用户拍板；关掉后没手写 L1 的书只有纸底和节点 | 连 L1 派生一起关 |
| `atlas_map audit` 是否查 `spatial_relations` | 也校验，与 validate 共用同一函数 | 用户拍板；地图流程单入口自洽 | 保持分工、只在 validate 查 |
| 单条坏记录是否合并 error | 合并为一条聚合 error，列出全部问题 | 用户拍板；一条记录一条 error 避免刷屏 | 保持逐字段报错 |
| 契约文档生成范围 | 只新增生成的「契约速查」块，不改叙述段落 | 控制文档 diff，避免大范围重写引入漂移 | 全文重写 schema-spatial.md |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/contracts.py`（新增）、`scripts/novel_atlas/map/spatial.py`（新增）、`scripts/novel_atlas/map/audit.py`、`scripts/novel_atlas/validate/places.py`、`skills/novel-atlas/references/schema-spatial.md`、`docs/ARCHITECTURE.md`、相关测试与 skill 副本。
- 保持不变：`map_layout` 字段形状与前端渲染结果、validate 各字段的判定语义与 warning 文案、audit 现有 `map_layout` 规则。
- 主要风险：validate 报错条数与文案变为聚合形式 → 触发旧断言或下游解析 → 缓解：保留所有原问题短语、更新文档并用 `tests/test_validate.py` 断言检查；audit 新增 error 可能拦住原本能构建的坏数据 → 属于预期收口，CHANGELOG 记录。
- 回滚：按模块回退；新增契约/校验模块可单独删除，并恢复 places.py 导入。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_chunk_dropped tests.test_chunk_legado tests.test_validate tests.test_atlas_map tests.test_map_two_scale tests.test_contract_docs tests.test_validate_split -q` | #11 组合、#47 聚合与 audit 一致性、契约块门禁通过 | 通过：157 项全过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：694 项全过 |
| 模型渲染验证 | 上述测试内通过 node 运行真实 `50-map-model.js`（Node v22.20.0） | authored 无手写 L1 时产出 `r_auto_p_land` | 通过 |
| 样例校验与审计 | `validate.py` / `atlas_map.py audit` 对 `output/fictional` | 无 error，audit 通过 | 通过（既有 2 条 warning） |
| 重装验证 | 复制 skill 到临时目录，对样例副本跑 validate / audit / build | 副本可用、产出 `index.html` | 通过 |

## 7. 决策记录

- 2026-12-16：用户选「保留现状，只改文档」处理 #11：`authored` 停用 L2 推导，L1 仍自动补底形；代码不改、文档改正并补模型测试。
- 2026-12-16：用户选「也校验，共用同一函数」处理 #47：`atlas_map.py audit` 校验 `spatial_relations`，与 `validate` 共用 `map.spatial.check_spatial_relations`。
- 2026-12-16：用户选「合并为一条聚合 error」处理 #47：一条记录只报一条 error 列出全部问题，warning 仍逐项保留。
- 2026-12-16：契约文档生成只新增「契约速查」块，不重写 `schema-spatial.md` 叙述段落。
- 2026-12-16：版本随同批改动升到 4.12.0 并写入 `CHANGELOG.md`。
