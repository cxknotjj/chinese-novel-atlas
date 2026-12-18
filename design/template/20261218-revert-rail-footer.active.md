# 回滚侧栏底部 Star / 反馈为新版之前原样

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | template |
| 需求来源 | 用户 2026-12-18 晚间反馈（附截图）：新版侧栏底部两个细金线图标钮「太难看了」，要求 PC 与手机都还原 GitHub 图标和反馈部分 |

## 1. 原始诉求

> 把github图标和反馈这部分代码还原吧，新版本太难看了，pc和手机都还原

前一份方案 `design/template/20261218-visual-polish-backlog.active.md` 将侧栏底部 Star / 反馈改成一行两个细金线图标钮，并新增 `#i-feedback` 图标。用户看实际效果后要求只回滚这一块：恢复修改前的桌面端 `Star`（GitHub 图标 + 文字）与 `反馈` 描边钮竖排、手机端金色药丸「反馈」（GitHub 图标保留）。其余首页 hero、世界入口、图谱/节奏/伏笔/地点志/百科/版图改动保持。

## 2. 目标与边界

**目标**

- `template/80-theme-core.css`、`template/84-theme-responsive.css`、`template/90-flatten.css`、`template/99-shell-footer.css`、`template/viewer.html` 的侧栏底部相关代码逐字节还原到 `06ce1d7^`。
- 移除 `#i-feedback` symbol 与 `.fb-ic` 引用；反馈按钮恢复 `.fb-gh-icon` + `#i-github`。
- `template/README.md` 中 99-shell-footer 的职责文案还原。
- 更新 `tests/test_ui_visual_polish.py` 的侧栏断言为「旧版已还原、无新版残留」。
- 同步 skill 副本、重建 demo 与三本真实书页面、跑测试。

**非目标**

- 不回滚本次提交中的其它视觉改动（hero、入口图标、图谱、节奏、伏笔、地点志、百科、版图）。
- 不改动数据、素材或 `feature(plan).md`。
- 不改动其它原有测试（`test_github_star` 仍校验旧版 Star 入口）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 桌面侧栏底部为两个细金线图标钮，文字被隐藏 | 截图；`99-shell-footer.css` 重写版 `.rail-gh .gh-star-text, .rail-fb > span { display: none }` | 用户不接受新图标钮，需按上一版还原 |
| 新版反馈使用新增雪碧图 `#i-feedback` | `viewer.html` symbol `i-feedback` + `svg.fb-ic` | 还原时一并移除，恢复 `#i-github` / `.fb-gh-icon` |
| 旧版样式分布在 80 / 84 / 90 / 99 四个文件 | `git show 06ce1d7^` 可取出 80、99 整文件，84、90 需局部插回 rail 块 | 以 `06ce1d7^` 为唯一还原源，避免手写偏差 |
| 其余视觉改动与侧栏同处若干文件 | 84 还含只针对手机 geo 插画的规则；90 还含 hero/入口/伏笔等；viewer.html 还含 hero/geo/wiki/power/fs 改动 | 不能整文件 checkout，只能精确还原侧栏片段 |

## 4. 方案

