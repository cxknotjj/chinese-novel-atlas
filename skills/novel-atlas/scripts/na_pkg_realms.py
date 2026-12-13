# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/__init__.py 生成，请勿手改。
"""境界域：扫描、合成、校验与报告。"""

from .check import check
from .frames import OVERRIDES_SCHEMA, SCHEMA_VERSION
from .io import read_overrides, read_scan, write_synthesized
from .report import report, review
from .scan import build_families, build_scan, load_chapters, next_default_name
from .synth import realm_id, synthesize

__all__ = [
    "OVERRIDES_SCHEMA", "SCHEMA_VERSION", "build_families", "build_scan", "check",
    "load_chapters", "next_default_name", "read_overrides", "read_scan",
    "realm_id", "report", "review", "synthesize", "write_synthesized",
]
