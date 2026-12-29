# 地图标记简化：下线 atlas.markers 改由 place_type 推导符号，并让地点 overrides 支持 type

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-29 |
| 所属模块 | scripts |
| 需求来源 | bug.md #86；用户 2026-12-29：「保留none，移除danger，其他按照你的方案来，先写方案」「那让它支持type呗。」 |

## 1. 原始诉求

> 你觉得他有必要保留吗？在现有代码中，不考虑兼容旧数据
>
> 我没搞懂，为什么需要隐藏none和danger
>
> 保留none，移除danger，其他按照你的方案来，先写方案

`bug.md` #86 的根因是 `map_layout.atlas.markers` 以 `place_id` 为键挂在 `nodes` 之外：`skeleton --apply` 按规则删掉有下辖的 L1 节点后，`atlas.markers` 的键被「其余字段一律不动」保留，`validate` 判 error，`spatial-sync` / `regen` 拒绝写回。排查发现 `atlas.markers` 与节点级 `nodes[].marker` 是同一件事的两份真相，且 `nodes[].marker` 已能从 `spatial.json` 透传到前端与 `derived.py`，只是未文档化、未校验。

用户确认不考虑兼容旧数据，决定保留 `none`（隐藏节点符号）、移除 `danger`（纯视觉警示符号），其余按建议收口：`atlas.markers` 下线，`nodes[].marker` 只保留 `none`，默认符号类型由 `places[].type` 推导、地名正则兜底。

随后用户追问名称规则看不出类型的地点能否由 agent 判断后回写 `places.json`。核对发现人工结论文件 `place_levels.overrides.json` 目前只接受 `level` / `branch` / `parent`，`type` 只能来自分析期批次；直接改 `atlas/places.json` 会被下次 merge 重建冲掉。用户决定：「那让它支持type呗。」

## 2. 目标与边界

**目标**

- 下线 `atlas.markers`：删除契约常量与生成块、`validate` / `audit` 校验、`cutoff` 与 `00-foundation.js` 的过滤、前端与 `derived.py` 的读取，以及文档里的字段说明。
- `nodes[].marker` 成为唯一覆盖入口，唯一合法值为 `"none"`：不画几何符号、不占标签保留框；`validate` 与 `audit` 对非 `none` 值报 error。字段随节点条目生灭，`skeleton` 删节点时自动消失，#86 不再存在。
- 删除 `danger`：契约枚举、`drawAtlasMarker` / `drawAtlasGlyph` 绘制分支、地名正则分支与文档同步删除。
- 默认符号类型改为先看 `places[].type`：`city/town/village/market → 方`、`sect → 三角`、`cave → 菱`、`island → 圆`、其余 → 点；无 `type` 时按地名正则兜底（`禁地/秘境/遗迹/洞府/古墓/深渊/墟 → secret`、`宗/门/派/阁/殿/寺/观/山门/道观 → sect`、`城/京/都/镇/堡/关/州/国/村/寨/集/市/街 → city`、`岛/屿/礁 → 圆`、其余 → 点）。
- 自动配楼保持现有口径：`place_type` 池 → 渡口/岛礁/海上山正则 → 地名兜底；`marker: "none"` 仍只阻断地名兜底配楼，不阻断 `place_type` 配图（与现状一致）。
- `place_levels.overrides.json` 支持人工 `type`：`merge` 时 `apply_place_overrides` 套用 `type`（人工结论优先于批次与名称规则）；`places.py write` 不把自动推导的 `type` 写回 overrides；`type` 越界在读取 overrides 时早停报错；`places.py check` / `validate` 现有类型校验继续兜底。
- 更新测试、文档生成块、CHANGELOG / 版本与样例书 `output/fictional`，`bug.md` #86 随本次下线关闭。

**非目标**

