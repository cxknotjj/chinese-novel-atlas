# 地点语义类型驱动自动配图与素材清单 place_type

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「给地点加一个type字段，用来填写city，island，mountain等，按照当前的素材，写一个type类型，在 manifest.json 中，为每个素材添加一个 type 字段，agent 和脚本判断当前地点属于那个 type，然后从这个 type 下的素材随机挑选一张显示」；后续澄清「这个新字段只在 type: architecture 时出现，可以保留原 type，加一个 place_type」 |

## 1. 原始诉求

> 给地点增加语义类型字段（city、island、mountain 等），在素材清单里为可摆放素材声明对应的 `place_type`，由抽取 agent 或脚本判断地点类型，再从同类型素材中选一张显示。

背景：当前自动配图由 `atlasAutoStamp(n)` 按地名正则与 `atlasMarkerTypeOf` 硬编码决定素材，地名稍变就配不出图，也无法让同类型地点在多个素材间分布。素材清单的 `type` 表示素材类别（terrain / water / architecture / stamp / base / support），不能改作语义类型。

## 2. 目标与边界

**目标**

- `atlas-kit/manifest.json` 保留原 `type` 类别，为所有可摆放 web 素材新增 `place_type`；非可摆放素材（`base`、`type: support`、带 `role` 的支撑件）不写。
- `places[]` 新增可选字段 `type`，枚举与素材 `place_type` 一致：`city / town / village / market / sect / cave / pass / island / mountain / water`；L1 继续由 `branch` 表达。
- 前端自动配图优先按地点 `type` 从同 `place_type` 素材中按地点 id 确定性哈希挑选一张；显式 `atlas.stamps` 仍然优先；没有 `type` 或没有匹配素材时回退现有名称正则逻辑。
- 批次抽取规范、校验、lint、merge 同步支持 `places[].type`；新增 `place_types.py` 推断脚本，把 `places[].type` 回填到三本存量书的 `atlas/places.json`。

**非目标**

- 不改 manifest 既有 `type` 语义，不重命名 `type` 为 `category`。
- 不改变 `atlas.stamps` 显式条目结构、`stampPolicy`、`maxPerRegion` 与尺寸缩放公式。
- 不改 L1 的 `branch` 枚举，不为 L1 增加 continent / ocean / realm 类型。
- 不自动改写存量书的显式 stamp 数据；只回填 `places[].type`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 自动配图由硬编码名称规则决定 | `template/60-map-surface.js:71-104` 的 `ATLAS_AUTO_STAMP` / `atlasAutoStamp` | 新地名或非城/宗门/秘境类地点配不出图 |
| 素材清单只有素材类别 | `atlas-kit/manifest.json` 的 `type` 为 terrain/water/architecture/stamp/base/support | 无法从清单驱动「地点语义 → 素材」选择 |
| 地点数据没有语义类型字段 | `scripts/novel_atlas/contracts.py` places 字段表、`output/*/atlas/places.json` | 需要新增可选字段并兼容旧书 |
| 显式 stamp 已覆盖部分地点 | `output/蛊真人/atlas/spatial.json` 18 条、`output/fictional/atlas/spatial.json` 3 条 attach | 回填时应尊重作者显式配图素材的 `place_type` |

事实与推断：

- 现有 `ATLAS_AUTO_STAMP` 的宽度在 3.0–4.2，新增按类型选图沿用同档位。
- 三本书的地点名称以中文后缀为主，名称规则可覆盖大部分 L2–L4 地点；未命中时保持 `type` 为空并回退旧逻辑。

## 4. 方案

1. `atlas-kit/manifest.json`：为 15 个可摆放素材新增 `place_type`（mountain / water / sect / city / pass / cave / village / market / island / town），由 `scripts/sync_skills.py` 同步到 skill 副本。
2. `scripts/novel_atlas/enums.py`：新增 `PLACE_TYPES` 枚举（唯一来源）。
3. `scripts/novel_atlas/contracts.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/*`：声明并说明 `places[].type`，同步生成契约块。
4. `scripts/novel_atlas/merge/places.py`：同名地点归并时补 `type`；`validate/places.py` 校验枚举；`lint.py` 新增 `place_type_invalid` 并登记 `diagnostics.py`。
5. `scripts/novel_atlas/places_taxonomy.py`：新增 `type_place(name)` 名称 → 语义类型规则；`scripts/novel_atlas/places/place_types.py` 实现显式 stamp 优先 + 名称推断；`scripts/place_types.py` 提供 `check` / `write` 子命令并注册到 `schema.py`。
6. `template/60-map-surface.js`：`ATLAS_STAMPS` 保留 `place_type`，构建按类型分组的素材池；`atlasAutoStamp` 先读 `n.ref.type`，按 `atlasHash(n.id) % 池长度` 选素材，宽度按 `ATLAS_PLACE_TYPE_W`；无类型时回退原逻辑。
7. 文档：`references/schema.md`、`place-taxonomy.md`、`schema-spatial.md`、`web-contract.md`、`analyze.md`、`cli-contract.md`、`error-codes.md`、`docs/ARCHITECTURE.md` 同步。
8. 数据回填：对 `output/fictional`、`output/凡人修仙传`、`output/蛊真人` 运行 `place_types.py write`，更新各书 `atlas/manifest.json` 校验和并重建页面。
9. 测试：manifest 完整性、类型规则、校验/lint 错误码、merge 补字段、推断脚本写回、前端按类型确定性选图与回退。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| manifest 字段 | 保留 `type` 类别，新增 `place_type` | 不破坏既有按 `type` 取素材的代码与契约 | 把旧 `type` 改名 `category` |
| `place_type` 范围 | 所有可摆放素材都加 | 山脉/水体等景物也能被地点类型选中 | 只给 `type: architecture` 加 |
| 地点字段 | 顶层 `places[].type`，可选 | 与 level/branch 同级，抽取/校验/前端读取直接 | 塞进 `attrs` 或复用 `atlas.markers` |
| L1 类型 | 不填，继续用 `branch` | continent/ocean/realm 与素材类型不是一套枚举 | 把三种 L1 并入 `PLACE_TYPES` |
| 随机方式 | 按地点 id 确定性哈希 | 同一地点每次打开/重建保持同一张，刷新不闪变 | 每次渲染随机 / 顺序取第一张 |
| 显式优先 | `atlas.stamps[].attach` 优先 | 作者手工配图不能被自动规则覆盖 | 自动类型覆盖显式 |
| 存量数据 | 新增推断脚本回填三本书 | 与抽取规范一致，后续 merge 可重跑 | 只改文档不回填 |

