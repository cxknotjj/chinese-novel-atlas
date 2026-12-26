/* Novel Atlas viewer · 地图数据模型与视图变换
   职责：M1/M2/2D 模型 / 分层 / 缩放 / drawMap 调度 */
  /* ================= 地图视图（M1 拓扑 / M2 证据化示意） ================= */
  // 空间关系可选：缺失或空 list 时 M2 自动回退 M1，不算错误
  let SPATIAL = Array.isArray(D.spatial_relations) ? D.spatial_relations : [];
  // 示意布局可选：data.map_layout（v2 契约），缺失时 2D 回退拓扑
  let MAP_LAYOUT = (D.map_layout && D.map_layout.mode === 'schematic') ? D.map_layout : null;
  // 有 direction/distance 证据的端点集合（徽标判定）
  const evidenceEndpoints = new Set();
  SPATIAL.forEach(r => {
    if (r.kind === 'direction' || r.kind === 'distance') { evidenceEndpoints.add(r.s); evidenceEndpoints.add(r.t); }
  });

  // 懒加载把 spatial 切片注入后，这些值必须跟着换，不能停在首屏的空值。
  function refreshMapData() {
    SPATIAL = Array.isArray(D.spatial_relations) ? D.spatial_relations : [];
    MAP_LAYOUT = (D.map_layout && D.map_layout.mode === 'schematic') ? D.map_layout : null;
    if (MAP_LAYOUT) mapRestoreSavedLayout();
    if (typeof ATLAS !== 'undefined') {
      ATLAS = (MAP_LAYOUT && MAP_LAYOUT.atlas) || {};
      ATLAS_THEME = Object.assign({
        ink: '#3B332A', accent: '#A66A45', seal: '#A93828', paper: '#E8DCC5',
        water: '#6E8E96', route: '#8A7254', muted: '#8D8070'
      }, ATLAS.palette || {});
    }
    evidenceEndpoints.clear();
    mapSubtreeCache.clear();
    mapRootColor.clear();
    SPATIAL.forEach(r => {
      if (r.kind === 'direction' || r.kind === 'distance') {
        evidenceEndpoints.add(r.s); evidenceEndpoints.add(r.t);
      }
    });
    mapModel = null;
  }
  const SPATIAL_KIND_CN = {
    direction: '方位', distance: '距离', contain: '包含', adjacent: '相邻',
    portal: '传送', travel_path: '航线/路径', road: '道路', river: '河流',
    separated_by: '相隔', in_between: '介于'
  };
  const CONF_CN = { high: '高置信', medium: '中置信', low: '低置信' };
  const CONF_COLOR = { high: '#5A7A5E', medium: '#B8925A', low: '#9A9488' };
  const M2_KINDS = new Set(['direction', 'distance', 'contain', 'adjacent']);
  // 方向语义统一为「s 位于 t 的该方位」；向量 [x, y]，x 东正、y 南正
  const DIR_VEC = {
    north_of: [0, -1], south_of: [0, 1], west_of: [-1, 0], east_of: [1, 0],
    northeast_of: [1, -1], northwest_of: [-1, -1],
    southeast_of: [1, 1], southwest_of: [-1, 1]
  };

  // 三个子视图：map2d 示意 2D（默认）/ m2 证据方位（约束求解，原样保留）/ topo 拓扑树
  let mapMode = 'map2d';
  let mapLayer = null;        // m2 / topo 用：null=默认最大根层；'all'=总览
  let map2dLayer = 'all';
  let mapSlice = 'all';
  let mapPoliticalOn = true;
  const POLITICAL_PALETTE = ['#8A6A4A', '#5F7F55', '#5A6A8A', '#8A5A6A', '#6A5A8A'];
  let mapModel = null;
  let mapHoverNode = null, mapHoverEdge = null;
  let mapView = { x: 0, y: 0, k: 1 };
  let mapDragNode = null, mapPanning = false, mapLast = null, mapMoved = false, mapPressNode = null;
  let mapEditMode = false, mapDirty = false, mapEditSelected = null, mapEditRegion = null;
  let mapFsOn = false;
  let mapHoverRegion = null, mapHoverPolitical = null, mapDragRegion = null, mapDragStart = null;
  let mapRestoredLocal = false;
  // 节点挂载素材的整体放大倍数：绘制（60）与碰撞框（本文件 stampWorldSize）必须用同一个值
  const ATLAS_STAMP_SCALE = 1.4;
  // 显式 stamp 没写 w 的默认宽度（画布宽 %）：建筑类 2.25，其他 4.5。
  const ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 2.25, vegetation: 6, stamp: 4.5 };
  const ATLAS_BUILDING_STAMP_IDS = new Set(['geo_l3_market_01', 'geo_l3_town_01', 'geo_l4_grand_hall_01']);
  const ATLAS_BUILDING_STAMP_DEFAULT_W = 2.25;
  function atlasStampDefaultW(asset) {
    if (!asset) return 5;
    if (asset.type === 'architecture') return ATLAS_STAMP_DEFAULT_W.architecture;
    if (asset.type === 'stamp' && ATLAS_BUILDING_STAMP_IDS.has(asset.id)) return ATLAS_BUILDING_STAMP_DEFAULT_W;
    return ATLAS_STAMP_DEFAULT_W[asset.type] || 5;
  }
  // 自由画布：canvasMode === 'free' 时坐标不再夹在 0–W / 0–H 画布内（编排拖出后自动标记）。
  function atlasFreeCanvas() {
    return !!(MAP_LAYOUT && MAP_LAYOUT.canvasMode === 'free');
  }
  // 画布尺寸：canvas = [W, H]（默认 [100,100]）；bounded 范围 0–W / 0–H
  function canvasSizeOf(l) {
    const c = l && l.canvas;
    return Array.isArray(c) && c.length === 2 && c.every(v => typeof v === 'number' && isFinite(v) && v > 0)
      ? { w: c[0], h: c[1] } : { w: 100, h: 100 };
  }
  function atlasCanvasSize() { return canvasSizeOf(MAP_LAYOUT); }

  const mapSubtreeCache = new Map();
  function mapSubtree(rootId) {
    if (!rootId) return new Set();
    if (mapSubtreeCache.has(rootId)) return mapSubtreeCache.get(rootId);
    const out = new Set([rootId]);
    const walk = id => (placeChildren.get(id) || []).forEach(c => { out.add(c.id); walk(c.id); });
    walk(rootId);
    mapSubtreeCache.set(rootId, out);
    return out;
  }

  /* ---------- 编排模式：节点/区块刚性平移（子树联动） ---------- */

  // 地形归属：name 匹配地点（同名或含完整地点名 ≥2 字），沿 places.parent 判是否在拖拽子树内；不读 region。
  function map2dTerrainInBlock(inBlock) {
    let nameIdx = null;
    const nameIndex = () => {
      if (nameIdx) return nameIdx;
      nameIdx = new Map();
      placeById.forEach(p => {
        if (!p || !p.name) return;
        if (!nameIdx.has(p.name)) nameIdx.set(p.name, []);
        nameIdx.get(p.name).push(p.id);
      });
      return nameIdx;
    };
    return f => {
      if (!f) return false;
      const name = typeof f.name === 'string' ? f.name.trim() : '';
      if (!name) return false;
      const idx = nameIndex();
      const exact = idx.get(name);
      if (exact && exact.some(inBlock)) return true;
      let hit = false;
      idx.forEach((ids, pname) => {
        if (hit || pname.length < 2 || !name.includes(pname)) return;
        if (ids.some(inBlock)) hit = true;
      });
      return hit;
    };
  }

  function map2dRegionAtWorld(wx, wy) {
    if (!mapModel || !mapModel.map2d) return null;
    let best = null, bestLv = -1, bestArea = Infinity;
    (mapModel.regions || []).forEach(r => {
      if (!Array.isArray(r.polygon) || r.polygon.length < 3) return;
      if (!atlas2dPolyContains([wx, wy], r.polygon)) return;
      const lv = r.level || 1;
      const area = Math.abs(atlas2dArea(r.polygon));
      if (lv > bestLv || (lv === bestLv && area < bestArea)) {
        best = r; bestLv = lv; bestArea = area;
      }
    });
    return best;
  }

  function map2dBlockBounds(layout, rootId, regionId) {
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    const terrainInBlock = map2dTerrainInBlock(inBlock);
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    };
    (layout.nodes || []).forEach(n => {
      if (inBlock(n.place) || inBlock(n.layer)) add(n.x, n.y);
    });
    const addRegion = r => {
      (r.polygon || []).forEach(p => add(p[0], p[1]));
      if (Array.isArray(r.label_at)) add(r.label_at[0], r.label_at[1]);
    };
    (layout.regions || []).forEach(r => {
      if ((regionId && r.id === regionId) || inBlock(r.layer)) addRegion(r);
    });
    (layout.political_regions || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (layerIn || (ps.length && ps.every(inBlock))) addRegion(pr);
    });
    (layout.routes || []).forEach(rt => {
      if (Array.isArray(rt.curve) && inBlock(rt.s) && inBlock(rt.t)) {
        rt.curve.forEach(p => add(p[0], p[1]));
      }
    });
    const terrain = layout.terrain || {};
    const addPts = pts => (pts || []).forEach(p => { if (Array.isArray(p)) add(p[0], p[1]); });
    (terrain.ridges || []).forEach(f => { if (terrainInBlock(f)) addPts(f.points); });
    (terrain.rivers || []).forEach(f => { if (terrainInBlock(f)) addPts(f.points); });
    (terrain.lakes || []).forEach(f => { if (terrainInBlock(f)) addPts(f.polygon); });
    (terrain.islets || []).forEach(f => { if (terrainInBlock(f)) add(f.x, f.y); });
    ((layout.atlas || {}).stamps || []).forEach(s => {
      if (s && !s.attach && inBlock(s.layer)) add(s.x, s.y);
    });
    return { minX, minY, maxX, maxY };
  }

  /* ---------- 区块指标：大小 / 位置 / 同 level 重叠 ---------- */
  // 与 scripts/novel_atlas/map/overlap.py 同口径：同 level = level 相同，重叠比例 = 交集 / 较小块。
  const MAP_REGION_OVERLAP_MIN = 0.005;
  const MAP_REGION_OVERLAP_GRID = 64;
  function map2dRegionParts(r) {
    if (!r) return [];
    if (Array.isArray(r.parts) && r.parts.length) return r.parts;
    if (Array.isArray(r.polygon) && r.polygon.length >= 3) {
      return [{ polygon: r.polygon, holes: r.holes || [] }];
    }
    return [];
  }
  function map2dRegionBounds(r) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    };
    map2dRegionParts(r).forEach(part => (part.polygon || []).forEach(p => add(p[0], p[1])));
    if (!Number.isFinite(minX)) return null;
    return {
      minX, minY, maxX, maxY,
      width: maxX - minX, height: maxY - minY,
      cx: (minX + maxX) / 2, cy: (minY + maxY) / 2
    };
  }
  function map2dRegionArea(r) {
    let total = 0;
    map2dRegionParts(r).forEach(part => {
      let a = Math.abs(atlas2dArea(part.polygon || []));
      (part.holes || []).forEach(h => { a -= Math.abs(atlas2dArea(h)); });
      total += Math.max(0, a);
    });
    return total;
  }
  function map2dRegionContains(r, x, y) {
    const pt = [x, y];
    return map2dRegionParts(r).some(part =>
      atlas2dPolyContains(pt, part.polygon || [])
      && !(part.holes || []).some(h => atlas2dPolyContains(pt, h)));
  }
  function map2dRegionOverlap(a, b) {
    const ba = map2dRegionBounds(a), bb = map2dRegionBounds(b);
    if (!ba || !bb) return { area: 0, ratio: 0 };
    const x0 = Math.max(ba.minX, bb.minX), x1 = Math.min(ba.maxX, bb.maxX);
    const y0 = Math.max(ba.minY, bb.minY), y1 = Math.min(ba.maxY, bb.maxY);
    if (x1 <= x0 || y1 <= y0) return { area: 0, ratio: 0 };
    const denom = Math.min(map2dRegionArea(a), map2dRegionArea(b));
    if (!(denom > 0)) return { area: 0, ratio: 0 };
    const N = MAP_REGION_OVERLAP_GRID;
    let hit = 0;
    for (let j = 0; j < N; j++) {
      const y = y0 + (j + 0.5) * (y1 - y0) / N;
      for (let i = 0; i < N; i++) {
        const x = x0 + (i + 0.5) * (x1 - x0) / N;
        if (map2dRegionContains(a, x, y) && map2dRegionContains(b, x, y)) hit++;
      }
    }
    // 采样在边界会有误差，交集面积不超过较小块本身
    const area = Math.min((x1 - x0) * (y1 - y0) * hit / (N * N), denom);
    return { area, ratio: area / denom };
  }
  /* ---------- 固定有机底形 + 运行时局部鼓包 ----------
     节点在底形外时只在该方向做平顶余弦窗 lobe，其余顶点不变；回到底形内恢复。与 derived.py 同口径。 */
  const ATLAS_LOCAL_BULGE_MARGIN = 0.9;
  const ATLAS_LOCAL_BULGE_HALF_WIDTH = 0.32;
  const ATLAS_LOCAL_BULGE_PLATEAU = 0.06;
  const ATLAS_LOCAL_BULGE_GRID = 720;
  const ATLAS_LOCAL_BULGE_STEP = Math.PI * 2 / 360;
  const ATLAS_LOCAL_BULGE_TAU = Math.PI * 2;
  function atlasRound2(v) { return Math.floor(v * 100 + 0.5) / 100; }
  function atlasClonePoly(poly) {
    return Array.isArray(poly) ? poly.map(p => [p[0], p[1]]) : [];
  }
  function atlasClonePart(part) {
    const out = Object.assign({}, part, { polygon: atlasClonePoly(part && part.polygon) });
    if (part && Array.isArray(part.holes)) out.holes = part.holes.map(atlasClonePoly);
    return out;
  }
  function atlasPolyCentroid(poly) {
    let area = 0, cx = 0, cy = 0;
    const n = poly.length;
    for (let i = 0; i < n; i++) {
      const x1 = poly[i][0], y1 = poly[i][1];
      const x2 = poly[(i + 1) % n][0], y2 = poly[(i + 1) % n][1];
      const cr = x1 * y2 - x2 * y1;
      area += cr; cx += (x1 + x2) * cr; cy += (y1 + y2) * cr;
    }
    if (Math.abs(area) < 1e-9) {
      let sx = 0, sy = 0;
      poly.forEach(p => { sx += p[0]; sy += p[1]; });
      return [sx / n, sy / n];
    }
    return [cx / (3 * area), cy / (3 * area)];
  }
  function atlasRayPolyRadius(poly, cx, cy, dx, dy) {
    let best = Infinity;
    const n = poly.length;
    for (let i = 0; i < n; i++) {
      const ax = poly[i][0], ay = poly[i][1];
      const bx = poly[(i + 1) % n][0], by = poly[(i + 1) % n][1];
      const ex = bx - ax, ey = by - ay;
      const den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-12) continue;
      const qx = ax - cx, qy = ay - cy;
      const t = (qx * ey - qy * ex) / den;
      const u = (qx * dy - qy * dx) / den;
      if (t > 1e-9 && u >= -1e-9 && u <= 1 + 1e-9 && t < best) best = t;
    }
    return Number.isFinite(best) ? best : 0;
  }
  function atlasRegionBaseContains(basePoly, baseParts, pt) {
    const parts = (Array.isArray(baseParts) && baseParts.length)
      ? baseParts : [{ polygon: basePoly, holes: [] }];
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) continue;
      if (!atlas2dPolyContains(pt, poly)) continue;
      const holes = Array.isArray(part.holes) ? part.holes : [];
      if (holes.some(h => Array.isArray(h) && h.length >= 3 && atlas2dPolyContains(pt, h))) continue;
      return true;
    }
    return false;
  }
  function atlasLocalBulgeGeometry(basePoly, baseParts, nodePts) {
    if (!Array.isArray(basePoly) || basePoly.length < 3) return null;
    const c = atlasPolyCentroid(basePoly);
    const cx = c[0], cy = c[1];
    let area = 0;
    for (let i = 0; i < basePoly.length; i++) {
      const a = basePoly[i], b = basePoly[(i + 1) % basePoly.length];
      area += a[0] * b[1] - b[0] * a[1];
    }
    const reversed = area < 0;
    const ring = (reversed ? basePoly.slice().reverse() : basePoly).map(p => [p[0], p[1]]);
    const n = ring.length;
    const rayR = th => atlasRayPolyRadius(ring, cx, cy, Math.cos(th), Math.sin(th));
    const lobes = [];
    (nodePts || []).forEach(pt => {
      const dx = pt[0] - cx, dy = pt[1] - cy;
      const r = Math.hypot(dx, dy);
      if (r < 1e-9) return;
      const th = ((Math.atan2(dy, dx) % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
      // 只在节点确实落在底形（含离岸小岛）之外时鼓包：拖动中仍在底形内则边界保持不变
      if (!atlasRegionBaseContains(basePoly, baseParts, [pt[0], pt[1]])) {
        lobes.push([th, r + ATLAS_LOCAL_BULGE_MARGIN]);
      }
    });
    if (!lobes.length) return null;
    const angDiff = (a, b) => {
      const d = Math.abs(a - b) % ATLAS_LOCAL_BULGE_TAU;
      return d > Math.PI ? ATLAS_LOCAL_BULGE_TAU - d : d;
    };
    const win = d => {
      if (d <= ATLAS_LOCAL_BULGE_PLATEAU) return 1;
      if (d >= ATLAS_LOCAL_BULGE_HALF_WIDTH) return 0;
      return 0.5 * (1 + Math.cos(Math.PI * (d - ATLAS_LOCAL_BULGE_PLATEAU)
        / (ATLAS_LOCAL_BULGE_HALF_WIDTH - ATLAS_LOCAL_BULGE_PLATEAU)));
    };
    const lobeR = th => {
      let best = 0;
      for (let i = 0; i < lobes.length; i++) {
        const v = lobes[i][1] * win(angDiff(th, lobes[i][0]));
        if (v > best) best = v;
      }
      return best;
    };
    const fAt = th => lobeR(th) - rayR(th);
    const M = ATLAS_LOCAL_BULGE_GRID;
    const step = ATLAS_LOCAL_BULGE_TAU / M;
    const fs = new Array(M);
    let any = false;
    for (let k = 0; k < M; k++) {
      fs[k] = fAt(k * step);
      if (fs[k] > 0) any = true;
    }
    if (!any) return null;
    const intervals = [];
    let k0 = -1;
    for (let k = 0; k < M; k++) if (fs[k] <= 0) { k0 = k; break; }
    if (k0 === -1) {
      intervals.push([0, ATLAS_LOCAL_BULGE_TAU]);
    } else {
      let t = 0;
      while (t < M) {
        if (fs[(k0 + t) % M] <= 0) { t++; continue; }
        const start = t;
        while (t < M && fs[(k0 + t) % M] > 0) t++;
        let a0 = (k0 + start - 1) * step, a1 = (k0 + start) * step;
        let lo = 0, hi = 1;
        for (let it = 0; it < 30; it++) {
          const mid = (lo + hi) / 2;
          if (fAt(a0 + (a1 - a0) * mid) > 0) hi = mid; else lo = mid;
        }
        const left = a0 + (a1 - a0) * hi;
        let b0 = (k0 + t - 1) * step, b1 = (k0 + t) * step;
        lo = 0; hi = 1;
        for (let it = 0; it < 30; it++) {
          const mid = (lo + hi) / 2;
          if (fAt(b0 + (b1 - b0) * mid) > 0) lo = mid; else hi = mid;
        }
        const right = b0 + (b1 - b0) * lo;
        intervals.push([left, right]);
      }
    }
    const samples = [];
    intervals.forEach(([a, b]) => {
      const span = b - a;
      const cnt = Math.max(2, Math.ceil(span / ATLAS_LOCAL_BULGE_STEP));
      for (let i = 0; i <= cnt; i++) {
        const th = a + span * i / cnt;
        const R = Math.max(rayR(th), lobeR(th));
        samples.push({
          th: ((th % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU,
          pt: [atlasRound2(cx + Math.cos(th) * R), atlasRound2(cy + Math.sin(th) * R)]
        });
      }
    });
    const verts = [];
    for (let i = 0; i < n; i++) {
      const x = ring[i][0], y = ring[i][1];
      const dx = x - cx, dy = y - cy;
      const r = Math.hypot(dx, dy);
      const th = ((Math.atan2(dy, dx) % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
      const lr = r > 1e-9 ? lobeR(th) : 0;
      let vx = x, vy = y;
      if (lr > r + 1e-9) {
        vx = atlasRound2(cx + Math.cos(th) * lr);
        vy = atlasRound2(cy + Math.sin(th) * lr);
      }
      verts.push({ th, pt: [vx, vy] });
    }
    const buckets = Array.from({ length: n }, () => []);
    samples.forEach(s => {
      let bestEdge = -1, bestDelta = Infinity, bestT = 0;
      for (let i = 0; i < n; i++) {
        const th0 = verts[i].th, th1 = verts[(i + 1) % n].th;
        let delta = (th1 - th0 + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
        if (delta < 1e-9) delta = ATLAS_LOCAL_BULGE_TAU;
        if (delta > Math.PI) continue;
        const tt = (s.th - th0 + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
        if (tt <= delta + 1e-9 && delta < bestDelta) {
          bestDelta = delta; bestEdge = i; bestT = tt;
        }
      }
      if (bestEdge < 0) {
        let bd = Infinity;
        for (let i = 0; i < n; i++) {
          const d = Math.abs((s.th - verts[i].th + Math.PI) % ATLAS_LOCAL_BULGE_TAU - Math.PI);
          if (d < bd) { bd = d; bestEdge = i; bestT = 0; }
        }
      }
      buckets[bestEdge].push({ t: bestT, pt: s.pt });
    });
    const out = [];
    for (let i = 0; i < n; i++) {
      out.push(verts[i].pt);
      buckets[i].sort((a, b) => a.t - b.t).forEach(s => out.push(s.pt));
    }
    if (reversed) out.reverse();
    let partsOut = null;
    if (Array.isArray(baseParts) && baseParts.length) {
      partsOut = baseParts.map((part, idx) => {
        const np = Object.assign({}, part);
        if (idx === 0) np.polygon = out.map(p => [p[0], p[1]]);
        else if (Array.isArray(part.polygon)) np.polygon = atlasClonePoly(part.polygon);
        if (Array.isArray(part.holes)) np.holes = part.holes.map(atlasClonePoly);
        return np;
      });
    }
    return { polygon: out, parts: partsOut };
  }
  function atlasRegionBaseGeometry(r) {
    const hasParts = Array.isArray(r.parts) && r.parts.length > 0;
    const rawPoly = (Array.isArray(r.polygon) && r.polygon.length >= 3)
      ? r.polygon : (hasParts && r.parts[0] ? r.parts[0].polygon : r.polygon);
    const poly = hasParts
      ? atlasClonePoly(rawPoly)
      : atlasClonePoly(atlasRoundPolygon(rawPoly || [], ATLAS_REGION_ROUND_RADIUS));
    let parts = null;
    if (hasParts) {
      parts = r.parts.map(atlasClonePart);
      parts[0].polygon = atlasClonePoly(poly);
    }
    return { polygon: poly, parts };
  }
  function map2dRegionNodePoints(r, nodes) {
    const own = map2dRegionPlace(r);
    if (!own) return [];
    const sub = mapSubtree(own.id);
    const pts = [];
    (nodes || []).forEach(n => { if (sub.has(n.id)) pts.push([n.x, n.y]); });
    return pts;
  }
  function atlasRegionWithLocalBulges(r, nodes) {
    const base = r._base;
    if (!base || !Array.isArray(base.polygon) || base.polygon.length < 3) return r;
    const out = atlasLocalBulgeGeometry(base.polygon, base.parts, map2dRegionNodePoints(r, nodes));
    const reg = Object.assign({}, r);
    if (!out) {
      reg.polygon = atlasClonePoly(base.polygon);
      if (base.parts) reg.parts = base.parts.map(atlasClonePart);
      else delete reg.parts;
      return reg;
    }
    reg.polygon = out.polygon;
    if (out.parts) reg.parts = out.parts;
    else if (base.parts) reg.parts = base.parts.map(atlasClonePart);
    return reg;
  }
  /* ---------- 势力面：固定底形 + 下属位置局部鼓包（与地理区块同机制） ---------- */
  function politicalMemberIds(pr) {
    const out = new Set();
    const places = (pr && Array.isArray(pr.places)) ? pr.places : [];
    places.forEach(pid => {
      mapSubtree(pid).forEach(id => out.add(id));
    });
    return out;
  }
  // 下属区块：解析地点或 layer 落在成员子树内（行政祖先区块不算下属，不整块并入）
  function politicalIsMemberRegion(r, memberIds) {
    if (!r || !memberIds) return false;
    const own = map2dRegionPlace(r);
    return !!((own && memberIds.has(own.id)) || (r.layer && memberIds.has(r.layer)));
  }
  function politicalTargetPoints(memberIds, nodes, regions) {
    const pts = [], seen = new Set();
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      const key = x + ',' + y;
      if (seen.has(key)) return;
      seen.add(key);
      pts.push([x, y]);
    };
    // 主图隐藏的嵌套 L3/L4 成员不撑势力面轮廓（与落盘底形取点同口径）
    (nodes || []).forEach(n => { if (memberIds.has(n.id) && !n.mainHidden) add(n.x, n.y); });
    (regions || []).forEach(r => {
      if (!politicalIsMemberRegion(r, memberIds)) return;
      map2dRegionParts(r).forEach(part => {
        (part.polygon || []).forEach(p => { if (Array.isArray(p)) add(p[0], p[1]); });
      });
    });
    return pts;
  }
  function politicalEffectivePolygon(basePoly, memberIds, nodes, regions) {
    if (!Array.isArray(basePoly) || basePoly.length < 3) return atlasClonePoly(basePoly);
    const out = atlasLocalBulgeGeometry(basePoly, null, politicalTargetPoints(memberIds, nodes, regions));
    return out && Array.isArray(out.polygon) ? out.polygon : atlasClonePoly(basePoly);
  }
  function mapRefreshPoliticalRegions(moved, regionId) {
    if (!mapModel || !mapModel.map2d) return;
    (mapModel.political || []).forEach(pr => {
      if (!pr._base || !Array.isArray(pr._base.polygon) || pr._base.polygon.length < 3) return;
      const memberIds = politicalMemberIds(pr);
      let affected = false;
      memberIds.forEach(id => { if (moved.has(id)) affected = true; });
      if (!affected && regionId) {
        const r = (mapModel.regions || []).find(x => x.id === regionId);
        affected = politicalIsMemberRegion(r, memberIds);
      }
      if (!affected) return;
      pr.polygon = politicalEffectivePolygon(pr._base.polygon, memberIds, mapModel.nodes, mapModel.regions);
      pr.label_at = Array.isArray(pr._base.label_at) ? pr._base.label_at.slice()
        : politicalLabelAnchor(pr.polygon, pr.name, mapModel.regions, mapModel.nodes);
    });
  }
  function mapRefreshLocalRegions(rootId, regionId) {
    if (!mapModel || !mapModel.map2d) return;
    const moved = mapSubtree(rootId);
    const movedNodeIds = new Set();
    (mapModel.nodes || []).forEach(n => {
      if (moved.has(n.id) || (n.layer && moved.has(n.layer))) movedNodeIds.add(n.id);
    });
    (mapModel.regions || []).forEach(r => {
      if (!r._base || r.derived) return;
      const own = map2dRegionPlace(r);
      let affected = !!(regionId && r.id === regionId) || !!(r.layer && moved.has(r.layer));
      if (!affected && own) {
        const sub = mapSubtree(own.id);
        movedNodeIds.forEach(nid => { if (sub.has(nid)) affected = true; });
      }
      if (!affected) return;
      const out = atlasLocalBulgeGeometry(r._base.polygon, r._base.parts,
        map2dRegionNodePoints(r, mapModel.nodes));
      if (!out) {
        r.polygon = atlasClonePoly(r._base.polygon);
        if (r._base.parts) r.parts = r._base.parts.map(atlasClonePart);
      } else {
        r.polygon = out.polygon;
        if (out.parts) r.parts = out.parts;
        else if (r._base.parts) r.parts = r._base.parts.map(atlasClonePart);
      }
    });
    mapRefreshPoliticalRegions(moved, regionId);
  }
  function map2dApplyBlockMove(rootId, regionId, dx, dy) {
    map2dTranslateLayout(MAP_LAYOUT, rootId, regionId, dx, dy);
    map2dTranslateModel(rootId, regionId, dx, dy);
    mapRefreshLocalRegions(rootId, regionId);
  }
  // 区域对应地点：名=层根名用层根，否则可指向层内子地点（如 layer: p_nanjiang、name: 青茅山）。
  function map2dRegionPlace(r) {
    if (!r || !r.layer) return null;
    const layerP = placeById.get(r.layer);
    if (!layerP) return null;
    if (!r.name || r.name === layerP.name) return layerP;
    const cands = PLACES.filter(p => p && p.name === r.name
      && (p.id === layerP.id || atlas2dAncestorChain(p.id).some(a => a.id === layerP.id)));
    if (!cands.length) return layerP;
    cands.sort((a, b) => (placeLevel(b) - placeLevel(a))
      || (atlas2dAncestorChain(b.id).length - atlas2dAncestorChain(a.id).length));
    return cands[0];
  }
  function map2dRegionGeoLevel(r) {
    const p = map2dRegionPlace(r);
    return p ? placeLevel(p) : ((r && r.level) || 1);
  }
  function map2dRegionPlacesRelated(a, b) {
    if (!a || !b) return false;
    if (a.id === b.id) return true;
    const chainA = atlas2dAncestorChain(a.id).map(x => x.id);
    const chainB = atlas2dAncestorChain(b.id).map(x => x.id);
    return chainA.includes(b.id) || chainB.includes(a.id);
  }
  function map2dBlockRegionOf(placeId) {
    if (!placeId || !mapModel || !mapModel.map2d) return null;
    const list = mapModel.regions || [];
    const chain = atlas2dAncestorChain(placeId);
    let best = null, bestLv = -1;
    list.forEach(r => {
      const p = map2dRegionPlace(r);
      const hit = r.layer === placeId || (p && chain.some(a => a.id === p.id));
      if (!hit) return;
      const lv = map2dRegionGeoLevel(r);
      if (lv > bestLv) { best = r; bestLv = lv; }
    });
    return best;
  }
  // 区块归属地点的同父其他分支节点：地点链含父地点但不在归属子树内。
  function map2dRegionForbiddenNodes(region, nodes) {
    const own = map2dRegionPlace(region);
    if (!own) return [];
    const ownSub = mapSubtree(own.id);
    const parentId = own.parent && placeById.has(own.parent) ? own.parent : null;
    const out = [];
    (nodes || []).forEach(n => {
      if (!n || ownSub.has(n.id)) return;
      if (!parentId) { out.push(n); return; }
      if (n.id === parentId) return;
      if (atlas2dAncestorChain(n.id).some(p => p.id === parentId)) out.push(n);
    });
    return out;
  }
  // 素材框避让把节点限制在所属手写区块内：沿旧→新线段二分找仍在多边形内的最远点。
  function map2dClampPointToPoly(poly, oldX, oldY, newX, newY) {
    if (!Array.isArray(poly) || poly.length < 3) return [newX, newY];
    if (atlas2dPolyContains([newX, newY], poly)) return [newX, newY];
    let lo = 0, hi = 1;
    for (let i = 0; i < 24; i++) {
      const mid = (lo + hi) / 2;
      const x = oldX + (newX - oldX) * mid;
      const y = oldY + (newY - oldY) * mid;
      if (atlas2dPolyContains([x, y], poly)) lo = mid; else hi = mid;
    }
    return [oldX + (newX - oldX) * lo, oldY + (newY - oldY) * lo];
  }
  function map2dNodeRegionStatus(placeId) {
    if (!placeId || !mapModel || !mapModel.map2d) return null;
    const n = (mapModel.nodes || []).find(x => x.id === placeId);
    if (!n) return null;
    const r = map2dBlockRegionOf(placeId);
    if (!r) return null;
    return {
      regionId: r.id, regionName: r.name || r.id,
      level: map2dRegionGeoLevel(r), derived: !!r.derived,
      inside: map2dRegionContains(r, n.x, n.y), x: n.x, y: n.y
    };
  }
  function map2dBlockMetrics(regionId) {
    const list = (mapModel && mapModel.regions) || [];
    const region = list.find(r => r.id === regionId);
    if (!region) return null;
    const bounds = map2dRegionBounds(region);
    const area = map2dRegionArea(region);
    const level = map2dRegionGeoLevel(region);
    const myPlace = map2dRegionPlace(region);
    const overlaps = [];
    list.forEach(other => {
      if (other === region || map2dRegionGeoLevel(other) !== level) return;
      if (map2dRegionPlacesRelated(myPlace, map2dRegionPlace(other))) return;
      const res = map2dRegionOverlap(region, other);
      if (res.ratio >= MAP_REGION_OVERLAP_MIN) {
        overlaps.push({
          id: other.id, name: other.name || other.id,
          level: map2dRegionGeoLevel(other), area: res.area, ratio: res.ratio
        });
      }
    });
    overlaps.sort((a, b) => b.ratio - a.ratio);
    const nodeOverlaps = map2dRegionForbiddenNodes(region, (mapModel && mapModel.nodes) || [])
      .filter(n => map2dRegionContains(region, n.x, n.y))
      .map(n => ({ id: n.id, name: n.name || n.id, x: n.x, y: n.y }));
    return {
      id: region.id, name: region.name || region.id, level,
      derived: !!region.derived, bounds, area, overlaps, nodeOverlaps
    };
  }

  function map2dTranslateLayout(layout, rootId, regionId, dx, dy) {
    if (!layout || (!dx && !dy)) return;
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    const terrainInBlock = map2dTerrainInBlock(inBlock);
    (layout.nodes || []).forEach(n => {
      if (inBlock(n.place) || inBlock(n.layer)) { n.x += dx; n.y += dy; }
    });
    (layout.regions || []).forEach(r => {
      const own = regionId && r.id === regionId;
      if (!own && !inBlock(r.layer)) return;
      if (Array.isArray(r.polygon)) r.polygon = r.polygon.map(p => [p[0] + dx, p[1] + dy]);
      (r.parts || []).forEach(part => {
        if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
        (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
      });
      if (Array.isArray(r.label_at)) r.label_at = [r.label_at[0] + dx, r.label_at[1] + dy];
    });
    (layout.routes || []).forEach(rt => {
      if (!Array.isArray(rt.curve)) return;
      if (!(inBlock(rt.s) && inBlock(rt.t))) return;
      rt.curve = rt.curve.map(p => [p[0] + dx, p[1] + dy]);
    });
    (layout.political_regions || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (!(layerIn || (ps.length && ps.every(inBlock)))) return;
      if (Array.isArray(pr.polygon)) pr.polygon = pr.polygon.map(p => [p[0] + dx, p[1] + dy]);
      if (Array.isArray(pr.label_at)) pr.label_at = [pr.label_at[0] + dx, pr.label_at[1] + dy];
    });
    const terrain = layout.terrain || {};
    const movePts = pts => pts.map(p => (Array.isArray(p) ? [p[0] + dx, p[1] + dy] : p));
    const moveTerrain = (list, key) => (list || []).forEach(f => {
      if (!terrainInBlock(f) || !Array.isArray(f[key])) return;
      f[key] = movePts(f[key]);
    });
    moveTerrain(terrain.ridges, 'points');
    moveTerrain(terrain.rivers, 'points');
    moveTerrain(terrain.lakes, 'polygon');
    (terrain.islets || []).forEach(f => {
      if (terrainInBlock(f) && Number.isFinite(f.x) && Number.isFinite(f.y)) {
        f.x += dx; f.y += dy;
      }
    });
    ((layout.atlas || {}).stamps || []).forEach(s => {
      if (s && !s.attach && inBlock(s.layer) && Number.isFinite(s.x) && Number.isFinite(s.y)) {
        s.x += dx; s.y += dy;
      }
    });
  }

  function map2dTranslateModel(rootId, regionId, dx, dy) {
    if (!mapModel || !mapModel.map2d || (!dx && !dy)) return;
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    (mapModel.nodes || []).forEach(n => {
      if (inBlock(n.id) || inBlock(n.layer)) { n.x += dx; n.y += dy; }
    });
    (mapModel.regions || []).forEach(r => {
      const own = regionId && r.id === regionId;
      if (!own && !inBlock(r.layer)) return;
      if (Array.isArray(r.polygon)) r.polygon = r.polygon.map(p => [p[0] + dx, p[1] + dy]);
      (r.parts || []).forEach(part => {
        if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
        (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
      });
      if (r._base) {
        if (Array.isArray(r._base.polygon)) {
          r._base.polygon = r._base.polygon.map(p => [p[0] + dx, p[1] + dy]);
        }
        (r._base.parts || []).forEach(part => {
          if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
          (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
        });
      }
      if (Array.isArray(r.label_at)) r.label_at = [r.label_at[0] + dx, r.label_at[1] + dy];
    });
    (mapModel.political || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (!(layerIn || (ps.length && ps.every(inBlock)))) return;
      if (Array.isArray(pr.polygon)) pr.polygon = pr.polygon.map(p => [p[0] + dx, p[1] + dy]);
      if (Array.isArray(pr.label_at)) pr.label_at = [pr.label_at[0] + dx, pr.label_at[1] + dy];
      if (pr._base) {
        if (Array.isArray(pr._base.polygon)) pr._base.polygon = pr._base.polygon.map(p => [p[0] + dx, p[1] + dy]);
        if (Array.isArray(pr._base.label_at)) pr._base.label_at = [pr._base.label_at[0] + dx, pr._base.label_at[1] + dy];
      }
    });
  }

  function bakeResolvedLayout() {
    if (!MAP_LAYOUT || !mapModel || !mapModel.map2d) return false;
    const raw = new Map((MAP_LAYOUT.nodes || []).map(n => [n.place, n]));
    let changed = false;
    (mapModel.nodes || []).forEach(n => {
      const src = raw.get(n.id);
      if (src && (src.x !== n.x || src.y !== n.y)) {
        src.x = n.x; src.y = n.y; changed = true;
      }
    });
    return changed;
  }

  /* ---------- 编排本地保存（刷新后恢复；写回书目录仍走导出 + apply-layout） ---------- */

  function mapStorageKey() {
    const meta = (D && D.meta) || {};
    return `novel-atlas:map-layout:${meta.title || ''}:${meta.analyzed_at || ''}`;
  }

  function mapLayoutSnapshot() {
    const ml = MAP_LAYOUT || {};
    return JSON.parse(JSON.stringify({
      mode: ml.mode || 'schematic',
      canvas: ml.canvas || [100, 100],
      note: ml.note || '',
      canvasMode: ml.canvasMode || 'bounded',
      nodes: ml.nodes || [],
      regions: ml.regions || [],
      routes: ml.routes || [],
      terrain: ml.terrain || {},
      atlas: ml.atlas || {},
      political_regions: ml.political_regions || [],
      time_slices: ml.time_slices || []
    }));
  }

  function mapApplySavedLayout(saved) {
    if (!MAP_LAYOUT || !saved || typeof saved !== 'object') return false;
    let applied = false;
    if (typeof saved.canvasMode === 'string') {
      MAP_LAYOUT.canvasMode = saved.canvasMode; applied = true;
    }
    if (Array.isArray(saved.nodes)) {
      const byPlace = new Map(saved.nodes.filter(n => n && n.place).map(n => [n.place, n]));
      (MAP_LAYOUT.nodes || []).forEach(n => {
        const s = byPlace.get(n.place);
        if (!s) return;
        Object.keys(s).forEach(k => { n[k] = s[k]; });
        applied = true;
      });
    }
    if (Array.isArray(saved.regions)) {
      MAP_LAYOUT.regions = JSON.parse(JSON.stringify(saved.regions)); applied = true;
    }
    if (Array.isArray(saved.routes)) {
      MAP_LAYOUT.routes = JSON.parse(JSON.stringify(saved.routes)); applied = true;
    }
    if (Array.isArray(saved.political_regions)) {
      MAP_LAYOUT.political_regions = JSON.parse(JSON.stringify(saved.political_regions)); applied = true;
    }
    if (saved.terrain && typeof saved.terrain === 'object') {
      MAP_LAYOUT.terrain = JSON.parse(JSON.stringify(saved.terrain)); applied = true;
    }
    if (saved.atlas && typeof saved.atlas === 'object') {
      MAP_LAYOUT.atlas = JSON.parse(JSON.stringify(saved.atlas)); applied = true;
    }
    if (Array.isArray(saved.time_slices)) {
      MAP_LAYOUT.time_slices = JSON.parse(JSON.stringify(saved.time_slices)); applied = true;
    }
    return applied;
  }

  function mapRestoreSavedLayout() {
    mapRestoredLocal = false;
    if (!MAP_LAYOUT) return false;
    try {
      const raw = localStorage.getItem(mapStorageKey());
      if (!raw) return false;
      mapRestoredLocal = mapApplySavedLayout(JSON.parse(raw));
      return mapRestoredLocal;
    } catch (err) {
      return false;
    }
  }

  function mapHasSavedLayout() {
    try { return !!localStorage.getItem(mapStorageKey()); } catch (err) { return false; }
  }

  function mapSaveLocalLayout() {
    if (!MAP_LAYOUT) return false;
    try {
      localStorage.setItem(mapStorageKey(), JSON.stringify(mapLayoutSnapshot()));
      return true;
    } catch (err) {
      return false;
    }
  }

  function mapClearLocalLayout() {
    try { localStorage.removeItem(mapStorageKey()); } catch (err) { /* 忽略 */ }
  }
  function mapLayerList() {
    // 只收显式标出的地图层；后端 layers 里的邻国节点根不塞进层下拉。
    const declared = ((D._mapLevels || {}).layers || [])
      .map(l => placeById.get(l.id)).filter(p => p && p.map_layer);
    let roots = declared;
    if (!roots.length) {
      roots = PLACES.filter(p => p.map_layer);
    }
    if (!roots.length) roots = placeRoots.filter(p => !p.virtual);
    roots = roots.map(p => ({ id: p.id, name: p.name, count: mapSubtree(p.id).size }));
    roots.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh'));
    return [{ id: 'all', name: '全部', count: placeRealCount() }, ...roots];
  }
  function mapRootOf(id) {
    let cur = placeById.get(id), seen = new Set();
    while (cur && cur.parent && placeById.has(cur.parent) && !seen.has(cur.id)) {
      if (cur.map_layer || placeLevel(cur) === 1) break;
      seen.add(cur.id); cur = placeById.get(cur.parent);
    }
    return cur ? cur.id : id;
  }
  const mapRootColor = new Map();
  function mapColorOf(rootId) {
    if (!mapRootColor.has(rootId)) mapRootColor.set(rootId, PALETTE[mapRootColor.size % PALETTE.length]);
    return mapRootColor.get(rootId);
  }
  function resolvedMapLayer() {
    if (mapLayer) return mapLayer;
    const list = mapLayerList();
    return list[1] ? list[1].id : 'all';
  }
  function mapLayerNodeIds() {
    const l = resolvedMapLayer();
    if (l === 'all') return new Set(PLACES.map(p => p.id));
    return mapSubtree(l);
  }
  function mapRelsFor(ids) {
    const m2 = [], aux = [];
    SPATIAL.forEach(r => {
      if (!placeById.has(r.s) || !placeById.has(r.t) || r.s === r.t) return;
      if (!ids.has(r.s) && !ids.has(r.t)) return;
      if (M2_KINDS.has(r.kind)) m2.push(r); else aux.push(r);
    });
    return { m2, aux };
  }

  function mapTimeSlices() {
    const list = (MAP_LAYOUT && Array.isArray(MAP_LAYOUT.time_slices)) ? MAP_LAYOUT.time_slices : [];
    return list.filter(s => {
      const ch = Number(s.ch || s.first_ch || s.start_ch || 0);
      return ch > 0 && ch <= cutoff;
    });
  }
  function activeMapSlice() {
    if (mapSlice === 'all') return null;
    return mapTimeSlices().find(s => String(s.ch) === String(mapSlice)) || null;
  }
  function map2dRegionOf(placeId) {
    return (MAP_LAYOUT.regions || []).find(r =>
      r.layer && (r.layer === mapRootOf(placeId) || mapSubtree(r.layer).has(placeId)));
  }

  /* ---------- 示意 2D：读 map_layout 的近似布局 ---------- */
  function map2dRegionLayerOf(placeId) {
    const root = mapRootOf(placeId);
    const reg = (MAP_LAYOUT.regions || []).find(r => r.layer && (r.layer === root || mapSubtree(r.layer).has(placeId)));
    return reg ? reg.layer : null;
  }
  /* ---------- 示意 2D：按 places.parent 推导 L1/L2 容器面 ---------- */
  // 容器面只表达「谁包着谁」，不做真实地理；L1 由子级包络生成，L2 收紧进父级。
  function atlas2dAncestorChain(id) {
    const out = [];
    let cur = placeById.get(id);
    const seen = new Set();
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id);
      out.push(cur);
      cur = cur.parent && placeById.has(cur.parent) ? placeById.get(cur.parent) : null;
    }
    return out;
  }
  function atlas2dPolyContains(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt[1]) !== (yj > pt[1])) && (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  }
  function atlas2dHull(points) {
    const pts = points.map(p => [p[0], p[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (pts.length < 3) return pts;
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [];
    pts.forEach(p => {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop();
      lower.push(p);
    });
    const upper = [];
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop();
      upper.push(p);
    }
    lower.pop(); upper.pop();
    return lower.concat(upper);
  }
  function atlas2dCircle(c, r, n = 14) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = Math.PI * 2 * i / n;
      out.push([c[0] + Math.cos(a) * r, c[1] + Math.sin(a) * r]);
    }
    return out;
  }
  function atlas2dBufferedHull(points, margin) {
    const hull = atlas2dHull(points);
    if (!hull.length) return [];
    if (hull.length === 1) return atlas2dCircle(hull[0], Math.max(1.2, margin));
    if (hull.length === 2) {
      const [a, b] = hull;
      const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
      const r = Math.max(0.9, margin);
      const out = [];
      for (let i = 0; i <= 6; i++) {
        const t = ang - Math.PI / 2 + Math.PI * i / 6;
        out.push([b[0] + Math.cos(t) * r, b[1] + Math.sin(t) * r]);
      }
      for (let i = 0; i <= 6; i++) {
        const t = ang + Math.PI / 2 + Math.PI * i / 6;
        out.push([a[0] + Math.cos(t) * r, a[1] + Math.sin(t) * r]);
      }
      return out;
    }
    // 沿质心方向外扩固定世界距离；不按包围盒等比放大，免得小容器的面比建筑大出几圈。
    let cx = 0, cy = 0;
    hull.forEach(p => { cx += p[0]; cy += p[1]; });
    cx /= hull.length; cy /= hull.length;
    return hull.map(p => {
      const dx = p[0] - cx, dy = p[1] - cy;
      const d = Math.hypot(dx, dy) || 1;
      const t = (d + margin) / d;
      return [cx + dx * t, cy + dy * t];
    });
  }
  const ATLAS_REGION_ROUND_RADIUS = 2.2;
  // 区域边界圆角：只圆凸顶点，曲线过原顶点并向外微凸（包含原多边形）；圆角后是渲染/重叠/包含共用几何。
  function atlasRoundPolygon(poly, radius = ATLAS_REGION_ROUND_RADIUS) {
    if (!Array.isArray(poly) || poly.length < 3) return Array.isArray(poly) ? poly.map(p => [p[0], p[1]]) : [];
    const n = poly.length;
    let area = 0;
    for (let i = 0; i < n; i++) {
      const a = poly[i], b = poly[(i + 1) % n];
      area += a[0] * b[1] - b[0] * a[1];
    }
    if (Math.abs(area) < 1e-9) return poly.map(p => [p[0], p[1]]);
    const sign = area > 0 ? 1 : -1;
    const out = [];
    for (let i = 0; i < n; i++) {
      const A = poly[(i - 1 + n) % n], B = poly[i], C = poly[(i + 1) % n];
      const bax = A[0] - B[0], bay = A[1] - B[1];
      const bcx = C[0] - B[0], bcy = C[1] - B[1];
      const la = Math.hypot(bax, bay), lc = Math.hypot(bcx, bcy);
      const cross = bax * bcy - bay * bcx;
      if (la < 1e-9 || lc < 1e-9 || cross * sign >= -1e-9) {
        out.push([B[0], B[1]]);
        continue;
      }
      const d = Math.min(radius, la * 0.25, lc * 0.25);
      if (d < 0.05) {
        out.push([B[0], B[1]]);
        continue;
      }
      const uax = bax / la, uay = bay / la, ucx = bcx / lc, ucy = bcy / lc;
      const px = B[0] + uax * d, py = B[1] + uay * d;
      const qx = B[0] + ucx * d, qy = B[1] + ucy * d;
      const rx = B[0] - 0.5 * d * (uax + ucx), ry = B[1] - 0.5 * d * (uay + ucy);
      for (let k = 0; k <= 6; k++) {
        const t = k / 6, mt = 1 - t;
        out.push([
          mt * mt * px + 2 * mt * t * rx + t * t * qx,
          mt * mt * py + 2 * mt * t * ry + t * t * qy
        ]);
      }
    }
    return out;
  }
  function atlas2dArea(poly) {
    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return a / 2;
  }
  /** 区域名「正居中」锚点：优先包围盒中心；落在凹形面外时退回面积质心；不可用返回 null。 */
  function atlas2dRegionLabelPoint(poly) {
    if (!Array.isArray(poly) || poly.length < 3) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    poly.forEach(p => {
      minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0]);
      minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1]);
    });
    const bb = [(minX + maxX) / 2, (minY + maxY) / 2];
    if (atlas2dPolyContains(bb, poly)) return bb;
    let a = 0, cx = 0, cy = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const cr = p[0] * q[1] - q[0] * p[1];
      a += cr; cx += (p[0] + q[0]) * cr; cy += (p[1] + q[1]) * cr;
    }
    a *= 0.5;
    if (Math.abs(a) < 1e-6) return null;
    const cen = [cx / (6 * a), cy / (6 * a)];
    return atlas2dPolyContains(cen, poly) ? cen : null;
  }
  /* ---------- 主图双尺度：stamp 策略 ---------- */
  const ATLAS_STAMP_POLICIES = ['all', 'landmarks', 'containers', 'none'];
  // all 保留旧配图策略：L3/L4 等一律尝试自动配图；区块仍按固定底形 + L2 像素场生成
  function atlasStampPolicy() {
    return ATLAS_STAMP_POLICIES.includes(ATLAS.stampPolicy) ? ATLAS.stampPolicy : 'landmarks';
  }
  function atlasMainIsLegacy() { return atlasStampPolicy() === 'all'; }
  function atlasMaxPerRegion() {
    const v = ATLAS.maxPerRegion;
    return typeof v === 'number' && isFinite(v) && v >= 0 ? Math.floor(v) : 2;
  }

  /** 主图 stamp 决策：mainStamp = 'explicit' | 'auto' | null。
      显式 attach 永远优先；自动配图按 stampPolicy：all 全尝试 / landmarks 只给 L3 根（attrs.mainStamp 可强制）/
      containers 只给有下辖的 L3 根（两者同一 L2 与显式合计 ≤ maxPerRegion）/ none 不配。
      上限内优先级：rank 1 → 有下辖 → first_ch 更早 → place.id。 */
  function atlasStampPriority(a, b) {
    const ch = n => (n.ref.first_ch === 0 ? 0 : (n.ref.first_ch || 9999));
    return ((a.rank === 1 ? 0 : 1) - (b.rank === 1 ? 0 : 1)) ||
      ((b.kids > 0 ? 1 : 0) - (a.kids > 0 ? 1 : 0)) ||
      (ch(a) - ch(b)) ||
      (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }
  function atlasStampPlan(nodes, explicit) {
    const policy = atlasStampPolicy();
    const groups = new Map();
    nodes.forEach(n => {
      n.mainStamp = null;
      if (explicit.has(n.id)) { n.mainStamp = 'explicit'; return; }
      if (n.stamp === false || n.unknown) return;
      if (policy === 'none') return;
      if (policy === 'all') { if (atlasAutoStamp(n)) n.mainStamp = 'auto'; return; }
      if (!n.landmark || (policy === 'containers' && !n.isContainer)) return;
      // 配不出图的地点（山脉、谷这类）不占名额
      if (!atlasAutoStamp(n)) return;
      if (!groups.has(n.parentL2)) groups.set(n.parentL2, []);
      groups.get(n.parentL2).push(n);
    });
    groups.forEach((list, key) => {
      // 显式的先占位但不参与淘汰：自动的只补剩下的名额
      const used = nodes.filter(x => x.parentL2 === key && x.landmark && x.mainStamp === 'explicit').length;
      list.sort(atlasStampPriority).slice(0, Math.max(0, atlasMaxPerRegion() - used)).forEach(n => {
        n.mainStamp = 'auto';
      });
    });
  }

  function buildAtlasRegions(authored) {
    const regions = [];
    authored.forEach(r => {
      if (!r.layer || !placeById.has(r.layer)) return;
      const lv = placeLevel(placeById.get(r.layer));
      if (lv !== 1 && lv !== 2) return;
      regions.push(Object.assign({}, r, { level: lv, derived: false }));
    });
    const listed = new Map(regions.map(r => [r.layer, r]));
    const depthOf = id => atlas2dAncestorChain(id).length;
    regions.forEach(r => {
      const parentPlace = atlas2dAncestorChain(r.layer).slice(1).find(p => listed.has(p.id));
      if (parentPlace) r.parentId = listed.get(parentPlace.id).id;
    });
    regions.sort((a, b) => depthOf(a.layer) - depthOf(b.layer) || (a.level || 1) - (b.level || 1));
    return regions;
  }
  function politicalCenter(poly) {
    if (!poly || !poly.length) return null;
    return [poly.reduce((s, p) => s + p[0], 0) / poly.length,
            poly.reduce((s, p) => s + p[1], 0) / poly.length];
  }

  /** 势力名锚点：默认多边形顶点中心；压住区域名/地点名时沿同一中轴线上下找最近空位，建模型时一次算定。 */
  function politicalLabelAnchor(poly, name, regions, nodes) {
    const base = politicalCenter(poly);
    if (!base) return null;
    const halfW = text => Math.max(1.2, Array.from(String(text || '')).length * 0.6 + 0.5);
    const boxes = [];
    (regions || []).forEach(r => {
      if ((r.level || 1) !== 2 || !r.name || !Array.isArray(r.polygon)) return;
      const c = atlas2dRegionLabelPoint(r.polygon);
      if (c) boxes.push({ x: c[0], y: c[1], hw: halfW(r.name), hh: 1.8 });
    });
    (nodes || []).forEach(n => {
      if (!n.label || !n.name) return;
      // 区域名由区域面承载，对应节点不再单独出字
      if ((regions || []).some(r => r.layer === n.id)) return;
      boxes.push({ x: n.x, y: n.y + 1.8, hw: halfW(n.name), hh: 1.5 });
    });
    const hw = halfW(name);
    const clash = (x, y) => boxes.some(b =>
      Math.abs(x - b.x) < hw + b.hw && Math.abs(y - b.y) < 1.8 + b.hh);
    for (const dy of [0, -4.5, 4.5, -9, 9, -13.5, 13.5]) {
      const y = base[1] + dy;
      if (y < 4 || y > 96) continue;
      if (!atlas2dPolyContains([base[0], y], poly)) continue;
      if (!clash(base[0], y)) return [base[0], y];
    }
    return base;
  }

  function buildMap2dModel() {
    if (!MAP_LAYOUT) {
      return {
        nodes: [], edges: [], regions: [], unknown: [], sat: null, map2d: true,
        fallback: { reason: '这份数据没有 map_layout，节点无法定位；点下方按钮切到拓扑视图，或补齐示意坐标后重建。' }
      };
    }
    const slice = activeMapSlice();
    const sliceNodes = new Set((slice && slice.nodes) || []);
    const sliceRegions = new Set((slice && slice.regions) || []);
    const sliceRoutes = new Set((slice && slice.routes) || []);
    const sliceFiltered = !!(slice && (sliceNodes.size || sliceRegions.size));
    const authoredRegions = (MAP_LAYOUT.regions || [])
      .filter(r => !sliceRegions.size || !sliceFiltered || sliceRegions.has(r.id))
      .map(r => {
        const base = atlasRegionBaseGeometry(r);
        const reg = Object.assign({}, r, {
          polygon: atlasClonePoly(base.polygon),
          _base: base
        });
        if (base.parts) reg.parts = base.parts.map(atlasClonePart);
        else delete reg.parts;
        return reg;
      });
    const rawNodes = (MAP_LAYOUT.nodes || []).filter(n => placeById.has(n.place)).filter(n => {
      if (!sliceFiltered) return true;
      if (sliceNodes.has(n.place)) return true;
      const region = map2dRegionOf(n.place);
      return !!(region && sliceRegions.has(region.id));
    });
    const nodes = rawNodes.map(n => {
      const p = placeById.get(n.place);
      const layer = n.layer || map2dRegionLayerOf(n.place);
      const kids = (placeChildren.get(n.place) || []).length;
      // level 不是 parent 深度：l3Depth 数往上有几个 L3 祖先，为 0 的 L3 才是 L3 根（主图只认它）。
      const chain = atlas2dAncestorChain(n.place);
      const level = placeLevel(p);
      const l3Depth = chain.slice(1).filter(a => placeLevel(a) === 3).length;
      const attrs = p.attrs && typeof p.attrs === 'object' ? p.attrs : {};
      const isL3Root = level === 3 && l3Depth === 0;
      // attrs.mainStamp: true 把嵌套 L3 / L4 强制提上主图，当作 L3 根地标
      const forced = attrs.mainStamp === true;
      const owner = chain.find(a => placeLevel(a) === 2) || chain.find(a => placeLevel(a) === 1);
      return {
        id: n.place, ref: p, name: p.name, x: n.x, y: n.y,
        rank: n.rank || 2, label: n.label !== false, layer,
        marker: n.marker || null, markerOffset: n.markerOffset, stamp: n.stamp,
        rootId: mapRootOf(n.place), kids,
        r: 7, evidence: evidenceEndpoints.has(n.place),
        unknown: false, inLayer: true,
        level, l3Depth, isL3Root, forcedMain: forced,
        landmark: isL3Root || (forced && level >= 3),
        // 下钻容器 = L3 根且有直接子地点；只决定点击后能不能打开局部图，不改变渲染类型
        isContainer: (isL3Root || (forced && level === 3)) && kids > 0,
        // 所在的 L2（没有 L2 时退到 L1）：maxPerRegion 按它分组
        parentL2: owner ? owner.id : '@root',
        mainStamp: null, mainHidden: false
      };
    });
    // 避让约束：节点留在所属区块内（手写多边形，否则用 L1 原始节点凸包兜底）。
    const rawL1Points = new Map();
    nodes.forEach(n => {
      const l1 = atlas2dAncestorChain(n.id).find(a => placeLevel(a) === 1);
      if (!l1) return;
      if (!rawL1Points.has(l1.id)) rawL1Points.set(l1.id, []);
      rawL1Points.get(l1.id).push([n.x, n.y]);
    });
    const rawL1Bounds = new Map();
    rawL1Points.forEach((pts, id) => rawL1Bounds.set(
      id, atlasRoundPolygon(atlas2dBufferedHull(pts, 0), ATLAS_REGION_ROUND_RADIUS)));
    const nodeBounds = new Map();
    nodes.forEach(n => {
      const chain = atlas2dAncestorChain(n.id);
      let best = null, bestLv = -1;
      authoredRegions.forEach(r => {
        if (!Array.isArray(r.polygon) || r.polygon.length < 3) return;
        const rp = map2dRegionPlace(r);
        if (!rp) return;
        if (!(r.layer === n.id || chain.some(a => a.id === rp.id))) return;
        const lv = placeLevel(rp);
        if (lv > bestLv) { best = r; bestLv = lv; }
      });
      if (best && atlas2dPolyContains([n.x, n.y], best.polygon)) {
        nodeBounds.set(n.id, best.polygon);
      } else {
        const l1 = chain.find(a => placeLevel(a) === 1);
        if (l1 && rawL1Bounds.has(l1.id)) nodeBounds.set(n.id, rawL1Bounds.get(l1.id));
      }
    });
    const moveClamped = (n, nx, ny) => {
      const poly = nodeBounds.get(n.id);
      if (poly) {
        const p = map2dClampPointToPoly(poly, n.x, n.y, nx, ny);
        nx = p[0]; ny = p[1];
      }
      n.x = nx; n.y = ny;
    };
    // 优先重叠更小的轴；被边界挡住就换另一轴，避免在区块边缘卡死。
    const applyPair = (a, b, candX, candY, ox, oy) => {
      const ax0 = a.x, ay0 = a.y, bx0 = b.x, by0 = b.y;
      const run = cand => {
        a.x = ax0; a.y = ay0; b.x = bx0; b.y = by0;
        moveClamped(a, ax0 + cand[0], ay0 + cand[1]);
        moveClamped(b, bx0 + cand[2], by0 + cand[3]);
        return [Math.abs(a.x - ax0) + Math.abs(a.y - ay0)
                + Math.abs(b.x - bx0) + Math.abs(b.y - by0), [a.x, a.y, b.x, b.y]];
      };
      const wantX = Math.abs(candX[0]) + Math.abs(candX[2]);
      const wantY = Math.abs(candY[0]) + Math.abs(candY[2]);
      const first = ox <= oy ? [candX, wantX] : [candY, wantY];
      const second = ox <= oy ? [candY, wantY] : [candX, wantX];
      const r1 = run(first[0]);
      if (r1[0] >= first[1] * 0.98) return;
      const r2 = run(second[0]);
      const chosen = r2[0] > r1[0] ? r2[1] : r1[1];
      a.x = chosen[0]; a.y = chosen[1]; b.x = chosen[2]; b.y = chosen[3];
    };
    const applySingle = (small, big, candX, candY, ox, oy) => {
      const x0 = small.x, y0 = small.y;
      const run = cand => {
        small.x = x0; small.y = y0;
        moveClamped(small, x0 + cand[0], y0 + cand[1]);
        return [Math.abs(small.x - x0) + Math.abs(small.y - y0), [small.x, small.y]];
      };
      const wantX = Math.abs(candX[0]) + Math.abs(candX[1]);
      const wantY = Math.abs(candY[0]) + Math.abs(candY[1]);
      const first = ox <= oy ? [candX, wantX] : [candY, wantY];
      const second = ox <= oy ? [candY, wantY] : [candX, wantX];
      const r1 = run(first[0]);
      if (r1[0] >= first[1] * 0.98) return;
      const r2 = run(second[0]);
      const chosen = r2[0] > r1[0] ? r2[1] : r1[1];
      small.x = chosen[0]; small.y = chosen[1];
    };
    // 主图 stamp 决策：显式 attach 永远优先，自动配图按 stampPolicy / maxPerRegion 取舍
    atlasStampPlan(nodes, new Set((((MAP_LAYOUT.atlas || {}).stamps) || [])
      .map(s => s.attach).filter(Boolean)));
    const legacyMain = atlasMainIsLegacy();
    nodes.forEach(n => {
      // 嵌套 L3 与 L4 收进局部图抽屉：主图不贴 stamp、不画标记、不出标签；显式 attach / attrs.mainStamp 例外。
      n.mainHidden = !legacyMain && n.level >= 3 && !n.landmark && n.mainStamp !== 'explicit';
    });
    // 同父节点素材不重叠：把同父节点的素材框轻微推开；父子嵌套不算冲突
    const stampWorldSize = n => {
      const spec = ((MAP_LAYOUT.atlas || {}).stamps || []).find(s => s.attach === n.id);
      let w = spec && typeof spec.w === 'number' ? spec.w * ATLAS_STAMP_SCALE : null;
      if (w == null && spec && !legacyMain) {
        // 新策略下显式条目没写 w 时按素材类型的默认宽度占位（编排器导出的条目都会带 w）
        const asset = ATLAS_STAMP_BY_ID[spec.asset];
        if (asset) w = atlasStampDefaultW(asset) * ATLAS_STAMP_SCALE;
      }
      if (w == null) {
        const pick = atlasAutoStamp(n);
        if (!pick) return null;
        const rankScale = n.rank === 1 ? 1.1 : (n.rank === 3 ? 0.85 : 1);
        const levelScale = placeLevel(n.ref) === 4 ? 0.62 : 1;
        w = pick.w * rankScale * levelScale * ATLAS_STAMP_SCALE;
      }
      // w 是世界 x 单位；竖向按画布宽高比折算屏幕比例（100x100 时仍为 3.03）
      const { w: CW, h: CH } = atlasCanvasSize();
      return { w: w + 0.3, h: w * 3.03 * CH / CW + 0.9 };
    };
    const foot = new Map();
    nodes.forEach(n => {
      // all 保持原口径（L3 及以上都参与）；其余策略只有主图确实贴 stamp 的节点占位，L2 岛屿也算
      if (legacyMain ? placeLevel(n.ref) < 3 : (!n.mainStamp || placeLevel(n.ref) < 2)) return;
      const f = stampWorldSize(n);
      if (f) { foot.set(n.id, f); n._fp = f; }
    });
    const chainIds = n => atlas2dAncestorChain(n.id).map(p => p.id);
    // 素材锚点在底边偏上（pivot 0.78），按真实框心算，否则上下两排差半个框。
    const boxCenter = (n, f) => ({ x: n.x, y: n.y - f.h * 0.28 });
    const pairConflicts = () => {
      const out = [];
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i], fa = foot.get(a.id);
        if (!fa) continue;
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j], fb = foot.get(b.id);
          if (!fb || placeLevel(a.ref) !== placeLevel(b.ref)) continue;
          if (chainIds(a).includes(b.id) || chainIds(b).includes(a.id)) continue;
          const ca = boxCenter(a, fa), cb = boxCenter(b, fb);
          const dx = cb.x - ca.x, dy = cb.y - ca.y;
          const ox = (fa.w + fb.w) / 2 + 0.2 - Math.abs(dx);
          const oy = (fa.h + fb.h) / 2 + 0.2 - Math.abs(dy);
          if (ox > 0 && oy > 0) out.push({ a, fa, b, fb, dx, dy, ox, oy });
        }
      }
      return out;
    };
    // 第一步：对称松弛，沿「推得最少」的那一轴把双方各推开一半。
    for (let pass = 0; pass < 80; pass++) {
      const list = pairConflicts();
      if (!list.length) break;
      list.forEach(c => {
        const sx = (c.dx >= 0 ? 1 : -1) * (c.ox / 2 + 0.02);
        const sy = (c.dy >= 0 ? 1 : -1) * (c.oy / 2 + 0.02);
        applyPair(c.a, c.b, [-sx, 0, sx, 0], [0, -sy, 0, sy], c.ox, c.oy);
      });
    }
    // 第二步：剩余重叠改成「小框让大框」，只移动较小的那个。
    for (let pass = 0; pass < 80; pass++) {
      const list = pairConflicts();
      if (!list.length) break;
      list.forEach(c => {
        const aBig = c.fa.w * c.fa.h >= c.fb.w * c.fb.h;
        const big = aBig ? c.a : c.b;
        const small = aBig ? c.b : c.a;
        const candX = [(small.x >= big.x ? 1 : -1) * (c.ox + 0.02), 0];
        const candY = [0, (small.y >= big.y ? 1 : -1) * (c.oy + 0.02)];
        applySingle(small, big, candX, candY, c.ox, c.oy);
      });
    }
    // bounded 仍把节点夹回 0–W / 0–H；free 不夹取，显示与编排不受限
    if (!atlasFreeCanvas()) {
      const { w: W, h: H } = atlasCanvasSize();
      nodes.forEach(n => {
        n.x = Math.max(2, Math.min(W - 2, n.x));
        n.y = Math.max(3, Math.min(H - 3, n.y));
      });
    }
    // L4 收进最近的锚点祖先：建筑要看起来在城/山里，而不是散在野外
    const nodeById = new Map(nodes.map(n => [n.id, n]));
    const chainLen = n => atlas2dAncestorChain(n.id).length;
    nodes.filter(n => placeLevel(n.ref) === 4)
      .sort((a, b) => chainLen(a) - chainLen(b))
      .forEach(n => {
        const anchor = atlas2dAncestorChain(n.id).slice(1)
          .map(p => nodeById.get(p.id))
          .find(a => a && placeLevel(a.ref) >= 3);
        if (!anchor) return;
        const dx = n.x - anchor.x, dy = n.y - anchor.y;
        const d = Math.hypot(dx, dy);
        const limit = 2.2;
        if (d <= limit) return;
        const ang = d > 0.01 ? Math.atan2(dy, dx) : 0.6;
        moveClamped(n, anchor.x + Math.cos(ang) * limit, anchor.y + Math.sin(ang) * limit);
      });
    const availLayers = new Set();
    nodes.forEach(n => { if (n.layer) availLayers.add(n.layer); });
    (MAP_LAYOUT.regions || []).forEach(r => {
      const p = placeById.get(r.layer);
      if (p && (placeLevel(p) === 1 || p.map_layer)) availLayers.add(r.layer);
    });
    // 当前选中层在本数据中不存在时，回退「全部」，不得整层隐藏成空
    const layerFilter = (map2dLayer === 'all' || availLayers.has(map2dLayer)) ? map2dLayer : 'all';
    // 固定底形 + 节点局部鼓包：节点都在底形内时结果与底形逐点一致
    const effectiveAuthored = authoredRegions.map(r => atlasRegionWithLocalBulges(r, nodes));
    const allEffectiveRegions = buildAtlasRegions(effectiveAuthored);
    let regions = allEffectiveRegions;
    if (layerFilter !== 'all') {
      // 选中某层时，祖先容器必须保留，否则 L1 底形会整块消失
      const keep = new Set([layerFilter]);
      atlas2dAncestorChain(layerFilter).forEach(p => keep.add(p.id));
      mapSubtree(layerFilter).forEach(id => keep.add(id));
      regions = regions.filter(r => !r.layer || keep.has(r.layer));
    }
    const visibleNodes = nodes.filter(n => layerFilter === 'all' || n.layer === layerFilter);
    const visibleIds = new Set(visibleNodes.map(n => n.id));
    // 区域入口节点由区域面承载，不自动配图：mainStamp 如实置空，别让模型说一套、画另一套
    const regionLayerIds = new Set(regions.map(r => r.layer).filter(Boolean));
    nodes.forEach(n => { if (n.mainStamp === 'auto' && regionLayerIds.has(n.id)) n.mainStamp = null; });
    const edges = SPATIAL
      .filter(r => visibleIds.has(r.s) && visibleIds.has(r.t))
      .map(r => ({ s: r.s, t: r.t, kind: r.kind, ref: r }));
    const routes = (MAP_LAYOUT.routes || []).filter(r => {
      if (!sliceRoutes.size) return true;
      return sliceRoutes.has(r.id) || (!r.id && visibleIds.has(r.s) && visibleIds.has(r.t));
    });
    // 势力面是叠加层：layer/layers 指向地理层，不参与 places.parent 的归属计算。
    // 有效轮廓 = 落盘固定底形 + 下属节点/下属区块位置局部鼓包（取点用未按当前层过滤的位置，切层不改形状）
    const political = (MAP_LAYOUT.political_regions || []).map((pr, i) => {
      const layers = Array.isArray(pr.layers) ? pr.layers : (pr.layer ? [pr.layer] : []);
      if (layerFilter !== 'all' && layers.length && !layers.includes(layerFilter)) return null;
      const basePoly = Array.isArray(pr.polygon) ? pr.polygon : [];
      if (basePoly.length < 3) return null;
      const memberIds = politicalMemberIds(pr);
      const polygon = politicalEffectivePolygon(basePoly, memberIds, nodes, allEffectiveRegions);
      const org = byId.get(pr.org);
      const name = pr.name || (org && org.name) || '未命名势力';
      return {
        id: pr.id || ('pr_' + i), org: pr.org,
        name,
        layer: pr.layer, layers: pr.layers,
        color: pr.color || POLITICAL_PALETTE[i % POLITICAL_PALETTE.length],
        opacity: typeof pr.opacity === 'number' ? pr.opacity : 0.16,
        polygon, label_at: Array.isArray(pr.label_at) ? pr.label_at.slice() : politicalLabelAnchor(polygon, name, regions, visibleNodes),
        places: Array.isArray(pr.places) ? pr.places.slice() : [],
        _base: { polygon: atlasClonePoly(basePoly), label_at: Array.isArray(pr.label_at) ? pr.label_at.slice() : null }
      };
    }).filter(Boolean);
    return {
      nodes: visibleNodes, edges, regions, political, unknown: [], sat: null,
      map2d: true, fallback: null, terrain: MAP_LAYOUT.terrain || null, routes
    };
  }

  /* ---------- 拓扑：places.parent 归属树（次要视图，不做美化） ---------- */
  function buildM1Model(ids, aux) {
    const nodes = [...ids].map(id => {
      const p = placeById.get(id);
      return {
        id, ref: p, name: p.name, kids: (placeChildren.get(id) || []).length,
        ch: p.first_ch || 9999, x: 0, y: 0, r: 7, rootId: mapRootOf(id)
      };
    });
    const byIdM = new Map(nodes.map(n => [n.id, n]));
    const edges = [];
    nodes.forEach(n => {
      (placeChildren.get(n.id) || []).forEach(c => {
        if (byIdM.has(c.id)) edges.push({ s: n.id, t: c.id, kind: 'parent', ref: null });
      });
    });
    aux.forEach(r => {
      if (byIdM.has(r.s) && byIdM.has(r.t)) edges.push({ s: r.s, t: r.t, kind: r.kind, ref: r });
    });

    // 确定性树形布局：叶子按 DFS 顺序排槽位，父节点取孩子中点；坐标只用于避让
    const roots = nodes.filter(n => {
      const p = placeById.get(n.id);
      return !p.parent || !byIdM.has(p.parent);
    });
    let slot = 0;
    const levelH = 76, slotW = 66;
    const assign = (pid, depth) => {
      const n = byIdM.get(pid);
      const kids = (placeChildren.get(pid) || []).filter(c => byIdM.has(c.id));
      if (!kids.length) { n.x = slot * slotW; n.y = depth * levelH; slot++; return; }
      kids.forEach(c => assign(c.id, depth + 1));
      const xs = kids.map(c => byIdM.get(c.id).x);
      n.x = (Math.min(...xs) + Math.max(...xs)) / 2;
      n.y = depth * levelH;
    };
    roots.forEach(r => assign(r.id, 0));
    nodes.forEach(n => { n.r = 6.5 + Math.min(n.kids, 8) * 1.1; });
    return { nodes, edges, unknown: [], sat: null, fallback: null };
  }

  /* ---------- M2：证据化示意地图 ---------- */
  function buildM2Model(ids) {
    const { m2 } = mapRelsFor(ids);
    const nodeIds = new Set(ids);
    m2.forEach(r => { nodeIds.add(r.s); nodeIds.add(r.t); });

    const dirRels = m2.filter(r => r.kind === 'direction');
    const distRels = m2.filter(r => r.kind === 'distance');
    const evidenceN = dirRels.length + distRels.length;
    // 层内方向/距离约束不足 3 条：不画任何坐标，回退 M1
    if (evidenceN < 3) {
      return {
        nodes: [], edges: [], unknown: [], sat: null,
        fallback: { reason: `该层方位证据不足（${evidenceN} 条方向/距离约束），已回退到 M1 拓扑图` }
      };
    }

    const nodes = [...nodeIds].map(id => {
      const p = placeById.get(id);
      return {
        id, ref: p, name: p.name, kids: (placeChildren.get(id) || []).length,
        x: 50, y: 50, r: 7, unknown: false, inLayer: ids.has(id), rootId: mapRootOf(id)
      };
    });
    const byIdM = new Map(nodes.map(n => [n.id, n]));
    const hasDir = new Set(), hasDist = new Set();
    m2.forEach(r => {
      if (r.kind === 'direction') { hasDir.add(r.s); hasDir.add(r.t); }
      if (r.kind === 'distance') { hasDist.add(r.s); hasDist.add(r.t); }
    });
    // 没有任何 direction / distance 证据的节点一律进方位未知区，绝不落进四象限
    nodes.forEach(n => { n.unknown = !hasDir.has(n.id) && !hasDist.has(n.id); });

    // 确定性初值：黄金角圆周，无随机种子
    const GOLD = Math.PI * (3 - Math.sqrt(5));
    nodes.forEach((n, i) => {
      const a = i * GOLD;
      n.x = 50 + Math.cos(a) * 26;
      n.y = 50 + Math.sin(a) * 26;
    });
    const active = nodes.filter(n => !n.unknown);

    // 轻量约束松弛：固定轮次迭代，结果确定、无漂移
    for (let round = 0; round < 140; round++) {
      m2.forEach(r => {
        if (r.kind !== 'direction') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const v = DIR_VEC[r.value];
        if (!v) return;
        a.x += v[0] * 1.6; a.y += v[1] * 1.6;
        b.x -= v[0] * 1.6; b.y -= v[1] * 1.6;
      });
      m2.forEach(r => {
        if (r.kind !== 'contain') return;
        const parent = byIdM.get(r.s), child = byIdM.get(r.t);
        if (!parent || !child || child.unknown) return;
        // contain 只把子节点拉进父节点区域，不锁象限
        child.x += (parent.x - child.x) * 0.12;
        child.y += (parent.y - child.y) * 0.12;
      });
      m2.forEach(r => {
        if (r.kind !== 'adjacent') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        if (d > 22) { a.x += dx / d * 0.5; a.y += dy / d * 0.5; b.x -= dx / d * 0.5; b.y -= dy / d * 0.5; }
      });
      m2.forEach(r => {
        if (r.kind !== 'distance') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        // distance 只作弱分离力，不把「百余里」折算成像素比例
        if (d < 14) { const push = (14 - d) / d * 0.4; a.x -= dx * push; a.y -= dy * push; b.x += dx * push; b.y += dy * push; }
      });
      for (let i = 0; i < active.length; i++) for (let j = i + 1; j < active.length; j++) {
        const a = active[i], b = active[j];
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        if (d < 10) { const push = (10 - d) / d * 0.3; a.x -= dx * push; a.y -= dy * push; b.x += dx * push; b.y += dy * push; }
      }
      active.forEach(n => { n.x = Math.max(6, Math.min(94, n.x)); n.y = Math.max(6, Math.min(94, n.y)); });
    }

    const edges = m2
      .filter(r => byIdM.has(r.s) && byIdM.has(r.t))
      .map(r => ({ s: r.s, t: r.t, kind: r.kind, ref: r }));

    // 约束满足率（按布局后的实际方位核对）
    let dirOk = 0;
    dirRels.forEach(r => {
      const a = byIdM.get(r.s), b = byIdM.get(r.t);
      if (!a || !b || a.unknown || b.unknown) return;
      const v = DIR_VEC[r.value]; if (!v) return;
      let ok = true;
      if (v[0] < 0 && a.x >= b.x) ok = false;
      if (v[0] > 0 && a.x <= b.x) ok = false;
      if (v[1] < 0 && a.y >= b.y) ok = false;
      if (v[1] > 0 && a.y <= b.y) ok = false;
      if (ok) dirOk++;
    });
    let distOk = 0;
    distRels.forEach(r => {
      const a = byIdM.get(r.s), b = byIdM.get(r.t);
      if (!a || !b || a.unknown || b.unknown) return;
      if (Math.hypot(a.x - b.x, a.y - b.y) >= 10) distOk++;
    });
    const containRels = m2.filter(r => r.kind === 'contain');
    let contOk = 0;
    containRels.forEach(r => {
      const p = byIdM.get(r.s), c = byIdM.get(r.t);
      if (!p || !c || c.unknown) return;
      if (Math.hypot(p.x - c.x, p.y - c.y) <= 26) contOk++;
    });

    nodes.forEach(n => { n.r = 7 + Math.min(n.kids, 6) * 0.8; });
    return {
      nodes, edges,
      unknown: nodes.filter(n => n.unknown),
      sat: { direction: `${dirOk}/${dirRels.length}`, distance: `${distOk}/${distRels.length}`, region: `${contOk}/${containRels.length}` },
      fallback: null
    };
  }

  function computeMapModel() {
    if (mapMode === 'map2d') return buildMap2dModel();
    const ids = mapLayerNodeIds();
    if (mapMode === 'm2') return buildM2Model(ids);
    const { aux } = mapRelsFor(ids);
    return buildM1Model(ids, aux);
  }

  /* ---------- 自由画布：内容包围盒、越界判定与取景 ---------- */
  function map2dContentExtent(model) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    };
    const addPoly = poly => (poly || []).forEach(p => add(p[0], p[1]));
    ((model && model.nodes) || []).forEach(n => {
      if (n.unknown) return;
      add(n.x, n.y);
      const fp = n._fp;
      if (fp) {
        add(n.x - fp.w / 2, n.y - fp.h);
        add(n.x + fp.w / 2, n.y + fp.h * 0.25);
      }
    });
    ((model && model.regions) || []).forEach(r => {
      addPoly(r.polygon);
      if (Array.isArray(r.label_at)) add(r.label_at[0], r.label_at[1]);
    });
    ((model && model.political) || []).forEach(pr => {
      addPoly(pr.polygon);
      if (Array.isArray(pr.label_at)) add(pr.label_at[0], pr.label_at[1]);
    });
    ((model && model.routes) || []).forEach(rt => addPoly(rt.curve));
    const terrain = (model && model.terrain) || {};
    ['ridges', 'rivers'].forEach(k => (terrain[k] || []).forEach(f => addPoly(f.points)));
    (terrain.lakes || []).forEach(l => addPoly(l.polygon));
    ((ATLAS && ATLAS.stamps) || []).forEach(s => { if (!s.attach) add(s.x, s.y); });
    return { minX, minY, maxX, maxY };
  }
  function map2dExtentOutside(ext) {
    if (!ext || !Number.isFinite(ext.minX)) return false;
    const { w: W, h: H } = atlasCanvasSize();
    const eps = 0.01;
    return ext.minX < -eps || ext.minY < -eps || ext.maxX > W + eps || ext.maxY > H + eps;
  }
  function map2dContentOutside(model) {
    // 以源坐标为准：派生面/素材足迹略越出画布不算越界，已有书取景不变。
    const { w: W, h: H } = atlasCanvasSize();
    return ((model && model.nodes) || []).some(n => !n.unknown
      && (!Number.isFinite(n.x) || !Number.isFinite(n.y)
          || n.x < -0.01 || n.x > W + 0.01 || n.y < -0.01 || n.y > H + 0.01));
  }
  // 布局原始数据里是否有坐标超出画布（编排导出时据此自动写 canvasMode: "free"）
  function map2dLayoutOutside(layout) {
    if (!layout) return false;
    const { w: W, h: H } = canvasSizeOf(layout);
    let out = false;
    const chk = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (x < -0.01 || x > W + 0.01 || y < -0.01 || y > H + 0.01) out = true;
    };
    const chkPoly = poly => (poly || []).forEach(p => chk(p[0], p[1]));
    (layout.nodes || []).forEach(n => chk(n.x, n.y));
    (layout.regions || []).forEach(r => {
      chkPoly(r.polygon);
      if (Array.isArray(r.label_at)) chk(r.label_at[0], r.label_at[1]);
    });
    (layout.political_regions || []).forEach(pr => {
      chkPoly(pr.polygon);
      if (Array.isArray(pr.label_at)) chk(pr.label_at[0], pr.label_at[1]);
    });
    (layout.routes || []).forEach(rt => chkPoly(rt.curve));
    const terrain = layout.terrain || {};
    ['ridges', 'rivers'].forEach(k => (terrain[k] || []).forEach(f => chkPoly(f.points)));
    (terrain.lakes || []).forEach(l => chkPoly(l.polygon));
    (((layout.atlas || {}).stamps) || []).forEach(s => { if (!s.attach) chk(s.x, s.y); });
    return out;
  }

  /* ---------- 画布绘制 ---------- */
  function mapCanvas2d() {
    const canvas = document.getElementById('mapCanvas');
    return canvas ? { canvas, ctx: canvas.getContext('2d') } : null;
  }
  // 紧凑舞台条件：与 60-map.css 的 @media (max-width: 800px), (max-height: 560px) 同一组数值
  function mapCompactStageSize(width, height) {
    return width <= 800 || height <= 560;
  }
  function mapCompactStage() {
    if (typeof window === 'undefined') return false;
    return mapCompactStageSize(window.innerWidth || 0, window.innerHeight || 0);
  }
  function mapCompactFullCanvas() {
    return !!(mapModel && mapModel.map2d && map2dLayer === 'all' && !map2dContentOutside(mapModel));
  }
  function mapCompactStageHeight(rectW, vh, fullCanvas, cw, ch) {
    const vhNum = vh || 800;
    if (fullCanvas) {
      const pad = 14, cwInner = Math.max(40, rectW - pad * 2);
      const byWidth = Math.round((ch * (cwInner / cw) + pad * 2) * 100) / 100;
      const capByView = Math.max(170, Math.round(vhNum * 0.56));
      return Math.min(byWidth, capByView);
    }
    return Math.max(170, Math.min(420, Math.round(vhNum * 0.48)));
  }
  function mapSyncCompactStageHeight(stage) {
    if (!stage) return false;
    if (mapFsOn || !mapCompactStage()) {
      if (stage.style && stage.style.height) { stage.style.height = ''; return true; }
      return false;
    }
    const rectW = stage.getBoundingClientRect().width;
    if (!(rectW > 0)) return false;
    const cs = atlasCanvasSize();
    const vh = (typeof window !== 'undefined' && window.innerHeight) || 800;
    const next = mapCompactStageHeight(rectW, vh, mapCompactFullCanvas(), cs.w, cs.h) + 'px';
    if (stage.style.height !== next) { stage.style.height = next; return true; }
    return false;
  }
  // 紧凑舞台 2D 等比取景：kx=ky 严格相等，内容居中，fitKx/fitKy 同步
  function map2dCompactFit(stageW, stageH) {
    const { w: CW, h: CH } = atlasCanvasSize();
    const fullCanvas = mapCompactFullCanvas();
    let x0 = 0, y0 = 0, bw = CW, bh = CH, pad = 14;
    if (!fullCanvas) {
      pad = Math.max(14, Math.min(stageW, stageH) * 0.035);
      if (map2dLayer !== 'all') {
        let nMinX = Infinity, nMinY = Infinity, nMaxX = -Infinity, nMaxY = -Infinity, cnt = 0;
        (mapModel.nodes || []).forEach(n => {
          if (n.unknown) return;
          nMinX = Math.min(nMinX, n.x); nMaxX = Math.max(nMaxX, n.x);
          nMinY = Math.min(nMinY, n.y); nMaxY = Math.max(nMaxY, n.y);
          cnt++;
        });
        if (cnt) {
          x0 = nMinX; y0 = nMinY;
          bw = Math.max(nMaxX - nMinX, 1); bh = Math.max(nMaxY - nMinY, 1);
        }
      } else {
        const ext = map2dContentExtent(mapModel);
        x0 = Math.min(0, ext.minX); y0 = Math.min(0, ext.minY);
        bw = Math.max(Math.max(CW, ext.maxX) - x0, 1);
        bh = Math.max(Math.max(CH, ext.maxY) - y0, 1);
      }
    }
    // 全屏 100% 全览给顶部悬浮条预留安全区，避免浮条下沿遮住地图顶部地名；非全屏 topInset=0 公式不变
    const topInset = (mapFsOn && fullCanvas) ? 48 : 0;
    const availH = Math.max(40, stageH - topInset);
    const k = Math.max(0.05, Math.min((stageW - pad * 2) / bw, (availH - pad * 2) / bh));
    return {
      k, kx: k, ky: k,
      x: stageW / 2 - (x0 + bw / 2) * k,
      y: topInset + availH / 2 - (y0 + bh / 2) * k,
      fitKx: k, fitKy: k
    };
  }
  /** 双指捏合单步：先随中点平移，再以当前中点为锚调 zoomMapBy（复用唯一 0.35–6 限幅），返回新的中点与指距。 */
  function mapPinchStep(prev, ax, ay, bx, by) {
    const mx = (ax + bx) / 2, my = (ay + by) / 2;
    const d = Math.hypot(ax - bx, ay - by) || 1;
    mapView.x += mx - prev.mx;
    mapView.y += my - prev.my;
    zoomMapBy(d / (prev.d || 1), mx, my);
    return { mx, my, d };
  }
  function mapFit() {
    const stage = document.getElementById('mapStage');
    if (!stage || !mapModel || (!mapModel.nodes.length && !(mapModel.regions && mapModel.regions.length))) {
      mapView = { x: 0, y: 0, k: 1, kx: 1, ky: 1, fitKx: 1, fitKy: 1 };
      return;
    }
    const rect = stage.getBoundingClientRect();
    if (mapModel.map2d && (mapCompactStage() || mapFsOn)) {
      Object.assign(mapView, map2dCompactFit(rect.width, rect.height));
      return;
    }
    const pad = mapModel.map2d ? 26 : 42;
    let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
    if (mapModel.regions) {
      mapModel.regions.forEach(reg => (reg.polygon || []).forEach(pt => {
        minX = Math.min(minX, pt[0]); maxX = Math.max(maxX, pt[0]);
        minY = Math.min(minY, pt[1]); maxY = Math.max(maxY, pt[1]);
      }));
    }
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x);
      minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y);
    });
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    if (mapModel.map2d) {
      // 2D 示意：0–W / 0–H 直接映射到底图（100% = 整张画布）；单层视图按该层节点包围盒取景。
      const { w: CW, h: CH } = atlasCanvasSize();
      const baseKx = rect.width / CW, baseKy = rect.height / CH;
      let nMinX = 1e9, nMinY = 1e9, nMaxX = -1e9, nMaxY = -1e9;
      mapModel.nodes.forEach(n => {
        if (n.unknown) return;
        nMinX = Math.min(nMinX, n.x); nMaxX = Math.max(nMaxX, n.x);
        nMinY = Math.min(nMinY, n.y); nMaxY = Math.max(nMaxY, n.y);
      });
      const hasNodes = Number.isFinite(nMinX) && Number.isFinite(nMaxX);
      if (map2dLayer !== 'all' && hasNodes) {
        const bw = Math.max(nMaxX - nMinX, 1), bh = Math.max(nMaxY - nMinY, 1);
        // x/y 乘同一个缩放倍数，保留 0–100 画布原有的横纵映射比例，不拉变形。
        const z = Math.max(0.25, Math.min(
          (rect.width - pad * 2) / (bw * baseKx),
          (rect.height - pad * 2) / (bh * baseKy)));
        mapView.kx = baseKx * z;
        mapView.ky = baseKy * z;
        mapView.k = Math.min(mapView.kx, mapView.ky);
        mapView.x = rect.width / 2 - (nMinX + nMaxX) / 2 * mapView.kx;
        mapView.y = rect.height / 2 - (nMinY + nMaxY) / 2 * mapView.ky;
      } else {
        const ext = map2dContentExtent(mapModel);
        if (!map2dContentOutside(mapModel)) {
          mapView.kx = baseKx;
          mapView.ky = baseKy;
          mapView.k = Math.min(mapView.kx, mapView.ky);
          mapView.x = 0; mapView.y = 0;
        } else {
          // 自由画布：取「0–W / 0–H 画布 ∪ 全部内容」的并集，按原横纵比例整体适配到舞台内
          const x0 = Math.min(0, ext.minX), y0 = Math.min(0, ext.minY);
          const x1 = Math.max(CW, ext.maxX), y1 = Math.max(CH, ext.maxY);
          const pad = Math.max(14, Math.min(rect.width, rect.height) * 0.035);
          const z = Math.max(0.05, Math.min(
            (rect.width - pad * 2) / ((x1 - x0) * baseKx),
            (rect.height - pad * 2) / ((y1 - y0) * baseKy)));
          mapView.kx = baseKx * z;
          mapView.ky = baseKy * z;
          mapView.k = Math.min(mapView.kx, mapView.ky);
          mapView.x = rect.width / 2 - (x0 + x1) / 2 * mapView.kx;
          mapView.y = rect.height / 2 - (y0 + y1) / 2 * mapView.ky;
        }
      }
      mapView.fitKx = mapView.kx; mapView.fitKy = mapView.ky;
    } else {
      const maxK = 1.6;
      mapView.k = Math.max(0.3, Math.min((rect.width - pad * 2) / w, (rect.height - pad * 2) / h, maxK));
      mapView.kx = mapView.ky = mapView.k;
      mapView.x = rect.width / 2 - (minX + maxX) / 2 * mapView.k;
      mapView.y = rect.height / 2 - (minY + maxY) / 2 * mapView.k;
      mapView.fitKx = mapView.kx; mapView.fitKy = mapView.ky;
    }
  }
  function mapZoomScale() {
    const fit = mapView.fitKx || mapView.kx || 1;
    const now = mapView.kx || mapView.k || 1;
    return Math.max(0.2, Math.min(8, now / fit));
  }
  function syncMapZoomLabel() {
    const all = document.querySelectorAll('.map-zoom-value');
    const fallback = document.getElementById('mapZoomValue');
    const els = all && all.length ? Array.from(all) : (fallback ? [fallback] : []);
    if (!els.length) return;
    const pct = Math.round(mapZoomScale() * 100);
    els.forEach(el => {
      el.textContent = pct + '%';
      el.title = `当前缩放 ${pct}% · 点击恢复到 100%`;
    });
  }
  function mapLabelScale() {
    const z = mapZoomScale();
    return z >= 1 ? Math.min(1.8, Math.pow(z, 0.6)) : 1;
  }
  function mToScreen(n) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: n.x * kx + mapView.x, y: n.y * ky + mapView.y };
  }
  /** 地图缩放唯一入口：倍数作用于「适配比例」而非像素；kx/ky 必须同乘避免拉变形。(ax, ay) 是缩放锚点。 */
  function zoomMapBy(f, ax, ay) {
    const kx0 = mapView.kx || mapView.k, ky0 = mapView.ky || mapView.k;
    const fx = mapView.fitKx || kx0, fy = mapView.fitKy || ky0;
    const wx = (ax - mapView.x) / kx0;
    const wy = (ay - mapView.y) / ky0;
    const z = Math.max(0.35, Math.min(6, (kx0 / fx) * f));
    mapView.kx = fx * z;
    mapView.ky = fy * z;
    mapView.k = Math.min(mapView.kx, mapView.ky);
    mapView.x = ax - wx * mapView.kx;
    mapView.y = ay - wy * mapView.ky;
  }

  function zoomBy(f) {
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    zoomMapBy(f, rect.width / 2, rect.height / 2);
    drawMap();
  }

  function mapEdgeStyle(edge) {
    if (mapMode === 'topo') {
      if (edge.kind === 'parent') return { color: '#C9C2B2', width: 1.3, dash: [], alpha: 0.85 };
      return { color: '#9A9488', width: 1.1, dash: [5, 4], alpha: 0.75 };
    }
    if (mapMode === 'map2d') {
      const dashed = ['portal', 'travel_path', 'road', 'river', 'separated_by', 'in_between'].includes(edge.kind);
      return dashed
        ? { color: '#9A9488', width: 1.1, dash: [5, 4], alpha: 0.7 }
        : { color: '#8A8578', width: 1.2, dash: [], alpha: 0.85 };
    }
    const conf = (edge.ref && edge.ref.confidence) || 'medium';
    const st = CONF_STYLE_MAP[conf] || CONF_STYLE_MAP.medium;
    return st;
  }
  const CONF_STYLE_MAP = {
    high:   { color: '#6B675E', width: 1.6, dash: [],        alpha: 0.92 },
    medium: { color: '#9A9488', width: 1.2, dash: [6, 4],   alpha: 0.7 },
    low:    { color: '#B4B2A9', width: 1.0, dash: [1.5, 3],  alpha: 0.4 }
  };

  function drawMap() {
    syncMapZoomLabel();
    const pack = mapCanvas2d();
    if (!pack || !mapModel) return;
    const { canvas, ctx } = pack;
    const stage = document.getElementById('mapStage');
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    if (mapModel.fallback) return;
    if (mapModel.map2d) { drawMap2d(ctx, rect); return; }
    if (!mapModel.nodes.length) return;

    // 边
    mapModel.edges.forEach(edge => {
      const a = mapModel.nodes.find(n => n.id === edge.s);
      const b = mapModel.nodes.find(n => n.id === edge.t);
      if (!a || !b) return;
      const sa = mToScreen(a), sb = mToScreen(b);
      const st = mapEdgeStyle(edge);
      const isHover = edge === mapHoverEdge;
      ctx.beginPath();
      ctx.strokeStyle = st.color;
      ctx.lineWidth = st.width * (isHover ? 1.7 : 1);
      ctx.globalAlpha = Math.min(1, st.alpha + (isHover ? 0.25 : 0));
      ctx.setLineDash(st.dash);
      ctx.moveTo(sa.x, sa.y); ctx.lineTo(sb.x, sb.y);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    // 节点（M2 方位未知节点只进托盘，不画进四象限画布）
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      const s = mToScreen(n);
      const color = mapMode === 'm2' && !n.inLayer ? '#9A9488' : mapColorOf(n.rootId);
      ctx.beginPath();
      ctx.arc(s.x, s.y, n.r, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 1.2;
      ctx.stroke();

      const hover = n === mapHoverNode;
      const showLabel = hover || (mapMode === 'topo'
        ? (n.kids >= 1 || n.id === resolvedMapLayer())
        : (n.inLayer && (n.kids >= 1 || n.id === resolvedMapLayer())));
      if (showLabel) {
        ctx.font = `${hover ? '600 ' : ''}12px -apple-system, "PingFang SC", sans-serif`;
        ctx.fillStyle = '#2B2A26';
        ctx.textAlign = 'center';
        ctx.fillText(n.name, s.x, s.y + n.r + 13 / Math.max(mapView.k, 0.6));
      }
    });

    // 悬停提示
    if (mapHoverEdge) {
      const r = mapHoverEdge.ref;
      const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
      const text = `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · 第 ${ch} 章`;
      drawMapTooltip(ctx, text);
    } else if (mapHoverNode) {
      const n = mapHoverNode;
      const extra = mapMode === 'm2'
        ? (n.unknown ? '方位未知（无方向/距离证据）' : '示意坐标（非真实经纬度）')
        : '归属/拓扑位置，仅用于避让';
      drawMapTooltip(ctx, `${n.name} · ${extra}`);
    }
  }

  // 单文件形态没有懒加载 refreshMapData 的时机，初始化时也恢复一次本地保存的编排。
  if (MAP_LAYOUT) mapRestoreSavedLayout();

