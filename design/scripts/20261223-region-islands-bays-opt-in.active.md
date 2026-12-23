# 区块岛链与海湾改为按区域显式开启（缺省关闭）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-23 |
| 所属模块 | scripts |
| 需求来源 | 用户：「生成l1区块时，是否生成岛链和海湾应该交给ai决定吧，不如写入json中。现在固定l1都生成岛链和海湾不合理啊。你怎么看」；拍板：「1.默认关。 2.bays用布尔吧 按照这个写文档实现」 |

## 1. 原始诉求

> 生成l1区块时，是否生成岛链和海湾应该交给ai决定吧，不如写入json中。现在固定l1都生成岛链和海湾不合理啊。

当前 `map_organic.py` 生成有机底形时，所有 L1 区块都会挖海湾（2–3 个，视空间余量），并在主岛外生成离岸小岛链（`regions[].islands` 未写时 L1 默认 `true`）。这是「固定规则」而非语义判断：内陆大陆、荒漠、秘境/福地等没有海岸线的区块也被画出海湾与离岸岛链。用户要求把是否生成岛链与海湾交给 AI 读原文后写进 `spatial.json`，脚本缺省不再自动生成。

## 2. 目标与边界

**目标**

- 新增区域字段 `regions[].bays`（布尔）；`regions[].islands`（已有布尔）与 `regions[].bays` 都改为**显式开启（opt-in）**：未写或非布尔一律按关闭处理，**所有 level 统一**，不再按 L1/L2 给默认值。
- 两个开关对任意 level 的区域生效（L1、L2、手写子区域）：写了 `true` 就按 `span` 生成对应形态（岛链最多 4 片、海湾最多 3 个），写了 `false` 或缺省则不生成。
- CLI `map_organic.py` 保留 `--islands auto|on|off`，新增对称的 `--bays auto|on|off`（默认 `auto` = 读区域字段、缺省关闭；`on`/`off` 强制全部目标区块）。
- `audit` 校验 `regions[].bays` 必须是布尔；`contracts.py` 增加 `regions[].bays` 契约行并更新 `regions[].islands` 默认值说明。
- 现有书数据补显式 `islands: true` / `bays: true`（当前 L1 区块的形态即按这两个默认生成），保持底形不变；不重排、不重建页面。
- 文档（`map.md`、`schema-spatial.md`、`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`）与测试同步。

**非目标**

- 不自动判断地理语义（如按 `shape: sea` 推断开岛链/海湾）；是否开启完全由 AI/人写在数据里。
- 不改变主岛噪声、局部鼓包、最小宽高、L2 的 180 点与生成算法；只改变开关的来源与默认值。
- 不改 `skeleton` 生成的区域壳（仍只写 `id/name/shape/layer`，即缺省无岛链无海湾）；模型需要时在书根 `spatial.json` 的区域壳上补 `islands` / `bays`。
- 不替现有书逐块做地理语义取舍（本次只补显式 true 保持现状；要关掉某块再改对应字段重生成）。
- 不改前端渲染、`regions[].parts` 结构与其他字段契约。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| L1 岛链默认开启 | `organic.py:160-164`：`islands is None` 时读 `region.get("islands")`，非布尔则 `own_level == 1`；`apply_organic_layout` 又对非 L1 强制 `islands=False` | L1 未写字段也生成岛链；非 L1 即使写 `islands: true` 也会被覆盖为 False |
| L1 海湾无法控制 | `organic.py:175`：`bays is None` 时按 `span` 取 `max_bays`（2–3）；`apply_organic_layout` 只对非 L1 `opts.setdefault("bays", 0)`；CLI 只有 `--islands` | 没有 `regions[].bays` 字段与 `--bays` 开关，L1 永远挖海湾 |
| 现有数据无显式字段 | 蛊真人 40 个区域、凡人修仙传 31 个区域里 `islands`/`bays` 字段均为 0 个；蛊真人 12 个 L1 区域（含 5 个 `void` 福地/洞天、`r_ximo` 西漠等）全部带 3–5 片 `parts` | 改默认后不补字段，重跑 `--all` 会丢失现有岛链/海湾 |
| 现有测试按旧默认写 | `test_map_organic.py::test_island_chain_modes_default_to_l1_only` 断言 L1 默认有岛链；`test_bays_zero_removes_bays_and_keeps_180_points` 用 `bays=0` 对比「默认挖海湾」 | 需改为验证「缺省关闭 + 区域字段/参数开启」 |
| 契约块自动生成 | `map/contracts.py::render_markdown()` 生成 `schema-spatial.md` 契约速查；`cli_contract.render_markdown()` 生成 `cli-contract.md`；`test_contract_docs.py` 比对 | 改字段与 CLI 后需重新生成这两块 |

