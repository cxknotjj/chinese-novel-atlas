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
  let mapHoverRegion = null, mapDragRegion = null, mapDragStart = null;
  let mapRestoredLocal = false;
  // 节点挂载素材的整体放大倍数：绘制（60）与碰撞框（本文件 stampWorldSize）必须用同一个值
  const ATLAS_STAMP_SCALE = 1.4;
  // 显式 stamp 没写 w 时的默认宽度（画布宽百分比）：绘制、碰撞框、地图编辑器挂建筑共用。
  // 建筑类默认 2.25（attach 后约画布宽 3.15%）；其他景物保持 4.5。
  const ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 2.25, vegetation: 6, stamp: 4.5 };
  const ATLAS_BUILDING_STAMP_IDS = new Set(['geo_l3_market_01', 'geo_l3_town_01', 'geo_l4_grand_hall_01']);
  const ATLAS_BUILDING_STAMP_DEFAULT_W = 2.25;
  function atlasStampDefaultW(asset) {
    if (!asset) return 5;
    if (asset.type === 'architecture') return ATLAS_STAMP_DEFAULT_W.architecture;
    if (asset.type === 'stamp' && ATLAS_BUILDING_STAMP_IDS.has(asset.id)) return ATLAS_BUILDING_STAMP_DEFAULT_W;
    return ATLAS_STAMP_DEFAULT_W[asset.type] || 5;
  }
  // 自由画布：canvasMode === 'free' 时坐标不再夹在 0–100 生成画布内（编排拖出后自动标记）。
  function atlasFreeCanvas() {
    return !!(MAP_LAYOUT && MAP_LAYOUT.canvasMode === 'free');
  }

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

  // 地形归属只看地点层级：用 name 匹配同名或包含完整地点名（≥2 字）的地点，
  // 再沿 places.parent 判断该地点是否在拖拽子树内（如「月牙湖」→ 月牙湖地点 → 北原）；
  // 不读取 region 字段，匹配不到地点的地形视为全局装饰。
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

  /* ---------- 区块指标：大小 / 位置 / 同级重叠 ---------- */
  // 与 scripts/novel_atlas/map/overlap.py 同口径：同级 = level 相同，重叠比例 = 交集 / 较小块。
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
     底形存在 regions[].polygon/parts；节点在底形外时，只在该方向做一个平顶余弦窗 lobe，
     其他底形顶点保持原样；节点回到/拖进底形内时恢复底形。与 Python derived.py 同口径。 */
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
  }
  function map2dApplyBlockMove(rootId, regionId, dx, dy) {
    map2dTranslateLayout(MAP_LAYOUT, rootId, regionId, dx, dy);
    map2dTranslateModel(rootId, regionId, dx, dy);
    mapRefreshLocalRegions(rootId, regionId);
  }
  // 区域对应的地点：区域名就是层根名时用层根；否则允许指向层内子地点
  // （如 `layer: p_nanjiang`、`name: 青茅山` 的南疆子区域），父区块包住子区域不算同级重叠。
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
  // 素材框避让时把节点限制在所属手写区块内：从旧位置（在区块内）到新位置二分找边界，
  // 只允许沿这条线段走到仍落在多边形内的最远点；无手写区块的节点不受此约束。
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
    return {
      id: region.id, name: region.name || region.id, level,
      derived: !!region.derived, bounds, area, overlaps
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
    // 只收显式标出的地图层：某国 / 某海域 / 某秘境。后端 layers 里
    // 还会带出邻国 A、邻国 B这些节点根，不能全塞进层下拉。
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
    // 沿质心方向外扩「固定的世界距离」。不要按包围盒等比放大：
    // 那样小容器会被放大好几倍，区块面比里面的建筑大出一圈甚至几圈。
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
  // 区域外扩量：按「容器里最大的素材」和「子地点数量」定，而不是一刀切。
  // 素材大、子地点多，区块才需要更多呼吸；单点小素材就贴着外框走。
  function atlas2dRegionMargin(c) {
    if (c.level === 1) return 0.9;
    const n = Math.max(1, c.count || 1);
    const maxW = Math.max(1.6, c.maxW || 1.6);
    return Math.min(1.2, 0.4 + maxW * 0.06 + Math.sqrt(n) * 0.06);
  }
  const ATLAS_REGION_ROUND_RADIUS = 2.2;
  const ATLAS_REGION_MIN_W = 8;
  const ATLAS_REGION_MIN_H = 8;
  function atlasEnsureMinSize(poly, minW = ATLAS_REGION_MIN_W, minH = ATLAS_REGION_MIN_H, key = '') {
    if (!Array.isArray(poly) || poly.length < 3) return poly;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    poly.forEach(p => {
      x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]);
      y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]);
    });
    const w = x1 - x0, h = y1 - y0;
    if (w >= minW && h >= minH) return poly;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const tw = Math.max(w, minW), th = Math.max(h, minH);
    const rx = tw / 2, ry = th / 2;
    let hv = 2166136261;
    for (let i = 0; i < String(key || '').length; i++) {
      hv ^= String(key || '').charCodeAt(i);
      hv = Math.imul(hv, 16777619);
    }
    hv = hv >>> 0;
    const ph1 = (hv % 6283) / 1000, ph2 = ((hv >>> 8) % 6283) / 1000;
    const ph3 = ((hv >>> 16) % 6283) / 1000;
    const raw = [];
    let nx0 = Infinity, ny0 = Infinity, nx1 = -Infinity, ny1 = -Infinity;
    for (let i = 0; i < 48; i++) {
      const a = Math.PI * 2 * i / 48;
      const f = 1 + 0.10 * Math.sin(3 * a + ph1) + 0.06 * Math.sin(5 * a + ph2)
        + 0.03 * Math.sin(7 * a + ph3);
      const x = cx + Math.cos(a) * rx * f, y = cy + Math.sin(a) * ry * f;
      raw.push([x, y]);
      nx0 = Math.min(nx0, x); nx1 = Math.max(nx1, x);
      ny0 = Math.min(ny0, y); ny1 = Math.max(ny1, y);
    }
    const rw = nx1 - nx0 || 1, rh = ny1 - ny0 || 1;
    const rcx = (nx0 + nx1) / 2, rcy = (ny0 + ny1) / 2;
    const pts = raw.map(p => [
      cx + (p[0] - rcx) * tw / rw,
      cy + (p[1] - rcy) * th / rh
    ]);
    return atlas2dHull(pts.concat(poly.map(p => [p[0], p[1]])));
  }
  // 区域边界圆角：只圆凸顶点，曲线经过原顶点并向外微凸（包含原多边形，
  // 不切掉区块内节点）；圆角后的多边形就是渲染、描边、重叠与包含检测共用的唯一几何。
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
  /** 区域名的「正居中」锚点（世界坐标 0–100）。
      优先用包围盒中心：它才是视觉上的正中，面积质心会被宽的一侧拉偏；
      包围盒中心落在面外（凹形）时退回面积质心；都不可用返回 null。 */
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
  function atlas2dConvex(poly) {
    if (!poly || poly.length < 3) return false;
    let sign = 0;
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length], c = poly[(i + 2) % poly.length];
      const cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
      if (Math.abs(cr) < 1e-9) continue;
      const s = cr > 0 ? 1 : -1;
      if (!sign) sign = s; else if (s !== sign) return false;
    }
    return true;
  }
  // 两凸多边形求交（Sutherland–Hodgman），用于给兄弟区域挖重叠洞
  function atlas2dIntersect(subject, clip) {
    if (!subject || !clip || subject.length < 3 || clip.length < 3) return [];
    const hull = atlas2dArea(clip) < 0 ? clip.slice().reverse() : clip;
    let out = subject.slice();
    for (let i = 0; i < hull.length && out.length >= 3; i++) {
      const a = hull[i], b = hull[(i + 1) % hull.length];
      const side = p => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
      const next = [];
      for (let j = 0; j < out.length; j++) {
        const cur = out[j], prev = out[(j + out.length - 1) % out.length];
        const sc = side(cur), sp = side(prev);
        if (sc >= 0) {
          if (sp < 0) {
            const t = sp / (sp - sc);
            next.push([prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t]);
          }
          next.push(cur);
        } else if (sp >= 0) {
          const t = sp / (sp - sc);
          next.push([prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t]);
        }
      }
      out = next;
    }
    return out;
  }

  /* ---------- 主图双尺度：stamp 策略 / 区域面积口径 ---------- */
  const ATLAS_STAMP_POLICIES = ['all', 'landmarks', 'containers', 'none'];
  const ATLAS_REGION_SIZINGS = ['stamp-count', 'extent', 'content', 'authored'];
  // all 是完整回退：主图保持双尺度之前的全部行为（L3/L4 自动配图、嵌套 L3 可见、区域铺满父级）
  function atlasStampPolicy() {
    return ATLAS_STAMP_POLICIES.includes(ATLAS.stampPolicy) ? ATLAS.stampPolicy : 'landmarks';
  }
  function atlasMainIsLegacy() { return atlasStampPolicy() === 'all'; }
  // 区域面积口径单独一个开关；all 下没显式写时沿用旧的「按素材内容撑开」
  function atlasRegionSizing() {
    return ATLAS_REGION_SIZINGS.includes(ATLAS.regionSizing) ? ATLAS.regionSizing
      : (atlasMainIsLegacy() ? 'content' : 'stamp-count');
  }
  function atlasMaxPerRegion() {
    const v = ATLAS.maxPerRegion;
    return typeof v === 'number' && isFinite(v) && v >= 0 ? Math.floor(v) : 2;
  }

  /** 主图 stamp 决策：给每个节点定 mainStamp = 'explicit' | 'auto' | null。
      显式 atlas.stamps[].attach 永远优先，任何层级都画；
      自动配图按 stampPolicy：
        all        改动前的行为——L3/L4 等一律尝试自动配图；
        landmarks  只给 L3 根（没有 L3 祖先；attrs.mainStamp 可强制），同一 L2 下与显式合计最多 maxPerRegion 张；
        containers 只给有下辖的 L3 根，上限同上；
        none       不自动配图，只画标记。
      上限内的优先级：rank 1 → 有下辖 → first_ch 更早 → place.id 稳定排序。 */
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

  /** 辖区半径：只看这片区域里有几个可见的 L3 根地标，不看 stamp 画多大。
      r(n) = clamp(base + step × √n, min, max)；extent 口径下 attrs.extent 顶替 n。 */
  function atlasRegionRadiusOf(place, n) {
    const R = Object.assign({ base: 3.2, step: 1.6, min: 3.2, max: 14 }, ATLAS.regionRadius || {});
    let count = Math.max(0, n);
    const ext = place && place.attrs && place.attrs.extent;
    if (atlasRegionSizing() === 'extent' && typeof ext === 'number' && ext > 0) count = ext;
    const r = atlasNum(R.base, 3.2) + atlasNum(R.step, 1.6) * Math.sqrt(count);
    return Math.max(atlasNum(R.min, 3.2), Math.min(atlasNum(R.max, 14), r));
  }

  function buildAtlasRegions(allNodes, authored) {
    const sizing = atlasRegionSizing();
    if (sizing !== 'content') return buildAtlasRegionsByLandmarks(allNodes, authored, sizing);
    const containers = new Map();
    const touch = place => {
      if (!containers.has(place.id)) {
        containers.set(place.id, {
          place, points: [], kernels: [], level: placeLevel(place), count: 0, maxW: 0
        });
      }
      return containers.get(place.id);
    };
    const collectAncestors = pid => atlas2dAncestorChain(pid)
      .filter(p => { const lv = placeLevel(p); return lv === 1 || lv === 2; });
    allNodes.forEach(n => {
      // 容器面不仅包住节点坐标，还要包住该节点建筑的可见外框，
      // 否则城楼/岛石会从所属区块的边缘探出去。
      const fp = n._fp;
      const pts = [[n.x, n.y]];
      if (fp) {
        const hw = fp.w / 2 + 0.4, h = fp.h + 0.3;
        pts.push([n.x - hw, n.y], [n.x + hw, n.y]);
        pts.push([n.x - hw, n.y - h], [n.x + hw, n.y - h], [n.x, n.y - h]);
        // 岛屿等素材的锚点不在底边，图会向下探出一截，容器面也要跟着包住
        const down = fp.h * 0.25;
        pts.push([n.x - hw, n.y + down], [n.x + hw, n.y + down]);
      }
      // 素材核：像素场生成区块面时，每个地点按自己的素材宽度撑开一块
      const kernel = { x: n.x, y: n.y, r: fp ? fp.w * 0.5 + 0.25 : 1.2 };
      collectAncestors(n.id).forEach(p => {
        const c = touch(p);
        pts.forEach(q => c.points.push(q));
        c.kernels.push(kernel);
        c.count += 1;
        c.maxW = Math.max(c.maxW, fp ? fp.w : 1.6);
      });
    });
    const regions = [];
    const byPlace = new Map();
    authored.forEach(r => {
      if (!r.layer || !placeById.has(r.layer)) return;
      const place = placeById.get(r.layer);
      const lv = placeLevel(place);
      if (lv !== 1 && lv !== 2) return;
      const reg = Object.assign({}, r, { level: lv, derived: false });
      // L1 的面积就是底形，沿用数据里的手绘轮廓；缺轮廓时按子级包络补一个。
      // L2 不在这里定形状，交给下面的像素场生成器。
      if (lv === 1 && (!Array.isArray(r.polygon) || r.polygon.length < 3)) {
        const c = touch(place);
        const hull = atlas2dBufferedHull(c.points, atlas2dRegionMargin(c));
        if (hull.length >= 3) {
          reg.derived = true;
          reg.polygon = hull;
        }
      }
      regions.push(reg);
      byPlace.set(r.layer, reg);
      touch(place);
    });
    containers.forEach((c, pid) => {
      if (byPlace.has(pid) || !c.points.length) return;
      // 只放了一个节点的 L2（邻国、单点州）不生成子区域水洗：它们只是地图上的
      // 上下文节点，不是需要独立色块的下级行政区。否则大陆层会挤出一堆孤立色块。
      if (c.level === 2 && c.kernels.length < 2) return;
      const branch = c.place.branch || '';
      const shape = branch === 'ocean' ? 'sea' : branch === 'realm' ? 'void' : 'land';
      const reg = {
        id: 'r_auto_' + pid, name: c.place.name, layer: pid, level: c.level,
        shape, derived: true, polygon: null
      };
      if (c.level === 1) {
        const hull = atlas2dBufferedHull(c.points, atlas2dRegionMargin(c));
        if (hull.length < 3) return;
        reg.polygon = hull;
      }
      regions.push(reg);
      byPlace.set(pid, reg);
    });
    const depthOf = reg => atlas2dAncestorChain(reg.layer).length;
    regions.sort((a, b) => depthOf(a) - depthOf(b) || (a.level || 1) - (b.level || 1));
    regions.forEach(r => {
      const parentPlace = atlas2dAncestorChain(r.layer).slice(1).find(p => byPlace.has(p.id));
      if (parentPlace) r.parentId = byPlace.get(parentPlace.id).id;
    });

    // ——— L2 区块面：像素场生成 ———
    // 每个子地点的素材核在网格上竞争归属：同级严格互斥（没有交集可挖），
    // 形状跟着子地点的分布走（该凹就凹），并且只在自己的父级轮廓内取格。
    const byRegId = new Map(regions.map(r => [r.id, r]));
    const surfaceGrid = ATLAS_SURFACE_GRID;
    const RB = atlas2dRegionWorld(allNodes, authored);
    const SGRID = { grid: surfaceGrid, bounds: RB, gx: RB.gx, gy: RB.gy };
    const surfaceMasks = new Map();
    const groups = new Map();
    regions.forEach(r => {
      if ((r.level || 1) !== 2) return;
      const c = containers.get(r.layer);
      if (!c || !c.kernels.length) return;
      const key = r.parentId || '@root';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({ reg: r, c });
    });
    const groupKeys = Array.from(groups.keys()).sort((a, b) => {
      if (a === '@root') return -1;
      if (b === '@root') return 1;
      return depthOf(byRegId.get(a) || { layer: a }) - depthOf(byRegId.get(b) || { layer: b });
    });
    groupKeys.forEach(key => {
      const parent = byRegId.get(key);
      const items = groups.get(key).map(({ reg, c }) => ({
        id: reg.id,
        kernels: c.kernels,
        clip: parent && parent.polygon ? parent.polygon : null
      }));
      const got = atlas2dSurfaceMasks(items, Object.assign({ spread: 1.12 }, SGRID));
      got.forEach((mask, id) => {
        surfaceMasks.set(id, mask);
        // 先按自身份额出一个初版轮廓，供下一层子区域当裁剪边界用
        const s = atlas2dSurfaceFromMask(mask, SGRID);
        if (!s) return;
        const reg = byRegId.get(id);
        if (!reg) return;
        reg.polygon = s.polygon;
        reg.holes = s.holes;
        reg.parts = s.parts;
        reg.derived = true;
        reg.surface = true;
      });
    });
    // 自深向浅合并：父级辖域并入所有子区域的格，父子才是真包裹
    regions.slice().sort((a, b) => depthOf(b) - depthOf(a)).forEach(r => {
      const mask = surfaceMasks.get(r.id);
      if (!mask) return;
      regions.forEach(k => {
        if (k.parentId !== r.id) return;
        const cm = surfaceMasks.get(k.id);
        if (!cm) return;
        for (let g = 0; g < mask.length; g++) if (cm[g]) mask[g] = 1;
      });
      const got = atlas2dSurfaceFromMask(mask, SGRID);
      if (got && got.polygon && got.polygon.length >= 3) {
        r.polygon = got.polygon;
        r.holes = got.holes;
        r.parts = got.parts;
        r.derived = true;
        r.surface = true;
      } else {
        // 没有核或太小：退回凸包，保证不会出现空区块
        const c = containers.get(r.layer);
        const hull = c ? atlas2dBufferedHull(c.points, atlas2dRegionMargin(c)) : [];
        if (hull.length >= 3) { r.polygon = hull; r.derived = true; }
      }
    });
    // 像素场已经保证同级互斥；这里只兜底「退回凸包」的那几个区域。
    const sib = new Map();
    regions.forEach(r => {
      if (r.surface || !r.parentId || !r.polygon || r.polygon.length < 3) return;
      if (!sib.has(r.parentId)) sib.set(r.parentId, []);
      sib.get(r.parentId).push(r);
    });
    sib.forEach(list => {
      if (list.length < 2) return;
      for (let i = 0; i < list.length; i++) {
        for (let j = i + 1; j < list.length; j++) {
          const a = list[i], b = list[j];
          if (b.surface) continue;
          if (!atlas2dConvex(a.polygon) || !atlas2dConvex(b.polygon)) continue;
          const inter = atlas2dIntersect(a.polygon, b.polygon);
          if (inter.length < 3) continue;
          const areaA = Math.abs(atlas2dArea(a.polygon));
          const areaB = Math.abs(atlas2dArea(b.polygon));
          const ia = Math.abs(atlas2dArea(inter));
          if (ia < Math.min(areaA, areaB) * 0.008) continue;
          if (ia > Math.min(areaA, areaB) * 0.5) {
            // 一方基本落在另一方里面（典型：内海被外星海包住）：
            // 把小区整块挖成大区的洞，形成真正的嵌套，不再让两片色块压在一起。
            const small = areaA <= areaB ? a : b;
            const large = small === a ? b : a;
            large.holes = large.holes || [];
            large.holes.push(small.polygon);
          } else {
            // 只是边缘相交：两边各挖掉交集，交界处只剩一条共用边线
            a.holes = a.holes || []; a.holes.push(inter);
            b.holes = b.holes || []; b.holes.push(inter);
          }
        }
      }
    });
    return regions;
  }

  /* ---------- 区域面：按可见 L3 根地标推导（stamp-count / extent / authored） ----------
     素材大小 ≠ 辖区大小：stamp.w 只是画布视觉宽度，不进 kernel.r。
     1. 每个区域的地标各出一个核，半径统一取 r(n)；像素场只在 r(n) 内取格，
        超出半径的格子留空，归父级底图/水洗——区域不再铺满父级。
     2. 同级区域仍按加权 Voronoi 竞争，格集天然不相交；父级并子级后外扩 regionPadding，
        再裁回自己的地盘，外扩也不会压到兄弟。
     3. 没有地标、子级也都没有面的 L2 不生成面，只留区域名/标记。
     4. 派生的 L1 取子 L2 区域并集（节点外框只做兜底），不再包所有素材外框。 */
  /* ---------- 自由画布：像素场世界范围（内容全在 0–100 时保持旧参数） ---------- */
  function atlas2dRegionWorld(allNodes, authored) {
    const G = ATLAS_SURFACE_GRID;
    const base = { x0: 0, y0: 0, x1: 100, y1: 100, gx: G, gy: G };
    let minX = 0, minY = 0, maxX = 100, maxY = 100, outside = false;
    const add = (x, y, mark = true) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      // 只有源坐标越界才算自由画布；素材足迹会自然越出 0–100 一点，不能改变已有书的网格
      if (mark && (x < 0 || x > 100 || y < 0 || y > 100)) outside = true;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    };
    (allNodes || []).forEach(n => {
      add(n.x, n.y);
      const fp = n._fp;
      if (fp) {
        add(n.x - fp.w / 2 - 0.4, n.y - fp.h - 0.3, false);
        add(n.x + fp.w / 2 + 0.4, n.y + fp.h * 0.25, false);
      }
    });
    (authored || []).forEach(r => {
      (r.polygon || []).forEach(p => add(p[0], p[1]));
      if (Array.isArray(r.label_at)) add(r.label_at[0], r.label_at[1]);
    });
    if (!outside) return base;
    // 只向越界的那一侧扩：内容 + 区域半径上限 + 外扩余量，网格密度保持约 0.667 世界单位/格
    const R = Object.assign({ base: 3.2, step: 1.6, min: 3.2, max: 14 }, ATLAS.regionRadius || {});
    const margin = Math.max(4, atlasNum(R.max, 14) + Math.max(0, atlasNum(ATLAS.regionPadding, 0.8)) + 2);
    const x0 = minX < 0 ? minX - margin : 0;
    const y0 = minY < 0 ? minY - margin : 0;
    const x1 = maxX > 100 ? maxX + margin : 100;
    const y1 = maxY > 100 ? maxY + margin : 100;
    return {
      x0, y0, x1, y1,
      gx: Math.max(G, Math.min(360, Math.round(G * (x1 - x0) / 100))),
      gy: Math.max(G, Math.min(360, Math.round(G * (y1 - y0) / 100))),
    };
  }

  function buildAtlasRegionsByLandmarks(allNodes, authored, sizing) {
    const G = ATLAS_SURFACE_GRID;
    const padding = Math.max(0, atlasNum(ATLAS.regionPadding, 0.8));
    const RB = atlas2dRegionWorld(allNodes, authored);
    const GRID = { grid: G, bounds: RB, gx: RB.gx, gy: RB.gy };
    const CANVAS = [[RB.x0, RB.y0], [RB.x1, RB.y0], [RB.x1, RB.y1], [RB.x0, RB.y1]];
    const regions = [];
    const byPlace = new Map();
    const shapeOf = place => place.branch === 'ocean' ? 'sea' : place.branch === 'realm' ? 'void' : 'land';
    const chainOf = id => atlas2dAncestorChain(id);
    const depthOf = pid => chainOf(pid).length;
    const l1Of = id => chainOf(id).find(p => placeLevel(p) === 1) || null;
    const push = (map, key, v) => { if (!map.has(key)) map.set(key, []); map.get(key).push(v); };
    // L2 place id → 直接归属它的地标（嵌套在子 L2 里的不算）；L1 place id → 子树节点坐标
    const landmarks = new Map();
    const l1Points = new Map();
    allNodes.forEach(n => {
      if (placeLevel(n.ref) === 3 && n.landmark && !n.mainHidden) {
        const owner = chainOf(n.id).find(p => placeLevel(p) === 2);
        // 核放在素材的视觉中心而不是落脚点：建筑向上长，放在脚底会让楼顶探出辖区
        if (owner) push(landmarks, owner.id, n._fp ? [n.x, n.y - n._fp.h * 0.28] : [n.x, n.y]);
      }
      const l1 = l1Of(n.id);
      if (!l1) return;
      push(l1Points, l1.id, [n.x, n.y]);
    });

    authored.forEach(r => {
      if (!r.layer || !placeById.has(r.layer)) return;
      const lv = placeLevel(placeById.get(r.layer));
      if (lv !== 1 && lv !== 2) return;
      const reg = Object.assign({}, r, { level: lv, derived: false });
      regions.push(reg);
      byPlace.set(r.layer, reg);
    });
    // 有地标的 L2 及其 L2 祖先先立一个区域壳子（有了面才进 regions）：父级面 = 自身 ∪ 子级并集
    const ensure = pid => {
      if (byPlace.has(pid)) return byPlace.get(pid);
      const place = placeById.get(pid);
      const reg = { id: 'r_auto_' + pid, name: place.name, layer: pid, level: 2,
        shape: shapeOf(place), derived: true, surface: true, polygon: null };
      byPlace.set(pid, reg);
      return reg;
    };
    if (sizing !== 'authored') {
      landmarks.forEach((_, pid) => {
        ensure(pid);
        chainOf(pid).slice(1).forEach(p => { if (placeLevel(p) === 2) ensure(p.id); });
      });
    }
    const parentOf = pid => chainOf(pid).slice(1).map(p => byPlace.get(p.id)).find(Boolean) || null;
    const finalMasks = new Map();
    const byRegId = new Map();

    if (sizing !== 'authored') {
      // 同一个父级下的 L2 一组：组内按加权 Voronoi 竞争
      const groups = new Map();
      landmarks.forEach((pts, pid) => {
        const radius = atlasRegionRadiusOf(placeById.get(pid), pts.length);
        const parent = parentOf(pid);
        // 只有手写的 L1 轮廓当裁剪边界：派生父级的面要等子级算完才有
        const parentClip = parent && parent.level === 1 && !parent.derived && Array.isArray(parent.polygon) &&
          parent.polygon.length >= 3 ? parent.polygon : null;
        const reg = byPlace.get(pid);
        byRegId.set(reg.id, reg);
        // 作者手写的 L2 轮廓当上限：面仍由地标半径决定，只是不超出作者画的范围
        const ownClip = !reg.derived && Array.isArray(reg.polygon) && reg.polygon.length >= 3 ? reg.polygon : null;
        push(groups, parent, { id: reg.id, parentClip, ownClip, radius,
          kernels: pts.map(([x, y]) => ({ x, y, r: radius })) });
      });
      Array.from(groups.keys()).sort((a, b) => {
        if (!a) return -1;
        if (!b) return 1;
        return depthOf(a.layer) - depthOf(b.layer);
      }).forEach(key => {
        const items = groups.get(key);
        // 辖域：只在地标周围 r(n) 内取格
        const shape = it => ({ id: it.id, kernels: it.kernels, maxDistance: it.radius });
        // 地盘：同级加权 Voronoi 铺满（有手写 L1 就裁进去），父级外扩子级后不许越过它
        const territory = atlas2dSurfaceMasks(
          items.map(it => ({ id: it.id, kernels: it.kernels, clip: it.parentClip || CANVAS })), GRID);
        // 先按作者手写的本级轮廓收紧；地标根本不在手写轮廓里时（作者画错或后来挪了节点）
        // 退回只按半径取格，以地标为准。
        const capped = atlas2dSurfaceMasks(
          items.map(it => Object.assign(shape(it), { clip: it.ownClip || it.parentClip || null })), GRID);
        const loose = atlas2dSurfaceMasks(
          items.map(it => Object.assign(shape(it), { clip: it.parentClip || null })), GRID);
        items.forEach(it => {
          const mask = capped.get(it.id) || loose.get(it.id);
          if (!mask) return;
          finalMasks.set(it.id, mask);
          const reg = byRegId.get(it.id);
          reg._territory = territory.get(it.id) || null;
        });
      });
    }

    // 自深向浅合并：父级 = 自身 ∪ 子级并集，外扩 padding 后裁回地盘
    const kidsOf = new Map();
    byPlace.forEach(reg => {
      if (reg.level !== 2) return;
      reg._depth = depthOf(reg.layer);
      byRegId.set(reg.id, reg);
      const parent = parentOf(reg.layer);
      if (parent) push(kidsOf, parent.id, reg);
    });
    Array.from(byPlace.values()).filter(r => r.level === 2)
      .sort((a, b) => b._depth - a._depth)
      .forEach(reg => {
        // 作者手写的本级轮廓（合并过程中 reg.polygon 还没被派生面覆盖）
        const authoredPoly = !reg.derived && Array.isArray(reg.polygon) && reg.polygon.length >= 3;
        let mask = finalMasks.get(reg.id) || null;
        let hasKid = false;
        (kidsOf.get(reg.id) || []).forEach(k => {
          const km = finalMasks.get(k.id);
          if (!km) return;
          hasKid = true;
          mask = atlas2dMaskUnion(mask || new Uint8Array(RB.gx * RB.gy), km);
        });
        // 没有地标、子级也都没有面：不生成区域面
        if (!mask || !atlas2dMaskCount(mask)) { finalMasks.delete(reg.id); return; }
        if (hasKid) mask = atlas2dMaskDilate(mask, G, padding, GRID);
        if (reg._territory) {
          const cut = atlas2dMaskIntersect(mask.slice(), reg._territory);
          if (atlas2dMaskCount(cut)) mask = cut;
          // 整块落在父级手写轮廓之外：作者专门画了这块 L2，就以它为准，渲染时不再按父级裁
          else if (authoredPoly) reg.cap = 'authored';
        }
        const s = atlas2dSurfaceFromMask(mask, GRID);
        if (!s || !s.polygon || s.polygon.length < 3) { finalMasks.delete(reg.id); return; }
        finalMasks.set(reg.id, mask);
        reg.polygon = s.polygon;
        reg.holes = s.holes;
        reg.parts = s.parts;
        reg.derived = true;
        reg.surface = true;
        if (!regions.includes(reg)) regions.push(reg);
      });

    // L1：手写轮廓保留；派生的只用子树节点坐标凸包，不把素材外框/子 L2 面撑进去，
    // 否则大素材的凸包会把相邻 L1 区块顶在一起。
    l1Points.forEach((pts, pid) => {
      let reg = byPlace.get(pid);
      if (reg && Array.isArray(reg.polygon) && reg.polygon.length >= 3) return;
      if (!reg) {
        const place = placeById.get(pid);
        reg = { id: 'r_auto_' + pid, name: place.name, layer: pid, level: 1,
          shape: shapeOf(place), derived: true, surface: true, polygon: null };
        byPlace.set(pid, reg);
      }
      const hull = atlasEnsureMinSize(atlasRoundPolygon(
        atlas2dBufferedHull(pts, atlas2dRegionMargin({ level: 1 })),
        ATLAS_REGION_ROUND_RADIUS), ATLAS_REGION_MIN_W, ATLAS_REGION_MIN_H, pid);
      if (hull.length < 3) return;
      reg.polygon = hull;
      if (!regions.includes(reg)) regions.push(reg);
    });

    const listed = new Map(regions.map(r => [r.layer, r]));
    regions.forEach(r => {
      const parentPlace = chainOf(r.layer).slice(1).find(p => listed.has(p.id));
      if (parentPlace) r.parentId = listed.get(parentPlace.id).id;
      delete r._depth;
      delete r._territory;
    });
    regions.sort((a, b) => depthOf(a.layer) - depthOf(b.layer) || (a.level || 1) - (b.level || 1));
    return regions;
  }
  // 势力面没有节点时，用所属地点的节点坐标算一个外扩凸包；只有一个点时给一个小方块。
  function politicalHull(ids, nodes) {
    const pts = (nodes || []).filter(n => (ids || []).includes(n.id)).map(n => [n.x, n.y]);
    if (!pts.length) return [];
    if (pts.length === 1) {
      const [x, y] = pts[0], r = 2.4;
      return [[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r]];
    }
    if (pts.length === 2) {
      const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
      const pad = 2.2;
      return [[Math.min(...xs) - pad, Math.min(...ys) - pad],
              [Math.max(...xs) + pad, Math.min(...ys) - pad],
              [Math.max(...xs) + pad, Math.max(...ys) + pad],
              [Math.min(...xs) - pad, Math.max(...ys) + pad]];
    }
    const sorted = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [], upper = [];
    sorted.forEach(p => {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop();
      lower.push(p);
    });
    for (let i = sorted.length - 1; i >= 0; i--) {
      const p = sorted[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop();
      upper.push(p);
    }
    const hull = lower.slice(0, -1).concat(upper.slice(0, -1));
    if (hull.length < 3) return [];
    const cx = hull.reduce((s, p) => s + p[0], 0) / hull.length;
    const cy = hull.reduce((s, p) => s + p[1], 0) / hull.length;
    return hull.map(([x, y]) => {
      const dx = x - cx, dy = y - cy, d = Math.hypot(dx, dy) || 1;
      return [x + dx / d * 2.2, y + dy / d * 2.2];
    });
  }

  function politicalCenter(poly) {
    if (!poly || !poly.length) return null;
    return [poly.reduce((s, p) => s + p[0], 0) / poly.length,
            poly.reduce((s, p) => s + p[1], 0) / poly.length];
  }

  /** 势力名锚点：默认取多边形顶点中心；若会压住区域名/地点名，就在同一条
      中轴线上上下找最近的空位。位置在模型构建时一次算定，不随缩放改变。 */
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
      // 层级语义：level 是地理类型，不是 parent 深度。l3Depth 数的是往上有几个 L3 祖先，
      // 为 0 的 L3 才是「L3 根」——主图只认它，嵌套 L3 只进父级的局部图。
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
    // 避让约束：节点只允许留在自己所属的区块内。有手写区块且原始坐标在区块内时用
    // 手写多边形；其余节点用所属 L1 原始节点凸包兜底，防止被推到别的区块里。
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
      // 嵌套 L3 只存在于父级 L3 的局部图：主图不贴 stamp、不画标记、不出标签。
      // 显式 attach 了素材的例外——显式配置永远优先，要不要留由审计提示作者。
      n.mainHidden = !legacyMain && n.level === 3 && !n.landmark && n.mainStamp !== 'explicit';
    });
    // 同级建筑不重叠：把同级节点的素材框轻微推开；父子嵌套不算冲突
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
      // 画布 100x100 但显示为宽屏：竖向 1 单位约等于横向 1/3，按屏幕比例换算高度
      return { w: w + 0.3, h: w * 3.03 + 0.9 };
    };
    const foot = new Map();
    nodes.forEach(n => {
      // all 保持原口径（L3 及以上都参与）；其余策略只有主图确实贴 stamp 的节点占位，L2 岛屿也算
      if (legacyMain ? placeLevel(n.ref) < 3 : (!n.mainStamp || placeLevel(n.ref) < 2)) return;
      const f = stampWorldSize(n);
      if (f) { foot.set(n.id, f); n._fp = f; }
    });
    const chainIds = n => atlas2dAncestorChain(n.id).map(p => p.id);
    // 素材锚点在底边偏上（pivot 0.78），框心不是 y - h/2；按真实框心算，否则上下两排永远差半个框。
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
    // 第二步：对称松弛在密集簇里会互相顶住、原地打转，剩下的重叠改成
    // 「小框让大框」——只移动素材更小的那个，大步推到位，才能真的分开。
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
    // 生成画布（bounded）仍把节点夹回 0–100；自由画布（canvasMode: free）不夹取，显示与编排不受边界限制
    if (!atlasFreeCanvas()) {
      nodes.forEach(n => {
        n.x = Math.max(2, Math.min(98, n.x));
        n.y = Math.max(3, Math.min(97, n.y));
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
    (MAP_LAYOUT.regions || []).forEach(r => { if (r.layer) availLayers.add(r.layer); });
    // 当前选中层在本数据中不存在时，回退「全部」，不得整层隐藏成空
    const layerFilter = (map2dLayer === 'all' || availLayers.has(map2dLayer)) ? map2dLayer : 'all';
    // 固定底形 + 节点局部鼓包：节点都在底形内时结果与底形逐点一致
    const effectiveAuthored = authoredRegions.map(r => atlasRegionWithLocalBulges(r, nodes));
    let regions = buildAtlasRegions(nodes, effectiveAuthored);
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
    // 势力面是叠加层：layer/layers 指向地理层，不参与 places.parent 的层级计算。
    const political = (MAP_LAYOUT.political_regions || []).map((pr, i) => {
      const layers = Array.isArray(pr.layers) ? pr.layers : (pr.layer ? [pr.layer] : []);
      if (layerFilter !== 'all' && layers.length && !layers.includes(layerFilter)) return null;
      const polygon = (Array.isArray(pr.polygon) && pr.polygon.length >= 3)
        ? pr.polygon : politicalHull(pr.places || [], nodes);
      if (polygon.length < 3) return null;
      const org = byId.get(pr.org);
      const name = pr.name || (org && org.name) || '未命名势力';
      return {
        id: pr.id || ('pr_' + i), org: pr.org,
        name,
        layer: pr.layer, layers: pr.layers,
        color: pr.color || POLITICAL_PALETTE[i % POLITICAL_PALETTE.length],
        opacity: typeof pr.opacity === 'number' ? pr.opacity : 0.16,
        polygon, label_at: pr.label_at || politicalLabelAnchor(polygon, name, regions, visibleNodes),
        places: pr.places || []
      };
    }).filter(Boolean);
    return {
      nodes: visibleNodes, edges, regions, political, unknown: [], sat: null,
      map2d: true, fallback: null, terrain: MAP_LAYOUT.terrain || null, routes
    };
  }

  /* ---------- 拓扑：places.parent 层级树（次要视图，不做美化） ---------- */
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
    const eps = 0.01;
    return ext.minX < -eps || ext.minY < -eps || ext.maxX > 100 + eps || ext.maxY > 100 + eps;
  }
  function map2dContentOutside(model) {
    // 以源坐标为准：派生区域面/素材足迹会自然越出 0–100 一点，不算内容越界，
    // 保证已有书在 0–100 内时取景与改动前逐像素一致。
    return ((model && model.nodes) || []).some(n => !n.unknown
      && (!Number.isFinite(n.x) || !Number.isFinite(n.y)
          || n.x < -0.01 || n.x > 100.01 || n.y < -0.01 || n.y > 100.01));
  }
  // 布局原始数据里是否有坐标超出 0–100（编排导出时据此自动写 canvasMode: "free"）
  function map2dLayoutOutside(layout) {
    if (!layout) return false;
    let out = false;
    const chk = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (x < -0.01 || x > 100.01 || y < -0.01 || y > 100.01) out = true;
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
  function mapFit() {
    const stage = document.getElementById('mapStage');
    if (!stage || !mapModel || (!mapModel.nodes.length && !(mapModel.regions && mapModel.regions.length))) {
      mapView = { x: 0, y: 0, k: 1, kx: 1, ky: 1, fitKx: 1, fitKy: 1 };
      return;
    }
    const rect = stage.getBoundingClientRect();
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
      // 2D 示意：默认把 map_layout 的 0–100 直接映射到底图矩形，全出血。
      // 单层视图则按该层节点包围盒取景，否则 55 个节点缩在画布角落像没加载。
      const baseKx = rect.width / 100, baseKy = rect.height / 100;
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
          // 自由画布：取「0–100 生成画布 ∪ 全部内容」的并集，按原横纵比例整体适配到舞台内
          const x0 = Math.min(0, ext.minX), y0 = Math.min(0, ext.minY);
          const x1 = Math.max(100, ext.maxX), y1 = Math.max(100, ext.maxY);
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
    const el = document.getElementById('mapZoomValue');
    if (!el) return;
    const pct = Math.round(mapZoomScale() * 100);
    el.textContent = pct + '%';
    el.title = `当前缩放 ${pct}% · 点击恢复到 100%`;
  }
  function mapLabelScale() {
    const z = mapZoomScale();
    return z >= 1 ? Math.min(1.8, Math.pow(z, 0.6)) : 1;
  }
  function mToScreen(n) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: n.x * kx + mapView.x, y: n.y * ky + mapView.y };
  }
  /** 地图缩放的唯一入口：倍数作用于「适配比例」，不作用于像素。
      两个坑：
      1. 用绝对像素上限（如 6）会让宽屏上的 fitKx（= width/100）一开局就超过上限，
         滚轮往上反而变小 —— 1900px 宽时最大只能到 6/19 ≈ 32%。
      2. kx/ky 必须乘同一倍数。分别夹取会让一方先触顶，地图宽高比失衡被拉伸。
      (ax, ay) 是缩放锚点（画布坐标），鼠标滚轮传鼠标位置，按钮传画布中心。 */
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
        : '层级/拓扑位置，仅用于避让';
      drawMapTooltip(ctx, `${n.name} · ${extra}`);
    }
  }

  // 单文件形态没有懒加载 refreshMapData 的时机，初始化时也恢复一次本地保存的编排。
  if (MAP_LAYOUT) mapRestoreSavedLayout();

