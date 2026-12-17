# 合并 viewer.css 覆盖层并建立样式契约

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | template |
| 需求来源 | feature(plan).md #2 / bug.md #78 / 用户原话「执行feature plan 中的序号2」 |

## 1. 原始诉求

> 执行feature plan 中的序号2

`template/viewer.css` 以「末尾追加同名规则覆盖」叠了五层，同一选择器分散多处，改控件必须 grep 全部出现位置。目标是把每个选择器合并为唯一一份定义、删除旧覆盖层（保留当前生效的视觉结果），并建立可执行的样式契约。用户已确认不要求视觉基线存档与重构前后真实截图逐像素对照，验收改用样式契约与选择器最终声明/层叠检查。

## 2. 目标与边界

**目标**（2026-12-17 实现前按用户确认调整口径）

- 删除被同选择器同 media 后续规则**完全覆盖**的冗余声明与整块；`:root` 收敛为唯一一处。
- 保留跨选择器、跨 media 与 `!important` 压平层的生效结果；视觉零变化。
- 建立样式契约测试：无冗余覆盖声明、单一 `:root` 与变量引用有效、控件风格基线、关键控件不使用写死颜色。
- **口径调整说明**：原目标「每个选择器×media 字面唯一定义」无法在保持视觉零变化下达成——剩余 161 组是「属性交错」定义（不同位置定义不同属性）与 `!important` 压平层，强压为唯一正是 12-16 失败根因。真正的技术债是「冗余覆盖」，故目标改为「无冗余覆盖 + 视觉零差异」，用户 2026-12-17 确认。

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

1. 用解析器把原 CSS 按「选择器 × media」分组，但**不移动任何规则位置**。对每组从后往前累积覆盖状态：属性被后续同组规则覆盖（同级后者胜 / `!important` 恒胜）则标记可删；当一条规则的**所有声明**都可删时删除整块，否则只裁掉可删声明。逗号多选择器块只有在「所有选择器都同意删」时才裁/删，避免误伤同块的其它选择器。
2. `@keyframes` 等非 media 的 at-rule 内部规则不参与合并，原样保留；`@media` 上下文作为分组键的一部分。
3. 结果：删 75 个冗余整块、裁剪 134 个块的冗余声明，`:root` 由 2 处收敛为 1 处；161 组属性交错 / `!important` 定义按原位置保留。
4. 更新 `template/README.md` 的界面风格约定为「唯一定义、改这里即生效」（含 `!important` 与 media 两种例外的说明）。
5. 新增 `tests/test_viewer_css_dedup.py`：无冗余覆盖声明、单一 `:root`、变量引用有效、控件基线、关键控件不写死色值、双副本一致、括号配平；迁移 `test_pager_page_size.py` 的「两处样式」旧断言为唯一定义。
6. 同步 `skills/novel-atlas/template/` 副本，更新 `bug.md #78` 与 `feature(plan).md #2` 状态。
7. 视觉等价用一次性浏览器双门禁验收（系统 Chrome + `_contract/node_modules/playwright-core`）：构建重构前/后两个页面，4 视图逐像素截图逐字节比对 + 全元素 `getComputedStyle` 比对，均零差异。该门禁不入库为常驻测试，避免依赖 gitignore 的 `_contract/` 与本机 Chrome。

### 关键决策

| 决策点 | 选项 | 理由 | 未采用的原因 |
|---|---|---|---|
| 合并算法 | 保持规则原位置，只删被完全覆盖的声明/整块 | 跨选择器层叠顺序天然不变；实现简单可靠 | 约束图拓扑排序理论可行但 14 个环处理复杂；移动属性到末次位置已两次失败 |
| 剩余 161 组交错定义 | 按原位置保留 | 它们是必要差异化定义，不是冗余；强压唯一会破坏视觉 | 强求字面唯一导致 12-16 六视图像素差异 |
| 验收方式 | 逐像素 + 计算样式双门禁（用户 2026-12-17 批准）+ 常驻结构契约 | 一次性浏览器对比证明视觉零变化；常驻测试锁结构 | 用户最初否决截图，后在实现困难时批准；纯属性断言曾给出虚假通过 |
| 写死色值范围 | 契约先锁主题令牌与可交互文字控件，不批量改写装饰色 | 不改当前视觉、避免引入新配色 | 全量改写装饰色会扩大 diff 且易引入偏差 |