## 5. 影响范围、风险与回滚

- 影响：`atlas-kit/manifest.json`、`scripts/novel_atlas/{enums,contracts,diagnostics,lint,places_taxonomy}.py`、`scripts/novel_atlas/merge/places.py`、`scripts/novel_atlas/validate/places.py`、新增 `scripts/place_types.py` 与 `scripts/novel_atlas/places/place_types.py`、`template/60-map-surface.js`、`skills/novel-atlas/` 同步产物、`scripts/batch_template.md`、`references/*`、`docs/ARCHITECTURE.md`、三本 `output/*/atlas/places.json` 与 `manifest.json`、`demo/index.html`。
- 保持不变：manifest 原 `type`、显式 stamp 结构、`stampPolicy`、尺寸缩放、`branch` 枚举。
- 主要风险：名称规则误判导致配图语义不符 → 规则按后缀优先并保留旧逻辑回退；前端与清单类型枚举漂移 → 测试比对 `PLACE_TYPES` 与 manifest、JS 宽度表；回填破坏切片校验和 → 复用 `write_atlas` 原子写并跑 `validate`。
- 回滚：revert 对应提交即可；回填数据可由批次重跑 `merge` 或重新运行脚本恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_place_types tests.test_contract_docs tests.test_parser_reflection -q` | manifest/枚举/校验/推断/前端选图断言通过 | 通过：新增 11 项测试全绿，覆盖 manifest 可摆放素材 `place_type` 完整性、`type_place` 规则、merge 补字段、validate/lint 越界、`place_types.py` 写回与幂等、node harness 按 id 确定性选图与回退 |
| 文档门禁 | `python -m unittest tests.test_contract_docs -q` | 生成契约块与文档一致 | 通过：`schema.md` / `error-codes.md` / `cli-contract.md` / `schema-spatial.md` 重新生成后一致 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 869 tests in 58.269s, OK (skipped=1)` |
| 真实书回归 | 对三本书跑 `place_types.py write`、`validate.py`、`build.py` | 校验 0 error，页面重建成功 | 通过：fictional 写回 4 / 未命中 1；凡人写回 182 / 未命中 32；蛊真人写回 435 / 未命中 76；三本 validate 均通过（仅既有 warning），页面重建成功；demo 按 `--delivery link --with-anomalies --bg-image` 重建 602.1 KB |
| 同步校验 | `python scripts/sync_skills.py` 后 `--check`、`sync_version.py --check` | 缺 0 · 旧 0 · 余 0 | 通过：指纹 `6a452609c61d`，版本标记 4.19.0 一致 |
| 技能包体积 | `python scripts/pack_skill.py --out <tmp>` | 解压后 ≤ 3 MiB | 通过：压缩 1.85 MB，解压 2.88 MiB，148 个文件 |

## 7. 决策记录

- 2026-12-19：用户澄清 manifest 保留原 `type`，新增 `place_type`；并在确认问题中选择「所有可摆放素材都加」。
- 2026-12-19：用户此前确认地点字段用 `places[].type`、按地点 id 固定随机、更新抽取规范并写推断脚本回填三本存量书。
- 2026-12-19：实现方案确定：L1 不填 type（用 branch）；显式 stamp 优先；无类型回退旧名称规则；新脚本 `place_types.py` 负责回填。
- 2026-12-19：实现偏离——首轮回填发现「风都国」「溪州」「海神祭广场」等被包含词误判；在 `places_taxonomy.py` 增加中性后缀（国/州/盟/界壁/世界/场/路/道/阵/天/地/石/木等）先于包含词拦截，并移除 cave 的「遗址」后缀，使「义天山遗址」归为 mountain；重新回填三本书。
- 2026-12-19：数据回填以显式 `atlas.stamps[].attach` 素材的 `place_type` 为最高优先级（如蛊真人 18 条显式配图地点、虚构样例 3 条），因此 `青茅山`=village、`石林`=cave、`越京城`=sect 等按作者配图意图保留。
