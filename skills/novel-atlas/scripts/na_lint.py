# 由 scripts/sync_skills.py 从 scripts/novel_atlas/lint.py 生成，请勿手改。
"""lint.py — 批次自检规则：单批 check() 与跨批 check_cross_batch()。

规则从 scripts/lint_batch.py 迁入，错误码、文案与校验顺序保持不变；
CLI 只负责参数解析、台账与输出。merge 前复查直接 import 本模块，
包不再反向依赖入口脚本。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .book import CONFIDENCE_RANK
from .evidence import EvidenceChecker
from .names import entity_id, is_generic_alias, norm
from place_levels import type_level as place_type_level
from validate import (CONCEPT_KINDS, EMOTIONS, GEO_BRANCHES,  # noqa: E402
                      HOOK_TYPES, RELATION_TYPES)

ENTITY_TYPES = {"character", "org", "item", "creature"}
CONFIDENCE_LEVELS = set(CONFIDENCE_RANK)
ID_RE = re.compile(r"^[a-z0-9_]+$")
# 占位式 id：多个实体共用同一个，merge 无从判断它指谁。
PLACEHOLDER_ID_RE = re.compile(r"^e_(?:(?:new|tmp|temp|null|none)_?\d{1,6}|\d{1,4})$")
CH_RE = re.compile(r"ch(\d+)")


def _entity_parent_msg(name, parent):
    """parent 写实体 id 的统一文案：单批/跨批共用，--all 好去重。"""
    return (f"地点 {name} 的 parent={parent} 是实体 id；parent 只表达地理包含，"
            "必须写地点 id 或地名。势力归属放 attrs.所属势力（势力有驻地地点时挂驻地）")


def _chapter_of(msg: str):
    """从错误文案里取章号，取不到就 None（只用于台账归类，不参与判定）。"""
    m = CH_RE.search(str(msg))
    return int(m.group(1)) if m else None


@dataclass
class KnownRefs:
    """目录里可跨批引用的实体引用集合。

    单批校验传 None 表示没有目录：只认本批，且不在错误文案里追加目录提示。
    """

    ids: set[str] = field(default_factory=set)
    types: dict[str, str] = field(default_factory=dict)
    names: set[str] = field(default_factory=set)
    name_ids: dict[str, str] = field(default_factory=dict)
    ambiguous: set[str] = field(default_factory=set)

    @classmethod
    def from_dict(cls, data: dict) -> "KnownRefs":
        return cls(
            ids=set(data.get("ids") or ()),
            types=dict(data.get("types") or {}),
            names=set(data.get("names") or ()),
            name_ids=dict(data.get("name_ids") or {}),
            ambiguous=set(data.get("ambiguous") or ()),
        )


def check(batch, meta, chapters_dir, records=None, known=None):
    """返回 (errors, warnings)；records 给定时顺带收集带错误码的明细。

    known 是 KnownRefs：目录里已有的实体 id、类型、唯一正名与歧义正名。
    关系端点允许引用前面批次建立的实体，与 batch_template 的口径一致；
    new_entities 仍只认本批。known=None 表示只校验本批。
    """
    has_catalog = known is not None
    refs = known or KnownRefs()
    known_ids = refs.ids if has_catalog else None
    known_entity_types = refs.types if has_catalog else None
    known_names = refs.names
    known_name_ids = refs.name_ids
    known_ambiguous_names = refs.ambiguous

    errors, warnings = [], []

    def add(level, code, msg):
        (errors if level == "error" else warnings).append(msg)
        if records is not None:
            # 坐标写错时消息里的 ch420 是 agent 声称的章号，不是真章号，不记。
            chapter = None if code == "evidence_coord_format" else _chapter_of(msg)
            records.append({"code": code, "level": level,
                            "message": msg, "chapter": chapter})

    def err(code, msg):
        add("error", code, msg)

    def warn(code, msg):
        add("warning", code, msg)

    if not isinstance(batch, dict):
        err("batch_not_object", "批次不是 JSON 对象")
        return errors, warnings

    ids = set()
    entity_ids = set()
    entity_types = dict(known_entity_types or {})
    # 留空 id 的实体：派生 id 与正名都算「本批可引用」。
    derived_ids: set[str] = set()
    name_index: dict[str, set[str]] = {}
    for key in ("entities", "foreshadows", "places", "concepts", "volumes"):
        for item in batch.get(key) or []:
            if not isinstance(item, dict):
                err("item_not_object", f"{key} 有非对象条目")
                continue
            ident = item.get("id")
            if not ident:
                # 新实体允许不写 id：merge 会按 name + type 派生一个确定性的。
                # 但已有 id 必须是合法形态，且不能是「占位 id」。
                if key != "entities":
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
            if key == "entities":
                eid = str(ident) if ident else entity_id(item.get("name"), item.get("type"))
                if not ident:
                    derived_ids.add(eid)
                entity_ids.add(eid)
                entity_types[eid] = item.get("type")
                nkey = norm(item.get("name") or "")
                if nkey:
                    name_index.setdefault(nkey, set()).add(eid)
                if item.get("type") not in ENTITY_TYPES:
                    err("entity_type_invalid", f"实体 {ident} 的 type 越界：{item.get('type')}")
                if len(item.get("desc") or "") > 100:
                    warn("entity_desc_too_long", f"实体 {ident} 简介超过 100 字")
                # 职务/称谓不是这个人的名字：两个不同角色都可能被叫「大长老」，
                # 共用它归并会把两个人并成一条，属性随之张冠李戴。抽取阶段就提醒。
                for alias in item.get("aliases") or []:
                    if is_generic_alias(alias):
                        warn("entity_alias_generic",
                             f"实体 {ident} 的别名「{alias}」是职务/泛称，不指向具体的人："
                             "merge 不会用它并簇，不同角色共用时会被并成一个人。"
                             "只保留原文里的专称")

    # 同名**不同类型**才是歧义：引用写正名判断不了指谁。同名同类型会被 merge
    # 按 (正名, type) 并成一条，写正名指向明确，不算歧义。
    for nkey, hits in sorted(name_index.items()):
        kinds = {str(entity_types.get(h)) for h in hits}
        if len(kinds) > 1:
            kinds_text = "、".join(sorted(kinds))
            err("entity_name_ambiguous",
                f"实体正名「{nkey}」在本批对应类型不同的实体（{kinds_text}）："
                "引用写正名指不清，请写成更完整的正名；确属两个实体就按模板手写可区分的 id")

    def known_ref(value) -> bool:
        """引用是否可以解析：本批/目录 id、留空实体的派生 id、本批或目录正名。"""
        text = str(value)
        if text in ids or text in derived_ids or text in (known_ids or ()):
            return True
        nk = norm(text)
        return nk in name_index or nk in (known_names or ())

    def local_ref(value) -> bool:
        """只认本批：用于 new_entities 这类「本批新登场」语义的字段。"""
        text = str(value)
        return text in ids or text in derived_ids or norm(text) in name_index

    def ambiguous_hint(value) -> str:
        """目录里同名多类型时给一句可操作的提示，而不是笼统说「不存在」。"""
        if norm(str(value)) in (known_ambiguous_names or ()):
            return "；该正名在目录里对应多个类型不同的实体，请改写成实体 id"
        return ""

    def ref_id(value) -> str:
        """把引用换成实体 id（便于查类型）；名字解析不出唯一实体时原样返回。"""
        text = str(value)
        if text in entity_types or text in derived_ids:
            return text
        hits = name_index.get(norm(text))
        if hits and len(hits) == 1:
            return next(iter(hits))
        return (known_name_ids or {}).get(norm(text), text)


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


    def _relations():
        for r in batch.get("relations") or []:
            for side in ("s", "t"):
                if not r.get(side):
                    err("relation_endpoint_missing", f"关系缺少 {side}")
                elif not known_ref(r[side]):
                    msg = (f"关系 {side}={r[side]} 不在本批实体中"
                           "（端点写实体 id 或正名都可以）")
                    if known_ids is not None:
                        msg += "；目录里也没有这个 id / 正名"
                    err("relation_endpoint_unknown", msg + ambiguous_hint(r[side]))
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
            if ch.get("emotion") is not None and ch["emotion"] not in EMOTIONS:
                err("chapter_emotion_invalid", f"ch{num} emotion 越界：{ch['emotion']}")
            for ref in ch.get("new_entities") or []:
                if not local_ref(ref):
                    err("chapter_ref_unknown",
                        f"ch{num} 的 new_entities 引用了本批不存在的实体：{ref}（写 id 或正名）")
            for ref in ch.get("new_foreshadows") or []:
                if str(ref) not in ids:
                    err("chapter_ref_unknown", f"ch{num} 引用了本批不存在的 id：{ref}")
            for b in ch.get("battles") or []:
                for side in ("a", "b"):
                    if not b.get(side):
                        continue
                    if not known_ref(b[side]):
                        err("chapter_battle_unknown",
                            f"ch{num} battles 引用了本批不存在的实体：{b[side]}（写 id 或正名）"
                            + ambiguous_hint(b[side]))
                        continue
                    eid = ref_id(b[side])
                    # battles 双方必须是人物。类型只在本批或 known_entity_types 里查得到；
                    # 有全集时连跨批引用一起判，不再等 validate.py 规则4。
                    etype = entity_types.get(eid)
                    if (etype is not None or known_entity_types is not None) \
                            and etype != "character":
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
        # 批内父级也在时，顺手把「子 branch == 父 branch」判掉；父级在别的批次时
        # 由 check_cross_batch 统一判。
        places = [p for p in batch.get("places") or [] if isinstance(p, dict)]
        by_place_id = {str(p["id"]): p for p in places if p.get("id")}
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
                    and (parent in entity_ids or parent.startswith("e_"))):
                err("place_parent_entity_id",
                    _entity_parent_msg(p.get("name") or p.get("id"), parent))

        # 名称类型能收窄层级：坊市、山脉、城池按 taxonomy 是 L3，判成 L4 会把
        # 地点志和地图层往深里推一级。只查「判高」这一侧，避免把谷中宗门误判。
        # 词表复用 place_levels.type_level（长词优先），不再用裸子串「山」——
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
            if f.get("confidence") is not None and f["confidence"] not in CONFIDENCE_LEVELS:
                err("foreshadow_confidence_invalid",
                    f"伏笔 {f.get('id')} 的 confidence 越界：{f['confidence']}"
                    "（只允许 high / medium / low）")

    def _evidence():
        # 证据规则与 validate.py 共用一份实现：坐标写法、段落越界、quote 形状/命中，
        # 写完批次当场发现，不用等 merge 后的 validate。
        class _LintReport:
            def err(self, _rule, msg, code=""):
                err(code or "evidence", msg)

            def warn(self, _rule, msg, code=""):
                warn(code or "evidence", msg)

        chapters_total = meta.get("chapters_found")
        if not isinstance(chapters_total, int):
            chapters_total = len(meta.get("chapters") or []) or None
        EvidenceChecker(_LintReport(), chapters_total=chapters_total,
                        chapters_dir=chapters_dir).check(batch)

    _entities()
    _relations()
    _concepts()
    _chapters()
    _places()
    _foreshadows()
    _evidence()
    return errors, warnings




def check_cross_batch(pairs):
    """跨批次一致性：批内各自合法、合起来才暴露的问题。

    单批校验看不见「同一个 id 在两批里指向不同地名」——每批都自洽，merge
    才撞车；也看不见「parent 写的 id/地名在整本书里都不存在」，merge 会把它
    静默置空。这些规则只能看全部批次，所以挂在 `--all` 上，merge 也调这里。

    返回 (errors, warnings)；错误码口径与 `check()` 一致，便于 failures 归类。
    """
    errors, warnings = [], []
    id_collections = {}   # id -> {entities, places, concepts, foreshadows, volumes}
    place_names = {}      # 地点 id -> 地名集合
    name_ids = {}         # 归一化地名 -> 地点 id 集合
    entity_ids = set()
    entity_names = {}     # 实体 id -> 正名集合
    entity_name_ids = {}  # (归一化正名, type) -> 实体 id 集合
    entity_name_display = {}
    place_by_id = {}
    place_name_to_id = {}

    for _, batch in pairs:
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
            pid, name = p.get("id"), p.get("name")
            if pid:
                place_by_id[str(pid)] = p
            if pid and name:
                place_names.setdefault(str(pid), set()).add(str(name))
                name_ids.setdefault(norm(str(name)), set()).add(str(pid))
                place_name_to_id.setdefault(norm(str(name)), []).append(str(pid))

    # 1) 一个 id 对应多个地名：引用键有歧义，merge 会直接拒绝合并。
    for pid, names in sorted(place_names.items()):
        if len(names) > 1:
            shown = "、".join(sorted(names)[:6]) + ("…" if len(names) > 6 else "")
            errors.append(
                f"地点 id 冲突：{pid} 被 {len(names)} 个地名共用（{shown}）；"
                "一个 id 只能对应一个地名，改批次里重复的 id 再合并")

    # 2) 跨表重名：id 要跨 entities / places / concepts / foreshadows / volumes 唯一。
    for ident, colls in sorted(id_collections.items()):
        if len(colls) > 1:
            errors.append(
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
                errors.append(_entity_parent_msg(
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
        errors.append(
            f"地点 {name} 的 parent={parent} 在全部批次里找不到（{fname}）；"
            "merge 会把它置空，请改成地点 id 或地名")
    if len(unresolved) > 8:
        errors.append(f"另有 {len(unresolved) - 8} 个地点的 parent 解析不到")

    # 4) 一个地名对应多个 id：合并保留先出现的，换批次顺序就换 id。
    # 被丢弃 id 的子地点 parent 引用会被 merge 重映射到保留的 id，不会再悬空；
    # 但 id 本身会随批次顺序漂移，仍建议后续批次沿用首次的 id。
    for name, ids in sorted(name_ids.items()):
        if len(ids) > 1:
            warnings.append(
                f"地名「{name}」在不同批次用了 {len(ids)} 个 id"
                f"（{'、'.join(sorted(ids))}）；合并只保留先出现的那个（子地点引用会自动重映射），"
                "建议统一成首次的 id")

    # 5) 实体 id 与正名要一一对应。单批看不出来：同一 id 在 A 批叫「方源」、
    # 在 B 批叫「方正」，两批都自洽，merge 后属性会张冠李戴。
    for eid, names in sorted(entity_names.items()):
        if len(names) > 1:
            shown = "、".join(sorted(names)[:6]) + ("…" if len(names) > 6 else "")
            errors.append(
                f"实体 id 冲突：{eid} 被 {len(names)} 个正名共用（{shown}）；"
                "一个 id 只能对应一个实体，改批次里重复的 id 再合并")
    for key, ids in sorted(entity_name_ids.items()):
        if len(ids) > 1:
            shown = entity_name_display.get(key, key[0])
            kind = f"（{key[1]}）" if key[1] else ""
            warnings.append(
                f"实体「{shown}」{kind}在不同批次用了 {len(ids)} 个 id"
                f"（{'、'.join(sorted(ids))}）；merge 会按名字并簇，"
                "建议统一成首次的 id，避免成员随批次顺序漂移")

    # 6) 子地点的 branch 必须与父级一致。跨批时父级可能在另一批，单批查不到；
    # 不一致会让地点志的层级分支在 merge 后错位（validate.py 规则9）。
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
        if parent_branch and parent_branch != branch:
            errors.append(
                f"地点 {p.get('name') or pid} 的 branch={branch} 与父级 "
                f"{parent_p.get('name') or parent_p.get('id')} 的 branch={parent_branch} "
                "不一致；branch 必须与父级相同，按 references/place-taxonomy.md 改")
    return errors, warnings


