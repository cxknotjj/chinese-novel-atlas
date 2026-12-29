# 生平牌匾标签文案改为「重要人物」，按 4 字重调牌匾尺寸

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-29 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-29：「把文字生平改成重要人物」 |

## 1. 原始诉求

> 把文字生平改成重要人物

`has_bio` 牌匾叠字由 2 字「生平」改为 4 字「重要人物」。2 字尺寸（面板 76×26 / 15px、卡片 52×18 / 10px）按 4 字会顶到牌匾内纹边（实测文字 71px 宽 / 牌匾内框约 65px；卡片 47px / 内框约 44px），需同步放大牌匾并收紧字距。

## 2. 目标与边界

**目标**

- `template/05-entity-tags.js` 的 `has_bio` 文本改为「重要人物」，`title` 说明不变。
- 面板牌匾改为 `92×32` / `14px`，卡片牌匾改为 `58×20` / `9px`，字距 `letter-spacing` / `text-indent` 由 `.14em` 收到 `.08em`，4 字完整落在牌匾内纹内。
- 文档（`web-contract.md` / `brief.md` / `template/README.md`）同步文案。

**非目标**

- 不改牌匾 SVG、判定逻辑、槽位、面板「生平」时间轴区标题（那是分区名，不是标签）。
- 不改其他徽标样式与卡片布局。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 4 字会顶边 | 只改文案后实测：面板文字 71px / 牌匾 76px、卡片文字 47px / 牌匾 52px | 需按 4 字放大牌匾、收紧字距 |
| 文案定义位置 | `template/05-entity-tags.js:37` `has_bio` 的 `match` 返回字面量 | 改这一处即可，DOM 仍走 `inner` 叠字 |

## 4. 方案

1. `template/05-entity-tags.js`：`has_bio.match` 返回 `'重要人物'`。
2. `template/entitybriefs.feature.css`：`.ent-tag-bio` → `width: 92px; height: 32px; font-size: 14px;`；`.ent-tag-bio-text` 字距 `.14em → .08em`；`#wiki .card .n .ent-tag-bio` → `width: 58px; height: 20px; font-size: 9px;`。
3. 文档同步：`web-contract.md` 的标签文案与 DOM 示例、`brief.md` 的牌匾标签名、`template/README.md` 的受控例外名称。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 4 字适配方式 | 放大牌匾 + 收字距 | 文字 4 字需落在内纹内，保留牌匾比例（92/32=2.875、58/20=2.9） | 缩小字号塞进 76×26（14px 变 11px 过小） |

## 5. 影响范围、风险与回滚

- 影响：`template/05-entity-tags.js`、`template/entitybriefs.feature.css`、skill 副本、`tests/test_entity_tags.py`、`web-contract.md`、`brief.md`、`template/README.md`、demo 与样例页面重建。
- 保持不变：牌匾 SVG、`has_bio` 判定、卡片与面板其余布局、面板「生平」区标题。
- 风险：卡片行变宽 6px 挤压章节标 → 发现：百科卡片截图 → 缓解：实测卡片宽 395px 仍单行。
- 回滚：单次提交回滚。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_entity_tags`；全量 `python -m unittest discover -s tests -q` | 标签文本断言「重要人物」，其余全绿 | 通过：全量 `Ran 1178 tests ... OK`（`test_entity_tags` 断言已改为「重要人物」） |
| 真实渲染 | 无头 Chrome 打开 demo 百科与实体面板，量牌匾/文字宽高并截图 | 面板 92×32 / 文字 62px、卡片 58×20 / 文字 40px，4 字不顶内纹，控制台 0 报错 | 通过：实测面板牌匾 92×32 / 文字 62×14，卡片牌匾 58×20 / 文字 40×9，截图 `.tmp/bio-tag-after5.png`、`.tmp/bio-tag-wiki-card.png`，4 字落在内纹内、控制台 0 报错 |
| 全量与门禁 | `release_check.py`、`sync_skills.py --check` | 通过 | 通过：`release_check.py`（4.50.0）、`sync_skills --check`、`sync_docs --check` 均通过 |

## 7. 决策记录

- 2026-12-29：用户要求把牌匾文字「生平」改为「重要人物」；按 4 字同步调整牌匾尺寸（面板 92×32 / 14px、卡片 58×20 / 9px）并收紧字距，修订 `20261229-bio-tag-size.active.md` 的 2 字尺寸结论。