事实与推断：以上均已读码与统计数据确认；两项边界已由用户拍板（见第 4 节关键决策与第 7 节）。

## 4. 方案

1. **生成器 `organic.py::generate_region_organic`**
   - `islands=None`：读 `region.get("islands")`，是布尔就用它，否则 `False`；`islands=True/False` 强制。去掉 `own_level == 1` 默认。
   - `bays=None`：读 `region.get("bays")`，是布尔就用它，否则 `False`；开启时数量仍按 `span >= 34 → max_bays(3)`、否则 `min(max_bays, 2)` 计算。`bays=True/False` 强制开关（数量同公式）；传入整数仍按显式数量（兼容 `bays=0` 等既有调用）。
   - 更新函数 docstring（两个开关默认关闭、区域字段与参数优先级）。
2. **布局入口与重排**
   - `apply_organic_layout(..., islands=None, bays=None, ...)`：删除非 L1 的 `opts.setdefault("bays", 0)` 与 `islands=(islands if own_level(r) == 1 else False)` 特判，所有目标统一透传 `islands=islands, bays=bays`；非 L1 仍保留 `n_ang=180`。区域字段由 `generate_region_organic` 解析。
   - `regen.py::regenerate_map_layout(..., bays=None)` 透传给 `apply_organic_layout`。
3. **CLI `scripts/map_organic.py`**
   - 新增 `--bays {auto,on,off}`（默认 `auto`）；`--islands` 帮助改为「auto 按 `regions[].islands`（默认无）」。
   - `auto → None`、`on → True`、`off → False`，同时传给 `apply_organic_layout` 与 `_run_full` / `regenerate_map_layout`。
4. **审计与契约**
   - `audit.py` 对 `regions[].bays` 做与 `islands` 相同的布尔校验：非布尔报 `regions[i].bays 必须是布尔`。
   - `contracts.py`：`regions[].islands` 行改为「可选布尔；未写默认 `false`（所有 level 都需显式开启）；`--islands on/off` 可覆盖」，新增 `regions[].bays` 行（同口径，控制海湾）；重新生成 `schema-spatial.md` 契约速查与 `cli-contract.md`。
5. **文档**
   - `map.md` §3 固定有机底形段落：岛链与海湾均由 `regions[].islands` / `regions[].bays` 显式开启（缺省都关），`--islands` / `--bays auto|on|off` 可强制；§2 语义字段清单补一句区域壳可写 `islands`/`bays`。
   - `schema-spatial.md` 非契约段落中「岛链默认仅 L1 生成」「L2 不带岛链与海湾」改为「缺省关闭，区域字段显式开启」；`web-contract.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md` 同步。
   - `WORKFLOW.md` E2 模型输出补 `regions[]` 壳的 `islands` / `bays` 形态开关。
6. **现有书数据**
   - 给 `output/蛊真人/spatial.json`、`output/凡人修仙传/spatial.json` 的现有 L1 区域（有 `polygon` 的 `regions[]`）补 `"islands": true, "bays": true`（当前底形就是按旧默认生成的，显式化后重跑同种子结果不变），再跑 `atlas_map.py spatial-sync` 同步 `atlas/spatial.json` 与 manifest；不重排节点、不重建页面。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 缺省值 | **已定（用户）**：所有 level 一律默认关闭，显式 `true` 才生成 | 形态是语义判断；内陆/秘境不该被固定规则加上海湾与岛链 | 只把 L1 岛链默认改关；按 `shape`/`branch` 自动推断 |
