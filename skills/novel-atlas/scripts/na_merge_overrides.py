# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/overrides.py 生成，请勿手改。
"""merge_overrides.json 的读取：merge 白名单、split 黑名单、canonical 指定。"""


def split_map(overrides: dict) -> dict:
    """`split` 转成双向表：任一侧写了对方都算禁止并簇。"""
    split = {}
    for one, others in (overrides.get("split") or {}).items():
        split.setdefault(one, set()).update(others)
        for other in others:
            split.setdefault(other, set()).add(one)
    return split


def merge_pairs(overrides: dict) -> list:
    """`merge` 里只有长度为 2 的对是有意义的。"""
    return [p for p in (overrides.get("merge") or []) if len(p) == 2]


def canonical_map(overrides: dict) -> dict:
    return overrides.get("canonical") or {}
