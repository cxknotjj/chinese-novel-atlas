/* Novel Atlas viewer · 地图场景合成
   职责：drawMap2d 的绘制顺序 / 标签避让 / 悬停提示 */
  function drawMap2d(ctx, rect) {
    const regions = mapModel.regions || [];
    const nodes = mapModel.nodes || [];
    const regionLayerIds = new Set(regions.map(r => r.layer).filter(Boolean));
    const nodesById = new Map(nodes.map(n => [n.id, n]));
    const zoomZ = mapView.fitKx ? (mapView.kx / mapView.fitKx) : 1;
    const markerSizes = {};
    const hideMarker = n => n.rank === 3 && zoomZ < 1.32;
    // all 是改动前的主图（图标标记）；其余策略下没有 stamp 的地点用几何符号。
    // 嵌套 L3 不上主图，只在编排模式里放出来，否则选不中、拖不动。
    const legacyMain = atlasMainIsLegacy();
    const showHidden = !!mapEditMode;
    const gone = n => !!(n.mainHidden && !showHidden);
    const markerSizeOf = n => {
      const type = atlasMarkerTypeOf(n);
      if (legacyMain) return type === 'none' ? 10 * mapZoomScale() : atlasMarkerSizeOnScreen(n.rank || 2, rect);
      return type === 'none' ? 0 : atlasGlyphSize(n.rank || 2, rect) * mapZoomScale();
    };
    nodes.forEach(n => { markerSizes[n.id] = markerSizeOf(n); });
    // 分层标注：缩放越远留下的名字层级越高；低于本层门槛直接收起，不参与避让。
    // L3 门槛 1.15×；rank1 主要地点不受门槛限制，始终参与避让。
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
      // cap=authored：作者手写的 L2 轮廓整体在父级轮廓之外，按作者画的走，不再裁进父级
      const clip = parent && parent.polygon && r.cap !== 'authored' ? parent.polygon : null;
      drawAtlasSubRegion(ctx, r, rect, clip);
    });

    // 3) 地形：山脊 / 河流 / 湖泊 / 岛链
    drawAtlasTerrain(ctx, rect);

    // 3.5) 势力面：叠在地理层上的政治色块，压在建筑、路线和文字之下；悬停时提亮描边
    drawAtlasPolitical(ctx, rect);
    if (mapHoverPolitical && !mapEditMode) {
      const pol = mapHoverPolitical;
      const pts = (pol.polygon || []).map(atlasWorldScreen);
      if (pts.length >= 3) {
        ctx.save();
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.closePath();
        ctx.fillStyle = atlasRgba(pol.color || '#A6314A', 0.10);
        ctx.fill();
        ctx.strokeStyle = pol.color || CSS_VARS.crimson;
        ctx.lineWidth = 1.6;
        ctx.globalAlpha = 0.85;
        ctx.stroke();
        ctx.restore();
      }
    }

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
      ctx.save();
      ctx.font = `500 ${font}px "Songti SC","SimSun",serif`;
      // 避让框按疏排后的实际宽度算
      const tw = ctx.measureText(text).width + 12 + tracking * font * Math.max(0, Array.from(text).length - 1);
      ctx.restore();
      const fitsStage = (x, y) => x - tw / 2 >= safePad && x + tw / 2 <= rect.width - safePad &&
        y - h / 2 >= safePad && y + h / 2 <= rect.height - safePad;
      // 区域名只定一个固定锚点：一级地区用 label_at，其余取面的视觉中心。
      // 不设备用位、不做逐帧避让；固定位冲突时宁可隐藏也不换地方。
      const center = (lv === 1 && r.label_at) ? null : atlas2dRegionLabelPoint(r.polygon);
      const anchor = (lv === 1 && r.label_at)
        ? atlasWorldScreen(r.label_at)
        : (center ? atlasWorldScreen(center) : null);
      if (!anchor || !fitsStage(anchor.x, anchor.y)) return;
      candidates.push({
        kind: 'region', text, tint, x: anchor.x, y: anchor.y, level: lv,
        w: tw, h, priority: 0, font, seq: 0, group: r.id, fixed: true
      });
    });

    nodes.forEach(n => {
      if (n.label === false || regionLayerIds.has(n.id) || gone(n)) return;
      const lvl = n.ref ? placeLevel(n.ref) : 4;
      // 分层标注：缩小后先收起低级别名字，只留区域名和主要地点
      if (n.rank !== 1 && zoomZ < (LABEL_ZOOM_FLOOR[Math.min(4, lvl)] || 0)) return;
      if (n.rank === 3 && zoomZ < 1.3) return;
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id];
      if (!onStage(s.x, s.y, size)) return;
      const font = (n.rank === 1 ? Math.max(14.5, Math.min(17.5, rect.width / 68)) : Math.max(13, Math.min(15, rect.width / 80))) * mapLabelScale();
      ctx.save();
      ctx.font = `${n.rank === 1 ? '600 ' : ''}${font}px -apple-system,"PingFang SC",sans-serif`;
      const tw = ctx.measureText(n.name).width;
      ctx.restore();
      // 名字固定贴在建筑/标记底边下方、水平对齐中轴线；不提供备用位，
      // 固定位被别的文字/标记占住时宁可隐藏。
      const sb = n._stampBox;
      const bottom = sb ? sb.y + sb.h : s.y + size / 2;
      const cx = sb ? sb.x + sb.w / 2 : s.x;
      const hh = font * 1.35, tw2 = tw + 10;
      const ly = bottom - 1 + font * 0.55;
      if (ly - hh / 2 >= framePad + 2 && ly + hh / 2 <= rect.height - framePad - 2 &&
          cx - tw2 / 2 >= framePad + 2 && cx + tw2 / 2 <= rect.width - framePad - 2) {
        candidates.push({
          kind: 'node', id: n.id, text: n.name, x: cx, y: ly,
          anchorY: bottom, w: tw2, h: hh, font, rank: n.rank, level: lvl, seq: 0,
          group: 'n_' + n.id,
          priority: n.rank === 1 ? 1 : (lvl >= 4 || n.rank === 3 ? 4 : 2)
        });
      }
    });
    routeLabels.forEach(l => { if (onStage(l.x, l.y, 12)) candidates.push(l); });

    // 标记保留框：文字不得压住别的标记；rank3 远景不占位，区域层节点不占位；
    // 已配素材的节点由素材框占位，不按图标半径重复占位。
    const reserved = nodes.filter(n => !(n._hasStamp && n._stampBox) && !hideMarker(n) && !gone(n) &&
      !regionLayerIds.has(n.id) && atlasMarkerTypeOf(n) !== 'none').map(n => {
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      return { id: n.id, box: { x: s.x - size / 2 - 2, y: s.y - size / 2 - 2, w: size + 4, h: size + 4 } };
    });
    // 势力名是直接画在地图上的，不参与候选排序；把它的文字框并进障碍，
    // 让地点/区域标签避开它，避免两类文字互相压住。
    const politicalBoxes = (mapModel.political || []).filter(t => t.label_at && t.name).map(t => {
      const p = atlasWorldScreen(t.label_at);
      const fs = Math.max(11, Math.min(14, rect.width / 90));
      ctx.save();
      ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
      const tw = ctx.measureText(t.name).width;
      ctx.restore();
      return { id: 'political_' + t.id, box: {
        x: p.x - tw / 2 - 4, y: p.y - fs * 0.82, w: tw + 8, h: fs * 1.64
      } };
    });
    const obstacles = reserved.concat(
      stampBoxes.map(sb => ({ id: sb.id || null, box: sb.box })),
      politicalBoxes
    );
    const boxHit = (a, b) => !(a.x + a.w < b.x || a.x > b.x + b.w || a.y + a.h < b.y || a.y > b.y + b.h);

    candidates.sort((a, b) => a.priority - b.priority || (a.seq || 0) - (b.seq || 0) || (a.y - b.y));
    const kept = [], dropped = [], keptGroups = new Set();
    candidates.forEach(c => {
      const box = { x: c.x - c.w / 2, y: c.y - c.h / 2, w: c.w, h: c.h };
      // 固定锚点的区域名只和同层文字、势力名比一次：不因建筑/标记/缩放换位置。
      // L1 是背景水印，不参与跨层避让；L2 之间确实叠住时按先后隐藏。
      if (c.fixed) {
        const hitPolitical = politicalBoxes.some(o => boxHit(box, o.box));
        if (hitPolitical || kept.some(k => k.level === c.level && boxHit(box, k.box))) {
          dropped.push(c); return;
        }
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
      if (n.unknown || hideMarker(n) || regionLayerIds.has(n.id) || gone(n)) {
        n._markerR = 0; n._hidden = true; return;
      }
      const type = atlasMarkerTypeOf(n);
      n._hidden = type === 'none';
      if (type === 'none') { n._markerR = 0; return; }
      const stamped = n._hasStamp && n._stampBox;
      const highlighted = n === mapHoverNode || n.id === mapEditSelected;
      const s = stamped
        ? { x: n._stampBox.x + n._stampBox.w / 2, y: n._stampBox.y + n._stampBox.h / 2 }
        : atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      if (!onStage(s.x, s.y, size)) { n._markerR = 0; n._hidden = true; return; }
      if (stamped) {
        // 已配建筑素材的节点：符号默认收起，指到素材上才亮
        n._markerR = Math.max(12, size);
        if (highlighted) {
          if (legacyMain) drawAtlasMarker(ctx, type, s.x, s.y, size, true);
          else drawAtlasStampHalo(ctx, n._stampBox, atlasGlyphColor(n));
        }
      } else if (legacyMain) {
        drawAtlasMarker(ctx, type, s.x, s.y, size, highlighted);
        n._markerR = Math.max(12, size);
      } else {
        drawAtlasGlyph(ctx, atlasGlyphOf(n), s.x, s.y, size, atlasGlyphColor(n), highlighted);
        n._markerR = Math.max(12, size);
      }
      // 可下钻角标：有下辖的 L3 根挂一个小圆标，提示点开还有局部图
      if (!legacyMain && n.isContainer) {
        if (stamped) {
          const b = n._stampBox;
          drawAtlasKidsBadge(ctx, b.x + b.w - 4, b.y + b.h - 6, n.kids);
        } else {
          drawAtlasKidsBadge(ctx, s.x + size * 0.42, s.y + size * 0.42, n.kids);
        }
      }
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

    // 9.5) 区块高亮边界：编辑模式选中/悬停；普通模式 hover 轻描边（只高亮，不改底色）
    {
      const drawRegionOutline = (r, selected) => {
        if (!r || !Array.isArray(r.polygon) || r.polygon.length < 3) return;
        const pts = r.polygon.map(atlasWorldScreen);
        ctx.save();
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.closePath();
        ctx.strokeStyle = CSS_VARS.crimson;
        ctx.lineWidth = selected ? 2.4 : 1.4;
        ctx.setLineDash(selected ? [] : [6, 4]);
        ctx.globalAlpha = selected ? 0.95 : 0.55;
        ctx.stroke();
        ctx.restore();
      };
      if (mapEditMode) {
        const activeId = mapEditRegion || (mapDragRegion && mapDragRegion.id) || null;
        (mapModel.regions || []).forEach(r => {
          if (r.id === activeId) drawRegionOutline(r, true);
          else if (mapHoverRegion && r.id === mapHoverRegion.id) drawRegionOutline(r, false);
        });
      } else if (mapHoverRegion) {
        drawRegionOutline(mapHoverRegion, false);
      }
    }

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
      // 双尺度验收用：主图实际贴了几张 stamp、几个几何符号；all 下 stampsDrawn 与改动前一致
      stampsDrawn: stampResult.drawn || 0,
      glyphCount: nodes.filter(n => !n._hidden && !n._hasStamp && atlasMarkerTypeOf(n) !== 'none').length,
      mainHiddenCount: nodes.filter(n => n.mainHidden).length,
      stampPolicy: atlasStampPolicy(),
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
      // 有下辖的 L3 根点开是局部图，叶子才是地点详情：悬停时先把去向说清楚
      const drill = !legacyMain && n.isContainer ? ` · 下辖 ${n.kids}，点击展开局部图` : '';
      drawMapTooltip(ctx, `${n.name} · ${badge}${drill}`);
    } else if (mapEditMode && mapHoverRegion) {
      const r = mapHoverRegion;
      drawMapTooltip(ctx, `区块 ${r.name || r.id} · L${r.level || 1}${r.derived ? ' · 派生' : ' · 手写'} · 拖动移动整块`);
    } else if (mapHoverPolitical) {
      drawMapTooltip(ctx, `势力 ${mapHoverPolitical.name} · 点击打开势力档案`);
    } else if (mapHoverRegion) {
      const place = map2dRegionPlace(mapHoverRegion);
      drawMapTooltip(ctx, `区块 ${(place && place.name) || mapHoverRegion.name || mapHoverRegion.id} · L${mapHoverRegion.level || 1} · 点击查看地点详情`);
    }
  }
