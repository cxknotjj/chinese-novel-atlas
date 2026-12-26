# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/mentions.py 生成，请勿手改。
"""合并提及批次 `out/mentions-*.json` 为 `entity_mentions` 切片。

坐标与匹配类型的聚合口径在 `novel_atlas/mentions.py`，这里只做引用解析（走
`refs` 契约，旧 id 经 `id_map` 重映射、唯一正名解析为最终 id）与存活实体过滤。
"""

from __future__ import annotations

from ..mentions import aggregate_entity_mentions
from ..refs import ENTITY_FORMS


def merge_mentions(mention_docs, index, character_ids) -> list[dict]:
    """mention_docs: [(批号, doc)]；index: 合并阶段的 EntityIndex（含 renames）。

    `character_ids` 为最终存活 character 实体 id 集合；非人物提及即使混入旧文件也不进产物。
    """
    pairs = []
    for _, doc in mention_docs:
        for item in (doc or {}).get("mentions") or []:
            if not isinstance(item, dict):
                continue
            eid = index.ref(item.get("entity"), ENTITY_FORMS)
            if eid and eid in character_ids:
                pairs.append((eid, item))
    return aggregate_entity_mentions(pairs)
