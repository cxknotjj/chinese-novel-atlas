# 由 scripts/sync_skills.py 从 scripts/novel_atlas/diagnostics.py 生成，请勿手改。
"""诊断条目与报告的唯一定义。

五个校验器此前各存一套 errors / warnings：

- `validate.py` 是 `(规则, 文案)` 元组；
- `lint.py` 是文案字符串，外加给 `failures.jsonl` 的 `{code, level, message, chapter}`；
- `realms.py` 是 `{"rule": ..., 附加字段, "msg": ...}`；
- `atlas_map.py` 与 `places.py` 各是自己的 JSON 形状。

「一条诊断带等级、码、文案、章号」因此写了五遍，`lint` 为了复用
`EvidenceChecker` 还要临时造一个适配器。这里只保留一个条目模型 `Diagnostic`
和一个容器 `Report`：校验器负责追加，各自既有的输出形状由 `Report` 的
renderer 还原，文案与退出码不变。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LEVEL_ERROR = "error"
LEVEL_WARNING = "warning"
# 既不是错也不是建议的提示（`places.py audit` 的「邻接参考」）。
LEVEL_INFO = "info"

CH_RE = re.compile(r"ch(\d+)")

# 这几个码的文案里的 chN 是 agent 声称的章号，不是定位，不能记成 chapter。
NO_CHAPTER_CODES = frozenset({"evidence_coord_format"})

# lint 发给 failures.jsonl 的稳定机器码 → (等级, 一句说明)。
# 台账与 `failures.py` 的聚合按 code 归类，改文案不影响下游，改 code 才会；
# `tests/test_diagnostics.py` 门禁要求这里的集合与 lint / evidence 实际发出的
# 码完全一致，新增规则忘了登记就会红。
CODES = {
    "batch_not_object": (LEVEL_ERROR, "批次文件不是 JSON 对象"),
    "cross_batch": (LEVEL_ERROR, "跨批次一致性问题（id 冲突、parent 悬空、branch 不一致等）"),
    "item_not_object": (LEVEL_ERROR, "集合里有非对象条目"),
    "id_missing": (LEVEL_ERROR, "非实体条目缺少 id"),
    "id_format": (LEVEL_ERROR, "id 不符合 ^[a-z0-9_]+$"),
    "id_placeholder": (LEVEL_ERROR, "id 是 e_new_001 / e_1 这类占位写法"),
    "id_duplicate": (LEVEL_ERROR, "同一批次里 id 重复"),
    "entity_type_invalid": (LEVEL_ERROR, "实体 type 越界"),
    "entity_important_invalid": (LEVEL_ERROR, "实体 important 应为布尔值"),
    "entity_name_ambiguous": (LEVEL_ERROR, "同名不同类型，引用写正名指不清"),
    "entity_desc_too_long": (LEVEL_WARNING, "实体简介超过 150 字"),
    "entity_desc_spoiler": (LEVEL_WARNING, "实体 desc 含剧透词"),
    "entity_alias_generic": (LEVEL_WARNING, "别名是职务/泛称，merge 不会用它并簇"),
    "generic_name_id_required": (LEVEL_ERROR,
                                 "泛称正名跨批再现时必须沿用目录 id / 写 same_as / 手写可区分 id"),
    "same_as_unknown": (LEVEL_ERROR, "实体 same_as 不是字符串或指向目录里找不到的实体 id"),
    "same_as_self_or_same_batch": (LEVEL_ERROR, "实体 same_as 指向自身或本批实体"),
    "same_as_type_conflict": (LEVEL_ERROR, "实体 same_as 两端实体类型不一致"),
    "same_as_conflict": (LEVEL_ERROR, "实体 same_as 与显式 id 冲突，或同批多实体争同一目标"),
    "power_history_not_object": (LEVEL_ERROR, "power_history 含非对象条目"),
    "power_history_ch_invalid": (LEVEL_ERROR, "power_history 章号不是整数"),
    "power_history_realm_missing": (LEVEL_ERROR, "power_history 缺少境界"),
    "power_history_realm_note": (LEVEL_WARNING, "power_history 的 note 提到的境界与 realm id 不一致"),
    "power_history_order": (LEVEL_ERROR, "power_history 章号回退"),
    "power_history_duplicate": (LEVEL_ERROR, "power_history 同章重复同一条"),
    "relation_endpoint_missing": (LEVEL_ERROR, "关系缺少 s 或 t"),
    "relation_endpoint_unknown": (LEVEL_ERROR, "关系端点不在本批/目录里"),
    "relation_weight_range": (LEVEL_ERROR, "关系 weight 越界"),
    "relation_confidence_invalid": (LEVEL_ERROR, "关系 confidence 越界"),
    "relation_type_invalid": (LEVEL_ERROR, "关系 type 越界"),
    "concept_kind_invalid": (LEVEL_ERROR, "概念 kind 越界"),
    "chapter_ch_not_int": (LEVEL_ERROR, "chapters[].ch 不是整数"),
    "chapter_out_of_meta": (LEVEL_ERROR, "章节号不在 chunk-meta 的章段内"),
    "chapter_file_missing": (LEVEL_ERROR, "找不到章节文件"),
    "chapter_words_mismatch": (LEVEL_ERROR, "章字数与 chunk-meta 差异 >5%"),
    "chapter_words_missing": (LEVEL_WARNING, "章节缺 words，无法与 chunk-meta 核对"),
    "chapter_summary_too_long": (LEVEL_ERROR, "章摘要超过 80 字"),
    "chapter_hook_too_long": (LEVEL_ERROR, "章末钩子超过 30 字"),
    "chapter_hook_p_invalid": (LEVEL_ERROR, "章 hook_p 不是合法段号（整数且不越界）"),
    "chapter_hook_p_not_at_end": (LEVEL_WARNING, "章 hook_p 不在最后 3 段，确认是否章末钩子"),
    "chapter_hook_p_orphan": (LEVEL_WARNING, "章 hook_p 存在但 hook / hook_type 未构成钩子"),
    "chapter_tension_range": (LEVEL_ERROR, "章 tension 越界"),
    "chapter_hook_type_invalid": (LEVEL_ERROR, "章 hook_type 越界"),
    "chapter_emotion_invalid": (LEVEL_ERROR, "章 emotion 越界"),
    "chapter_ref_unknown": (LEVEL_ERROR, "章节 new_entities / new_foreshadows 引用不存在"),
    "chapter_battle_unknown": (LEVEL_ERROR, "章节 battles 引用不存在"),
    "chapter_battle_not_character": (LEVEL_ERROR, "章节 battles 的一方不是人物"),
    "place_taxonomy_missing": (LEVEL_WARNING, "地点缺 level / branch"),
    "place_branch_invalid": (LEVEL_ERROR, "地点 branch 越界"),
    "place_type_invalid": (LEVEL_ERROR, "地点 type 越界"),
    "place_branch_parent_mismatch": (LEVEL_ERROR, "子地点 branch 与父级不一致"),
    "place_parent_missing": (LEVEL_ERROR, "L2+ 地点没有 parent"),
    "place_parent_entity_id": (LEVEL_ERROR, "地点 parent 写成了实体 id"),
    "place_level_conflict": (LEVEL_WARNING, "地点 level 与名称类型冲突"),
    "foreshadow_importance_range": (LEVEL_ERROR, "伏笔 importance 越界"),
    "foreshadow_content_too_long": (LEVEL_WARNING, "伏笔 content 超过 50 字"),
    "foreshadow_spoiler": (LEVEL_WARNING, "伏笔 content 含剧透词，像回收期视角"),
    "foreshadow_confidence_invalid": (LEVEL_ERROR, "伏笔 confidence 越界"),
    "evidence_not_object": (LEVEL_ERROR, "evidence 不是 {coordinate, quote} 对象"),
    "evidence_extra_keys": (LEVEL_ERROR, "evidence 含多余字段"),
    "evidence_coord_format": (LEVEL_ERROR, "坐标不是 chN / chN:pM"),
    "evidence_ch_out_of_range": (LEVEL_ERROR, "坐标章号超出总章数"),
    "evidence_para_out_of_range": (LEVEL_ERROR, "坐标段号超出该章段数"),
    "evidence_para_mismatch": (LEVEL_ERROR, "quote 不在坐标指向的段落"),
    "evidence_quote_empty": (LEVEL_ERROR, "quote 为空"),
    "evidence_quote_too_long": (LEVEL_ERROR, "quote 超过 120 字"),
    "evidence_quote_newline": (LEVEL_ERROR, "quote 含换行"),
    "evidence_quote_not_found": (LEVEL_WARNING, "quote 在原文里找不到"),
    "evidence_quote_spans_para": (LEVEL_WARNING, "quote 跨了多个段落"),
    "evidence_not_array": (LEVEL_ERROR, "evidence 不是数组"),
    "evidence_empty": (LEVEL_ERROR, "evidence 为空"),
    "evidence_ch_mismatch": (LEVEL_WARNING, "证据章与 first_ch 不一致"),
    "collection_invalid": (LEVEL_ERROR, "collection 标签不是字符串数组"),
    "collection_unknown": (LEVEL_ERROR, "条目引用了未声明的图鉴 id"),
    "collection_source_invalid": (LEVEL_ERROR, "条目类型/概念 kind 不在图鉴允许来源内"),
    "collection_field_required": (LEVEL_WARNING, "图鉴必填字段缺失（合并后 validate 按最终 attrs 报错）"),
    "collection_enum_invalid": (LEVEL_ERROR, "图鉴枚举字段取值越界"),
    "collection_number_invalid": (LEVEL_ERROR, "图鉴数值字段不是数值"),
    "collection_attrs_undeclared": (LEVEL_WARNING, "图鉴成员的 attrs 有未声明键"),
    "attrs_key_undeclared": (LEVEL_ERROR, "实体 attrs 键不在 attrs.rules.txt 的规范键/临时键里"),
    "mention_batch_invalid": (LEVEL_ERROR, "提及批次不是对象或 mentions 不是数组"),
    "mention_entity_unknown": (LEVEL_ERROR, "提及的 entity 引用无法解析"),
    "mention_entity_not_character": (LEVEL_ERROR, "提及索引只记录 character 实体"),
    "mention_match_invalid": (LEVEL_ERROR, "提及 match 越界"),
    "mention_confidence_invalid": (LEVEL_ERROR, "提及 confidence 越界"),
    "mention_coord_invalid": (LEVEL_ERROR, "提及坐标不是合法的 chN:pM 段级坐标"),
    "mention_out_of_batch": (LEVEL_ERROR, "提及坐标章号不在该提及批次章段内"),
    "mention_quote_mismatch": (LEVEL_ERROR, "提及 quote 未落在坐标所指段落"),
    "mention_evidence_required": (LEVEL_ERROR, "提及缺少坐标证据，或 disguise/title 缺少 evidence"),
    "mention_text_missing": (LEVEL_ERROR, "name/alias 提及段落未含已激活正名或别名"),
    "mention_generic_alias": (LEVEL_ERROR, "泛称不能标成 match=alias"),
    "batch_desc_residual": (LEVEL_WARNING, "分析期批次残留 desc（已废止，首现简介写 out/briefs-NN.json）"),
    "brief_batch_invalid": (LEVEL_ERROR, "首现简介批次不是对象或 briefs 不是数组"),
    "brief_invalid_field": (LEVEL_ERROR, "首现简介检查点字段类型或取值问题"),
    "brief_extra_fields": (LEVEL_ERROR, "首现简介检查点含未声明字段"),
    "brief_missing_field": (LEVEL_ERROR, "首现简介检查点缺少必填字段"),
    "brief_entity_unknown": (LEVEL_ERROR, "首现简介的 entity 引用无法解析"),
    "brief_window_invalid": (LEVEL_ERROR, "首现简介检查点必须 window=[ch, ch]"),
    "brief_out_of_batch": (LEVEL_ERROR, "首现简介 ch 不在该批次章段内"),
    "brief_not_first_ch": (LEVEL_ERROR, "首现简介 ch 不等于条目 first_ch"),
    "brief_summary_too_long": (LEVEL_ERROR, "首现简介 summary 超过 100 字"),
    "brief_spoiler_text": (LEVEL_ERROR, "首现简介 summary 含回收期措辞"),
    "brief_coord_invalid": (LEVEL_ERROR, "首现简介 coords 不是合法 chN:pM 段落号"),
    "brief_future_coord": (LEVEL_ERROR, "首现简介 coords 超过首现章"),
    "brief_duplicate_checkpoint": (LEVEL_ERROR, "首现简介批次内同实体重复"),
    "brief_missing_checkpoint": (LEVEL_ERROR, "本批首次登场条目缺少首现简介"),
}


# 各校验器实际会发出的规则标签 / 错误码 → (等级元组, 说明)。
# 只登记现有名称，不改输出；tests/test_diagnostics.py 用 AST 对照调用点，
# 新增规则漏登记会红。后续要统一英文码时，先在这里加映射再迁消费方。
_VALIDATE_CODES = {
    "结构": (("error",), "顶层字段缺失或类型错误"),
    "meta": (("error",), "meta 必填字段、类型或取值问题"),
    "规则1": (("error",), "跨集合引用不存在（关系端点、章节引用、parent 等）"),
    "规则2": (("error",), "id 全局唯一与形态非法"),
    "规则3": (("error",), "关系类型越界"),
    "规则4": (("error",), "weight / tension / importance 等数值越界"),
    "规则5": (("error",), "境界体系 family / rank / name 结构冲突"),
    "规则6": (("error",), "章节战斗/战力时间线的引用类型或阶段错误"),
    "规则7": (("error",), "地点或实体 parent 链成环"),
    "规则8": (("error", "warning"), "章节号、摘要、覆盖范围问题"),
    "规则9": (("error", "warning"), "地点地理类型 level / branch / type / parent 问题"),
    "规则10": (("error",), "coverage 与 meta.chapters 不一致"),
    "字段": (("error", "warning"), "字段缺失、类型或内容问题"),
    "枚举": (("error",), "枚举值越界"),
    "长度": (("warning",), "文本超过长度限制"),
    "命名": (("warning",), "id 未使用约定前缀"),
    "剧透": (("warning",), "回收期视角的文本里出现剧透措辞"),
    "卷": (("error", "warning"), "卷定义或卷号问题"),
    "跌境": (("warning",), "战力或境界时间线倒退提示"),
    "status": (("error",), "伏笔或条目状态非法"),
    "地图": (("error", "warning"), "map_layout 结构、字段与地图规则问题"),
    "空间": (("error", "warning"), "spatial_relations 结构、引用与取值问题"),
    "证据": (("error", "warning"), "证据坐标或 quote 无法落到原文"),
    "图鉴": (("error", "warning"), "图鉴声明、成员标签与字段值问题"),
}
_REALMS_CODES = {
    "family.id": (("error",), "families[].id 重复或缺失"),
    "realm.id.missing": (("error",), "境界缺少 id"),
    "realm.id.dup": (("error",), "境界 id 重复"),
    "realm.family.dangling": (("error",), "境界的 family 指向不存在的可比域"),
    "realm.rank.dup": (("error",), "同 (family, path, rank) 位置被占用"),
    "realm.name.dup": (("error",), "同族内境界名重复"),
    "realm.rank.invalid": (("error",), "rank 不是整数"),
    "evidence.coordinate": (("error",), "证据坐标格式非法"),
    "conflict.open": (("warning",), "证据冲突未解决"),
    "evidence.not_found": (("error",), "原文找不到证据片段"),
    "realm.name.absent": (("warning",), "境界名未在原文出现"),
    "power_history.realm": (("error",), "战力时间线引用了体系外境界"),
    "power_history.stage": (("error",), "小阶段不属于对应境界"),
    "power_history.provisional": (("warning",), "引用了未核实的境界"),
    "power_history.order": (("error",), "战力时间线章号回退"),
    "power_history.regress": (("warning",), "战力/境界倒退提示"),
}
_PLACE_LEVEL_CODES = {
    "断链": (("error",), "parent 指向不存在的地点"),
    "缺 level": (("error",), "地点缺少 level"),
    "L1有父级": (("error",), "L1 地点不应有 parent"),
    "缺父级": (("error",), "L2+ 地点缺少 parent"),
    "L1结构": (("error",), "宗门/洞府/殿阁不能当地理根节点"),
    "level 倒挂": (("warning",), "子地点 level 低于父级"),
    "分支不一致": (("error",), "子地点 branch 与父级不一致"),
    "首现倒挂": (("warning",), "子地点首现章早于父级"),
    "重名": (("warning",), "存在同名地点"),
    "简介线索": (("warning", "info"), "简介提到其他地点，可能是归属/邻近线索"),
}
_MAP_CODES = {
    "map": (("error", "warning"), "map_layout / atlas 字段与结构问题"),
    "空间": (("error", "warning"), "spatial_relations 结构、引用与取值问题（与 validate 共用）"),
    "证据": (("warning",), "空间关系 quote 在该章原文中找不到"),
}

VALIDATOR_CODES = {
    "lint": {code: ((level,), note) for code, (level, note) in CODES.items()},
    "validate": _VALIDATE_CODES,
    "map": _MAP_CODES,
    "realms": _REALMS_CODES,
    "place_levels": _PLACE_LEVEL_CODES,
}
CODE_MARK_BEGIN = "<!-- BEGIN error-codes -->"
CODE_MARK_END = "<!-- END error-codes -->"


def render_codes_markdown() -> str:
    """把各校验器的现有码/规则标签渲染成文档块。"""
    lines = [CODE_MARK_BEGIN, "### 错误码与规则标签（由 `novel_atlas/diagnostics.py` 生成）", "",
             "改码表后重跑 `render_codes_markdown()`；`tests/test_contract_docs.py` 比对。", ""]
    for validator, codes in VALIDATOR_CODES.items():
        lines += [f"**`{validator}`**", ""]
        for code, (levels, note) in codes.items():
            lines.append(f"- `{code}`（{' / '.join(levels)}）：{note}")
        lines.append("")
    lines.append(CODE_MARK_END)
    return "\n".join(lines)


def shown_value(value):
    """越界报错里回显取值：空串写成「空串」，否则原样——不然冒号后面什么都没有。"""
    return "空串" if value == "" else value


def chapter_of(message: str):
    """从文案里取第一个 chN 当章号，取不到就 None。

    只用于台账归类与汇总，不参与任何判定：文案里没有章号不算错。
    """
    m = CH_RE.search(str(message))
    return int(m.group(1)) if m else None


@dataclass(frozen=True)
class Diagnostic:
    """一条诊断。

    `code` 是输出里的规则名或机器码（`validate` 的「规则1」、lint 的
    `id_duplicate`、realms 的 `realm.id.dup`）；`detail_code` 是可选的更细
    机器码（`evidence.py` 的 `evidence_quote_empty`），只有 `failures.jsonl`
    认它。`data` 是 `realms` 那类带附加字段的输出。
    """

    level: str
    message: str
    code: str = ""
    detail_code: str = ""
    chapter: int | None = None
    data: dict = field(default_factory=dict)


class Report:
    """诊断容器：校验器只负责追加，输出形状由 renderer 还原。"""

    def __init__(self, items=None):
        self.items: list[Diagnostic] = list(items or [])

    def add(self, level, code, message, detail_code="", data=None):
        if not (NO_CHAPTER_CODES & {code, detail_code}):
            chapter = chapter_of(message)
        else:
            chapter = None
        self.items.append(Diagnostic(level=level, message=message, code=code,
                                     detail_code=detail_code, chapter=chapter,
                                     data=dict(data or {})))

    def err(self, code, message="", detail_code="", data=None):
        self.add(LEVEL_ERROR, code, message, detail_code, data)

    def warn(self, code, message="", detail_code="", data=None):
        self.add(LEVEL_WARNING, code, message, detail_code, data)

    def info(self, code, message="", detail_code="", data=None):
        self.add(LEVEL_INFO, code, message, detail_code, data)

    def extend(self, other):
        self.items.extend(other.items)

    def of(self, level):
        return [d for d in self.items if d.level == level]

    # ---- renderer：每种形状对应一个既有输出契约 ----

    def pairs(self, level):
        """`validate`：`(规则, 文案)` 元组列表。"""
        return [(d.code, d.message) for d in self.of(level)]

    def messages(self, level):
        """`lint` / `atlas_map`：纯文案列表。"""
        return [d.message for d in self.of(level)]

    def records(self):
        """`failures.jsonl`：`{code, level, message, chapter}`，可跨等级混排。"""
        return [{"code": d.detail_code or d.code, "level": d.level,
                 "message": d.message, "chapter": d.chapter} for d in self.items]

    def dicts(self, level):
        """`realms check --json`：`{rule, ...附加字段, msg}`，msg 只在有文案时出现。"""
        out = []
        for d in self.of(level):
            row = {"rule": d.code}
            row.update(d.data)
            if d.message:
                row["msg"] = d.message
            out.append(row)
        return out

    def audit_rows(self, level):
        """`places.py audit`：`{code, place, detail}`。"""
        return [{"code": d.code, "place": d.data.get("place"), "detail": d.message}
                for d in self.of(level)]

    def as_result(self, **extra):
        """`atlas_map.audit_data`：`{errors, warnings, ...extra}`。"""
        return {"errors": self.messages(LEVEL_ERROR),
                "warnings": self.messages(LEVEL_WARNING), **extra}

    # ---- 便利属性：validate 及其调用方按元组解包 ----

    @property
    def errors(self):
        return self.pairs(LEVEL_ERROR)

    @property
    def warnings(self):
        return self.pairs(LEVEL_WARNING)