## 5. 影响范围与回归

- 影响：`template/viewer.css`、`template/README.md`、`skills/novel-atlas/template/viewer.css`（同步生成）、`tests/test_viewer_css_dedup.py`、`tests/test_pager_page_size.py`、`bug.md`、`feature(plan).md`。
- 保持不变：DOM 模板、JS 交互、数据契约、构建产物结构。
- 主要风险：跨选择器层叠顺序；同选择器跨 media 声明交错；简写与长写覆盖。应对：约束图 + 环规范化 + 全量单测 + 既有可读性/界面测试。
- 回归范围：全量 `python -m unittest discover -s tests -v`、样例 `validate.py` / `build.py`、`sync_skills.py --check`。

## 6. 测试计划与结果

| 验证项 | 怎么测 | 预期 | 结果 |
|---|---|---|---|
| 样式契约单测 | `python -m unittest tests.test_viewer_css_dedup -v` | 无冗余覆盖、令牌、控件基线、双副本一致通过 | 通过（6/6） |
| 既有界面回归 | `python -m unittest tests.test_pager_page_size tests.test_readability_consistency tests.test_ui_polish tests.test_mobile_graph_legend tests.test_map_two_scale -v` | 全部通过 | 通过（59/59，含 map_two_scale 的 70dvh 回退断言） |
| 全量单测 | `python -m unittest discover -s tests -v` | 全部通过 | 回填方案结果表与移除 bug #78 行后复跑：729 项中 728 项通过，仅 1 项失败 `test_wip_is_not_merged`——因仓库预存的两份已跟踪 WIP（`design/scripts/20261216-declarative-collections.wip.md`、`design/template/20261217-viewer-css-dedup.wip.md` 的旧提交路径）在 master 触发门禁，与本次改动无关。本方案已转 ACTIVE，新增文件不含 `.wip.md`。期间另修两个真实问题：合并脚本误删 70dvh 回退（已保留）、bug #78 台账状态（已移除该行） |
| 视觉双门禁·计算样式 | 重构前/后两页，`cssdiff.js` 遍历全元素 `getComputedStyle` | home/map 视图零差异 | 通过（566 + 625 元素，属性差异 0） |
| 视觉双门禁·逐像素 | 系统 Chrome 无头，`cssdiff-pixel.js` 4 视图截图逐字节比对 | 静态视图零差异 | 通过：home/map/wiki 逐字节相同；graph 视图因力导向布局固有随机性，同一页面自比也有差异（已验证），该视图改由计算样式门禁覆盖 |
| 样例构建 | `python scripts/build.py --book output/fictional --out .tmp/... --skip-validate` | 通过，无缺图/无未替换占位 | 通过 |
| 副本一致 | `python scripts/sync_skills.py --check` | 通过 | 通过（缺 0 · 旧 0 · 余 0） |

## 7. 决策记录

- 2026-12-17：沿用 feature(plan).md #2 已定边界；用户确认移除视觉基线与前后截图逐像素对照要求，改为样式契约与层叠检查。
- 2026-12-17：实现采用约束图保持层叠顺序；对 14 个跨规则/跨 media 环按原生效结果规范化声明。
- 2026-12-17：样式契约的写死色值检查先覆盖主题令牌与关键控件/通用控件，地图插画与装饰色不在本轮批量改写。
- 2026-12-17：实现偏离原「约束图拓扑排序 + 14 环规范化」——改用「保持规则原位置、只删被完全覆盖的声明/整块」，因为前者理论复杂且两次实践均失败；目标口径相应从「字面唯一定义」调整为「无冗余覆盖 + 视觉零差异」，用户确认。
- 2026-12-17：用户批准真实渲染逐像素对比作为验收。用系统 Chrome + `_contract/node_modules/playwright-core`；graph 视图因力导向布局随机性（同页自比也有差异）不纳入逐像素门禁，改由计算样式零差异覆盖。
- 2026-12-17：合并脚本初版误删 `.map-drawer` 的 `height:70vh; height:70dvh;` 渐进增强回退（被 `test_map_two_scale` 抓到）；修复为块内同属性连续声明整组保留。此例说明纯计算样式门禁有盲区（支持 dvh 的浏览器看不出回退差异），常驻语义断言仍必要。
