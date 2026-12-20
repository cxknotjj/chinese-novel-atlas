# 区块生成支持有/无岛链两种形态

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户原话：「关于区块生成的方法，设置成可以生成两种区块，一种有岛链，一种没有。岛链默认只有l1才拥有。」 |

## 1. 原始诉求

> 关于区块生成的方法，设置成可以生成两种区块，一种有岛链，一种没有。岛链默认只有l1才拥有。

当前 `map_organic.py` 对所有目标区块（包括南疆子区域青茅山）都会尝试生成离岸小岛并写入 `parts`。用户要求生成器支持「有岛链 / 无岛链」两种区块，并默认只有 L1 区块拥有岛链。

## 2. 目标与边界

**目标**

- 有机底形生成器支持两种形态：带岛链（`parts` 主岛 + 离岸小岛）与不带岛链（`parts` 只有主岛）。
- 默认规则：按区域对应地点的地理层级判断，**只有 L1 默认生成岛链**；L2/L3 等子区域默认不生成岛链。
- 支持显式选择：
  - 区域数据可选字段 `regions[].islands`（布尔）：`false` 关闭、`true` 开启，覆盖层级默认；
  - 生成函数参数 `islands=None|True|False` 与 CLI `map_organic.py --islands auto|on|off`（`auto` 按区域字段/层级，`on`/`off` 强制全部目标）。
- 蛊真人重新生成后，青茅山（L3 子区域）不再带离岸小岛；L1 区块的岛链保持原样（西漠因空间紧张可仍只有主岛）。
- 渲染、局部鼓包、审计与 `parts` 契约不变。

**非目标**

- 不改变主岛轮廓、海湾、局部鼓包与 L2 像素场算法。
- 不强制禁止非 L1 区块手工在数据里保留 `parts` 多片；本次只约束生成器默认行为。
- 不修改其他书的数据（凡人/fictional 无有机 `parts`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 当前所有目标区块都会生成岛链 | `organic.py::generate_region_organic` 固定 `islands_n = max_islands if span >= 34 else min(max_islands, 2)` | 需要按层级/选项控制 `islands_n` |
| 青茅山带离岸小岛 | 蛊真人 `spatial.json` 中 `r_qingmaoshan` 的 `parts` 长度为 3（主岛 + 2 小岛）；其 `layer` 为 `p_nanjiang` 但区域名解析到 `p_qingmaoshan`（level 3） | 默认规则应判区域自己的地点层级，而非 `layer` 层级 |
| L1 区块已各自有岛链 | 南疆 5 片、东海 3 片、北原 3 片、中洲 3 片、西漠 1 片 | L1 默认保留岛链生成，无需改主岛逻辑 |

事实与推断：`generate_region_organic` 已通过 `_region_place` 解析 own 地点，可直接用 `own.get("level") == 1` 作为默认开关。

## 4. 方案

1. **生成器**（`scripts/novel_atlas/map/organic.py`）：
   - `generate_region_organic(..., islands=None)`：`None` 时读 `region.get("islands")`，未写则 `own.level == 1`；`True/False` 强制；
   - 关闭岛链时 `islands_n = 0`，跳过小岛生成循环，`parts` 仍写 `[{"polygon": main_ring}]`（保持现有 `parts` 结构与渲染/重叠契约）；
   - 将 `own_level` 提前复用给最小宽高判断。
2. **布局入口与 CLI**（`organic.py::apply_organic_layout`、`scripts/map_organic.py`）：
   - `apply_organic_layout(..., islands=None)` 透传；
   - CLI 新增 `--islands {auto,on,off}`，默认 `auto`；`on/off` 覆盖所有目标区块。
3. **审计与契约**：
   - `contracts.py` 新增 `regions[].islands` 契约行（可选布尔；默认按层级，仅 L1 开启），生成到 `schema-spatial.md`；
   - `audit.py` 校验 `regions[].islands` 必须是布尔。