- 不迁移旧书 `atlas.markers`，不写转换脚本，旧字段在校验 / 审计 / 渲染中静默忽略。
- 手工类型覆盖不走 `nodes[].marker`，改由 `place_levels.overrides.json` 的 `type` 承载；`nodes[].marker` 仍只保留 `none`。
- 不改 `skeleton` / `regen` 的节点对齐、布局与区块算法；不改双尺度、stamp 配图池 / 尺寸 / 避让规则。
- 不改 `nodes[].marker` 以外的节点字段与其他地图字段。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `atlas.markers` 与 `nodes[].marker` 双源，优先级绕 | `template/60-map-surface.js:325-336`：先 `n.marker === 'none'` 短路，再看 `ATLAS.markers[n.id]`，最后才 `n.marker`；`65-map-overlays.js:158-169` 同样读两处 | 两份真相，且 `atlas.markers` 覆盖不了节点级 `none` |
| 悬空键是 #86 根因 | `validate/places.py:403-412` 把 markers 指向不存在节点判 error；`audit.py:619-627` 只查 place 存在与枚举；`map/skeleton.py` 只对齐 `nodes`、其余字段不动；`spatial-sync` / `regen` 写回前先校验 | 键存在 `nodes` 之外，节点被删后无人清理 |
| 前后端对旧字段的过滤是补丁式 | `cutoff.py:327-330` 与 `00-foundation.js:240-243` 都按可见地点过滤 `atlas.markers` | 只为弥补双源，不是独立业务能力 |
| `atlas.markers` 实际用量 | `output/蛊真人/spatial.json` 216 条：`none` 98（全部 L4）、`place` 71、`secret` 28、`city` 9、`sect` 6、`danger` 4；`places[].type` 覆盖 0/521。`output/凡人修仙传` 0 条 | 主要作用是纠地名正则误判与隐藏小地点；蛊真人没有 `place_type` 才依赖它 |
| `none` 的原始使命已被双尺度取代 | 蛊真人 98 条 `none` 全为 L4；`map.md` 双尺度规则：L4 与嵌套 L3 不上主图（不配楼、不画符号、不出标签），只进局部图；`72-map-detail.js:129,495` 仍会为子地点画符号 | 主图上 `none` 已无对象；剩余效果是局部图里隐藏子地点符号 |
| `danger` 仅 4 个且是纯视觉 | 蛊真人 `冰绝战场` / `双极海峡` / `震雷海峡` / `蜈蚣峡谷`；`65-map-overlays.js:138-144,205-209` 画朱砂警示三角 + 感叹号 | 不携带独立信息，用户确认移除 |
| 符号类型可由 `places[].type` 推导 | 自动配楼已按 `place_type` 优先（`derived.py:458-463`、`60-map-surface.js:98-107`）；符号当前仍只看地名正则与 markers（`60-map-surface.js:325-336`、`65-map-overlays.js:158-169`） | 把符号推导对齐到同一语义来源，减少手工覆盖需求 |
| `nodes[].marker` 已透传但未文档化 / 校验 | `50-map-model.js:1253`、`derived.py:586` 原样带出；`schema-spatial.md` 的 `nodes[]` 字段表没有它；`validate` / `audit` 不查 | 收口到节点字段成本低，不用新增管线 |
| 局部图调用没传 `ref` | `72-map-detail.js:129` 只传 `{id, name, marker}`，没有 `ref/type` | 改成 `place_type` 推导后需补传 `ref: k`，否则局部图拿不到 `type` |
| 人工结论文件不支持 `type` | `merge/places.py:12` `PLACE_FIELDS = ("level", "branch", "parent")`，`apply_place_overrides` 只套这三个字段；`merge_places` 的 `type` 只来自批次（同地点多批出现先到先得、缺了才补）；`places.py write` 的 `type` 只写 `atlas/places.json`；`analyze.md:347`「只改 `atlas/` 会被下次 merge 冲掉」 | 名称规则推不出的地点，agent 没有持久的 `type` 回写入口 |

事实与推断：以上均已读码与统计确认。推断「蛊真人 98 条 L4 `none` 是双尺度前遗留」未逐条追溯历史，但 level 全部为 4 且当前主图不显示 L4，结论不受影响。

## 4. 方案

1. **契约单一源** `scripts/novel_atlas/map/contracts.py`：
   - `MARKER_TYPES = ("city", "sect", "secret", "danger", "place", "none")` 改为 `NODE_MARKERS = ("none",)`。
   - `MAP_CONTRACT_ROWS` 中 `` `atlas.markers` 值 `` 一行改为 `` `nodes[].marker` 值 ``：仅 `none`（不画几何符号、不占标签保留框）；缺省按 `places[].type` 推导符号，无 `type` 时按地名兜底，默认 `—`。
   - `schema-spatial.md` 的 `nodes[]` 字段表新增 `nodes[].marker` 行；契约速查块由 `python scripts/sync_docs.py --write` 生成。
