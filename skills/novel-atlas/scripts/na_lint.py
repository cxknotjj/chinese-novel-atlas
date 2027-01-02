# 由 scripts/sync_skills.py 从 scripts/novel_atlas/lint.py 生成，请勿手改。
"""lint.py — 批次自检规则：单批 check() 与跨批 check_cross_batch()。

规则从 scripts/lint_batch.py 迁入，错误码、文案与校验顺序保持不变；
CLI 只负责参数解析、台账与输出。merge 前复查直接 import 本模块，
包不再反向依赖入口脚本。
"""

from __future__ import annotations

import re

from .attrs_rules import declared_keys as _attr_declared_keys
from .book import CONFIDENCE_RANK
from .batches import batch_range
from .collections import field_value
from .diagnostics import LEVEL_ERROR, LEVEL_WARNING, Report
from .enums import (CONCEPT_KINDS, EMOTIONS, ENTITY_TYPES, GEO_BRANCHES,
                    HOOK_TYPES, MENTION_CONFIDENCES, MENTION_MATCHES,
                    PLACE_TYPES, RELATION_TYPES)
from .evidence import EvidenceChecker, read_chapter_lines
from .hook_rules import HOOK_ACTIVE_TYPES
from .mentions import parse_para_coord
from .names import GENERIC_NAME_RE, entity_id, is_generic_alias, norm, place_id
from .places_taxonomy import type_level as place_type_level
from .refs import ENTITY_FORMS, EntityIndex, resolve_value, spec_for
from .spoilers import first_spoiler_mark
from .briefs.core import CP_KEYS, CP_REQUIRED
from .brief_batches import brief_targets_for

CONFIDENCE_LEVELS = set(CONFIDENCE_RANK)
ID_RE = re.compile(r"^[a-z0-9_]+$")
# 占位式 id：多个实体共用同一个，merge 无从判断它指谁。
PLACEHOLDER_ID_RE = re.compile(r"^e_(?:(?:new|tmp|temp|null|none)_?\d{1,6}|\d{1,4})$")


def _entity_parent_msg(name, parent):
    """parent 写实体 id 的统一文案：单批/跨批共用，--all 好去重。"""
    return (f"地点 {name} 的 parent={parent} 是实体 id；parent 只表达地理包含，"
            "必须写地点 id 或地名。势力归属放 attrs.所属势力（势力有驻地地点时挂驻地）")


def _place_ident(p):
    """地点的有效 id：显式 id 优先，缺省按规范地名派生；都没有返回 None。

    批次允许地点不写 id（merge 会按规范地名确定性派生，同名跨批同 id），
    单批与跨批规则都按这个有效 id 判断冲突、重复与引用。
    """
    if not isinstance(p, dict):
        return None
    if p.get("id"):
        return str(p["id"])
    name = str(p.get("name") or "").strip()
    return place_id(name) if name else None


def _realm_index(realms):
    """由 realms.json 建境界名索引：(id -> (主名, 名称集合), 名称 -> id 集合, id -> family)。

    realms 接受 realms.json 的 dict（取其中的 realms 列表）或列表本身；
    缺失/形状不对时返回 None（跳过 realm-note 规则）。
    """
    items = realms.get("realms") if isinstance(realms, dict) else realms
    if not isinstance(items, list):
        return None
    own, by_name, families = {}, {}, {}
    for r in items:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        rid = str(r["id"])
        primary = str(r.get("name") or "").strip()
        names = {primary} if primary else set()
        names.update(str(a).strip() for a in (r.get("aliases") or [])
                     if str(a or "").strip())
        own[rid] = (primary or rid, names)
        families[rid] = r.get("family")
        for n in names:
            by_name.setdefault(n, set()).add(rid)
    return own, by_name, families


# 目录索引沿用旧名字：设计文档与既有调用方按 KnownRefs 称呼它，实现已收敛到
# refs.EntityIndex（引用解析的唯一出处）。
KnownRefs = EntityIndex


def entity_keys(batch):
    """本批实体的 (归一化正名, type) → 有效 id 集合。

    按批次顺序累加它，就是后续批次的「目录」口径（正名 + 类型已出现过、
    曾经用过的有效 id），供泛称正名的 id 规则判断目录里是否已有同名同类型。
    """
    keys = {}
    if not isinstance(batch, dict):
        return keys
    for item in batch.get("entities") or []:
        if not isinstance(item, dict):
            continue
        nk = norm(item.get("name") or "")
        if not nk:
            continue
        eid = str(item["id"]) if item.get("id") else entity_id(item.get("name"), item.get("type"))
        keys.setdefault((nk, item.get("type") or "character"), set()).add(eid)
    return keys


def add_entity_keys(seen, batch):
    """把一批实体的 (归一化正名, type) → 有效 id 并入 seen；返回 seen。"""
    for key, ids in entity_keys(batch).items():
        seen.setdefault(key, set()).update(ids)
    return seen


