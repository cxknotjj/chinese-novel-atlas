# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/common.py 生成，请勿手改。
"""validate 各校验域共用的数值判断与索引。

`num` 原来写在 `scripts/validate.py` 的模块顶层，拆包后 schema / refs / places
都要用；`AtlasIndex` 是校验过程中反复查的四张表（实体 / 地点 / 境界 / 伏笔），
建一次传下去，避免每个校验域各自再写一遍 `{x["id"]: x for x in ...}`。
"""

from __future__ import annotations

from dataclasses import dataclass


def num(x):
    """是数字且不是 bool：bool 是 int 的子类，`isinstance(True, int)` 为真。"""
    return isinstance(x, (int, float)) and not isinstance(x, bool)


@dataclass(frozen=True)
class AtlasIndex:
    """按 id 索引的四张表，外加 id → 所属集合 的全局唯一表。"""

    ids: dict
    ent: dict
    place: dict
    realm: dict
    fs: dict


def build_index(data, ids):
    return AtlasIndex(
        ids=ids,
        ent={e.get("id"): e for e in data.get("entities") or []},
        place={p.get("id"): p for p in data.get("places") or []},
        realm={r.get("id"): r for r in data.get("realms") or []},
        fs={f.get("id"): f for f in data.get("foreshadows") or []},
    )
