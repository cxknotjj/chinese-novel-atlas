# 由 scripts/sync_skills.py 从 scripts/novel_atlas/refs.py 生成，请勿手改。
"""实体引用索引：字面 id、派生 id、唯一正名与歧义正名只在这里解析。

批次自检（lint）、合并前复查与合并阶段的端点重映射共用这一份口径。此前
lint 的 `KnownRefs` 与 merge 的 `name_map` / `resolve_ref` 各写一套，bug 40/51
都是两边对「留空 id 的派生 id」「同名不同类算不算歧义」判断不一致造成的。

**哪个字段允许哪种引用**也在这里声明（`REFERENCES`）：范围（本批 / 本批 +
目录）与允许的写法（id / 派生 id / 正名）各只有一处定义，lint 与 merge 读同一
张表。别名一律不在 `forms` 里——它可以并簇，但不能当引用写进批次。
"""

from dataclasses import dataclass, field

from .names import GENERIC_NAME_RE, entity_id, norm, place_id

# 实体引用的三种写法。别名不在其中：别名用于并簇，不用于引用。
ENTITY_FORMS = frozenset({"id", "derived", "name"})
# 生平检查点 / 首现简介可引用的三类域（各自 id 空间，正名跨域同名算歧义）。
ATLAS_DOMAINS = ("entities", "places", "concepts")


@dataclass(frozen=True)
class RefSpec:
    """一个引用字段的契约。

    - `scope`：`"local"` 只在本批解析；`"catalog"` 本批加上已落地目录；
    - `forms`：允许的写法，`ENTITY_FORMS` 的子集；
    - `field`：展示名（`chapters[].new_entities`），文档从这里渲染；
    - `note`：给文档的一句话说明。
    """

    scope: str
    forms: frozenset
    field: str
    note: str = ""


REFERENCES: dict[str, RefSpec] = {
    "relations.s": RefSpec("catalog", ENTITY_FORMS, "relations[].s"),
    "relations.t": RefSpec("catalog", ENTITY_FORMS, "relations[].t"),
    "chapters.battles.a": RefSpec("catalog", ENTITY_FORMS, "chapters[].battles[].a",
                                  "参战方必须是人物"),
    "chapters.battles.b": RefSpec("catalog", ENTITY_FORMS, "chapters[].battles[].b",
                                  "参战方必须是人物"),
    "chapters.new_entities": RefSpec("local", ENTITY_FORMS, "chapters[].new_entities",
                                     "本批首次登场；跨批的已在前面批次登记过"),
    "chapters.new_foreshadows": RefSpec("local", frozenset({"id"}),
                                        "chapters[].new_foreshadows",
                                        "只写本批显式写了 id 的伏笔；id 留空派生的不写"),
    "mentions.entity": RefSpec("catalog", ENTITY_FORMS, "mentions[].entity",
                               "out/mentions-NN.json 提及条目指向的实体"),
    "briefs.entity": RefSpec(
        "catalog", ENTITY_FORMS, "briefs[].entity",
        "out/briefs-NN.json 首现简介指向的实体 / 地点 / 概念；同名跨域可写 "
        "entity: / place: / concept: 前缀"),
}

# 首现简介引用可带域限定前缀（仅 briefs.entity 使用，避免放开其它引用字段）。
BRIEF_DOMAIN_PREFIXES = {"entity": "entities", "place": "places", "concept": "concepts"}


def split_domain_ref(value):
    """拆分 briefs.entity 的域限定前缀；未带前缀返回 (None, 原值)。"""
    if not isinstance(value, str):
        return None, value
    for prefix, domain in BRIEF_DOMAIN_PREFIXES.items():
        marker = prefix + ":"
        if value.startswith(marker):
            return domain, value[len(marker):]
    return None, value


def spec_for(path: str) -> RefSpec | None:
    """引用字段的契约；未登记返回 None（调用方不许静默按默认范围放行）。"""
    return REFERENCES.get(path)


def resolve_value(index: "EntityIndex", path: str, value):
    """按字段契约解析引用；未登记的路径抛 KeyError（开发期错误，不是数据错误）。"""
    return index.ref(value, REFERENCES[path].forms)