def check(batch, meta, chapters_dir, records=None, known=None, declaration=None,
          realms=None, attrs_rules=None, prior_entities=None):
    """返回 (errors, warnings)；records 给定时顺带收集带错误码的明细。

    known 是 EntityIndex：目录里已有的实体 id、类型、唯一正名与歧义正名。
    关系端点允许引用前面批次建立的实体，与 batch_template 的口径一致；
    new_entities 仍只认本批。known=None 表示只校验本批。
    declaration 是书根 collections.json 的归一化声明（没有声明书为 None）：
    给了就按声明校验 collection 标签与图鉴字段。
    realms 是书根 realms.json（没有就 None）：给了就校验 power_history 的
    note 里写的境界名与 realm id 是否对得上。
    attrs_rules 是书根 attrs.rules.txt（没有就 None）：给了就按封闭词表校验实体
    attrs，写了词表外的键直接报 error。
    prior_entities 是本批之前批次的 `entity_keys` 累加结果：给了就校验泛称正名
    跨批再现（目录里已有同名同类型时，id 留空且无 same_as 报 generic_name_id_required）。
    """
    attr_declared = _attr_declared_keys(attrs_rules) if attrs_rules else None
    has_catalog = known is not None

    report = Report()

    def err(code, msg):
        report.err(code, msg)

    def warn(code, msg):
        report.warn(code, msg)

    def result():
        if records is not None:
            records.extend(report.records())
        return report.messages(LEVEL_ERROR), report.messages(LEVEL_WARNING)

    if not isinstance(batch, dict):
        err("batch_not_object", "批次不是 JSON 对象")
        return result()

    ids = set()
    name_index: dict[str, set[str]] = {}
    for key in ("entities", "foreshadows", "places", "concepts", "volumes"):
        for item in batch.get(key) or []:
            if not isinstance(item, dict):
                err("item_not_object", f"{key} 有非对象条目")
                continue
            ident = item.get("id")
            if not ident:
                # 新实体、新地点、新伏笔都允许不写 id：merge 会按名字/内容派生一个
                # 确定性的（实体按 name + type，地点按规范地名，伏笔按 content）。
                # 其它集合的 id 是引用键，仍必须写。但已有 id 必须是合法形态，且不能
                # 是「占位 id」。
                if key == "places" and str(item.get("name") or "").strip():
                    pass
                elif key == "foreshadows" and str(item.get("content") or "").strip():
                    pass
                elif key != "entities":
                    err("id_missing", f"{key} 的条目必须有 id")
            elif not ID_RE.fullmatch(str(ident)):
                err("id_format", f"{key} 的 id 不符合 ^[a-z0-9_]+$：{ident}")
            elif PLACEHOLDER_ID_RE.match(str(ident)):
                # e_new_001 / e_001 / e_1 这类占位 id 会被多个实体共用，
                # merge 无从判断它指谁（同名可并，同 id 多名是硬冲突）。
                err("id_placeholder",
                    f"{key} 的 id 是占位写法：{ident}；新实体请留空 id 让脚本派生，或用名字拼写")
            elif ident in ids:
                err("id_duplicate", f"id 重复：{ident}")
            else:
                ids.add(ident)
            if key in ("entities", "places", "concepts") and item.get("desc"):
                warn("batch_desc_residual",
                     f"{key} 条目 {ident or item.get('name') or '?'} 写了 desc；"
                     "分析期不再写简介，首现简介请写 out/briefs-NN.json")
            if key == "entities":
                # 留空 id 的实体按 merge 的规则派生 id；这里只为收集正名与类型，
                # 引用解析统一走 EntityIndex.from_batches。
                eid = str(ident) if ident else entity_id(item.get("name"), item.get("type"))
                nkey = norm(item.get("name") or "")
                if nkey:
                    name_index.setdefault(nkey, set()).add(eid)
                if item.get("type") not in ENTITY_TYPES:
                    err("entity_type_invalid", f"实体 {ident} 的 type 越界：{item.get('type')}")
                if "important" in item and not isinstance(item.get("important"), bool):
                    err("entity_important_invalid",
                        f"实体 {eid or item.get('name') or '?'} 的 important 应为布尔值"
                        f"（true / false）：{item.get('important')!r}")
                if len(item.get("desc") or "") > 150:
                    warn("entity_desc_too_long", f"实体 {ident} 简介超过 150 字")
                hit = first_spoiler_mark(item.get("desc"))
                if hit:
                    warn("entity_desc_spoiler",
                         f"实体 {ident or item.get('name') or '?'} 的 desc 含「{hit}」；"
                         "有生平的实体简介由生平概要替代，没有生平时会原样展示全书视角说明，"
                         "改成登场时可见的信息")
                # 职务/称谓/外貌描述不是这个人的名字：不指向具体的人，写进 aliases
                # 会污染展示与提及频次统计。抽取阶段就提醒（词表可能误伤专称，只报 warning）。
                for alias in item.get("aliases") or []:
                    if is_generic_alias(alias):
                        warn("entity_alias_generic",
                             f"实体 {ident or item.get('name') or '?'} 的别名「{alias}」"
                             "像身份 / 职务 / 外貌 / 类别泛称，不指向具体的人："
                             "泛称不要写进 aliases（会污染展示与提及频次统计）；"
                             "确为原文专称可保留")
                # 泛称正名不能只靠名字当作身份：同名泛称再现时，derived id 只是按名字
                # 哈希撞车，merge 不会再按同名合并。必须在写批次时把身份说清楚。
                if prior_entities is not None:
                    nk = norm(item.get("name") or "")
                    typ = item.get("type") or "character"
                    seen_ids = prior_entities.get((nk, typ)) if nk else None
                    if (seen_ids and is_generic_alias(nk)
                            and not item.get("id") and not item.get("same_as")):
                        shown = "、".join(sorted(seen_ids)[:2])
                        err("generic_name_id_required",
                            f"实体「{item.get('name')}」（泛称正名）id 留空，但目录里已有"
                            f"同名同类型实体（{shown}）：同一实体请沿用其 id 或写 same_as "
                            "指向它；不同人请手写可区分 id（如 e_bai_furen_a）")
                if attr_declared is not None:
                    obj = item.get("attrs")
                    if isinstance(obj, dict):
                        for k in obj:
                            if k not in attr_declared:
                                err("attrs_key_undeclared",
                                    f"实体 {ident or item.get('name') or '?'} 的 attrs "
                                    f"键「{k}」不在 attrs.rules.txt 的规范键/临时键里；"
                                    "改用已有规范键，或由父 agent 在规则文件里登记新键")

    # 引用解析的唯一出处：本批索引 + 目录索引（本批优先）。
    local = EntityIndex.from_batches([("", batch)])
    index = local.merged(known) if has_catalog else local
    local_names = set(name_index)

    # 同名**不同类型**才是歧义：引用写正名判断不了指谁。同名同类型会被 merge
    # 按 (正名, type) 并成一条，写正名指向明确，不算歧义；但「姓氏+氏」分属
    # 不同 group 时 merge 会拆成多条，正名同样指不清，由 EntityIndex 判歧义。
    for nkey, hits in sorted(name_index.items()):
        kinds = {str(local.types.get(h)) for h in hits}
        if len(kinds) > 1:
            kinds_text = "、".join(sorted(kinds))
            err("entity_name_ambiguous",
                f"实体正名「{nkey}」在本批对应类型不同的实体（{kinds_text}）："
                "引用写正名指不清，请写成更完整的正名；确属两个实体就按模板手写可区分的 id")

    def ref_ok(path, value) -> bool:
        """按 `refs.REFERENCES` 的契约判断引用是否可解析。

        范围（本批 / 本批 + 目录）与允许的写法（id / 派生 id / 正名）都从表里
        读，规则函数不再各自决定。本批同名多类型也算「出现过」：这类输入已由
        entity_name_ambiguous 单独报错，再补一条「端点不存在」只是重复噪音。

        「姓氏+氏」分属不同 group 时 merge 不按正名解析（见 #51），这里同样
        不放行；否则 lint 会放行一个 merge 必然解析不出的引用。
        """
        spec = spec_for(path)
        scope = local if spec.scope == "local" else index
        if scope.ref(value, spec.forms) is not None:
            return True
        nkey = norm(str(value))
        return ("name" in spec.forms and nkey in local_names
                and not GENERIC_NAME_RE.match(nkey))


    def _collections():
        """图鉴标签与字段：按书根声明校验（无声明时写了标签也算错）。"""
        cols = {c["id"]: c for c in (declaration or {}).get("collections") or []}
        for key, items in (("entities", batch.get("entities") or []),
                           ("concepts", batch.get("concepts") or [])):
            for item in items:
                if not isinstance(item, dict) or "collection" not in item:
                    continue
                ident = item.get("id") or item.get("name") or "?"
                tags = item.get("collection")
                if not isinstance(tags, list) or any(
                        not isinstance(t, str) or not t.strip() for t in tags):
                    err("collection_invalid",
                        f"{key} 条目 {ident} 的 collection 应为字符串数组")
                    continue
                if not tags:
                    continue
                attrs = item.get("attrs") if isinstance(item.get("attrs"), dict) else {}
                allowed_keys = set()
                names = []
                for cid in dict.fromkeys(tags):
                    c = cols.get(cid)
                    if c is None:
                        if declaration is None:
                            err("collection_unknown",
                                f"{key} 条目 {ident} 写了 collection={cid}，"
                                "但本书没有 collections.json 声明")
                        else:
                            err("collection_unknown",
                                f"{key} 条目 {ident} 引用了未声明的图鉴：{cid}")
                        continue
                    names.append(c["name"])
                    if key == "entities":
                        if item.get("type") not in c["entity_types"]:
                            err("collection_source_invalid",
                                f"实体 {ident}（type={item.get('type')}）不在图鉴「{c['name']}」"
                                f"允许的来源内（{'、'.join(c['entity_types']) or '无'}）")
                    elif item.get("kind") not in c["concept_kinds"]:
                        err("collection_source_invalid",
                            f"概念 {ident}（kind={item.get('kind')}）不在图鉴「{c['name']}」"
                            f"允许的来源内（{'、'.join(c['concept_kinds']) or '无'}）")
                    for f in c["fields"]:
                        allowed_keys.add(f["key"])
                        allowed_keys.update(f["aliases"])
                        val = field_value(attrs, f)
                        if f["required"] and (val is None or (
                                isinstance(val, str) and not val.strip())):
                            warn("collection_field_required",
                                 f"{key} 条目 {ident} 缺少图鉴「{c['name']}」的必填字段「{f['key']}」"
                                 "（若是后续批次的增量更新可忽略，合并后按完整 attrs 校验）")
                            continue
                        if val is None:
                            continue
                        if f["type"] == "enum" and val not in f["values"]:
                            err("collection_enum_invalid",
                                f"{key} 条目 {ident} 的「{f['key']}」={val!r} 不在图鉴"
                                f"「{c['name']}」的枚举里（{' / '.join(f['values'])}）")
                        elif f["type"] == "number" and not (
                                isinstance(val, (int, float)) and not isinstance(val, bool)):
                            err("collection_number_invalid",
                                f"{key} 条目 {ident} 的「{f['key']}」应为数值，当前 {val!r}")
                if names:
                    for k in attrs:
                        if k not in allowed_keys:
                            warn("collection_attrs_undeclared",
                                f"{key} 条目 {ident} 的 attrs 键「{k}」未在图鉴"
                                f"「{'、'.join(names)}」声明中；确认不是拼写错，或补进字段声明")

    def _entities():
        # power_history 的章号回退、同一条重复，merge 后会在 validate.py 规则6 集中爆；
        # 批次阶段就报出来，免得十几条错误留到最后返工。重复的判法与 merge、validate
        # 一致：(章号, 境界, 小阶段)。同章换了境界或小阶段是两条事实，不算重复。
        # realm 是体系里没有的境界名时（agent 照原文写了名字）这里不判对错：lint 看不到
        # realms.json，交给 merge 收进待处理清单。
        for e in batch.get("entities") or []:
            if not isinstance(e, dict):
                continue
            prev, keys = None, set()
            for item in e.get("power_history") or []:
                if not isinstance(item, dict):
                    err("power_history_not_object",
                        f"实体 {e.get('id')} 的 power_history 含非对象条目")
                    continue
                ch = item.get("ch")
                if not isinstance(ch, int) or isinstance(ch, bool):
                    err("power_history_ch_invalid",
                        f"实体 {e.get('id')} 的 power_history 章号不是整数：{ch}")
                    continue
                if not isinstance(item.get("realm"), str) or not item["realm"].strip():
                    err("power_history_realm_missing",
                        f"实体 {e.get('id')} 的 power_history 缺少境界（ch{ch}）："
                        "体系里有就写它的 id，没有就写原文里的境界名")
                if prev is not None and ch < prev:
                    err("power_history_order",
                        f"实体 {e.get('id')} 的 power_history 章号回退："
                        f"ch{ch} 出现在 ch{prev} 之后")
                key = (ch, item.get("realm"), item.get("stage"))
                if key in keys:
                    err("power_history_duplicate",
                        f"实体 {e.get('id')} 的 power_history 在 ch{ch} 重复了同一条"
                        f"（{item.get('realm')}·{item.get('stage') or '无小阶段'}）：合并成一条")
                keys.add(key)
                prev = ch

    def _same_as():
        """same_as 指向早期/目录已有实体 id：同一实体的身份声明。

        - 非字符串或目录里解析不到实体 → same_as_unknown（error）；
        - 指向自身或本批实体 → same_as_self_or_same_batch（error）；
        - 两端实体类型不一致 → same_as_type_conflict（error）；
        - 记录显式 id 与 same_as 指向不同实体、或同批多条记录争同一目标 →
          same_as_conflict（error）。
        """
        local_ent = {}
        for e in batch.get("entities") or []:
            if not isinstance(e, dict):
                continue
            eid = str(e["id"]) if e.get("id") else entity_id(e.get("name"), e.get("type"))
            local_ent[eid] = e
        known_ids = set(known.ids) | set(known.derived_ids) if has_catalog else set()
        known_types = (known.types or {}) if has_catalog else {}
        claims: dict[str, list[str]] = {}
        for e in batch.get("entities") or []:
            if not isinstance(e, dict) or e.get("same_as") is None:
                continue
            eid = str(e["id"]) if e.get("id") else entity_id(e.get("name"), e.get("type"))
            label = f"实体 {e.get('name') or '?'}（{eid}）"
            raw = e.get("same_as")
            if not isinstance(raw, str) or not raw.strip():
                err("same_as_unknown",
                    f"{label} 的 same_as 应为早期/目录已有实体的 id 字符串：{raw!r}")
                continue
            target = raw.strip()
            if target == eid or target in local_ent:
                err("same_as_self_or_same_batch",
                    f"{label} 的 same_as={target} 指向自身或本批实体："
                    "same_as 只能指向此前批次/目录里已有的实体 id")
                continue
            target_type = known_types.get(target)
            if target not in known_ids or target_type is None:
                err("same_as_unknown",
                    f"{label} 的 same_as={target} 在目录里找不到对应的实体 id；"
                    "写成目录已登记的旧实体 id，或先写 name 留空 id 让 merge 派生")
                continue
            own_type = e.get("type") or "character"
            if own_type != target_type:
                err("same_as_type_conflict",
                    f"{label}（type={own_type}）的 same_as={target} 指向的实体类型是 "
                    f"{target_type}；same_as 两端实体类型必须一致")
                continue
            claims.setdefault(target, []).append(eid)
            explicit = e.get("id")
            if (explicit and str(explicit) != target
                    and (str(explicit) in known_ids or str(explicit) in local_ent)):
                err("same_as_conflict",
                    f"{label} 的 same_as 与显式 id 冲突：同时写了 id={explicit} 与 "
                    f"same_as={target}（指向不同实体）；沿用旧实体 id 就删 same_as，"
                    "写真名新实体就留空 id 只写 same_as")
        for target, eids in sorted(claims.items()):
            if len(eids) > 1:
                err("same_as_conflict",
                    f"same_as 冲突：本批有 {len(eids)} 个实体（{'、'.join(sorted(eids))}）"
                    f"都指向 {target}；同一批里只能有一个实体继承该旧实体")


    def _relations():
        for r in batch.get("relations") or []:
            for side in ("s", "t"):
                if not r.get(side):
                    err("relation_endpoint_missing", f"关系缺少 {side}")
                elif not ref_ok(f"relations.{side}", r[side]):
                    msg = (f"关系 {side}={r[side]} 不在本批实体中"
                           "（端点写实体 id 或正名都可以）")
                    if has_catalog:
                        msg += "；目录里也没有这个 id / 正名"
                    err("relation_endpoint_unknown", msg + index.hint(r[side]))
            if r.get("weight") is not None and not 0 <= r["weight"] <= 1:
                err("relation_weight_range",
                    f"关系 {r.get('s')}→{r.get('t')} 的 weight 越界：{r['weight']}")
            # confidence 只用于分流人工复核，不进任何校验条件；但写错枚举等于没写。
            if r.get("confidence") is not None and r["confidence"] not in CONFIDENCE_LEVELS:
                err("relation_confidence_invalid",
                    f"关系 {r.get('s')}→{r.get('t')} 的 confidence 越界：{r['confidence']}"
                    "（只允许 high / medium / low）")
            # 枚举与 validate.py 规则3 共用同一份定义：批次阶段放过，merge 后必报。
            if r.get("type") not in RELATION_TYPES:
                err("relation_type_invalid",
                    f"关系 {r.get('s')}→{r.get('t')} 的 type 越界：{r.get('type')}")


    def _concepts():
        for c in batch.get("concepts") or []:
            if isinstance(c, dict) and c.get("kind") not in CONCEPT_KINDS:
                err("concept_kind_invalid",
                    f"概念 {c.get('id') or c.get('name')} 的 kind 越界：{c.get('kind')}")

    def _chapters():
        expected = {int(c["ch"]): c for c in (meta.get("chapters") or [])
                    if str(c.get("ch", "")).isdigit()}
        for ch in batch.get("chapters") or []:
            num = ch.get("ch")
            if not isinstance(num, int):
                err("chapter_ch_not_int", f"chapters[].ch 不是整数：{num}")
                continue
            if expected and num not in expected:
                err("chapter_out_of_meta", f"chapters[].ch={num} 不在 chunk-meta 的章段内")
            if chapters_dir and not (chapters_dir / f"ch-{num:04d}.txt").exists():
                err("chapter_file_missing", f"找不到章节文件 chapters/ch-{num:04d}.txt")
            ref = expected.get(num)
            if ref and isinstance(ch.get("words"), int):
                want = ref.get("words") or 0
                if want and abs(ch["words"] - want) / want > 0.05:
                    err("chapter_words_mismatch",
                        f"ch{num} words={ch['words']} 与 chunk-meta {want} 差异 >5%")
            elif not isinstance(ch.get("words"), int):
                warn("chapter_words_missing", f"ch{num} 缺少 words，无法与 chunk-meta 核对")
            if len(ch.get("summary") or "") > 80:
                err("chapter_summary_too_long", f"ch{num} summary 超过 80 字")
            if len(ch.get("hook") or "") > 30:
                err("chapter_hook_too_long", f"ch{num} hook 超过 30 字")
            if ch.get("tension") is not None and not 0 <= ch["tension"] <= 1:
                err("chapter_tension_range", f"ch{num} tension 越界：{ch['tension']}")
            if ch.get("hook_type") is not None and ch["hook_type"] not in HOOK_TYPES:
                err("chapter_hook_type_invalid", f"ch{num} hook_type 越界：{ch['hook_type']}")
            raw_p = ch.get("hook_p")
            if raw_p is not None:
                if isinstance(raw_p, bool) or not isinstance(raw_p, int):
                    err("chapter_hook_p_invalid", f"ch{num} hook_p 不是整数：{raw_p!r}")
                elif raw_p < 1:
                    err("chapter_hook_p_invalid", f"ch{num} hook_p 必须 ≥1：{raw_p}")
                elif chapters_dir and (chapters_dir / f"ch-{num:04d}.txt").exists():
                    lines = read_chapter_lines(chapters_dir, num)
                    if raw_p > len(lines):
                        err("chapter_hook_p_invalid",
                            f"ch{num} hook_p={raw_p} 超过本章段数 {len(lines)}")
                    elif raw_p < len(lines) - 2:
                        warn("chapter_hook_p_not_at_end",
                             f"ch{num} hook_p={raw_p} 不在最后 3 段（共 {len(lines)} 段），"
                             "确认是否章末钩子")
                if (not str(ch.get("hook") or "").strip()
                        or ch.get("hook_type") not in HOOK_ACTIVE_TYPES):
                    warn("chapter_hook_p_orphan",
                         f"ch{num} 写了 hook_p 但 hook / hook_type 未构成钩子"
                         "（补全三字段或删掉 hook_p）")
            if ch.get("emotion") is not None and ch["emotion"] not in EMOTIONS:
                err("chapter_emotion_invalid", f"ch{num} emotion 越界：{ch['emotion']}")
            for ref in ch.get("new_entities") or []:
                if not ref_ok("chapters.new_entities", ref):
                    err("chapter_ref_unknown",
                        f"ch{num} 的 new_entities 引用了本批不存在的实体：{ref}（写 id 或正名）")
            for ref in ch.get("new_foreshadows") or []:
                if not ref_ok("chapters.new_foreshadows", ref):
                    err("chapter_ref_unknown", f"ch{num} 引用了本批不存在的 id：{ref}")
            for b in ch.get("battles") or []:
                for side in ("a", "b"):
                    if not b.get(side):
                        continue
                    if not ref_ok(f"chapters.battles.{side}", b[side]):
                        err("chapter_battle_unknown",
                            f"ch{num} battles 引用了本批不存在的实体：{b[side]}（写 id 或正名）"
                            + index.hint(b[side]))
                        continue
                    eid = resolve_value(index, f"chapters.battles.{side}", b[side]) or str(b[side])
                    # battles 双方必须是人物。类型只在本批或目录里查得到；
                    # 有全集时连跨批引用一起判，不再等 validate.py 规则4。
                    etype = index.types.get(eid)
                    if (etype is not None or has_catalog) and etype != "character":
                        err("chapter_battle_not_character",
                            f"ch{num} battles 的 {b[side]} 不是人物（type={etype or '非实体'}）")


    def _places():
        # level / branch 不是剧情，但也不是随便能补的：缺了会让地点志退化成平铺、
        # 地图分层掉到骨架（1.2.9 的 800 章重跑就这么丢过一次）。批次里就提醒。
        no_tax = [p for p in batch.get("places") or []
                  if isinstance(p, dict) and (p.get("level") is None or not p.get("branch"))]
        if no_tax:
            names = "、".join(str(p.get("name") or p.get("id") or "?") for p in no_tax[:6])
            warn("place_taxonomy_missing",
                 f"{len(no_tax)} 个地点缺 level / branch（{names}"
                 + ("…" if len(no_tax) > 6 else "")
                 + "）：地点志 L1–L4 与地图分层会退化，按 references/place-taxonomy.md 补")

        # branch 枚举与 validate.py 规则9 共用：写错时地点志会把它当成未知分支，
        # 子地点还会因为「与父级不一致」在 merge 后集中报错。
        for p in batch.get("places") or []:
            if (isinstance(p, dict) and p.get("branch")
                    and p["branch"] not in GEO_BRANCHES):
                err("place_branch_invalid",
                    f"地点 {p.get('name') or p.get('id')} 的 branch 越界：{p['branch']}")
        # type 是可选字段，写错时才报错；L1 不写（由 branch 表达），缺省由 places.py 推断。
        # 空串不算「没写」：模板说「拿不准留空」时有人按字面写 ""，当场拦住并说明改法（bug.md #99）。
        for p in batch.get("places") or []:
            if not isinstance(p, dict) or p.get("type") is None:
                continue
            who = p.get("name") or p.get("id")
            if p["type"] == "":
                err("place_type_invalid", f"地点 {who} 的 type 是空串：拿不准就不写这个键")
            elif p["type"] not in PLACE_TYPES:
                err("place_type_invalid", f"地点 {who} 的 type 越界：{p['type']}")
        # 批内父级也在时，顺手把「子 branch == 父 branch」判掉；父级在别的批次时
        # 由 check_cross_batch 统一判。
        places = [p for p in batch.get("places") or [] if isinstance(p, dict)]
        by_place_id = {_place_ident(p): p for p in places if _place_ident(p)}
        by_place_name = {norm(str(p["name"])): p for p in places if p.get("name")}
        for p in places:
            parent = p.get("parent")
            if not p.get("branch") or not isinstance(parent, str) or not parent:
                continue
            parent_p = by_place_id.get(parent) or by_place_name.get(norm(parent))
            parent_branch = parent_p.get("branch") if parent_p else None
            if parent_branch and parent_branch != p["branch"]:
                err("place_branch_parent_mismatch",
                    f"地点 {p.get('name') or p.get('id')} 的 branch={p['branch']} "
                    f"与父级 {parent_p.get('name') or parent} 的 branch={parent_branch} 不一致")

        # 只查「缺字段」不够：L2+ 没有 parent 是结构错误，merge 不会修，
        # 到 validate.py 规则9 才报错就太晚了（批次阶段就该拦住）。
        for p in batch.get("places") or []:
            if (isinstance(p, dict) and isinstance(p.get("level"), int)
                    and not isinstance(p.get("level"), bool)
                    and p["level"] > 1 and not p.get("parent")):
                err("place_parent_missing",
                    f"地点 {p.get('name') or p.get('id')} 是 L{p['level']} 但没有 parent"
                    "（L1 才能为空），按 references/place-taxonomy.md 补")

        # parent 是地理包含，不是势力归属。写 e_ 实体 id 时 merge 会把 parent 清空、
        # 改塞 attrs.所属势力，最后 validate 规则9 才报「L4 没有 parent」；批次阶段
        # 就按前缀拦住（实体 id 可能在本批，也可能在别的批次）。
        for p in batch.get("places") or []:
            if not isinstance(p, dict):
                continue
            parent = p.get("parent")
            if (isinstance(parent, str) and parent
                    and (parent in local.types or parent.startswith("e_"))):
                err("place_parent_entity_id",
                    _entity_parent_msg(p.get("name") or p.get("id"), parent))

        # 名称类型能收窄 level：坊市、山脉、城池按 taxonomy 是 L3，判成 L4 会把
        # 地点志和地图层往深里推一级。只查「判高」这一侧，避免把谷中宗门误判。
        # 词表复用 places_taxonomy.type_level（长词优先），不再用裸子串「山」——
        # 否则「寒山门」（宗门 L4）被「山」命中，误报应为 L3。
        for p in batch.get("places") or []:
            if not isinstance(p, dict):
                continue
            lv, name = p.get("level"), str(p.get("name") or "")
            inferred = place_type_level(name)
            if inferred == 3 and isinstance(lv, int) and not isinstance(lv, bool) and lv > 3:
                warn("place_level_conflict",
                     f"地点 {name} 判为 L{lv}，但名称类型（山/谷/坊市等）按 "
                     "references/place-taxonomy.md 应为 L3；确认后改成 L3 或补原文依据")

    def _foreshadows():
        for f in batch.get("foreshadows") or []:
            if f.get("importance") is not None and not 0 <= f["importance"] <= 1:
                err("foreshadow_importance_range",
                    f"伏笔 {f.get('id')} importance 越界：{f['importance']}")
            if len(f.get("content") or "") > 50:
                warn("foreshadow_content_too_long",
                    f"伏笔 {f.get('id')} 的 content 超过 50 字，页面台账会截断")
            hit = first_spoiler_mark(f.get("content"))
            if hit:
                warn("foreshadow_spoiler",
                     f"伏笔 {f.get('id')} 的 content 含「{hit}」，像回收期视角；"
                     "页面按 plant_ch 原样显示，改成埋设时可见的信息（真相写 note）")
            if f.get("confidence") is not None and f["confidence"] not in CONFIDENCE_LEVELS:
                err("foreshadow_confidence_invalid",
                    f"伏笔 {f.get('id')} 的 confidence 越界：{f['confidence']}"
                    "（只允许 high / medium / low）")

    def _evidence():
        # 证据规则与 validate.py 共用一份实现：坐标写法、段落越界、quote 形状/命中，
        # 写完批次当场发现，不用等 merge 后的 validate。
        class _LintReport:
            """把 EvidenceChecker 的 (规则, 文案, 码) 接到 Report 上。

            lint 的失败台账只认机器码，没给具体码的证据问题统一记 evidence；
            这条兜底口径是 lint 自己的，validate 那边照旧打「证据」。
            """

            def err(self, _rule, msg, code=""):
                err(code or "evidence", msg)

            def warn(self, _rule, msg, code=""):
                warn(code or "evidence", msg)

        chapters_total = meta.get("chapters_found")
        if not isinstance(chapters_total, int):
            chapters_total = len(meta.get("chapters") or []) or None
        EvidenceChecker(_LintReport(), chapters_total=chapters_total,
                        chapters_dir=chapters_dir).check(batch)

    def _power_realm_notes():
        # power_history.realm 的 id 与同条 note 里写的境界名对不上：抽取时最常见的是
        # 照抄了相邻境界（note 写「三转」却配了五转的 id）。validate 只看 id 在不在
        # 体系里，查不出这种错；批次阶段按 note 的措辞就能当场拦下。只提示不阻断：
        # note 是自由文本，规则保持保守——note 含本境名、同名跨族、别族体系的名字、
        # 单字别名一律不判。
        idx = _realm_index(realms)
        if not idx:
            return
        own, by_name, families = idx
        names = sorted((n for n in by_name if len(n) >= 2), key=len, reverse=True)
        for e in batch.get("entities") or []:
            if not isinstance(e, dict):
                continue
            for item in e.get("power_history") or []:
                if not isinstance(item, dict):
                    continue
                rid, note = item.get("realm"), item.get("note")
                if not isinstance(rid, str) or rid not in own:
                    continue
                if not isinstance(note, str) or not note.strip():
                    continue
                own_name, own_names = own[rid]
                if any(n in note for n in own_names):
                    continue
                hit = None
                for name in names:
                    if name not in note:
                        continue
                    ids = by_name[name]
                    if len(ids) != 1:
                        continue                      # 同名跨族：说不清指哪套体系
                    other = next(iter(ids))
                    if other == rid or families.get(other) != families.get(rid):
                        continue                      # 本境名 / 别族体系（功法品阶等）
                    hit = (name, other, own.get(other, (other, ""))[0])
                    break
                if hit:
                    name, other, other_name = hit
                    warn("power_history_realm_note",
                         f"实体 {e.get('id') or e.get('name') or '?'} 的 power_history "
                         f"ch{item.get('ch')} 的 note 提到「{name}」（{other_name}），"
                         f"但 realm={rid}（{own_name}）：确认境界 id 与备注是否对应")

    _entities()
    _same_as()
    _power_realm_notes()
    _relations()
    _concepts()
    _collections()
    _chapters()
    _places()
    _foreshadows()
    _evidence()
    return result()


