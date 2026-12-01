# 导出读者世界档案

> 本文件是 `novel-atlas` 的「导出读者世界档案」流程，按需读取；公共契约见 `SKILL.md`。

`data.json` 是内部格式。这个 skill 把它变成读者能直接打开、能按阅读进度截断的产物。

## 六种导出

```bash
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format reader
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format single
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format md
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format csv
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format fs
python "<SKILL_DIR>/scripts/export.py" --dir output/{书名}/ --format site
```

`--format all` 一次产出全部；`--out` 可改输出目录（默认 `export/`）。

| format       | 产出                                                                                 | 给谁用                               |
| ------------ | ---------------------------------------------------------------------------------- | --------------------------------- |
| **`reader`** | `export/reader/index.html` + `data.js` + `anomalies.json` + `reader-manifest.json`（link 模式另带 `assets/`） | **读者站主产物**：总览、阅读进度、剧透截断、疑点索引、全书搜索 |
| `single`     | `export/设定集.html`                                                                  | 轻量静态设定集（单文件、无地图/交互）；要地图或八视图用 `build.py` 的 `atlas.html` 或 `reader` |
| `md`         | `export/设定集.md`                                                                    | 贴进笔记、提交到 Wiki                     |
| `csv`        | `export/角色表.csv`                                                                   | 导入 Excel 做统计                      |
| `fs`         | `export/伏笔清单.csv`                                                                  | 书评/考据者查回收率，不再称“作者改稿清单”            |
| `site`       | `export/site/`（多页静态站）                                                              | 挂 GitHub Pages，同人和读者能搜到           |

`export.py --format reader` 是 `build_reader.py --external` 的包装（外链 `data.js`）。它不做 100% 覆盖门禁（同一批还要出 md / csv / site，不适合整体拒绝）：覆盖不足时终端会打印警告，manifest 写 `publishable: false`；要严格发布口径，或要 `--cutoff` / `--single` / `--assets`，直接调 `build_reader.py`。

## `reader` — 读者站（主产物）

```bash
# 全书已分析完：直接出读者站
python "<SKILL_DIR>/scripts/build_reader.py" --data output/{书名}/data.json --out output/{书名}/reader

# 只分析了前 N 章（data 自身覆盖不足）：加 --allow-partial
python "<SKILL_DIR>/scripts/build_reader.py" --data output/凡人修仙传/data.json --out output/凡人修仙传/reader --allow-partial

# 冻结到某一章：--cutoff 本身就是副本模式，不需要 --allow-partial
python "<SKILL_DIR>/scripts/build_reader.py" --data output/凡人修仙传/data.json --out output/凡人修仙传/reader --cutoff 500
```

- `--cutoff N` 生成真正冻结到第 N 章的副本；它是显式的副本模式，不要求 `--allow-partial`，但 manifest 一定写 `publishable: false`，终端也会提示。不传时页面默认全书，读者拖动进度条只在已分析范围内取 `?cutoff=`。
- 只有 data 自身的 `coverage.chapters_done` 不足 `meta.chapters`、又不想冻结到某一章时，才需要 `--allow-partial`（试读/样书），manifest 同样写 `publishable: false`。
- `--single` 单文件；不加则 external 静态站，入口 `index.html` + `data.js`。
- 页面必须同时有：总览、阅读进度条、全书搜索、疑点视图；未来内容默认锁定，不展开。
- 每本读者站至少产出 `anomalies.json` 和 `reader-manifest.json`；后者记录 coverage、cutoff、地图等级、疑点可见数。

**剧透边界**：静态单文件若内嵌完整 `data.js`，devtools 仍可能看到未来数据；要真正不发布未来内容，用 `--cutoff` 生成冻结副本。UI 截断是投影，不是服务端鉴权。

## `fs` — 伏笔索引（考据用）

文件产出仍叫 `伏笔清单.csv`，但定位改为**读者/书评考据的回收率索引**，不是作者改稿清单。

```csv
id,内容,埋设章,回收章,状态,跨度,线索,重要度,备注
f_yupei,"父亲留下的云纹玉佩，系统无法鉴定",3,87,有回收章,84,身世之谜,1.0,
f_xitong,"签到系统的来源与代价",1,,已超期,119,金手指,0.9,
f_canye,"阿福枕下的半张残页，只剩「血刀门」三字",11,,已超期,109,血刀门,0.85,
```

按状态排序（超期 → 待回收 → 有回收章 → 已放弃），跨度 = 回收章（未回收则按已分析章数）− 埋设章。文件用 UTF-8 BOM，Excel 双击不乱码。

**状态口径**：只有存在 `payoff_ch`（且不早于 `plant_ch`）才写「有回收章」；`last_mention_ch` 只用于判断沉默/超期，单独一次“再次提及”不算回收。

**用途**：书评/考据者可以按状态筛选“埋下后一直没提”的支线，回到原文坐标核对；不产出改稿建议。

## `md` — Markdown 设定集

