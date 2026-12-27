/* Novel Atlas viewer · 搜索与启动
   职责：全书搜索 / 启动参数 / loop 初始化 */
  /* ================= 全书搜索 ================= */
  const searchInput = document.getElementById('search');
  const searchPanel = document.getElementById('searchPanel');
  // 手机上顶栏只有一百多像素：占位只保留「人物 / 地点」，完整范围留在 title。
  if (searchInput) {
    const shortPlaceholder = '人物 / 地点';
    const fullPlaceholder = searchInput.getAttribute('placeholder') || '';
    const syncPlaceholder = () => {
      if (window.matchMedia('(max-width: 900px)').matches) searchInput.placeholder = shortPlaceholder;
      else if (fullPlaceholder) searchInput.placeholder = fullPlaceholder;
    };
    syncPlaceholder();
    if (window.matchMedia) {
      const mq = window.matchMedia('(max-width: 900px)');
      if (mq.addEventListener) mq.addEventListener('change', syncPlaceholder);
      else if (mq.addListener) mq.addListener(syncPlaceholder);
    }
  }
  function searchText(obj, fields) {
    return fields.map(k => {
      const v = obj[k];
      if (Array.isArray(v)) return v.join(' ');
      return v == null ? '' : String(v);
    }).join(' ').toLowerCase();
  }
  function indexEntries(data, cutoffCh, all) {
    const out = [];
    (data.entities || []).forEach(e => {
      if (!all && typeof e.first_ch === 'number' && e.first_ch > cutoffCh) return;
      out.push({
        kind: e.type === 'character' ? '人物' : e.type === 'org' ? '势力' : e.type === 'item' ? '器物' : '妖兽',
        id: e.id, name: e.name, desc: e.desc || '',
        badgeItem: e,
        text: searchText(e, ['name', 'aliases', 'desc', 'group']),
        first: e.first_ch
      });
    });
    (data.places || []).forEach(p => {
      if (!all && typeof p.first_ch === 'number' && p.first_ch > cutoffCh) return;
      out.push({ kind: '地点', id: p.id, name: p.name, desc: p.desc || '',
        badgeItem: p,
        text: searchText(p, ['name', 'desc']), first: p.first_ch });
    });
    (data.concepts || []).forEach(c => {
      if (!all && typeof c.first_ch === 'number' && c.first_ch > cutoffCh) return;
      out.push({ kind: '设定', id: c.id, name: c.name, desc: c.desc || '',
        badgeItem: c,
        text: searchText(c, ['name', 'desc', 'rules', 'limits']), first: c.first_ch });
    });
    (data.foreshadows || []).forEach(f => {
      if (!all && typeof f.plant_ch === 'number' && f.plant_ch > cutoffCh) return;
      out.push({ kind: '伏笔', id: f.id, name: f.content || '未命名伏笔', desc: f.thread || '',
        text: searchText(f, ['content', 'thread', 'note']), first: f.plant_ch, foreshadow: f });
    });
    (data.anomalies || []).forEach(a => {
      out.push({ kind: '疑点', id: a.id, name: a.title || '', desc: a.kind_cn || '',
        text: searchText(a, ['title', 'detail', 'reader_note', 'kind_cn']),
        first: (a.chapter_range || [])[0], anomaly: a });
    });
    (data.chapters || []).forEach(c => {
      if (!all && c.ch > cutoffCh) return;
      out.push({ kind: '章节', id: String(c.ch), name: `第 ${c.ch} 章 ${c.title || ''}`,
        desc: c.summary || '', text: searchText(c, ['title', 'summary', 'hook']),
        first: c.ch, chapter: c });
    });
    return out;
  }
  let searchIndexCache = null;
  /** 切换进度后必须丢弃缓存，否则搜到的还是旧范围的实体 */
  function resetSearchIndex() { searchIndexCache = null; }
  function getSearchIndex() {
    if (!searchIndexCache) searchIndexCache = indexEntries(D, cutoff, false);
    return searchIndexCache;
  }
  function futureSearch(q) {
    const max = maxChapter(FULL_D);
    if (cutoff >= max) return [];
    const out = [];
    const visible = new Set(getSearchIndex().map(x => x.id));
    const full = indexEntries(FULL_D, max, true);
    full.forEach(x => {
      if (visible.has(x.id) || !x.text.includes(q)) return;
      const first = typeof x.first === 'number' ? x.first : null;
      if (!first || first <= cutoff) return;
      out.push({ kind: x.kind, first });
    });
    return out;
  }
  function hideSearch() {
    if (searchPanel) searchPanel.hidden = true;
  }
  function searchResultClick(item) {
    hideSearch();
    if (!item) return;
    if (item.chapter) { showChapter(item.chapter); return; }
    if (item.foreshadow) { setView('foreshadow'); return; }
    if (item.anomaly) { setView('anomalies'); return; }
    const rec = allById.get(item.id);
    if (!rec) return;
    if (rec._kind === 'entity') { setView('graph'); select(item.id, { center: true }); }
    else if (rec._kind === 'place') openPlace(item.id);
    else renderLite(rec);
  }
  async function doSearch(raw) {
    const q = String(raw || '').trim().toLowerCase();
    if (!q) { hideSearch(); return; }
    if (window.ATLAS_LAZY && window.ATLAS_LOAD_ALL) await window.ATLAS_LOAD_ALL();
    const allVisible = getSearchIndex().filter(x => x.text.includes(q));
    const allFuture = futureSearch(q);
    const visible = allVisible.slice(0, 24);
    const future = allFuture.slice(0, 10);
    const total = allVisible.length + allFuture.length;
    searchPanel.replaceChildren(cloneTpl('tpl-search'));
    searchPanel.querySelector('.sp-title').textContent = total > visible.length + future.length
      // 命中太多只列前若干条：标题给真实总数，别把截断后的条数当总数
      ? `全书搜索 · ${total} 条命中 · 仅列前 ${visible.length + future.length} 条`
      : `全书搜索 · ${total} 条命中`;
    const rowsHost = searchPanel.querySelector('.sp-rows');
    if (visible.length || future.length) searchPanel.querySelector('.sp-empty').remove();
    visible.forEach(x => {
      const row = tplEl('tpl-sp-row');
      row.dataset.spId = x.id;
      row.dataset.spKind = x.kind;
      row.querySelector('.sp-kind').textContent = x.kind;
      row.querySelector('.sp-name').textContent = x.name;
      const descEl = row.querySelector('.sp-desc');
      descEl.textContent = (x.desc || '').slice(0, 90);
      const badge = textSafetyBadge(x.badgeItem);
      if (badge) descEl.append(badge);
      rowsHost.append(row);
    });
    future.forEach(x => {
      const row = tplEl('tpl-sp-locked');
      row.querySelector('.sp-kind').textContent = x.kind;
      row.querySelector('.sp-name').textContent = `第 ${x.first} 章后解锁`;
      rowsHost.append(row);
    });
    searchPanel.hidden = false;
    searchPanel.querySelectorAll('[data-sp-id]').forEach(el => {
      el.addEventListener('click', () => {
        const item = visible.find(x => x.id === el.dataset.spId && x.kind === el.dataset.spKind);
        searchResultClick(item);
      });
    });
  }
  if (searchInput && searchPanel) {
    searchInput.addEventListener('input', e => doSearch(e.target.value));
    searchInput.addEventListener('keydown', e => {
      if (e.key === 'Escape') { searchInput.value = ''; hideSearch(); searchInput.blur(); }
      if (e.key === 'Enter') {
        const first = searchPanel.querySelector('.sp-row:not(.sp-locked)');
        if (first) first.click();
      }
    });
    document.addEventListener('click', e => {
      if (!searchPanel.contains(e.target) && e.target !== searchInput) hideSearch();
    });
  }

  /* ================= 图例 ================= */
  /** 图例随进度重画：阵营集合与「无关系连线」的人数都会变 */
  function renderLegend() {
    const legend = document.getElementById('legend');
    legend.replaceChildren();
    const types = cloneTpl('tpl-legend-types');
    const iconHosts = types.querySelectorAll('.legend-icon');
    ['character', 'org', 'item', 'creature'].forEach((t, i) => {
      const ic = entityIcon(t);
      if (ic) iconHosts[i].append(ic);
    });
    legend.append(types);

    const relFrag = cloneTpl('tpl-legend-rel');
    const relHost = relFrag.querySelector('.rel-legend');
    Object.keys(REL_STYLE).forEach(k => {
      const st = REL_STYLE[k];
      const style = st.dash.length ? (st.dash[0] <= 2 ? 'dotted' : 'dashed') : 'solid';
      const item = tplEl('tpl-legend-rel-item');
      const i = item.querySelector('i');
      i.style.borderTopColor = st.color;
      i.style.borderTopStyle = style;
      item.querySelector('.legend-rel-name').textContent = REL_CN[k];
      relHost.append(item);
    });
    legend.append(relFrag);

    [...new Set(D.entities.map(e => e.group))].forEach(g => {
      const item = tplEl('tpl-legend-group');
      item.querySelector('i').style.background = GROUP_COLOR[g] || '#999';
      item.querySelector('.legend-group-name').textContent = g;
      legend.append(item);
    });
    if (isolatedCount) {
      const el = tplEl('tpl-legend-isolated');
      el.textContent = `另有 ${isolatedCount} 个角色无关系连线（见百科）`;
      legend.append(el);
    }
  }
  renderLegend();
  const legendToggle = document.getElementById('legendToggle');
  const legendEl = document.getElementById('legend');
  if (legendToggle && legendEl) {
    legendToggle.addEventListener('click', () => {
      const open = legendEl.classList.toggle('mobile-open');
      legendToggle.setAttribute('aria-expanded', String(open));
      legendToggle.textContent = open ? '收起图例' : '图例';
    });
  }
  // 图谱画布纸纹（九宫格云纹框）：复用已内联的通用纸底素材，缺图时保持纯纸面
  const graphPaper = document.querySelector('#stage .graph-paper');
  if (graphPaper) {
    const paperSrc = atlasAssetSrc('ui_paper_ornate');
    if (paperSrc) graphPaper.style.borderImageSource = `url("${paperSrc}")`;
  }

  /* ================= 侧栏反馈 QQ 群 ================= */
  const feedbackBtn = document.getElementById('railFeedback');
  const feedbackPop = document.getElementById('feedbackPop');
  if (feedbackBtn && feedbackPop) {
    const feedbackRail = feedbackPop.closest('.rail');
    const setFeedbackOpen = open => {
      feedbackPop.hidden = !open;
      feedbackBtn.setAttribute('aria-expanded', String(open));
      if (feedbackRail) feedbackRail.classList.toggle('fb-open', open);
    };
    feedbackBtn.addEventListener('click', () => setFeedbackOpen(feedbackPop.hidden));
    feedbackPop.querySelector('.fb-pop-close').addEventListener('click', () => {
      setFeedbackOpen(false);
      feedbackBtn.focus();
    });
    document.addEventListener('click', e => {
      if (feedbackPop.hidden) return;
      if (feedbackBtn.contains(e.target) || feedbackPop.contains(e.target)) return;
      setFeedbackOpen(false);
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !feedbackPop.hidden) {
        setFeedbackOpen(false);
        feedbackBtn.focus();
      }
    });
  }

  /* ================= 启动 ================= */
  if (location.search.includes('debug=1')) {
    const d = document.createElement('div');
    d.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:99;background:#fff;border:1px solid #ccc;padding:6px 10px;font:11px monospace;white-space:pre';
    document.body.appendChild(d);
    setInterval(() => {
      const r = canvas.parentElement.getBoundingClientRect();
      let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
      nodes.forEach(n => { minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x); minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y); });
      d.textContent = `W=${W|0} H=${H|0} dpr=${DPR} parent=${r.width|0}x${r.height|0}\nview k=${view.k.toFixed(3)} x=${view.x|0} y=${view.y|0}\nnodes ${nodes.length} bbox x[${minX|0},${maxX|0}] y[${minY|0},${maxY|0}]\ntranslated center=(${((minX+maxX)/2*view.k+view.x)|0},${((minY+maxY)/2*view.k+view.y)|0})\ndoc ${document.documentElement.scrollWidth}x${document.documentElement.scrollHeight} inner ${innerWidth}x${innerHeight}`;
    }, 400);
    // 只读调试桥，供浏览器验收脚本读取布局与相机（与 window.__atlasMap 对齐）
    window.__atlasGraph = {
      nodes: () => nodes.map(n => ({ id: n.id, x: n.x, y: n.y, r: n.r })),
      view: () => ({ ...view }),
      selectId: () => selectId,
      dims: () => nodes.map(n => ({ id: n.id, dimT: +n.dimT.toFixed(2), selT: +n.selT.toFixed(2) })),
      screenOf: id => {
        const n = nodeById.get(id);
        return n ? toScreen(n) : null;
      }
    };
  }

  window.addEventListener('resize', resize);
  resize();
  updateGraphTools();
  renderWiki();
  const bootQuery = new URLSearchParams(location.search);
  let bootZoomPending = Number(bootQuery.get('zoom'));
  if (!Number.isFinite(bootZoomPending) || bootZoomPending <= 0) bootZoomPending = 0;
  if (bootQuery.get('edit') === '1') mapEditMode = true;
  if (bootQuery.get('slice')) mapSlice = bootQuery.get('slice');
  setView(readViewParam()).then(prefetchAllSlices, prefetchAllSlices);
  requestAnimationFrame(loop);
  // 布局预热不在这里同步跑：loop 首次拿到实体后分帧执行，避免大图卡住首屏
