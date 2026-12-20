/* Novel Atlas viewer · 区块面生成器
   职责：把「一组子地点的素材外壳」变成贴合分布、同父区域互斥的区域轮廓。

   做法是像素场，不是解析几何：
   1. 每个子地点是一个核：位置取节点，半径由它自己的素材宽度决定。
      画布纵向被压到约 1/3，所以核在视觉上是圆、在世界坐标里是竖椭圆。
   2. 网格上每格归给「距离 / 半径」最小的核，比值超过 spread 的格算空白。
      同父区域一起竞争，格集天然不相交，没有交集可挖、也不会两条边界互穿。
   3. 逐区域取格集边界，连成环，再 Chaikin 平滑成手绘感轮廓。

   输出仍是 { polygon, holes }，渲染层不需要知道它是怎么长出来的。 */

  const ATLAS_SURFACE_GRID = 150;
  // 世界 y 的 1 单位在屏幕上只有 x 的 1/3，核的视觉圆在世界坐标里是竖椭圆
  const ATLAS_SURFACE_ASPECT = 3;

  // 像素场网格参数：默认沿用 0–100 生成画布、G×G 方格；传入 bounds 与 gx/gy 时
  // 把网格铺到更大的世界矩形（自由画布下内容拖出 0–100 后，区域面仍要跟过去）。
  function atlas2dSurfaceGrid(o, G) {
    const b = (o && o.bounds) || null;
    const x0 = b && isFinite(b.x0) ? b.x0 : 0;
    const y0 = b && isFinite(b.y0) ? b.y0 : 0;
    const x1 = b && isFinite(b.x1) ? b.x1 : 100;
    const y1 = b && isFinite(b.y1) ? b.y1 : 100;
    const gx = (o && o.gx) || G;
    const gy = (o && o.gy) || G;
    return { x0, y0, x1, y1, gx, gy, cellX: (x1 - x0) / gx, cellY: (y1 - y0) / gy };
  }

  // 在前景格与空白格之间收集有向边（顺时针绕前景），用于连成闭合环。
  function atlas2dSurfaceEdges(mask, gx, gy) {
    const key = (i, j) => j * (gx + 1) + i;
    const map = new Map();
    const push = (i0, j0, i1, j1) => {
      const k = key(i0, j0);
      if (!map.has(k)) map.set(k, []);
      map.get(k).push({ to: key(i1, j1), dx: i1 - i0, dy: j1 - j0 });
    };
    for (let j = 0; j < gy; j++) {
      for (let i = 0; i < gx; i++) {
        if (!mask[j * gx + i]) continue;
        if (!(j > 0 && mask[(j - 1) * gx + i])) push(i, j, i + 1, j);
        if (!(i < gx - 1 && mask[j * gx + i + 1])) push(i + 1, j, i + 1, j + 1);
        if (!(j < gy - 1 && mask[(j + 1) * gx + i])) push(i + 1, j + 1, i, j + 1);
        if (!(i > 0 && mask[j * gx + i - 1])) push(i, j + 1, i, j);
      }
    }
    return map;
  }

  // 把有向边首尾相接成环；顶点处有多条出边时（对角相接）优先右转。
  function atlas2dSurfaceLoops(mask, gx, gy) {
    const edges = atlas2dSurfaceEdges(mask, gx, gy);
    const used = new Set();
    const loops = [];
    const turn = (inDx, inDy, dx, dy) => {
      const a = Math.atan2(dy, dx) - Math.atan2(inDy, inDx);
      let t = a;
      while (t <= -Math.PI) t += Math.PI * 2;
      while (t > Math.PI) t -= Math.PI * 2;
      return t;
    };
    Array.from(edges.keys()).forEach(start => {
      if (used.has(start)) return;
      const loop = [];
      let cur = start, inDx = 0, inDy = 0, first = true, guard = 0;
      while (guard++ < gx * gy * 2) {
        const outs = edges.get(cur);
        if (!outs || !outs.length) break;
        let pick = null;
        for (let k = 0; k < outs.length; k++) {
          const e = outs[k];
          if (used.has(cur + '>' + e.to)) continue;
          if (first) { pick = e; break; }
          const t = turn(inDx, inDy, e.dx, e.dy);
          if (!pick || t < turn(inDx, inDy, pick.dx, pick.dy)) pick = e;
        }
        if (!pick) break;
        used.add(cur + '>' + pick.to);
        loop.push(cur);
        cur = pick.to;
        inDx = pick.dx; inDy = pick.dy;
        first = false;
        if (cur === start) break;
      }
      if (loop.length >= 4) loops.push(loop);
    });
    return loops;
  }

  // 从网格里取出的边界是一圈 90° 台阶，必须先把台阶抹掉再平滑，
  // 否则 Chaikin 只会把每个小拐角切一下，整体仍是锯齿。
  function atlas2dSurfaceSimplify(points, tol) {
    if (!points || points.length < 4) return (points || []).slice();
    const d2seg = (p, a, b) => {
      const vx = b[0] - a[0], vy = b[1] - a[1];
      const len2 = vx * vx + vy * vy;
      if (!len2) return Math.hypot(p[0] - a[0], p[1] - a[1]);
      let t = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / len2;
      t = Math.max(0, Math.min(1, t));
      return Math.hypot(p[0] - (a[0] + vx * t), p[1] - (a[1] + vy * t));
    };
    const dp = pts => {
      if (pts.length < 3) return pts.slice();
      let idx = -1, far = tol;
      for (let i = 1; i < pts.length - 1; i++) {
        const d = d2seg(pts[i], pts[0], pts[pts.length - 1]);
        if (d > far) { far = d; idx = i; }
      }
      if (idx < 0) return [pts[0], pts[pts.length - 1]];
      const left = dp(pts.slice(0, idx + 1));
      const right = dp(pts.slice(idx));
      return left.slice(0, -1).concat(right);
    };
    // 闭合环先按最远点切成两段，再各自简化
    let far = 1, best = -1;
    for (let i = 1; i < points.length; i++) {
      const d = Math.hypot(points[i][0] - points[0][0], points[i][1] - points[0][1]);
      if (d > best) { best = d; far = i; }
    }
    const a = dp(points.slice(0, far + 1));
    const b = dp(points.slice(far).concat([points[0]]));
    const out = a.slice(0, -1).concat(b.slice(0, -1));
    return out.length >= 3 ? out : points.slice();
  }

  function atlas2dSurfaceRingArea(poly) {    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return a / 2;
  }

  // 一组区域在同一张场上竞争，返回 Map<id, 掩码>
  // items: [{ id, kernels: [{x,y,r}], clip?: polygon, maxDistance?: number }]
  // opts.aspect：世界 y 的 1 单位在屏幕上等于 x 的 1/aspect（主图默认 3；局部图是正方形画布，传 1）
  // opts.bounds / gx / gy：世界矩形与网格数；不传时等价于 0–100、G×G。
  function atlas2dSurfaceMasks(items, opts) {
    const o = opts || {};
    const G = o.grid || ATLAS_SURFACE_GRID;
    const gr = atlas2dSurfaceGrid(o, G);
    const { x0, y0, gx, gy, cellX, cellY } = gr;
    const spread = o.spread || 1.1;
    const aspect = o.aspect > 0 ? o.aspect : ATLAS_SURFACE_ASPECT;
    // 有父级的组：同父区域把父级辖区瓜分干净（行政辖域本来就该铺满）；
    // 没有父级的组：只用核的势力范围，不允许铺到全图。
    const fill = o.fillParent !== false;
    // maxDistance：离「自己的核」的绝对距离上限（世界 x 单位，y 按画幅比例折算）。
    // 带它的 item 只在半径内取格，超出的格子留空，归父级底图/水洗。
    const reachOf = it => (typeof it.maxDistance === 'number' && isFinite(it.maxDistance) ? it.maxDistance : null);
    const owner = new Int16Array(gx * gy).fill(-1);
    const best = new Float32Array(gx * gy).fill(Infinity);
    // 全量扫描：瓜分父级时，远离所有核的格也得有归属，否则区块之间会留一圈空隙。
    // 带 maxDistance 时同样全量：归属必须由所有核公平竞争，半径只是之后取格时的取舍。
    const scanAll = fill || items.some(it => reachOf(it) != null);
    items.forEach((it, idx) => {
      (it.kernels || []).forEach(k => {
        const r = Math.max(0.4, k.r || 1);
        const i0 = scanAll ? 0 : Math.max(0, Math.floor((k.x - r * spread - x0) / cellX));
        const i1 = scanAll ? gx - 1 : Math.min(gx - 1, Math.ceil((k.x + r * spread - x0) / cellX));
        const j0 = scanAll ? 0 : Math.max(0, Math.floor((k.y - r * spread * aspect - y0) / cellY));
        const j1 = scanAll ? gy - 1 : Math.min(gy - 1, Math.ceil((k.y + r * spread * aspect - y0) / cellY));
        for (let j = j0; j <= j1; j++) {
          const wy = y0 + (j + 0.5) * cellY;
          const ny = (wy - k.y) / (r * aspect);
          for (let i = i0; i <= i1; i++) {
            const wx = x0 + (i + 0.5) * cellX;
            const nx = (wx - k.x) / r;
            const q = Math.hypot(nx, ny);
            const g = j * gx + i;
            // 只在「更靠近自己的核」时才换归属，同父区域因此严格互斥
            if (q < best[g]) { best[g] = q; owner[g] = idx; }
          }
        }
      });
    });
    const out = new Map();
    items.forEach((it, idx) => {
      const mask = new Uint8Array(gx * gy);
      let any = false;
      const hasClip = !!(it.clip && it.clip.length >= 3);
      const needSpread = !hasClip || !fill;
      const reach = reachOf(it);
      const kernels = it.kernels || [];
      for (let j = 0; j < gy; j++) {
        const wy = y0 + (j + 0.5) * cellY;
        for (let i = 0; i < gx; i++) {
          const g = j * gx + i;
          if (owner[g] !== idx) continue;
          // 瓜分父级时不看距离，只要求这格离自己的核最近；否则限制在核的势力范围内
          if (needSpread && reach == null && best[g] > spread) continue;
          const wx = x0 + (i + 0.5) * cellX;
          // 超出自身半径的格子留空：辖区只在地标周围成形，不铺满父级
          if (reach != null) {
            let ad = Infinity;
            for (let q = 0; q < kernels.length; q++) {
              ad = Math.min(ad, Math.hypot(wx - kernels[q].x, (wy - kernels[q].y) / aspect));
            }
            if (ad > reach) continue;
          }
          if (hasClip && !atlas2dPolyContains([wx, wy], it.clip)) continue;
          mask[g] = 1;
          any = true;
        }
      }
      if (any) out.set(it.id, mask);
    });
    return out;
  }

  // 掩码形态运算：并 / 交 / 外扩 / 计数。外扩量是世界 x 单位，y 按画幅比例放大，
  // 屏幕上仍是圆角；父级辖区 = 自身 ∪ 子级并集再外扩 regionPadding，才有「父包住子」的一圈。
  function atlas2dMaskCount(mask) {
    let n = 0;
    for (let g = 0; g < mask.length; g++) if (mask[g]) n++;
    return n;
  }
  function atlas2dMaskUnion(target, src) {
    if (!src) return target;
    for (let g = 0; g < target.length; g++) if (src[g]) target[g] = 1;
    return target;
  }
  function atlas2dMaskIntersect(target, src) {
    if (!src) { target.fill(0); return target; }
    for (let g = 0; g < target.length; g++) if (!src[g]) target[g] = 0;
    return target;
  }
  function atlas2dMaskDilate(mask, G, radius, opts) {
    const out = mask.slice();
    if (!(radius > 0)) return out;
    const { gx, gy, cellX, cellY } = atlas2dSurfaceGrid(opts, G);
    const rx = Math.max(1, Math.round(radius / cellX));
    const ry = Math.max(1, Math.round(radius * ATLAS_SURFACE_ASPECT / cellY));
    for (let j = 0; j < gy; j++) {
      for (let i = 0; i < gx; i++) {
        if (!mask[j * gx + i]) continue;
        for (let dj = -ry; dj <= ry; dj++) {
          const jj = j + dj;
          if (jj < 0 || jj >= gy) continue;
          const fy = dj / ry;
          for (let di = -rx; di <= rx; di++) {
            const ii = i + di;
            if (ii < 0 || ii >= gx) continue;
            if (di * di / (rx * rx) + fy * fy <= 1) out[jj * gx + ii] = 1;
          }
        }
      }
    }
    return out;
  }

  // 掩码 → 轮廓：可有多片（被兄弟顶开）、可带洞（内海被外海包住）
  function atlas2dSurfaceFromMask(mask, opts) {
    const o = opts || {};
    const G = o.grid || ATLAS_SURFACE_GRID;
    const { x0, y0, gx, gy, cellX, cellY } = atlas2dSurfaceGrid(o, G);
    const tol = Math.min(cellX, cellY) * 2;
    const rings = atlas2dSurfaceLoops(mask, gx, gy).map(loop => {
      const pts = loop.map(k => {
        const i = k % (gx + 1), j = Math.floor(k / (gx + 1));
        return [x0 + i * cellX, y0 + j * cellY];
      });
      return { pts: atlasChaikin(atlas2dSurfaceSimplify(pts, tol), 3), area: Math.abs(atlas2dSurfaceRingArea(pts)) };
    }).filter(r => r.pts.length >= 4);
    if (!rings.length) return null;
    // 被别的环包住就加一层深度：偶数层是外轮廓，奇数层是洞
    rings.forEach(r => {
      r.depth = 0;
      rings.forEach(other => {
        if (other !== r && other.area > r.area && atlas2dPolyContains(r.pts[0], other.pts)) r.depth++;
      });
    });
    const outers = rings.filter(r => r.depth % 2 === 0);
    if (!outers.length) return null;
    // 一个区域可能被兄弟切出好几片（某国被邻国 A、邻国 B 顶开的那种），
    // 全部保留，不能只留最大的一块，否则地图上会凭空缺一块辖区
    const parts = outers.map(outer => ({
      polygon: outer.pts,
      holes: rings.filter(r => r.depth % 2 === 1 && atlas2dPolyContains(r.pts[0], outer.pts)).map(r => r.pts)
    }));
    parts.sort((a, b) => Math.abs(atlas2dSurfaceRingArea(b.polygon)) - Math.abs(atlas2dSurfaceRingArea(a.polygon)));
    return { polygon: parts[0].polygon, holes: parts[0].holes, parts };
  }
