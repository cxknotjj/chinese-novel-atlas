# 由 scripts/sync_skills.py 从 scripts/novel_atlas/briefs/__init__.py 生成，请勿手改。
"""按阅读进度的实体简介与生平检查点（证据包 → agent 生成 → 校验写回）。"""

from .core import (STORE_FILENAME, TARGETS_FILENAME, TARGETS_SCHEMA,  # noqa: F401
                   apply_briefs, apply_profiles, apply_profiles_to_entities,
                   build_pack, build_profile_pack, find_brief_at, important_target_ids,
                   is_first_checkpoint, load_target_ids,
                   merge_checkpoints, merge_profiles, read_bio_targets, remap_briefs_for_merge,
                   remap_profiles_for_merge, resolve_character_refs,
                   serialize_brief_store, split_brief_store, validate_checkpoints,
                   validate_profiles, write_bio_targets)
from .importance import (counting_names, format_review_markdown,  # noqa: F401,E402
                       review_important)
