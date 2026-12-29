/* Novel Atlas viewer · 局部图（双尺度的第二尺度）
   职责：buildDetailModel / drawDetailMap / 抽屉壳 / 下钻与返回 / 主图定位
   主图看关系，局部图看下辖：只处理容器的直接子地点，不加载 stamp，像素场分地盘 + 几何符号 + 名字。 */

  let mapDetailStack = [];       // 抽屉里面包屑的地点 id，从外到内；栈顶是正在展示的
  let mapDetailModel = null;     // 栈顶的局部图模型
  let mapDetailInfoId = null;    // 抽屉正在显示某个地点的详情（而不是局部图）时的 id
  let mapDetailHover = null;     // 局部图里悬停/聚焦的子地点 id

  function atlasDetailView() {
    const raw = ATLAS.detailView;
    const d = raw && typeof raw === 'object' ? raw : {};
    return {
      enabled: d.enabled !== false,
      mode: d.mode === 'list' ? 'list' : 'pixel-field',
      grid: Math.max(48, Math.min(240, Math.round(atlasNum(d.grid, 120)))),
      // 从主图进来之后最多还能在抽屉里下钻几层；L4 本来就不提供下钻
      maxDepth: Math.max(1, Math.min(4, Math.floor(atlasNum(d.maxDepth, 4))))
    };
  }

  /* ---------- 模型 ---------- */
  // 局部图有自己的 0–100 正方形画布。主图纵向被压到约 1/3，换算时把 y 拉回视觉比例。
  const DETAIL_SPREAD = 30;      // 子地点离画布中心最远多少（局部单位）
  const DETAIL_SCALE_CAP = 14;   // 主图上的坐标差放大到局部画布时的倍数上限
  const DETAIL_MIN_GAP = 13;     // 两个子地点的符号+名字之间至少隔这么远

  function atlasDetailEllipse(cx, cy, rx, ry, n = 40) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = Math.PI * 2 * i / n;
      out.push([cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]);
    }
    return out;
  }

  // 均匀铺开：少量用固定阵型，多的用向日葵排布（黄金角，确定性的，没有随机种子）
  function atlasDetailUniform(n) {
    const fixed = {
      2: [[-19, 0], [19, 0]],
      3: [[0, -20], [-19, 13], [19, 13]],
      4: [[-18, -17], [18, -17], [-18, 17], [18, 17]],
      5: [[0, -24], [-23, -6], [23, -6], [-14, 21], [14, 21]],
      6: [[-22, -15], [0, -19], [22, -15], [-22, 15], [0, 19], [22, 15]]
    };
    if (fixed[n]) return fixed[n].map(([x, y]) => [50 + x, 50 + y]);
    const GOLD = Math.PI * (3 - Math.sqrt(5)), R = 36;
    return Array.from({ length: n }, (_, i) => {
      const r = R * Math.sqrt((i + 0.6) / n), a = i * GOLD;
      return [50 + Math.cos(a) * r, 50 + Math.sin(a) * r];
    });
  }

  // 符号碰撞：两两推开到至少 minDist，并留在父级轮廓里。建模型时一次算定，不是逐帧避让。
  function atlasDetailRelax(pts, minDist, radii) {
    for (let pass = 0; pass < 40; pass++) {
      let moved = false;
      for (let i = 0; i < pts.length; i++) {
        for (let j = i + 1; j < pts.length; j++) {
          const a = pts[i], b = pts[j];
          let dx = b.lx - a.lx, dy = b.ly - a.ly;
          let d = Math.hypot(dx, dy);
          if (d >= minDist) continue;
          if (d < 1e-6) { dx = 1; dy = (atlasHash(a.id) % 7) - 3; d = Math.hypot(dx, dy); }
          const push = (minDist - d) / 2 / d;
          a.lx -= dx * push; a.ly -= dy * push;
          b.lx += dx * push; b.ly += dy * push;
          moved = true;
        }
      }
      pts.forEach(p => {
        const dx = p.lx - 50, dy = p.ly - 50;
        const q = Math.hypot(dx / radii[0], dy / radii[1]);
        if (q > 1) { p.lx = 50 + dx / q; p.ly = 50 + dy / q; }
      });
      if (!moved) break;
    }
  }

  // 核的权重（占地盘大小）：rank1 1.3 / rank3 0.85；attrs.extent 可顶替，权重下限 0.8。
  function atlasDetailWeight(kid) {
    const ext = kid.ref && kid.ref.attrs && kid.ref.attrs.extent;
    let w = kid.rank === 1 ? 1.3 : (kid.rank === 3 ? 0.85 : 1);
    if (typeof ext === 'number' && ext > 0) w = 0.5 + 0.5 * Math.sqrt(ext);
    return Math.max(0.8, Math.min(2.5, w));
  }

  // 抽屉里还能不能继续往下展开：有下辖，且不是 L4（L4 只打开详情）
  function atlasDetailDrillable(place) {
    return !!place && placeLevel(place) <= 3 && (placeChildren.get(place.id) || []).length > 0;
  }

  /** 局部图模型：只取容器的直接子地点。coordinates 有坐标按坐标（无坐标进未定位）；
      uniform 无坐标或全挤一点时均匀铺开；list 子地点 <2 或 mode=list 时不画分区。
      像素场在父级轮廓内瓜分地盘，同父互斥。 */
  function buildDetailModel(placeId) {
    const cfg = atlasDetailView();
    const place = placeById.get(placeId);
    const model = {
      id: placeId, name: place ? place.name : placeId, level: place ? placeLevel(place) : 0,
      path: [], kids: [], parts: null, frame: null, layout: 'list', unlocated: [],
      note: '', future: 0
    };
    if (!place || !MAP_LAYOUT) return model;
    model.path = placePath(place).map(p => ({
      id: p.id, name: p.name, level: placeLevel(p), kids: (placeChildren.get(p.id) || []).length
    }));
    // 当前进度（placeChildren 已经按 cutoff 裁过）+ 时间切片下仍可见的直接子地点
    const all = placeChildren.get(placeId) || [];
    const slice = activeMapSlice();
    const sliceNodes = new Set((slice && slice.nodes) || []);
    const sliceRegions = new Set((slice && slice.regions) || []);
    const sliceOn = !!(slice && (sliceNodes.size || sliceRegions.size));
    const shown = sliceOn ? all.filter(k => {
      if (sliceNodes.has(k.id)) return true;
      const region = map2dRegionOf(k.id);
      return !!(region && sliceRegions.has(region.id));
    }) : all;
    const fullKids = (FULL_D && Array.isArray(FULL_D.places))
      ? FULL_D.places.filter(p => p.parent === placeId).length : all.length;
    model.future = Math.max(fullKids - all.length, 0) + (all.length - shown.length);

    const nodeOf = new Map((MAP_LAYOUT.nodes || []).map(n => [n.place, n]));
    model.kids = shown.map(k => {
      const n = nodeOf.get(k.id);
      const has = !!(n && isFinite(n.x) && isFinite(n.y));
      return {
        id: k.id, name: k.name, level: placeLevel(k), firstCh: k.first_ch || 0, rank: (n && n.rank) || 2,
        glyph: atlasGlyphOf({ id: k.id, name: k.name, marker: n ? n.marker : null, ref: k }),
        ref: k, kids: (placeChildren.get(k.id) || []).length,
        isContainer: atlasDetailDrillable(k),
        x: has ? n.x : null, y: has ? n.y : null
      };
    });
    const kids = model.kids;
    if (!kids.length) {
      model.note = model.future ? '当前进度没有可见的子地点。' : '没有下级地点记录。';
      return model;
    }
    if (cfg.mode === 'list' || kids.length < 2) {
      model.note = cfg.mode === 'list' ? '' : `只有 ${kids.length} 个直接子地点，不画分区。`;
      return model;
    }

    const self = nodeOf.get(placeId);
    const located = kids.filter(k => k.x != null);
    let placed = null;
    if (located.length) {
      const cx0 = self && isFinite(self.x) ? self.x
        : located.reduce((s, k) => s + k.x, 0) / located.length;
      const cy0 = self && isFinite(self.y) ? self.y
        : located.reduce((s, k) => s + k.y, 0) / located.length;
      let span = 0;
      located.forEach(k => {
        span = Math.max(span, Math.abs(k.x - cx0), Math.abs(k.y - cy0) * ATLAS_SURFACE_ASPECT);
      });
      // 全挤在同一个点上（近到分不开）：坐标用不上，改按均匀铺开
      if (span * DETAIL_SCALE_CAP >= 10) {
        const s = Math.min(DETAIL_SCALE_CAP, DETAIL_SPREAD / span);
        located.forEach(k => {
          k.lx = 50 + (k.x - cx0) * s;
          k.ly = 50 + (k.y - cy0) * ATLAS_SURFACE_ASPECT * s;
        });
        placed = located;
        model.layout = 'coordinates';
        model.unlocated = kids.filter(k => k.x == null).map(k => k.id);
      }
    }
    if (!placed) {
      placed = kids;
      atlasDetailUniform(kids.length).forEach(([x, y], i) => { kids[i].lx = x; kids[i].ly = y; });
      model.layout = 'uniform';
    }

    // 父级轮廓：包住所有子地点的椭圆，作为地盘的裁剪边界
    let ex = 0, ey = 0;
    placed.forEach(k => { ex = Math.max(ex, Math.abs(k.lx - 50)); ey = Math.max(ey, Math.abs(k.ly - 50)); });
    const rx = model.layout === 'uniform' ? 46 : Math.min(46, Math.max(26, ex + 17));
    const ry = model.layout === 'uniform' ? 44 : Math.min(44, Math.max(24, ey + 15));
    atlasDetailRelax(placed, DETAIL_MIN_GAP, [rx, ry]);
    model.frame = atlasDetailEllipse(50, 50, rx, ry);

    const items = placed.map(k => ({
      id: k.id, clip: model.frame, kernels: [{ x: k.lx, y: k.ly, r: atlasDetailWeight(k) }]
    }));
    const masks = atlas2dSurfaceMasks(items, { grid: cfg.grid, aspect: 1 });
    model.parts = [];
    placed.forEach(k => {
      const mask = masks.get(k.id);
      const s = mask ? atlas2dSurfaceFromMask(mask, { grid: cfg.grid }) : null;
      if (!s) return;
      model.parts.push({ id: k.id, polygon: s.polygon, holes: s.holes || [], parts: s.parts || [] });
    });
    model.note = model.layout === 'coordinates'
      ? '按子地点在主图中的示意坐标分区；方位与比例非精确'
      : '子地点没有示意坐标：按数量均匀分区，只表达隶属，不表达方位';
    return model;
  }

  // 地盘配色跟分支走（陆青绿/海青蓝/界面紫檀），同分支内按 id 选变体。
  const DETAIL_TINTS = {
    continent: ['#5F7F66', '#6E8A57', '#A8874F'],
    ocean: ['#5E8A80', '#5F7089', '#6E8E96'],
    realm: ['#7A5F7C', '#86625A', '#8A7185']
  };
  function atlasDetailTint(id, branch) {
    const fam = DETAIL_TINTS[branch] || DETAIL_TINTS.continent;
    return fam[atlasHash(String(id)) % fam.length];
  }

  /* ---------- 抽屉壳 ---------- */
  // 栈只放能展开的容器；mapDetailInfoId 是正在看的地点；mapDetailBase/maxDepth 限制下钻层数。
  let mapDetailBase = 0;

  function mapDetailOpen() {
    const d = document.getElementById('mapDrawer');
    return d && !d.hidden ? d : null;
  }

  /** 主图节点统一去向：示意 2D 下容器开局部图，其余开地点详情，共用抽屉壳；返回 false 交右侧面板。 */
  function openMapNode(id) {
    const node = mapModel && mapModel.nodes ? mapModel.nodes.find(n => n.id === id) : null;
    if (mapMode !== 'map2d' || !mapModel || mapModel.fallback || !MAP_LAYOUT) return false;
    if (!document.getElementById('mapDrawer') || !atlasDetailView().enabled) return false;
    // 抽屉和右侧面板都在右边，别叠在一起
    if (typeof closePanel === 'function') closePanel();
    if (node && node.isContainer) mapDetailJump(id);
    else mapDetailShowInfo(id, true);
    mapDetailBase = mapDetailStack.length;
    return true;
  }

  // 从抽屉外看某个地点的详情：栈 = 它那些还能展开的祖先
  function mapDetailShowInfo(placeId, fromOutside) {
    const place = placeById.get(placeId);
    if (!place) return;
    if (fromOutside) {
      mapDetailStack = placePath(place).filter(p => atlasDetailDrillable(p)).map(p => p.id);
    }
    mapDetailInfoId = placeId;
    renderMapDetail();
  }

  // 区块/势力入口统一看地点详情：走抽屉（即使地点是 L3 容器也不开局部图）；抽屉不可用回落右侧面板
  function openMapDetail(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    if (mapMode === 'map2d' && mapModel && !mapModel.fallback && MAP_LAYOUT
        && document.getElementById('mapDrawer') && atlasDetailView().enabled) {
      if (typeof closePanel === 'function') closePanel();
      mapDetailShowInfo(placeId, true);
      mapDetailBase = mapDetailStack.length;
      return;
    }
    openMapPlace(placeId);
  }

  // 抽屉里点了一个地点：还能往下展开、也没到 maxDepth 的，换到它的局部图；否则显示它的详情
  function mapDetailFollow(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    const withinDepth = mapDetailStack.length - mapDetailBase < atlasDetailView().maxDepth;
    if (atlasDetailDrillable(place) && withinDepth) mapDetailJump(placeId);
    else mapDetailShowInfo(placeId, false);
  }

  // 下钻 / 面包屑共用：栈 = 这条路径上还能展开的祖先 + 它自己
  function mapDetailJump(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    mapDetailStack = placePath(place)
      .filter(p => p.id === placeId || atlasDetailDrillable(p)).map(p => p.id);
    mapDetailInfoId = null;
    renderMapDetail();
  }

  function mapDetailBack() {
    if (mapDetailInfoId) { mapDetailInfoId = null; renderMapDetail(); return; }
    if (mapDetailStack.length > 1) { mapDetailStack.pop(); renderMapDetail(); }
  }

  function closeMapDetail() {
    const drawer = document.getElementById('mapDrawer');
    if (drawer) drawer.hidden = true;
    mapDetailStack = [];
    mapDetailModel = null;
    mapDetailInfoId = null;
    mapDetailHover = null;
    mapDetailBase = 0;
  }

  function renderMapDetail() {
    const drawer = document.getElementById('mapDrawer');
    if (!drawer || (!mapDetailStack.length && !mapDetailInfoId)) return;
    const top = mapDetailStack.length ? mapDetailStack[mapDetailStack.length - 1] : null;
    mapDetailModel = top && !mapDetailInfoId ? buildDetailModel(top) : null;
    mapDetailHover = null;
    drawer.hidden = false;

    // 面包屑：从最外层到当前；还能展开的祖先可以点开它自己的局部图
    const path = mapDetailInfoId
      ? placePath(placeById.get(mapDetailInfoId)).map(p => ({ id: p.id, name: p.name }))
      : (mapDetailModel ? mapDetailModel.path : []);
    const crumbs = drawer.querySelector('.md-crumbs');
    crumbs.replaceChildren();
    path.forEach((p, i) => {
      if (i) crumbs.append(document.createTextNode(' › '));
      const last = i === path.length - 1;
      if (last || !atlasDetailDrillable(placeById.get(p.id))) {
        const b = document.createElement('b');
        b.textContent = p.name;
        if (last) b.className = 'md-cur';
        crumbs.append(b);
        return;
      }
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'md-crumb';
      b.textContent = p.name;
      b.title = `展开「${p.name}」的局部图`;
      b.addEventListener('click', () => mapDetailJump(p.id));
      crumbs.append(b);
    });

    const body = drawer.querySelector('.md-body');
    body.replaceChildren();
    body.scrollTop = 0;
    const legend = drawer.querySelector('.md-legend');
    legend.replaceChildren();

    if (mapDetailInfoId) {
      // 地点详情：复用点位详情的内容，仍留在抽屉里；「返回上一层」回到栈顶的局部图
      const host = document.createElement('div');
      body.append(host);
      renderMapPlace(host, mapDetailInfoId, mapDetailFollow);
    } else if (mapDetailModel) {
      const model = mapDetailModel;
      if (model.frame && model.parts && model.parts.length) {
        const stage = tplEl('tpl-map-detail-stage');
        model.kids.filter(k => k.lx != null && model.parts.some(p => p.id === k.id)).forEach(k => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'md-kid';
          b.style.left = k.lx + '%';
          b.style.top = k.ly + '%';
          b.title = `${k.name}${k.isContainer ? ` · 下辖 ${k.kids}，点击继续展开` : ''}`;
          b.setAttribute('aria-label', b.title);
          const enter = () => { mapDetailHover = k.id; drawDetailMap(); };
          const leave = () => { mapDetailHover = null; drawDetailMap(); };
          b.addEventListener('pointerenter', enter);
          b.addEventListener('pointerleave', leave);
          b.addEventListener('focus', enter);
          b.addEventListener('blur', leave);
          b.addEventListener('click', () => mapDetailFollow(k.id));
          stage.append(b);
        });
        body.append(stage);
        if (model.unlocated.length) {
          body.append(atlasDetailChipRow('未定位（没有示意坐标）', model.unlocated));
        }
      } else {
        body.append(atlasDetailChipRow('子地点', model.kids.map(k => k.id)));
      }
      if (model.note) {
        const note = tplEl('tpl-map-detail-note');
        note.textContent = model.note;
        body.append(note);
      }
      if (model.frame) legend.append(cloneTpl('tpl-map-detail-legend'));
    }

    drawer.querySelector('#mapDetailBack').disabled = !mapDetailInfoId && mapDetailStack.length <= 1;
    drawer.querySelector('#mapDetailBack').onclick = mapDetailBack;
    drawer.querySelector('#mapDetailClose').onclick = closeMapDetail;
    drawer.querySelector('#mapDetailLocate').onclick = () => {
      const id = mapDetailInfoId || top;
      closeMapDetail();
      mapFocusNode(id);
    };
    const png = drawer.querySelector('#mapDetailPng');
    png.hidden = !!mapDetailInfoId || !mapDetailModel || !mapDetailModel.frame;
    png.onclick = () => exportDetailPng();
    bindMapDetailGesture(drawer);
    if (mapDetailModel) drawDetailMap();
  }

  // 手机按住抽屉头部下滑关闭；用 onpointerdown 赋值避免重复渲染越绑越多。
  function bindMapDetailGesture(drawer) {
    const head = drawer.querySelector('.md-head');
    head.onpointerdown = e => {
      if (e.pointerType === 'mouse') return;
      const startY = e.clientY;
      let dy = 0;
      try { head.setPointerCapture(e.pointerId); } catch (err) { /* 指针已释放 */ }
      const move = ev => {
        dy = Math.max(0, ev.clientY - startY);
        drawer.style.transition = 'none';
        drawer.style.transform = `translateY(${dy}px)`;
      };
      const end = () => {
        head.removeEventListener('pointermove', move);
        head.removeEventListener('pointerup', end);
        head.removeEventListener('pointercancel', end);
        drawer.style.transition = '';
        drawer.style.transform = '';
        if (dy > 72) closeMapDetail();
      };
      head.addEventListener('pointermove', move);
      head.addEventListener('pointerup', end);
      head.addEventListener('pointercancel', end);
    };
  }

  // 一排可点的地点 chip（未定位 / 列表回退）：点的去向和地图上一致
  function atlasDetailChipRow(title, ids) {
    const row = tplEl('tpl-map-detail-list');
    row.querySelector('.md-list-title').textContent = `${title} · ${ids.length}`;
    const host = row.querySelector('.geo-chip-row');
    ids.forEach(id => {
      const p = placeById.get(id);
      if (!p) return;
      const b = tplEl('tpl-map-child-chip');
      b.querySelector('.geo-chip-name').textContent = p.name;
      b.querySelector('.geo-chip-ch').textContent = `第${p.first_ch || '—'}章`;
      b.addEventListener('click', () => mapDetailFollow(id));
      host.append(b);
    });
    return row;
  }

  /* ---------- 绘制 ---------- */
  function drawDetailMap() {
    const canvas = document.getElementById('mapDetailCanvas');
    const model = mapDetailModel;
    if (!canvas || !model || !model.frame) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    canvas.width = Math.round(rect.width * DPR);
    canvas.height = Math.round(rect.height * DPR);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    // 纸色底：不画建筑、底形、地形，也不请求任何 stamp 素材
    ctx.fillStyle = '#F7F1E4';
    ctx.fillRect(0, 0, rect.width, rect.height);

    const k = Math.min(rect.width, rect.height) / 100;
    const view = { k, x: (rect.width - 100 * k) / 2, y: (rect.height - 100 * k) / 2 };
    const P = pt => ({ x: view.x + pt[0] * k, y: view.y + pt[1] * k });
    const trace = rings => {
      ctx.beginPath();
      rings.forEach(raw => {
        const pp = raw.map(P);
        ctx.moveTo(pp[0].x, pp[0].y);
        for (let i = 1; i < pp.length; i++) ctx.lineTo(pp[i].x, pp[i].y);
        ctx.closePath();
      });
    };
    const branch = (model.kids[0].ref && model.kids[0].ref.branch) || 'continent';

    // 1) 父级轮廓：淡水洗，先把地盘的底铺出来
    trace([model.frame]);
    ctx.fillStyle = 'rgba(232,220,197,0.55)';
    ctx.fill();

    // 2) 地盘：每个子地点一块色块 + 一圈边界线；被顶成好几片的全部保留
    model.parts.forEach(part => {
      const tint = atlasDetailTint(part.id, branch);
      (part.parts.length ? part.parts : [{ polygon: part.polygon, holes: part.holes }])
        .forEach(piece => {
          trace([piece.polygon].concat(piece.holes || []));
          ctx.fillStyle = atlasRgba(tint, 0.28);
          ctx.fill('evenodd');
          ctx.lineJoin = 'round';
          ctx.strokeStyle = atlasRgba(atlasShade(tint, 0.74), 0.9);
          ctx.lineWidth = 1.3;
          ctx.stroke();
        });
    });

    // 3) 父级轮廓收形：比地盘边界粗一档，一眼看出「这块是父级的」
    trace([model.frame]);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.72);
    ctx.lineWidth = 2;
    ctx.stroke();

    // 4) 几何符号 + 名字 + 可下钻角标；悬停/键盘聚焦时亮环
    const size = Math.max(18, 22 * rect.width / 520);
    const font = Math.max(13, 14 * rect.width / 520);
    model.parts.forEach(part => {
      const kid = model.kids.find(x => x.id === part.id);
      if (!kid || kid.lx == null) return;
      const s = { x: view.x + kid.lx * k, y: view.y + kid.ly * k };
      const color = atlasGlyphColor({ id: kid.id, ref: kid.ref });
      const hot = mapDetailHover === kid.id;
      drawAtlasGlyph(ctx, kid.glyph, s.x, s.y, size, color, hot);
      if (hot) {
        // 悬停时把它那块地盘再描一圈，符号和地盘对得上号
        ctx.save();
        (part.parts.length ? part.parts : [{ polygon: part.polygon, holes: part.holes }])
          .forEach(piece => {
            trace([piece.polygon].concat(piece.holes || []));
            ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.85);
            ctx.lineWidth = 2;
            ctx.stroke();
          });
        ctx.restore();
      }
      ctx.save();
      ctx.font = `${kid.rank === 1 ? '600 ' : ''}${font}px -apple-system,"PingFang SC",sans-serif`;
      const tw = ctx.measureText(kid.name).width;
      ctx.restore();
      const top = s.y - size / 2;
      const ly = s.y + size / 2 - 1 + font * 0.62;
      // 贴边的名字往画布里收一点；挪过位就不再画引线，免得斜着指
      const shift = Math.max(0, (s.x + tw / 2 + 6) - rect.width) - Math.max(0, 6 - (s.x - tw / 2));
      drawAtlasNodeLabel(ctx, {
        text: kid.name, x: s.x - shift, y: ly, anchorY: shift ? null : top,
        font, rank: kid.rank, color: '#2B2A26'
      });
      if (kid.isContainer) drawAtlasKidsBadge(ctx, s.x + size * 0.42, s.y + size * 0.42, kid.kids);
    });
  }

  function exportDetailPng() {
    const canvas = document.getElementById('mapDetailCanvas');
    const model = mapDetailModel;
    if (!canvas || !model) return;
    const a = document.createElement('a');
    a.href = canvas.toDataURL('image/png');
    a.download = `${(D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_')}-detail-${model.name}.png`;
    a.click();
  }

  /** 在主图中定位某个地点：关掉抽屉后把主图居中到它这里，至少放大到 1.6×。 */
  function mapFocusNode(id) {
    const n = (mapModel && mapModel.nodes ? mapModel.nodes : []).find(x => x.id === id) ||
      ((MAP_LAYOUT && MAP_LAYOUT.nodes) || []).find(x => x.place === id);
    const stage = document.getElementById('mapStage');
    if (!n || !stage || !mapView.fitKx) return;
    const z = Math.max(1.6, mapZoomScale());
    mapView.kx = mapView.fitKx * z;
    mapView.ky = mapView.fitKy * z;
    mapView.k = Math.min(mapView.kx, mapView.ky);
    mapView.x = stage.clientWidth / 2 - n.x * mapView.kx;
    mapView.y = stage.clientHeight / 2 - n.y * mapView.ky;
    drawMap();
  }

  // Esc 关闭、Backspace 返回：只在抽屉开着时接管这两个键，输入框里不拦。
  // 监听在 renderMap 里绑一次（模块顶层不碰 DOM）。
  let mapDetailKeysBound = false;
  function bindMapDetailKeys() {
    if (mapDetailKeysBound) return;
    mapDetailKeysBound = true;
    document.addEventListener('keydown', e => {
      if (mapMode !== 'map2d' || !mapDetailOpen()) return;
      const tag = (e.target && e.target.tagName) || '';
      if (e.key === 'Escape') { closeMapDetail(); e.preventDefault(); }
      else if (e.key === 'Backspace' && tag !== 'INPUT' && tag !== 'TEXTAREA') {
        mapDetailBack();
        e.preventDefault();
      }
    });
  }
