# 最小示例：10 章样书

想确认安装正常、或者先离线跑一遍全流程，从这里开始。`青云志.txt` 是虚构样书（10 章 / 1,710 字），其余文件是它的参考产物：

| 文件 | 是什么 |
|---|---|
| `青云志.txt` | 样书原文，用来跑 `chunk.py` |
| `batch-01.json` | 第 1 批抽取结果，用来跳过「让 agent 拆书」这一步 |
| `realms.json` | 手写境界体系（含 `power_history`） |
| `spatial.json` | 示意图（东域 → 青云山 → 青云宗 / 落霞谷，含山脊、溪流、一条山路和两处建筑贴图） |
| `data.json` | 参考产物：已通过 `validate.py`，可直接 `build.py` |

示例放在 skill 包里，**不要拿 skill 目录当工作目录**（否则 `output/` 会写进包里）。在你自己的目录执行，`<SKILL_DIR>` 换成实际的 skill 目录。

## 复现（bash / macOS / Linux）

```bash
# 1) 分章（样书每章不足 300 字，必须加 --min-chars 0）
python "<SKILL_DIR>/scripts/chunk.py" "<SKILL_DIR>/examples/minimal/青云志.txt" --out output/青云志 --min-chars 0

# 2) 放入批次 → 自检 → 合并
mkdir -p output/青云志/out
cp "<SKILL_DIR>/examples/minimal/batch-01.json" output/青云志/out/
python "<SKILL_DIR>/scripts/lint_batch.py" --batch output/青云志/out/batch-01.json --chapters output/青云志/chapters/ --meta output/青云志/chunk-meta.json
python "<SKILL_DIR>/scripts/merge.py" output/青云志/ --genre 仙侠 --platform 起点

# 3) 境界体系 + 示意图 → 重跑合并 → 提及追踪 → 校验
cp "<SKILL_DIR>/examples/minimal/realms.json" output/青云志/
cp "<SKILL_DIR>/examples/minimal/spatial.json" output/青云志/
python "<SKILL_DIR>/scripts/merge.py" output/青云志/ --genre 仙侠 --platform 起点
python "<SKILL_DIR>/scripts/mentions.py" output/青云志/ --apply
python "<SKILL_DIR>/scripts/validate.py" output/青云志/data.json

# 4) 出页面
python "<SKILL_DIR>/scripts/build.py" --data output/青云志/data.json --out output/青云志/
```

Windows PowerShell 只需把两条复制命令换掉，其余相同：

```powershell
New-Item -ItemType Directory -Force output\青云志\out | Out-Null
Copy-Item "<SKILL_DIR>\examples\minimal\batch-01.json" output\青云志\out\
Copy-Item "<SKILL_DIR>\examples\minimal\realms.json" output\青云志\
Copy-Item "<SKILL_DIR>\examples\minimal\spatial.json" output\青云志\
```

## 期望结果

- `lint_batch.py`：`错误 0 · 警告 0`
- `merge.py`：`章节 10 / 10（覆盖 100.0%）`、`境界 2`、`地点 4`、`示意坐标 3 个节点 / 1 个区域`、`字数 1,710`
- `validate.py`：`结果：通过`（6 实体 · 3 关系 · 10 章 · 1 伏笔 · 2 境界），**0 警告**
- `build.py`：`atlas.html（约 2.8 MB，单文件内嵌）`，地图素材内联 28 张；打开后「地图」页应看到东域底图、青云宗与落霞谷两处建筑、一条虚线山路
- `build_reader.py`：`index.html` 略大于 `atlas.html`（读者站多带疑点/投影逻辑），带 `?view=map` 时同样能出图

重跑出来的 `data.json` 与 `examples/minimal/data.json` 字段顺序可能不同、`last_mention_ch` 会按原文重算，这些差异正常；实体 / 关系 / 章节 / 伏笔数量应一致。`map_layout` 只来自 `spatial.json`，漏拷这一步，合并结果就没有地图（页面回退拓扑视图），其余数字不变。
