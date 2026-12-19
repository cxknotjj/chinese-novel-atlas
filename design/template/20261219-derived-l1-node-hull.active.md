# 派生 L1 区块改用节点坐标凸包消除重叠

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-19 |
| 所属模块 | template |
| 需求来源 | 用户原话：「区块重叠这个怎么解决」 |

## 1. 原始诉求

> 区块重叠这个怎么解决

避让约束修复后，蛊真人审计仍报 3 对派生 L1 重叠：南疆/西漠 5.6%、中洲/北原 22.3%、中洲/西漠 16.6%。需要给出并落实消除方案。

## 2. 目标与边界

**目标**

- 派生 L1 区块之间、派生 L1 与手写 L1 区块之间不再重叠。
- 前端渲染与 Python 审计的派生 L1 多边形保持一致。

**非目标**

- 不改手写区块多边形、不改 L2 像素场分区。
- 不追求 L1 底色完全包住大素材外框：素材可以略伸出底色边界。
- 不改 `map_layout` 数据契约。

## 3. 现状

- 派生 L1 凸包当前输入 = 子树节点 + 每个节点的素材外框 7 个角点 + 子 L2 派生面顶点，再外扩 0.9。
- 蛊真人素材外框高度约 13–20（`w × 3.03 + 0.9`），把中洲/北原/西漠的凸包向上、向外撑开，导致相邻 L1 凸包互相覆盖。
- 只用节点坐标凸包 + 0.9 外扩试算：中洲 `[61.1,43.4]–[93.8,68.6]`、北原 `[60.4,8.9]–[92.9,34.7]`、西漠 `[56.4,58.1]–[58.9,60.6]`，与南疆/东海均无重叠。

## 4. 方案

- `template/50-map-model.js` 的 `buildAtlasRegionsByLandmarks`：`l1Points` 只收集子树节点坐标；派生 L1 凸包不再拼接素材外框点和子 L2 面顶点，直接 `atlas2dBufferedHull(pts, 0.9)`。
- `scripts/novel_atlas/map/derived.py` 同步去掉素材外框点，保证审计与 viewer 一致。
- 文档与契约速查把「节点/素材外框凸包」改为「子树节点坐标凸包（不含素材外框）」。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 消除重叠方式 | 派生 L1 只用节点坐标凸包 | 改动小、前后端可精确复刻；蛊真人 3 对重叠全部消失 | 保留素材外框并做 L1 像素场互斥分区（改动大，Python 审计难同步）；手动调节点坐标（治标） |
| 视觉取舍 | 接受素材略伸出 L1 底色 | L1 底色是背景区块，素材是前景图；不重叠优先 | 强行让底色包住所有素材外框（必然重新引入重叠） |

## 5. 影响范围、风险与回滚

- 影响：`template/50-map-model.js`、同步产物 `skills/novel-atlas/template/viewer.js`；`scripts/novel_atlas/map/{derived,audit,contracts}.py` 及 skill 扁平副本；`skills/novel-atlas/references/{map,schema-spatial}.md`；`CHANGELOG.md`；`tests/test_map_block_metrics.py`；`demo/index.html` 与真实书页面。
- 风险：大素材视觉上伸出 L1 底色 → 可接受；前端与审计漂移 → 跨语言凸包/位置测试覆盖。
- 回滚：revert 本次提交；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_block_metrics tests.test_atlas_map tests.test_design_docs -q` | 派生凸包一致、合成重叠用例仍能报出、审计通过 | 通过：`Ran 49 tests ... OK (skipped=1)`；合成重叠用例重叠率从 86.7% 变为 12.0%（仍能报出）；跨语言凸包/位置测试通过 |
| 真实书回归 | `python scripts/atlas_map.py audit --book output/蛊真人` | 3 对派生重叠 warning 消失，越界仍只报 5 个原始越界节点 | 通过：派生重叠 warning 3 → 0，总 warning 11 → 8（5 个原始越界 + 3 个显式 attach 提示）；节点越界保持 5 个 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 通过：`Ran 883 tests in 60.279s, OK (skipped=1)` |
| 页面重建 | 重建 `demo/index.html`、凡人、蛊真人页面 | 退出 0 | 通过：demo 613.8 KB，凡人 3729.4 KB，蛊真人 6267.9 KB |
| 同步 / 重装 | `sync_skills.py --check`、skill 入口复跑 | 一致可用 | 通过：指纹 `4e74ca95937a`；skill 入口审计蛊真人 8 条 warning；`sync_version.py --check` 4.20.0 一致 |

## 7. 决策记录

- 2026-12-19：用户询问区块重叠怎么解决；选择派生 L1 凸包去素材外框与子 L2 面顶点，只保留子树节点坐标 + 0.9 外扩。
- 2026-12-19：代价确认——L1 底色不再覆盖素材外框高度（大素材会伸出底色约半个素材高）；若后续希望底色仍包住素材，需要改为 L1 像素场互斥分区并同步 Python 审计，属于更大改动。