4. **数据**：重新运行 `map_organic.py --book output/蛊真人`（auto），验证青茅山 `parts` 变为 1、L1 岛链不变；merge → validate → audit → 重建页面。
5. **测试与文档**：新增 L1 默认有岛链、非 L1 默认无岛链、`regions[].islands` 覆盖、函数/CLI 强制开关测试；同步 `map.md`、`schema-spatial.md`、`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 两种形态的表示 | 同一生成器输出 `parts` 主岛（+ 可选岛链）；`islands` 控制是否生成小岛 | 渲染/重叠/包含已统一按 `parts` 处理，无需第二套几何 | 无岛链时省略 `parts`（会让非 L1 走圆角路径，形状与渲染口径变化） |
| 默认规则 | 区域对应地点的 `level == 1` 才有岛链 | 用户原话「岛链默认只有 l1 才拥有」；青茅山 own level 3 不再带岛 | 按 `layer` 层级判断（青茅山 layer 为 L1，会误判） |
| 显式开关 | 区域字段 `regions[].islands` + 函数参数 + CLI `--islands auto|on|off` | 既可在数据里逐区控制，也可批量强制；不改已有数据的默认行为 | 只加 CLI 全局开关（无法逐区控制）；只加数据字段（批量生成不便） |
| 无岛链时 `parts` | 仍写 `[{"polygon": main_ring}]` | 与现有西漠 `parts:1` 一致，保持「有 parts 不再圆角」与审计校验 | 不写 `parts`（需改多处渲染/审计分支） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/{organic,contracts,audit}.py`、`scripts/map_organic.py`、skill 同步产物；`skills/novel-atlas/references/{map,schema-spatial}.md`、`docs/{功能文档,ARCHITECTURE}.md`、`CHANGELOG.md`；`tests/test_map_organic.py`、`tests/test_atlas_map.py` 等；蛊真人 `spatial.json`、`atlas/` 与页面重建。
- 风险：青茅山去掉岛链后，其小岛原先可能参与避让/重叠；重新生成后需审计确认 0 重叠 0 越界。旧数据没有 `islands` 字段时按层级默认，无需迁移。
- 回滚：revert 本次提交并恢复蛊真人 `spatial.json` 备份/上一提交数据。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_atlas_map tests.test_contract_docs -q` | 默认 L1 有岛链、非 L1 无岛链、字段/函数/CLI 覆盖与审计布尔校验通过 | 通过：`Ran 33 tests ... OK`；新增默认 L1/非 L1 岛链、`regions[].islands` 覆盖、函数参数强制开关、`apply_organic_layout(islands=False)` 与审计布尔校验测试 |
| 真实书回归 | `map_organic.py --book output/蛊真人` → merge → validate → audit → build | 青茅山 `parts=1`、L1 岛链保持；审计 0 错误 3 警告、0 重叠 0 越界 | 通过：青茅山 `parts` 3→1，南疆 5/东海 3/北原 3/中洲 3/西漠 1 保持不变；validate 通过；audit 0 错误 3 警告（仅显式 attach），0 重叠 0 越界；蛊真人页面 6,477,786 bytes 重建成功 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 891 tests in 52.349s, OK (skipped=1)` |
| 同步 / 重装 | `sync_skills.py --check`、`sync_version.py --check` | 一致可用 | 通过：`sync_skills.py --check` 指纹 `384c7f933bb4`；`sync_version.py --check` 4.20.0 一致 |

## 7. 决策记录

- 2026-12-20：用户要求区块生成支持有/无岛链两种形态，岛链默认只有 L1 拥有；采用「区域字段 `regions[].islands` + 函数参数 + CLI `--islands auto|on|off`」，默认按区域自身地点层级判断，仅 L1 开启。
- 2026-12-20：无岛链时 `parts` 仍写 `[{"polygon": main_ring}]`，保持现有「有 parts 不再圆角」与渲染/重叠/包含契约；`regions[].islands` 只作为生成输入保留在数据里，不改变运行时几何规则。
- 2026-12-20：蛊真人按默认 `auto` 重新生成，青茅山（own level 3，`layer` 仍为 `p_nanjiang`）去掉 2 个离岸小岛，证明默认按区域自身地点层级而非 `layer` 层级判断。
