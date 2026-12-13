# build 的素材内联与页面构建拆进 novel_atlas/export，入口只留参数与输出

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #75 |

## 1. 原始诉求

> 资源清单/内联与懒加载页面构建职责不同，`main()` 164 行同时编排两者。建议拆 `export/assets.py`、`export/web.py`，入口只留参数与输出。

## 2. 目标与边界

**目标**

- `export/assets.py`：`__ASSET__` 占位解析、素材清单读取、图片 base64 内联、CSS/JS 注入（`asset_source` / `load_asset_manifest` / `resolve_asset_manifest` / `inline_images` / `load_viewer_source` / `inline_assets`），以及共享的内联统计 `_inline_stats`。
- `export/web.py`：link 形态的首屏计数 `_lazy_stats` 与按域分片 `_write_lazy_web`。
- 入口只留 argparse、构建编排（校验→注入疑点→算 M 级→内联→写文件）与终端/JSON 输出。

**非目标**

- 不改页面产物、内联策略、`--delivery` 三档语义、统计输出与退出码。
- 不改 `export/` 下已存在的 csv/html/markdown/site（那是导出格式，不是页面构建）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 单文件两类职责 | `build.py` 434 行：素材 54–163、link 分片 189–266、编排 267–434 | 边界清晰 |
| 测试按入口取函数 | `tests/test_build_inline.py` 用 `build.inline_assets` / `inline_images` / `load_viewer_source` | 入口需再导出 |
| `ROOT` 依赖脚本位置 | 原 `ROOT = parents[1]`，搬到包内会指错 | 改成向上找 `atlas-kit/manifest.json` + `scripts/` |
| `_inline_stats` 跨函数共享 | 写入在 `inline_images`/`inline_assets`，读取在 `main` | 随 assets.py 放，入口直接 import |

## 4. 方案

1. `assets.py` 用 `_find_root()` 定位项目根（仓库与 skill 扁平形态都适用），其余函数原样搬运。
2. `web.py` 只搬 `_lazy_stats` / `_write_lazy_web`，依赖 `store.SLICES`。
3. 入口 import 上述符号并再导出测试用的三个函数。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `ROOT` 怎么定 | 向上找 `atlas-kit/manifest.json` + `scripts/` | 仓库与 skill 包目录层级不同，硬编码 parents 必错 | 传入参数：改动所有调用点 |
| `_inline_stats` 归属 | assets.py 模块级 | 统计发生在内联过程中 | 放进函数返回值：要改签名与所有调用 |
| 编排留在入口 | 是 | 它就是「参数 + 输出」，不属于素材或分片 | 再抽 orchestrator：多一层无收益 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/build.py`（434 → 234 行）、新增 `export/assets.py` / `export/web.py`、skill 副本。
- 保持不变：`index.html` 产物、素材内联结果、`--delivery` 行为、输出统计。
- 主要风险：包内 `ROOT` 指错 → 素材静默不内联（页面变小但构建成功）；用 HEAD 与改动后各建一次页面做字节对比。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 | 同左 | 全过 | 通过：43 passed + 3 subtests |
| 全量 | 同左 | 无失败 | 通过：620 passed + 583 subtests |
| 真实书页面 | 同左 | `index.html` 逐字节一致 | 通过：两者均 4,122,911 字节，`cmp` 无差异 |
| 副本与重装 | 同左 | 一致、可用 | 通过：指纹 08fa4226da24；重装包构建出 4026 KB 页面、内联 26 张 |

## 7. 决策记录

- 2026-12-13：用户按 …… → 73 → 75 排序修复；本条采用 bug #75 建议的拆分。
- 2026-12-13：首轮漏 `json` / `re` / `shutil` 三个导入；`ROOT` 改为向上发现项目根后，素材内联恢复正常，页面与 HEAD 逐字节一致。
- 2026-12-13：对比基线第一次只有 1.9MB（素材未内联），原因是 HEAD 侧临时目录缺 `atlas-kit/`；补上后两者同为 4,122,911 字节。记录以免下次误判为回归。
