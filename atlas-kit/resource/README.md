# 通用地理素材库 · L1–L4

所有地图素材统一放在 `atlas-kit/resource/`，按类型分文件夹；**不绑定具体作品、地名、势力或设定**。

## 目录

```text
atlas-kit/resource/
├── assets.yaml                  # 唯一素材清单
├── preview.html                 # 素材总览
├── terrain/                     # 远山 / 主峰 / 山脊 / 坡脚
├── water/                       # 云雾 / 水岸 / 海面纹理
├── architecture/                # 山门 / 城郭 / 关隘 / 洞府 / 村落 / 码头
├── vegetation/                  # 松林 / 竹林 / 芦苇 / 枯树
├── support/                     # 纸底 / 云纹角饰 / 云纹分隔
├── l1/                          # 世界分支底形 + 世界总览 SVG
├── l2/                          # 淡色水洗边界 SVG
├── l3/                          # 集市 / 岛屿 stamp + 点状图标 SVG
├── l4/                          # 大型殿宇 / 家族院落 stamp + 嵌套 SVG
├── shared/                      # L1–L4 图例
└── vector/                      # 9 件 SVG（routes / ui / markers）+ tokens.json
```

位图统一保留运行时 `.webp`；原始 `.png` 源图放在本地 `atlas-kit/_source/geo-src/`，不进仓库。所有可见文字使用层级占位（如 `L1-A`、`区域 A`）或通用类别名。

`atlas-kit/resource/` 是唯一素材源：网页运行时、Python 渲染器和 skill 都直接读这里，不再保留 `legacy/` 或第二份运行时副本。

## 层级约定

- **L1**：世界级底形，只画地貌和大区，不画城市与具体路线。
- **L2**：区域 / 州 / 国 / 内海，用淡色水洗边界；形状由多边形数据生成。
- **L3**：城池、山脉、集市、群岛等地点，用点状 stamp 与图标。
- **L4**：地点内部建筑，用 stamp 挂接，用嵌套圈层表达 `parent`。

同一 stamp 通过 `rank / scale / 镜像 / 换色` 复用，不按具体地点逐个出图。

## YAML

`assets.yaml` 是唯一清单：

```yaml
levels:
  L1: { assets: [...], svg: [...] }
  L2: { assets: [], svg: [...] }
  L3: { assets: [...], svg: [...] }
  L4: { assets: [...], svg: [...] }
shared: { assets: [...] }
common: { assets: [...] }    # 旧底件 webp
vector: [...]                # 旧 SVG（routes / ui / markers）
```

`levels` / `shared` 条目记录 `id / kind / file / format / size / alpha / branch / tags / use / runtime_role / status`；SVG 额外有 `data_hook`。`common` / `vector` 条目记录 `id / name / kind / levels / role / file`。

## 规则

- 位图透明底、无文字、无题签、无印章、无坐标。
- 示例 SVG 只画层级结构和占位符；实际地名由运行时数据覆盖。
- 改素材只改 `atlas-kit/resource/`；`atlas-kit/manifest.json` 与 `assets.yaml` 同步更新。
- 网页构建用 `__ASSET__:resource/<分类>/<文件>`；`build.py` 直接读这里，不再生成 `template/assets/map/atlas/`。
- 原始 PNG、旧版只有源图的标记/路线/UI 放在本地 `_source/`，只作备份，不参与运行时。

## 核对

打开 `preview.html` 查看新素材与旧底件；按 `assets.yaml` 的 `levels` / `common` / `vector` 节点查路径。
