# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/__init__.py 生成，请勿手改。
"""按阅读进度的实体简介与生平检查点（证据包 → agent 生成 → 校验写回）。"""

from .core import (STORE_FILENAME, apply_briefs, apply_desc_by_ch, build_pack,  # noqa: F401
                   find_brief_at, remap_briefs_for_merge, validate_checkpoints)
