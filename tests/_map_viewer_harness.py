"""在 node 里跑真实的 viewer 地图模型代码（不碰 DOM）。

viewer 的各模块平铺在同一个闭包里，靠闭包共享 placeById / placeLevel 这类索引。
这里把地图模型需要的几个模块原样拼进一个函数，补上正式页面由 00-foundation 提供的
索引，就能直接调 buildMap2dModel / atlasStampPlan / buildDetailModel——测的是真代码，
不是另抄一份算法。只加载不在顶层碰 DOM 的模块（55 / 50 / 60 / 65 / 72）。
"""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "template"
NODE = shutil.which("node")
MODULES = ("55-map-region-surface.js", "50-map-model.js", "60-map-surface.js",
           "65-map-overlays.js", "72-map-detail.js")


def _foundation_slice() -> str:
    """placeDepth / placePath / placeLevel 三个纯函数，从源码里原样截出来。"""
    src = (TEMPLATE / "00-foundation.js").read_text(encoding="utf-8")
    return src[src.index("function placeDepth(p) {"):src.index("function placeBranchCN(p) {")]


def _modules() -> str:
    return "\n\n".join((TEMPLATE / name).read_text(encoding="utf-8")
                       for name in MODULES if (TEMPLATE / name).exists())


_PRELUDE = r'''
  // 正式页面里这些索引由 00-foundation 的 rebuildIndexes / rebuildPlaceTree 建好
  const FULL_D = __FULL__;
  const D = __DATA__;
  let cutoff = __CUTOFF__;
  let curView = 'map';
  const PALETTE = ['#A6314A', '#3D6B7D', '#6B4A7A', '#B8925A', '#5A7A5E'];
  const placeById = new Map();
  const placeChildren = new Map();
  const placeRoots = [];
  let PLACES = [];
  const byId = new Map();
  (D.places || []).forEach(p => { placeById.set(p.id, p); });
  PLACES = (D.places || []).slice();
  PLACES.forEach(p => {
    if (p.parent && placeById.has(p.parent)) {
      if (!placeChildren.has(p.parent)) placeChildren.set(p.parent, []);
      placeChildren.get(p.parent).push(p);
    } else placeRoots.push(p);
  });
  (D.entities || []).forEach(e => byId.set(e.id, e));
'''