2. **Python 校验**：
   - `validate/places.py`：删除 `atlas.markers` 校验块（403-412）；节点循环（236-260）增加 `marker` 取值检查，非 `NODE_MARKERS` 报 error。
   - `map/audit.py`：删除 `atlas.markers` 校验块（619-627）；节点循环（363-385）增加同一检查。
   - 两处 `MARKER_TYPES` 的导入同步改为 `NODE_MARKERS`。
3. **Python 派生** `map/derived.py::_auto_stamp_w`：删除 `atlas.markers` 读取与 `danger` 分支；顺序保持 `place_type` 池 → 渡口 / 岛礁 / 海上山正则 → `marker == "none"` 返回 `None` → 地名兜底（`secret` / `sect` / `city` → 对应 `AUTO_STAMP_W`）→ `None`。`resolve_nodes` 继续原样带出 `nodes[].marker`。
4. **Python 裁剪** `cutoff.py`：删除 `atlas.markers` 过滤块（327-330）。
5. **前端**：
   - `00-foundation.js`：删除 `atlas.markers` 过滤块（240-243）。
   - `60-map-surface.js`：重写 `atlasMarkerTypeOf(n)`——`n.marker === 'none'` → `'none'`；否则按 `places[].type` 映射（city/town/village/market→`city`，sect→`sect`，cave→`secret`，island→`island`，其余→`place`）；无 `type` 时按地名正则兜底（去 `danger` 分支，新增 `岛/屿/礁`→`island`）。`atlasAutoStamp` 的兜底继续调用该函数，删掉对 `ATLAS.markers` 的间接依赖。
   - `65-map-overlays.js`：`atlasGlyphOf(n)` 简化为 `type → glyph` 映射（`city`→square、`sect`→triangle、`secret`→diamond、`island`→circle、`place`→dot、`none`→none），不再读 `ATLAS.markers` / `n.marker`；`drawAtlasMarker` 删除 `danger` 分支（138-144）；`drawAtlasGlyph` 删除 `danger` 分支（205-209 的感叹号逻辑）。
   - `72-map-detail.js`：`atlasGlyphOf({ id: k.id, name: k.name, marker: n ? n.marker : null, ref: k })`，让局部图也按 `place_type` 推导。
   - `50-map-model.js` / `68-map-scene.js` 不改：`marker` 继续透传，`atlasMarkerTypeOf` / `atlasGlyphOf` 接口名与返回集兼容（`island` 在旧图标路径走通用圆点，与现状一致）。
6. **文档与分发**：`schema-spatial.md`（删 `markers` 示例 / 表格行 / error 描述，补 `nodes[].marker`）、`web-contract.md`（`atlas` 表删 `markers` 行）、`map.md`（`atlas` 字段清单删 `markers`、审计清单 `atlas.markers 类型` 改 `nodes[].marker`、符号推导说明补 `place_type` 优先）、`docs/功能文档.md`（第 6 节渲染层补符号推导口径）；跑 `sync_docs.py --write`、`sync_skills.py`；`VERSION` 升 `4.50.0` 并写 `CHANGELOG.md`。
7. **数据前置（旧书 / 无 type 书）**：`places[].type` 由分析期批次 `places[].type` 写入，也可由 `python "<SKILL_DIR>/scripts/places.py" --book <书目录> write` 回填（已有 `type` 保留 → 显式配图素材的 `place_type` → `places_taxonomy.type_place` 名称规则；L1 不写，拿不准保持为空）。未跑过 `write` 的书（如 `output/蛊真人` 当前 0/521）在重建页面前先跑一次，否则所有节点都退回地名正则。`map.md` 第 2 节出图前步骤补这条前置。
8. **地点 overrides 支持 `type`**（`place_levels.overrides.json`）：
   - `merge/places.py`：保留 `PLACE_FIELDS = ("level", "branch", "parent")` 作为脚本可回填字段；新增 `OVERRIDE_FIELDS = PLACE_FIELDS + ("type",)`，`apply_place_overrides` 按它套用（含 `type`）。`read_place_overrides` 校验 `type` 必须在 `PLACE_TYPES` 内，越界直接 `SystemExit` 并指明地点 id（与坏结构同口径）；schema 仍为 `place-levels-overrides/1`（加可选字段，不升版本）。
   - `places/write.py` 不改：`write_back` 仍只遍历 `PLACE_FIELDS`，自动推导的 `type` 不写回 overrides；已有 `type`（批次或人工）按 `place_types.py` 的「已有 type 保留」不动。
   - 文档：`analyze.md` 第 7 步把 overrides 可写字段改为 `level` / `branch` / `parent` / `type`，并改写「`type` 不用手补」段落——`write` 回填能推导的；名称规则看不出、但能归入 10 类枚举之一的地点，由 agent 回原文判断后写进 overrides 的 `type`；10 类里没有设施 / 建筑类（演武场、树屋、赌石场、宝界等），没有合适类型就留空画普通点。`map.md` / `schema.md` 若列字段一并同步。