```markdown
# 青云签到三十年 · 设定集

> 示例作者 · 92 万字 · 300 章 · 仙侠 · 番茄
> 由 Novel Atlas 生成于 2026-11-27

## 角色（14）

### 林云
云哥、林师弟、林师兄

主角。穿越前是程序员，附身青云宗杂役……（第 1 章登场）

**境界**：练气三层（第 1 章）→ 筑基初期（第 45 章）→ 金丹初期（第 98 章）

**关系**
- 苏清 — 相知（情感）
- 李长老 — 师徒（师承）
- 赵虎 — 宿怨（敌对）

**档案**：性格 · 谨慎、护短 / 金手指 · 签到系统

---

### 苏清
…

## 境界体系（4 级）
## 势力（3）
## 地点（6）
## 设定（5）
## 伏笔台账（12）
```

按关系数（degree）降序——重要的排前面，卡片上标 `group` 阵营。

角色条目必须带**境界轨迹**，这是网文设定集和古典小说设定集最大的区别。轨迹配色：每个境界独立色相；同一境界内由浅到深表示小阶成长；突破到下一境界后换色并重新从浅色开始。未记录到的小阶不推断为巅峰。

## `site` — 静态站

```
export/site/
  index.html          总览 + 伏笔总表（按阵营分组的角色卡片）
  style.css
  character/
    e_linyun.html     人物 / 势力各一页
  place/
    p_qingyun.html    地点一页
  concept/
    c_xitong.html     设定一页
```

每人一页的好处：**能被搜索引擎收录**。网文同人搜"林云 境界"时，可能落到你的页面上。

## 地图视图的导出口径

`reader` 内嵌的 `data.json` 包含完整地图视图（示意 2D / 证据方位 / 拓扑 + 层筛选 + 编排 + PNG/SVG 导出）；`single` 是静态 HTML，不含地图视图，下面这些口径只适用于 `reader`（以及 `build.py` 出的 `atlas.html`）。导出口径与 `references/web-contract.md` 一致：

- **示意 2D（默认）**：`map_layout` 的近似坐标叠加在 manifest 的纸底与景物 stamp 上；坐标是 0–100 归一化的**示意坐标，非经纬度、非原文证据**。原文没写方位时可按 `places.parent` 包含关系随机/自动摆放并避开建筑，题签/印章/免责文案保留。
- **证据方位**：只画带 `direction / distance / contain / adjacent` 证据的关系；层内 direction+distance 约束 <3 条时自动回退拓扑，导出物显示回退原因，不画假坐标。
- **拓扑**：`places.parent` 层级/拓扑树，节点位置仅用于避让，不代表原文方位。
- 每个层显示 M0–M4；M4 只在 `map_layout.time_slices` 有数据时出现，不硬造时间切片。
- `map_layout` 缺失时 2D 回退拓扑并显示原因；`spatial_relations` 的 `evidence.ch` 与 `quote`（≤120 字）用于溯源。
- `fs` / `md` / `csv` / `site` 不展开空间关系正文与示意坐标，也不携带位图资源。

## 位图内联（single / reader 单文件）

- 单文件 HTML 必须把当前消费的位图资产内联：底件 webp 平铺在 `atlas-kit/` 下（`resource_*.webp`，没有 `resource/` 子目录）。构建时 `build.py` 读 `atlas-kit/manifest.json`，把 `web: true` 的条目解析成 `data:` URI 注入页面数据 `_assets`（link 模式写相对路径并拷到 `<out>/assets/`）；模板里不再写图片路径，清单条目缺文件时构建**直接失败**。
- 构建日志会打印实际内联张数与体积；数量以 manifest 的 `web` 标记为准。站点发布仍用 external + link，避免首屏加载全部底件。
- `fs` / `md` / `csv` / `site` 不内联图片，也不导出位图资源。

## 硬性约束

1. **不要导出章节原文。** 只导出结构化数据，`evidence` 坐标保留，正文不带。空间关系的 `evidence.quote` 是契约允许的短原文片段（≤120 字），随 `spatial_relations` 用于点节点溯源，不属于整章正文导出。
2. **不要丢掉** **`meta`。** 每个导出物顶部都要有书名、作者、题材、平台、章数、生成时间——否则别人拿到一份设定集不知道是哪来的。
3. **CSV 要处理逗号和引号。** 中文简介里有逗号，必须加引号；内容里已有「」的不要再套引号。
4. **伏笔状态要现算。** 用 `plant_ch` / `payoff_ch` / 阈值派生，不要照抄存储的 `status`。

`export` 是终点，不产出新的 `data.json`；`reader` 的截断副本只写输出目录，不改源数据。

## 扩展点

想加新格式（PDF、Notion、Obsidian vault），按当前分发形态加模块：

- 安装包（扁平平铺）：新建 `scripts/na_export_<format>.py`，实现 `export_<format>(data, out_dir)`，再到 `scripts/export.py` 补 import、`exporters` 字典和 `--format` choices；`_bootstrap.py` 会把 `novel_atlas.export.<format>` 映射到这个文件。
- 仓库形态：在 `novel_atlas/export/` 下新建模块，再在 `scripts/export.py` 的 `exporters` 字典和 `--format` choices 里注册。

**不要改核心数据结构。**
