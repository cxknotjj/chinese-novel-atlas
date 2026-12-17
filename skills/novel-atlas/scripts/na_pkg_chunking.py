# 由 scripts/sync_skills.py 从 scripts/novel_atlas/chunking/__init__.py 生成，请勿手改。
"""分章域：读原文、规则探测、落盘与报告。"""

from .readers import load_lines, read_text
from .rules import identify
from .write import (build_chunks, build_meta, emit_result, print_report, save_meta,
                    write_batch_texts, write_chapters)

__all__ = ["build_chunks", "build_meta", "emit_result", "identify", "load_lines",
           "print_report", "read_text", "save_meta", "write_batch_texts", "write_chapters"]
