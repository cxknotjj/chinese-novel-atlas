/* Novel Atlas viewer · 图谱交互与详情面板
   职责：命中测试 / 拖拽 / 选择 / 侧栏详情 */
  function toWorld(px, py) { return { x: (px - view.x) / view.k, y: (py - view.y) / view.k }; }
  function toScreen(n) { return { x: n.x * view.k + view.x, y: n.y * view.k + view.y }; }
  function relLabel(l) { return l.ref.label || REL_CN[l.type] || '关系'; }

  /* 悬停状态变化时请求重绘：轻悬停也要画朱砂光环，不能等下一次选中/相机动画 */
  function setGraphHover(id, link) {
    if (hoverId === id && hoverLink === link) return;
    hoverId = id; hoverLink = link;
    needsDraw = true;
    animUntil = performance.now() + 260;
  }

  function pickLink(px, py) {
    let best = null, bestD = 5.5;
    links.forEach(l => {
      if (!visibleLink(l)) return;
      const a = toScreen(l.s), b = toScreen(l.t);
      const vx = b.x - a.x, vy = b.y - a.y;
      const len2 = vx * vx + vy * vy || 1;
      const t = Math.max(0, Math.min(1, ((px - a.x) * vx + (py - a.y) * vy) / len2));
      const qx = a.x + vx * t, qy = a.y + vy * t;
      const d = Math.hypot(px - qx, py - qy);
      if (d < bestD) { bestD = d; best = l; }
    });
    return best;
  }
  function pick(px, py) {
    const p = toWorld(px, py);
    let best = null, bestD = Infinity;
    nodes.forEach(n => {
      if (!visibleNode(n)) return;
      const d = Math.hypot(n.x - p.x, n.y - p.y);
      // 与绘制保持一致的保底半径，缩得很远时也能点中
      const hitR = Math.max(n.r, 5.2 / Math.max(view.k, 0.1)) + 6;
      if (d < hitR && d < bestD) { bestD = d; best = n; }
    });
    return best;
  }

  let dragNode = null, panning = false, last = null, moved = false, clickedEmpty = false;
  let pressNode = null;              // 按下时命中的节点：抬手没移动就直接选中
  let pressStart = null;             // 按下位置：触屏轻点的位移阈值
  const activePointers = new Map();  // pointerId → { x, y }，双指缩放用
  let pinch = null;                  // { d, k, world }：起始指距、起始缩放、锚点世界坐标

  function canvasPos(e) {
    const rect = canvas.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }
  function pinchAnchor() {
    const [a, b] = [...activePointers.values()];
    const rect = canvas.getBoundingClientRect();
    const mx = (a.x + b.x) / 2 - rect.left, my = (a.y + b.y) / 2 - rect.top;
    return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: view.k, world: toWorld(mx, my) };
  }
  function endGesture() {
    dragNode = null; panning = false; last = null;
    clickedEmpty = false; pressNode = null; pressStart = null;
    canvas.classList.remove('dragging');
  }

  canvas.addEventListener('pointerdown', e => {
    const mouse = e.pointerType === 'mouse';
    if (mouse && e.button !== 0 && e.button !== 2) return;   // 只认左键与右键
    if (!mouse) e.preventDefault();   // 触屏：别让页面滚动/缩放抢走手势
    camAnim = null;
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器忽略 */ }

    // 第二根手指落下：进入双指缩放，丢掉单指状态
    if (activePointers.size === 2) {
      endGesture();
      pinch = pinchAnchor();
      setGraphHover(null, null);
      canvas.classList.add('dragging');
      return;
    }
    if (activePointers.size > 2) return;

    const p = canvasPos(e);
    const n = pick(p.x, p.y);
    moved = false;
    pressStart = { x: e.clientX, y: e.clientY };
    if (mouse && e.button === 2) {
      // 右键与地图一致：只平移，不抓节点、不选中，也不弹浏览器菜单
      dragNode = null; pressNode = null; clickedEmpty = false;
      panning = true; last = { x: e.clientX, y: e.clientY };
    } else if (n) {
      // 鼠标左键 / 触屏：按在节点上就抓节点；位移很小时抬手算轻点选中。
      // 之前触屏一律平移，导致手机上节点既不能拖、轻点也常被微小抖动判定成拖动。
      clickedEmpty = false; pressNode = n;
      dragNode = n; n.fixed = true; n._px = e.clientX; n._py = e.clientY;
      panning = false; last = null;
      setGraphHover(null, null);
    } else {
      // 空白处：鼠标左键 / 单指平移
      clickedEmpty = true; pressNode = null;
      dragNode = null; panning = true; last = { x: e.clientX, y: e.clientY };
      setGraphHover(null, null);
    }
    canvas.classList.add('dragging');
  });

  // canvas 会被浏览器当成「图片」，右键默认弹「图片另存为 / 复制图片」。
  // 地图早就阻止了，图谱这里补上；右键拖拽的平移逻辑在上面。
  canvas.addEventListener('contextmenu', e => e.preventDefault());

  window.addEventListener('pointermove', e => {
    if (activePointers.has(e.pointerId)) activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    // 双指缩放：以两指中点为锚，缩放同时跟随中点平移
    if (pinch && activePointers.size >= 2) {
      const [a, b] = [...activePointers.values()];
      const rect = canvas.getBoundingClientRect();
      const mx = (a.x + b.x) / 2 - rect.left, my = (a.y + b.y) / 2 - rect.top;
      const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
      const fit = view.fitK || view.k || 1;
      const z = Math.max(0.35, Math.min(6, (pinch.k / fit) * (d / pinch.d)));
      view.k = fit * z;
      view.x = mx - pinch.world.x * view.k;
      view.y = my - pinch.world.y * view.k;
      return;
    }

    const slop = e.pointerType === 'mouse' ? 3 : 10;
    if (dragNode) {
      const p = canvasPos(e);
      if (Math.hypot(e.clientX - dragNode._px, e.clientY - dragNode._py) > slop) moved = true;
      const w = toWorld(p.x, p.y);
      dragNode.x = w.x; dragNode.y = w.y;
      alpha = Math.max(alpha, 0.28);
      return;
    }
    if (panning && last) {
      if (!moved && pressStart &&
          Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) > slop) moved = true;
      view.x += e.clientX - last.x; view.y += e.clientY - last.y;
      last = { x: e.clientX, y: e.clientY };
      return;
    }
    // 以下只服务鼠标悬停：触屏没有 hover，别在拖动时反复算命中
    if (e.pointerType !== 'mouse' || e.target !== canvas) { setGraphHover(null, null); return; }
    const p = canvasPos(e);
    if (p.x < 0 || p.y < 0 || p.x > W || p.y > H) { setGraphHover(null, null); return; }
    const n = pick(p.x, p.y);
    setGraphHover(n ? n.id : null, n ? null : pickLink(p.x, p.y));
    pointer = { x: p.x, y: p.y };
    canvas.style.cursor = (n || hoverLink) ? 'pointer' : 'grab';
  });

  function onPointerEnd(e) {
    if (!activePointers.has(e.pointerId)) return;   // 只处理自己按下过的指针
    activePointers.delete(e.pointerId);
    try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* 指针已释放 */ }

    if (pinch) {
      if (activePointers.size >= 2) { pinch = pinchAnchor(); return; }
      pinch = null;
      if (activePointers.size === 1) {
        // 还剩一指：以它当前位置继续平移，避免抬手瞬间图跳一下
        const [p] = [...activePointers.values()];
        dragNode = null; panning = true; moved = true;
        last = { x: p.x, y: p.y };
        return;
      }
      endGesture();
      return;
    }

    if (dragNode) {
      const n = dragNode;
      const dist = Math.hypot(e.clientX - n._px, e.clientY - n._py);
      const tapSlop = e.pointerType === 'mouse' ? 6 : 12;
      if (dist < tapSlop) select(n.id);
      else { n.fixed = false; saveLayoutCache(); }   // 手动拖过节点，记住这次布局
    } else if (pressNode && !moved) {
      select(pressNode.id);                    // 触屏轻点节点
    } else if (clickedEmpty && !moved) {
      selectId = null; closePanel();
    }
    endGesture();
  }
  window.addEventListener('pointerup', onPointerEnd);
  window.addEventListener('pointercancel', onPointerEnd);

  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    camAnim = null;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const before = toWorld(mx, my);
    // 倍数作用于「适配比例」，与地图 zoomMapBy 同一套语义。
    // fitView 算出的 k 随节点分布与视口在 0.42–1.4 之间浮动，用绝对上限（原 3.2）
    // 会让布局紧凑的书只能放大一点点，布局稀疏的书又能放到很大。
    const fit = view.fitK || view.k || 1;
    const z = Math.max(0.35, Math.min(6, (view.k / fit) * (e.deltaY < 0 ? 1.1 : 0.9)));
    view.k = fit * z;
    const after = toWorld(mx, my);
    view.x += (after.x - before.x) * view.k;
    view.y += (after.y - before.y) * view.k;
  }, { passive: false });

  canvas.addEventListener('dblclick', () => {
    nodes.forEach(n => { n.fixed = false; });
    alpha = 0.5;
    setTimeout(fitView, 60);
  });

  /* ================= 详情面板 ================= */
  const panel = document.getElementById('panel');
  const panelBody = document.getElementById('panelBody');

  function closePanel(keepSelection) {
    panel.classList.remove('open');
    const mobile = window.matchMedia('(max-width: 900px)').matches;
    // 手机端面板全屏，点 × 只是收起面板，保留选中态让图谱继续虚化；
    // 切视图 / 点空白仍会清空，避免选中状态串到别的页面。
    if (!(keepSelection && mobile)) selectId = null;
  }
  function animatePanelBody() {
    panelBody.classList.remove('switch-in');
    void panelBody.offsetWidth;
    panelBody.classList.add('switch-in');
  }
  document.getElementById('panelClose').addEventListener('click', () => closePanel(true));
  // Esc 同 ×：面板打开时才响应，避免抢掉搜索框与地图的 Esc
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && panel.classList.contains('open')) closePanel(true);
  });

  function relColor(t) { return (REL_STYLE[t] || REL_STYLE.social).color; }

  /* 实体面板分区折叠阈值：仅超过阈值才默认折叠，未超阈值保持展开（每次选中重算）
     生平区由 86-entitybriefs.feature.js 按同一张表设置（briefs） */
  const ENT_FOLD_LIMITS = { power: 5, relations: 8, foreshadows: 5, briefs: 5 };

  function fillPowerHistory(host, e) {
    const h = e.power_history || [];
    if (!h.length) { host.remove(); return; }
    const list = host.querySelector('.power-list');
    h.forEach(p => {
      const row = tplEl('tpl-power-history-row');
      row.querySelector('.power-ch').textContent = `第 ${p.ch} 章`;
      row.querySelector('.power-realm').textContent = powerFull(p);
      if (p.note) row.querySelector('.power-note').textContent = ' · ' + p.note;
      else row.querySelector('.power-note').remove();
      list.append(row);
    });
  }

  function select(id, opts = {}) {
    const rec = allById.get(id);
    if (!rec) return;
    if (rec._kind !== 'entity') { renderLite(rec); return; }
    // 详情抽屉在百科 / 图鉴 / 境界等视图里也能打开：调整图谱筛选、节点脉冲与
    // 镜头居中只属于图谱视图，别的视图里做只会悄悄改掉图谱状态（bug #82）。
    const inGraph = curView === 'graph';
    if (inGraph) ensureNodeVisible(id);
    selectId = id;
    const e = rec;
    const neighbors = links.filter(l => l.s.id === id || l.t.id === id)
      .map(l => ({ other: l.s.id === id ? l.t : l.s, rel: l.ref }))
      .sort((a, b) => (b.rel.weight || 0) - (a.rel.weight || 0));

    const power = powerAt(id);
    const myForeshadows = FORESHADOWS.filter(f =>
      (f.content || '').includes(e.name) ||
      (f.note || '').includes(e.name));

    panelBody.replaceChildren(cloneTpl('tpl-panel-entity'));
    const iconHost = panelBody.querySelector('.ent-icon-lg');
    const ic = entityIcon(e.type, 'entity-icon-lg');
    if (ic) iconHost.append(ic);
    const nameText = panelBody.querySelector('.ent-name-text');
    nameText.textContent = e.name;
    nameText.after(...buildEntityTagNodes(e, entityTagCtx(), 'name'));
    panelBody.querySelector('.ent-meta').textContent =
      `${TYPE_NAME[e.type] || ''} · 第 ${e.first_ch} 章登场${e.last_ch ? ` · 第 ${e.last_ch} 章退场` : ''}` +
      `${power ? ` · 当前 ${powerFull(power)}` : ''}`;
    const grp = panelBody.querySelector('.chip.grp');
    grp.style.background = GROUP_COLOR[e.group] || '#999';
    grp.textContent = e.group;
    const aliasHost = panelBody.querySelector('.alias-chips');
    (e.aliases || []).forEach(a => {
      const chip = tplEl('tpl-chip');
      chip.textContent = a;
      aliasHost.append(chip);
    });
    const descEl = panelBody.querySelector('.ent-desc');
    descEl.textContent = e.desc || '';
    descEl.append(...buildEntityTagNodes(e, entityTagCtx(), 'desc'));

    const attrsSec = panelBody.querySelector('.ent-attrs');
    if (e.attrs) {
      const attrsEl = attrsSec.querySelector('.attrs');
      Object.entries(e.attrs).forEach(([k, v], i) => {
        if (i) attrsEl.append(document.createElement('br'));
        const pair = cloneTpl('tpl-attr-pair');
        pair.querySelector('b').textContent = k;
        pair.querySelector('span').textContent = ' · ' + v;
        attrsEl.append(pair);
      });
    } else attrsSec.remove();

    fillPowerHistory(panelBody.querySelector('.ent-power-history'), e);
    const relHost = panelBody.querySelector('.ent-relations');
    neighbors.forEach(n => {
      const item = tplEl('tpl-rel-item');
      item.dataset.goto = n.other.id;
      item.querySelector('.rel-dot').style.background = relColor(n.rel.type);
      const nameEl = item.querySelector('.rel-name');
      const rowIcon = entityIcon(n.other.ref.type, 'entity-icon-sm');
      if (rowIcon) nameEl.append(rowIcon);
      nameEl.append(document.createTextNode(n.other.name));
      item.querySelector('.rel-label').textContent = n.rel.label || REL_CN[n.rel.type] || '';
      relHost.append(item);
    });

    const fsTitle = panelBody.querySelector('.ent-fs-title');
    const fsHost = panelBody.querySelector('.ent-foreshadows');
    if (myForeshadows.length) {
      myForeshadows.forEach(f => {
        const item = tplEl('tpl-rel-item');
        item.querySelector('.rel-dot').style.background = STATUS_META[fsStatus(f)].color;
        const nameEl = item.querySelector('.rel-name');
        nameEl.style.fontSize = '14px';
        nameEl.textContent = f.content;
        item.querySelector('.rel-label').remove();
        fsHost.append(item);
      });
    } else {
      const fsSection = panelBody.querySelector('.ent-fs-section');
      if (fsSection) fsSection.remove();
      else { fsTitle.remove(); fsHost.remove(); }
    }
    // 三区折叠：写计数并按阈值重算开合（生平区由可选模块按同表处理；不保存跨人物状态，空数据区已整块移除）
    const entFoldCounts = {
      power: (e.power_history || []).length,
      relations: neighbors.length,
      foreshadows: myForeshadows.length
    };
    panelBody.querySelectorAll('details[data-ent-fold]').forEach(d => {
      const key = d.dataset.entFold;
      const n = entFoldCounts[key] || 0;
      const num = d.querySelector('.ent-fold-n');
      if (num) num.textContent = key === 'power' ? `· ${n} 条` : `· ${n}`;
      d.open = n <= ENT_FOLD_LIMITS[key];
    });
    panel.classList.add('open');
    animatePanelBody();
    const picked = nodeById.get(id);
    if (inGraph) {
      pulseNode(picked);
      if (opts.center && picked) centerOn(picked, true);
    }
    panelBody.querySelectorAll('[data-goto]').forEach(el => {
      el.addEventListener('click', () => {
        const t = el.getAttribute('data-goto');
        select(t, { center: true });
      });
    });
  }

  function renderLite(r, opts) {
    const kindCn = r.type === 'org' ? '势力' : r._kind === 'place' ? '地点' : '设定';
    panelBody.replaceChildren(cloneTpl('tpl-panel-lite'));
    const iconHost = panelBody.querySelector('.ent-icon-lg');
    const ic = r.type ? entityIcon(r.type, 'entity-icon-lg') : null;
    if (ic) iconHost.append(ic);
    panelBody.querySelector('.ent-name-text').textContent = r.name;
    panelBody.querySelector('.ent-meta').textContent =
      `${r.type ? TYPE_NAME[r.type] : kindCn} · 第 ${r.first_ch || '?'} 章出现`;
    const extra = panelBody.querySelector('.lite-extra');
    if (r.parent) {
      const p = allById.get(r.parent);
      if (p) {
        const line = tplEl('tpl-chip-line');
        line.querySelector('.chip').textContent = `上级：${p.name}`;
        extra.append(line);
      }
    }
    if (r._kind === 'concept' && r.kind) {
      const line = tplEl('tpl-chip-line');
      line.querySelector('.chip').textContent =
        { worldview: '世界观', golden_finger: '金手指', technique: '功法',
          item_grade: '品阶', organization_rule: '组织规则', prophecy: '预言' }[r.kind] || r.kind;
      extra.append(line);
    }
    const covered = opts && Array.isArray(opts.places) ? opts.places : [];
    if (covered.length) {
      const sec = document.createElement('div');
      sec.className = 'lite-places';
      const title = document.createElement('div');
      title.className = 'sec-title';
      title.textContent = `覆盖地点 · ${covered.length}`;
      const row = document.createElement('div');
      row.className = 'geo-chip-row';
      covered.forEach(pid => {
        const p = placeById.get(pid);
        if (!p) return;
        const b = tplEl('tpl-map-child-chip');
        b.dataset.mapDetail = pid;
        b.querySelector('.geo-chip-name').textContent = p.name;
        b.querySelector('.geo-chip-ch').textContent = `第${p.first_ch || '—'}章`;
        b.addEventListener('click', () => openMapDetail(pid));
        row.append(b);
      });
      sec.append(title, row);
      extra.append(sec);
    }
    panelBody.querySelector('.ent-desc').textContent = r.desc || '';

    const rulesSec = panelBody.querySelector('.lite-rules');
    if (r.rules && r.rules.length) {
      const host = rulesSec.querySelector('.attrs');
      r.rules.forEach((x, i) => {
        if (i) host.append(document.createElement('br'));
        host.append(document.createTextNode('· ' + x));
      });
    } else rulesSec.remove();
    const limitsSec = panelBody.querySelector('.lite-limits');
    if (r.limits && r.limits.length) {
      const host = limitsSec.querySelector('.attrs');
      host.style.color = 'var(--crimson)';
      r.limits.forEach((x, i) => {
        if (i) host.append(document.createElement('br'));
        host.append(document.createTextNode('· ' + x));
      });
    } else limitsSec.remove();
    panel.classList.add('open');
    animatePanelBody();
  }

