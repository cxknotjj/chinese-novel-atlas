# 由 scripts/sync_skills.py 从 scripts/novel_atlas/validate/evidence.py 生成，请勿手改。
"""证据校验：坐标与原文片段。

规则实现在 `novel_atlas.evidence`，lint_batch 与 validate 共用一份；这里只
准备章节总数与章节目录，并把 checker 交回去——空间关系还要用它读章文本。
"""

from __future__ import annotations

from novel_atlas.evidence import EvidenceChecker


def check(data, report, meta, book):
    chapters_total = meta.get("chapters") if isinstance(meta.get("chapters"), int) else None
    book_ch_dir = (book / "chapters") if book is not None else None
    checker = EvidenceChecker(report, chapters_total=chapters_total,
                              chapters_dir=book_ch_dir)
    checker.check(data)
    return checker
