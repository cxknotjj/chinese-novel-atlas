# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/__init__.py 生成，请勿手改。
"""validate — 按 schema 契约校验 atlas 档案，按校验域分文件。

`validate()` 曾是一个 839 行、21 个小节的函数：改一条规则要在八百行里定位，
也没法按规则单测。这里按域拆成五个模块，`validate()` 只保留编排——建索引，
按原小节顺序逐段调用，诊断都追加进同一个 `Report`。

调用顺序就是输出顺序：`Report` 按追加顺序渲染，`--json` 的 `errors_by_rule`
是 dict，键序取决于规则首次出现的顺序。调整下面两行的位置会改变终端输出与
JSON，所以顺序必须与拆分前一致。
"""

from __future__ import annotations

from novel_atlas.diagnostics import Report  # noqa: F401  (validate.py 再导出)

from . import collections, evidence, places, realms, refs, schema
from .common import AtlasIndex, build_index, num  # noqa: F401


def validate(data, report, chunk_meta=None, book=None):
    meta = data.get("meta") or {}

    schema.check_top(data, report)
    ids = schema.check_ids(data, report)
    index = build_index(data, ids)

    # 引用（规则1）
    refs.check_relation_refs(data, report, index)
    refs.check_place_refs(data, report, index)
    # 地理类型与地点首现章
    places.check_levels(data, report, index)
    places.check_first_ch(data, report, index)
    realms.check_first_ch_groups(data, report)
    refs.check_entity_parents(data, report, index)
    # 境界轨迹与阵营字段自洽
    realms.check_attrs_realm(data, report)
    schema.check_group_attrs(data, report)
    # 枚举与区间
    schema.check_relation_enums(data, report)
    schema.check_ranges(data, report)
    # 境界结构、战力时间线、parent 成环
    realms.check_families(data, report)
    realms.check_power_timeline(data, report, index)
    refs.check_cycles(data, report, index)
    # 章节覆盖、伏笔回收与状态
    schema.check_chapter_coverage(data, report, chunk_meta)
    schema.check_foreshadow_payoff(data, report)
    schema.check_foreshadow_status(data, report)
    # 枚举 / 长度 / 字段形态
    schema.check_enums_and_lengths(data, report)
    schema.check_entity_briefs(data, report, book / "chapters" if book else None)

    # 证据坐标与原文片段，空间关系复用同一份章文本
    checker = evidence.check(data, report, meta, book)
    places.check_spatial(data, report, index, checker.chapter_text)
    places.check_map_layout(data, report, index)
    schema.check_volumes(data, report)
    collections.check_collections(data, report, book)
