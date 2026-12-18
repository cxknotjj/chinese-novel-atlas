# 背景图定位调整：纵向 4%、固定层靠右、手机全宽

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户原话：「把demo和凡人修仙传的背景样式改成 background-position: center 4%; background-repeat: no-repeat; opacity: .2; 并且让图像靠右边」 |

## 1. 原始诉求

> 把demo和凡人修仙传的背景样式改成
> background-position: center 4%;
> background-repeat: no-repeat;
> opacity: .2;
> 并且让图像靠右边

在可选背景图功能（`--bg-image`）已启用后，用户要求调整背景样式：纵向取景从 `center 22%` 改为 `center 4%`，保持 `no-repeat`、`opacity:.2`，并让图像整体靠右；同时把该样式应用到 demo 与 `output/凡人修仙传`（凡人此前未启用背景图）。

## 2. 目标与边界

**目标**

- `template/bgimage.feature.css`：`body::before` 的 `background-position` 改 `center 4%`，保留 `no-repeat`、`opacity:.2`、`mix-blend-mode:multiply`、`filter`。
- 图像靠右：固定背景层 `left:auto; right:0; width:46%` 靠右挂靠，左侧正文区不压图；`center 4%` 在右侧区域内控制纵向取景（4% 显示头顶/脸）。
- 窄屏（≤900px）恢复全宽 `left:0; width:100%`，避免手机上只剩 46% 窄条且保留原覆盖质感。
- 重建 `demo/` 与 `output/凡人修仙传/index.html` 均启用白底人物图（`--bg-image`），两者背景样式一致。
- 背景功能默认仍关闭：不传 `--bg-image` 的构建输出逐字节不变。

**非目标**

- 不改 `--bg-image` 参数/素材解析机制、不改其他可选功能、不改其他书是否启用背景。
- 不内置图片（用户提供路径），不调整 `opacity`/`filter`/`mix-blend-mode` 其他参数。
- 不改手机端以外的响应式断点，不改 `body::before` 与内容层的层级关系。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 原背景样式 | `template/bgimage.feature.css`：`background-size: cover; background-position: center 22%; ... opacity:.2` | 需改 `center 4%` |
| `cover` 下 x 位移无效 | 竖图 800×1247 在 1440×900 `cover` 按宽放大到 1440 宽、无水平溢出，`background-position-x` 怎么改都居中 | 「靠右」不能只改 `center`→`right`，须收窄固定层到右侧（`left:auto; right:0; width:46%`） |
| 手机现状 | 390×844 `cover` 按高铺满、宽 541 居中裁切 | ≤900px 应保持全宽，避免 46% 窄条 |
| 启用范围 | `git status`/产物检查：demo 已有 `bg-afcaf3f9c9c1.jpg`，`output/凡人修仙传` 无背景图 | 凡人也需用白底图+`--bg-image` 重建 |

## 4. 方案

- `template/bgimage.feature.css`：
  - `background-position: center 22%` → `center 4%`；
  - 追加 `left: auto; right: 0; width: 46%;`（`inset:0` 后覆盖左侧，固定层居右 46%，配合 `cover` 纵向取景 4%）；
  - 追加 `@media (max-width: 900px) { body::before { left: 0; width: 100%; } }`。
- `tests/test_bg_image.py`：默认断言改查 `center 4%` 不出现；启用断言补 `background-position: center 4%`、`left: auto`、`width: 46%`。
- 同步 skill 副本（`sync_skills.py --prune`）。
- 用白底人物图重建：`demo`（`--delivery link --with-anomalies --bg-image ...`）与 `output/凡人修仙传`（single `--with-anomalies --bg-image ...`）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 靠右实现 | 固定层 `right:0; width:46%; left:auto` | `cover` 竖图水平无溢出，仅改 position-x 无效；右侧收窄正好让出正文区 | `background-size:auto 100%`（放弃原 `cover` 满高构图，且人像变小） |
| 纵向 4% | 保留 `center 4%`（相对右侧层） | 符合用户给定值，4% 让人物头部靠近顶部、露出更多脸 | 继续 22%（头顶被裁、露身多） |
| 手机适配 | ≤900px 全宽 | 手机无横向留白可用，46% 会成窄条；全宽保持原可读性 | 手机也 46% 靠右 |

## 5. 影响范围、风险与回滚

- 影响：`template/bgimage.feature.css`、`tests/test_bg_image.py`、同步的 `skills/novel-atlas/template/bgimage.feature.css`；重建 `demo/index.html`、`output/凡人修仙传/index.html`（output 不入库）。
- 保持不变：`--bg-image` 接口/解析、默认（未启用）页面输出逐字节一致、其他书、skill 包体积（仅 CSS 几行）。
- 主要风险：右 46% 区域与最右列卡片文字重叠——20% 淡水墨下已验证可读；不同分辨率下 46% 宽度随之变化，桌面 1024+ 仍有 ≥470px 人物区域。
- 回滚：单提交内 `git revert` 后重跑 `sync_skills.py --prune` 并重建两个页面。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 背景功能测试 | `python -m unittest tests.test_bg_image -v` | 8 项通过 | 通过：Ran 8 tests in 1.976s, OK |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 845 tests in 139.0s, OK |
| 样式实测 | Chrome 无头 demo 1440/390、凡人 1440：计算样式 `backgroundPosition=50% 4%`、`no-repeat`、`opacity .2`；桌面 `left≈777px/width≈662px`（右 46%），手机 `left 0/width 390` | 正常无报错 | 通过：demo 1440 与凡人 1440 均为 `pos:50% 4%`、`repeat:no-repeat`、`opacity:0.2`、`size:cover`、`left:777.6px`、`right:0`、`width:662.4px`、`blend:multiply`、`hasBg:true`；demo 390 为 `left:0/width:390`；`errs:[]`；截图人物位于右侧 46% 区、文字清晰 |
| 重建产物 | `demo/index.html` 与 `output/凡人修仙传/index.html` 均启用 `--bg-image`；`sync_skills.py --check` | 通过 | 通过：demo 586.1 KB（引用既有 `assets/bg-afcaf3f9c9c1.jpg`），凡人 3995.8 KB single（背景 data URI 内联），两页均输出「背景 可选整页背景图已启用」；skill 指纹一致 `f14b5c0da331` |

## 7. 决策记录

- 2026-12-18：按用户要求将背景定位改为 `center 4%`、`no-repeat`、`opacity .2`；因 `cover` 竖图水平无法偏移，靠右用固定层居右 46% 实现；手机 ≤900px 回退全宽。
- 2026-12-18：demo 与凡人修仙传使用同一张用户白底图重建；output 被 gitignore 不入库。
