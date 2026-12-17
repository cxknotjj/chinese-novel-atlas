# 由 scripts/sync_skills.py 从 scripts/novel_atlas/spoilers.py 生成，请勿手改。
"""回收期视角的剧透措辞：validate 与 lint 共用同一份词表。

页面按 plant_ch 截断整条记录、不会改写文本，所以伏笔 content 与实体 desc
里出现「后来 / 最终 / 其实是」这类回收期口吻，等于提前泄底。lint 在批次阶段
就提醒，validate 在 atlas 阶段兜底；词表只此一份，避免两边分叉。
"""

from __future__ import annotations

SPOILER_MARKS = ("后来", "后被", "最终", "结局", "其实是", "真相是")


def first_spoiler_mark(text):
    """返回命中的第一个剧透词；没命中返回 None。"""
    text = text or ""
    return next((w for w in SPOILER_MARKS if w in text), None)