| `bays` 字段类型 | **已定（用户）**：布尔，与 `islands` 对称 | 契约面小；数量由脚本按区域跨度决定 | 0–3 整数由 AI 指定数量 |
| 非 L1 能否开启 | 纳入：L1/L2/子区域一视同仁读区域字段 | 与「交给 AI 决定」一致；海外岛屿型 L2 也可能需要岛链 | 只允许 L1 开启 |
| 现有书迁移 | 补显式 `islands: true` / `bays: true` 保持现状 | 不改变已交付页面与 demo；语义取舍留待逐书编辑 | 直接按新默认重排（会丢失现有形态并重排节点） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/organic.py`、`map/regen.py`、`map/audit.py`、`map/contracts.py`、`scripts/map_organic.py`、`skills/novel-atlas/` 同步产物（`references/map.md`、`schema-spatial.md`、`cli-contract.md`、`web-contract.md`、`scripts/na_map_organic.py` 等）、`WORKFLOW.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、测试、两本本地书的 `spatial.json`。
- 保持不变：主岛噪声/海湾/岛链几何算法、`parts` 结构、局部鼓包、L2 180 点、`skeleton` 壳字段、前端渲染。
- 主要风险：
  - 旧数据未补字段就跑 `map_organic.py --all` → 岛链与海湾消失、形状变化；迁移已给两本现有书补显式 true，文档说明新书写法。
  - 非 L1 现在可被区域字段开启，若有旧数据误写 `islands: true` 会真的生成岛链（符合预期，旧数据实际无该字段）。
  - 忘记重新生成契约块/CLI 契约 → `test_contract_docs.py` 拦截。
- 回滚：回退代码与文档提交；数据只多了两个布尔字段，回退后旧默认规则忽略它们（旧代码读 `islands` 仅 L1 生效、`bays` 被忽略），不影响现有底形。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_atlas_map tests.test_contract_docs tests.test_validate tests.test_map_regen -q` | L1 缺省无岛链无海湾；`regions[].islands` / `bays` 为 true 时生成、false/缺省不生成；非 L1 写 true 也生效；`bays=True/False` 与整数参数；`--bays` 解析；audit 拒绝非布尔 `bays`；契约块与 CLI 契约一致 | 通过：连同 `test_docs_commands` 共 129 tests OK |
| 真实书回归 | 蛊真人、凡人修仙传补字段后 `atlas_map.py spatial-sync` + `audit`；另用临时副本验证「同种子重跑 `map_organic --all` 底形不变、去掉 flags 后岛链/海湾消失」 | 两本 `audit` 0 错误、无新增 warning；显式 true 重跑结果与现有底形一致；缺省关闭生效 | 通过：蛊真人 11 个、凡人 8 个 L1 区域补显式 true 后 `spatial-sync` 通过（`audit` 0 错误，警告仍为原有 3 / 6 条）；临时副本 `map_organic --all`（蛊真人 seed 2、凡人 seed 6）均「变更 0 区块」；去掉 `r_ximo` 的 `islands`/`bays` 后单区重生成 `parts` 变为 1（无岛链无海湾） |
| 全量测试 | `python -m unittest discover -s tests -q`（CI 模式） | 全绿 | 通过（CI 模式）：`CI=true GITHUB_ACTIONS=true` 下 Ran 947 tests OK（2 skipped） |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check` | 一致 | `sync_skills.py --check` OK（缺 0 / 旧 0 / 余 0）；`sync_version.py --check` OK（4.28.0） |

## 7. 决策记录

- 2026-12-23：用户提出 L1 区块是否生成岛链与海湾应交给 AI 决定并写入 JSON，固定 L1 都生成不合理。读码确认：岛链已有 `regions[].islands` 但 L1 未写默认 `true` 且非 L1 被强制 `False`；海湾没有数据字段，L1 永远按 `span` 挖 2–3 个。
- 2026-12-23 澄清（2 问，均按推荐项拍板）：
  1. 默认值 → **所有 level 一律默认关闭（opt-in）**；放弃只改 L1 默认。
  2. `bays` 类型 → **布尔**，与 `islands` 对称；放弃 0–3 整数。
- 2026-12-23：实现约定（未经另行确认）：现有蛊真人/凡人 L1 区域补显式 `islands: true` / `bays: true` 保持现有底形与页面不变，不重排；逐块地理语义取舍留待后续编辑。实现后临时副本实测两本同种子 `--all` 变更 0 区块，`spatial-sync` 通过。
