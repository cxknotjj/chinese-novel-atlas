/* Novel Atlas viewer · 地图交互与编排器
   职责：命中 / 图层 / 时间切片 / 编排面板 / 缩放拖拽 */

  // 编排拖拽到舞台边缘时自动平移视图：状态跨 pointermove 与 rAF 循环共享
  let mapDragPointer = null, mapEdgePanRaf = 0;

  // Blob 下载：<a> 挂进文档再 click，URL 延迟释放，避免部分浏览器取消下载
  function downloadBlobFile(name, blob) {
    const a = document.createElement('a'), url = URL.createObjectURL(blob);
    a.href = url; a.download = name; a.style.display = 'none';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function drawMapTooltip(ctx, text) {
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    ctx.font = '13px ' + CSS_VARS.sans;
    const tw = ctx.measureText(text).width;
    const bw = tw + 20, bh = 24;
    let left = mapPointer.x + 13, top = mapPointer.y - 32;
    if (left + bw > stage.clientWidth - 6) left = mapPointer.x - bw - 13;
    if (top < 6) top = mapPointer.y + 14;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(left, top, bw, bh, 5);
    else ctx.rect(left, top, bw, bh);
    ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.97);
    ctx.fill();
    ctx.strokeStyle = CSS_VARS.line;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = CSS_VARS.ink;
    ctx.textAlign = 'left';
    ctx.fillText(text, left + 10, top + 16);
  }

  function mapPickNode(px, py) {
    if (mapModel.map2d) {
      let best = null, bd = 1e9;
      mapModel.nodes.forEach(n => {
        if (n.unknown || n._hidden || atlasMarkerTypeOf(n) === 'none') return;
        // 已配素材的节点按素材矩形命中，圆点只是悬停时才出现的高亮
        const box = n._stampBox;
        if (box) {
          const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
          const inside = px >= box.x && px <= box.x + box.w && py >= box.y && py <= box.y + box.h;
          const d = Math.hypot(px - cx, py - cy);
          if (inside && d < bd) { bd = d; best = n; }
          return;
        }
        const s = atlasNodeScreen(n);
        const rad = Math.max(12, n._markerR || 12);
        const d = Math.hypot(px - s.x, py - s.y);
        if (d < rad && d < bd) { bd = d; best = n; }
      });
      return best;
    }
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const p = { x: (px - mapView.x) / kx, y: (py - mapView.y) / ky };
    let best = null, bd = Infinity;
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      const d = Math.hypot(n.x - p.x, n.y - p.y);
      if (d < n.r + 5 && d < bd) { bd = d; best = n; }
    });
    return best;
  }
  function pointInPoly(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt.y) !== (yj > pt.y)) &&
          (pt.x < (xj - xi) * (pt.y - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  }
  function mapPickRegion(px, py) {
    if (!mapModel || !mapModel.map2d) return null;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return map2dRegionAtWorld((px - mapView.x) / kx, (py - mapView.y) / ky);
  }
  function mapBeginBlockDrag(px, py, node, region) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const regionPlace = region ? map2dRegionPlace(region) : null;
    const rootId = node ? node.id : (region ? ((regionPlace && regionPlace.id) || region.layer || null) : null);
    const regionId = node ? null : (region ? region.id : null);
    return {
      nodeId: node ? node.id : null,
      regionId,
      rootId,
      startX: (px - mapView.x) / kx,
      startY: (py - mapView.y) / ky,
      bounds: map2dBlockBounds(MAP_LAYOUT || {}, rootId, regionId),
      applied: { x: 0, y: 0 }
    };
  }
  function mapApplyBlockDrag(mx, my) {
    const st = mapDragStart;
    if (!st) return;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const dx = (mx - mapView.x) / kx - st.startX;
    const dy = (my - mapView.y) / ky - st.startY;
    const stepX = dx - st.applied.x, stepY = dy - st.applied.y;
    if (!stepX && !stepY) return;
    map2dApplyBlockMove(st.rootId, st.regionId, stepX, stepY);
    st.applied.x = dx; st.applied.y = dy;
    // 拖出画布（0–W / 0–H）后自动切自由画布：后续重算模型不再夹回边界，导出也带 canvasMode: "free"
    if (MAP_LAYOUT && !atlasFreeCanvas()) {
      const b = map2dBlockBounds(MAP_LAYOUT, st.rootId, st.regionId);
      const { w: W, h: H } = atlasCanvasSize();
      if (b.minX < -0.01 || b.minY < -0.01 || b.maxX > W + 0.01 || b.maxY > H + 0.01) {
        MAP_LAYOUT.canvasMode = 'free';
      }
    }
    mapDirty = true;
    const saveBtn = document.getElementById('mapEditSave');
    if (saveBtn) saveBtn.disabled = false;
  }
  // 拖到舞台边缘 42px 内按距离加速平移视图（最大约 14px/帧），松手即停
  function mapEdgePanStep() {
    mapEdgePanRaf = 0;
    if (!mapDragStart || !mapDragPointer) return;
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    const EDGE = 42, MAX_SPEED = 14;
    const { x: mx, y: my } = mapDragPointer;
    let vx = 0, vy = 0;
    if (mx < EDGE) vx = -((EDGE - mx) / EDGE) * MAX_SPEED;
    else if (mx > rect.width - EDGE) vx = ((mx - (rect.width - EDGE)) / EDGE) * MAX_SPEED;
    if (my < EDGE) vy = -((EDGE - my) / EDGE) * MAX_SPEED;
    else if (my > rect.height - EDGE) vy = ((my - (rect.height - EDGE)) / EDGE) * MAX_SPEED;
    if (vx || vy) {
      // 指针靠右/靠下时视图往左/往上平移，指针下的世界坐标继续增大，节点才能继续往外拖
      mapView.x -= vx;
      mapView.y -= vy;
      mapApplyBlockDrag(mx, my);
      drawMap();
    }
    mapEdgePanRaf = requestAnimationFrame(mapEdgePanStep);
  }
  function mapEdgePanStart() {
    if (!mapEdgePanRaf) mapEdgePanRaf = requestAnimationFrame(mapEdgePanStep);
  }
  function mapEdgePanStop() {
    if (mapEdgePanRaf) { cancelAnimationFrame(mapEdgePanRaf); mapEdgePanRaf = 0; }
    mapDragPointer = null;
  }
  function mapPoliticalAt(px, py) {
    if (!mapPoliticalOn || !mapModel || !mapModel.map2d) return null;
    const list = mapModel.political || [];
    if (!list.length) return null;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const p = { x: (px - mapView.x) / kx, y: (py - mapView.y) / ky };
    for (let i = list.length - 1; i >= 0; i--) {
      if (pointInPoly(p, list[i].polygon)) return list[i];
    }
    return null;
  }
  function mapPickEdge(px, py) {
    let best = null, bd = 6;
    mapModel.edges.forEach(e => {
      const a = mapModel.nodes.find(n => n.id === e.s);
      const b = mapModel.nodes.find(n => n.id === e.t);
      if (!a || !b) return;
      const sa = mToScreen(a), sb = mToScreen(b);
      const vx = sb.x - sa.x, vy = sb.y - sa.y;
      const len2 = vx * vx + vy * vy || 1;
      const t = Math.max(0, Math.min(1, ((px - sa.x) * vx + (py - sa.y) * vy) / len2));
      const qx = sa.x + vx * t, qy = sa.y + vy * t;
      const d = Math.hypot(px - qx, py - qy);
      if (d < bd) { bd = d; best = e; }
    });
    return best;
  }

  /* ---------- 点位详情（补父级路径/子地点/空间关系） ----------
     host 可以是右侧面板，也可以是局部图抽屉：有下辖的 L3 根点开是局部图，
     叶子点开是这份详情，两者共用一个抽屉壳。opener 决定点里面的路径/子地点后去哪。 */
  function renderMapPlace(host, id, opener) {
    const p = placeById.get(id);
    if (!p) return;
    const path = placePath(p);
    const kids = placeChildren.get(id) || [];
    const rels = SPATIAL.filter(r => r.s === id || r.t === id);
    let coordNote = '', badgeNote = '', sourceNote = '归属拓扑，无坐标';
    if (mapMode === 'm2' && mapModel && !mapModel.fallback) {
      const n = mapModel.nodes.find(x => x.id === id);
      if (n) coordNote = n.unknown ? '方位未知（无方向/距离证据）'
        : `示意坐标（非真实经纬度）：(${n.x.toFixed(1)}, ${n.y.toFixed(1)})`;
      sourceNote = '约束求解示意坐标（非真实经纬度）';
    } else if (mapMode === 'map2d' && mapModel && !mapModel.fallback) {
      const n = mapModel.nodes.find(x => x.id === id);
      badgeNote = n ? (n.evidence ? ' · 有原文方位证据' : ' · 近似摆放') : '';
      sourceNote = '示意布局（非经纬度，叙事导航用近似摆放）';
    }

    host.replaceChildren(cloneTpl('tpl-panel-map-place'));
    host.querySelector('.ent-name-text').textContent = p.name;
    host.querySelector('.ent-meta').textContent =
      `地点 · 第 ${p.first_ch || '—'} 章首现${coordNote ? ` · ${coordNote}` : ''}${badgeNote}`;
    host.querySelector('.map-path-levels').textContent = `${path.length} 级路径`;
    host.querySelector('.map-kids-count').textContent = `${kids.length} 个下级地点`;
    host.querySelector('.map-source').textContent = sourceNote;
    const descEl = host.querySelector('.ent-desc');
    descEl.textContent = p.desc || '暂无档案描述。';
    const descBadge = textSafetyBadge(p);
    if (descBadge) descEl.append(descBadge);

    const pathHost = host.querySelector('.map-path');
    if (path.length) {
      path.forEach((x, i) => {
        if (i) pathHost.append(document.createTextNode(' › '));
        const b = tplEl('tpl-map-path-btn');
        b.dataset.mapGoto = x.id;
        b.querySelector('span').textContent = x.name;
        pathHost.append(b);
      });
    } else pathHost.textContent = '—';

    const kidsHost = host.querySelector('.map-kids');
    if (kids.length) {
      kids.forEach(k => {
        const b = tplEl('tpl-map-child-chip');
        b.dataset.mapGoto = k.id;
        b.querySelector('.geo-chip-name').textContent = k.name;
        const ch = b.querySelector('.geo-chip-ch');
        ch.textContent = `第${k.first_ch || '—'}章`;
        kidsHost.append(b);
      });
    } else {
      const empty = tplEl('tpl-geo-empty-span');
      // 子地点都在当前进度之后：明说，别让人以为档案漏了
      const future = (FULL_D.places || []).some(k => k.parent === id);
      empty.textContent = future ? '当前进度没有可见的子地点' : '无下级地点记录';
      kidsHost.append(empty);
    }

    host.querySelector('.map-rel-title').textContent = `相关空间关系 · ${rels.length}`;
    const relHost = host.querySelector('.map-rels');
    if (rels.length) {
      rels.forEach(r => {
        const otherId = r.s === id ? r.t : r.s;
        const other = placeById.get(otherId);
        const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
        const quote = (r.evidence && r.evidence.quote) || '';
        const frag = cloneTpl('tpl-map-rel-item');
        const item = frag.querySelector('.rel-item');
        item.dataset.mapGoto = otherId;
        item.querySelector('.rel-dot').style.background = CONF_COLOR[r.confidence] || '#9A9488';
        item.querySelector('.rel-name').textContent = other ? other.name : otherId;
        item.querySelector('.rel-label').textContent =
          `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · ${CONF_CN[r.confidence] || r.confidence}`;
        frag.querySelector('.geo-ev-body').textContent =
          `第 ${ch} 章 · ${quote || '（无原文摘录）'}`;
        relHost.append(frag);
      });
    } else {
      const empty = tplEl('tpl-geo-ev-empty');
      empty.textContent = '没有记录在案的空间关系。';
      relHost.append(empty);
    }
    host.querySelectorAll('[data-map-goto]').forEach(el => {
      el.addEventListener('click', () => {
        const t = el.getAttribute('data-map-goto');
        if (placeById.has(t)) opener(t);
        else if (byId.has(t)) select(t, { center: true });
      });
    });
  }
  function openMapPlace(id) {
    renderMapPlace(panelBody, id, openMapPlace);
    panel.classList.add('open');
    animatePanelBody();
  }
  // 示意 2D 下优先走局部图抽屉（容器开局部图、其余开详情，共用一个壳）；其它情况用右侧面板
  function activateMapNode(id) {
    if (!openMapNode(id)) openMapPlace(id);
  }

  /* ---------- 渲染 ---------- */
  function map2dLayerOptions() {
    if (!MAP_LAYOUT) return [];
    const layers = []; const seen = new Set();
    const push = id => { if (id && !seen.has(id)) { seen.add(id); layers.push(id); } };
    // 只收真正的地图层：L1 区域或显式标了 map_layer 的层根；L2 区块的 layer 不进入层下拉
    (MAP_LAYOUT.regions || []).forEach(r => {
      const p = placeById.get(r.layer);
      if (p && (placeLevel(p) === 1 || p.map_layer)) push(r.layer);
    });
    (MAP_LAYOUT.nodes || []).forEach(n => push(n.layer));
    return layers;
  }
  function fillMapLayerOptions(sel) {
    const levels = { all: (D._mapLevels || {}).global };
    ((D._mapLevels || {}).layers || []).forEach(l => { levels[l.id] = l.level; });
    sel.replaceChildren();
    if (mapMode === 'map2d') {
      const avail = new Set(map2dLayerOptions());
      const eff = (map2dLayer === 'all' || avail.has(map2dLayer)) ? map2dLayer : 'all';
      const opts = map2dLayerOptions().map(id => [id, (placeById.get(id) || {}).name || id]);
      opts.push(['all', '全部']);
      opts.forEach(([v, n]) => {
        const o = tplEl('tpl-map-option');
        o.value = v;
        o.textContent = n + (levels[v] ? ` · ${levels[v]}` : '');
        o.selected = v === eff;
        sel.append(o);
      });
      return;
    }
    mapLayerList().forEach(l => {
      const o = tplEl('tpl-map-option');
      o.value = l.id;
      o.textContent = `${l.name}（${l.count}）${l.id !== 'all' && levels[l.id] ? ` · ${levels[l.id]}` : ''}`;
      o.selected = l.id === resolvedMapLayer();
      sel.append(o);
    });
  }
  function fillMapSlice(host) {
    const slices = mapTimeSlices();
    host.replaceChildren();
    if (!slices.length) return;
    const frag = cloneTpl('tpl-map-slice');
    const sel = frag.querySelector('select');
    const eff = (mapSlice === 'all' || slices.some(s => String(s.ch) === mapSlice)) ? mapSlice : 'all';
    sel.querySelector('option').selected = eff === 'all';
    slices.forEach(s => {
      const o = tplEl('tpl-map-option');
      o.value = String(s.ch);
      o.textContent = `第 ${s.ch} 章 · ${s.label || '切片'}`;
      o.selected = eff === String(s.ch);
      sel.append(o);
    });
    host.append(frag);
  }
  function syncMapInspector() {
    const host = document.getElementById('mapInspector');
    if (!host) return;
    if (!mapEditMode || mapMode !== 'map2d' || !MAP_LAYOUT) { host.hidden = true; return; }
    host.hidden = false;
    const region = mapEditRegion
      ? ((mapModel && mapModel.regions) || []).find(r => r.id === mapEditRegion)
      : null;
    const nodeId = region ? null : mapEditSelected;
    const place = nodeId ? placeById.get(nodeId) : null;
    const src = nodeId
      ? ((MAP_LAYOUT && MAP_LAYOUT.nodes) || []).find(n => n.place === nodeId)
      : null;
    const modelNode = nodeId && mapModel && mapModel.nodes
      ? mapModel.nodes.find(n => n.id === nodeId) : null;
    const headB = host.querySelector('.mi-head b');
    const headSpan = host.querySelector('.mi-head span');
    const tip = host.querySelector('.mi-tip');
    if (region) {
      const layerPlace = region.layer ? placeById.get(region.layer) : null;
      const subtree = region.layer ? mapSubtree(region.layer) : new Set();
      const affected = ((mapModel && mapModel.nodes) || []).filter(n => subtree.has(n.id)).length;
      headB.textContent = region.name || (layerPlace && layerPlace.name) || region.id;
      headSpan.textContent = `区块 · L${map2dRegionGeoLevel(region)} · ${region.derived ? '派生' : '手写'}`
        + ` · 影响 ${affected} 个节点 · 拖动移动整块`;
      if (tip) tip.textContent = '拖动区块会同时移动其下节点/手写子区块；保存到本浏览器，导出写回书目录';
    } else {
      headB.textContent = place ? place.name : '未选中节点';
      headSpan.textContent = modelNode
        ? `最终坐标 (${modelNode.x.toFixed(1)}, ${modelNode.y.toFixed(1)}) · 拖拽改坐标`
        : '拖拽改坐标';
      if (tip) tip.textContent = '保存到本浏览器；导出 JSON 用 apply-layout 写回';
    }
    const blockRegion = region || (nodeId ? map2dBlockRegionOf(nodeId) : null);
    const metrics = blockRegion ? map2dBlockMetrics(blockRegion.id) : null;
    const blockBox = document.getElementById('miBlock');
    if (blockBox) {
      if (!metrics || !metrics.bounds) {
        blockBox.hidden = true;
        blockBox.replaceChildren();
      } else {
        const b = metrics.bounds;
        const pct = metrics.area / 100;
        const line1 = document.createElement('div');
        const prefix = region ? '' : `所在区块「${metrics.name}」 · `;
        line1.textContent = `${prefix}范围 x ${b.minX.toFixed(1)}–${b.maxX.toFixed(1)}`
          + ` · y ${b.minY.toFixed(1)}–${b.maxY.toFixed(1)}`
          + ` · 大小 ${b.width.toFixed(1)}×${b.height.toFixed(1)}`
          + ` · 中心 (${b.cx.toFixed(1)}, ${b.cy.toFixed(1)})`
          + ` · 面积 ${metrics.area.toFixed(1)}（画布占比 ${pct.toFixed(1)}%）`;
        const line2 = document.createElement('div');
        if (metrics.overlaps.length) {
          line2.className = 'mi-overlap';
          const top = metrics.overlaps.slice(0, 3)
            .map(o => `${o.name} ${(o.ratio * 100).toFixed(1)}%`).join('、');
          const more = metrics.overlaps.length > 3 ? ` 等 ${metrics.overlaps.length} 个` : '';
          line2.textContent = `与同 level 区块重叠（占较小块）：${top}${more}`;
        } else {
          line2.textContent = '与同 level 区块重叠（占较小块）：无';
        }
        const lines = [line1, line2];
        const status = !region && nodeId ? map2dNodeRegionStatus(nodeId) : null;
        if (status && !status.inside) {
          const line3 = document.createElement('div');
          line3.className = 'mi-overlap';
          line3.textContent = `不在所属区块「${status.regionName}」边界内`
            + `（位置 ${status.x.toFixed(1)}, ${status.y.toFixed(1)}）`;
          lines.push(line3);
        }
        if (metrics.nodeOverlaps && metrics.nodeOverlaps.length) {
          const line4 = document.createElement('div');
          line4.className = 'mi-overlap';
          const top = metrics.nodeOverlaps.slice(0, 3)
            .map(n => n.name).join('、');
          const more = metrics.nodeOverlaps.length > 3 ? ` 等 ${metrics.nodeOverlaps.length} 个` : '';
          line4.textContent = `覆盖了其他分支地点：${top}${more}`;
          lines.push(line4);
        }
        blockBox.replaceChildren(...lines);
        blockBox.hidden = false;
      }
    }
    host.querySelectorAll('.mi-node-only').forEach(el => { el.hidden = !!region; });
    const layerSel = document.getElementById('miLayer');
    layerSel.disabled = !place;
    layerSel.replaceChildren();
    const none = tplEl('tpl-map-option');
    none.value = '';
    none.textContent = '（无）';
    none.selected = !src || !src.layer;
    layerSel.append(none);
    map2dLayerOptions().forEach(id => {
      const o = tplEl('tpl-map-option');
      const p = placeById.get(id);
      o.value = id;
      o.textContent = p ? p.name : id;
      o.selected = !!(src && src.layer === id);
      layerSel.append(o);
    });
    const stampSel = document.getElementById('miStamp');
    stampSel.disabled = !place;
    stampSel.replaceChildren();
    ATLAS_STAMPS.forEach(a => {
      const o = tplEl('tpl-map-option');
      o.value = a.id;
      o.textContent = `${a.id} · ${a.type}`;
      stampSel.append(o);
    });
    document.getElementById('miAttach').disabled = !place;
    document.getElementById('miRemoveStamp').disabled = !place;
  }

  function updateMapEditButtons() {
    const can2d = mapMode === 'map2d' && !!MAP_LAYOUT;
    const persist = document.getElementById('mapEditPersist');
    if (persist) persist.disabled = !(can2d && mapEditMode && mapDirty);
    const save = document.getElementById('mapEditSave');
    // 导出随时可用，只有保存到浏览器需要先进编排
    if (save) save.disabled = !can2d;
  }

  function setMapDirty(v) {
    mapDirty = v;
    updateMapEditButtons();
  }

  function refreshMapInspector() {
    syncMapInspector();
  }

  function bindMapInspector() {
    const layerSel = document.getElementById('miLayer');
    if (!layerSel) return;
    layerSel.addEventListener('change', () => {
      const src = ((MAP_LAYOUT || {}).nodes || []).find(n => n.place === mapEditSelected);
      if (!src) return;
      src.layer = layerSel.value || null;
      setMapDirty(true);
      mapModel = computeMapModel();
      drawMap();
    });
    const attach = document.getElementById('miAttach');
    if (attach) attach.addEventListener('click', () => {
      const assetId = document.getElementById('miStamp').value;
      const asset = ATLAS_STAMP_BY_ID[assetId];
      if (!asset || !MAP_LAYOUT || !mapEditSelected) return;
      const src = (MAP_LAYOUT.nodes || []).find(n => n.place === mapEditSelected);
      if (src) delete src.stamp;          // 显式指定后不再走自动兜底
      if (!MAP_LAYOUT.atlas) MAP_LAYOUT.atlas = ATLAS;
      if (!ATLAS.stamps) ATLAS.stamps = [];
      ATLAS.stamps.push({
        asset: assetId, attach: mapEditSelected,
        w: atlasStampDefaultW(asset),
        markerOffset: asset.type === 'architecture' ? 2.2 : undefined
      });
      setMapDirty(true);
      drawMap();
    });
    const remove = document.getElementById('miRemoveStamp');
    if (remove) remove.addEventListener('click', () => {
      if (!mapEditSelected) return;
      const keep = (ATLAS.stamps || []).filter(s => s.attach !== mapEditSelected);
      ATLAS.stamps = keep;
      if (MAP_LAYOUT.atlas) MAP_LAYOUT.atlas.stamps = keep;
      // 只删显式条目会回落到自动素材，所以显式关掉这个点的兜底
      const src = (MAP_LAYOUT.nodes || []).find(n => n.place === mapEditSelected);
      if (src) src.stamp = false;
      setMapDirty(true);
      drawMap();
    });
  }

  function applyMapLayerValue(value) {
    if (mapMode === 'map2d') map2dLayer = value; else mapLayer = value;
    renderMap();
  }

  /* ---------- 地图全屏模式：原生系统全屏尽力而为 + CSS 页面内全屏兜底 ---------- */
  let mapFsListenersBound = false;
  let mapFsPushedHistory = false;
  let mapFsSavedOverflow = null;

  function nativeFsElement() {
    return document.fullscreenElement || document.webkitFullscreenElement || null;
  }
  function mapFsScrollLock(on) {
    if (!document.body || !document.body.style) return;
    if (on) {
      if (mapFsSavedOverflow === null) mapFsSavedOverflow = document.body.style.overflow || '';
      document.body.style.overflow = 'hidden';
    } else if (mapFsSavedOverflow !== null) {
      document.body.style.overflow = mapFsSavedOverflow;
      mapFsSavedOverflow = null;
    }
  }
  function requestNativeMapFs() {
    const el = document.documentElement;
    if (!el) return;
    const req = el.requestFullscreen || el.webkitRequestFullscreen;
    if (!req) return;
    try {
      const p = req.call(el);
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) { /* 不支持或被拒绝时保留页面内 CSS 全屏 */ }
  }
  function exitNativeMapFs() {
    if (!nativeFsElement()) return;
    const ex = document.exitFullscreen || document.webkitExitFullscreen;
    if (!ex) return;
    try {
      const p = ex.call(document);
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) { /* 原生全屏已退出 */ }
  }
  function syncMapFsUI() {
    if (!document.body) return;
    document.body.classList.toggle('map-fs-on', mapFsOn);
    const ui = document.getElementById('mapFsUi');
    if (!ui) return;
    ui.hidden = !mapFsOn;
    if (!mapFsOn) {
      const panel = document.getElementById('mapFsPanel');
      if (panel) panel.hidden = true;
      const btn = ui.querySelector('[data-map-fs-panel]');
      if (btn) btn.setAttribute('aria-expanded', 'false');
    }
    const polT = document.getElementById('mapFsPolToggle');
    if (polT) polT.checked = mapPoliticalOn;
  }
  function enterMapFullscreen() {
    if (mapFsOn || curView !== 'map') return;
    bindMapFsGlobalListeners();
    mapFsOn = true;
    mapFsScrollLock(true);
    syncMapFsUI();
    // 100% 全览进全屏走 mapFit 的顶部安全区居中（避开浮条）；已手动放大（如 144%）保持当前中心与倍率
    const relZ = mapView.fitKx ? mapView.kx / mapView.fitKx : 1;
    mapResize(Math.abs(relZ - 1) > 0.01);
    requestNativeMapFs();
    if (!mapFsPushedHistory && typeof history !== 'undefined' && history.pushState) {
      try {
        history.pushState({ __atlasMapFs: 1 }, '');
        mapFsPushedHistory = true;
      } catch (e) { /* file:// 或受限环境忽略 */ }
    }
  }
  function exitMapFullscreen(opts) {
    const o = opts || {};
    if (!mapFsOn) return;
    mapFsOn = false;
    mapFsScrollLock(false);
    syncMapFsUI();
    if (!o.fromNativeEvent) exitNativeMapFs();
    const needBack = mapFsPushedHistory && !o.fromPopstate && !o.fromViewSwitch;
    mapFsPushedHistory = false;
    if (needBack && typeof history !== 'undefined' && history.back) {
      try { history.back(); } catch (e) { /* 历史栈不可回退时忽略 */ }
    }
    if (curView === 'map') mapResize(true);
  }
  function bindMapFsGlobalListeners() {
    if (mapFsListenersBound) return;
    mapFsListenersBound = true;
    const onFsChange = () => {
      if (mapFsOn && !nativeFsElement()) exitMapFullscreen({ fromNativeEvent: true });
    };
    document.addEventListener('fullscreenchange', onFsChange);
    document.addEventListener('webkitfullscreenchange', onFsChange);
    window.addEventListener('popstate', () => {
      if (mapFsOn) exitMapFullscreen({ fromPopstate: true });
    });
    // 捕获阶段先于 document 冒泡上的抽屉 Esc 执行：抽屉开着先放行关抽屉，抽屉已关才退全屏
    window.addEventListener('keydown', e => {
      if (e.key !== 'Escape' || !mapFsOn) return;
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (typeof mapDetailOpen === 'function' && mapDetailOpen()) return;
      exitMapFullscreen();
      e.preventDefault();
    }, true);
  }

  function renderMap() {
    const wrap = views.map;
    if (!wrap) return;
    if (mapEditMode && !mapEditSelected && !mapEditRegion && MAP_LAYOUT) {
      const first = (MAP_LAYOUT.nodes || []).find(n => placeById.has(n.place));
      mapEditSelected = first ? first.place : null;
    }
    wrap.replaceChildren(cloneTpl('tpl-map-page'));
    syncMapFsUI();
    wrap.querySelectorAll('[data-map-mode]').forEach(b => {
      b.classList.toggle('on', b.dataset.mapMode === mapMode);
    });
    fillMapLayerOptions(document.getElementById('mapLayerSel'));
    const fsLayerSel = wrap.querySelector('.map-fs-layer-sel');
    if (fsLayerSel) {
      fillMapLayerOptions(fsLayerSel);
      fsLayerSel.addEventListener('change', () => applyMapLayerValue(fsLayerSel.value));
    }
    wrap.querySelectorAll('[data-map-fs-enter]').forEach(b => b.addEventListener('click', enterMapFullscreen));
    wrap.querySelectorAll('[data-map-fs-exit]').forEach(b => b.addEventListener('click', () => exitMapFullscreen()));
    const fsPanelBtn = wrap.querySelector('[data-map-fs-panel]');
    if (fsPanelBtn) fsPanelBtn.addEventListener('click', () => {
      const panel = document.getElementById('mapFsPanel');
      if (!panel) return;
      panel.hidden = !panel.hidden;
      fsPanelBtn.setAttribute('aria-expanded', panel.hidden ? 'false' : 'true');
    });
    const fsPolWrap = document.getElementById('mapFsPolWrap');
    const fsPolToggle = document.getElementById('mapFsPolToggle');
    if (fsPolWrap && fsPolToggle) {
      fsPolWrap.hidden = !(MAP_LAYOUT && (MAP_LAYOUT.political_regions || []).length) || mapMode !== 'map2d';
      fsPolToggle.checked = mapPoliticalOn;
      fsPolToggle.onchange = () => { mapPoliticalOn = fsPolToggle.checked; drawMap(); };
    }
    fillMapSlice(wrap.querySelector('.map-slice'));
    const toggleBtn = document.getElementById('mapEditToggle');
    if (mapEditMode) toggleBtn.classList.add('on');
    toggleBtn.disabled = !(mapMode === 'map2d' && MAP_LAYOUT);
    updateMapEditButtons();
    syncMapInspector();

    wrap.querySelectorAll('[data-map-mode]').forEach(b => b.addEventListener('click', () => {
      mapMode = b.dataset.mapMode;
      if (mapMode !== 'map2d') mapEditMode = false;
      renderMap();
    }));
    const sel = document.getElementById('mapLayerSel');
    sel.addEventListener('change', () => applyMapLayerValue(sel.value));
    const sliceSel = document.getElementById('mapSliceSel');
    if (sliceSel) sliceSel.addEventListener('change', () => {
      mapSlice = sliceSel.value;
      renderMap();
    });
    const editToggle = document.getElementById('mapEditToggle');
    if (editToggle) editToggle.addEventListener('click', () => {
      mapEditMode = !mapEditMode;
      if (!mapEditMode) { mapEditSelected = null; mapEditRegion = null; mapHoverRegion = null; mapHoverPolitical = null; }
      renderMap();
    });
    const editSave = document.getElementById('mapEditSave');
    if (editSave) editSave.addEventListener('click', () => {
      if (mapEditMode && mapModel && bakeResolvedLayout()) setMapDirty(true);
      const layout = (MAP_LAYOUT || D.map_layout || {});
      const exported = {
        mode: layout.mode || 'schematic',
        canvas: layout.canvas || [100, 100],
        note: layout.note || '示意坐标、非经纬度，0–100 归一化生成画布；仅作叙事导航，节点位置不代表原文方位与精确比例',
        nodes: layout.nodes || [],
        regions: layout.regions || [],
        routes: layout.routes || [],
        terrain: layout.terrain || {},
        atlas: layout.atlas || {},
        political_regions: layout.political_regions || [],
        time_slices: layout.time_slices || []
      };
      // 编排把坐标拖出 0–100 后自动带 free 标记，apply-layout 与 audit 据此放宽坐标范围检查
      if (layout.canvasMode === 'free' || map2dLayoutOutside(layout)) exported.canvasMode = 'free';
      const payload = {
        schema: 'novel-atlas/map-layout',
        title: D.meta.title,
        exported_at: new Date().toISOString(),
        note: '节点坐标为示意布局（已含渲染避让/收拢后的最终坐标）；可用 atlas_map.py apply-layout 写回 atlas/spatial.json 与源 spatial.json',
        map_layout: exported
      };
      downloadBlobFile(`${(D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_')}-map-layout.json`,
        new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
      mapDirty = false;
      renderMap();
    });
    const editPersist = document.getElementById('mapEditPersist');
    if (editPersist) editPersist.addEventListener('click', () => {
      if (!mapEditMode || !MAP_LAYOUT) return;
      if (mapModel && bakeResolvedLayout()) mapDirty = true;
      if (!mapSaveLocalLayout()) {
        alert('保存失败：浏览器不允许写入本地存储（可用导出 JSON 代替）。');
        return;
      }
      setMapDirty(false);
      const tip = document.querySelector('#mapInspector .mi-tip');
      if (tip) tip.textContent = '已保存到本浏览器；刷新后仍保留';
    });
    const editReset = document.getElementById('mapEditReset');
    if (editReset) editReset.addEventListener('click', () => {
      const hasLocal = mapHasSavedLayout();
      if ((mapDirty || hasLocal) && !confirm(hasLocal
        ? '放弃本轮拖动并清除本浏览器保存的编排，重新载入？'
        : '放弃本轮拖动并重新载入？')) return;
      mapClearLocalLayout();
      location.reload();
    });
    bindMapInspector();
    document.querySelectorAll('[data-zoom]').forEach(b => b.addEventListener('click', () => {
      const act = b.dataset.zoom;
      if (act === 'in') zoomBy(1.25);
      else if (act === 'out') zoomBy(0.8);
      else if (act === 'reset') { mapFit(); drawMap(); }
      else {
        // 100% = 当前视图的适配比例；单层视图的适配点不是 (0,0)，必须走 mapFit。
        mapFit();
        drawMap();
      }
    }));

    document.querySelectorAll('[data-map-export]').forEach(b => b.addEventListener('click', () => {
      const c = document.getElementById('mapCanvas');
      if (!c) return;
      const title = (D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_');
      if (b.dataset.mapExport === 'png') {
        const a = document.createElement('a');
        a.href = c.toDataURL('image/png');
        a.download = `${title}-${mapMode}.png`;
        a.click();
        return;
      }
      const png = c.toDataURL('image/png');
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${c.width}" height="${c.height}" viewBox="0 0 ${c.width} ${c.height}"><image href="${png}" width="${c.width}" height="${c.height}"/></svg>`;
      downloadBlobFile(`${title}-${mapMode}.svg`, new Blob([svg], { type: 'image/svg+xml' }));
    }));

    mapModel = computeMapModel();
    if (mapMode === 'map2d' && map2dLayer !== 'all' && !map2dLayerOptions().includes(map2dLayer)) {
      map2dLayer = 'all';
      mapModel = computeMapModel();
    }
    if (mapMode === 'map2d' && mapSlice !== 'all' && !mapTimeSlices().some(s => String(s.ch) === mapSlice)) {
      mapSlice = 'all';
      mapModel = computeMapModel();
    }
    mapHoverNode = null; mapHoverEdge = null; mapHoverRegion = null; mapHoverPolitical = null;
    mapDragNode = null; mapDragRegion = null; mapDragStart = null;
    if (mapEditMode && bakeResolvedLayout()) setMapDirty(true);

    const note = document.getElementById('mapNote');
    const fallback = document.getElementById('mapFallback');
    const legend = document.getElementById('mapLegend');
    const tray = document.getElementById('mapTray');
    const trayHead = document.getElementById('mapTrayHead');
    const trayBody = document.getElementById('mapTrayBody');
    const footer = document.getElementById('mapFooter');

    if (mapModel.fallback) {
      const is2d = mapMode === 'map2d';
      note.textContent = is2d
        ? `地图 ${((D._mapLevels || {}).global || 'M1')} · 示意布局，不是精确经纬度；节点位置用于叙事导航`
        : `地图 ${((D._mapLevels || {}).global || 'M1')} · 归属/拓扑关系图 · 节点位置仅用于避让`;
      fallback.hidden = false;
      fallback.replaceChildren();
      const card = tplEl('tpl-map-fallback');
      card.querySelector('.fb-title').textContent = is2d ? '未提供示意布局' : '证据不足，已回退';
      card.querySelector('.fb-body').textContent = mapModel.fallback.reason;
      fallback.append(card);
      card.querySelector('#mapFallbackBtn').addEventListener('click', () => { mapMode = 'topo'; renderMap(); });
      legend.replaceChildren();
      tray.hidden = true;
      footer.replaceChildren(cloneTpl('tpl-map-footer-fallback'));
      return;
    }

    if (!mapModel.nodes.length && !(mapModel.regions && mapModel.regions.length)) {
      note.textContent = mapMode === 'map2d'
        ? '示意布局，不是精确经纬度；当前进度下没有可见地点'
        : '归属/拓扑关系图 · 当前进度下没有可见地点';
      fallback.hidden = false;
      fallback.replaceChildren(cloneTpl('tpl-map-fallback-empty'));
      legend.replaceChildren();
      tray.hidden = true;
      footer.replaceChildren();
      return;
    }

    if (mapMode === 'map2d') {
      const ml = D._mapLevels || {};
      const layer = (ml.layers || []).find(x => x.id === map2dLayer);
      const slice = activeMapSlice();
      note.textContent = `地图 ${ml.global || 'M1'}${layer ? ` · ${layer.name} ${layer.level}` : ''}${slice ? ` · ${slice.label || '时态切片'}（第 ${slice.ch} 章）` : ''} · 示意布局，不是精确经纬度；节点位置用于叙事导航${mapRestoredLocal ? ' · 已恢复本浏览器保存的编排' : ''}${mapEditMode ? ' · 编排模式：拖拽节点或区块，保存/导出' : ''}`;
      // 图例直接画在 canvas 上（见 drawMap2dLegend），DOM 图例留空并隐藏，避免空纸卡残留
      legend.replaceChildren();
      legend.style.display = 'none';
      footer.replaceChildren(cloneTpl('tpl-map-footer-2d'));
      footer.querySelector('.map-help-desk').textContent =
        `滚轮缩放 · 右键/单指拖拽平移 · 点节点看详情${mapEditMode ? ' · 拖拽节点或区块改位置' : ''}`;
      footer.querySelector('.map-help-touch').textContent =
        `双指缩放 · 单指平移 · 轻点看详情${mapEditMode ? ' · 单指拖节点/区块改位置' : ''}`;
      footer.querySelector('.map-level').textContent =
        `地图证据等级 ${ml.global || 'M1'} · ${ml.reason || ''}`;
    } else if (mapMode === 'topo') {
      note.textContent = '归属/拓扑关系图 · 节点位置仅用于避让，不代表原文方位';
      legend.style.display = '';
      const lf = cloneTpl('tpl-map-legend-topo');
      lf.querySelector('.dot').style.background = PALETTE[0];
      legend.replaceChildren(lf);
      footer.replaceChildren(cloneTpl('tpl-map-footer-topo'));
    } else {
      note.textContent = '示意坐标，非真实经纬度；局部位置不可精确到里';
      legend.style.display = '';
      legend.replaceChildren(cloneTpl('tpl-map-legend-m2'));
      const s = mapModel.sat;
      const ff = cloneTpl('tpl-map-footer-m2');
      ff.querySelector('.sat-dir').textContent = `方向 ${s.direction}`;
      ff.querySelector('.sat-dist').textContent = `距离 ${s.distance}`;
      ff.querySelector('.sat-region').textContent = `区域 ${s.region}`;
      footer.replaceChildren(ff);
    }

    // 方位未知托盘
    if (mapMode === 'm2' && mapModel.unknown.length) {
      tray.hidden = false;
      const head = cloneTpl('tpl-map-tray-head');
      head.querySelector('.map-tray-note').textContent =
        ` · ${mapModel.unknown.length} 个节点无方向/距离证据，不进入四象限`;
      trayHead.replaceChildren(head);
      const chips = document.createDocumentFragment();
      mapModel.unknown.forEach(n => {
        const b = tplEl('tpl-map-tray-chip');
        b.dataset.mapGoto = n.id;
        b.textContent = n.name;
        chips.append(b);
      });
      trayBody.replaceChildren(chips);
      trayBody.querySelectorAll('[data-map-goto]').forEach(el => {
        el.addEventListener('click', () => openMapPlace(el.dataset.mapGoto));
      });
    } else {
      tray.hidden = true;
    }

    const polWrap = document.getElementById('mapPoliticalWrap');
    const polToggle = document.getElementById('mapPoliticalToggle');
    if (polWrap && polToggle) {
      const has = !!(MAP_LAYOUT && (MAP_LAYOUT.political_regions || []).length);
      polWrap.hidden = !has || mapMode !== 'map2d';
      polToggle.checked = mapPoliticalOn;
      polToggle.onchange = () => {
        mapPoliticalOn = polToggle.checked;
        drawMap();
      };
    }

    bindMapDetailKeys();
    mapBindCanvas();
    mapResize(false);
  }

  function mapSyncCanvasBacking(canvas, stage) {
    const rect = stage.getBoundingClientRect();
    canvas.width = rect.width * DPR;
    canvas.height = rect.height * DPR;
    canvas.style.width = rect.width + 'px';
    canvas.style.height = rect.height + 'px';
    return rect;
  }
  function mapRefitIfOutside() {
    if (!map2dContentOutside(mapModel)) return;
    const stage = document.getElementById('mapStage');
    const canvas = document.getElementById('mapCanvas');
    if (!stage) return;
    mapSyncCompactStageHeight(stage);
    if (canvas) mapSyncCanvasBacking(canvas, stage);
    mapFit();
  }
  // 编排中拖节点/区块落定：松手与双指第二指落下共用同一入口（不回弹、不触发打开详情）
  function mapSettleEditDrag() {
    if (!mapDragStart) return false;
    const st = mapDragStart;
    mapEdgePanStop();
    mapDragNode = null; mapDragRegion = null; mapDragStart = null;
    mapEditSelected = st.nodeId || null;
    mapEditRegion = st.regionId || null;
    mapModel = computeMapModel();
    if (bakeResolvedLayout()) setMapDirty(true);
    refreshMapInspector();
    mapRefitIfOutside();
    drawMap();
    return true;
  }
  function mapResize(preserveView) {
    const canvas = document.getElementById('mapCanvas');
    const stage = document.getElementById('mapStage');
    if (!canvas || !stage) return;
    mapSyncCompactStageHeight(stage);
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    mapSyncCanvasBacking(canvas, stage);
    const old = preserveView && mapView.vw && mapView.vh
      ? {
        kx: mapView.kx, ky: mapView.ky, x: mapView.x, y: mapView.y,
        fitKx: mapView.fitKx, fitKy: mapView.fitKy, vw: mapView.vw, vh: mapView.vh
      }
      : null;
    mapFit();
    if (old) {
      // 窗口尺寸变化时保留当前缩放层级与画布中心对应的世界坐标；紧凑舞台保持单一倍率以维持 kx=ky
      const wx = (old.vw / 2 - old.x) / (old.kx || 1);
      const wy = (old.vh / 2 - old.y) / (old.ky || 1);
      if (mapCompactStage() || mapFsOn) {
        const z = old.fitKx ? old.kx / old.fitKx : 1;
        mapView.kx = mapView.ky = mapView.k = (mapView.fitKx || 1) * z;
      } else {
        const zx = old.fitKx ? old.kx / old.fitKx : 1;
        const zy = old.fitKy ? old.ky / old.fitKy : 1;
        mapView.kx = (mapView.fitKx || 1) * zx;
        mapView.ky = (mapView.fitKy || 1) * zy;
        mapView.k = Math.min(mapView.kx, mapView.ky);
      }
      mapView.x = rect.width / 2 - wx * mapView.kx;
      mapView.y = rect.height / 2 - wy * mapView.ky;
    }
    mapView.vw = rect.width;
    mapView.vh = rect.height;
    if (Number.isFinite(bootZoomPending) && bootZoomPending > 0) {
      const z = bootZoomPending;
      bootZoomPending = 0;
      zoomBy(z);
      return;
    }
    drawMap();
  }

  const mapPointer = { x: 0, y: 0 };
  function mapEndDrag(canvas, pointerId, clientX, clientY) {
    canvas.classList.remove('dragging');
    try { canvas.releasePointerCapture(pointerId); } catch (err) { /* 指针已释放 */ }
    if (curView === 'map') {
      const rect = canvas.getBoundingClientRect();
      const mx = clientX - rect.left, my = clientY - rect.top;
      mapHoverNode = mapPickNode(mx, my);
      mapHoverEdge = mapHoverNode ? null : mapPickEdge(mx, my);
      mapHoverPolitical = (!mapHoverNode && !mapHoverEdge && !mapEditMode) ? mapPoliticalAt(mx, my) : null;
      mapHoverRegion = (!mapHoverNode && !mapHoverEdge && !mapHoverPolitical) ? mapPickRegion(mx, my) : null;
      canvas.style.cursor = (mapHoverNode || mapHoverEdge || mapHoverPolitical) ? 'pointer'
        : (mapHoverRegion ? (mapEditMode ? 'move' : 'pointer') : 'grab');
    }
  }
  function mapBindCanvas() {
    const canvas = document.getElementById('mapCanvas');
    if (!canvas) return;
    // 手势状态随画布 DOM 生命周期：renderMap 重建画布时自然销毁，不挂 window 监听避免叠加
    const activePointers = new Map();   // 非鼠标 pointerId → { x, y }（client 坐标）
    let pinch = null;                   // { mx, my, d } 画布局部中点与指距；非 null 表示双指会话未完全结束
    let pressStart = null;              // 本次单指按下的 client 坐标（算轻点总位移阈值）

    const localXY = (cx, cy) => {
      const rect = canvas.getBoundingClientRect();
      return { x: cx - rect.left, y: cy - rect.top };
    };
    const pinchStateFromPointers = () => {
      const pts = [...activePointers.values()];
      const a = localXY(pts[0].x, pts[0].y), b = localXY(pts[1].x, pts[1].y);
      return { mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1 };
    };
    const resetSingleGesture = () => {
      mapDragNode = null; mapDragRegion = null; mapDragStart = null;
      mapPanning = false; mapLast = null; mapPressNode = null;
    };
    const clearMapHover = () => {
      mapHoverNode = null; mapHoverEdge = null; mapHoverPolitical = null; mapHoverRegion = null;
    };

    canvas.onpointerdown = e => {
      const mouse = e.pointerType === 'mouse';
      // 桌面右键拖拽平移，左键点选/编辑拖拽；移动端单指平移/拖区块、双指缩放、轻点看详情。
      if (mouse && e.button !== 0 && e.button !== 2) return;
      e.preventDefault();
      if (!mouse) activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器忽略 */ }

      // 第二根或更多手指落下：编排拖动先落定，进入双指缩放/平移直到全部手指抬起
      if (!mouse && activePointers.size >= 2) {
        mapEdgePanStop();
        if (mapDragStart && mapEditMode) mapSettleEditDrag();
        resetSingleGesture();
        clearMapHover();
        mapMoved = true;
        pinch = pinchStateFromPointers();
        canvas.classList.add('dragging');
        drawMap();
        return;
      }

      const rect = canvas.getBoundingClientRect();
      const px = e.clientX - rect.left, py = e.clientY - rect.top;
      mapPointer.x = px; mapPointer.y = py;
      const n = mapPickNode(px, py);
      mapPressNode = mouse && e.button === 2 ? null : n;
      mapMoved = false;
      pressStart = { x: e.clientX, y: e.clientY };
      mapLast = { x: e.clientX, y: e.clientY };
      mapDragRegion = null;
      mapDragStart = null;
      if (mouse && e.button === 2) {
        mapDragNode = null;
        mapPanning = true;
      } else {
        mapDragNode = (mapEditMode && n) ? n : null;
        mapPanning = !mapDragNode;
        if (mapEditMode && !mapDragNode) {
          const region = mapPickRegion(px, py);
          if (region) {
            mapDragRegion = region;
            mapPanning = false;
            mapDragStart = mapBeginBlockDrag(px, py, null, region);
          }
        } else if (mapDragNode) {
          mapDragStart = mapBeginBlockDrag(px, py, mapDragNode, null);
        }
        if (mapDragStart) {
          mapDragPointer = { x: px, y: py };
          mapEdgePanStart();
        }
      }
      canvas.classList.add('dragging');
    };
    canvas.onpointermove = e => {
      if (curView !== 'map') return;
      const mouse = e.pointerType === 'mouse';
      if (!mouse && activePointers.has(e.pointerId)) {
        activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      }
      if (pinch && activePointers.size >= 2) {
        const pts = [...activePointers.values()];
        const a = localXY(pts[0].x, pts[0].y), b = localXY(pts[1].x, pts[1].y);
        pinch = mapPinchStep(pinch, a.x, a.y, b.x, b.y);
        mapMoved = true;
        clearMapHover();
        canvas.style.cursor = 'grabbing';
        drawMap();
        return;
      }
      if (!mouse && activePointers.size >= 2) return;

      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      if (mapDragStart) {
        if (!mapEditMode) return;
        if (pressStart && Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) > (mouse ? 3 : 10)) mapMoved = true;
        mapDragPointer = { x: mx, y: my };
        mapApplyBlockDrag(mx, my);
        drawMap();
        return;
      }
      if (mapPanning && mapLast) {
        const dx = e.clientX - mapLast.x, dy = e.clientY - mapLast.y;
        if (!mapMoved) {
          const fromStart = pressStart ? Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) : Math.hypot(dx, dy);
          // 触屏轻点 slop=10px（对齐图谱），鼠标 3px；子阈值更新 mapLast 防跨阈值首步跳变
          if (fromStart < (mouse ? 3 : 10)) {
            mapLast = { x: e.clientX, y: e.clientY };
            return;
          }
          mapMoved = true;
        }
        mapView.x += dx;
        mapView.y += dy;
        mapLast = { x: e.clientX, y: e.clientY };
        mapPointer.x = mx; mapPointer.y = my;
        canvas.style.cursor = 'grabbing';
        drawMap();
        return;
      }
      mapPointer.x = mx; mapPointer.y = my;
      mapHoverNode = mapPickNode(mx, my);
      mapHoverEdge = mapHoverNode ? null : mapPickEdge(mx, my);
      mapHoverPolitical = (!mapHoverNode && !mapHoverEdge && !mapEditMode) ? mapPoliticalAt(mx, my) : null;
      mapHoverRegion = (!mapHoverNode && !mapHoverEdge && !mapHoverPolitical) ? mapPickRegion(mx, my) : null;
      canvas.style.cursor = (mapHoverNode || mapHoverEdge || mapHoverPolitical) ? 'pointer'
        : (mapHoverRegion ? (mapEditMode ? 'move' : 'pointer') : 'grab');
      drawMap();
    };
    // 双指会话收尾：>=2 指重锚 pinch，=1 指转单指续移（不跳、不触发轻点），=0 指彻底清状态
    function finishPinchSession(canvas, e) {
      mapEdgePanStop();
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
      clearMapHover();
      if (activePointers.size >= 2) {
        pinch = pinchStateFromPointers();
        mapMoved = true;
        clearMapHover();
        canvas.classList.add('dragging');
        drawMap();
        return true;
      }
      pinch = null;
      resetSingleGesture();
      if (activePointers.size === 1) {
        const [p] = [...activePointers.values()];
        mapPanning = true; mapMoved = true;
        mapLast = { x: p.x, y: p.y };
        pressStart = { x: p.x, y: p.y };
        canvas.classList.add('dragging');
      } else {
        mapMoved = false; pressStart = null;
        clearMapHover();
      }
      drawMap();
      return true;
    }
    canvas.onpointerup = e => {
      const mouse = e.pointerType === 'mouse';
      if (!mouse) activePointers.delete(e.pointerId);
      if (pinch) { finishPinchSession(canvas, e); return; }
      if (mapDragStart) {
        mapSettleEditDrag();
      } else if (mapPanning && !mapMoved) {
        const rect = canvas.getBoundingClientRect();
        const mx = e.clientX - rect.left, my = e.clientY - rect.top;
        const pol = mapPressNode ? null : mapPoliticalAt(mx, my);
        if (pol) {
          const org = byId.get(pol.org);
          if (org) renderLite(org, { places: (pol.places || []).filter(pid => placeById.has(pid)) });
        } else if (mapPressNode) {
          activateMapNode(mapPressNode.id);
        } else if (!mapEditMode) {
          const region = mapPickRegion(mx, my);
          const place = region ? map2dRegionPlace(region) : null;
          if (place) openMapDetail(place.id);
        }
      }
      mapDragNode = null; mapDragRegion = null; mapDragStart = null;
      mapPanning = false; mapLast = null; mapPressNode = null;
      pressStart = null;
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
    };
    canvas.onpointercancel = e => {
      const mouse = e.pointerType === 'mouse';
      if (!mouse) activePointers.delete(e.pointerId);
      if (pinch) { finishPinchSession(canvas, e); return; }
      mapEdgePanStop();
      resetSingleGesture();
      pressStart = null;
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
    };
    canvas.oncontextmenu = e => e.preventDefault();
    canvas.onwheel = e => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      zoomMapBy(e.deltaY < 0 ? 1.1 : 0.9, mx, my);
      drawMap();
    };
  }

  window.addEventListener('resize', () => { if (curView === 'map') mapResize(true); });

  // 调试/验收桥：只读暴露模型、统计与画布，不参与界面交互
  window.__atlasMap = {
    getModel: () => mapModel,
    getView: () => ({ ...mapView }),
    stats: () => (mapModel && mapModel._stats) || null,
    canvas: () => document.getElementById('mapCanvas'),
    set2dLayer: l => { map2dLayer = l; renderMap(); },
    setMode: m => { mapMode = m; renderMap(); },
    // 局部图抽屉
    openDetail: id => mapDetailJump(id),
    closeDetail: () => closeMapDetail(),
    getDetail: () => mapDetailModel,
    getDetailState: () => ({ stack: mapDetailStack.slice(), info: mapDetailInfoId })
  };

