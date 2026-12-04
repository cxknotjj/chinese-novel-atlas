"""build.py --anomalies：把疑点与地图等级注入视图数据（demo 与页面同源）。

不传时保持原样，避免影响默认构建与 skill 用户。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "scripts" / "build.py"
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import write_atlas  # noqa: E402
TPL = '<!doctype html><html><body><script src="./data.js"></script></body></html>'


def _run(tmp: Path, *extra: str) -> subprocess.CompletedProcess:
    data = tmp / "data.json"
    data.write_text(json.dumps({
        "meta": {"title": "测试书", "chapters": 10},
        "entities": [], "places": [], "relations": [],
        "foreshadows": [], "chapters": [],
        "map_layout": {"mode": "schematic", "nodes": [], "regions": []},
    }, ensure_ascii=False), encoding="utf-8")
    write_atlas(tmp, json.loads(data.read_text(encoding="utf-8")))
    tpl = tmp / "viewer.html"
    tpl.write_text(TPL, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(BUILD), "--book", str(tmp), "--out", str(tmp / "out"),
         "--template", str(tpl), "--delivery", "link", "--skip-validate", *extra],
        capture_output=True, text=True, encoding="utf-8")


class BuildAnomaliesTest(unittest.TestCase):
    def test_injects_anomalies_and_map_levels(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            report = tmp / "anomalies.json"
            report.write_text(json.dumps({
                "version": "1.0", "total": 1, "live_ch": 10,
                "anomalies": [{"id": "an_x", "kind": "foreshadow_unresolved"}],
            }, ensure_ascii=False), encoding="utf-8")

            proc = _run(tmp, "--with-anomalies")
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

            js = (tmp / "out" / "atlas-web" / "core.js").read_text(encoding="utf-8")
            self.assertIn('"anomalies":[{"id":"an_x"', js)
            self.assertIn('"_anomalyMeta"', js)
            self.assertIn('"live_ch":10', js)
            self.assertIn('"_mapLevels"', js)

    def test_default_has_no_anomalies(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            proc = _run(tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            js = (tmp / "out" / "atlas-web" / "core.js").read_text(encoding="utf-8")
            self.assertNotIn('"anomalies"', js)
            # 地图等级与疑点无关：即使不注入 anomalies，也要有 _mapLevels
            self.assertIn('"_mapLevels"', js)


if __name__ == "__main__":
    unittest.main()
