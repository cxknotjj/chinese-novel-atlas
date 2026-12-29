/* Novel Atlas viewer · 图谱画布与渲染
   职责：力导向布局 / 节点绘制 / 关系线 / 相机 */
  /* ================= 图谱 ================= */
  const canvas = document.getElementById('canvas');
  const ctx = canvas.getContext('2d');
  let W = 0, H = 0, DPR = Math.min(window.devicePixelRatio || 1, 2);

  /* 容器保持引用不变：其它模块通过闭包持有这些结构，
     换掉引用会让它们指向旧数据。切进度时用 buildGraphData() 原地重建。 */
  const rawNodes = [];
  const nodes = [];
  const nodeById = new Map();
  const groups = [];
  const groupAnchors = new Map();
  const links = [];
  const adj = new Map();
  let isolatedCount = 0;
  let coreCount = 0;
  let dataVersion = 0;      // 图数据重建时自增，用于失效布局子集缓存
  const GOLDEN = Math.PI * (3 - Math.sqrt(5));

  /** 确定性伪随机：[0,1)，由字符串 id 决定。
      布局不能依赖 Math.random()，否则同一本书每次打开、每张截图都不一样，
      回归测试也没法比对。用节点 id 取哈希的好处是：节点增删只影响自己，
      不会像全局种子那样把整张图的初始相位推倒重来。 */
  function hash01(s) {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return ((h >>> 0) % 1000003) / 1000003;
  }

  /** 按当前 D 重建节点与连线。
      reusePos=true 时保留同 id 节点的坐标 —— 切阅读进度只是增减节点，
      整张图重新抖成另一个形状会让人丢掉「刚才看的是哪一坨」。 */
  function buildGraphData(reusePos) {
    const prev = new Map();
    if (reusePos) nodes.forEach(n => prev.set(n.id, { x: n.x, y: n.y }));

    const fresh = D.entities.map(e => {
      const d = deg.get(e.id) || 0;
      const old = prev.get(e.id);
      return {
        id: e.id, ref: e, name: e.name,
        r: 6.8 + Math.min(d, 22) * 0.58,
        d,
        x: old ? old.x : 0, y: old ? old.y : 0,
        vx: 0, vy: 0, fixed: false,
        dimT: 0, selT: 0        // 变暗 / 选中的过渡进度，0→1 插值用
      };
    });
    rawNodes.splice(0, rawNodes.length, ...fresh);

    // 只画有关系连线的节点。孤立点没有信息量，还会把核心群挤到角落
    const visible = fresh.filter(n => n.d > 0);
    isolatedCount = fresh.length - visible.length;
    nodes.splice(0, nodes.length, ...visible);

    nodeById.clear();
    nodes.forEach(n => nodeById.set(n.id, n));

    groups.splice(0, groups.length, ...[...new Set(nodes.map(n => n.ref.group))]);
    const placed = new Set(prev.keys());
    groups.forEach((g, gi) => {
      const members = nodes.filter(n => n.ref.group === g);
      const count = members.length;

      // “其他”大多是互不相干的散点，硬塞进一个阵营会堆成一团
      if (g === '其他' || count > 42) {
        members.forEach((n, i) => {
          if (placed.has(n.id)) return;
          const a = i * GOLDEN + gi * 1.7;
          const ring = 315 + (i % 7) * 27 + (count > 42 ? 30 : 0);
          n.x = Math.cos(a) * ring * 1.12;
          n.y = Math.sin(a) * ring * 0.82;
        });
        return;
      }

      const a = (gi / Math.max(groups.length, 1)) * Math.PI * 2 - Math.PI / 2;
      const ring = 245 + Math.min(120, Math.sqrt(count) * 15);
      const cx = Math.cos(a) * ring * 1.2;
      const cy = Math.sin(a) * ring * 0.9;
      const memberR = 38 + Math.sqrt(count) * 13;
      members.forEach((n, i) => {
        if (placed.has(n.id)) return;
        const t = (i / Math.max(1, members.length)) * Math.PI * 2 + (gi % 2 ? 0.35 : 0);
        // 半径与抖动都按 id 取哈希：同一节点每次落在同一处
        const rr = memberR * (0.72 + hash01(n.id + ':r') * 0.4);
        n.x = cx + Math.cos(t) * rr + (hash01(n.id + ':x') - .5) * 12;
        n.y = cy + Math.sin(t) * rr + (hash01(n.id + ':y') - .5) * 12;
      });
    });

    groupAnchors.clear();
    groups.forEach(g => {
      const members = nodes.filter(n => n.ref.group === g);
      if (g !== '其他' && members.length > 1) {
        groupAnchors.set(g, {
          x: members.reduce((s, n) => s + n.x, 0) / members.length,
          y: members.reduce((s, n) => s + n.y, 0) / members.length
        });
      }
    });

    links.splice(0, links.length, ...D.relations.map(r => ({
      s: nodeById.get(r.s), t: nodeById.get(r.t), ref: r,
      w: r.weight || 0.5, type: r.type,
      actT: 1                  // 高亮过渡进度，初始全亮
    })).filter(l => l.s && l.t));

    adj.clear();
    links.forEach(l => {
      if (!adj.has(l.s.id)) adj.set(l.s.id, new Set());
      if (!adj.has(l.t.id)) adj.set(l.t.id, new Set());
      adj.get(l.s.id).add(l.t.id);
      adj.get(l.t.id).add(l.s.id);
    });

    coreCount = nodes.filter(n => n.ref.type === 'org' || n.d >= 3).length;
    dataVersion++;
  }
  buildGraphData(false);

  let graphScope = 'core';
  let groupFilter = '';

  function visibleNode(n) {
    if (groupFilter) return n.ref.group === groupFilter;
    if (graphScope === 'core') return n.ref.type === 'org' || n.d >= 3;
    return true;
  }
  function visibleLink(l) { return visibleNode(l.s) && visibleNode(l.t); }

  // 布局只模拟当前可见的子图：不可见节点保持原位冻结，
  // 只看单个势力时不再为整本书的节点空转。
  let simNodes = [];
  let simLinks = [];
  let simKey = null;

  function refreshSimSet() {
    const key = graphScope + '|' + groupFilter + '|' + dataVersion + '|' + nodes.length;
    if (key === simKey) return;
    simKey = key;
    simNodes = nodes.filter(visibleNode);
    const keep = new Set(simNodes);
    simLinks = links.filter(l => keep.has(l.s) && keep.has(l.t));
  }

  function ensureNodeVisible(id) {
    const n = nodeById.get(id);
    if (n && !visibleNode(n)) {
      groupFilter = '';
      graphScope = 'all';
      updateGraphTools();
    }
  }

  function updateGraphTools() {
    const core = document.getElementById('scopeCore');
    const all = document.getElementById('scopeAll');
    const sel = document.getElementById('groupFilter');
    if (!core || !all || !sel) return;
    core.textContent = `核心 ${coreCount}`;
    all.textContent = `全部 ${nodes.length}`;
    core.classList.toggle('on', graphScope === 'core');
    all.classList.toggle('on', graphScope === 'all');
    // 势力列表随数据变化：切进度后可能多出或少掉阵营，按签名重填
    if (sel.dataset.groups !== groups.join('|')) {
      sel.replaceChildren();
      const noneOpt = tplEl('tpl-map-option');
      noneOpt.value = '';
      noneOpt.textContent = '全部势力';
      sel.append(noneOpt);
      groups.forEach(g => {
        const o = tplEl('tpl-map-option');
        o.value = g;
        o.textContent = g;
        sel.append(o);
      });
      sel.dataset.groups = groups.join('|');
      if (!groups.includes(groupFilter)) groupFilter = '';   // 选中的势力已不存在
      if (!sel.dataset.bound) {
        sel.dataset.bound = '1';
        sel.addEventListener('change', () => {
          groupFilter = sel.value;
          if (groupFilter) graphScope = 'all';
          updateGraphTools();
          hoverId = hoverLink = null;
          fitView();
        });
      }
    }
    sel.value = groupFilter;
    document.getElementById('scopeCore').onclick = () => {
      graphScope = 'core'; groupFilter = ''; updateGraphTools(); fitView();
    };
    document.getElementById('scopeAll').onclick = () => {
      graphScope = 'all'; groupFilter = ''; updateGraphTools(); fitView();
    };
  }

  let view = { x: 0, y: 0, k: 1, fitK: 1 };
  let relLabelBoxes = [];
  let hoverId = null, hoverLink = null, selectId = null, alpha = 1;
  let camAnim = null;
  const ripples = [];
  let pointer = { x: 0, y: 0 };

  /* 渲染调度：静止时不再逐帧重绘。
     needsDraw 由交互/数据变化置位；animUntil 覆盖 hover、选中过渡等短动画；
     warmLeft > 0 表示布局预热还没跑完，需要持续出帧。 */
  let needsDraw = true;
  let animUntil = 0;
  let userTouched = false;      // 用户动过相机后，预热结束不再自动 fit，避免抢镜头
  let warmLeft = 0;
  let layoutWarmed = false;
  let wasSettling = false;      // 用于在布局停下的那一刻刷新缓存
  // 绘制期高频调用的小缓存：颜色混合结果、标签文字宽度
  const mixCache = new Map();
  const labelWidthCache = new Map();

  const graphStage = document.getElementById('stage');
  function graphVisible() {
    return !!graphStage && !graphStage.hidden && !document.hidden;
  }

  /* 布局缓存：按「书名 + 进度 + 节点集合」存最终坐标。
     刷新时若命中，直接落位并取景，既省掉预热也不再抖动。 */
  const LAYOUT_CACHE_PREFIX = 'novel-atlas.layout.v2.';   // v2：力分摊/软核修正后旧缓存（可能存过发散坐标）作废

  function layoutCacheKey() {
    let h = 5381;
    for (let i = 0; i < nodes.length; i++) {
      const s = nodes[i].id;
      for (let j = 0; j < s.length; j++) h = ((h << 5) + h + s.charCodeAt(j)) | 0;
    }
    return LAYOUT_CACHE_PREFIX + (document.title || 'atlas') + '#' + cutoff + '#' + nodes.length + '#' + h;
  }

  function loadLayoutCache() {
    if (!nodes.length) return false;
    let raw = null;
    try { raw = localStorage.getItem(layoutCacheKey()); } catch (e) { return false; }
    if (!raw) return false;
    let arr;
    try { arr = JSON.parse(raw); } catch (e) { return false; }
    if (!Array.isArray(arr) || arr.length !== nodes.length) return false;
    // 每条是 [id, x, y]，不能直接 new Map(arr)（那会把 x 当成键值）
    const pos = new Map();
    for (let i = 0; i < arr.length; i++) {
      const it = arr[i];
      if (!Array.isArray(it) || it.length < 3) return false;
      pos.set(it[0], { x: +it[1], y: +it[2] });
    }
    for (let i = 0; i < nodes.length; i++) {
      const p = pos.get(nodes[i].id);
      if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) return false;
      nodes[i].x = p.x; nodes[i].y = p.y;
      nodes[i].vx = nodes[i].vy = 0;
    }
    return true;
  }

  function saveLayoutCache() {
    if (!nodes.length) return;
    const pos = [];
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) return;   // 坐标异常时宁可不写
      pos.push([n.id, Math.round(n.x * 10) / 10, Math.round(n.y * 10) / 10]);
    }
    try {
      localStorage.setItem(layoutCacheKey(), JSON.stringify(pos));
    } catch (e) { /* 隐私模式或空间不足时忽略 */ }
  }

  /** 布局预热：迭代次数随节点规模收缩，避免同步跑满 900 次把主线程卡死。
      小图仍能跑满，大图先粗收敛，剩余交给动画帧渐进完成。 */
  function beginWarmLayout() {
    if (!nodes.length) return;
    layoutWarmed = true;
    warmLeft = Math.max(120, Math.min(900, Math.round(100000 / nodes.length)));
    alpha = 1;
    needsDraw = true;
  }

  function finishWarmLayout() {
    if (!userTouched) {
      spreadLayoutAspect();
      normalizeLayoutScale();
      fitView();
    }
    alpha = Math.min(alpha, 0.12);   // 剩余收敛保持短促，避免长时间缓慢漂移
    saveLayoutCache();
    needsDraw = true;
  }

  window.addEventListener('pointermove', () => {
    animUntil = performance.now() + 380;
    needsDraw = true;
  }, { passive: true, capture: true });
  ['pointerdown', 'wheel', 'keydown'].forEach(ev => {
    window.addEventListener(ev, () => {
      userTouched = true;
      animUntil = performance.now() + 380;
      needsDraw = true;
    }, { passive: true, capture: true });
  });

  function mixHex(a, b, t) {
    // t 量化到 1/50，避免动画每帧产生新字符串拖垮缓存
    t = Math.round(t * 50) / 50;
    const key = a + '|' + b + '|' + t;
    const hit = mixCache.get(key);
    if (hit) return hit;
    const parse = c => {
      c = (c || '#999').replace('#', '');
      if (c.length === 3) c = c.split('').map(x => x + x).join('');
      return [parseInt(c.slice(0, 2), 16), parseInt(c.slice(2, 4), 16), parseInt(c.slice(4, 6), 16)];
    };
    const A = parse(a), B = parse(b);
    const out = `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`;
    mixCache.set(key, out);
    return out;
  }

  // 把某个节点平滑移到可视区中心；右侧详情面板展开时，中心左移，避免被面板挡住
  function centerOn(n, animate) {
    if (!n) return;
    const panelW = panel.classList.contains('open') ? Math.min(348, W * 0.48) : 0;
    const tx = (W - panelW) / 2 - n.x * view.k;
    const ty = H / 2 - n.y * view.k;
    if (!animate) { view.x = tx; view.y = ty; camAnim = null; return; }
    camAnim = { fx: view.x, fy: view.y, tx, ty, start: performance.now(), dur: 460 };
  }

  function stepCamera(now) {
    if (!camAnim) return;
    const t = Math.min(1, (now - camAnim.start) / camAnim.dur);
    const e = 1 - Math.pow(1 - t, 3);
    view.x = camAnim.fx + (camAnim.tx - camAnim.fx) * e;
    view.y = camAnim.fy + (camAnim.ty - camAnim.fy) * e;
    if (t >= 1) camAnim = null;
  }

  function pulseNode(n) {
    if (!n) return;
    ripples.push({ n, t: 0 });
    if (ripples.length > 3) ripples.shift();
  }

  function screenRoundRect(x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r);
    else {
      ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y);
      ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r);
      ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h);
      ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r);
      ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
    }
  }

  function drawRelationLabels(focus, hot) {
    if (!links.length || W <= 0) { relLabelBoxes = []; return; }
    const boxes = [];
    const place = (text, sx, sy, color) => {
      ctx.font = '12px ' + CSS_VARS.sans;
      const tw = ctx.measureText(text).width;
      const bw = tw + 12, bh = 17;
      const candidates = [0, 11, -11, 22, -22];
      for (const off of candidates) {
        const x = sx + off;
        const y = sy;
        const left = x - bw / 2, top = y - bh / 2;
        if (left < 4 || top < 4 || left + bw > W - 4 || top + bh > H - 4) continue;
        const box = { l: left, t: top, r: left + bw, b: top + bh };
        if (boxes.some(b => !(box.r < b.l - 2 || box.l > b.r + 2 || box.b < b.t - 2 || box.t > b.b + 2))) continue;
        boxes.push(box);
        ctx.globalAlpha = 0.95;
        screenRoundRect(left, top, bw, bh, 4);
        ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.94);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 0.9;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fillStyle = CSS_VARS.ink2;
        ctx.textAlign = 'center';
        ctx.fillText(text, x, y + 3.5);
        return true;
      }
      return false;
    };

    let candidates = [];
    if (focus) {
      candidates = links.filter(l => visibleLink(l) && hot.has(l.s.id) && hot.has(l.t.id))
        .sort((a, b) => b.w - a.w).slice(0, 16);
    } else if (!hoverLink) {
      if (view.k >= 1.1) {
        candidates = links.filter(visibleLink).sort((a, b) => b.w - a.w).slice(0, 34);
      } else {
        // 远景下只标出最重要的几条关系，避免一上来就被标签淹没
        candidates = links.filter(visibleLink).sort((a, b) => b.w - a.w).slice(0, 8);
      }
    }

    candidates.forEach(l => {
      const a = toScreen(l.s), b = toScreen(l.t);
      // 两端都远在视口外时不必测宽排版
      if (Math.max(a.x, b.x) < -80 || Math.min(a.x, b.x) > W + 80 ||
          Math.max(a.y, b.y) < -80 || Math.min(a.y, b.y) > H + 80) return;
      const dx = b.x - a.x, dy = b.y - a.y;
      const len = Math.hypot(dx, dy) || 1;
      if (len < 54) return;
      const nx = -dy / len, ny = dx / len;
      const mx = (a.x + b.x) / 2 + nx * 8;
      const my = (a.y + b.y) / 2 + ny * 8;
      const st = REL_STYLE[l.type] || REL_STYLE.social;
      place(relLabel(l), mx, my, st.color);
    });
    relLabelBoxes = boxes;
  }

  function drawLinkTooltip() {
    if (!hoverLink) return;
    const st = REL_STYLE[hoverLink.type] || REL_STYLE.social;
    const text = `${hoverLink.s.name} · ${relLabel(hoverLink)} · ${hoverLink.t.name}`;
    ctx.font = '13px ' + CSS_VARS.sans;
    const bw = ctx.measureText(text).width + 20, bh = 25;
    let left = pointer.x + 13, top = pointer.y - 36;
    if (left + bw > W - 6) left = pointer.x - bw - 13;
    if (top < 6) top = pointer.y + 14;
    if (left < 6) left = 6;
    if (top + bh > H - 6) top = H - bh - 6;
    screenRoundRect(left, top, bw, bh, 5);
    ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.97);
    ctx.fill();
    ctx.strokeStyle = st.color;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = CSS_VARS.ink;
    ctx.textAlign = 'left';
    ctx.fillText(text, left + 10, top + 16);
  }

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    W = rect.width; H = rect.height;
    if (W <= 0 || H <= 0) return;
    canvas.width = W * DPR; canvas.height = H * DPR;
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    // 尺寸变化后重新取景，避免缓存的布局在新画布上偏离中心
    if (layoutWarmed && nodes.length && !userTouched) fitView();
    needsDraw = true;
  }

  /* ---- Barnes-Hut 四叉树：把斥力从 O(n²) 降到 O(n log n) ----
     远场用质心近似，近场仍逐对精确计算，保持原有的贴靠排斥手感。 */
  const BH_THETA2 = 0.81;       // theta = 0.9
  const BH_MAX_DEPTH = 16;
  const bhPool = [];
  const bhStack = [];

  function bhAlloc(x, y, size) {
    const q = bhPool.pop();
    if (q) {
      q.x = x; q.y = y; q.size = size;
      q.cx = 0; q.cy = 0; q.mass = 0;
      q.body = null; q.bodies = null;
      q.a = q.b = q.c = q.d = null;
      return q;
    }
    return { x, y, size, cx: 0, cy: 0, mass: 0, body: null, bodies: null,
      a: null, b: null, c: null, d: null };
  }

  function bhRelease(q) {
    if (!q) return;
    bhRelease(q.a); bhRelease(q.b); bhRelease(q.c); bhRelease(q.d);
    q.body = null; q.bodies = null; q.a = q.b = q.c = q.d = null;
    bhPool.push(q);
  }

  function bhChild(q, n) {
    const h = q.size / 2;
    const right = n.x >= q.x + h, bottom = n.y >= q.y + h;
    return bottom ? (right ? q.d : q.c) : (right ? q.b : q.a);
  }

  function bhInsert(q, n, depth) {
    if (q.bodies) { q.bodies.push(n); return; }
    if (q.body) {
      if (depth >= BH_MAX_DEPTH) { q.bodies = [q.body, n]; q.body = null; return; }
      const old = q.body;
      q.body = null;
      const h = q.size / 2;
      q.a = bhAlloc(q.x, q.y, h);
      q.b = bhAlloc(q.x + h, q.y, h);
      q.c = bhAlloc(q.x, q.y + h, h);
      q.d = bhAlloc(q.x + h, q.y + h, h);
      bhInsert(bhChild(q, old), old, depth + 1);
      bhInsert(bhChild(q, n), n, depth + 1);
      return;
    }
    if (!q.a) { q.body = n; return; }
    bhInsert(bhChild(q, n), n, depth + 1);
  }

  function bhAggregate(q) {
    if (q.body) { q.mass = 1; q.cx = q.body.x; q.cy = q.body.y; return; }
    let m = 0, sx = 0, sy = 0;
    if (q.bodies) {
      for (let i = 0; i < q.bodies.length; i++) {
        const b = q.bodies[i];
        m++; sx += b.x; sy += b.y;
      }
    } else if (q.a) {
      for (let i = 0; i < 4; i++) {
        const c = i === 0 ? q.a : i === 1 ? q.b : i === 2 ? q.c : q.d;
        if (!c) continue;
        bhAggregate(c);
        if (c.mass) { m += c.mass; sx += c.cx * c.mass; sy += c.cy * c.mass; }
      }
    }
    q.mass = m;
    if (m) { q.cx = sx / m; q.cy = sy / m; }
  }

  // 近场一对节点的精确斥力（只结算到 a 自己，b 会在自己的遍历里结算）
  function bhPairForce(a, b, alpha) {
    let dx = b.x - a.x, dy = b.y - a.y;
    let d2 = dx * dx + dy * dy;
    if (d2 < 1) {
      const ang = hash01(a.id + '|' + b.id) * Math.PI * 2;
      dx = Math.cos(ang); dy = Math.sin(ang); d2 = 1;
    }
    const minD = a.r + b.r + 16;
    let d = Math.sqrt(d2);
    if (d < minD) {
      // 软核：贴靠/重合时先按碰撞半径推开，斥力也按 minD 算，避免 1/d² 爆成几千像素的位移
      const push = (minD - d) * 0.42 * alpha;
      a.vx -= (dx / d) * push; a.vy -= (dy / d) * push;
      d = minD;
      d2 = d * d;
    }
    const f = (3400 * alpha) / d2;
    const fx = (dx / d) * f, fy = (dy / d) * f;
    a.vx -= fx; a.vy -= fy;
  }

  function bhApplyForce(root, a, alpha) {
    bhStack.length = 0;
    bhStack.push(root);
    while (bhStack.length) {
      const q = bhStack.pop();
      if (!q || !q.mass) continue;
      if (q.bodies) {
        for (let i = 0; i < q.bodies.length; i++) {
          const b = q.bodies[i];
          if (b !== a) bhPairForce(a, b, alpha);
        }
        continue;
      }
      if (q.body) {
        if (q.body !== a) bhPairForce(a, q.body, alpha);
        continue;
      }
      let dx = q.cx - a.x, dy = q.cy - a.y;
      const d2 = dx * dx + dy * dy;
      if (q.size * q.size < BH_THETA2 * d2) {
        if (d2 < 1) continue;
        const d = Math.sqrt(d2);
        const f = (3400 * alpha * q.mass) / d2;
        a.vx -= (dx / d) * f; a.vy -= (dy / d) * f;
      } else if (q.a) {
        bhStack.push(q.a, q.b, q.c, q.d);
      }
    }
  }

  function bhBuild(list) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (let i = 0; i < list.length; i++) {
      const n = list[i];
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
    }
    const span = Math.max(maxX - minX, maxY - minY, 1) * 1.02 + 2;
    const root = bhAlloc(minX - 1, minY - 1, span);
    for (let i = 0; i < list.length; i++) bhInsert(root, list[i], 0);
    bhAggregate(root);
    return root;
  }

  function tick() {
    if (alpha < 0.008) return;
    const cx = (W / 2 - view.x) / view.k;
    const cy = (H / 2 - view.y) / view.k;
    const k = 0.0009 * alpha;

    // 预热阶段整图一起收敛；预热完成后只模拟当前可见子图
    let simN = nodes, simL = links;
    if (warmLeft === 0) {
      refreshSimSet();
      simN = simNodes; simL = simLinks;
    }
    if (simN.length > 1) {
      const root = bhBuild(simN);
      for (let i = 0; i < simN.length; i++) bhApplyForce(root, simN[i], alpha);
      bhRelease(root);
    }
    simL.forEach(l => {
      const dx = l.t.x - l.s.x, dy = l.t.y - l.s.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const target = 104 + (1 - l.w) * 52;
      const f = (d - target) * 0.015 * l.w * alpha;
      const fx = (dx / d) * f, fy = (dy / d) * f;
      // 按两端度数分摊边力：高连接度枢纽每条边只承担很小一份，总刚度不随度数增长而发散
      const ds = Math.max(1, deg.get(l.s.id) || 1);
      const dt = Math.max(1, deg.get(l.t.id) || 1);
      const shareS = (2 * dt) / (ds + dt), shareT = (2 * ds) / (ds + dt);
      l.s.vx += fx * shareS; l.s.vy += fy * shareS;
      l.t.vx -= fx * shareT; l.t.vy -= fy * shareT;
    });
    simN.forEach(n => {
      if (n.fixed) { n.vx = n.vy = 0; return; }
      const anchor = groupAnchors.get(n.ref.group);
      if (anchor) {
        n.vx += (anchor.x - n.x) * 0.0022 * alpha;
        n.vy += (anchor.y - n.y) * 0.0022 * alpha;
      }
      n.vx += (cx - n.x) * k * 1.15;
      n.vy += (cy - n.y) * k * 1.15;
      n.vx *= 0.87; n.vy *= 0.87;
      n.x += n.vx; n.y += n.vy;
    });
    alpha *= 0.994;
  }

  function fitView(pad) {
    if (!nodes.length || W <= 0) return;
    pad = pad || (W < 520 ? 22 : 46);
    const shown = nodes.filter(visibleNode);
    let scope = shown.length ? shown : nodes;
    // 少数游离节点会把包围盒撑大，导致主体缩在中间；按到中心的距离裁掉最远的一小撮
    if (scope.length > 24) {
      let cx = 0, cy = 0;
      scope.forEach(n => { cx += n.x; cy += n.y; });
      cx /= scope.length; cy /= scope.length;
      const ds = scope.map(n => Math.hypot(n.x - cx, n.y - cy)).sort((a, b) => a - b);
      const cut = ds[Math.min(ds.length - 1, Math.floor(ds.length * 0.94))];
      const core = scope.filter(n => Math.hypot(n.x - cx, n.y - cy) <= cut);
      if (core.length >= Math.ceil(scope.length * 0.6)) scope = core;
    }
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    scope.forEach(n => {
      minX = Math.min(minX, n.x - n.r); maxX = Math.max(maxX, n.x + n.r);
      minY = Math.min(minY, n.y - n.r); maxY = Math.max(maxY, n.y + n.r);
    });

    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const kMin = W < 520 ? 0.18 : 0.42;
    const k = Math.max(kMin, Math.min((W - pad * 2) / w, (H - pad * 2) / h, 1.8));
    view.k = k;
    view.fitK = k;      // 缩放倍数以此为基准，见 20-graph-interaction 的 wheel
    view.x = W / 2 - (minX + maxX) / 2 * k;
    view.y = H / 2 - (minY + maxY) / 2 * k;
  }

  /** 归一化布局尺度。
      力导向的最终大小受初始摆放影响，同一份数据可能收敛到 1.4 倍大小；
      fitView 的缩放有 0.42 的下限，夹不住时整张图就会溢出画布。
      这里把包围盒整体缩到「刚好装得下」——等价于 zoom out，形状不变。 */
  function normalizeLayoutScale() {
    if (!nodes.length || W <= 0) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    nodes.forEach(n => {
      minX = Math.min(minX, n.x - n.r); maxX = Math.max(maxX, n.x + n.r);
      minY = Math.min(minY, n.y - n.r); maxY = Math.max(maxY, n.y + n.r);
    });
    const pad = W < 520 ? 22 : 46, floor = W < 520 ? 0.18 : 0.42;      // floor 与 fitView 的下限一致
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const fit = Math.min((W - pad * 2) / w, (H - pad * 2) / h);
    if (fit >= floor) return;
    const s = fit / floor;
    const cx = (minX + maxX) / 2, cy = (minY + maxY) / 2;
    nodes.forEach(n => { n.x = cx + (n.x - cx) * s; n.y = cy + (n.y - cy) * s; });
  }

  // 力导向天然接近圆形；宽屏下把横向铺开，避免左右两侧大片留白
  function spreadLayoutAspect() {
    if (W < 520) return;   // 竖屏手机保持近圆形，横向铺开会溢出画布
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    nodes.forEach(n => {
      minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x);
      minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y);
    });
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const target = Math.max(0.9, (W - 80) / Math.max(H - 80, 1));
    const ratio = w / h;
    if (ratio < target) {
      const cx = (minX + maxX) / 2;
      const sx = Math.min(2.8, target / ratio);
      nodes.forEach(n => { n.x = cx + (n.x - cx) * sx; });
    }
  }

  // 人物=圆，势力=圆角方块，器物=菱形，妖兽=三角
  function nodePath(n, rr) {
    const type = n.ref.type;
    ctx.beginPath();
    if (type === 'org') {
      const s = rr * 1.14;
      if (ctx.roundRect) ctx.roundRect(n.x - s, n.y - s, s * 2, s * 2, Math.min(5, rr * 0.36));
      else ctx.rect(n.x - s, n.y - s, s * 2, s * 2);
    } else if (type === 'item') {
      const s = rr * 1.02;
      ctx.moveTo(n.x, n.y - s); ctx.lineTo(n.x + s, n.y);
      ctx.lineTo(n.x, n.y + s); ctx.lineTo(n.x - s, n.y);
      ctx.closePath();
    } else if (type === 'creature') {
      const s = rr * 1.2;
      ctx.moveTo(n.x, n.y - s);
      ctx.lineTo(n.x + s * 0.94, n.y + s * 0.72);
      ctx.lineTo(n.x - s * 0.94, n.y + s * 0.72);
      ctx.closePath();
    } else {
      ctx.arc(n.x, n.y, rr, 0, Math.PI * 2);
    }
  }

  // 节点内的小类型图标：四类一律绘制；size 给最小可辨尺寸，笔画随节点自适应
  function drawNodeTypeIcon(type, x, y, size) {
    const s = Math.max(size, 6.2);
    ctx.save();
    ctx.translate(x, y);
    // item 节点底色偏浅，金色描边加深一档保证对比；org 用墨青，人物/妖兽用白
    ctx.strokeStyle = type === 'item' ? '#8F6B33' : type === 'org' ? '#3D6B7D' : CSS_VARS.paper2;
    ctx.lineWidth = Math.max(0.85, s * 0.08);
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    if (type === 'character') {
      ctx.arc(0, -s * 0.15, s * 0.16, 0, Math.PI * 2);
      ctx.moveTo(-s * 0.32, s * 0.38);
      ctx.quadraticCurveTo(-s * 0.3, s * 0.03, 0, s * 0.03);
      ctx.quadraticCurveTo(s * 0.3, s * 0.03, s * 0.32, s * 0.38);
    } else if (type === 'org') {
      ctx.moveTo(-s * 0.4, -s * 0.04); ctx.lineTo(0, -s * 0.32); ctx.lineTo(s * 0.4, -s * 0.04);
      ctx.moveTo(-s * 0.3, s * 0.02); ctx.lineTo(-s * 0.3, s * 0.38);
      ctx.moveTo(s * 0.3, s * 0.02); ctx.lineTo(s * 0.3, s * 0.38);
      ctx.moveTo(-s * 0.12, s * 0.38); ctx.lineTo(-s * 0.12, s * 0.16);
      ctx.lineTo(s * 0.12, s * 0.16); ctx.lineTo(s * 0.12, s * 0.38);
      ctx.moveTo(-s * 0.44, s * 0.43); ctx.lineTo(s * 0.44, s * 0.43);
    } else if (type === 'item') {
      ctx.moveTo(-s * 0.25, s * 0.34); ctx.lineTo(s * 0.27, -s * 0.32);
      ctx.lineTo(s * 0.38, -s * 0.1); ctx.lineTo(-s * 0.06, s * 0.4); ctx.closePath();
    } else if (type === 'creature') {
      ctx.moveTo(-s * 0.3, s * 0.02);
      ctx.quadraticCurveTo(-s * 0.44, s * 0.3, -s * 0.14, s * 0.34);
      ctx.lineTo(s * 0.14, s * 0.34);
      ctx.quadraticCurveTo(s * 0.44, s * 0.3, s * 0.3, s * 0.02);
      ctx.moveTo(-s * 0.36, -s * 0.2); ctx.arc(-s * 0.36, -s * 0.2, s * 0.1, 0, Math.PI * 2);
      ctx.moveTo(0, -s * 0.3); ctx.arc(0, -s * 0.3, s * 0.11, 0, Math.PI * 2);
      ctx.moveTo(s * 0.36, -s * 0.2); ctx.arc(s * 0.36, -s * 0.2, s * 0.1, 0, Math.PI * 2);
    }
    ctx.stroke();
    ctx.restore();
  }

  function draw() {
    if (W <= 0) return;
    const now = performance.now();
    ctx.clearRect(0, 0, W, H);
    ctx.save();
    ctx.translate(view.x, view.y);
    ctx.scale(view.k, view.k);

    const focus = hoverId || selectId;
    const hot = focus ? new Set([focus, ...(adj.get(focus) || [])]) : null;

    // 默认只标度数最高的一小撮节点（桌面 18 / 手机 10）；选中或悬停必标，放大后看全
    const topLabels = new Set();
    {
      const cap = W < 520 ? 10 : 18;
      nodes.filter(visibleNode).sort((a, b) => b.d - a.d).slice(0, cap)
        .forEach(n => topLabels.add(n.id));
    }

    // 视口裁剪：屏幕外（含少量余量）的节点与连线不参与绘制
    const cullPad = 32 / Math.max(view.k, 0.05);
    const vx0 = -view.x / view.k - cullPad;
    const vy0 = -view.y / view.k - cullPad;
    const vx1 = (W - view.x) / view.k + cullPad;
    const vy1 = (H - view.y) / view.k + cullPad;

    links.forEach(l => {
      if (!visibleLink(l)) return;
      if (Math.max(l.s.x, l.t.x) < vx0 || Math.min(l.s.x, l.t.x) > vx1 ||
          Math.max(l.s.y, l.t.y) < vy0 || Math.min(l.s.y, l.t.y) > vy1) return;
      const st = REL_STYLE[l.type] || REL_STYLE.social;
      const sameGroup = l.s.ref.group === l.t.ref.group;
      const isHover = l === hoverLink;
      const target = (!focus || (hot.has(l.s.id) && hot.has(l.t.id))) ? 1 : 0;
      l.actT += (target - l.actT) * 0.15;
      ctx.beginPath();
      ctx.strokeStyle = isHover ? st.color : mixHex(CSS_VARS.paper, st.color, l.actT);
      ctx.lineWidth = st.width * (0.7 + 0.3 * l.actT) * (sameGroup ? 1 : 0.78) * (isHover ? 1.9 : 1);
      ctx.globalAlpha = isHover ? 0.96 : (focus ? (0.06 + 0.94 * l.actT) : (sameGroup ? 0.52 : 0.22));
      ctx.setLineDash(st.dash);
      ctx.moveTo(l.s.x, l.s.y);
      ctx.lineTo(l.t.x, l.t.y);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    const labelQueue = [];
    nodes.forEach(n => {
      if (!visibleNode(n)) return;
      // 节点半径外扩 1.4 倍，覆盖选中呼吸环与描边后再判断是否在视口内
      if (n.x + n.r * 1.4 < vx0 || n.x - n.r * 1.4 > vx1 ||
          n.y + n.r * 1.4 < vy0 || n.y - n.r * 1.4 > vy1) return;
      const targetDim = (focus && !hot.has(n.id)) ? 1 : 0;
      n.dimT += (targetDim - n.dimT) * 0.16;
      const targetSel = n.id === selectId ? 1 : 0;
      n.selT += (targetSel - n.selT) * 0.18;

      const color = GROUP_COLOR[n.ref.group] || CSS_VARS.ink3;
      const type = n.ref.type;
      const breathe = 1 + n.selT * (0.055 + 0.022 * Math.sin(now / 320));
      const shape = type === 'org' ? 1.02 : type === 'item' ? 0.88 : type === 'creature' ? 0.98 : 1;
      // 整图缩得很远时给节点保底屏幕尺寸，避免 471 个节点缩成一片小点
      const rr = Math.max(n.r * shape, 5.2 / Math.max(view.k, 0.1)) * breathe;
      ctx.globalAlpha = 1 - n.dimT * 0.72;

      // 选中 / 悬停的朱砂光环：选中带呼吸扩散，悬停只描一圈轻环
      const isHover = n.id === hoverId;
      if (n.selT > 0.015 || isHover) {
        const hoverOnly = isHover && n.selT < 0.08;
        ctx.beginPath();
        ctx.arc(n.x, n.y, rr + (hoverOnly ? 5.5 : 4 + 4 * n.selT), 0, Math.PI * 2);
        ctx.strokeStyle = withAlpha(CSS_VARS.crimson,
          hoverOnly ? 0.42 : Math.min(0.62, 0.18 + 0.4 * n.selT));
        ctx.lineWidth = hoverOnly ? 1.2 : 1.6;
        ctx.stroke();
      }

      if (type === 'org') {
        nodePath(n, rr);
        ctx.fillStyle = mixHex(CSS_VARS.paper2, color, 0.2);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.7;
        ctx.stroke();
      } else if (type === 'item') {
        nodePath(n, rr);
        ctx.fillStyle = mixHex(CSS_VARS.paper2, color, 0.5);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.1;
        ctx.stroke();
      } else {
        nodePath(n, rr);
        ctx.fillStyle = color;
        ctx.fill();
        if (type === 'creature') {
          ctx.strokeStyle = mixHex(color, CSS_VARS.ink, 0.28);
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }

      // character / org / item / creature 四类一律绘制类型图标，不再按度数分两套阈值
      drawNodeTypeIcon(type, n.x, n.y, Math.max(rr * 0.96, 6.4));

      if (n.selT > 0.05) {
        nodePath(n, rr);
        ctx.lineWidth = 1.4 + 1.1 * n.selT;
        ctx.strokeStyle = withAlpha(CSS_VARS.crimson, 0.35 + 0.55 * n.selT);
        ctx.stroke();
      } else if (n.id === selectId) {
        nodePath(n, rr);
        ctx.lineWidth = 2.2;
        ctx.strokeStyle = CSS_VARS.crimson;
        ctx.stroke();
      }

      if (!targetDim && (n.selT > 0.2 || n.id === hoverId || view.k > 1.45 || topLabels.has(n.id))) {
        labelQueue.push({
          n, rr,
          alpha: (1 - n.dimT) * (0.55 + 0.45 * n.selT),
          bold: n.selT > 0.2 || n.id === hoverId,
        });
      }
    });
    ctx.globalAlpha = 1;

    // 标签按选中优先、度数次之排序；默认缩放下做屏幕空间避让，避免中心节点压字
    labelQueue.sort((a, b) => (b.n.selT - a.n.selT) || (b.n.d - a.n.d));
    const labelBoxes = relLabelBoxes.slice();
    labelQueue.forEach(({ n, rr, alpha, bold }) => {
      ctx.save();
      ctx.translate(n.x, n.y + rr + 11 / Math.max(view.k, 0.5));
      ctx.scale(1 / view.k, 1 / view.k);
      ctx.font = `${bold ? '600 ' : ''}12px ${CSS_VARS.sans}`;
      ctx.textAlign = 'center';
      const sx = view.x + n.x * view.k;
      const sy = view.y + (n.y + rr + 11 / Math.max(view.k, 0.5)) * view.k;
      const wKey = (bold ? 'b' : 'n') + n.name;
      let tw = labelWidthCache.get(wKey);
      if (tw === undefined) {
        tw = ctx.measureText(n.name).width;
        labelWidthCache.set(wKey, tw);
      }
      const box = { x1: sx - tw / 2 - 2, y1: sy - 13, x2: sx + tw / 2 + 2, y2: sy + 3 };
      const overlaps = labelBoxes.some(b =>
        box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1);
      if (view.k <= 1.45 && n.selT <= 0.2 && overlaps) { ctx.restore(); return; }
      labelBoxes.push(box);
      ctx.globalAlpha = alpha;
      ctx.lineWidth = 3;
      ctx.strokeStyle = withAlpha(CSS_VARS.paper2, 0.92);
      ctx.strokeText(n.name, 0, 0);
      ctx.fillStyle = CSS_VARS.ink;
      ctx.fillText(n.name, 0, 0);
      ctx.restore();
    });
    ctx.globalAlpha = 1;

    // 点击/切换节点时的扩散波纹
    for (let i = ripples.length - 1; i >= 0; i--) {
      const r = ripples[i];
      r.t += 0.026;
      if (r.t >= 1) { ripples.splice(i, 1); continue; }
      const n = r.n;
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r + 5 + r.t * 34, 0, Math.PI * 2);
      ctx.strokeStyle = withAlpha(CSS_VARS.crimson, (1 - r.t) * 0.34);
      ctx.lineWidth = 1.4 * (1 - r.t) + 0.4;
      ctx.stroke();
    }
    ctx.restore();

    ctx.save();
    drawRelationLabels(focus, hot);
    drawLinkTooltip();
    ctx.restore();
  }

  function loop() {
    const now = performance.now();
    if (!graphVisible()) { requestAnimationFrame(loop); return; }

    // 首次拿到实体数据后：优先复用上次的布局坐标，没有缓存才启动预热
    if (!layoutWarmed && nodes.length) {
      if (loadLayoutCache()) {
        layoutWarmed = true;
        alpha = 0;
        fitView();
        needsDraw = true;
      } else {
        beginWarmLayout();
      }
    }

    stepCamera(now);
    if (warmLeft > 0) {
      const chunk = Math.min(warmLeft, 12);
      for (let i = 0; i < chunk; i++) tick();
      warmLeft -= chunk;
      if (warmLeft === 0) finishWarmLayout();
    } else {
      tick();
    }

    // 只有布局在动、交互动画未结束、或状态刚变化时才重绘
    const settling = warmLeft > 0 || alpha >= 0.008;
    if (wasSettling && !settling) saveLayoutCache();   // 布局刚停下：把最新坐标写回缓存
    wasSettling = settling;
    const animating = !!camAnim || ripples.length > 0 || selectId != null || now < animUntil;
    if (settling || animating || needsDraw) {
      draw();
      needsDraw = false;
    }
    requestAnimationFrame(loop);
  }

