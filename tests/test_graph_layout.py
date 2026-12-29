"""图谱力导向布局稳定性：高连接度枢纽 + 近重合起点时预热不发散。

用 node 直接执行 `template/10-graph.js`（补最小 DOM / 数据桩），不引入浏览器依赖。
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRAPH = ROOT / "template" / "10-graph.js"
NODE = shutil.which("node")

_PRELUDE = r"""
const window = { devicePixelRatio: 1, addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  innerWidth: 1200, innerHeight: 800,
  localStorage: { getItem() { return null; }, setItem() {} } };
const localStorage = window.localStorage;
const performance = { now: () => Date.now() };
const requestAnimationFrame = () => {};
const cancelAnimationFrame = () => {};
const D = { entities: [], relations: [] };
const deg = new Map();
const GROUP_COLOR = {};
const CSS_VARS = { paper: '#FAF6EC', ink: '#333333', ink3: '#777777', crimson: '#A6314A',
  accent: '#B8925A', line: '#CCCCCC', gold: '#B8925A', seal: '#A6314A',
  water: '#3D6B7D', route: '#666666' };
const withAlpha = (c, a) => c;
const tplEl = () => ({});
const _ctx = new Proxy({}, { get(t, k) {
  if (k === 'measureText') return () => ({ width: 20 });
  if (k === 'canvas') return { width: 1200, height: 800 };
  return () => {};
}, set() { return true; } });
const _canvas = { getContext: () => _ctx, style: {}, addEventListener() {},
  width: 1200, height: 800,
  parentElement: { getBoundingClientRect: () => ({ width: 1200, height: 800 }) },
  getBoundingClientRect: () => ({ width: 1200, height: 800, left: 0, top: 0 }) };
const document = { hidden: false, visibilityState: 'visible', body: {},
  getElementById: id => id === 'canvas' ? _canvas : id === 'stage' ? { hidden: false } : null,
  querySelectorAll: () => [], querySelector: () => null,
  createElement: () => ({ getContext: () => _ctx, style: {} }),
  addEventListener() {} };
"""

_DRIVER = r"""
;(function () {
  // 600 个节点全部连向 e0（度数 599，模拟主角枢纽），并把两个节点放到几乎重合
  const ents = [], rels = [];
  for (let i = 0; i < 600; i++) {
    ents.push({ id: 'e' + i, name: '人物' + i, type: 'character', group: i < 300 ? '甲' : '乙' });
  }
  for (let i = 1; i < 600; i++) rels.push({ s: 'e0', t: 'e' + i, type: 'social', weight: 0.8 });
  D.entities = ents; D.relations = rels;
  rels.forEach(r => {
    deg.set(r.s, (deg.get(r.s) || 0) + 1);
    deg.set(r.t, (deg.get(r.t) || 0) + 1);
  });
  buildGraphData(false);
  nodes[1].x = nodes[2].x + 0.01; nodes[1].y = nodes[2].y;
  alpha = 1; warmLeft = 120; layoutWarmed = true;
  for (let i = 0; i < 240; i++) tick();
  let mx = 0, bad = 0;
  nodes.forEach(n => {
    if (!isFinite(n.x) || !isFinite(n.y)) bad++;
    mx = Math.max(mx, Math.abs(n.x), Math.abs(n.y));
  });
  process.stdout.write(JSON.stringify({ bad, maxAbs: mx, n: nodes.length }));
})();
"""


def run_layout():
    script = _PRELUDE + "\n" + GRAPH.read_text(encoding="utf-8") + "\n" + _DRIVER
    proc = subprocess.run([NODE, "-"], input=script, text=True, capture_output=True,
                          encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"10-graph.js 执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)


class GraphLayoutStabilityTest(unittest.TestCase):
    @unittest.skipIf(NODE is None, "没有 node：无法执行 viewer 的图谱模块")
    def test_hub_with_near_coincident_nodes_stays_bounded(self):
        out = run_layout()
        self.assertEqual(out["n"], 600)
        self.assertEqual(out["bad"], 0, "坐标不应出现非有限值")
        self.assertLess(out["maxAbs"], 1e5,
                        f"高连接度枢纽布局发散：maxAbs={out['maxAbs']}")


if __name__ == "__main__":
    unittest.main()
