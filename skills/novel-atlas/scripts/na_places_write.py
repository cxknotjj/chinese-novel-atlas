# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places/write.py 生成，请勿手改。
"""把可推导的 level 写回两处：atlas 供本轮用，overrides 供下次 merge 重建。"""

from __future__ import annotations

from ..merge.places import (PLACE_FIELDS, add_place_overrides, read_place_overrides,
                            write_place_overrides)
from ..store import write_atlas


def write_back(book, data, filled):
    """overrides 里已有的条目（人工结论）一律不动，人工大过脚本。"""
    additions = []
    for p, got, _why, _ok in filled:
        entry = {"id": p.get("id")}
        for k in PLACE_FIELDS:
            if k in got:
                entry[k] = got[k]
            elif k in p:
                entry[k] = p[k]
        additions.append(entry)
    merged = add_place_overrides(read_place_overrides(book), additions)
    write_place_overrides(book, merged)
    target = write_atlas(book, data)
    return target, len(additions)