def check_mentions(doc, meta, chapters_dir, records=None, known=None, entities=None,
                   batch_index=None):
    """校验一份提及批次 `out/mentions-NN.json`（与主批次提及采集同一步产出）。

    - entity 按 refs.REFERENCES["mentions.entity"]（catalog / ENTITY_FORMS）解析；
    - 坐标必须是带段号的 chN:pM，段号不越界；给了 batch_index 时章号须在本批章段内；
    - evidence 复用 EvidenceChecker，且 quote 严格落在坐标所指段内（mention_quote_mismatch）；
    - name / alias 段内必须含正名或截至本批已登记的非泛称别名；泛称冒充 alias 单独报码；
    - entities 传「批号 ≤ 当前提及批号」已登记的实体列表，保证别名激活时间线不提前。
    返回 (errors, warnings)，records 给定时追加带码明细。
    """
    report = Report()

    def err(code, msg):
        report.err(code, msg)

    def result():
        if records is not None:
            records.extend(report.records())
        return report.messages(LEVEL_ERROR), report.messages(LEVEL_WARNING)

    if not isinstance(doc, dict) or not isinstance(doc.get("mentions"), list):
        err("mention_batch_invalid", "提及批次必须是含 mentions 数组的 JSON 对象")
        return result()

    meta = meta or {}
    chapters_total = meta.get("chapters_found")
    if not isinstance(chapters_total, int):
        chapters_total = len(meta.get("chapters") or []) or None

    index = (known if known is not None
             else EntityIndex.from_batches([("", {"entities": entities or []})]))
    spec = spec_for("mentions.entity")
    info_by_id = {}
    for e in entities or []:
        if not isinstance(e, dict):
            continue
        raw_id = e.get("id")
        name = str(e.get("name") or "").strip()
        if not raw_id and not name:
            continue
        ident = str(raw_id) if raw_id else entity_id(e.get("name"), e.get("type"))
        info_by_id[ident] = e
        resolved = index.ref(ident, spec.forms) if spec else None
        if resolved:
            info_by_id[resolved] = e

    sub_rep = Report()
    checker = EvidenceChecker(sub_rep, chapters_total=chapters_total,
                              chapters_dir=chapters_dir)
    rng = batch_range(batch_index, meta) if isinstance(batch_index, int) and batch_index > 0 else None
    skip_quote_codes = {"evidence_quote_not_found", "evidence_para_mismatch"}

    def flush_sub():
        report.extend(Report(list(sub_rep.items)))
        sub_rep.items.clear()

    def in_batch(ch):
        return rng is None or rng[0] <= ch <= rng[1]

    def para_at(ch, p):
        paras = checker.chapter_lines(ch)
        if 1 <= p <= len(paras):
            return paras[p - 1]
        return None

    for mi, item in enumerate(doc["mentions"]):
        where = f"mentions[{mi}]"
        if not isinstance(item, dict):
            err("mention_batch_invalid", f"{where} 必须是 JSON 对象")
            continue

        eid = resolve_value(index, "mentions.entity", item.get("entity")) if spec else None
        if eid is None:
            err("mention_entity_unknown",
                f"{where} 的 entity={item.get('entity')!r} 不在目录可引用实体里")
            continue
        info = info_by_id.get(eid) or info_by_id.get(str(item.get("entity")))
        if info is not None and info.get("type") != "character":
            err("mention_entity_not_character",
                f"{where} 只记录 character 实体：{info.get('name') or eid} 是 {info.get('type')}")
            continue

        match = item.get("match")
        if match not in MENTION_MATCHES:
            err("mention_match_invalid", f"{where} 的 match 越界：{match!r}")
        confidence = item.get("confidence", "medium")
        if confidence not in MENTION_CONFIDENCES:
            err("mention_confidence_invalid", f"{where} 的 confidence 越界：{confidence!r}")

        coords_raw = item.get("coords")
        if coords_raw is not None and not isinstance(coords_raw, list):
            err("mention_batch_invalid", f"{where} 的 coords 必须是数组")
        ev_raw = item.get("evidence")
        if ev_raw is not None and not isinstance(ev_raw, list):
            err("mention_batch_invalid", f"{where} 的 evidence 必须是数组")

        valid_coords = set()
        range_reported = set()

        for ci, raw_c in enumerate(coords_raw or []):
            cwhere = f"{where}.coords[{ci}]"
            sub_rep.items.clear()
            got = checker.check_coord(cwhere, raw_c)
            flush_sub()
            parsed = parse_para_coord(raw_c)
            if parsed is None or got is None:
                if got is not None:
                    err("mention_coord_invalid", f"{cwhere} 必须写带段号的 chN:pM：{raw_c!r}")
                continue
            ch, p, canon = parsed
            if not in_batch(ch):
                if canon not in range_reported:
                    err("mention_out_of_batch",
                        f"{cwhere} 的 {canon} 不在 batch-{batch_index} 章段内")
                    range_reported.add(canon)
                continue
            if para_at(ch, p) is not None:
                valid_coords.add(canon)

        ev_coords = []
        for ei, ev in enumerate(ev_raw or []):
            ewhere = f"{where}.evidence[{ei}]"
            sub_rep.items.clear()
            got = checker.check_evidence(ewhere, ev)
            kept = [d for d in sub_rep.items
                    if (d.detail_code or d.code) not in skip_quote_codes]
            sub_rep.items.clear()
            report.extend(Report(kept))
            if got is None:
                continue
            ch, p = got
            parsed = parse_para_coord(ev.get("coordinate"))
            if parsed is None or p is None:
                err("mention_coord_invalid", f"{ewhere} 必须写带段号的 chN:pM")
                continue
            canon = parsed[2]
            if not in_batch(ch):
                if canon not in range_reported:
                    err("mention_out_of_batch",
                        f"{ewhere} 的 {canon} 不在 batch-{batch_index} 章段内")
                    range_reported.add(canon)
                continue
            para = para_at(ch, p)
            quote = ev.get("quote")
            if para is not None and isinstance(quote, str) and quote.strip():
                if re.sub(r"\s+", "", quote) not in re.sub(r"\s+", "", para):
                    err("mention_quote_mismatch",
                        f"{ewhere} 的 quote 不在坐标 {canon} 所指段落内")
            if para is not None:
                ev_coords.append(canon)

        has_coords = isinstance(coords_raw, list) and bool(coords_raw)
        has_ev = isinstance(ev_raw, list) and bool(ev_raw)
        if not has_coords and not has_ev:
            err("mention_evidence_required", f"{where} 至少要给非空 coords 或 evidence")
        if match in ("disguise", "title") and not has_ev:
            err("mention_evidence_required",
                f"{where} 的 match={match} 必须给带 quote 的非空 evidence")

        if match in ("name", "alias"):
            info = info_by_id.get(eid) or info_by_id.get(str(item.get("entity")))
            all_coords = sorted(valid_coords | set(ev_coords))
            if info is None:
                for canon in all_coords:
                    err("mention_text_missing",
                        f"{where} 的实体未在截至本批已登记实体表中，无法核对 {canon}")
            else:
                name = str(info.get("name") or "")
                aliases = [str(a) for a in (info.get("aliases") or []) if a]
                non_generic = [a for a in aliases
                               if not is_generic_alias(a) and norm(a) != norm(name)]
                generic = [a for a in aliases if is_generic_alias(a)]
                for canon in all_coords:
                    ch, p, _ = parse_para_coord(canon)
                    para = para_at(ch, p) or ""
                    if (name and name in para) or any(a in para for a in non_generic):
                        continue
                    if match == "alias" and any(g in para for g in generic):
                        err("mention_generic_alias",
                            f"{where} 的 {canon} 只命中泛称，不能标成 match=alias")
                    else:
                        err("mention_text_missing",
                            f"{where} 的 {canon} 段落未出现实体正名或已激活别名")

    return result()


