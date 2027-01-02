# 由 scripts/sync_skills.py 从 scripts/novel_atlas/hook_rules.py 生成，请勿手改。
"""章末钩子判定与钩子率：Python 侧唯一口径。

钩子 = `hook` 文本非空且 `hook_type` 属于五类非「无」枚举（悬念 / 反转 /
冲突 / 危机 / 爽点）。`hook_type` 为「无」、缺失、空值、非法值都不算。
`template/80-analysis.js` 的 `isHook` 是同一公式的浏览器实现，修改时同步。
"""

from .enums import HOOK_TYPES

HOOK_ACTIVE_TYPES = frozenset(HOOK_TYPES - {"无"})


def is_hook(chapter):
    """该章是否算有章末钩子。"""
    return bool(chapter and str(chapter.get("hook") or "").strip()
                and chapter.get("hook_type") in HOOK_ACTIVE_TYPES)


def hook_rate(chapters):
    """钩子率（0–1）；空章节列表返回 0。"""
    chapters = chapters or []
    return sum(1 for c in chapters if is_hook(c)) / len(chapters) if chapters else 0.0
