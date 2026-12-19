# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places/place_types.py 生成，请勿手改。
"""地点语义类型推导与写回（places[].type）。

类型来源按优先级：
1. 地点上已有的 `type`：批次抽取或人工结论，一律保留；
2. `map_layout.atlas.stamps` 里显式 attach 的素材带 `place_type`：作者配图意图；
3. 地名规则（`places_taxonomy.type_place`）：后缀优先、包含词兜底。

L1 地点不写 `type`：它的 continent / ocean / realm 由 `branch` 表达，与素材
语义类型不是一套枚举。拿不准的保持为空，前端会回退旧的名称正则配图。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..enums import PLACE_TYPES
from ..places_taxonomy import type_place
from ..store import write_atlas


def load_asset_place_types() -> dict[str, str]:
    """从 atlas-kit/manifest.json 读可摆放素材的 id → place_type。"""
    for base in Path(__file__).resolve().parents:
        manifest = base / "atlas-kit" / "manifest.json"
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding="utf-8"))
            assets = (data.get("assets") or []) + (data.get("support_assets") or [])
            return {a["id"]: a["place_type"] for a in assets
                    if a.get("web") and a.get("id") and a.get("place_type") in PLACE_TYPES}
    return {}


def explicit_place_types(map_layout, asset_place_types) -> dict[str, str]:
    """显式 attach 的 stamp 素材带 place_type 时，按地点 id 记录作者意图。"""
    out: dict[str, str] = {}
    atlas = (map_layout or {}).get("atlas") or {}
    for st in atlas.get("stamps") or []:
        if not isinstance(st, dict):
            continue
        attach = st.get("attach")
        place_type = asset_place_types.get(st.get("asset"))
        if isinstance(attach, str) and attach and place_type in PLACE_TYPES:
            out.setdefault(attach, place_type)
    return out


def plan(places, map_layout, asset_place_types):
    """逐条给出 (place, type, 依据, 动作)。

    动作：keep（已有合法 type）/ invalid（已有 type 越界）/ skip（L1）/
    set（可推导并写回）/ unknown（名称看不出，保持为空）。
    """
    explicit = explicit_place_types(map_layout, asset_place_types)
    rows = []
    for p in places:
        if not isinstance(p, dict):
            continue
        cur = p.get("type")
        if cur is not None:
            if cur in PLACE_TYPES:
                rows.append((p, cur, "已有 type", "keep"))
            else:
                rows.append((p, cur, f"已有 type 越界：{cur}", "invalid"))
            continue
        if p.get("level") == 1:
            rows.append((p, None, "L1 由 branch 表达", "skip"))
            continue
        got = explicit.get(p.get("id"))
        why = "显式配图素材"
        if not got:
            got = type_place(p.get("name") or "")
            why = "名称类型"
        if got:
            rows.append((p, got, why, "set"))
        else:
            rows.append((p, None, "名称看不出类型", "unknown"))
    return rows


def write_back(book, data, rows) -> int:
    """把动作是 set 的地点写回 atlas/；有改动时由 write_atlas 同步 manifest 校验和。"""
    changed = 0
    for p, got, _why, action in rows:
        if action == "set" and p.get("type") is None:
            p["type"] = got
            changed += 1
    if changed:
        write_atlas(book, data)
    return changed
