# 功能需求表

核查范围：当前 `master` 代码。本表记录待实现的功能，尚未改动任何代码。「优先级」按对现有工作流的阻塞程度划分。

| 序号 | 功能标题 | 优先级 | 关联功能 | 详情 | 涉及的文件 |
| -- | ---- | --- | ---- | -- | ----- |
| 1 | 精简 skill 流程与命令，降低使用门槛 | 高 | 无（全流程基础工程） | 不为省体积，为让 skill 更好上手：入口脚本偏多且职责重叠，模型需要判断「这步该跑哪个」（地图有 `atlas_map.py` / `map_organic.py` / `map_levels.py` 三个入口，地点有 `place_levels.py` / `place_types.py`，建图主路径 `skeleton` 与旧 `seed` 并存，预览/快照/比较类命令边界也不清晰）。按真实流程收敛：同职责子命令合并或加别名，统一 `--book` 等公共参数与输出格式，SKILL.md 只讲一条主线、低频工具退到 references 并标明使用时机；同时清掉仓库侧误分发的运行时不需模块（如 `contracts.py` / `schema.py`）。体积上限（4 MiB）只作约束顺带处理，不做专门压缩 | `skills/novel-atlas/SKILL.md`、`skills/novel-atlas/references/*.md`、`scripts/atlas_map.py`、`scripts/map_organic.py`、`scripts/map_levels.py`、`scripts/place_levels.py`、`scripts/place_types.py`、`scripts/sync_skills.py`、`scripts/novel_atlas/schema.py` |

