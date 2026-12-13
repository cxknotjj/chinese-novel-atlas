# 由 scripts/sync_skills.py 从 scripts/novel_atlas/refs.py 生成，请勿手改。
"""实体引用索引：字面 id、派生 id、唯一正名与歧义正名只在这里解析。

批次自检（lint）、合并前复查与合并阶段的端点重映射共用这一份口径。此前
lint 的 `KnownRefs` 与 merge 的 `name_map` / `resolve_ref` 各写一套，bug 40/51
都是两边对「留空 id 的派生 id」「同名不同类算不算歧义」判断不一致造成的。
"""

from dataclasses import dataclass, field

from .names import entity_id, norm


@dataclass
class EntityIndex:
    """可解析引用的集合。

    - `ids`：字面 id 与留空实体的派生 id（含地点、概念等非实体 id）；
    - `types`：实体 id → type，只有实体有条目；
    - `name_ids`：唯一正名 → 实体 id，同名多类型时不收；
    - `ambiguous`：同名多类型的正名，只能给提示，不能猜；
    - `renames`：合并阶段的旧 id → 最终 id，批次阶段为空。
    """

    ids: set[str] = field(default_factory=set)
    types: dict[str, str | None] = field(default_factory=dict)
    name_ids: dict[str, str] = field(default_factory=dict)
    ambiguous: set[str] = field(default_factory=set)
    renames: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_batches(cls, batches) -> "EntityIndex":
        """汇总批次里可引用的实体，口径与 merge 的批次读取一致。

        留空 id 的实体按 `entity_id(name, type)` 派生（引用端算不出 sha1，只能
        查表）；同名同类型会被 merge 按 (正名, type) 并成一条，按排序取一个
        代表 id；同名不同类型无法判断指谁，进 `ambiguous`。
        """
        ids, types = set(), {}
        name_types, name_ids = {}, {}
        for _, batch in batches:
            if not isinstance(batch, dict):
                continue
            for key in ("entities", "places", "concepts", "foreshadows", "volumes"):
                for item in batch.get(key) or []:
                    if not isinstance(item, dict):
                        continue
                    ident = item.get("id")
                    if ident:
                        ident = str(ident)
                    elif key == "entities":
                        ident = entity_id(item.get("name"), item.get("type"))
                    else:
                        continue
                    ids.add(ident)
                    if key != "entities":
                        continue
                    types[ident] = item.get("type")
                    nk = norm(item.get("name") or "")
                    if nk:
                        name_types.setdefault(nk, set()).add(item.get("type"))
                        name_ids.setdefault(nk, set()).add(ident)
        return cls(
            ids=ids,
            types=types,
            name_ids={nk: sorted(hits)[0] for nk, hits in name_ids.items()
                      if len(name_types[nk]) == 1},
            ambiguous={nk for nk, kinds in name_types.items() if len(kinds) > 1},
        )

    @classmethod
    def from_name_map(cls, id_map, name_map) -> "EntityIndex":
        """合并阶段：旧 id / 最终 id → 最终 id；正名值为 None 的是歧义。"""
        id_map = id_map or {}
        name_map = name_map or {}
        return cls(
            ids=set(id_map),
            name_ids={nk: final for nk, final in name_map.items() if final},
            ambiguous={nk for nk, final in name_map.items() if not final},
            renames=dict(id_map),
        )

    def merged(self, other: "EntityIndex") -> "EntityIndex":
        """叠加另一个索引，本索引优先；用于单批校验时把目录并到本批上。"""
        return EntityIndex(
            ids=self.ids | other.ids,
            types={**other.types, **self.types},
            name_ids={**other.name_ids, **self.name_ids},
            ambiguous=self.ambiguous | other.ambiguous,
            renames={**other.renames, **self.renames},
        )

    def resolve(self, value):
        """把引用换成实体 id；空值、歧义与查无此人返回 None，不猜。"""
        if not isinstance(value, str) or not value:
            return None
        hit = self.renames.get(value)
        if hit:
            return hit
        if value in self.ids:
            return value
        return self.name_ids.get(norm(value))

    def hint(self, value) -> str:
        """歧义正名给一句可操作的提示，否则空串。"""
        if norm(str(value)) in self.ambiguous:
            return "；该正名在目录里对应多个类型不同的实体，请改写成实体 id"
        return ""
