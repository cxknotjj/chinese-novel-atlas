# 合并 viewer.css 覆盖层并建立样式契约

| 项 | 内容 |
|---|---|
| 状态 | WIP |
| 创建日期 | 2026-12-17 |
| 所属模块 | template |
| 需求来源 | feature(plan).md #2 / bug.md #78 / 用户原话「执行feature plan 中的序号2」 |

## 1. 原始诉求

> 执行feature plan 中的序号2

`template/viewer.css` 以「末尾追加同名规则覆盖」叠了五层，同一选择器分散多处，改控件必须 grep 全部出现位置。目标是把每个选择器合并为唯一一份定义、删除旧覆盖层（保留当前生效的视觉结果），并建立可执行的样式契约。用户已确认不要求视觉基线存档与重构前后真实截图逐像素对照，验收改用样式契约与选择器最终声明/层叠检查。

## 2. 目标与边界

**目标**

- `template/viewer.css` 每个「选择器 × media 上下文」只有一条规则；合并重复定义、删除旧配色与旧覆盖层。
- 规则按「主题令牌 → 基础 → 通用组件 → 各视图 → 浮层 → 响应式/关键帧」重排，保留跨选择器、跨 media 与简写/长写竞争后的生效结果。
- 建立样式契约测试：唯一选择器定义、单一 `:root` 与变量引用有效、控件风格基线、关键控件不使用写死颜色。

**非目标**

- 不改 DOM 结构、交互逻辑、数据契约、JS 模块与构建流程。
- 不新增主题/配色，不改当前生效的视觉结果。
- 不做视觉基线截图存档与逐像素对比。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 五层覆盖导致重复选择器 | 原 `template/viewer.css` 2603 行，974 个「选择器 × media」键中有 211 组重复，占 299 条冗余规则；`:root` 定义两次，旧配色被主题区覆盖 | 需按选择器合并并保留最终生效声明 |
| 首次机械合并破坏跨选择器顺序 | `fef462f` 合并到末次出现位置，6 个视图 12%–45% 像素差异，`51feee4` revert | 不能简单按选择器末次位置覆盖 |
| 存在真实层叠环 | 静态分析发现 14 个 SCC：含 `.home-card` 基础/移动规则互斥 padding、`border` 简写重置，以及同一选择器跨 media 声明交错 | 对这些组按原生效结果规范化声明并固定输出顺序 |
| 旧样式测试依赖两处定义 | `tests/test_pager_page_size.py` 断言 `.pager select.pager-size` 有两个块；README 描述五层覆盖 | 合并后需同步迁移测试与文档 |

## 4. 方案

1. 用解析器把原 CSS 按「选择器 × media」分组，拼接各出现位置的声明并按简写覆盖关系清理冗余声明。
2. 以「可同元素匹配」的约束图计算规则相对顺序：对同特异性、同重要性且会竞争同一长写属性的规则保留原先后关系；跨 media 的同选择器也纳入约束。
3. 对 14 个层叠环按原生效结果规范化：`.home-card` 四规则显式化最终 padding/border；其余同选择器跨 media 规则折叠为 base + 必要的 media 覆盖并删除失效 media 规则。
4. 重排为语义分区并输出唯一定义；更新 `template/README.md` 的界面风格约定为「唯一定义、改这里即生效」。
5. 新增 `tests/test_viewer_css_dedup.py`：唯一选择器定义、单一 `:root`、变量引用有效、控件基线、关键控件不写死色值；迁移 `test_pager_page_size.py` 对重复块的旧断言。
6. 同步 `skills/novel-atlas/template/` 副本，更新 `bug.md #78` 与 `feature(plan).md #2` 状态。

### 关键决策

| 决策点 | 选项 | 理由 | 未采用的原因 |
|---|---|---|---|
| 合并顺序如何保证不破坏视觉 | 约束图拓扑排序 + 环内按原生效结果规范化 | 能保留跨选择器、跨 media、简写/长写竞争 | 末次出现位置合并已被证明会破坏视觉 |
| 验收方式 | 样式契约与最终声明/层叠测试 | 用户明确不要截图逐像素对比 | 截图基线耗时且已被用户否决 |
| 写死色值范围 | 契约先锁主题令牌与关键控件/通用控件，不批量改写地图插画与装饰色 | 不改当前视觉、避免引入新配色 | 全量改写 208 处装饰色会扩大 diff 且易引入偏差 |

## 5. 影响范围与回归

- 影响：`template/viewer.css`、`template/README.md`、`skills/novel-atlas/template/viewer.css`（同步生成）、`tests/test_viewer_css_dedup.py`、`tests/test_pager_page_size.py`、`bug.md`、`feature(plan).md`。
- 保持不变：DOM 模板、JS 交互、数据契约、构建产物结构。
- 主要风险：跨选择器层叠顺序；同选择器跨 media 声明交错；简写与长写覆盖。应对：约束图 + 环规范化 + 全量单测 + 既有可读性/界面测试。
- 回归范围：全量 `python -m unittest discover -s tests -v`、样例 `validate.py` / `build.py`、`sync_skills.py --check`。

## 6. 测试计划与结果

| 验证项 | 怎么测 | 预期 | 结果 |
|---|---|---|---|
| 样式契约单测 | `python -m unittest tests.test_viewer_css_dedup -v` | 唯一定义、令牌、控件基线通过 | 待验证 |
| 既有界面回归 | `python -m unittest tests.test_pager_page_size tests.test_readability_consistency tests.test_ui_polish tests.test_mobile_graph_legend -v` | 全部通过 | 待验证 |
| 全量单测 | `python -m unittest discover -s tests -v` | 全部通过 | 待验证 |
| 样例构建 | `validate.py` / `build.py` 构建 fictional | 通过 | 待验证 |
| 副本一致 | `python scripts/sync_skills.py --check` | 通过 | 待验证 |

## 7. 决策记录

- 2026-12-17：沿用 feature(plan).md #2 已定边界；用户确认移除视觉基线与前后截图逐像素对照要求，改为样式契约与层叠检查。
- 2026-12-17：实现采用约束图保持层叠顺序；对 14 个跨规则/跨 media 环按原生效结果规范化声明。
- 2026-12-17：样式契约的写死色值检查先覆盖主题令牌与关键控件/通用控件，地图插画与装饰色不在本轮批量改写。
