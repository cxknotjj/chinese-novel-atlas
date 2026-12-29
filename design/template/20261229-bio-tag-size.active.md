# 生平牌匾在实体面板标题旁缩小：134×46 → 76×26

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-29 |
| 所属模块 | template |
| 需求来源 | 用户反馈：实体面板标题旁「生平」牌匾太大、不好看 |

## 1. 原始诉求

> 太大了，不好看

实体面板 `.ent-name` 标题字号 25px（文字块高 36px），右侧「生平」牌匾按 SVG 原比例 134×46、字号 26px 渲染，比标题本身还高、宽出 2.5 倍，视觉上压过名字。

## 2. 目标与边界

**目标**

- 实体面板标题旁的 `.ent-tag-bio` 缩到与 25px 标题协调的尺寸：`76×26`、字号 `15px`，保持牌匾 2.9:1 比例与现有叠字浮雕效果。
- 百科卡片上的 `52×18` 牌匾保持不变（比例与标题协调）。

**非目标**

- 不改牌匾 SVG 资产、文案、`has_bio` 判定与槽位机制。
- 不改其他辅助级徽标样式。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 面板牌匾比标题还高 | 无头 Chrome 实测：`.ent-name-text` 53×36（25px），`.ent-tag-bio` 134×46（26px） | 牌匾按原始 SVG 134×46 1:1 渲染，未随面板标题缩放 |
| 卡片牌匾比例协调 | `entitybriefs.feature.css` 中 `#wiki .card .n .ent-tag-bio` 为 52×18、字号 10px | 只需调面板级默认尺寸 |

## 4. 方案

`template/entitybriefs.feature.css` 的 `.ent-tag-bio` 基础尺寸从 `width: 134px; height: 46px; font-size: 26px;` 改为 `width: 76px; height: 26px; font-size: 15px;`（`76/26 ≈ 2.92`，与 SVG `134/46 ≈ 2.91` 同比例）；其余样式不变。卡片覆盖规则 `52×18 / 10px` 不动。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 面板牌匾尺寸 | `76×26`、字号 `15px` | 高度略高于标题文字块一半、与 25px 标题并排不抢主次；保持原牌匾比例 | 保持 134×46（用户反馈过大）；按卡片比例直接 52×18（面板里偏小） |

## 5. 影响范围、风险与回滚

- 影响：`template/entitybriefs.feature.css`、skill 副本 `skills/novel-atlas/template/viewer.css`（`sync_skills.py`）、`demo/`、`output/fictional/index.html` 及凡人 / 蛊真人页面重建。
- 保持不变：牌匾 SVG、DOM 结构、槽位机制、卡片尺寸。
- 风险：小尺寸下叠字浮雕阴影略重 → 发现：真实渲染截图 → 缓解：现有 `text-shadow` 1px 在本尺寸仍清晰，必要时只调阴影。
- 回滚：单文件回滚。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 真实渲染 | 无头 Chrome 打开 demo 百科，点开带生平的实体，截图对比 `.ent-name` 与牌匾尺寸 | 牌匾 76×26、字号 15px，与 25px 标题并排协调，无溢出 | 通过：demo 百科点开韩立面板，实测 `.ent-name-text` 53×36（25px）、`.ent-tag-bio` 76×26（15px），截图 `.tmp/bio-tag-before.png` / `bio-tag-after.png` 对比协调、无溢出、控制台 0 报错 |
| 全量与门禁 | `python -m unittest discover -s tests -q`、`release_check.py`、`sync_skills.py --check` | 全绿、skill 副本一致 | 通过：全量 `Ran 1178 tests ... OK`；`release_check.py`（4.50.0）通过；`sync_skills --check` 通过 |

## 7. 决策记录

- 2026-12-29：用户反馈面板「生平」牌匾太大；决定把 `.ent-tag-bio` 基础尺寸缩到 76×26 / 15px（卡片 52×18 不动），修订 `20261228-entity-tag-mechanism.active.md` 中「面板标题用 134×46 原比例」的尺寸结论，其余机制决策不变。
- 2026-12-29：后续文案改为「重要人物」（4 字），尺寸再次调整为面板 92×32 / 14px、卡片 58×20 / 9px，见 `design/template/20261229-bio-tag-label.active.md`；本文的 76×26 / 52×18 尺寸结论作废。
