/* Novel Atlas viewer · 地图场景合成
   职责：drawMap2d 的绘制顺序 / 标签避让 / 悬停提示 */
  // 一级地区名是背景大字、不参与避让，但正好压在建筑上仍显脏。
  // 在面心附近试几个位置，挑离所有建筑最远、且整块仍落在区域面内的那一个。
  function atlasPlaceL1Label(reg, box, stampBoxes, fitsStage) {
    const poly = reg.polygon || [];
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    poly.forEach(p => {
      minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0]);
      minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1]);
    });
    const kx = mapView.kx || mapView.k || 1, ky = mapView.ky || mapView.k || 1;
    const cw = atlasWorldScreen([(minX + maxX) / 2, (minY + maxY) / 2]);
    const dx = (maxX - minX) * 0.17 * kx, dy = (maxY - minY) * 0.2 * ky;
    const score = (x, y) => {
      const b = { x: x - box.w / 2, y: y - box.h / 2, w: box.w, h: box.h };
      let gap = Infinity;
      (stampBoxes || []).forEach(sb => {
        const o = sb.box;
        const ox = Math.min(b.x + b.w, o.x + o.w) - Math.max(b.x, o.x);
        const oy = Math.min(b.y + b.h, o.y + o.h) - Math.max(b.y, o.y);
        // 压住时按压住的面积记负分，否则按最近距离记分
        gap = Math.min(gap, (ox > 0 && oy > 0) ? -(ox + oy) : Math.hypot(Math.max(-ox, 0), Math.max(-oy, 0)));
      });
      return gap;
    };
    let best = box, bestScore = -Infinity;
    [[cw.x, cw.y], [cw.x - dx, cw.y], [cw.x + dx, cw.y], [cw.x, cw.y - dy], [cw.x, cw.y + dy]].forEach(([x, y]) => {
      if (!fitsStage(x, y)) return;
      // 四个角都要落在面内，否则字会压到海岸线外面
      const inside = [[x - box.w / 2, y - box.h / 2], [x + box.w / 2, y - box.h / 2],
        [x - box.w / 2, y + box.h / 2], [x + box.w / 2, y + box.h / 2]].every(s =>
        atlas2dPolyContains([(s[0] - mapView.x) / kx, (s[1] - mapView.y) / ky], poly));
      if (!inside) return;
      const s = score(x, y);
      if (s > bestScore) { bestScore = s; best = { x, y }; }
    });
    return best;
  }

  function drawMap2d(ctx, rect) {
    const regions = mapModel.regions || [];
    const nodes = mapModel.nodes || [];
    const regionLayerIds = new Set(regions.map(r => r.layer).filter(Boolean));
    const nodesById = new Map(nodes.map(n => [n.id, n]));
    const zoomZ = mapView.fitKx ? (mapView.kx / mapView.fitKx) : 1;
    const markerSizes = {};
    const hideMarker = n => n.rank === 3 && zoomZ < 1.32;
    // 分层标注：缩放越远，留下的名字层级越高（L1 区域名 → 国/州 → 城镇 → 院落）。
    // 低于本层门槛的名字直接收起，不参与避让，也不会被挤到远处。
    // L3（城 / 岛 / 山）的门槛抬到 1.15×：100% 下十来个这样的名字挤在一起谁也读不出来；
    // rank1 的主要地点不受门槛限制，始终参与避让。
    const LABEL_ZOOM_FLOOR = { 1: 0, 2: 0.6, 3: 1.15, 4: 1.4 };

    // 1) 纸底 + 内框
    drawAtlasPaper(ctx, rect);

    // 地图内容统一裁到纸面内框，避免缩放时压到边框
    const framePad = Math.max(10, rect.width * 0.018);
    ctx.save();
    ctx.beginPath();
    ctx.rect(framePad, framePad, rect.width - framePad * 2, rect.height - framePad * 2);
    ctx.clip();

    // 2) 区域：L1 底形 + 海陆水洗；L2 在父级面内叠一层淡水洗表达包裹
    const l1Regions = regions.filter(r => (r.level || 1) === 1);
    const l2Regions = regions.filter(r => r.level === 2);
    l1Regions.filter(r => r.shape === 'land').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasLand(ctx, r, rect); });
    l1Regions.filter(r => r.shape === 'void').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasVoid(ctx, r, rect); });
    l1Regions.filter(r => r.shape === 'sea').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasSea(ctx, r, rect); });
    const regionById = new Map(regions.map(r => [r.id, r]));
    l2Regions.forEach(r => {
      const parent = r.parentId ? regionById.get(r.parentId) : null;
      drawAtlasSubRegion(ctx, r, rect, parent && parent.polygon);
    });

    // 3) 地形：山脊 / 河流 / 湖泊 / 岛链
    drawAtlasTerrain(ctx, rect);

    // 4) 手绘 stamp：地形之外的建筑/植被/云水
    const stampResult = drawAtlasStamps(ctx, rect) || {};
    const stampBoxes = stampResult.boxes || [];

    // 5) 路线：数据点列 → Catmull-Rom 平滑，不用固定 PNG
    const routeLabels = drawAtlasRoutes(ctx, rect);

    // 6) 标签候选：区域 > rank1 > 航路 > rank2 > rank3
    const candidates = [];
    const safePad = framePad + 9;
    const onStage = (x, y, pad = 16) => x >= safePad - pad && x <= rect.width - safePad + pad && y >= safePad - pad && y <= rect.height - safePad + pad;
    const titleBox = atlasTitleBox(ctx, rect);
    const uiBoxes = [{ x: titleBox.x - 10, y: titleBox.y - 10, w: titleBox.w + 20, h: titleBox.h + 20 }];
    if (ATLAS.compass !== false) {
      const comp = atlasCompassSpec();
      const cs = (comp.size / 100) * rect.width;
      const cx = (comp.x / 100) * rect.width, cy = (comp.y / 100) * rect.height;
      uiBoxes.push({ x: cx - cs / 2 - 6, y: cy - cs / 2 - 6, w: cs + 12, h: cs + 12 });
    }
    const ds = ATLAS.disclaimer || {};
    const dsFs = Math.max(9, Math.min(12, rect.width / 120));
    // 免责小印由 drawAtlasDisclaimer 居中绘制；避让框要按同一算法算，否则标签会让开一个空位
    const dsText = ds.text || '示意舆图 · 方位与比例非精确';
    const dsY = (atlasNum(ds.y, 95.5) / 100) * rect.height;
    const dsW = dsText.length * dsFs * 1.02 + dsFs * 2.1;
    const dsX = rect.width * 0.5 - dsW / 2;
    uiBoxes.push({ x: dsX - 4, y: dsY - dsFs * 1.1, w: dsW + 8, h: dsFs * 2.2 });
    regions.forEach(r => {
      if (!r.name) return;
      const lv = r.level || 1;
      const tint = atlasRegionTint(r);
      // 缩小后收起子区域名，只留一级地区；门槛与节点名共用同一套层级阶梯
      if (zoomZ < (LABEL_ZOOM_FLOOR[Math.min(4, lv)] || 0)) return;
      const poly = (r.polygon || []).map(atlasWorldScreen);
      if (poly.length < 3) return;
      const minX = Math.min(...poly.map(p => p.x)), maxX = Math.max(...poly.map(p => p.x));
      const minY = Math.min(...poly.map(p => p.y)), maxY = Math.max(...poly.map(p => p.y));
      // 一级地区名必须使用地区实体的原名：不从 layer 名称派生、不补「大陆」、不截括号。
      const regionPlace = r.layer ? nodesById.get(r.layer) : null;
      const text = String((regionPlace && regionPlace.name) || r.name || '').trim();
      if (!text) return;
      // 一级地区名：疏排大字（字距 0.5 字）；二三级区域名略放大，与地点名拉开一档
      const font = lv === 1
        ? Math.max(20, Math.min(36, rect.width * 0.027)) * mapLabelScale()
        : Math.max(12, Math.min(17, rect.width * 0.0135)) * mapLabelScale();
      const tracking = lv === 1 ? 0.5 : 0;
      const h = font * 1.3;
      const gap = Math.max(6, font * 0.28);
      ctx.save();
      ctx.font = `500 ${font}px "Songti SC","SimSun",serif`;
      // 避让框按疏排后的实际宽度算
      const tw = ctx.measureText(text).width + 12 + tracking * font * Math.max(0, Array.from(text).length - 1);
      ctx.restore();
      const fitsStage = (x, y) => x - tw / 2 >= safePad && x + tw / 2 <= rect.width - safePad &&
        y - h / 2 >= safePad && y + h / 2 <= rect.height - safePad;
      // label_at 是 L1 的固定地图锚点：L1 一旦提供就只画这一处；
      // L2 是子区域，锚点容易压在城郭上，改为自动选面心并参与避让。
      const at = lv === 1 && r.label_at ? atlasWorldScreen(r.label_at) : null;
      if (at) {
        if (fitsStage(at.x, at.y)) {
          candidates.push({
            kind: 'region', text, tint, x: at.x, y: at.y, level: lv,
            w: tw, h, priority: 0, font, seq: 0, group: r.id, fixed: true
          });
        }
        return;
      }
      // 派生出来的 L1（人界 / 天南这类没有手写 label_at 的容器）统一取面的视觉中心。
      // 之前回退到「底边中点」，同一层里有的居中、有的贴底，看起来就不整齐。
      if (lv === 1) {
        const c = atlas2dRegionLabelPoint(r.polygon);
        const pt = c ? atlasWorldScreen(c) : null;
        if (pt && fitsStage(pt.x, pt.y)) {
          const placed = atlasPlaceL1Label(r, { x: pt.x, y: pt.y, w: tw, h }, stampBoxes, fitsStage);
          candidates.push({
            kind: 'region', text, tint, x: placed.x, y: placed.y, level: lv,
            w: tw, h, priority: 0, font, seq: 0, group: r.id, fixed: true
          });
          return;
        }
      }
      // 面心不可用（凹形落在面外 / 超出画布）才回退到区域底边中点。
      const padX = (minX + maxX) / 2;
      const insideY = Math.min(Math.max(maxY - h / 2 - gap, minY + h / 2), rect.height - safePad - h / 2);
      const outsideY = maxY + h / 2 + gap;
      const variants = [];
      if (lv === 2) {
        // 子区域名：面心 → 上沿 → 下沿 → 左右，逐级让位（参考分层标注的候选位策略）
        const midY = Math.min(Math.max((minY + maxY) / 2, minY + h / 2), maxY - h / 2);
        variants.push({ x: padX, y: midY, seq: 0 });
        variants.push({ x: padX, y: Math.max(safePad + h / 2, minY - h / 2 - gap), seq: 1 });
        variants.push({ x: padX, y: insideY, seq: 2 });
        variants.push({ x: Math.max(safePad + tw / 2, minX + tw / 2 - gap), y: midY, seq: 3 });
        variants.push({ x: Math.min(rect.width - safePad - tw / 2, maxX - tw / 2 + gap), y: midY, seq: 4 });
      } else {
        variants.push({ x: padX, y: insideY, seq: 0 });
        variants.push({ x: padX, y: outsideY, seq: 1 });
        if (Math.abs(outsideY - insideY) > h * 0.35) {
          variants.push({ x: padX, y: Math.max(minY + h / 2, insideY - h * 0.55), seq: 2 });
        }
      }
      variants.forEach(v => {
        if (!fitsStage(v.x, v.y)) return;
        candidates.push({
          kind: 'region', text, tint, x: v.x, y: v.y, level: lv,
          w: tw, h, priority: lv === 1 ? 0 : 1, font, seq: v.seq, group: r.id
        });
      });
    });

    nodes.forEach(n => {
      if (n.label === false || regionLayerIds.has(n.id)) return;
      const lvl = n.ref ? placeLevel(n.ref) : 4;
      // 分层标注：缩小后先收起低级别名字，只留区域名和主要地点
      if (n.rank !== 1 && zoomZ < (LABEL_ZOOM_FLOOR[Math.min(4, lvl)] || 0)) return;
      if (n.rank === 3 && zoomZ < 1.3) return;
      const s = atlasNodeScreen(n);
      const type = atlasMarkerTypeOf(n);
      const size = type === 'none' ? 10 * mapZoomScale() : atlasMarkerSizeOnScreen(n.rank || 2, rect);
      markerSizes[n.id] = size;
      if (!onStage(s.x, s.y, size)) return;
      const font = (n.rank === 1 ? Math.max(14.5, Math.min(17.5, rect.width / 68)) : Math.max(13, Math.min(15, rect.width / 80))) * mapLabelScale();
      ctx.save();
      ctx.font = `${n.rank === 1 ? '600 ' : ''}${font}px -apple-system,"PingFang SC",sans-serif`;
      const tw = ctx.measureText(n.name).width;
      ctx.restore();
      // 名字贴着建筑底边；底边被占时依次退到上方、右侧、左侧（带短引线）
      const sb = n._stampBox;
      const bottom = sb ? sb.y + sb.h : s.y + size / 2;
      const top = sb ? sb.y : s.y - size / 2;
      const boxL = sb ? sb.x : s.x - size / 2;
      const boxR = sb ? sb.x + sb.w : s.x + size / 2;
      const cx = sb ? sb.x + sb.w / 2 : s.x;
      const cy = sb ? sb.y + sb.h / 2 : s.y;
      const hh = font * 1.35, tw2 = tw + 10;
      // 只允许贴着建筑的四个位置：名字宁可藏起来，也不要飘到别的地物上
      const spots = [
        { x: cx, y: bottom - 1 + font * 0.55, anchorY: bottom, up: false, seq: 0 },
        { x: cx, y: top - font * 0.4, anchorY: top, up: true, seq: 1 },
        { x: boxR + 3 + tw2 / 2, y: cy + font * 0.15, anchorX: boxR, seq: 2 },
        { x: boxL - 3 - tw2 / 2, y: cy + font * 0.15, anchorX: boxL, seq: 3 }
      ];
      // L4 嵌在父级建筑里时，名字和父级排同一条底线：父名居中，子名靠父级右端
      if (lvl >= 4) {
        const anchorNode = atlas2dAncestorChain(n.id).slice(1)
          .map(p => nodesById.get(p.id))
          .find(a => a && a._stampBox && placeLevel(a.ref) < 4);
        if (anchorNode) {
          const pb = anchorNode._stampBox;
          spots.unshift({
            x: pb.x + pb.w + 8 + tw2 / 2,
            y: pb.y + pb.h + font * 0.55,
            anchorX: pb.x + pb.w, up: false, seq: -1
          });
        }
      }
      spots.forEach(sp => {
        if (sp.y - hh / 2 < framePad + 2 || sp.y + hh / 2 > rect.height - framePad - 2) return;
        if (sp.x - tw2 / 2 < framePad + 2 || sp.x + tw2 / 2 > rect.width - framePad - 2) return;
        candidates.push({
          kind: 'node', id: n.id, text: n.name, x: sp.x, y: sp.y,
          anchorY: sp.anchorY != null ? sp.anchorY : null,
          anchorUp: sp.up === true, anchorX: sp.anchorX != null ? sp.anchorX : null,
          w: tw2, h: hh, font, rank: n.rank, level: lvl, seq: sp.seq, group: 'n_' + n.id,
          priority: n.rank === 1 ? 1 : (lvl >= 4 || n.rank === 3 ? 4 : 2)
        });
      });
    });
    routeLabels.forEach(l => { if (onStage(l.x, l.y, 12)) candidates.push(l); });

    // 标记 icon 的保留框：文字不得压住别的标记；rank3 在远景不占位；
    // 区域层节点不再画小点，不占标签位置。
    // 配了建筑素材的节点已由素材框占位，不再按放大的图标半径重复占位，
    // 否则缩放后图标框会把周围文字全部挤掉。
    const reserved = nodes.filter(n => !(n._hasStamp && n._stampBox) && !hideMarker(n) &&
      !regionLayerIds.has(n.id) && atlasMarkerTypeOf(n) !== 'none').map(n => {
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      return { id: n.id, box: { x: s.x - size / 2 - 2, y: s.y - size / 2 - 2, w: size + 4, h: size + 4 } };
    });
    const obstacles = reserved.concat(stampBoxes.map(sb => ({ id: sb.id || null, box: sb.box })));
    const boxHit = (a, b) => !(a.x + a.w < b.x || a.x > b.x + b.w || a.y + a.h < b.y || a.y > b.y + b.h);

    candidates.sort((a, b) => a.priority - b.priority || (a.seq || 0) - (b.seq || 0) || (a.y - b.y));
    const kept = [], dropped = [], keptGroups = new Set();
    candidates.forEach(c => {
      const box = { x: c.x - c.w / 2, y: c.y - c.h / 2, w: c.w, h: c.h };
      // 固定锚点的 L1 区域名不参与避让，始终画在 label_at 指定的位置。
      if (c.fixed) {
        kept.push(Object.assign({}, c, { box }));
        if (c.group) keptGroups.add(c.group);
        return;
      }
      // 同一地物/区域只落一个候选位，后面的位只是备份
      if (c.group && keptGroups.has(c.group)) { dropped.push(c); return; }
      const hitLabel = kept.some(k => boxHit(box, k.box));
      // 只放过「自己的标记」，绝不能因为双方都没有 id 就连建筑框也一起放过
      const hitMarker = obstacles.some(o => !(c.id && o.id === c.id) && boxHit(box, o.box));
      const hitUI = uiBoxes.some(u => boxHit(box, u));
      if (hitLabel || hitMarker || hitUI) { dropped.push(c); return; }
      kept.push(Object.assign({}, c, { box }));
      if (c.group) keptGroups.add(c.group);
    });

    // 7) 区域名
    kept.filter(c => c.kind === 'region').forEach(c => drawAtlasRegionLabel(
      ctx, c.box, c.text, c.font, c.level === 1
        // 一级地区名：淡墨疏排的背景大字，不与地点名抢注意力
        ? { weight: 500, tracking: 0.5, alpha: 0.62, halo: 'rgba(243,236,221,0.55)', color: ATLAS_THEME.ink }
        // 二三级区域名与区界同色（加深一档保证可读）
        : { weight: 500, color: c.tint ? atlasShade(c.tint, 0.72) : '#5B5145' }));

    // 8) 标记：区域层节点已由区域面承载，不再单独画小点
    nodes.forEach(n => {
      if (n.unknown || hideMarker(n) || regionLayerIds.has(n.id)) {
        n._markerR = 0; n._hidden = true; return;
      }
      const type = atlasMarkerTypeOf(n);
      n._hidden = type === 'none';
      if (type === 'none') { n._markerR = 0; return; }
      // 已配建筑素材的节点：圆点默认收起，指到素材上才显示在素材正中
      const stamped = n._hasStamp && n._stampBox;
      if (stamped && n !== mapHoverNode && n.id !== mapEditSelected) { n._markerR = 0; return; }
      const s = stamped
        ? { x: n._stampBox.x + n._stampBox.w / 2, y: n._stampBox.y + n._stampBox.h / 2 }
        : atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      if (!onStage(s.x, s.y, size)) { n._markerR = 0; n._hidden = true; return; }
      drawAtlasMarker(ctx, type, s.x, s.y, size, n === mapHoverNode || n.id === mapEditSelected);
      n._markerR = Math.max(12, size);
    });

    // 9) 节点名 / 航路名
    kept.filter(c => c.kind === 'node').forEach(c => {
      c.color = c.rank === 1 ? '#2B2A26' : (c.level >= 4 ? '#6B6154' : '#4A4234');
      drawAtlasNodeLabel(ctx, c);
    });
    kept.filter(c => c.kind === 'route').forEach(c => {
      ctx.save();
      ctx.font = `${c.font}px -apple-system,"PingFang SC",sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = Math.max(2, c.font * 0.18);
      ctx.strokeStyle = 'rgba(243,236,221,0.92)';
      ctx.strokeText(c.text, c.x, c.y);
      ctx.fillStyle = c.color;
      ctx.fillText(c.text, c.x, c.y);
      ctx.restore();
    });

    ctx.restore();

    // 10) 固定 UI：题签、印章、罗盘、免责小印
    drawAtlasFixedUI(ctx, rect);

    // 11) 统计与调试
    let overlapPairs = 0;
    for (let i = 0; i < kept.length; i++) for (let j = i + 1; j < kept.length; j++) {
      if (boxHit(kept[i].box, kept[j].box)) overlapPairs++;
    }
    let sx0 = 1e9, sy0 = 1e9, sx1 = -1e9, sy1 = -1e9;
    kept.forEach(b => {
      sx0 = Math.min(sx0, b.box.x); sy0 = Math.min(sy0, b.box.y);
      sx1 = Math.max(sx1, b.box.x + b.box.w); sy1 = Math.max(sy1, b.box.y + b.box.h);
    });
    const useW = rect.width > 0 && sx1 > -1e8 ? +((sx1 - sx0) / rect.width).toFixed(3) : 0;
    const useH = rect.height > 0 && sy1 > -1e8 ? +((sy1 - sy0) / rect.height).toFixed(3) : 0;
    const comp = atlasCompassSpec();
    const compR = comp.size / 100 * rect.width / 2;
    let compassGap = 1e9;
    nodes.forEach(n => {
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id] || (atlasMarkerTypeOf(n) === 'none' ? 10 * mapZoomScale() : atlasMarkerSizeOnScreen(n.rank || 2, rect));
      const d = Math.hypot(s.x - comp.x / 100 * rect.width, s.y - comp.y / 100 * rect.height);
      compassGap = Math.min(compassGap, d - compR - size / 2);
    });
    mapModel._stats = {
      overlapPairs,
      textTotal: candidates.length,
      textKept: kept.length,
      textDropped: dropped.length,
      keptLabels: kept.length,
      droppedLabels: dropped.length,
      iconSizes: { marker: markerSizes[nodes[0] && nodes[0].id] || 24, rank1: atlasMarkerSizeOnScreen(1, rect), rank2: atlasMarkerSizeOnScreen(2, rect), rank3: atlasMarkerSizeOnScreen(3, rect) },
      inlineImages: 23,
      atlasRasterCount: 21,
      vectorComponents: 9,
      baseLayout: 'atlas-cover',
      regionVisible: kept.filter(b => b.kind === 'region').length,
      compassBadgeMinGapPx: Math.round(compassGap),
      nodeCount: nodes.length,
      zoomZ: +zoomZ.toFixed(2),
      fitKx: +(mapView.fitKx || 0).toFixed(2),
      kx: +(mapView.kx || 0).toFixed(2),
      screenUse: { w: useW, h: useH },
      canvas: { w: Math.round(rect.width), h: Math.round(rect.height) }
    };
    let statsEl = document.getElementById('mapStats');
    if (!statsEl) {
      statsEl = document.createElement('div');
      statsEl.id = 'mapStats'; statsEl.hidden = true;
      document.body.appendChild(statsEl);
    }
    statsEl.textContent = JSON.stringify(mapModel._stats);

    // 12) 悬停提示
    if (mapHoverEdge) {
      const r = mapHoverEdge.ref;
      const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
      drawMapTooltip(ctx, `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · 第 ${ch} 章`);
    } else if (mapHoverNode) {
      const n = mapHoverNode;
      const badge = n.evidence ? '有原文方位证据' : '近似摆放';
      drawMapTooltip(ctx, `${n.name} · ${badge}`);
    }
  }
