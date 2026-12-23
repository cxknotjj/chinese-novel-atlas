# map_layout 只写语义：几何由脚本补齐，spatial 双份写回收口

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-22 |
| 所属模块 | scripts |
| 需求来源 | 用户：「检查一下整个skill流程中还有没有类似能够由脚本执行的工作，结果却需要模型手写的」「可以，按你说的来」（合并排查结论第 1 点几何字段与第 2 点双份 spatial 同步） |

## 1. 原始诉求

排查 skill 全流程后确认两处「脚本能算、却让模型手写」的浪费，用户同意合并出一份方案：

1. `map_layout` 里多个几何字段目前被 schema / audit / validate 要求模型手写，但 `map_organic.py --all` 紧接着就会用 `regen` 重算覆盖：`political_regions[].polygon/label_at`、`terrain.ridges/rivers[].points`、`lakes[].polygon`、自由 `atlas.stamps[].x/y`、`regions[].polygon`、`routes[].curve`。
2. `spatial.json` 有书根与 `atlas/` 两份：`merge.py` 只读书根 `spatial.json`，而 `map.md` 第 2 节让模型写 `atlas/spatial.json`。模型只改 atlas 后重跑 merge 会被根文件覆盖；只改根文件页面（读 atlas）不更新。只有 `map_organic --all` / `apply-layout`（以及计划中的 `skeleton`）会同时写两份。

本方案与 `design/scripts/20261222-map-layout-skeleton.wip.md` 配套：骨架方案管节点清单，本方案管其余几何字段与写回路径。

## 2. 目标与边界

**目标**

- 模型在 `map_layout` 里只写**语义字段**：`political_regions` 的 `org/name/layer/places/color/opacity`、`terrain` 条目的 `name/region/width`、自由 `stamps` 的 `asset/layer/w/opacity`、`routes` 的 `s/t/kind/id/label`、`time_slices`、`atlas` 自定义项；几何坐标不再必填，由 `regen`/`organic` 在 `map_organic.py --all` 时生成。
- `audit` 与 `validate` 对「可推导但尚未生成」的几何给 warning（不阻断），生成后自然消失；手写了几何的仍按原规则校验。
- 书根 `spatial.json` 成为唯一编辑源；`atlas/spatial.json` 视为产物；新增脚本入口统一写回两份 + manifest 切片，文档禁止手改 `atlas/spatial.json`。
- `skeleton` 同时生成 `atlas` 的默认视觉字段（`title`/`note`/`seal`/`compass`/`disclaimer`/`titleByLayer`），模型只写自定义部分。

**非目标**

- 不改 `regen`/`organic` 的生成算法与输出（只复用它们已有的补几何行为）。
- 不自动生成语义条目本身：`terrain` 写哪些山/河、`routes` 连哪两地、`political_regions` 归属哪些地点、显式 `stamps`、`time_slices` 仍由模型/人决定。
- 不删手写几何的支持：模型或人显式写了几何时仍校验、仍可用（`--all` 会重算覆盖，属既有行为）。
- 不改 `merge.py` 读根 `spatial.json` 的行为，不改前端渲染（前端对缺几何条目已跳过）。
- 不改批次模板里的 `foreshadows.status` / `chapters.words`（排查第 4 点，另行处理）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 势力面多边形被重算 | `audit.py:416` 要求 `political_regions[].polygon` ≥3 点；`regen.py:533 _layout_political` 按 `places` 节点凸包外扩 3 重写 `polygon`/`label_at` | 模型只需写 `places` 等语义，几何由 regen 生成 |
| 地形几何被重算 | `audit.py:512`、`validate/places.py:291,308` 要求 `points`/`polygon`；`regen.py:472 _layout_terrain` 按 `region` 或名称匹配重采样，找不到时 `_terrain_region` 兜底随机选一个有效 region | 模型只需写 `name/region/width`，几何由 regen 生成 |
| 自由 stamp 坐标被重算 | `audit.py:614`、`validate/places.py:421` 要求无 `attach` 时必填 `x/y`；`regen.py:553 _layout_free_stamps` 按 `layer` 在区域内撒点覆盖 `x/y` | 有 `layer` 时 `x/y` 可缺省 |
| 手写区域面被覆盖 | `organic.py::apply_organic_layout` 的 targets 含 `not r.get("polygon")` 的区域，由 `generate_region_organic` 生成底形；`_ensure_l1_regions`/`_ensure_l2_regions` 自动补 L1/L2 壳 | 模型可以不写 `regions`（L1/L2 全自动）；手写子区域只写 `id/name/shape/layer` 壳 |
| 路线曲线已可选 | schema「`curve` 可选；无则自动弧度」；`regen.py:509 _layout_routes` 重算 `curve` | 仅文档澄清，无需改校验 |
| 前端已容错缺几何 | `60-map-surface.js:404,447,531,659`、`68-map-scene.js:107,293` 对 `polygon/points` 长度 <3/<2 直接 `return` | 缺几何不会报错，只是该条暂不画 |
| 双份 spatial 不对称 | `merge/spatial.py:23 load_spatial` 只读 `<book>/spatial.json`；`build`/`atlas_map audit` 读 `atlas/spatial.json`；`map.md:37` 让写 `atlas/spatial.json` | 必须收口到「根文件唯一编辑源 + 脚本写两份」 |
| 现有双写逻辑分散 | `map_organic.py::_run_full`、`atlas_map.py::cmd_apply_layout` 各自拼写回逻辑；`skeleton` 计划再写一份 | 抽公共 helper 统一写两份 + manifest |