def _missing_brief_msg(targets, batch_index, *, file_missing):
    shown = targets[:5]
    names = "、".join(f"{t.get('name') or t['id']}({t['id']})" for t in shown)
    more = f" 等 {len(targets)} 条" if len(targets) > 5 else ""
    if file_missing:
        head = f"out/briefs-{batch_index:02d}.json 不存在，缺 {len(targets)} 条首现简介："
    else:
        head = f"本批首现条目缺少首现简介 {len(targets)} 条（写进 out/briefs-{batch_index:02d}.json）："
    return head + names + more


def check_brief_missing(entries, batch_index, records=None, meta=None):
    """本批有首现目标但整份 briefs-NN.json 缺失时的完整性报错。"""
    report = Report()
    targets = brief_targets_for(entries or [], batch_index, meta)
    if targets:
        report.err("brief_missing_checkpoint",
                   _missing_brief_msg(targets, batch_index, file_missing=True))
    if records is not None:
        records.extend(report.records())
    return report.messages(LEVEL_ERROR)


def check_brief_batch(doc, meta, chapters_dir, records=None, known=None, entries=None,
                      batch_index=None):
    """校验分析期首现简介批次 `out/briefs-NN.json`（与主批次同批号同一步产出）。

    - 顶层 `{"briefs": [...]}`，每条只含检查点字段（不接受 desc / quote 等）；
    - entity 引用三类域（entities / places / concepts）的 id 或唯一正名；
    - `ch == first_ch` 且落在本批章段内，`window == [ch, ch]`；
    - summary 非空、≤100 字、无回收期措辞；coords 只写 ≤ ch 的段落号或省略；
    - 完整性：`entries`（全书去重条目）中 `first_ch` 落在本批章段内的条目必须都有检查点，
      缺条目报 `brief_missing_checkpoint`。
    返回 (errors, warnings)。
    """
    report = Report()

    def err(code, msg):
        report.err(code, msg)

    def result():
        if records is not None:
            records.extend(report.records())
        return report.messages(LEVEL_ERROR), report.messages(LEVEL_WARNING)

    if not isinstance(doc, dict) or not isinstance(doc.get("briefs"), list):
        err("brief_batch_invalid", "首现简介批次必须是含 briefs 数组的 JSON 对象")
        return result()

    index = known if known is not None else EntityIndex()
    info_by_id = {}
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("id"):
            info_by_id[str(entry["id"])] = entry
    rng = batch_range(batch_index, meta) if isinstance(batch_index, int) and batch_index > 0 else None
    seen: set[tuple[str, int]] = set()
    covered: set[tuple[str, int]] = set()
    for bi, item in enumerate(doc["briefs"]):
        where = f"briefs[{bi}]"
        if not isinstance(item, dict):
            err("brief_invalid_field", f"{where} 必须是 JSON 对象")
            continue
        extra = set(item) - CP_KEYS
        if extra:
            err("brief_extra_fields", f"{where} 含未声明字段：{sorted(extra)}")
        miss = CP_REQUIRED - set(item)
        if miss:
            err("brief_missing_field", f"{where} 缺少必填字段：{sorted(miss)}")

        raw_entity = item.get("entity")
        eid = index.ref_domain(raw_entity, ENTITY_FORMS)
        if not eid:
            err("brief_entity_unknown",
                f"{where} 的 entity={raw_entity!r} 无法解析到实体/地点/概念"
                + index.domain_hint(raw_entity))
        info = info_by_id.get(eid) or info_by_id.get(str(raw_entity))

        ch = item.get("ch")
        ch_ok = isinstance(ch, int) and not isinstance(ch, bool) and ch > 0
        if not ch_ok:
            err("brief_invalid_field", f"{where} 的 ch 必须是正整数")
        window = item.get("window")
        w_ok = (isinstance(window, list) and len(window) == 2
                and all(isinstance(x, int) and not isinstance(x, bool) for x in window))
        if not (w_ok and ch_ok and window == [ch, ch]):
            err("brief_window_invalid", f"{where} 的首现检查点必须 window=[ch, ch]")
        if ch_ok and rng is not None and not (rng[0] <= ch <= rng[1]):
            err("brief_out_of_batch",
                f"{where} 的 ch={ch} 不在 batch-{batch_index} 章段 {rng[0]}–{rng[1]} 内")
        if ch_ok and info is not None:
            first_ch = info.get("first_ch")
            if not (isinstance(first_ch, int) and not isinstance(first_ch, bool) and first_ch > 0):
                err("brief_not_first_ch",
                    f"{where} 的 {info.get('name') or eid} 缺少有效 first_ch，无法写首现简介")
            elif ch != first_ch:
                err("brief_not_first_ch",
                    f"{where} 的 ch={ch} 不等于 {info.get('name') or eid} 的 first_ch={first_ch}")
            elif eid:
                covered.add((eid, ch))

        summary = item.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            err("brief_invalid_field", f"{where} 的 summary 必须是非空字符串")
        else:
            if len(summary.strip()) > 100:
                err("brief_summary_too_long",
                    f"{where} 的 summary 超过 100 字（{len(summary.strip())} 字）")
            if first_spoiler_mark(summary):
                err("brief_spoiler_text", f"{where} 的 summary 含回收期措辞")

        coords_raw = item.get("coords", [])
        if coords_raw is not None:
            if not isinstance(coords_raw, list):
                err("brief_invalid_field", f"{where} 的 coords 必须是段落号数组")
            else:
                for ci, raw_c in enumerate(coords_raw):
                    parsed = parse_para_coord(raw_c)
                    if parsed is None:
                        err("brief_coord_invalid",
                            f"{where}.coords[{ci}] 不是合法的 chN:pM 段落号")
                        continue
                    if ch_ok and parsed[0] > ch:
                        err("brief_future_coord",
                            f"{where}.coords[{ci}] 超过首现检查点章 {ch}")
        if eid and ch_ok:
            key = (eid, ch)
            if key in seen:
                err("brief_duplicate_checkpoint",
                    f"{where} 与输入中另一首现检查点重复：{eid}")
            seen.add(key)

    if isinstance(batch_index, int) and batch_index > 0:
        missing = [t for t in brief_targets_for(entries or [], batch_index, meta)
                   if (str(t["id"]), t["first_ch"]) not in covered]
        if missing:
            err("brief_missing_checkpoint",
                _missing_brief_msg(missing, batch_index, file_missing=False))
    return result()


