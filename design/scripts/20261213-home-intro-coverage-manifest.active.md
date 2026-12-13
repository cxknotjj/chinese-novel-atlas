# 修正首页简介、字数口径与 skill 包 manifest

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | 用户原话「修复1，3，4」；对应 2026-12-13 新用户安装审查中的问题 1、3、4 |

## 1. 原始诉求

用户要求修复上一轮新用户审查里的三项：

1. 首页把合并器内部 `note` 当成书籍简介展示；
2. 首页字数用 `chars`（已分析部分）却读成全书字数，`chars_full` 未被使用；
3. `atlas-kit/manifest.json` 的计数自相矛盾，并指向 skill 包内不存在的 `worlds/` 与 `render_map.py`。

不改静态站孤页（审查问题 2）、CSV 命名、旧副本清理与已知 bug #41/#42/#48。

## 2. 目标与边界

**目标**

- 首页导语优先显示书籍简介：`meta.json` 的 `blurb`（人工显式填写）优先，其次从 `front-matter.txt` 的「内容简介」提取，最后回退到现有默认文案；不再显示合并器技术说明。
- 首页字数区分「已分析」和「全书」：分章未覆盖全书或 `chars_full > chars` 时显示两段字数；全书已分析时只显示全书的字数。
- 导出/站点/单页共用的 `meta_line` 采用同一字数口径，避免同一本书在不同产物里数字含义不同。
- 仓库源 manifest 删除失去语义的 `asset_count`；skill 包 manifest 只保留包内实际存在的 web 资产，删除包内不存在的 `worlds` / `renderer`，并让 `raster_count` / `web_asset_count` 与实际文件数一致。

**非目标**

- 不改静态站首页导航（问题 2）。
- 不改 CSV 文件名与实体过滤口径。
- 不清理其他宿主的旧 skill 副本。
- 不处理 `bug.md` #41/#42/#48。
- 不改 `chars` / `chars_full` 的写入语义与 schema 版本。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 首页导语来自 `meta.note` | `template/30-views.js:258-261` 使用 `meta.note || 默认文案`；`scripts/novel_atlas/merge/pipeline.py:259-262` 把「分批抽取后合并；… chars 为已分析部分」写进 `note` | `note` 在 schema 里是「备注」，不是书籍简介；合并器每次重建都会覆盖它 |
| 真实书首页也会显示技术说明 | `output/凡人修仙传/atlas/meta.json` 与 `output/蛊真人/atlas/meta.json` 的 `meta.note` 都是同一句合并器说明 | 不是合成样书特有 |
| `chars_full` 已写入但页面不读 | `viewer` 搜索 `chars_full` 无命中；`template/30-views.js:266` 用 `meta.chars` 拼「全书」；`output/凡人修仙传` 的 `chars=2096945`、`chars_full=7208968`、`coverage=800/2443` | 首页把已分析字数当全书字数；章节覆盖另有 `hm-done/hm-total` 提示 |
| 导出 `meta_line` 已区分章节覆盖，但字数仍用 `chars` | `scripts/novel_atlas/export/common.py:96` 的 `chapter_bit` 会写「已分析 done / total 章」；`:97` 仍只写 `chars` | 章节口径已对，字数口径没对齐 |
| skill 包 manifest 是源 manifest 原样复制 | `scripts/sync_skills.py:158-160` 直接 `manifest.read_bytes()`；源 `atlas-kit/manifest.json` 含 `asset_count=22`、`assets=21`、`support_assets=5`、`web_asset_count=26`、`worlds/`、`renderer` | 包内只有 26 张 webp，没有 `worlds/` 与 `render_map.py`；计数和路径会让新用户误判缺件 |
| 源 `atlas-kit` 确实有 worlds/renderer | `atlas-kit/render_map.py`、`atlas-kit/worlds/` 存在；`atlas-kit/README.md` 把两者列为独立 kit 的组成 | 不能直接从源 manifest 删掉这两个字段；应在生成 skill 包 manifest 时裁剪 |

事实与推断：`front-matter.txt` 的首段通常包含「内容简介：」，真实书样本可直接提取；没有 front-matter 的书回退默认文案，不阻断构建。

## 4. 方案

### 4.1 首页简介

