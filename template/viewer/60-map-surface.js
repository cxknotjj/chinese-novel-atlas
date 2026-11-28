/* Novel Atlas viewer · 地图纸面、地形与 stamp
   职责：纸底 / 海陆水洗 / 地形 / 山脊 / 建筑与植被 stamp */
  /* ---------- 示意 2D 绘制 ---------- */
  function worldToScreenPt(pt) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: pt[0] * kx + mapView.x, y: pt[1] * ky + mapView.y };
  }
  // 位图资产：构建时资源占位被替换为 data URI；运行时缓存 Image。
  const mapAssetCache = {};
  function mapAsset(full) {
    if (!mapAssetCache[full]) {
      const img = new Image();
      img.src = full;
      mapAssetCache[full] = img;
    }
    return mapAssetCache[full];
  }
  // cover 铺满：保持比例，允许上下/左右微裁，不变形
  function drawCover(ctx, img, rect) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.max(rect.width / iw, rect.height / ih);
    const w = iw * scale, h = ih * scale;
    ctx.drawImage(img, (rect.width - w) / 2, (rect.height - h) / 2, w, h);
    return true;
  }
  // 把图片 cover 到指定 box（保留 x/y），用于海域纹理，不能复用顶部 0,0 的 drawCover
  function drawBoxCover(ctx, img, box) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.max(box.w / iw, box.h / ih);
    const w = iw * scale, h = ih * scale;
    ctx.drawImage(img, box.x + (box.w - w) / 2, box.y + (box.h - h) / 2, w, h);
    return true;
  }
  // contain 放入给定矩形，保持比例居中
  function drawContain(ctx, img, x, y, w, h) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.min(w / iw, h / ih);
    const dw = iw * scale, dh = ih * scale;
    ctx.drawImage(img, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
    return true;
  }
  function drawPolyline(ctx, pts) {
    ctx.beginPath();
    pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
  }
  function drawArrowhead(ctx, tip, from) {
    const ang = Math.atan2(tip.y - from.y, tip.x - from.x);
    const s = 7, a1 = ang + Math.PI * 0.85, a2 = ang - Math.PI * 0.85;
    ctx.beginPath();
    ctx.moveTo(tip.x, tip.y);
    ctx.lineTo(tip.x + Math.cos(a1) * s, tip.y + Math.sin(a1) * s);
    ctx.moveTo(tip.x, tip.y);
    ctx.lineTo(tip.x + Math.cos(a2) * s, tip.y + Math.sin(a2) * s);
    ctx.strokeStyle = 'rgba(240,235,220,0.85)';
    ctx.lineWidth = 1.1;
    ctx.stroke();
  }
  /* ---------- 示意 2D 绘制：atlas-kit 数据驱动 ---------- */
  // 21 件手绘底件 webp 在网页里降为可选 stamp；9 件路线/标记/UI 全部由这里代码绘制。
  // 文字、路线、标记位置都来自 map_layout，不烘焙进图片。
  const ATLAS = (MAP_LAYOUT && MAP_LAYOUT.atlas) || {};
  const ATLAS_THEME = Object.assign({
    ink: '#3B332A', accent: '#A66A45', seal: '#A93828', paper: '#E8DCC5',
    water: '#6E8E96', route: '#8A7254', muted: '#8D8070'
  }, ATLAS.palette || {});

  const ATLAS_STAMPS = [
    { id: 'terrain_far_01', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_far_01.webp' },
    { id: 'terrain_far_02', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_far_02.webp' },
    { id: 'terrain_peak_01', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_peak_01.webp' },
    { id: 'terrain_peak_02', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_peak_02.webp' },
    { id: 'terrain_ridge_01', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_ridge_01.webp' },
    { id: 'terrain_ridge_02', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_ridge_02.webp' },
    { id: 'terrain_slope_01', type: 'terrain', pivot: [0.5, 0.875], src: '__ASSET__:resource/terrain/terrain_slope_01.webp' },
    { id: 'water_cloud_01', type: 'water', pivot: [0.5, 0.5], src: '__ASSET__:resource/water/water_cloud_01.webp' },
    { id: 'water_cloud_02', type: 'water', pivot: [0.5, 0.5], src: '__ASSET__:resource/water/water_cloud_02.webp' },
    { id: 'water_bank_01', type: 'water', pivot: [0.5, 0.875], src: '__ASSET__:resource/water/water_bank_01.webp' },
    { id: 'water_bank_02', type: 'water', pivot: [0.5, 0.875], src: '__ASSET__:resource/water/water_bank_02.webp' },
    { id: 'arch_sect_gate_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_sect_gate_01.webp' },
    { id: 'arch_city_wall_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_city_wall_01.webp' },
    { id: 'arch_pass_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_pass_01.webp' },
    { id: 'arch_cave_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_cave_01.webp' },
    { id: 'arch_village_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_village_01.webp' },
    { id: 'arch_dock_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/architecture/arch_dock_01.webp' },
    { id: 'veg_pine_01', type: 'vegetation', pivot: [0.5, 0.875], src: '__ASSET__:resource/vegetation/veg_pine_01.webp' },
    { id: 'veg_bamboo_01', type: 'vegetation', pivot: [0.5, 0.875], src: '__ASSET__:resource/vegetation/veg_bamboo_01.webp' },
    { id: 'veg_reeds_01', type: 'vegetation', pivot: [0.5, 0.5], src: '__ASSET__:resource/vegetation/veg_reeds_01.webp' },
    { id: 'veg_dead_tree_01', type: 'vegetation', pivot: [0.5, 0.875], src: '__ASSET__:resource/vegetation/veg_dead_tree_01.webp' },
    { id: 'geo_l3_market_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l3/market.webp' },
    { id: 'geo_l3_town_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l3/town_01.webp' },
    { id: 'geo_l3_town_02', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l3/town_02.webp' },
    { id: 'geo_l4_plinth_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l4/plinth_01.webp' },
    { id: 'geo_l3_island_rock_01', type: 'stamp', pivot: [0.5, 0.78], src: '__ASSET__:resource/l3/island_rock.webp' },
    { id: 'geo_l3_island_reef_01', type: 'stamp', pivot: [0.5, 0.78], src: '__ASSET__:resource/l3/island_reef.webp' },
    { id: 'geo_l4_grand_hall_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l4/grand_hall.webp' },
    { id: 'geo_l4_family_compound_01', type: 'architecture', pivot: [0.5, 0.875], src: '__ASSET__:resource/l4/family_compound.webp' }
  ];
  const ATLAS_STAMP_BY_ID = {};
  ATLAS_STAMPS.forEach(a => { ATLAS_STAMP_BY_ID[a.id] = a; });
  // 没被显式配图的节点，按标记类型挑一张通用 kit；山脉、谷、岛这类地理实体不配建筑。
  const ATLAS_AUTO_STAMP = {
    city: { asset: 'arch_city_wall_01', w: 3.6 },
    town: { asset: 'geo_l3_town_01', w: 3.4 },
    hamlet: { asset: 'geo_l3_town_02', w: 3.0 },
    village: { asset: 'arch_village_01', w: 3.2 },
    sect: { asset: 'arch_sect_gate_01', w: 3.6 },
    secret: { asset: 'arch_cave_01', w: 3.2 },
    dock: { asset: 'arch_dock_01', w: 3.2 },
    island: { asset: 'geo_l3_island_rock_01', w: 4.0 },
    reef: { asset: 'geo_l3_island_reef_01', w: 3.2 },
    // 海上的山用山形底件而不是岛形底件：它多半是某座岛的从属地物，
    // 再贴一张岛图会和父级岛屿糊成「两块叠在一起」。
    seaPeak: { asset: 'terrain_peak_01', w: 4.2 }
  };
  function atlasAutoStamp(n) {
    if (!n || n.unknown || n.stamp === false) return null;
    const name = String(n.name || '');
    if (/渡|港|埠|码头|船/.test(name)) return ATLAS_AUTO_STAMP.dock;
    // 岛礁必须用岛屿底件：没有这条规则时，未显式配图的海岛只能画成一个空心圆点
    if (/岛|屿|礁/.test(name)) return n.rank === 3 ? ATLAS_AUTO_STAMP.reef : ATLAS_AUTO_STAMP.island;
    // 海上的山（如青云山）按「海上孤峰」处理，同样不再留空点
    if (n.ref && n.ref.branch === 'ocean' && /山|峰|崖|岭/.test(name)) return ATLAS_AUTO_STAMP.seaPeak;
    const type = atlasMarkerTypeOf(n);
    if (type === 'city') {
      if (/村|寨|集|乡/.test(name)) return ATLAS_AUTO_STAMP.village;
      // 堡/镇/街和 rank3 的小地方用低墙小城，避免一路全是同款城墙
      if (/堡|镇|街/.test(name) || n.rank === 3) return ATLAS_AUTO_STAMP.hamlet;
      return n.rank === 1 ? ATLAS_AUTO_STAMP.city : ATLAS_AUTO_STAMP.town;
    }
    if (type === 'sect') return ATLAS_AUTO_STAMP.sect;
    if (type === 'secret') return ATLAS_AUTO_STAMP.secret;
    return null;
  }
  const FEATHER_CACHE = new Map();
  let ATLAS_WASH_PATTERN = null;
  // 给素材四周做透明度渐隐，避免贴图硬边；结果按图片 + 羽化比例缓存。
  function featheredImage(img, feather = 0.08) {
    if (!img || !img.complete || !img.naturalWidth) return img;
    const key = img.src + '|' + feather;
    if (FEATHER_CACHE.has(key)) return FEATHER_CACHE.get(key);
    const w = img.naturalWidth, h = img.naturalHeight;
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    const g = canvas.getContext('2d');
    g.drawImage(img, 0, 0);
    const mask = document.createElement('canvas');
    mask.width = w; mask.height = h;
    const m = mask.getContext('2d');
    m.fillStyle = '#fff';
    m.fillRect(0, 0, w, h);
    m.globalCompositeOperation = 'destination-out';
    const f = Math.max(1, Math.min(w, h) * feather);
    let grad = m.createLinearGradient(0, 0, f, 0);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, 0, f, h);
    grad = m.createLinearGradient(w, 0, w - f, 0);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(w - f, 0, f, h);
    grad = m.createLinearGradient(0, 0, 0, f);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, 0, w, f);
    grad = m.createLinearGradient(0, h, 0, h - f);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, h - f, w, f);
    g.globalCompositeOperation = 'destination-in';
    g.drawImage(mask, 0, 0);
    // 离屏 canvas 当作 Image 用：补齐 drawContain / stamp 依赖的尺寸字段
    canvas.complete = true;
    canvas.naturalWidth = w;
    canvas.naturalHeight = h;
    FEATHER_CACHE.set(key, canvas);
    return canvas;
  }
  const ATLAS_SUPPORT = {
    paper: '__ASSET__:resource/support/ui_paper_ornate.webp',
    sea: '__ASSET__:resource/water/water_sea_01.webp',
    wash: '__ASSET__:resource/l2/wash_stain_tile.webp',
    edgeCloud: '__ASSET__:resource/l2/edge_cloud_01.webp'
  };
  // L1 底形：按区域 shape 自动选用；regions[].base 可显式覆盖。
  const ATLAS_BASES = {
    land: { id: 'geo_l1_continent_ink_01', src: '__ASSET__:resource/l1/continent_ink.webp' },
    sea: { id: 'geo_l1_ocean_field_01', src: '__ASSET__:resource/l1/ocean_field.webp' },
    void: { id: 'geo_l1_realm_void_01', src: '__ASSET__:resource/l1/realm_void.webp' }
  };
  const ATLAS_BASE_BY_ID = {
    geo_l1_continent_ink_01: ATLAS_BASES.land,
    geo_l1_continent_arid_01: { id: 'geo_l1_continent_arid_01', src: '__ASSET__:resource/l1/continent_arid.webp' },
    geo_l1_ocean_field_01: ATLAS_BASES.sea,
    geo_l1_realm_void_01: ATLAS_BASES.void
  };

  function atlasRgba(hex, alpha) {
    const s = String(hex || '#000').replace('#', '');
    const r = parseInt(s.slice(0, 2), 16), g = parseInt(s.slice(2, 4), 16), b = parseInt(s.slice(4, 6), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  }
  function atlasNum(v, d) { return typeof v === 'number' && isFinite(v) ? v : d; }
  function atlasPath(ctx, pts) {
    if (!pts || !pts.length) return false;
    ctx.beginPath();
    pts.forEach((p, i) => {
      const x = Array.isArray(p) ? p[0] : p.x;
      const y = Array.isArray(p) ? p[1] : p.y;
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    });
    ctx.closePath();
    return true;
  }
  function atlasBBox(pts) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    (pts || []).forEach(p => {
      const x = Array.isArray(p) ? p[0] : p.x;
      const y = Array.isArray(p) ? p[1] : p.y;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x);
      y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    });
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, x1, y1 };
  }
  function atlasPointInPoly(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1];
      const xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt.y) !== (yj > pt.y)) &&
          pt.x < (xj - xi) * (pt.y - yi) / ((yj - yi) || 1e-9) + xi) inside = !inside;
    }
    return inside;
  }
  function atlasSmoothPoints(pts, steps = 12) {
    if (!pts || pts.length < 3) return pts || [];
    const P = [pts[0], ...pts, pts[pts.length - 1]];
    const out = [];
    const cr = (p0, p1, p2, p3, t) => {
      const t2 = t * t, t3 = t2 * t;
      return {
        x: 0.5 * ((2 * p1.x) + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3),
        y: 0.5 * ((2 * p1.y) + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3)
      };
    };
    for (let i = 0; i < P.length - 3; i++) {
      for (let j = 0; j < steps; j++) out.push(cr(P[i], P[i + 1], P[i + 2], P[i + 3], j / steps));
    }
    out.push(P[P.length - 2]);
    return out;
  }
  function atlasChaikin(poly, iterations = 2) {
    if (!poly || poly.length < 3) return poly || [];
    let p = poly;
    for (let n = 0; n < iterations; n++) {
      const out = [];
      for (let i = 0; i < p.length; i++) {
        const a = p[i], b = p[(i + 1) % p.length];
        out.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25]);
        out.push([a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
      }
      p = out;
    }
    return p;
  }
  function atlasArrow(ctx, tip, from, color, scale) {
    const ang = Math.atan2(tip.y - from.y, tip.x - from.x);
    const s = 7 * (scale || 1);
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.2 * (scale || 1);
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(tip.x + Math.cos(ang + Math.PI * 0.78) * s, tip.y + Math.sin(ang + Math.PI * 0.78) * s);
    ctx.lineTo(tip.x, tip.y);
    ctx.lineTo(tip.x + Math.cos(ang - Math.PI * 0.78) * s, tip.y + Math.sin(ang - Math.PI * 0.78) * s);
    ctx.stroke();
    ctx.restore();
  }

  function atlasNodeScreen(n) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return {
      x: n.x * kx + mapView.x,
      y: (n.y + (n._markerDy || 0)) * ky + mapView.y
    };
  }
  function atlasWorldScreen(pt) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: pt[0] * kx + mapView.x, y: pt[1] * ky + mapView.y };
  }
  function atlasMarkerSize(rank, rect) {
    const s = rect.width / 1440;
    if (rank === 1) return Math.round(Math.min(40, Math.max(28, 34 * s)));
    if (rank === 3) return Math.round(Math.min(28, Math.max(18, 21 * s)));
    return Math.round(Math.min(34, Math.max(22, 27 * s)));
  }
  function atlasMarkerSizeOnScreen(rank, rect) {
    return atlasMarkerSize(rank, rect) * mapZoomScale();
  }
  function atlasMarkerTypeOf(n) {
    if (n.marker === 'none') return 'none';
    const explicit = (ATLAS.markers || {})[n.id];
    if (explicit) return explicit;
    if (n.marker) return n.marker;
    const name = n.name || '';
    if (/禁地|秘境|遗迹|洞府|古墓|深渊|墟/.test(name)) return 'secret';
    if (/险|魔|绝|死|断魂|血|凶|禁/.test(name)) return 'danger';
    if (/宗|门|派|阁|殿|寺|观|山门|道观/.test(name)) return 'sect';
    if (/城|京|都|镇|堡|关|州|国|村|寨|集|市|街/.test(name)) return 'city';
    return 'place';
  }

  function drawAtlasPaper(ctx, rect) {
    ctx.fillStyle = ATLAS_THEME.paper;
    ctx.fillRect(0, 0, rect.width, rect.height);
    const paper = mapAsset(ATLAS_SUPPORT.paper);
    const ready = paper.complete && paper.naturalWidth;
    if (!ready) { paper.onload = () => { if (curView === 'map') drawMap(); }; }

    if (ready) {
      // 整张纸底铺满：容纳画布宽高比，不再 cover 裁掉上下装饰边
      ctx.drawImage(paper, 0, 0, paper.naturalWidth, paper.naturalHeight,
        0, 0, rect.width, rect.height);
    } else {
      // 素材未就绪时的代码框，避免白屏
      ctx.save();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.route, 0.5);
      ctx.lineWidth = 1.2;
      ctx.strokeRect(10.5, 10.5, rect.width - 21, rect.height - 21);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.route, 0.28);
      ctx.strokeRect(16.5, 16.5, rect.width - 33, rect.height - 33);
      ctx.restore();
    }
  }

  function drawAtlasRegionBase(ctx, reg, rect) {
    if (!reg || !reg.polygon) return;
    // 底形只属于 L1：子区域即使带了 base 字段、或 shape 恰好是 land，也不画大陆底图
    if ((reg.level || 1) !== 1) return;
    const spec = (reg.base && ATLAS_BASE_BY_ID[reg.base]) || ATLAS_BASES[reg.shape];
    if (!spec) return;
    const rawImg = mapAsset(spec.src);
    if (!rawImg.complete || !rawImg.naturalWidth) {
      rawImg.onload = () => { if (curView === 'map') drawMap(); };
      return;
    }
    const img = featheredImage(rawImg, atlasNum(reg.baseFeather, 0.16));
    const pts = atlasChaikin(reg.polygon, 3).map(p => atlasWorldScreen(p));
    if (pts.length < 3) return;
    const box = atlasBBox(pts);
    ctx.save();
    // 按本级轮廓裁切：底图仍 contain 完整展示、不缩放裁边，只在本级区域内显形；
    // 切线落在同一条轮廓的海岸湿边下方，由湿边收口，不会露硬边。
    atlasPath(ctx, pts);
    ctx.clip();
    ctx.globalAlpha = atlasNum(reg.baseOpacity, reg.shape === 'land' ? 0.42 : 0.5);
    drawContain(ctx, img, box.x, box.y, box.w, box.h);
    ctx.restore();
  }

  // 嵌套区域配色：按嵌套深度取不同色相，父级赭、子级苔绿、再深一级紫檀。
  // 不能只看 level：数据里 越国 与 岚州/溪州/蔺州 同为 L2，会全部撞成同一个棕色边界。
  const ATLAS_DEPTH_TINTS = ['#A66A45', '#5F7A63', '#6E5A78'];
  function atlasRegionTint(reg) {
    if (reg.shape === 'sea') return ATLAS_THEME.water;
    if (reg.shape === 'void') return '#8A7185';
    const depth = reg.layer ? atlas2dAncestorChain(reg.layer).length : 2;
    return ATLAS_DEPTH_TINTS[Math.min(ATLAS_DEPTH_TINTS.length - 1, Math.max(0, depth - 2))];
  }

  // L2 区域：在父级 L1 面内铺一层低透明度水洗，用湿边代替硬边界，表达被包裹
  function drawAtlasSubRegion(ctx, reg, rect) {
    if (!reg || !reg.polygon || reg.polygon.length < 3) return;
    const pts = atlasChaikin(reg.polygon, 2).map(p => atlasWorldScreen(p));
    if (pts.length < 3) return;
    const b = atlasBBox(pts);
    const tint = atlasRegionTint(reg);
    const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
    // 面积越大越淡，小州小国反而要更实一点，否则层级面只看得见最大的那个
    const span = Math.max(60, Math.max(b.w, b.h));
    const a0 = 0.10 + Math.min(0.12, 120 / span);
    ctx.save();
    // 水洗路径支持「洞」：同级区域重叠的那一块只由面积大的一方上色
    const addLoop = poly => {
      const pp = atlasChaikin(poly, 2).map(p => atlasWorldScreen(p));
      if (pp.length < 3) return;
      ctx.moveTo(pp[0].x, pp[0].y);
      for (let i = 1; i < pp.length; i++) ctx.lineTo(pp[i].x, pp[i].y);
      ctx.closePath();
    };
    const buildWashPath = () => {
      ctx.beginPath();
      addLoop(reg.polygon);
      (reg.holes || []).forEach(addLoop);
    };
    buildWashPath();
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(8, Math.max(b.w, b.h) * 0.62));
    g.addColorStop(0, atlasRgba(tint, a0));
    g.addColorStop(0.6, atlasRgba(tint, a0 * 0.65));
    g.addColorStop(1, atlasRgba(tint, a0 * 0.2));
    ctx.fillStyle = g;
    ctx.fill('evenodd');
    // 水洗纹理：灰阶水渍铺在渐变上，避免整片纯色；正片叠底让斑驳压进纸里
    const wash = mapAsset(ATLAS_SUPPORT.wash);
    if (wash.complete && wash.naturalWidth) {
      if (!ATLAS_WASH_PATTERN) {
        ATLAS_WASH_PATTERN = ctx.createPattern(wash, 'repeat');
        if (ATLAS_WASH_PATTERN && ATLAS_WASH_PATTERN.setTransform && typeof DOMMatrix === 'function') {
          ATLAS_WASH_PATTERN.setTransform(new DOMMatrix([0.45, 0, 0, 0.45, 0, 0]));
        }
      }
      if (ATLAS_WASH_PATTERN) {
        // 纹理锚在世界坐标：缩放/平移时跟着地图走，不会在纸面上「游」
        if (ATLAS_WASH_PATTERN.setTransform && typeof DOMMatrix === 'function') {
          const kx = mapView.kx || mapView.k || 1, ky = mapView.ky || kx;
          const tile = 25 * kx / 1024;
          ATLAS_WASH_PATTERN.setTransform(new DOMMatrix([tile, 0, 0, 25 * ky / 1024, mapView.x, mapView.y]));
        }
        ctx.globalCompositeOperation = 'multiply';
        ctx.globalAlpha = 0.3;
        ctx.fillStyle = ATLAS_WASH_PATTERN;
        ctx.fill('evenodd');
        ctx.globalCompositeOperation = 'source-over';
        ctx.globalAlpha = 1;
      }
    }
    // 湿边：宽描边 + 阴影把边界化开，再压一条几乎看不见的墨线收形
    ctx.strokeStyle = atlasRgba(tint, a0 * 0.8);
    ctx.lineWidth = Math.max(5, rect.width * 0.005);
    ctx.shadowColor = atlasRgba(tint, a0);
    ctx.shadowBlur = Math.max(8, rect.width * 0.007);
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.10);
    ctx.lineWidth = 1;
    ctx.stroke();
    // 边界云气：沿边撒雾带，把多边形的直边和两区硬缝压掉
    const cloud = mapAsset(ATLAS_SUPPORT.edgeCloud);
    if (cloud.complete && cloud.naturalWidth && Math.max(b.w, b.h) > 110) {
      const step = Math.max(96, rect.width * 0.065);
      let k = 0;
      for (let i = 0; i < pts.length; i++) {
        const a = pts[i], next = pts[(i + 1) % pts.length];
        const len = Math.hypot(next.x - a.x, next.y - a.y);
        if (len < 4) continue;
        const ang = Math.atan2(next.y - a.y, next.x - a.x);
        for (let d = step * 0.5; d < len; d += step, k++) {
          const t = d / len;
          const cw = step * 1.5, ch = cw * 0.25;
          ctx.save();
          ctx.translate(a.x + (next.x - a.x) * t, a.y + (next.y - a.y) * t + ((k % 3) - 1) * 2);
          ctx.rotate(ang);
          ctx.globalAlpha = 0.3;
          ctx.drawImage(cloud, -cw / 2, -ch / 2, cw, ch);
          ctx.restore();
        }
      }
    }
    ctx.restore();
  }

  function drawAtlasLand(ctx, reg, rect) {
    if (!reg.polygon) return;
    const pts = atlasChaikin(reg.polygon, 3).map(p => atlasWorldScreen(p));
    if (pts.length < 3) return;
    const b = atlasBBox(pts);
    ctx.save();
    atlasPath(ctx, pts);
    // 陆块要有可辨识的底色：只靠底形图时，大陆在纸上几乎和空白纸一样
    const g = ctx.createLinearGradient(0, b.y, 0, b.y + b.h);
    g.addColorStop(0, 'rgba(214,193,157,0.12)');
    g.addColorStop(0.55, 'rgba(208,186,148,0.17)');
    g.addColorStop(1, 'rgba(196,172,132,0.21)');
    ctx.fillStyle = g;
    ctx.fill();
    // 低频水彩斑驳，避免整块死板
    ctx.save();
    atlasPath(ctx, pts);
    ctx.clip();
    [
      [0.30, 0.30, 0.40, 0.26, 0.035],
      [0.62, 0.52, 0.30, 0.20, 0.028],
      [0.44, 0.76, 0.36, 0.16, 0.024]
    ].forEach(([fx, fy, fw, fh, a], i) => {
      ctx.beginPath();
      ctx.ellipse(b.x + b.w * fx, b.y + b.h * fy, b.w * fw, b.h * fh, 0.2, 0, Math.PI * 2);
      ctx.fillStyle = i % 2 ? `rgba(246,241,228,${a})` : `rgba(150,120,80,${a})`;
      ctx.fill();
    });
    ctx.restore();
    // 海岸湿边：宽描边 + 阴影把边界化开，再压一条很淡的墨线收形
    ctx.save();
    atlasPath(ctx, pts);
    ctx.strokeStyle = 'rgba(150,124,86,0.16)';
    ctx.lineWidth = Math.max(8, rect.width * 0.007);
    ctx.shadowColor = 'rgba(120,96,64,0.22)';
    ctx.shadowBlur = Math.max(10, rect.width * 0.009);
    ctx.stroke();
    ctx.restore();
    ctx.save();
    atlasPath(ctx, pts);
    ctx.strokeStyle = 'rgba(96,78,54,0.15)';
    ctx.lineWidth = 1.1;
    ctx.stroke();
    ctx.restore();
    ctx.restore();
  }

  function drawAtlasWaterPoly(ctx, pts, rect, opt) {
    if (!pts || pts.length < 3) return;
    const screen = pts.map(p => atlasWorldScreen(p));
    const b = atlasBBox(screen);
    ctx.save();
    atlasPath(ctx, screen);
    const g = ctx.createLinearGradient(0, b.y, 0, b.y + b.h);
    g.addColorStop(0, atlasRgba(ATLAS_THEME.water, opt.top));
    g.addColorStop(0.62, atlasRgba(ATLAS_THEME.water, opt.mid));
    g.addColorStop(1, atlasRgba('#4F7179', opt.bottom));
    ctx.fillStyle = g;
    ctx.fill();

    // 低频水彩斑驳：代码生成的湿边/水痕，不依赖固定纹理
    ctx.save();
    atlasPath(ctx, screen);
    ctx.clip();
    [
      [0.22, 0.24, 0.42, 0.22, 0.05],
      [0.55, 0.16, 0.46, 0.18, 0.04],
      [0.34, 0.58, 0.34, 0.14, 0.04],
      [0.68, 0.52, 0.30, 0.16, 0.035],
      [0.15, 0.72, 0.38, 0.12, 0.03]
    ].forEach(([fx, fy, fw, fh, a], i) => {
      ctx.beginPath();
      ctx.ellipse(b.x + b.w * fx, b.y + b.h * fy, b.w * fw, b.h * fh, 0.25, 0, Math.PI * 2);
      ctx.fillStyle = i % 2 ? `rgba(246,248,242,${a})` : `rgba(58,84,91,${a})`;
      ctx.fill();
    });
    ctx.restore();

    // 可选海面纹理：默认关闭，避免固定纹理的矩形边缘
    if (opt.texture) {
      const tex = mapAsset(ATLAS_SUPPORT.sea);
      if (tex.complete && tex.naturalWidth) {
        ctx.save();
        ctx.globalAlpha = 0.18;
        ctx.clip();
        drawBoxCover(ctx, tex, b);
        ctx.restore();
      } else if (!tex.complete) tex.onload = () => { if (curView === 'map') drawMap(); };
    }

    // 波纹：clip 内横线，越靠下越淡
    ctx.save();
    atlasPath(ctx, screen);
    ctx.clip();
    const gap = Math.max(34, rect.height * 0.064);
    for (let y = b.y + gap * 1.5; y < b.y + b.h; y += gap) {
      ctx.beginPath();
      for (let x = b.x - 8; x <= b.x + b.w + 8; x += 7) {
        const yy = y + Math.sin((x - b.x) * 0.045 + y * 0.012) * 2.3;
        if (x === b.x - 8) ctx.moveTo(x, yy); else ctx.lineTo(x, yy);
      }
      ctx.strokeStyle = `rgba(244,246,241,${0.085 + Math.min(0.045, (y - b.y) / Math.max(b.h, 1) * 0.045)})`;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
    ctx.restore();

    // 海岸：先一圈模糊湿边，再压一条细墨线
    ctx.save();
    atlasPath(ctx, screen);
    ctx.strokeStyle = atlasRgba('#5B7A80', 0.20);
    ctx.lineWidth = 10;
    ctx.shadowColor = atlasRgba('#5B7A80', 0.34);
    ctx.shadowBlur = 16;
    ctx.stroke();
    ctx.restore();
    ctx.save();
    atlasPath(ctx, screen);
    ctx.strokeStyle = atlasRgba('#456469', opt.coast);
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();
    ctx.restore();
  }

  function drawAtlasSea(ctx, reg, rect) {
    drawAtlasWaterPoly(ctx, atlasChaikin(reg.polygon, 3), rect, {
      top: 0.12, mid: 0.27, bottom: 0.36,
      coast: 0.48,
      texture: ATLAS.seaTexture === true
    });
  }
  function drawAtlasVoid(ctx, reg, rect) {
    if (!reg.polygon) return;
    const pts = atlasChaikin(reg.polygon, 2).map(p => atlasWorldScreen(p));
    ctx.save();
    atlasPath(ctx, pts);
    ctx.fillStyle = 'rgba(243,236,221,0.62)';
    ctx.shadowColor = 'rgba(90,70,40,0.20)';
    ctx.shadowBlur = 18;
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = 'rgba(201,185,143,0.80)';
    ctx.lineWidth = 1.3;
    ctx.setLineDash([7, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.strokeStyle = 'rgba(59,51,42,0.20)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.restore();
  }

  function drawAtlasRidgeFallback(ctx, ridge) {
    const pts = smoothWorldPoints(ridge.points).map(p => atlasWorldScreen(p));
    if (pts.length < 2) return;
    const z = mapZoomScale();
    ctx.save();
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.22);
    ctx.lineWidth = 7 * z;
    ctx.lineJoin = 'round';
    drawPolyline(ctx, pts);
    ctx.stroke();
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.55);
    ctx.lineWidth = Math.max(1.2, (ridge.width || 1.8) * 0.9) * z;
    drawPolyline(ctx, pts);
    ctx.stroke();
    ctx.restore();
  }
  function smoothWorldPoints(points) {
    const raw = (points || []).map(p => ({ x: p[0], y: p[1] }));
    return atlasSmoothPoints(raw, 10);
  }
  function drawAtlasStamp(ctx, spec, rect, nodesById) {
    const asset = ATLAS_STAMP_BY_ID[spec.asset];
    if (!asset) return false;
    const rawImg = mapAsset(asset.src);
    if (!rawImg.complete || !rawImg.naturalWidth) {
      rawImg.onload = () => { if (curView === 'map') drawMap(); };
      return false;
    }
    // 建筑/岛屿是白底水彩，羽化只削边，纸色仍会露成浅色方块，故默认多削一圈
    const typeFeather = { architecture: 0.12, stamp: 0.12 };
    const img = featheredImage(rawImg, atlasNum(spec.feather, typeFeather[asset.type] || 0.08));
    let cx = atlasNum(spec.x, 50), cy = atlasNum(spec.y, 50);
    let node = null;
    if (spec.attach) {
      if (!nodesById || !nodesById.has(spec.attach)) return false;
      node = nodesById.get(spec.attach);
      if (node.layer && map2dLayer !== 'all' && node.layer !== map2dLayer) return false;
      cx = node.x;
      cy = node.y + atlasNum(spec.offsetY, 0);
    } else if (spec.layer && map2dLayer !== 'all' && spec.layer !== map2dLayer) {
      return false;
    }
    const defaults = { terrain: 14, water: 10, architecture: 8, vegetation: 6, stamp: 7 };
    const wWorld = atlasNum(spec.w, defaults[asset.type] || 8);
    const p = atlasWorldScreen([cx, cy]);
    const x = p.x;
    const y = p.y;
    const w = wWorld / 100 * rect.width * mapZoomScale();
    const h = w * img.naturalHeight / img.naturalWidth;
    const pivot = spec.anchor === 'center' ? [0.5, 0.5] : (asset.pivot || [0.5, 0.875]);
    ctx.save();
    ctx.translate(x, y);
    if (spec.rotation) ctx.rotate(spec.rotation * Math.PI / 180);
    if (spec.flip) ctx.scale(-1, 1);
    ctx.globalAlpha = atlasNum(spec.opacity, 0.86);
    // 正片叠底：白底让出纸色，只留墨线与设色，素材才像画在图上而不是贴上去
    // 山形类底件压在海面上时同样需要叠底，否则山体自带的水彩色会把海面盖成一块实色。
    if (asset.type === 'architecture' || asset.type === 'stamp' || (asset.type === 'terrain' && spec.attach)) {
      ctx.globalCompositeOperation = 'multiply';
    }
    // L4 建筑先垫一层台基，形成「院里有殿」的层叠感
    const plinth = node && placeLevel(node.ref) === 4 && asset.type === 'architecture' && spec.plinth !== false
      ? ATLAS_STAMP_BY_ID.geo_l4_plinth_01 : null;
    if (plinth) {
      const pi = mapAsset(plinth.src);
      if (pi.complete && pi.naturalWidth) {
        const pw = w * 1.24, ph = pw * img.naturalHeight / img.naturalWidth;
        ctx.globalAlpha = 0.55;
        ctx.drawImage(pi, -pw * pivot[0], -ph * pivot[1] + h * 0.04, pw, ph);
        ctx.globalAlpha = atlasNum(spec.opacity, 0.86);
      }
    }
    ctx.drawImage(img, -w * pivot[0], -h * pivot[1], w, h);
    ctx.restore();
    const box = { x: x - w * pivot[0] - 2, y: y - h * pivot[1] - 2, w: w + 4, h: h + 4 };
    if (node) {
      node._hasStamp = true;
      node._stampBox = box;
    }
    return { box, architecture: asset.type === 'architecture' };
  }
  function drawAtlasStamps(ctx, rect) {
    const list = Array.isArray(ATLAS.stamps) ? ATLAS.stamps.slice() : [];
    const nodes = mapModel.nodes || [];
    const nodesById = new Map(nodes.map(n => [n.id, n]));
    nodes.forEach(n => { n._hasStamp = false; n._stampBox = null; n._markerDy = 0; });
    list.sort((a, b) => atlasNum(a.order, 0) - atlasNum(b.order, 0));
    let drawn = 0;
    const boxes = [];
    const explicit = new Set();
    list.forEach(s => {
      if (s.attach) explicit.add(s.attach);
      const out = drawAtlasStamp(ctx, s, rect, nodesById);
      if (!out) return;
      drawn++;
      if (out.architecture && out.box) boxes.push({ id: s.attach || null, box: out.box });
    });
    // 显式清单之外的地点自动兜底配图，避免地图上只有零星几个点有建筑
    const regionIds = new Set((mapModel.regions || []).map(r => r.layer).filter(Boolean));
    nodes.forEach(n => {
      if (!n.id || explicit.has(n.id) || regionIds.has(n.id)) return;
      const pick = atlasAutoStamp(n);
      if (!pick) return;
      const rankScale = n.rank === 1 ? 1.1 : (n.rank === 3 ? 0.85 : 1);
      // L4 是院落内部建筑，再小一档，才不会盖住它所属的 L3 城
      const levelScale = placeLevel(n.ref) === 4 ? 0.62 : 1;
      const out = drawAtlasStamp(ctx, { asset: pick.asset, attach: n.id, w: pick.w * rankScale * levelScale }, rect, nodesById);
      if (!out) return;
      drawn++;
      if (out.architecture && out.box) boxes.push({ id: n.id, box: out.box });
    });
    return { drawn, boxes };
  }

  function drawAtlasTerrain(ctx, rect) {
    const terrain = mapModel.terrain || {};
    const nodesById = new Map((mapModel.nodes || []).map(n => [n.id, n]));
    const visibleRegions = new Set((mapModel.regions || []).map(r => r.id));
    const featureVisible = f => !f.region || visibleRegions.has(f.region);

    // 山脊：默认直接使用手绘底件 ridge；无图时退回代码墨线
    (terrain.ridges || []).filter(featureVisible).forEach((ridge, i) => {
      const pts = ridge.points || [];
      if (ATLAS.terrainStamps !== false && pts.length >= 2) {
        const b = atlasBBox(pts);
        const ridgeId = (i % 2 && ATLAS_STAMP_BY_ID.terrain_ridge_02) ? 'terrain_ridge_02' : 'terrain_ridge_01';
        const w = Math.max(8, Math.min(24, b.w * 1.35 + 5));
        drawAtlasStamp(ctx, {
          asset: ridgeId, x: b.x + b.w / 2, y: Math.min(96, b.y + b.h + 1.5),
          w, opacity: 0.62
        }, rect, nodesById);
      } else {
        drawAtlasRidgeFallback(ctx, ridge);
      }
    });

    // 河流：双线水脉，不用固定底件
    (terrain.rivers || []).filter(featureVisible).forEach(r => {
      const pts = smoothWorldPoints(r.points).map(p => atlasWorldScreen(p));
      if (pts.length < 2) return;
      const z = mapZoomScale();
      const w = Math.max(1.2, (r.width || 1) * rect.width / 100 * 0.55) * z;
      ctx.save();
      ctx.lineCap = 'round';
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.water, 0.22);
      ctx.lineWidth = w * 3.2;
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.water, 0.62);
      ctx.lineWidth = w;
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.strokeStyle = 'rgba(245,247,242,0.45)';
      ctx.lineWidth = Math.max(0.7, w * 0.35);
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.restore();
    });

    (terrain.lakes || []).filter(featureVisible).forEach(lake => {
      drawAtlasWaterPoly(ctx, atlasChaikin(lake.polygon, 2), rect, {
        top: 0.18, mid: 0.34, bottom: 0.38, coast: 0.32, texture: false
      });
    });

    (terrain.islets || []).filter(() => map2dLayer === 'all' || !mapModel.regions.length || (mapModel.regions || []).some(r => r.shape === 'sea')).forEach(islet => {
      const p = atlasWorldScreen([islet.x, islet.y]);
      const x = p.x, y = p.y;
      const r = Math.max(2.5, (islet.r || 1.2) / 100 * rect.width) * mapZoomScale();
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(x, y, r * 1.35, r * 0.78, 0, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(232,220,197,0.86)';
      ctx.shadowColor = 'rgba(90,70,40,0.22)';
      ctx.shadowBlur = 6;
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.32);
      ctx.lineWidth = 0.9;
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(x - r * 0.45, y - r * 0.12);
      ctx.lineTo(x, y - r * 0.62);
      ctx.lineTo(x + r * 0.38, y - r * 0.08);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.26);
      ctx.stroke();
      ctx.restore();
    });
  }