事实与推断：以上均已读码确认；关键决策已全部拍板（见第 4 节与第 7 节）。

## 4. 方案

1. **几何字段缺省化（`audit.py` + `validate/places.py`）**
   - `political_regions[]`：`polygon`/`label_at` 改为可选；`places` 非空且至少一个地点有节点（`nodes` 可定位）时缺省给 warning「几何将由 map_organic --all 生成」；`places` 为空/无节点且无 `polygon` 时仍报 error。写了几何仍按原规则校验范围。
   - `terrain.ridges/rivers[]` 的 `points`、`lakes[]` 的 `polygon`：可选；缺省给 warning；有值仍校验点数与坐标。`region` 仍校验是否存在。
   - 自由 `atlas.stamps[]`（无 `attach`）：允许 `attach` 或 `(x,y)` 或 `layer` 三者其一；只有 `layer` 时缺省 `x/y` 给 warning；三者皆无仍 error。
   - `regions[]`：`polygon` 可选；`layer` 能解析到 L1/L2（或 `name` 指向层内子地点）时缺省给 warning「几何将由 map_organic --all 生成」；解析不到仍 error。`parts` 若写了仍校验。
   - 缺省 warning 文案统一含「将由 map_organic.py --all 生成」；`map_organic --all` 生成几何后再 audit 不应再有这些 warning。
2. **`spatial.json` 双份写回收口**
   - 抽公共 helper（如 `map/context.py` 或新 `map/spatial_io.py`）：`write_spatial(book, *, relations, layout, root_doc=None)` —— 原子写书根 `spatial.json`（保留根文档的 `meta`/`places`/`spatial_relations`）与 `atlas/spatial.json`（`{spatial_relations, map_layout}`），并更新 `atlas/manifest.json` 的 spatial 切片 `count`/`sha256`。`map_organic.py::_run_full`、`atlas_map.py::cmd_apply_layout`、计划中的 `skeleton` 都改用它。
   - 新增 `atlas_map.py spatial-sync --book <书目录> [--build]`：读书根 `spatial.json`（唯一编辑源），用 `audit_data` + `validate` 校验（缺几何 warning 允许通过），原子写 `atlas/spatial.json` + manifest 切片；`--build` 顺带重建页面。校验失败不改任何文件。用于「模型补完语义字段后、不想重排坐标、只想同步页面」的场景。
   - 文档（`map.md` 第 2 节、`SKILL.md` 数据不对时改哪里）统一口径：**只编辑书根 `spatial.json`，不手改 `atlas/spatial.json`**；写回走 `spatial-sync` / `map_organic --all` / `apply-layout` / `skeleton`。`merge.py` 行为不变（继续读根文件）。
3. **`skeleton` 顺带生成 `atlas` 默认视觉字段**
   - 在骨架方案基础上：`atlas.title`（`meta.title` + 竖排）、`note` 标准免责、`seal`（书名首字，省略 x/y 自动落位）、`compass`/`disclaimer` 缺省、`titleByLayer` 默认取层名；模型只写自定义（`sealCh`、`stamps`、`stampPolicy`、`markers` 等）。已有 `atlas` 字段的重建模式不覆盖。
4. **文档与契约**
   - `schema-spatial.md`：`political_regions[].polygon`、`terrain` 的 `points/polygon`、自由 `stamps` 的 `x/y`、`regions[].polygon` 标为「可选；缺省由 `map_organic.py --all` 生成」；`map.md` §2 改为「只写语义字段」清单；`web-contract.md` 同步。
   - `contracts.py` 契约行同步（`render_markdown()` 重新生成 `schema-spatial.md` 契约块）。
5. **测试**
   - `audit`/`validate`：缺省几何 → warning（不是 error）；写错几何 → error；`map_organic --all` 后 warning 消失且几何被填上；无 `places` 的势力面缺 polygon → error；无 `attach/x/y/layer` 的 stamp → error。
   - `spatial-sync`：写两份 + manifest 一致；校验失败不改文件；幂等；根文件改动后同步到 atlas。
   - 真实书：凡人 `skeleton --apply` → 手写最小语义字段（不写几何）→ `spatial-sync` 校验通过（warning）→ `map_organic --seed <seed> --all` → `audit` 无几何类 warning → 重建 demo。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 缺省几何的校验级别 | **已定（用户）**：warning 不阻断；`map_organic --all` 后自动消失 | 模型补语义后可先 `spatial-sync` 校验预览；旧书不受影响 | error；静默允许 |