- `scripts/novel_atlas/sources.py` 新增 `parse_blurb(book_dir)`：读取 `front-matter.txt`，定位 `内容简介：` / `简介：`，收集其后的连续正文，遇到空行或下一个「整理说明 / 扫书报告 / 来源 / 类型」等小节即停止；合并为一段，最多 160 字，超长加省略号。
- `scripts/novel_atlas/merge/pipeline.py` 读取 `meta.json` 的 `blurb`（人工显式值）优先；否则调用 `parse_blurb(root)`；把结果写入 `meta.blurb`。`meta.note` 保留现有技术说明，不再承担首页简介职责。
- `template/30-views.js:260-261` 改为 `meta.blurb || 默认文案`，不读 `meta.note`。
- `skills/novel-atlas/references/schema.md` 的 `meta` 表新增 `blurb` 行，说明来源与长度；`note` 仍为备注。

### 4.2 字数口径

- `template/30-views.js:266` 用 `meta.chars`、`meta.chars_full` 与 `done < total` 计算：
  - 首页与顶栏共用 `charsParts`：不足 1 万显示「N 字」，≥1 万显示「N 万字」，避免 712 字被写成「0 万字」；
  - 部分分析且 `chars_full > chars`：`已分析 X / 全书 Y`（每段按上述规则带字/万字）；
  - 部分分析但 `chars_full == chars`：`已分析 X`；
  - 全书已分析：`Y`。
- 首页已有「档案覆盖 done / total 章」，不再在 `hm-size` 重复「全书 N 章」。
- `scripts/novel_atlas/export/common.py:meta_line` 同样区分：
  - 全书：`N 字`；
  - 部分：`已分析 N 字 / 全书 M 字`。
  章节位继续使用现有「已分析 done / total 章」。
- 不改 `project.py` / `cutoff.py` 对 `coverage` 的重算。

### 4.3 manifest

- `atlas-kit/manifest.json` 删除 `asset_count`（保留 `assets`、`support_assets`、`raster_count`、`web_asset_count`）；源 kit 的 `worlds` / `renderer` 保留，因为文件真实存在。
- `scripts/sync_skills.py` 新增 `packaged_manifest(data)`：
  - 深拷贝源 manifest；
  - 只保留 `web: true` 且文件真实存在的 `assets` / `support_assets`；
  - 删除 `worlds`、`renderer`、`asset_count`；
  - 把 `raster_count`、`web_asset_count` 写成实际包内 web 文件数；
  - 把 `style` 从源 kit 的「21 底件 webp + 9 SVG」改成包内实际的「21 张主底件 + 5 张辅助底件 webp」，不再声称包内有 SVG；
  - 把 `description` 改成不依赖 `worlds/` 的 skill 包说明。