def check_cross_batch(pairs):
    """跨批次一致性：批内各自合法、合起来才暴露的问题。

    单批校验看不见「同一个 id 在两批里指向不同地名」——每批都自洽，merge
    才撞车；也看不见「parent 写的 id/地名在整本书里都不存在」，merge 会把它
    静默置空。这些规则只能看全部批次，所以挂在 `--all` 上，merge 也调这里。

    返回 (errors, warnings)；跨批问题的机器码统一记 cross_batch，与 `check()`
    的单批码区分开。
    """
    report = Report()
    id_collections = {}   # id -> {entities, places, concepts, foreshadows, volumes}
    place_names = {}      # 地点 id -> 地名集合
    name_ids = {}         # 归一化地名 -> 地点 id 集合
    entity_ids = set()
    entity_names = {}     # 实体 id -> 正名集合
    entity_name_ids = {}  # (归一化正名, type) -> 实体 id 集合
    entity_name_display = {}
    place_by_id = {}
    place_name_to_id = {}
    foreshadow_contents = {}   # 伏笔 id -> {内容: 首次出现的批次}

    for fname, batch in pairs:
        if not isinstance(batch, dict):
            continue
        for key in ("entities", "places", "concepts", "foreshadows", "volumes"):
            for item in batch.get(key) or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                ident = str(item["id"])
                id_collections.setdefault(ident, set()).add(key)
                if key == "entities":
                    entity_ids.add(ident)
                    name = item.get("name")
                    if name:
                        shown = str(name)
                        typ = str(item.get("type") or "")
                        entity_names.setdefault(ident, set()).add(shown)
                        entity_name_ids.setdefault((norm(shown), typ), set()).add(ident)
                        entity_name_display.setdefault((norm(shown), typ), shown)
        for p in batch.get("places") or []:
            if not isinstance(p, dict):
                continue
            pid, name = _place_ident(p), p.get("name")
            if pid:
                place_by_id[pid] = p
                id_collections.setdefault(pid, set()).add("places")
            if pid and name:
                place_names.setdefault(pid, set()).add(str(name))
                name_ids.setdefault(norm(str(name)), set()).add(pid)
                place_name_to_id.setdefault(norm(str(name)), []).append(pid)
        for f in batch.get("foreshadows") or []:
            if not isinstance(f, dict):
                continue
            ident, content = f.get("id"), f.get("content")
            if ident and content:
                foreshadow_contents.setdefault(str(ident), {}).setdefault(
                    str(content), fname)

    # 1) 一个 id 对应多个地名：引用键有歧义，merge 会直接拒绝合并。
    for pid, names in sorted(place_names.items()):
        if len(names) > 1:
            shown = "、".join(sorted(names)[:6]) + ("…" if len(names) > 6 else "")
            hint = "；".join(f"「{n}」应派生 {place_id(n)}" for n in sorted(names)[:3])
            report.err("cross_batch",
                f"地点 id 冲突：{pid} 被 {len(names)} 个地名共用（{shown}）；"
                f"一个 id 只能对应一个地名，按规范地名派生或留空即可（{hint}）")

    # 1b) 同一个伏笔 id 在不同批次指了不同内容：merge 按内容归并，基 id 归先出现
    #     的那条，后一条加 `_2`；章节的 new_foreshadows 只会指到基 id，落错对象。
    #     与「id 跨表重名」同样判 error——跨批 error 不能用 --allow-lint-errors 跳过，
    #     必须先改数据（换新 id 或统一措辞），否则整本书不合并。
    for ident, contents in sorted(foreshadow_contents.items()):
        if len(contents) < 2:
            continue
        shown = "；".join(
            f"{src}:「{c if len(c) <= 12 else c[:12] + '…'}」"
            for c, src in list(contents.items())[:2])
        report.err("cross_batch",
                    f"伏笔 id 冲突：{ident} 在 {len(contents)} 个批次里指了不同内容"
                    f"（{shown}）；merge 会按内容归并，基 id 归先出现的那条，"
                    "章节引用只会指到它。请给其中一条换一个 id")

    # 2) 跨表重名：id 要跨 entities / places / concepts / foreshadows / volumes 唯一。
    for ident, colls in sorted(id_collections.items()):
        if len(colls) > 1:
            report.err("cross_batch",
                f"id 跨表重名：{ident} 同时出现在 {'、'.join(sorted(colls))}；"
                "id 必须全局唯一")

    # 3) parent 解析不到：merge 会静默置空，地点悄悄变成无根。
    unresolved, seen = [], set()
    for fname, batch in pairs:
        for p in batch.get("places") or []:
            parent = p.get("parent")
            if not isinstance(parent, str) or not parent:
                continue
            if parent in entity_ids:
                # parent 写实体 id：merge 会清空父级、改塞 attrs.所属势力，
                # 地点随即变成无根。这不是「可接受的归属写法」，直接报错。
                report.err("cross_batch", _entity_parent_msg(
                    str(p.get("name") or p.get("id")), parent))
                continue
            if parent in place_names or norm(parent) in name_ids:
                continue
            key = (str(p.get("name") or p.get("id")), parent)
            if key in seen:
                continue
            seen.add(key)
            unresolved.append((fname, key[0], parent))
    for fname, name, parent in unresolved[:8]:
        report.err("cross_batch",
            f"地点 {name} 的 parent={parent} 在全部批次里找不到（{fname}）；"
            "merge 会把它置空，请改成地点 id 或地名")
    if len(unresolved) > 8:
        report.err("cross_batch", f"另有 {len(unresolved) - 8} 个地点的 parent 解析不到")

    # 4) 一个地名对应多个 id：合并保留先出现的，换批次顺序就换 id。
    # 被丢弃 id 的子地点 parent 引用会被 merge 重映射到保留的 id，不会再悬空；
    # 但 id 本身会随批次顺序漂移，仍建议后续批次沿用首次的 id。
    for name, ids in sorted(name_ids.items()):
        if len(ids) > 1:
            report.warn("cross_batch",
                f"地名「{name}」在不同批次用了 {len(ids)} 个 id"
                f"（{'、'.join(sorted(ids))}）；合并只保留先出现的那个（子地点引用会自动重映射），"
                "建议统一成首次的 id")

    # 5) 实体同 id 多正名：同 id 是「同一实体」的显式链接（老写法沿用旧实体 id，
    #    新写法用 same_as），merge 会并簇并由 pick_head 选非泛称正名为主、其余进
    #    aliases 后重派派生 id。因此只提示不拦；同批同 id 由单批 id_duplicate 拦住。
    for eid, names in sorted(entity_names.items()):
        if len(names) > 1:
            shown = "、".join(sorted(names)[:6]) + ("…" if len(names) > 6 else "")
            report.warn("cross_batch",
                f"实体 id {eid} 被 {len(names)} 个正名共用（{shown}）；"
                "同 id 视为同一实体，merge 会并簇并选主正名，确认确属同一人")
    for key, ids in sorted(entity_name_ids.items()):
        if len(ids) > 1:
            shown = entity_name_display.get(key, key[0])
            kind = f"（{key[1]}）" if key[1] else ""
            label = "泛称正名" if is_generic_alias(key[0]) else "实体"
            report.warn("cross_batch",
                f"{label}「{shown}」{kind}在不同批次用了 {len(ids)} 个 id"
                f"（{'、'.join(sorted(ids))}）；merge 不再按同名合并，"
                "同人请统一成同一个显式 id 或写 same_as，不同人保持各自 id")


    # 6) 子地点的 branch 必须与父级一致。跨批时父级可能在另一批，单批查不到；
    # 不一致会让地点志的 level 分支在 merge 后错位（validate.py 规则9）。
    for pid, p in sorted(place_by_id.items()):
        branch = p.get("branch")
        parent = p.get("parent")
        if not branch or not isinstance(parent, str) or not parent:
            continue
        parent_p = place_by_id.get(parent)
        if parent_p is None:
            candidates = place_name_to_id.get(norm(parent)) or []
            parent_p = place_by_id.get(candidates[0]) if candidates else None
        parent_branch = parent_p.get("branch") if isinstance(parent_p, dict) else None
        if not parent_branch or parent_branch == branch:
            continue
        report.err("cross_batch",
            f"地点 {p.get('name') or pid} 的 branch={branch} 与父级 "
            f"{parent_p.get('name') or parent_p.get('id')} 的 branch={parent_branch} "
            "不一致；branch 必须与父级相同，按 references/place-taxonomy.md 改")

    # 7) 同名跨类：同一个名字出现在不同集合/类型里（实体异类、实体与概念、概念与地点…）。
    #    逐条报会刷屏（长书实测几十条，多为蛊虫同时被收成 creature 与 item），按组合
    #    聚合成一条 warning；势力实体与同名驻地地点是模板明确允许的合法结构，排除。
    name_tags = {}

    def _note_name(name, tag):
        n = norm(str(name or ""))
        if n:
            name_tags.setdefault(n, {}).setdefault(tag, str(name))

    for _, batch in pairs:
        if not isinstance(batch, dict):
            continue
        for e in batch.get("entities") or []:
            if isinstance(e, dict):
                _note_name(e.get("name"), f"entity:{e.get('type') or 'character'}")
        for c in batch.get("concepts") or []:
            if isinstance(c, dict):
                _note_name(c.get("name"), f"concept:{c.get('kind') or 'technique'}")
        for p in batch.get("places") or []:
            if isinstance(p, dict):
                _note_name(p.get("name"), "place")
    legit = {frozenset({"entity:org", "place"})}
    combos = {}
    for n, tags in name_tags.items():
        if len(tags) < 2:
            continue
        combo = frozenset(tags)
        if combo in legit:
            continue
        combos.setdefault(combo, []).append(n)
    for combo, names in sorted(combos.items(), key=lambda kv: (-len(kv[1]), sorted(kv[0]))):
        shown = "、".join(names[:5]) + ("…" if len(names) > 5 else "")
        report.warn("cross_batch",
            f"同名跨类：{' / '.join(sorted(combo))} 同名 {len(names)} 处（{shown}）；"
            "确认是同一对象就统一类型或写 merge_overrides 并簇，确认是两回事可忽略")
    return report.messages(LEVEL_ERROR), report.messages(LEVEL_WARNING)