9. **样例与台账**：清理 `output/fictional/atlas/spatial.json` 的 6 条 `atlas.markers` 并重建 `output/fictional/index.html`；`bug.md` #86 决断写为「随本次下线关闭」；重建 demo 与凡人 / 蛊真人页面（蛊真人先跑 `places.py write`）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 覆盖入口 | 仅 `nodes[].marker = "none"`，删除 `atlas.markers` | 单一真相；字段随节点生灭，从根上消除 #86；`nodes[].marker` 已透传前端与派生 | 保留 `atlas.markers` 并在 `skeleton` 清理（继续两份真相） |
| 默认符号来源 | `places[].type` 优先，地名正则兜底（去 `danger`） | 与自动配楼同一语义源；无 `type` 的书用 `places.py write` 回填（已有 `type` → 显式素材 → `type_place` 名称规则），仍拿不准再回退正则 | 继续只靠地名正则 + 手工覆盖 |
| `danger` | 删除枚举、正则、绘制分支与文档 | 用户确认；纯视觉警示，无独立信息 | 保留类型仅删文档 |
| `none` 作用域 | 隐藏几何符号、不占标签保留框；不阻断 `place_type` 配图；保留阻断地名兜底配楼（与现状一致） | 最小行为变化，JS / Python 现有口径一致 | 让 `none` 同时关掉所有配图（改变现有页面） |
| 旧数据 | 不迁移、不提示、静默忽略 `atlas.markers` | 用户明确不考虑兼容旧数据，避免一次性迁移与额外分支 | audit 对旧字段报 warning；提供迁移脚本 |
| 手工类型覆盖 | `nodes[].marker` 只留 `none`；人工改类型走 `place_levels.overrides.json` 的 `type` | 用户决定「保留 none」+「让它支持 type」；人工结论与 `level` / `branch` 同文件同语义（merge 套用、脚本不覆盖），节点 marker 保持单一 `none` | 节点级恢复完整枚举；或只靠改批次（牵动已定稿批次与 merge-log） |
| overrides 是否回灌自动推导 `type` | 只允许人工写 `type`；`places.py write` 不把自动推导 `type` 写进 overrides | 避免 overrides 被几百条自动结果灌满、失去「人工结论」语义；自动推导在 merge 后重算结果稳定 | 脚本把推导 `type` 也写进 overrides（文件膨胀、脚本与人工混在一起） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/contracts.py`、`map/derived.py`、`map/audit.py`、`validate/places.py`、`cutoff.py`、`merge/places.py`（`OVERRIDE_FIELDS` 与读取校验）；`template/00-foundation.js`、`60-map-surface.js`、`65-map-overlays.js`、`72-map-detail.js`；`skills/novel-atlas/references/{schema-spatial,web-contract,map,analyze,schema}.md`、`docs/功能文档.md`、`CHANGELOG.md`、`VERSION`、skill 副本（`sync_skills.py`）；`tests/test_map_two_scale.py`、`test_map_skeleton.py`、`test_map_regen.py`、`test_place_levels.py`、`test_merge_io_contract.py` 及新增校验测试；`output/fictional/atlas/spatial.json` 与其 `index.html`、demo、凡人 / 蛊真人页面；`bug.md` #86。
- 保持不变：`place_type` 配图池与尺寸、`stampPolicy` / 双尺度、`skeleton` / `regen` 算法、`nodes` 其余字段、`detailView` 布局与交互。
- 主要风险：
  - JS 与 Python 符号 / 配图推导漂移 → 触发：同一地点页面与 `derived.py` 判断不一致 → 发现：双端同表单测（同一组 `place_type` + 地名样例） → 缓解：两边用同一映射表并在测试里锁住。
  - 旧书 `atlas.markers` 失效导致符号变化（如蛊真人 28 条 `secret` 等） → 触发：重建页面 → 发现：真实书截图与符号统计对比 → 缓解：用户已确认不兼容，CHANGELOG 写明；蛊真人 L4 `none` 本就不上主图。
  - 局部图未拿到 `place_type` 导致符号回退 → 触发：`72-map-detail.js` 未传 `ref` → 发现：局部图单测 / 截图 → 缓解：补传 `ref: k` 并覆盖测试。
  - 旧书未跑 `places.py write` 导致 `type` 缺失 → 触发：整本回退地名正则 → 发现：真实书符号统计（蛊真人当前 0/521 typed；跑 `write` 后可写回 433/510 非 L1，与旧 markers 216 条对比仅 15 条不同，其中 4 条为 `danger` 移除） → 缓解：把 `places.py write` 写成出图前置并在真实书回归里执行。
  - overrides 的 `type` 写错枚举或写错地点 id → 触发：手写笔误 → 发现：`read_place_overrides` 越界早停、`places.py check` / `validate` 规则9 报类型越界；id 不存在时 `apply_place_overrides` 与 level 同口径静默跳过 → 缓解：文档写明按地点 id 写、只写有把握的，拿不准留空。
  - `places.py write` 误把自动推导 `type` 灌进 overrides → 发现：单测断言 write 后 overrides 不含自动推导 `type` → 缓解：`OVERRIDE_FIELDS` 与 `PLACE_FIELDS` 拆开，`write_back` 只用后者。
  - 漏改 skill 副本或生成块 → 发现：`sync_docs.py --check` / `sync_skills.py --check` / 全量测试。
- 回滚：单次提交回滚即可；无数据结构迁移（`nodes[].marker` 只存 `none`；旧 `atlas.markers` 只在各书数据文件里，不在本次提交的数据结构内，样例书可随提交一起回滚）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest discover -s tests -q`；新增 / 改写 markers 测试：`place_type` 推导（city/sect/cave/island/其余）、地名兜底（含「血魔宗」不再 danger）、`nodes[].marker: "none"` 隐藏、非 `none` 报 error、`atlas.markers` 被忽略、JS / Python 配图推导对照；overrides `type` 测试：merge 套用人工 `type`、越界读取报错、`places.py write` 不把推导 `type` 写进 overrides、人工 `type` 不被 write 覆盖 | 双端符号与配图判定一致；旧字段不再触发校验错误；overrides 人工 `type` 持久生效；既有地图与地点测试全绿 | 通过：全量 `python -m unittest discover -s tests -q` 1177 tests OK；新增 / 改写 `test_map_two_scale`（GlyphTest 2 项）、`test_validate`（marker none / 非法 / 旧字段忽略 3 项）、`test_atlas_map.NodeMarkerAuditTest`（2 项）、`test_merge_io_contract`（3 项）、`test_place_types`（none 配图口径）；`test_map_skeleton` / `test_map_regen` fixture 同步 |
| 真实书回归 | 凡人 / 蛊真人 / fictional 跑 `validate.py`、`atlas_map.py audit`、`build.py`（蛊真人先跑 `places.py write` 回填 `type`）；fictional 复现 #86：`skeleton --apply` 后 `validate.py` 不再报 `atlas.markers`；重建 demo | 凡人符号不变（无 markers）；蛊真人按 `place_type` / 地名重新推导、无报错；fictional 校验通过 | 通过：凡人 validate 通过、audit 0 错误；蛊真人 `places.py write` 写回 435/521（75 未命中、11 L1 跳过），validate 通过、audit 0 错误；fictional 清理 6 条旧 markers 后 validate 通过并重建 `index.html`；fictional 临时副本 `skeleton --apply` 后 validate 通过（#86 不再复现）；demo 重建 |
| 真实渲染 | 无头 Chrome 打开凡人 / 蛊真人 / fictional 地图（主图 + 局部图 + `stampPolicy: all` 旧图标路径）截图与 DOM / 控制台检查 | 无 JS 报错；`none` 节点无符号；方 / 三角 / 菱 / 圆 / 点与 `place_type` 对应；局部图子地点符号正常 | 通过：无头 Chrome 打开三书地图视图，canvas 正常渲染、控制台 0 报错，截图见 `.tmp/marker-*.png`；局部图符号由 `test_map_two_scale.test_detail_glyph_uses_place_type_and_none` 覆盖；`stampPolicy: all` 旧图标路径由 node 测试覆盖 |
| 全量与发布门禁 | `release_check.py`、`sync_docs.py --check`、`sync_skills.py --check`、`sync_version.py --check`、`pack_skill.py` 重装复跑 | 全绿、版本与 skill 同步、skill 包可构建 | 通过：`release_check.py`（4.50.0）通过；`sync_docs` / `sync_skills` / `sync_version` 的 `--check` 全绿；`pack_skill` 解压 3.25 MiB / 164 文件（含 `paper-grain.svg`、`entity-tag-bio.svg`）；skill 副本构建凡人页面成功且产物无 `atlas.markers` |