- `sync_skills.py` 生成 `atlas-kit/manifest.json` 时使用上述结果，而不是原样复制。
- 包内 `manifest.json` 的 `assets` / `support_assets` 只引用实际存在的 `resource_*.webp`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 首页简介来源 | `meta.json.blurb` > front-matter 内容简介 > 默认文案 | 既能让用户显式覆盖，又能让绝大多数书直接得到作者简介；不把技术备注当简介 | 继续用 `meta.note`；只在 viewer 里硬编码默认文案 |
| 字数展示 | 页面上同时显示已分析与全书；未分析完时明确标「已分析」 | 与 `chars` / `chars_full` 的 schema 语义一致，避免 800/2443 章的书被读成全书字数 | 只改标签不改数字；只用 `chars_full` 丢掉已分析信息 |
| manifest 处理 | 源 manifest 保留独立 kit 的 worlds/renderer；生成 skill 包时裁剪并重算计数 | 不破坏 `atlas-kit` 作为独立 kit 的元数据；skill 包只暴露包内真实文件 | 把 worlds/renderer 塞进 skill 包；继续原样复制 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/sources.py`、`scripts/novel_atlas/merge/pipeline.py`、`scripts/novel_atlas/export/common.py`、`template/30-views.js`、`scripts/sync_skills.py`、`atlas-kit/manifest.json`、`skills/novel-atlas/references/schema.md`、生成副本与测试。
- 保持不变：`chars` / `chars_full` 字段语义、`meta.note` 的备注用途、首页默认文案、静态站导航、CSV 输出。
- 主要风险：
  - front-matter 简介提取误吞扫描组/广告：用小节停止词与 160 字上限限制；`meta.json.blurb` 可覆盖。
  - 旧 atlas 无 `blurb`：viewer 回退默认文案，不显示旧技术 note；不阻断。
  - `sync_skills --check` 需要重新生成包内 manifest：先生成再核对。
  - 字数文案过长：首页 `hm-size` 在移动端可能换行；用两段短句并复用已有覆盖行，接受换行。
- 回滚：代码与 manifest 变更均可按文件回滚；无数据迁移。已生成的 `atlas/meta.json` 多一个 `blurb` 字段，向后兼容。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m pytest -q tests/test_book_meta.py tests/test_export_meta.py tests/test_skill_vendor.py tests/test_pack_skill.py` | `parse_blurb` 提取正确；vendor 与盘上文件一致；包 manifest 无悬空字段 | 通过：`32 passed, 6 subtests passed in 7.70s` |
| 契约 / 文档 | `python -m pytest -q tests/test_contract_docs.py tests/test_docs_commands.py tests/test_design_docs.py tests/test_parser_reflection.py tests/test_build_inline.py tests/test_cli_contracts.py` | 文档契约、设计门禁、CLI 反射与内联构建不回归 | 通过：`70 passed, 1 skipped, 462 subtests passed in 7.36s` |
| 全量回归 | `python -m pytest -q` | 全仓测试通过 | 通过：`662 passed, 1 skipped, 602 subtests passed in 65.11s` |
| 构建 / 浏览器 | 合成样书 `output/青芜纪` 跑 `merge.py`、`build.py`，打开 `?view=home`；再用已安装包构建同一本书 | 首页显示书籍简介（无技术 note）；短样书显示「712 字」而不是「0 万字」；覆盖 6/6 章 | 通过：`meta.blurb` 为「山村少年沈砚靠抄书为生……」，首页显示简介与「712 字」，覆盖 `6 / 6` 章；已安装包构建的首页同样通过 |
| 真实书回归 | 用 `output/凡人修仙传` 构造临时构建并打开首页；对同一份数据调用 `meta_line` | 800/2443 章显示「已分析 210 万字 / 全书 721 万字」；导出显示「已分析 2,096,945 字 / 全书 7,208,968 字 · 已分析 800 / 2443 章」；不再显示「全书 210 万字」 | 通过：临时首页显示 `已分析 210 万字 / 全书 721 万字`，覆盖 `800 / 2443`；`meta_line` 输出与预期一致；已安装包构建同样通过 |
| 重装验证 | `python scripts/sync_skills.py`、`python scripts/pack_skill.py`；解压到干净目录后检查 manifest、`atlas_map.py info`、`build.py`、`export.py`；替换实际 skill 目录后复跑 | 140 文件包可解压；manifest 计数 26、无 worlds/renderer/asset_count、style 不再声称 SVG、无悬空文件；已安装包 CLI 可用；首页与导出正常 | 通过：包 `140` 文件；干净目录 `140` 文件；manifest `assets=21`、`support_assets=5`、`raster=26`、`web=26`、`missing=0`，三个字段均不存在，`style` 为「21 张主底件 + 5 张辅助底件 webp」；已安装 `4.11.0`，`atlas_map.py info`、`build.py`、`export.py` 均退出 0 |

## 7. 决策记录

- 2026-12-13：用户明确要求修复审查问题 1、3、4；问题 2 与低优先级项不在本次范围。
- 2026-12-13：首页简介采用「`meta.json.blurb` > front-matter 内容简介 > 默认文案」；不继续显示 `meta.note`。该选择按最小完整方案执行，用户未逐项确认实现细节。
- 2026-12-13：字数文案在部分分析时显示「已分析 X 万字 / 全书 Y 万字」，全书已分析时只显示全书字数；导出 `meta_line` 同步。
- 2026-12-13：源 manifest 删除 `asset_count`；skill 包 manifest 由 `sync_skills.py` 裁剪 `worlds`/`renderer` 并重算计数，源独立 kit 字段保留。
- 2026-12-13：浏览器复核发现 712 字合成样书首页显示「0 万字」，增加 `charsParts`：不足 1 万字保留「字」；顶栏与首页共用，避免短书被四舍五入成 0。
