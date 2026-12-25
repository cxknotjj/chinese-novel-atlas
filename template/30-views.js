/* Novel Atlas viewer · 视图切换、总览与疑点
   职责：setView / 首页 / 疑点索引 */
  /* ================= 视图切换 ================= */
  const stage = document.getElementById('stage');
  const views = {
    home: document.getElementById('home'),
    graph: stage,
    wiki: document.getElementById('wiki'),
    geo: document.getElementById('geo'),
    map: document.getElementById('map'),
    power: document.getElementById('power'),
    rhythm: document.getElementById('rhythm'),
    realms: document.getElementById('realms'),
    foreshadow: document.getElementById('foreshadow'),
    anomalies: document.getElementById('anomalies')
  };
  const VIEW_LABEL = {
    home: '总览', graph: '图谱', wiki: '百科', geo: '地点志', map: '地图',
    power: '版图', rhythm: '节奏', realms: '境界', foreshadow: '伏笔', anomalies: '疑点'
  };
  const isView = v => typeof v === 'string' &&
    Object.prototype.hasOwnProperty.call(VIEW_LABEL, v);
  let curView = 'home';

  /** URL 是视图的真相来源：?view=graph。
      同时兼容 #graph / #view=graph 这类把状态塞进 hash 的地址（hash 视为手动指定，优先）。 */
  function readViewParam() {
    let v = new URLSearchParams(location.search).get('view');
    const h = String(location.hash || '').replace(/^#\/?/, '');
    if (/^view=/.test(h)) v = h.slice(5);
    else if (isView(h)) v = h;
    return isView(v) ? v : 'home';
  }

  /** 只改地址栏：不刷新、不新增历史，刷新与分享都停在当前视图 */
  function syncViewUrl(v) {
    try {
      const url = new URL(location.href);
      if (v === 'home') url.searchParams.delete('view');
      else url.searchParams.set('view', v);
      // 进度也写进地址：任意时刻复制链接，对方看到的都是同一章
      url.searchParams.set('cutoff', String(cutoff));
      // 把 hash 里遗留的 atlas 状态迁回查询串并清掉，地址栏只保留一份真相
      const frag = String(location.hash || '').replace(/^#\/?/, '');
      const legacyCut = frag.match(/^cutoff[-=](\d+)/);
      if (legacyCut) url.searchParams.set('cutoff', legacyCut[1]);
      if (isView(frag) || /^(?:view=|cutoff[-=])/.test(frag)) url.hash = '';
      history.replaceState(null, '', url.toString());
    } catch (e) { /* file:// 等环境不支持时静默忽略，不影响页面 */ }
  }

  const viewLoading = document.getElementById('viewLoading');
  const LOADING_PANEL_VIEWS = new Set(['graph', 'map', 'rhythm']);

  function viewLoadingInfo(v) {
    const stats = (D.meta && D.meta.stats) || {};
    const num = x => (x == null ? '—' : x);
    const map = {
      geo: [`${num(stats.places)} 个地点 · ${num(stats.organizations)} 个势力`, '地点档案'],
      wiki: [`${num(stats.entities)} 个条目`, '百科条目'],
      graph: [`${num(stats.entities)} 个实体`, '关系数据'],
      power: [`${num(stats.organizations)} 个势力`, '势力档案'],
      rhythm: [`${num(stats.chapters)} 章`, '章节节奏'],
      realms: [`${num(stats.realms)} 个境界`
        + (stats.pending_realms ? `（${stats.pending_realms} 待确认）` : ''), '境界数据'],
      foreshadow: [`${num(stats.foreshadows)} 条伏笔`, '伏笔档案'],
      map: [`${num(stats.places)} 个地点`, '地图数据'],
      anomalies: [`${num(stats.entities)} 个实体`, '疑点数据']
    };
    return map[v] || ['数据', '档案'];
  }

  function viewLoadingSkeleton(v) {
    if (LOADING_PANEL_VIEWS.has(v)) return '<div class="vl-panel"></div>';
    const rows = [46, 62, 35, 54, 41, 66, 38].map(w =>
      `<div class="vl-row"><span class="vl-dot"></span><span class="vl-bar" style="width:${w}%"></span></div>`
    ).join('');
    return `<div class="vl-tree">${rows}</div><div class="vl-detail">` +
      '<div class="vl-titlebar"></div>' +
      '<div class="vl-bar" style="width:100%"></div>' +
      '<div class="vl-bar" style="width:92%"></div>' +
      '<div class="vl-bar" style="width:97%"></div>' +
      '<div class="vl-bar" style="width:64%"></div>' +
      '<div class="vl-chips"><span class="vl-chip"></span><span class="vl-chip"></span>' +
      '<span class="vl-chip"></span><span class="vl-chip"></span></div>' +
      '<div class="vl-bar" style="width:36%"></div>' +
      '<div class="vl-bar" style="width:22%"></div></div>';
  }

  function showViewLoading(v) {
    if (!viewLoading) return;
    const info = viewLoadingInfo(v);
    viewLoading.querySelector('.vl-page-title').textContent = VIEW_LABEL[v] || '';
    viewLoading.querySelector('.vl-page-sub').textContent = info[0];
    viewLoading.querySelector('.vl-title').textContent = '正在加载…';
    viewLoading.querySelector('.vl-sub').textContent =
      `已缓存 ${maxChapter(FULL_D)} 章 · 正在拉取${info[1]}`;
    viewLoading.querySelector('.vl-body').innerHTML = viewLoadingSkeleton(v);
    viewLoading.hidden = false;
    viewLoading.setAttribute('aria-busy', 'true');
  }

  function hideViewLoading() {
    if (!viewLoading) return;
    viewLoading.hidden = true;
    viewLoading.setAttribute('aria-busy', 'false');
  }

  let viewLoadToken = 0;
  async function setView(v) {
    if (!isView(v)) v = 'home';
    // 换视图时收起详情抽屉：否则人物面板会跟着盖到总览/地图上
    if (v !== curView) closePanel();
    curView = v;
    if (mapFsOn && v !== 'map') exitMapFullscreen({ fromViewSwitch: true });
    syncViewUrl(v);
    const token = ++viewLoadToken;
    let loadedNow = false;
    if (window.ATLAS_LAZY) {
      const need = VIEW_DOMAINS[v] || [];
      // 切片已经在内存里（预取过）时只差 merge，不弹整页 loading，避免闪一下
      const waiting = need.some(k => !loadedDomains.has(k) &&
        !(window.ATLAS_SLICES && window.ATLAS_SLICES[k] !== undefined));
      if (waiting) showViewLoading(v);
      loadedNow = await loadSlicesForView(v);
      if (token !== viewLoadToken) return;   // 期间又切了视图：只让最后一次渲染生效
    }
    if (D.meta && D.meta.title) {
      document.title = `${D.meta.title} · ${VIEW_LABEL[v]} · 小说设定地图集`;
    }
    Object.keys(views).forEach(k => { views[k].hidden = k !== v; });
    document.querySelectorAll('.tab').forEach(t =>
      t.classList.toggle('on', t.dataset.view === v
        // 疑点是从总览里展开的子页，左栏没有独立卷目：用「总览」保留当前位置感
        || (v === 'anomalies' && t.dataset.view === 'home')));
    // 手机端卷目是一条横向滚动条：切视图后把当前项滚进可视区，避免“选了却看不见”。
    const activeTab = document.querySelector('.tab.on');
    if (activeTab && activeTab.scrollIntoView && window.matchMedia('(max-width: 900px)').matches) {
      try {
        activeTab.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' });
      } catch (e) { /* 老浏览器不支持参数，忽略 */ }
    }
    if (v === 'home') renderHome();
    if (v === 'graph') { resize(); if (loadedNow || !window.ATLAS_LAZY) fitView(); alpha = Math.max(alpha, 0.3); }
    if (v === 'wiki') renderWiki();
    if (v === 'geo') renderGeo();
    if (v === 'map') renderMap();
    if (v === 'power') renderPower();
    if (v === 'rhythm') renderRhythm();
    if (v === 'realms') renderRealms();
    if (v === 'foreshadow') renderForeshadow();
    if (v === 'anomalies') renderAnomalies();
    hideViewLoading();
  }
  document.querySelectorAll('.tab').forEach(t =>
    t.addEventListener('click', () => setView(t.dataset.view)));
  const railHome = document.querySelector('.rail-seal');
  if (railHome) railHome.addEventListener('click', e => {
    // 卷目印章回总览时保留当前阅读进度，不重新加载页面
    e.preventDefault();
    setView('home');
  });
  // 手动改 hash（或在地址被外部重写时）也能切视图：#graph / #view=map
  window.addEventListener('hashchange', () => {
    const v = readViewParam();
    if (v !== curView) setView(v);
  });

  /* ================= 总览 ================= */

  /* ---------- 证据覆盖率 ----------
     读者可见指标：多少条目真的带坐标，而不是只听「有证据」。
     口径：实体/地点看首现章；关系看首现章 + 证据坐标；伏笔看埋设章 + 埋设段落。
     全部按当前阅读进度统计，所以拖动进度条会一起变。 */
  const posInt = n => typeof n === 'number' && Number.isFinite(n) && n > 0;
  // 证据统一是 {coordinate, quote}；coordText/paraText 只认坐标写法。
  const coordOf = ev => typeof ev === 'string' ? ev.trim()
    : (ev && typeof ev.coordinate === 'string' ? ev.coordinate.trim() : '');
  const coordText = ev => /^ch\d+(?::p\d+)?$/i.test(coordOf(ev));
  const paraText = ev => /^ch\d+:p\d+$/i.test(coordOf(ev));

  function evidenceCoverage() {
    const rows = [
      { key: '实体', list: D.entities, ok: e => posInt(e.first_ch) },
      { key: '关系', list: D.relations,
        ok: r => posInt(r.first_ch) || (r.evidence || []).some(coordText),
        para: r => (r.evidence || []).some(paraText) },
      { key: '地点', list: D.places, ok: p => posInt(p.first_ch) },
      { key: '伏笔', list: D.foreshadows,
        ok: f => posInt(f.plant_ch) || coordText(f.plant_evidence),
        para: f => paraText(f.plant_evidence) }
    ].map(r => {
      const total = r.list.length;
      const coord = r.list.filter(r.ok).length;
      return { key: r.key, total, coord, para: r.para ? r.list.filter(r.para).length : null };
    });
    const total = rows.reduce((n, r) => n + r.total, 0);
    const coord = rows.reduce((n, r) => n + r.coord, 0);
    const paraTotal = rows.reduce((n, r) => n + (r.para === null ? 0 : r.total), 0);
    const para = rows.reduce((n, r) => n + (r.para === null ? 0 : r.para), 0);
    // 向下取整：还有缺口时不显示 100%，与证据卡片「缺 N 条已扣除」的文案一致
    return { rows, total, coord, para, paraTotal, pct: total ? Math.floor(coord * 100 / total) : 0 };
  }

  function evidenceCard(ev) {
    const paraRows = ev.rows.filter(r => r.para !== null);
    const note = ev.total
      ? (paraRows.length
        ? `段级坐标（chN:pM）：${paraRows.map(r => `${r.key} ${r.para}/${r.total}`).join(' · ')}。`
        : '坐标精确到章节。')
      : '当前进度还没有可统计的条目。';
    const gap = ev.total - ev.coord;
    const card = tplEl('tpl-evidence-card');
    if (gap) card.classList.add('warn');
    card.querySelector('.evidence-pct').textContent = ev.pct + '%';
    card.querySelector('.evidence-bar i').style.width = ev.pct + '%';
    const grid = card.querySelector('.evidence-grid');
    ev.rows.forEach(r => {
      const row = tplEl('tpl-evidence-row');
      row.querySelector('b').textContent = r.key;
      row.querySelector('.ev-values').textContent = ` ${r.coord} / ${r.total}`;
      grid.append(row);
    });
    card.querySelector('.evidence-note').textContent = (gap
      ? `${gap} 条缺章节坐标，已在覆盖率里扣除；其余都能回到原文。`
      : `全部 ${ev.total} 条记录都带章节坐标。`) + note;
    return card;
  }

  /* 卷首水墨拼贴：复用 atlas-kit 已内联的通用素材（不新增包体积），书无关。
     素材缺失时逐层跳过，页面仍有纸面底；层级由 CSS 的 .ha-* 定位负责。 */
  function renderHeroArt(host) {
    if (!host) return;
    host.replaceChildren();
    [
      ['ui_paper_ornate', 'ha-paper'],
      ['water_cloud_01', 'ha-cloud'],
      ['terrain_far_02', 'ha-far'],
      ['terrain_ridge_01', 'ha-near']
    ].forEach(([id, cls]) => {
      const src = atlasAssetSrc(id);
      if (!src) return;
      const img = document.createElement('img');
      img.className = 'ha-img ' + cls;
      img.src = src;
      img.alt = '';
      img.decoding = 'async';
      host.append(img);
    });
  }

  function renderHome() {
    const home = views.home;
    if (!home) return;
    // link 形态首屏只有核心字段：计数读构建期算好的 stats，不为显示数字加载全量。
    const st = window.ATLAS_LAZY ? ((FULL_D.meta && FULL_D.meta.stats) || {}) : null;
    const loaded = k => loadedDomains.has(k);
    const chars = st && !loaded('entities')
      ? new Array(st.characters || 0) : D.entities.filter(e => e.type === 'character');
    const anomalyN = (D.anomalies || []).length;
    const anomalyNote = (D._anomalyMeta && D._anomalyMeta.disabled_reason) || '';
    const mapLevel = (D._mapLevels && D._mapLevels.global) || 'M1';
    const meta = FULL_D.meta || {};
    const done = (meta.coverage && meta.coverage.chapters_done) || maxChapter(FULL_D);
    const total = meta.chapters || maxChapter(FULL_D);
    // 待确认条数：机器给了初稿但没人核过。它必须出现在入口上，
    // 否则「错误等用户指出」这条靠的就是用户根本看不到的数字。
    const pendingRealmCount = (D.realms || []).filter(r => r.verified === false).length;
    const entries = [
      ['graph', '人物图谱', `${st && !loaded('entities') ? st.characters : chars.length} 个角色`, '按关系网络看人，点击节点看档案'],
      ['wiki', '设定百科', `${st && !loaded('concepts') ? st.concepts : D.concepts.length} 条设定`, '人物、势力、地点、概念、境界速查'],
      ['geo', '地点志', `${st && !loaded('places') ? st.places : placeRealCount()} 个地点`, '按 L1–L4 地理类型展开，带首现章与证据'],
      ['map', `世界地图`, `${mapLevel} 证据等级`, '按阅读进度显示地点与路线，不剧透'],
      ['power', '势力版图', `${st && !loaded('entities') ? st.organizations : D.entities.filter(e => e.type === 'org').length} 个势力`, '据点、同盟、敌对与未归属缺口'],
      ['rhythm', '节奏曲线', `${st && !loaded('chapters') ? st.chapters : D.chapters.length} 章`, '钩子率、爽点间隔、张力与章末钩子'],
      ['realms', '境界轨迹',
        `${D.realms.length} 级` + ((D.families || []).length > 1 ? ` · ${D.families.length} 个体系` : '')
        + (pendingRealmCount ? ` · ${pendingRealmCount} 待确认` : ''),
        '每个角色的突破章与越级战斗'],
      ['foreshadow', '伏笔台账', `${st && !loaded('foreshadows') ? st.foreshadows : D.foreshadows.length} 条`, '埋设、回收、沉默时长与原文证据']
    ];
    home.replaceChildren(cloneTpl('tpl-home'));
    renderHeroArt(home.querySelector('.hero-art'));
    home.querySelector('.home-title').textContent = meta.title || '未命名';
    home.querySelector('.home-sub').textContent =
      String(meta.blurb || '').trim() || '把一本已完结的小说拆成可查询、可追溯的世界档案。';
    home.querySelector('.hm-author').textContent = meta.author || '';
    home.querySelector('.hm-genre').textContent =
      [meta.genre, meta.platform].filter(Boolean).join(' · ');
    home.querySelector('.hm-status').textContent = String(meta.status || '完结');
    const analyzedChars = Number(meta.chars) || 0;
    const fullChars = Number(meta.chars_full) || analyzedChars;
    home.querySelector('.hm-size').textContent = done < total
      ? (fullChars > analyzedChars
        ? `已分析 ${formatChars(analyzedChars)} / 全书 ${formatChars(fullChars)}`
        : `已分析 ${formatChars(analyzedChars)}`)
      : formatChars(fullChars);
    home.querySelector('.hm-done').textContent = String(done);
    home.querySelector('.hm-total').textContent = String(total);

    const banner = home.querySelector('.analysis-banner');
    if (anomalyNote) banner.querySelector('.analysis-banner-text').textContent = anomalyNote;
    else banner.remove();

    home.querySelector('.home-now-ch').textContent = `第 ${cutoff} 章`;
    home.querySelector('.home-now-note').textContent = cutoff < maxChapter(FULL_D)
      ? '后续内容已锁定，拖动上方进度条继续'
      : done < total ? `档案覆盖到第 ${done} 章；后续尚未分析` : '全书已解锁，可随意回看章节';

    const anomalyCard = home.querySelector('.home-anomaly-card');
    if (anomalyN) anomalyCard.classList.add('alarm');
    anomalyCard.querySelector('.home-anomaly-n').textContent = `${anomalyN} 条`;
    home.querySelector('.home-fs-paid').textContent =
      `${st && !loaded('foreshadows') ? st.paid : D.foreshadows.filter(f => f.payoff_ch).length} 条已回收`;
    home.querySelector('.home-fs-open').textContent =
      `${st && !loaded('foreshadows') ? st.open : D.foreshadows.filter(f => !f.payoff_ch).length} 条在当前进度仍未回收`;
    home.querySelector('.home-map-level').textContent = mapLevel;
    home.querySelector('.home-map-reason').textContent =
      D._mapLevels ? D._mapLevels.reason : '按地图证据自动分级';

    home.querySelector('.home-evidence').append(evidenceCard(st && !(loaded('entities') && loaded('relations') && loaded('places') && loaded('foreshadows')) ? st.evidence : evidenceCoverage()));

    const entryHost = home.querySelector('.home-entries');
    entries.forEach(([v, title, count, desc]) => {
      const card = tplEl('tpl-home-entry');
      card.dataset.homeView = v;
      // 图标来自模板内的雪碧图，按视图 id 取引用；模板不写死任何书名/势力名。
      const use = card.querySelector('.he-ic use');
      if (use) use.setAttribute('href', '#i-' + v);
      card.querySelector('.hc-k').textContent = count;
      card.querySelector('.hc-v').textContent = title;
      card.querySelector('.hc-n').textContent = desc;
      entryHost.append(card);
    });
    // 入口数量由数组决定，新增/删减视图时不用再改文案
    const entriesNote = home.querySelector('.home-entries-note');
    if (entriesNote) entriesNote.textContent = `${entries.length} 个视图，共用同一份世界档案`;

    home.querySelector('.home-note-cut').textContent = String(cutoff);
    home.querySelectorAll('[data-home-view]').forEach(el => {
      el.addEventListener('click', () => setView(el.dataset.homeView));
    });
  }

  /* ================= 疑点索引 ================= */
  let anomalyFilter = 'all';
  const anomalyStateKey = id => 'novel-atlas.anomaly.' + id;
  function anomalyState(id) {
    try { return localStorage.getItem(anomalyStateKey(id)) || ''; } catch (e) { return ''; }
  }
  function setAnomalyState(id, state) {
    try { localStorage.setItem(anomalyStateKey(id), state); } catch (e) {}
    renderAnomalies();
  }
  function renderAnomalies() {
    const wrap = views.anomalies;
    if (!wrap) return;
    const all = D.anomalies || [];
    const sev = { high: 0, warning: 0, info: 0 };
    all.forEach(a => { sev[a.severity] = (sev[a.severity] || 0) + 1; });
    const filtered = anomalyFilter === 'warning'
      ? all.filter(a => a.severity !== 'info')
      : anomalyFilter === 'foreshadow'
        ? all.filter(a => a.kind === 'foreshadow_unresolved')
        : anomalyFilter === 'other'
          ? all.filter(a => a.kind !== 'foreshadow_unresolved' && a.kind !== 'entity_after_last')
          : all;
    const note = (D._anomalyMeta && D._anomalyMeta.disabled_reason) || '';
    wrap.replaceChildren(cloneTpl('tpl-anomalies'));
    wrap.querySelector('h2 .n').textContent = `${all.length} 条 · 第 1–${cutoff} 章范围内`;
    const banner = wrap.querySelector('.analysis-banner');
    if (note) banner.querySelector('.analysis-banner-text').textContent = note;
    else banner.remove();
    wrap.querySelector('.anomaly-sev-high').textContent = String(sev.high || 0);
    wrap.querySelector('.anomaly-sev-warning').textContent = String(sev.warning || 0);
    wrap.querySelector('.anomaly-sev-info').textContent = String(sev.info || 0);

    const toolbar = wrap.querySelector('.power-toolbar');
    [['all', '全部'], ['warning', '高优先/待复核'], ['foreshadow', '伏笔未回收'], ['other', '其他线索']]
      .forEach(([k, n]) => {
        const b = tplEl('tpl-anomaly-filter');
        b.textContent = n;
        b.dataset.anomalyFilter = k;
        if (anomalyFilter === k) b.classList.add('on');
        toolbar.append(b);
      });

    const list = wrap.querySelector('.anomaly-list');
    if (!filtered.length) {
      list.append(cloneTpl('tpl-anomaly-empty'));
    } else {
      filtered.forEach(a => {
        const state = anomalyState(a.id);
        const sevCn = { high: '高优先', warning: '待复核', info: '线索' }[a.severity] || a.severity;
        const range = (() => {
          const r = a.chapter_range || [];
          if (!r.length) return '';
          return r[0] === r[r.length - 1] ? String(r[0]) : `${r[0]}–${r[r.length - 1]}`;
        })();
        const card = tplEl('tpl-anomaly-card');
        if (state === 'verified') card.classList.add('verified');
        const sevEl = card.querySelector('.anomaly-sev');
        sevEl.classList.add(a.severity);
        sevEl.textContent = sevCn;
        card.querySelector('.anomaly-kind').textContent = a.kind_cn || a.kind;
        card.querySelector('.anomaly-conf').textContent = `置信 ${a.confidence || '—'}`;
        const rangeEl = card.querySelector('.anomaly-range');
        if (range) rangeEl.textContent = `第 ${range} 章`;
        else rangeEl.remove();
        const stateEl = card.querySelector('.anomaly-state');
        if (state === 'verified') stateEl.textContent = '已核实';
        else if (state === 'rejected') stateEl.textContent = '已标误报';
        else stateEl.remove();
        card.querySelector('.ac-title').textContent = a.title || '';
        card.querySelector('.ac-meta').textContent = a.detail || '';
        const evHost = card.querySelector('.ac-ev');
        if ((a.evidence || []).length) {
          a.evidence.forEach(e => {
            const row = tplEl('tpl-anomaly-ev');
            const btn = row.querySelector('button');
            btn.textContent = e.coordinate || '';
            btn.dataset.anomalyCh = String(e.coordinate || '').replace(/^ch/i, '').split(':')[0];
            row.querySelector('.anomaly-ev-quote').textContent = e.quote || '';
            evHost.append(row);
          });
        } else evHost.textContent = '暂无坐标证据';
        card.querySelector('.ac-note').textContent = a.reader_note || '';
        card.querySelector('[data-anomaly-verify]').dataset.anomalyVerify = a.id;
        card.querySelector('[data-anomaly-reject]').dataset.anomalyReject = a.id;
        list.append(card);
      });
    }
    wrap.querySelectorAll('[data-anomaly-filter]').forEach(b => b.addEventListener('click', () => {
      anomalyFilter = b.dataset.anomalyFilter;
      renderAnomalies();
    }));
    wrap.querySelectorAll('[data-anomaly-verify]').forEach(b => b.addEventListener('click', () => setAnomalyState(b.dataset.anomalyVerify, 'verified')));
    wrap.querySelectorAll('[data-anomaly-reject]').forEach(b => b.addEventListener('click', () => setAnomalyState(b.dataset.anomalyReject, 'rejected')));
    wrap.querySelectorAll('[data-anomaly-ch]').forEach(b => b.addEventListener('click', () => {
      const n = Number(b.dataset.anomalyCh);
      const c = CHAPTERS.find(x => x.ch === n);
      if (c) showChapter(c);
    }));
  }

