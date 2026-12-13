# 由 scripts/sync_skills.py 从 scripts/novel_atlas/realms/io.py 生成，请勿手改。
"""境界相关文件的读写：scan 层、overrides、权威文件。"""

import json
from pathlib import Path

from ..book import read_json
from .frames import OVERRIDES_FILE, REALMS_FILE, SCAN_FILE
from .synth import synthesize


def read_scan(book):
    p = Path(book) / SCAN_FILE
    if not p.is_file():
        raise SystemExit(f"缺少 {p}\n  先跑 realms.py --book <书目录> write")
    return json.loads(p.read_text(encoding="utf-8"))


def read_overrides(book):
    return read_json(Path(book) / OVERRIDES_FILE, {}) or {}


def write_synthesized(book, scan, ov, pending=None):
    out = synthesize(scan, ov, pending)
    if not out["realms"]:
        return out, None
    path = Path(book) / REALMS_FILE
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return out, path