@dataclass
class EntityIndex:
    """可解析引用的集合。

    - `ids`：字面 id（含地点、概念等非实体 id）；
    - `derived_ids`：留空 id 的实体按 `entity_id(name, type)` 派生的 id；
    - `types`：实体 id → type，只有实体有条目；
    - `name_ids`：唯一正名 → 实体 id，同名多类型时不收；
    - `ambiguous`：同名多类型的正名，只能给提示，不能猜；
    - `renames`：合并阶段的旧 id → 最终 id，批次阶段为空；
    - `domains`：id → entities / places / concepts；
    - `domain_name_ids`：域 → (域内唯一正名 → id)，供 briefs.entity 域限定引用。
    """

    ids: set[str] = field(default_factory=set)
    derived_ids: set[str] = field(default_factory=set)
    types: dict[str, str | None] = field(default_factory=dict)
    name_ids: dict[str, str] = field(default_factory=dict)
    ambiguous: set[str] = field(default_factory=set)
    renames: dict[str, str] = field(default_factory=dict)
    domains: dict[str, str] = field(default_factory=dict)
    domain_name_ids: dict[str, dict[str, str]] = field(default_factory=dict)

    @classmethod
    def from_batches(cls, batches, include_domains: bool = False) -> "EntityIndex":
        """汇总批次里可引用的实体，口径与 merge 的批次读取一致。

        留空 id 的实体按 `entity_id(name, type)` 派生（引用端算不出 sha1，只能
        查表）；同名同类型会被 merge 按 (正名, type) 并成一条，按排序取一个
        代表 id；同名不同类型无法判断指谁，进 `ambiguous`。

        「姓氏+氏」是特例：merge 会按 group 拆成不同记录，正名无法唯一指向。
        只有同名分属多个 group 时才判为歧义；同一 group 或唯一记录仍可解析。
        """
        ids, derived, types, domains = set(), set(), {}, {}
        name_types, name_ids, name_groups = {}, {}, {}
        domain_types: dict[str, dict[str, set]] = {}
        domain_names: dict[str, dict[str, set]] = {}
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
                        ids.add(ident)
                    elif key == "entities":
                        ident = entity_id(item.get("name"), item.get("type"))
                        derived.add(ident)
                    elif key == "places" and include_domains and str(item.get("name") or "").strip():
                        ident = place_id(str(item.get("name")).strip())
                        if ident:
                            derived.add(ident)
                    else:
                        continue
                    if key == "entities":
                        types[ident] = item.get("type")
                        if include_domains:
                            domains[ident] = key
                        nk = norm(item.get("name") or "")
                        if nk:
                            name_types.setdefault(nk, set()).add(item.get("type"))
                            name_ids.setdefault(nk, set()).add(ident)
                            name_groups.setdefault(nk, set()).add(item.get("group") or "")
                            if include_domains:
                                domain_types.setdefault(key, {}).setdefault(
                                    nk, set()).add(item.get("type"))
                                domain_names.setdefault(key, {}).setdefault(
                                    nk, set()).add(ident)
                    elif include_domains and key in ("places", "concepts"):
                        domains.setdefault(ident, key)
                        nk = norm(item.get("name") or "")
                        if nk:
                            label = key if key == "places" else f"concepts:{item.get('kind') or ''}"
                            name_types.setdefault(nk, set()).add(label)
                            name_ids.setdefault(nk, set()).add(ident)
                            domain_types.setdefault(key, {}).setdefault(
                                nk, set()).add(label)
                            domain_names.setdefault(key, {}).setdefault(
                                nk, set()).add(ident)
        split_generic = {
            nk for nk, groups in name_groups.items()
            if GENERIC_NAME_RE.match(nk) and len(groups) > 1
        }
        domain_name_ids = {}
        for key, names in domain_names.items():
            labels = domain_types.get(key, {})
            domain_name_ids[key] = {
                nk: sorted(hits)[0]
                for nk, hits in names.items()
                if len(labels.get(nk, set())) == 1
                and not (key == "entities" and nk in split_generic)
            }
        return cls(
            ids=ids,
            derived_ids=derived,
            types=types,
            name_ids={nk: sorted(hits)[0] for nk, hits in name_ids.items()
                      if len(name_types[nk]) == 1 and nk not in split_generic},
            ambiguous={nk for nk, kinds in name_types.items() if len(kinds) > 1}
                      | split_generic,
            domains=domains,
            domain_name_ids=domain_name_ids,
        )

    @classmethod
    def from_atlas(cls, data: dict) -> "EntityIndex":
        """由 atlas 数据构建三类域（entities / places / concepts）的可解析索引。

        引用允许字面 id 或跨三类域唯一的正名；同一正名落在两个不同 id（含跨域同名）
        时记为歧义，不猜。
        """
        ids, types, domains = set(), {}, {}
        name_ids: dict[str, set[str]] = {}
        names_by_domain: dict[str, dict[str, set[str]]] = {}
        for domain in ATLAS_DOMAINS:
            for item in data.get(domain) or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                ident = str(item["id"])
                ids.add(ident)
                domains[ident] = domain
                if domain == "entities":
                    types[ident] = item.get("type")
                nk = norm(item.get("name") or "")
                if nk:
                    name_ids.setdefault(nk, set()).add(ident)
                    names_by_domain.setdefault(domain, {}).setdefault(
                        nk, set()).add(ident)
        domain_name_ids = {
            domain: {nk: sorted(hits)[0] for nk, hits in names.items() if len(hits) == 1}
            for domain, names in names_by_domain.items()
        }
        return cls(
            ids=ids,
            types=types,
            name_ids={nk: sorted(hits)[0] for nk, hits in name_ids.items() if len(hits) == 1},
            ambiguous={nk for nk, hits in name_ids.items() if len(hits) > 1},
            domains=domains,
            domain_name_ids=domain_name_ids,
        )

    @classmethod
    def from_entities(cls, entities) -> "EntityIndex":
        """由已合并的 atlas 实体列表建索引：id → id，唯一正名 → id。"""
        ids, types = set(), {}
        names: dict[str, set[str]] = {}
        for item in entities or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            ident = str(item["id"])
            ids.add(ident)
            types[ident] = item.get("type")
            nk = norm(item.get("name") or "")
            if nk:
                names.setdefault(nk, set()).add(ident)
        return cls(
            ids=ids,
            types=types,
            name_ids={nk: sorted(v)[0] for nk, v in names.items() if len(v) == 1},
            ambiguous={nk for nk, v in names.items() if len(v) > 1},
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
        domain_name_ids = {
            domain: dict(names) for domain, names in other.domain_name_ids.items()}
        for domain, names in self.domain_name_ids.items():
            domain_name_ids.setdefault(domain, {}).update(names)
        return EntityIndex(
            ids=self.ids | other.ids,
            derived_ids=self.derived_ids | other.derived_ids,
            types={**other.types, **self.types},
            name_ids={**other.name_ids, **self.name_ids},
            ambiguous=self.ambiguous | other.ambiguous,
            renames={**other.renames, **self.renames},
            domains={**other.domains, **self.domains},
            domain_name_ids=domain_name_ids,
        )

    def ref(self, value, forms=ENTITY_FORMS):
        """按允许的写法解析；不接受的写法返回 None，不猜。"""
        if not isinstance(value, str) or not value:
            return None
        if "id" in forms:
            hit = self.renames.get(value)
            if hit:
                return hit
            if value in self.ids:
                return value
        if "derived" in forms and value in self.derived_ids:
            return self.renames.get(value, value)
        if "name" in forms:
            return self.name_ids.get(norm(value))
        return None

    def ref_domain(self, value, forms=ENTITY_FORMS):
        """解析 briefs.entity：支持 entity: / place: / concept: 域限定前缀。

        未带前缀时与 `ref()` 同口径；带前缀时仅在指定域内解析 id / 派生 id /
        域内唯一正名，域内仍歧义则返回 None，不猜。
        """
        domain, raw = split_domain_ref(value)
        if domain is None:
            return self.ref(value, forms)
        if not isinstance(raw, str) or not raw:
            return None
        if "id" in forms:
            hit = self.renames.get(raw)
            if hit:
                return hit if self.domains.get(hit) == domain else None
            if raw in self.ids:
                return raw if self.domains.get(raw) == domain else None
        if "derived" in forms and raw in self.derived_ids:
            cand = self.renames.get(raw, raw)
            return cand if self.domains.get(cand) == domain else None
        if "name" in forms:
            return self.domain_name_ids.get(domain, {}).get(norm(raw))
        return None

    def domain_hint(self, value) -> str:
        """域限定引用失败时，给同名跨域歧义的提示。"""
        if split_domain_ref(value)[0] is not None:
            return ""
        if norm(str(value or "")) in self.ambiguous:
            return "；同名跨域时可写成 entity:<名字> / place:<名字> / concept:<名字>"
        return ""

    def resolve(self, value):
        """把引用换成实体 id；空值、歧义与查无此人返回 None，不猜。"""
        return self.ref(value)

    def hint(self, value) -> str:
        """歧义正名给一句可操作的提示，否则空串。"""
        if norm(str(value)) in self.ambiguous:
            return ("；该正名在目录里对应多个实体"
                    "（同名不同类型，或泛称分属不同 group），请改写成实体 id")
        return ""