1. `git checkout 06ce1d7^ -- template/80-theme-core.css template/99-shell-footer.css`（这两个文件在上一提交中仅删/改了侧栏底部块）。
2. `template/84-theme-responsive.css`：从 `06ce1d7^` 取回 max-width:900 下 Star/反馈「两枚常驻金色药丸」整块与 max-width:380 的 `.rail-gh` 两行，插回原位置；保留本次的 geo 插画手机尺寸规则与 home-entries 旧规则清理。
3. `template/90-flatten.css`：在 `.rail .tab.on:before` 后恢复 `.rail-gh{background:transparent;border-radius:0}`、`.rail-gh:hover{background:#E0B56A}`、`.rail-fb{border-radius:0}`；`@media (max-width:900px)` 恢复 `.rail-gh{background:#D9AE62;border-radius:999px}`。
4. `template/viewer.html`：移除 `i-feedback` symbol；`.rail-fb` 的 `<svg class="fb-ic"><use href="#i-feedback">` 恢复为 `<svg class="fb-gh-icon"><use href="#i-github">`。
5. `template/README.md`：99-shell-footer 行改回「侧栏底部 Star + 反馈按钮」（hero/浮层等其余说明保留）。
6. `tests/test_ui_visual_polish.py`：侧栏断言改为「无 `.fb-ic` / `#i-feedback`、存在 `.fb-gh-icon`、80 有 `.rail-gh`/`.rail-fb`、99 有手机渐变药丸」。
7. 写入方案记录：新方案替代 `20261218-visual-polish-backlog` 的侧栏部分，旧方案整体转 SUPERSEDED 并注明其余项仍生效。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 还原程度 | 精确回到 `06ce1d7^` 的侧栏代码 | 用户要「还原」；避免凭记忆重写出差 | 再设计第三版图标钮 |
| 还原方式 | 80/99 整文件 checkout，84/90/viewer 按块还原 | 同文件含其它保留改动，不能整文件回滚 | 整提交 revert（会丢掉所有其它美化） |
| 回归守卫 | `test_ui_visual_polish` 改写为旧版契约 | 防止旧版样式或 markup 再次被改丢 | 仅靠 `test_github_star`（只查模板文本） |

## 5. 影响范围、风险与回滚

- 影响：`template/80-theme-core.css`、`84-theme-responsive.css`、`90-flatten.css`、`99-shell-footer.css`、`viewer.html`、`README.md`、`tests/test_ui_visual_polish.py`，以及同步生成的 skill 副本、`demo/` 与三本真实书页面。
- 保持不变：hero/入口/图谱/节奏/伏笔/地点志/百科/版图全部改动与测试数据。
- 风险：84/90 插回位置错位导致级联顺序变化 → 已用 `git diff 06ce1d7^` 核对这两文件除其它功能外无 rail 差异；并用截图比对。
- 回滚：单次提交，`git revert` 即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 侧栏结构契约 | `python -m unittest tests.test_ui_visual_polish tests.test_github_star -v` | 旧版侧栏与 GitHub Star 断言通过 | 通过（与既有 UI 测试合并跑 Ran 26 tests, OK） |
| CSS 去重 / 既有 UI | `python -m unittest tests.test_viewer_css_dedup tests.test_readability_consistency tests.test_ui_polish tests.test_mobile_graph_legend -v` | 通过 | 通过 |
| 全量单测 | `python -m unittest discover -s tests -v` | 通过 | 通过：Ran 831 tests in 129.9s, OK |
| 副本一致 | `python scripts/sync_skills.py --prune`、`--check` | 通过 | 通过：OK novel-atlas 指纹 `6ea8cf73f442` |
| 真实渲染 | Chrome 无头 demo 1440 / 390：桌面底栏竖排 Star + 反馈；手机顶栏金色药丸「反馈」（GitHub 图标） | 与 06ce1d7^ 前一致，无报错 | 通过：桌面 `.rail-gh` 75×33（GitHub 图标 + Star）与 `.rail-fb` 75×28（反馈）竖排；手机 `.rail-gh` 隐藏、`.rail-fb` 72×28 金色渐变 `linear-gradient(#EAC884,#D2A355)` + 999px 圆角 + `.fb-gh-icon` display:block；控制台无报错；截图与还原前一致 |

## 7. 决策记录

- 2026-12-18：用户看效果后明确要求只还原 GitHub 图标与反馈（PC 与手机）；其余本次美化保持不动。按「一份工作一份方案」新建本方案，旧方案 `design/template/20261218-visual-polish-backlog` 中侧栏目标作废，其余条款仍有效。
- 2026-12-18：还原源取 `06ce1d7^`，逐段核对 84/90/viewer 的非侧栏改动不被带入。