_EPILOGUE = r'''
  return {
    build() { mapModel = buildMap2dModel(); return mapModel; },
    nodes: () => mapModel.nodes,
    regions: () => mapModel.regions,
    policy: atlasStampPolicy,
    masks: atlas2dSurfaceMasks,
    maskCount: atlas2dMaskCount,
    area: atlas2dArea,
    glyph: atlasGlyphOf,
    defaults: () => ATLAS_STAMP_DEFAULT_W,
    autoStamp: n => atlasAutoStamp(n),
    placeTypeWidths: () => ATLAS_PLACE_TYPE_W,
    placeTypePools: () => Object.fromEntries(Object.entries(ATLAS_PLACE_TYPE_STAMPS)
      .map(([k, v]) => [k, v.map(x => x.id)])),
    detail: id => buildDetailModel(id),
    drillable: id => atlasDetailDrillable(placeById.get(id)),
    weight: atlasDetailWeight,
    setSlice: s => { mapSlice = s; },
    setAtlas(patch) { Object.assign(ATLAS, patch); refreshMapData(); },
    setCanvasMode: m => { MAP_LAYOUT.canvasMode = m; },
    free: atlasFreeCanvas,
    extent: () => map2dContentExtent(mapModel),
    outside: () => map2dContentOutside(mapModel),
    layoutOutside: () => map2dLayoutOutside(MAP_LAYOUT),
    regionAt: (x, y) => { const r = map2dRegionAtWorld(x, y); return r ? r.id : null; },
    translateLayout: (rootId, regionId, dx, dy) => {
      map2dTranslateLayout(MAP_LAYOUT, rootId, regionId, dx, dy);
      return MAP_LAYOUT;
    },
    translateModel: (rootId, regionId, dx, dy) => map2dTranslateModel(rootId, regionId, dx, dy),
    blockMove: (rootId, regionId, dx, dy) => map2dApplyBlockMove(rootId, regionId, dx, dy),
    blockBounds: (rootId, regionId) => map2dBlockBounds(MAP_LAYOUT, rootId, regionId),
    blockMetrics: id => map2dBlockMetrics(id),
    blockRegionOf: id => { const r = map2dBlockRegionOf(id); return r ? r.id : null; },
    nodeRegionStatus: id => map2dNodeRegionStatus(id),
    regionOverlap: (a, b) => map2dRegionOverlap(a, b),
    regionContains: (rid, px, py) => {
      const r = (mapModel.regions || []).find(x => x.id === rid);
      return r ? map2dRegionContains(r, px, py) : false;
    },
    regionLevel: id => { const r = (mapModel.regions || []).find(x => x.id === id); return r ? map2dRegionGeoLevel(r) : null; },
    bake: () => bakeResolvedLayout(),
    layout: () => MAP_LAYOUT,
    snapshot: () => mapLayoutSnapshot(),
    applySaved: saved => mapApplySavedLayout(saved),
    compactStageSize: (w, h) => mapCompactStageSize(w, h),
    compactStageHeight: (rectW, vh, full, cw, ch) => mapCompactStageHeight(rectW, vh, full, cw, ch),
    syncCompactStageHeight: stage => mapSyncCompactStageHeight(stage),
    fit: () => { mapFit(); return Object.assign({}, mapView); },
    setLayer: l => { map2dLayer = l; },
    zoomAt: (f, ax, ay) => { zoomMapBy(f, ax, ay); return Object.assign({}, mapView); },
    setView: v => { mapView = Object.assign({}, v); },
    pinchStep: (prev, ax, ay, bx, by) => {
      const next = mapPinchStep(prev, ax, ay, bx, by);
      return { next, view: Object.assign({}, mapView) };
    },
    setFs: on => { mapFsOn = !!on; },
    fitInStage: (w, h) => {
      const prevDoc = globalThis.document;
      globalThis.document = {
        getElementById: id => id === 'mapStage'
          ? { getBoundingClientRect: () => ({ width: w, height: h }) }
          : null,
        querySelectorAll: () => []
      };
      try { mapFit(); return Object.assign({}, mapView); }
      finally {
        if (prevDoc === undefined) delete globalThis.document;
        else globalThis.document = prevDoc;
      }
    }
  };
'''


def run_viewer(data: dict, body: str, cutoff: int = 9999, full: dict | None = None):
    """把 data 交给 viewer 模型，执行 body（里面用 `api` 访问模型），返回它的 JSON 结果。

    body 是函数体，return 的值必须能 JSON 化。full 是截断前的完整档案：正式页面里
    读者进度把 D 裁过、FULL_D 保留全量，局部图靠两者的差判断「未来子地点」。
    """
    if NODE is None:
        raise RuntimeError("没有 node：无法执行 viewer 的地图模型")
    source = ("(function () {" + _PRELUDE
              .replace("__DATA__", json.dumps(data, ensure_ascii=False))
              .replace("__FULL__", json.dumps(full if full is not None else data, ensure_ascii=False))
              .replace("__CUTOFF__", str(cutoff)) + "\n" + _foundation_slice() + "\n\n"
              + _modules() + "\n" + _EPILOGUE + "})()")
    script = ("const api = " + source + ";\n"
              "(function () { " + body + " })();")
    proc = subprocess.run([NODE, "-"], input=script, capture_output=True,
                          text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise AssertionError(f"viewer 模型执行失败：\n{proc.stderr}")
    return json.loads(proc.stdout)


def summary(api) -> str:
    """测试里常用：节点 → {id: mainStamp / mainHidden / landmark}，区域 → [{layer, area}]}。"""
    return r'''
      const m = api.build();
      process.stdout.write(JSON.stringify({
        policy: api.policy(),
        nodes: Object.fromEntries(m.nodes.map(n => [n.id, {
          level: n.level, l3Depth: n.l3Depth, landmark: n.landmark, isContainer: n.isContainer,
          parentL2: n.parentL2, mainStamp: n.mainStamp, mainHidden: n.mainHidden, x: n.x, y: n.y
        }])),
        regions: m.regions.map(r => ({ id: r.id, layer: r.layer, level: r.level,
          derived: !!r.derived, parent: r.parentId || null, cap: r.cap || null,
          area: +Math.abs(api.area(r.polygon || [])).toFixed(1) }))
      }));
    '''


def poly_area(poly) -> float:
    """与 viewer 的 atlas2dArea 同口径的鞋带公式（Python 侧算期望值用）。"""
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return abs(a / 2)
