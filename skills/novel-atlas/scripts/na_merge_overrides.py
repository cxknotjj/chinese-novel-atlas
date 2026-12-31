# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/overrides.py 生成，请勿手改。
"""merge_overrides.json 的读取：merge 白名单、split 黑名单、canonical 指定、important 补标。"""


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


def important_ids(overrides: dict) -> list:
    """`important` 白名单（最终实体 id 列表）：非空时必须是字符串数组，否则报错退出。

    返回去重保序的字符串列表（元素两端空白 strip 后非空）；缺省或空数组返回 []。
    """
    if not isinstance(overrides, dict):
        raise SystemExit("merge_overrides.json 必须是 JSON 对象")
    raw = overrides.get("important")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise SystemExit("merge_overrides.json 的 important 必须是非空字符串数组")
    out, seen = [], set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise SystemExit("merge_overrides.json 的 important 必须是非空字符串数组（含非法元素）")
        val = item.strip()
        if val not in seen:
            seen.add(val)
            out.append(val)
    return out
