# 由 scripts/sync_skills.py 从 scripts/novel_atlas/review/__init__.py 生成，请勿手改。
"""复核域：疑点结论（verdicts）与联网线索（web）。"""

from .verdicts import VERDICT_FILE, cmd_list, cmd_mark, cmd_show, cmd_stats, load_report, load_verdicts
from .web import build_web_questions, cmd_web_plan, cmd_web_report, validate_web_leads

__all__ = [
    "VERDICT_FILE", "build_web_questions", "cmd_list", "cmd_mark", "cmd_show",
    "cmd_stats", "cmd_web_plan", "cmd_web_report", "load_report", "load_verdicts",
    "validate_web_leads",
]