| 双份同步入口 | **已定（用户）**：新增 `atlas_map.py spatial-sync` + 公共 `write_spatial` helper | 不重排也能把根文件同步到 atlas/页面；所有写路径收口 | 只靠 `map_organic --all` / `merge.py`；audit 直接读根文件 |
| `regions` 是否也缺省 | **已定（用户）**：纳入，L1/L2 全自动；手写子区域只写 `id/name/shape/layer` 壳 | 与骨架方案一致；有机底形由脚本生成 | 只 L1/L2 自动、子区域手写；保持手写 polygon |
| 默认 `atlas` 字段范围 | **已定（用户）**：title/note/seal/compass/disclaimer/titleByLayer 默认由 skeleton 生成，重建模式不覆盖已有 atlas | 减少模型手写默认值；自定义仍可覆盖 | 只做几何与同步 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/audit.py`、`scripts/novel_atlas/validate/places.py`、`scripts/novel_atlas/map/contracts.py`、`scripts/atlas_map.py`（`spatial-sync` + `apply-layout` 改用 helper）、`scripts/map_organic.py`（写回改 helper）、`scripts/novel_atlas/map/skeleton.py`（默认 atlas，与骨架方案同一实现）、`skills/novel-atlas/references/map.md` / `schema-spatial.md` / `web-contract.md`、测试。
- 保持不变：`regen`/`organic` 算法、`merge.py` 读根文件、前端渲染、已手写几何的校验口径。
- 主要风险：
  - 旧流程（模型手写几何）仍会通过，不会变严；新流程缺几何时 audit 多几条 warning，跑 `--all` 后消失。
  - 模型漏写 `places` 的势力面 / 无 `layer` 的全局自由 stamp 仍会被 error 拦下，需要保留手写几何或补语义字段。
  - `spatial-sync` 与 `merge.py` 并发写 manifest 的竞态 → 都是单进程串行调用；`write_spatial` 原子替换。
- 回滚：代码回退到上一提交；文档与测试同步回退；不涉及数据迁移（蛊真人/凡人现有几何不受影响）。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_atlas_map tests.test_validate tests.test_map_regen tests.test_map_organic tests.test_contract_docs -q` | 缺几何 warning、写错 error、生成后 warning 消失、spatial-sync 双写 + manifest、校验失败不写盘 | 通过：Ran 122 tests OK |
| 真实书回归 | 凡人：`skeleton --apply` → 最小语义字段（无几何）→ `spatial-sync` → `map_organic --all` → `audit` / 重建 demo；蛊真人 `audit` 无新增 warning | 几何类 warning 生成后消失；demo 正常；蛊真人布局不变 | 通过：凡人 217 节点 / 31 区块，`audit` 0 错误 6 警告、无几何/覆盖 warning；蛊真人 513 节点 / 40 区块、`audit` 0 错误 3 警告（与改造前一致），数据未动；demo 于 `a89aaa6` 重建 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过（CI 模式）：`CI=true GITHUB_ACTIONS=true` 下 Ran 944 tests OK（2 skipped）；本地不带 CI 时 3 项 3 MiB 体积检查失败（skill 3.01 MiB，超 11275 字节；`test_pack_skill` ×2、`test_release_check`），按 `45521f2` 该检查仅本地执行、CI 跳过 |
| 同步 / 检查 | `sync_skills.py --check`、`sync_version.py --check`、`pack_skill` 体积 | 一致且在 3 MiB 内 | `sync_skills.py --check` OK（缺 0 / 旧 0 / 余 0）；`sync_version.py --check` OK（4.27.0）；`pack_skill` 本地 3.01 MiB 超 3 MiB 上限 11275 字节（CI 跳过，未再压缩素材） |

## 7. 决策记录

- 2026-12-22：用户要求检查 skill 全流程里「脚本能做却让模型手写」的工作；排查出 map_layout 几何字段被 `regen` 覆盖、spatial 双份写回不对称、atlas 默认字段、批次模板少量派生字段。
- 2026-12-22：用户同意把第 1 点（几何字段脚本化）与第 2 点（双份 spatial 同步）合并出方案。
- 2026-12-22 grill 第 1 轮（4 问，均按推荐项拍板）：
  1. 缺省几何校验 → **warning 不阻断**（`map_organic --all` 后消失）；放弃 error、静默允许。
  2. 双份同步 → **新增 `atlas_map.py spatial-sync` + 公共 `write_spatial` helper**；放弃只靠 `map_organic`/`merge`、audit 直接读根文件。
  3. `regions` → **纳入缺省**，L1/L2 全自动、子区域只写壳；放弃只自动 L1/L2、保持手写 polygon。
  4. 默认 `atlas` → **一起由 skeleton 生成**（重建模式不覆盖已有 atlas）；放弃只做几何与同步。
- 2026-12-23：收尾同步 `map.md` §1/§2/§2.6/§2.7/§4 与「不要做」口径、`WORKFLOW.md` 去掉 `spatial-sync` 的「计划」标注；版本升至 4.27.0 并在 `CHANGELOG.md` 补记双份写回与缺省几何。
