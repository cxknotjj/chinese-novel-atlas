# 地图编排新增浏览器本地保存（刷新不重置）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-16 |
| 所属模块 | template |
| 需求来源 | 用户：「现在地图编排完刷新就重置了，提供一个保存按钮在编排按钮旁边」 |

## 1. 原始诉求

> 现在地图编排完刷新就重置了，提供一个保存按钮在编排按钮旁边

地图编排的拖动结果目前只在内存里，刷新页面即回到数据里的原始布局；用户需要显式保存，刷新后仍能保留本轮编排。

## 2. 目标与边界

**目标**

- 在「编排」按钮旁新增「保存」按钮；点击后把当前 `map_layout` 编排写入浏览器 localStorage，刷新页面自动恢复。
- 「重置」清除本浏览器保存的编排并重新载入；数据与产物文件不变。
- 与既有「导出 + `atlas_map.py apply-layout`」分工清晰：本地保存负责浏览器内刷新保留，导出 JSON 负责写回书目录。

**非目标**

- 不直接修改书目录 `spatial.json` / `atlas/spatial.json` / 构建出的 `index.html`（静态页无文件写权限，写回仍走导出 + apply-layout）。
- 不做跨浏览器/跨设备的云同步。
- 不改变普通视图视觉与已有编排拖动语义。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 编排结果只在内存 | 改前 `70-map-ui.js` 拖动只改 `MAP_LAYOUT` / `mapModel`；刷新后脚本重新从内联或 `atlas-web/spatial.js` 读取 `map_layout` | 刷新即回到原始布局 |
| 已有导出与写回 | `70-map-ui.js` 导出 JSON；`scripts/atlas_map.py apply-layout` 校验写回 | 浏览器内刷新保留需另加 localStorage |
| 单文件与 link 形态加载路径不同 | 单文件在脚本初始化时即有 `MAP_LAYOUT`；link 形态在 `refreshMapData()` 注入 spatial 后才有 | 两处都要尝试恢复本地保存 |
| 清空操作 | 原本「重置」仅 `location.reload()`；有本地保存后会重新恢复 | 重置必须同时清除本地保存 |

事实与推断：读码确认。

## 4. 方案

- `template/50-map-model.js`：
  - 新增 `mapStorageKey()`：`novel-atlas:map-layout:<title>:<analyzed_at>`，按书名与数据指纹隔离，数据更新后不误用旧布局。
  - 新增 `mapLayoutSnapshot()` / `mapApplySavedLayout(saved)`：保存 `nodes` / `regions` / `routes` / `terrain` / `atlas` / `political_regions` / `time_slices`；恢复时按 `place` 合并保存的节点坐标（当前数据新增、保存里没有的节点保持原样），其余字段覆盖。
  - `mapRestoreSavedLayout()` / `mapHasSavedLayout()` / `mapSaveLocalLayout()` / `mapClearLocalLayout()` 封装 localStorage 读写与失败兜底；`refreshMapData()` 和初始化末尾都调用恢复，单文件/link 形态均生效。
- `template/viewer.html`：编排按钮旁新增 `mapEditPersist`「保存」按钮；检查器提示更新为「保存到本浏览器；导出 JSON 用 apply-layout 写回」。
- `template/70-map-ui.js`：
  - `updateMapEditButtons()`：保存按钮仅在编排模式且 `mapDirty` 时可用；导出按钮在编排模式可用（不再要求 dirty）。
  - 保存：先 `bakeResolvedLayout()`，写 localStorage 成功后清除 dirty 并更新提示；localStorage 不可用时弹窗提示可改用导出。
  - 重置：若 dirty 或存在本地保存则确认，清除本地保存后重载。
  - 提示条在恢复本地保存时追加「已恢复本浏览器保存的编排」；导出 JSON 增加 `political_regions` 字段。
- `skills/novel-atlas/references/map.md` 同步保存/重置/导出说明；`CHANGELOG.md` 4.14.0 补一条。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 保存媒介 | 浏览器 localStorage | 静态页可刷新保留；无需服务端，刷新即恢复 | File System Access API 直接写文件 / 仅依赖导出 |
| 存储键 | 书名 + `analyzed_at` | 同书不同数据快照互不串；重建数据后旧布局不误套 | 仅书名（数据更新后旧布局污染） |
| 恢复策略 | 按节点 place 合并，其余字段覆盖 | 当前数据新增节点不丢，保存里的拖动结果生效 | 整份替换（新节点丢失） |
| 重置行为 | 确认后清除本地保存并重载 | 否则重载会再次恢复，重置失效 | 仅重载 |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、`template/70-map-ui.js`、`template/viewer.html`、`skills/novel-atlas/references/map.md`、skill 副本、`demo/index.html`、`CHANGELOG.md`。
- 保持不变：数据文件 `spatial.json` / `atlas/spatial.json` 的写入时机、CLI 行为、普通视图视觉、已有拖动规则。
- 主要风险：浏览器禁用 localStorage（如某些 `file://` 场景）→ 保存失败时明确弹窗并提示改用导出；`analyzed_at` 变化导致旧本地保存失效 → 符合数据隔离预期。
- 回滚：移除保存按钮与 localStorage 恢复逻辑即可；已存在的 localStorage 条目不影响页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 模型单测 | `python -m unittest tests.test_map_block_drag -v` | 保存快照恢复节点/区块、保留当前新增节点 | 通过：5 项全过 |
| 交互契约 | `python -m unittest tests.test_map_interaction -q` | 保存按钮与本地保存/恢复函数存在 | 通过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全部通过 | 通过：718 项全过 |
| 发布检查 | `python scripts/release_check.py`、`sync_version.py --check`、`sync_skills.py --check` | 通过（4.14.0） | 通过（指纹 `d5a877d970ee`） |
| demo 重建 | `build.py --book output\凡人修仙传 --delivery link --with-anomalies --out demo` | `demo/index.html` 更新、含保存按钮 | 通过 |

## 7. 决策记录

- 2026-12-16：用 localStorage 保存编排，按「书名 + `analyzed_at`」隔离；刷新自动恢复，重置清除本地保存。
- 2026-12-16：保存仅解决浏览器内刷新保留；写回书目录仍走导出 JSON + `atlas_map.py apply-layout`。