## 7. 决策记录

- 2026-12-29：用户提出「markers 是否有必要保留（不考虑兼容旧数据）」，随后追问「为什么需要隐藏 none 和 danger」。核对代码与蛊真人数据后给出建议：能力保留、`atlas.markers` 下线收口到 `nodes[].marker`；默认符号由 `place_type` 推导、正则兜底；`none` 原用途已被双尺度取代，`danger` 为纯视觉。
- 2026-12-29：用户决定「保留none，移除danger，其他按照你的方案来，先写方案」。据此记录：`atlas.markers` 下线；`nodes[].marker` 唯一合法值 `none`；删除 `danger` 全链路；符号默认由 `places[].type` 推导 + 地名兜底。
- 2026-12-29：用户确认「保留 none」且随后要求 overrides 支持 `type`，`nodes[].marker` 只允许 `"none"`（手工类型纠正改走 overrides，不再恢复节点级枚举）；旧 `atlas.markers` 按「不考虑兼容旧数据」静默忽略、不报 warning、不迁移。
- 2026-12-29：`bug.md` #86 决断写回：随 `atlas.markers` 下线一并关闭（`skeleton` 无需清理逻辑）。
- 2026-12-29：用户追问「靠 place_type 能做到吗、place_type 在哪里」。核对：`places[].type` 存于 `atlas/places.json`，由分析期批次写入或 `places.py write` 回填（`places_taxonomy.type_place` 名称规则）。实测凡人 L3 根 181/270 已有 `type`、+81 可推，仅 8 个未知；蛊真人 0/521，跑 `write` 后 433/510 非 L1 可写回，与旧 markers 216 条仅 15 条不同（4 条为 `danger` 移除，其余多为 圣宫→sect、玄冰岛→island 这类纠正）。据此把 `places.py write` 写成出图前置，方案其余不变。
- 2026-12-29：用户追问名称规则看不出的地点能否由 agent 回写 `places.json`，随后决定「那让它支持 type 呗」。核对：`place_levels.overrides.json` 目前只支持 `level` / `branch` / `parent`，`type` 只来自批次，手改 `atlas/places.json` 会被 merge 冲掉。决定把 `type` 纳入 overrides（人工结论优先、脚本不回灌自动推导值、越界早停），作为符号推导兜底的手工纠正入口；`nodes[].marker` 仍只保留 `none`。
- 2026-12-29：用户确认「按照这个方案执行」。实现偏差：`_auto_stamp_w` 去掉未使用的 `atlas` 参数（3 处调用同步）；`places.py write` 在蛊真人上实际写回 435 条（比预估 433 多 2 条来自显式配图素材的 `place_type`）；其余按方案落地。
