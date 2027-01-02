/* Novel Atlas viewer · 版图、节奏、境界与伏笔
   职责：势力版图 / 章节节奏 / 境界表 / 伏笔 */
  const HOOK_ACTIVE_TYPES = ['悬念', '反转', '冲突', '爽点', '危机'];
  // 章末钩子唯一判定：与 novel_atlas/hook_rules.py 的 is_hook 同口径。
  function isHook(c) {
    return !!(c && String(c.hook || '').trim() && HOOK_ACTIVE_TYPES.includes(c.hook_type));
  }
  /* ================= 势力版图 ================= */
  let powerOnlyOwned = false;
  let powerPage = 0;

  function powerRowsData() {
    const tops = orgEntities.filter(o => {
      const parent = o.parent ? byId.get(o.parent) : null;
      return !parent || parent.type !== 'org';
    });
    return tops.map(o => {
      const subs = orgEntities.filter(x => x.id !== o.id && orgRootOf(x).id === o.id);
      const places = PLACES.filter(p => placeOwnerInfo(p).roots.some(r => r.id === o.id));
      const conflict = new Set(), alliance = new Set();
      D.relations.forEach(r => {
        if (r.type !== 'conflict' && r.type !== 'alliance') return;
        const so = orgRootOf(byId.get(r.s)), to = orgRootOf(byId.get(r.t));
        if (!so || !to || so.id === to.id) return;
        if (so.id === o.id) (r.type === 'conflict' ? conflict : alliance).add(to.name);
        if (to.id === o.id) (r.type === 'conflict' ? conflict : alliance).add(so.name);
      });
      const firsts = [o.first_ch, ...places.map(p => p.first_ch)].filter(x => typeof x === 'number');
      const first = firsts.length ? Math.min(...firsts) : null;
      return { org: o, subs, places, conflict: [...conflict], alliance: [...alliance], first };
    }).sort((a, b) => b.places.length - a.places.length ||
      (a.first || 9999) - (b.first || 9999) || a.org.name.localeCompare(b.org.name, 'zh'));
  }

  function renderPower() {
    const scrollTop = views.power.scrollTop;
    const rows = powerRowsData();
    const topCount = rows.length;
    const withPlaces = rows.filter(r => r.places.length).length;
    const disputed = PLACES.filter(p => placeOwnerInfo(p).disputed);
    const special = PLACES.filter(p => !placeOwnerInfo(p).roots.length && placeOwnerInfo(p).special);
    const unassigned = PLACES.filter(p => !placeOwnerInfo(p).roots.length && !placeOwnerInfo(p).special);
    const relEdges = D.relations.filter(r => {
      const so = orgRootOf(byId.get(r.s)), to = orgRootOf(byId.get(r.t));
      return so && to && so.id !== to.id && (r.type === 'conflict' || r.type === 'alliance');
    });
    const relPairs = [];
    const seenRel = new Set();
    relEdges.forEach(r => {
      const so = orgRootOf(byId.get(r.s)), to = orgRootOf(byId.get(r.t));
      const key = [r.type, ...[so.id, to.id].sort()].join('|');
      if (seenRel.has(key)) return;
      seenRel.add(key);
      relPairs.push({ type: r.type, a: so.name, b: to.name });
    });
    const visibleRows = powerOnlyOwned ? rows.filter(r => r.places.length) : rows;
    const powerSize = pageSizeOf('powerpage');
    const powerPages = Math.max(1, Math.ceil(visibleRows.length / powerSize));
    powerPage = Math.min(powerPage, powerPages - 1);
    const pageRows = visibleRows.slice(powerPage * powerSize, (powerPage + 1) * powerSize);
    const maxPlaces = Math.max(1, ...rows.map(r => r.places.length));

    const placeChip = p => {
      const info = placeOwnerInfo(p);
      const direct = info.direct && info.roots[0] && info.direct.id !== info.roots[0].id
        ? ` · ${info.direct.name}辖` : '';
      const b = tplEl('tpl-power-place');
      b.dataset.powerPlace = p.id;
      b.title = p.desc || '';
      b.querySelector('.power-place-name').textContent = p.name;
      b.querySelector('small').textContent =
        `第${p.first_ch || '—'}章${direct}${info.disputed ? ' · 交界' : ''}`;
      return b;
    };
    const gapNode = text => {
      const el = tplEl('tpl-power-gap');
      el.textContent = text;
      return el;
    };

    views.power.replaceChildren(cloneTpl('tpl-power-page'));
    const metricDefs = [
      [topCount, '顶层势力'],
      [withPlaces, '有据点记录'],
      [placeRealCount(), '地点总数'],
      [unassigned.length, '未归属地点', unassigned.length ? 'var(--danger)' : 'var(--ink)'],
      [disputed.length + special.length, '交界/共管'],
      [relPairs.length, '势力关系边']
    ];
    const metrics = views.power.querySelector('.power-metrics');
    metricDefs.forEach(([v, k, color]) => {
      const m = tplEl('tpl-power-metric');
      m.querySelector('.v').textContent = String(v);
      if (color) m.querySelector('.v').style.color = color;
      m.querySelector('.k').textContent = k;
      metrics.append(m);
    });

    const scopeBtns = views.power.querySelectorAll('[data-power-scope]');
    scopeBtns[0].textContent = `全部 ${topCount}`;
    scopeBtns[1].textContent = `仅有据点 ${withPlaces}`;
    scopeBtns[powerOnlyOwned ? 1 : 0].classList.add('on');

    const tbody = views.power.querySelector('tbody');
    pageRows.forEach(r => {
      const tr = tplEl('tpl-power-row');
      const orgBtn = tr.querySelector('.power-org');
      orgBtn.dataset.powerOrg = r.org.id;
      orgBtn.textContent = r.org.name;
      const ic = entityIcon(r.org.type, 'entity-icon-sm');
      if (ic) orgBtn.prepend(ic);
      const subEl = tr.querySelector('.power-sub');
      if (r.subs.length) {
        subEl.textContent = `下辖：${r.subs.slice(0, 4).map(x => x.name).join('、')}${r.subs.length > 4 ? '…' : ''}`;
      } else subEl.remove();
      const meter = tr.querySelector('.power-meter');
      if (meter) {
        const pmv = meter.querySelector('.pm-v');
        pmv.textContent = `据点 ${r.places.length}` + (r.subs.length ? ` · 下辖 ${r.subs.length}` : '');
        meter.title = `据点 ${r.places.length} 处` + (r.subs.length ? ` · 下辖 ${r.subs.length} 个` : '');
        meter.querySelector('.pm-track i').style.width =
          `${r.places.length ? Math.max(r.places.length / maxPlaces * 100, 5) : 0}%`;
      }
      // 据点清单默认折叠：只露「＋ 据点 N 处」，点开再列地名与首现章
      const placesCell = tr.querySelector('.power-places-cell');
      if (r.places.length) {
        tr.querySelector('.power-places-sum').textContent = `据点 ${r.places.length} 处`;
        const placesHost = tr.querySelector('.power-places');
        r.places.slice().sort(byFirstCh).forEach(pl => placesHost.append(placeChip(pl)));
      } else {
        tr.querySelector('.power-places-fold').remove();
        placesCell.append(gapNode('未记录据点（数据缺口）'));
      }
      tr.querySelector('.power-first').textContent = r.first ? '第 ' + r.first + ' 章' : '—';
      const status = tr.querySelector('.power-status');
      status.title = r.org.desc || '';
      status.textContent = (r.org.desc || '无档案').slice(0, 88);
      const relHost = tr.querySelector('.power-rel');
      if (r.conflict.length) {
        relHost.append(tplEl('tpl-power-enemy'), document.createTextNode(`：${r.conflict.join('、')}`));
      }
      if (r.conflict.length && r.alliance.length) relHost.append(document.createElement('br'));
      if (r.alliance.length) {
        relHost.append(tplEl('tpl-power-ally'), document.createTextNode(`：${r.alliance.join('、')}`));
      }
      if (!r.conflict.length && !r.alliance.length) {
        relHost.append(gapNode('未见同盟/敌对边'));
      }
      tbody.append(tr);
    });

    const pager = pagerEl(visibleRows.length, powerPage, powerSize, 'powerpage', () => {
      powerPage = 0;
      renderPower();
    });
    if (pager) views.power.querySelector('.power-pager').append(pager);

    const extras = views.power.querySelectorAll('.power-extra-card');
    const extraCount = (host, n) => {
      const el = host.querySelector('.pe-n');
      if (el) el.textContent = `（${n}）`;
    };
    extraCount(extras[0], disputed.length + special.length);
    extraCount(extras[1], unassigned.length);
    extraCount(extras[2], relPairs.length);
    const disputeHost = extras[0].querySelector('.chips');
    if (disputed.length + special.length) {
      [...disputed, ...special].forEach(pl => disputeHost.append(placeChip(pl)));
    } else disputeHost.append(gapNode('无'));
    const unassignedHost = extras[1].querySelector('.chips');
    if (unassigned.length) unassigned.slice().sort(byFirstCh).forEach(pl => unassignedHost.append(placeChip(pl)));
    else unassignedHost.append(gapNode('无'));
    const relHost = extras[2].querySelector('.chips');
    if (relPairs.length) {
      relPairs.forEach(x => {
        const badge = tplEl('tpl-power-rel-badge');
        const isConflict = x.type === 'conflict';
        badge.style.borderColor = isConflict ? '#EBC9C4' : '#CFE0D2';
        badge.style.color = isConflict ? 'var(--danger)' : 'var(--ok)';
        badge.textContent = `${isConflict ? '敌对' : '同盟'} · ${x.a} ↔ ${x.b}`;
        relHost.append(badge);
      });
    } else relHost.append(gapNode('无'));

    views.power.querySelectorAll('[data-power-scope]').forEach(b => b.addEventListener('click', () => {
      powerOnlyOwned = b.dataset.powerScope === 'owned';
      powerPage = 0;
      renderPower();
    }));
    views.power.querySelectorAll('[data-powerpage]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled) return;
      powerPage = +b.dataset.powerpage;
      renderPower();
      const wrap = views.power.querySelector('.power-wrap');
      if (wrap) wrap.scrollIntoView({ block: 'start' });
    }));
    views.power.querySelectorAll('[data-power-org]').forEach(b => b.addEventListener('click', () => select(b.dataset.powerOrg)));
    views.power.querySelectorAll('[data-power-place]').forEach(b => b.addEventListener('click', () => openPlace(b.dataset.powerPlace)));
    views.power.scrollTop = scrollTop;
  }


  /* 节奏曲线几何：横向按章数拉宽（每章 7/6px）放进横向滚动容器，点与曲线一一对应 */
  function rhythmGeometry() {
    const compact = window.matchMedia('(max-width: 900px)').matches;
    const n = CHAPTERS.length;
    let lo = n ? CHAPTERS[0].ch : 1, hi = lo;
    for (let i = 1; i < n; i++) {
      if (CHAPTERS[i].ch < lo) lo = CHAPTERS[i].ch;
      if (CHAPTERS[i].ch > hi) hi = CHAPTERS[i].ch;
    }
    const minC = lo;
    const maxC = Math.max(CURRENT_CH || 0, hi, minC);
    const PAD = compact ? 22 : 34;
    const TOP = compact ? 14 : 18;
    const BOT = compact ? 44 : 64;
    const H = compact ? 196 : 260;
    const perCh = compact ? 6 : 7;
    const W = Math.max((maxC - minC) * perCh + PAD * 2, compact ? 330 : 1180);
    const X = c => PAD + ((c - minC) / Math.max(maxC - minC, 1)) * (W - PAD * 2);
    const Y = t => (H - BOT) - t * (H - BOT - TOP);
    return { compact, W, H, PAD, TOP, BOT, perCh, FS: 12, minC, maxC, X, Y };
  }

  /* 章号升序：曲线、散点与悬停查询共用同一顺序 */
  function orderedChapters() {
    return CHAPTERS.slice().sort((a, b) => a.ch - b.ch);
  }

  /* X 轴章号刻度：按总跨度取整百/整五十档，宽度大时也不至于只有首中尾三个标 */
  const RHYTHM_TICK_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000];
  function rhythmXTicks(minC, maxC) {
    const span = Math.max(maxC - minC, 1);
    const step = RHYTHM_TICK_STEPS.find(s => span / s <= 10) || 5000;
    const ticks = [minC];
    for (let c = Math.ceil((minC + 1) / step) * step; c < maxC; c += step) ticks.push(c);
    if (maxC > minC) ticks.push(maxC);
    return ticks;
  }

  /* 张力折线平滑：保单调三次插值（PCHIP），仍严格穿过每个章点、不超出相邻点的上下限 */
  function rhythmSmoothPath(xs, ys) {
    const n = xs.length;
    if (!n) return '';
    if (n === 1) return `M${xs[0].toFixed(1)} ${ys[0].toFixed(1)}`;
    const h = [], d = [];
    for (let i = 0; i < n - 1; i++) {
      h[i] = xs[i + 1] - xs[i];
      d[i] = h[i] > 0 ? (ys[i + 1] - ys[i]) / h[i] : 0;
    }
    const m = new Array(n);
    for (let i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] <= 0) { m[i] = 0; continue; }
      const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1];
      m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
    }
    const edge = (h0, h1, d0, d1) => {
      let v = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1);
      if (v * d0 <= 0) return 0;
      if (d0 * d1 <= 0 && Math.abs(v) > 3 * Math.abs(d0)) return 3 * d0;
      return v;
    };
    m[0] = n > 2 ? edge(h[0], h[1], d[0], d[1]) : d[0];
    m[n - 1] = n > 2 ? edge(h[n - 2], h[n - 3], d[n - 2], d[n - 3]) : d[n - 2];
    let path = `M${xs[0].toFixed(1)} ${ys[0].toFixed(1)}`;
    for (let i = 0; i < n - 1; i++) {
      const dx = h[i] / 3;
      const c1x = xs[i] + dx, c1y = ys[i] + m[i] * dx;
      const c2x = xs[i + 1] - dx, c2y = ys[i + 1] - m[i + 1] * dx;
      path += `C${c1x.toFixed(1)} ${c1y.toFixed(1)} ${c2x.toFixed(1)} ${c2y.toFixed(1)} ${xs[i + 1].toFixed(1)} ${ys[i + 1].toFixed(1)}`;
    }
    return path;
  }

  function svgLine() {
    if (!CHAPTERS.length) return '';
    const { W, H, PAD, FS, compact, minC, maxC, X, Y } = rhythmGeometry();
    const pts = orderedChapters();
    const rawXs = pts.map(c => X(c.ch));
    const rawYs = pts.map(c => Y(c.tension || 0));
    const rawPath = rhythmSmoothPath(rawXs, rawYs);
    const rawArea = rawPath +
      `L${rawXs[rawXs.length - 1].toFixed(1)} ${Y(0)} L${rawXs[0].toFixed(1)} ${Y(0)} Z`;
    const xTicks = rhythmXTicks(minC, maxC);

    // 逐章情绪：只给非「平」章画散点——「平」占全书近半，画了只是铺一层灰噪点。
    // 散点落在逐章张力折线（rh-raw）的顶点上，不再和曲线对不上；「爽」用菱形，其余用圆点。
    const dotR = compact ? 2.0 : 2.4;
    const dotByEmo = {}, bandByEmo = {};
    let shuangPath = '';
    const bandY = Y(0) + 4, bandH = 4;
    const step = (W - PAD * 2) / Math.max(maxC - minC, 1);
    const pushBand = (emo, c0, c1) => {
      const x0 = X(c0) - step / 2;
      const w = Math.max(X(c1) - X(c0) + step, 0.8);
      bandByEmo[emo] = (bandByEmo[emo] || '') +
        `M${x0.toFixed(1)} ${bandY}h${w.toFixed(1)}v${bandH}h${(-w).toFixed(1)}z`;
    };
    let segEmo = null, segFrom = 0, segTo = 0;
    const flushSeg = () => { if (segEmo !== null) pushBand(segEmo, segFrom, segTo); };
    pts.forEach(c => {
      const emo = EMOTION_COLOR[c.emotion] ? c.emotion : '平';
      const x = X(c.ch), y = Y(c.tension || 0);
      if (emo === '爽') {
        const sz = compact ? 3.2 : 3.6;
        shuangPath += `M${x.toFixed(1)} ${(y - sz).toFixed(1)}l${sz} ${sz}-${sz} ${sz}-${sz}-${sz}z`;
      } else if (emo !== '平') {
        dotByEmo[emo] = (dotByEmo[emo] || '') +
          `M${(x - dotR).toFixed(1)} ${y.toFixed(1)}a${dotR} ${dotR} 0 1 0 ${dotR * 2} 0a${dotR} ${dotR} 0 1 0 ${-dotR * 2} 0`;
      }
      // 底部情绪带：数组相邻且章号连续的同情绪合并成一段
      if (segEmo !== null && emo === segEmo && c.ch === segTo + 1) { segTo = c.ch; return; }
      flushSeg();
      segEmo = emo; segFrom = c.ch; segTo = c.ch;
    });
    flushSeg();
    const hookPath = compact ? '' : pts.filter(isHook).map(c =>
      `M${X(c.ch).toFixed(1)} ${(Y(0) + 11).toFixed(1)}V${(Y(0) + 17).toFixed(1)}`).join('');
    const dotEls = Object.keys(EMOTION_COLOR).map(emo => dotByEmo[emo]
      ? `<path class="rh-dot" d="${dotByEmo[emo]}" fill="${EMOTION_COLOR[emo]}" fill-opacity="0.9"/>` : '').join('');
    const bandEls = Object.keys(EMOTION_COLOR).map(emo => bandByEmo[emo]
      ? `<path class="rh-band" d="${bandByEmo[emo]}" fill="${EMOTION_COLOR[emo]}" fill-opacity="${emo === '平' ? '0.35' : '0.78'}"/>` : '').join('');

    return `<svg class="rhythm-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="width:${W}px;height:${H}px;display:block;font-family:var(--sans)">
      <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--crimson)" stop-opacity="0.13"/>
        <stop offset="55%" stop-color="var(--crimson)" stop-opacity="0.04"/>
        <stop offset="100%" stop-color="var(--crimson)" stop-opacity="0"/>
      </linearGradient></defs>
      ${[0.25, 0.5, 0.75, 1].map(t =>
        `<line x1="${PAD}" y1="${Y(t)}" x2="${W - PAD}" y2="${Y(t)}" stroke="var(--line-2)" stroke-width="1" stroke-dasharray="2 7"/>`).join('')}
      ${xTicks.map(c => {
        const x = X(c).toFixed(1);
        return `<line x1="${x}" y1="${Y(1)}" x2="${x}" y2="${Y(0)}" stroke="var(--line-2)" stroke-width="1" stroke-dasharray="2 7" opacity="0.55"/>`;
      }).join('')}
      <line x1="${PAD}" y1="${Y(0)}" x2="${W - PAD}" y2="${Y(0)}" stroke="var(--line)" stroke-width="1"/>
      <path d="${rawArea}" fill="url(#g1)"/>
      ${bandEls}
      <path class="rh-raw" d="${rawPath}" fill="none" stroke="var(--ink-2)" stroke-width="1.4"
        stroke-linejoin="round" stroke-linecap="round" opacity="0.85"/>
      ${dotEls}
      <path class="rh-hooks" d="${hookPath}" fill="none" stroke="var(--ink-3)" stroke-width="1" opacity="0.42"/>
      <path class="rh-shuang" d="${shuangPath}" fill="${EMOTION_COLOR['爽']}" fill-opacity="0.92"/>
      ${xTicks.map((c, i) => `<text x="${X(c).toFixed(1)}" y="${H - 9}" font-size="${FS}" fill="var(--ink-3)" text-anchor="${i === 0 ? 'start' : i === xTicks.length - 1 ? 'end' : 'middle'}">第 ${c} 章</text>`).join('')}
      <g class="rh-cross" style="display:none">
        <line class="rh-cross-v" x1="0" y1="0" x2="0" y2="0"/>
        <line class="rh-cross-h" x1="0" y1="0" x2="0" y2="0"/>
        <circle class="rh-cross-dot" cx="0" cy="0" r="3.4"/>
      </g>
    </svg>`;
  }

  /* 张力曲线悬停：十字线 + 最近一章的浮层提示（单条逐章折线上的点，只报该章张力） */
  function bindRhythmChart(wrap) {
    const svg = wrap.querySelector('svg.rhythm-svg');
    if (!svg || !CHAPTERS.length) return;
    const geo = rhythmGeometry();
    const pts = orderedChapters();
    const cross = svg.querySelector('.rh-cross');
    const vLine = svg.querySelector('.rh-cross-v');
    const hLine = svg.querySelector('.rh-cross-h');
    const dot = svg.querySelector('.rh-cross-dot');
    let tip = wrap.querySelector('.rh-tip');
    if (!tip) {
      tip = document.createElement('div');
      tip.className = 'rh-tip';
      tip.hidden = true;
      wrap.append(tip);
    }
    const hide = () => {
      cross.style.display = 'none';
      tip.hidden = true;
    };
    const move = e => {
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      const sx = (e.clientX - rect.left) / rect.width * geo.W;
      const frac = (sx - geo.PAD) / (geo.W - geo.PAD * 2);
      if (frac < -0.015 || frac > 1.015) { hide(); return; }
      const chAt = geo.minC + Math.max(0, Math.min(1, frac)) * (geo.maxC - geo.minC);
      // 章号可能不连续（抽样/缺号），二分找章号最近的章节
      let lo = 0, hi = pts.length - 1;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (pts[mid].ch < chAt) lo = mid + 1; else hi = mid;
      }
      if (lo > 0 && Math.abs(pts[lo - 1].ch - chAt) <= Math.abs(pts[lo].ch - chAt)) lo -= 1;
      const c = pts[lo];
      const cx = geo.X(c.ch), cy = geo.Y(c.tension || 0);
      vLine.setAttribute('x1', cx); vLine.setAttribute('x2', cx);
      vLine.setAttribute('y1', geo.Y(1)); vLine.setAttribute('y2', geo.Y(0));
      hLine.setAttribute('x1', geo.PAD); hLine.setAttribute('x2', geo.W - geo.PAD);
      hLine.setAttribute('y1', cy); hLine.setAttribute('y2', cy);
      dot.setAttribute('cx', cx); dot.setAttribute('cy', cy);
      cross.style.display = '';
      const title = document.createElement('b');
      title.textContent = `第 ${c.ch} 章${c.title ? ' · ' + c.title : ''}`;
      const meta = document.createElement('span');
      meta.textContent = `张力 ${c.tension} · ${c.emotion || '—'}${isHook(c) ? ' · 有钩子' : ' · 无钩子'}`;
      tip.replaceChildren(title, meta);
      tip.hidden = false;
      const wr = wrap.getBoundingClientRect();
      let left = e.clientX - wr.left + 12;
      if (left + tip.offsetWidth > wr.width - 6) {
        left = Math.max(6, e.clientX - wr.left - tip.offsetWidth - 12);
      }
      tip.style.left = left + 'px';
      tip.style.top = Math.max(6, e.clientY - wr.top - 46) + 'px';
    };
    svg.addEventListener('pointermove', move);
    svg.addEventListener('pointerleave', hide);
    return hide;
  }

  /* 张力曲线图例：情绪色点 + 逐章张力 / 逐章情绪带 / 钩子章（与图同一套符号） */
  function rhythmLegend() {
    const box = document.createElement('div');
    box.className = 'rhythm-legend';
    Object.keys(EMOTION_COLOR).forEach(name => {
      const item = document.createElement('span');
      const dot = document.createElement('i');
      if (name === '爽') dot.className = 'rl-shuang';
      dot.style.background = EMOTION_COLOR[name];
      item.append(dot, document.createTextNode(name));
      box.append(item);
    });
    const legendItems = [['rl-raw', '逐章张力'], ['rl-band', '逐章情绪带']];
    if (!rhythmGeometry().compact) legendItems.push(['rl-hook', '钩子章']);
    legendItems.forEach(([cls, text]) => {
      const item = document.createElement('span');
      item.className = 'rl-item';
      const mark = document.createElement('i');
      mark.className = cls;
      if (cls === 'rl-band') {
        mark.style.background = `linear-gradient(90deg, ${EMOTION_COLOR['压抑']}, ${EMOTION_COLOR['紧张']}, ${EMOTION_COLOR['爽']}, ${EMOTION_COLOR['平']})`;
      }
      item.append(mark, document.createTextNode(text));
      box.append(item);
    });
    return box;
  }

  /* ================= 节奏 ================= */
  let chPage = 0;
  let rhythmScrollX = 0; // 横向滚动位置：翻页/排序重建曲线时保留
  // 排序只在本次浏览内保持：翻页、开关详情不丢；刷新回到默认章号序，不写 localStorage。
  let chSort = 'ch';

  // 纯排序，不碰 DOM：章号唯一；张力同值时退回章号，保证顺序稳定。新增排序方式只改这里。
  function sortChapters(list, mode) {
    return list.slice().sort((a, b) => {
      if (mode === 'tension') {
        return (b.tension - a.tension) || (a.ch - b.ch);
      }
      return a.ch - b.ch;
    });
  }

  function renderRhythm() {
    const hookRate = CHAPTERS.length ? CHAPTERS.filter(isHook).length / CHAPTERS.length : 0;
    const avgWords = CHAPTERS.length
      ? Math.round(CHAPTERS.reduce((a, c) => a + c.words, 0) / CHAPTERS.length) : 0;
    const shuang = CHAPTERS.filter(c => c.emotion === '爽').map(c => c.ch);
    let gap = '—';
    if (shuang.length > 1) {
      const gs = [];
      for (let i = 1; i < shuang.length; i++) gs.push(shuang[i] - shuang[i - 1]);
      gs.sort((a, b) => a - b);
      gap = gs[Math.floor(gs.length / 2)] + ' 章';
    }
    const isFanqie = (D.meta.platform || '').includes('番茄');
    const hookWarn = isFanqie && hookRate < 0.8;
    const done = (D.meta.coverage && D.meta.coverage.chapters_done) || CHAPTERS.length;
    const sampled = CHAPTERS.length < done;
    const sortedCh = sortChapters(CHAPTERS, chSort);
    const chSize = pageSizeOf('chpage');
    const chPages = Math.max(1, Math.ceil(sortedCh.length / chSize));
    chPage = Math.min(chPage, chPages - 1);
    const pageCh = sortedCh.slice(chPage * chSize, (chPage + 1) * chSize);

    views.rhythm.replaceChildren(cloneTpl('tpl-rhythm-page'));
    const sample = views.rhythm.querySelector('.sample-note');
    if (sampled) {
      sample.textContent =
        `章节数据为抽样（${CHAPTERS.length} / ${done} 章），爽点间隔与钩子率仅供参考；全量分析后指标才准确。`;
    } else sample.remove();

    const metricDefs = [
      ['章末钩子率', `${(hookRate * 100).toFixed(0)}%`, isFanqie ? '番茄基准 80%' : '起点基准 60%', hookWarn],
      ['爽点间隔', gap, isFanqie ? '番茄基准 3 章' : '起点基准 10 章', false],
      ['平均章字数', String(avgWords), isFanqie ? '番茄基准 4000' : '起点基准 6000', false],
      ['已分析章节', String(CHAPTERS.length), `全书 ${D.meta.chapters} 章`, false]
    ];
    const metricRow = views.rhythm.querySelector('.metric-row');
    metricDefs.forEach(([k, v, b, warn]) => {
      const m = tplEl('tpl-metric');
      if (warn) m.classList.add('warn');
      m.querySelector('.k').textContent = k;
      m.querySelector('.v').textContent = v;
      m.querySelector('.b').textContent = b;
      metricRow.append(m);
    });

    // 张力曲线是动态 SVG 路径，保留字符串生成；图下附情绪色例（与散点同源）
    const rhythmWrap = views.rhythm.querySelector('.rhythm-wrap');
    rhythmWrap.innerHTML = `<div class="rh-chart"><div class="rh-yaxis" aria-hidden="true"></div><div class="rh-scroll">${svgLine()}</div></div>`;
    const rhSvg = rhythmWrap.querySelector('svg.rhythm-svg');
    if (rhSvg) {
      const geo = rhythmGeometry();
      const yaxis = rhythmWrap.querySelector('.rh-yaxis');
      yaxis.style.height = geo.H + 'px';
      [1, 0.75, 0.5, 0.25].forEach(t => {
        const v = document.createElement('span');
        v.style.top = geo.Y(t) + 'px';
        v.textContent = t;
        yaxis.append(v);
      });
      const hideTip = bindRhythmChart(rhythmWrap) || (() => {});
      rhythmWrap.append(rhythmLegend());
      const scroller = rhythmWrap.querySelector('.rh-scroll');
      scroller.scrollLeft = rhythmScrollX;
      if (scroller.scrollWidth > scroller.clientWidth + 1) {
        const hint = document.createElement('div');
        hint.className = 'rh-scroll-hint';
        hint.textContent = `按住左右拖动查看全书 · 共 ${CHAPTERS.length} 章`;
        rhythmWrap.append(hint);
        scroller.addEventListener('scroll', () => { rhythmScrollX = scroller.scrollLeft; }, { passive: true });
        // 横向拖动平移：隐藏滚动条后鼠标也能拖动画布看后面章节（触摸沿用原生横向滑动）
        let dragging = false, moved = false, startX = 0, startLeft = 0;
        scroller.addEventListener('pointerdown', e => {
          if (e.pointerType !== 'mouse' || e.button !== 0) return;
          dragging = true; moved = false;
          startX = e.clientX; startLeft = scroller.scrollLeft;
          hideTip();
          scroller.classList.add('is-dragging');
          try { scroller.setPointerCapture(e.pointerId); } catch (_) {}
          e.preventDefault();
        });
        scroller.addEventListener('pointermove', e => {
          if (!dragging) return;
          const dx = e.clientX - startX;
          if (!moved && Math.abs(dx) < 3) return;
          moved = true;
          scroller.scrollLeft = startLeft - dx;
        });
        const stopDrag = e => {
          if (!dragging) return;
          dragging = false;
          scroller.classList.remove('is-dragging');
          try { scroller.releasePointerCapture(e.pointerId); } catch (_) {}
        };
        scroller.addEventListener('pointerup', stopDrag);
        scroller.addEventListener('pointercancel', stopDrag);
      }
    }
    views.rhythm.querySelectorAll('h2 .n')[1].textContent =
      `第 ${chPage + 1} / ${chPages} 页`;
    const chList = views.rhythm.querySelector('.ch-list');
    pageCh.forEach(c => {
      const row = tplEl('tpl-ch-row');
      row.dataset.ch = c.ch;
      row.querySelector('.ch-no').textContent = `第 ${c.ch} 章`;
      row.querySelector('.ch-title').textContent = c.title;
      row.querySelector('.ch-hook').textContent = isHook(c) ? c.hook : '无钩子';
      const badge = row.querySelector('.ch-badge');
      badge.style.color = EMOTION_INK[c.emotion] || CSS_VARS.ink3;
      badge.textContent = `${c.emotion} · ${c.tension}`;
      chList.append(row);
    });
    const pager = pagerEl(sortedCh.length, chPage, chSize, 'chpage', () => {
      chPage = 0;
      renderRhythm();
    });
    if (pager) views.rhythm.querySelector('.rhythm-pager').append(pager);
    const sortSel = views.rhythm.querySelector('.ch-sort');
    if (sortSel) {
      sortSel.value = chSort;
      sortSel.addEventListener('change', () => {
        chSort = sortSel.value;
        chPage = 0; // 换排序后旧页码对应的内容已无意义，回到第一页
        renderRhythm();
      });
    }
    views.rhythm.querySelectorAll('[data-ch]').forEach(row => {
      row.addEventListener('click', () => {
        const c = CHAPTERS.find(x => x.ch === +row.dataset.ch);
        if (c) showChapter(c);
      });
    });
    views.rhythm.querySelectorAll('[data-chpage]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled) return;
      chPage = +b.dataset.chpage;
      renderRhythm();
      const h = [...views.rhythm.querySelectorAll('h2')].find(x => x.textContent.trim().startsWith('章节明细'));
      if (h) h.scrollIntoView({ block: 'start' });
    }));
  }

  function showChapter(c) {
    panelBody.replaceChildren(cloneTpl('tpl-panel-chapter'));
    panelBody.querySelector('.chapter-no').textContent = String(c.ch);
    panelBody.querySelector('.ent-meta').textContent =
      `${c.title} · ${c.words} 字 · 张力 ${c.tension}`;
    const emoChip = panelBody.querySelector('.chip-emotion');
    emoChip.style.color = EMOTION_INK[c.emotion] || CSS_VARS.ink3;
    emoChip.textContent = c.emotion;
    if (isHook(c)) {
      const chip = tplEl('tpl-chip');
      chip.textContent = `钩子：${c.hook_type}`;
      panelBody.querySelector('.chips').append(chip);
    }
    panelBody.querySelector('.ent-desc').textContent = c.summary;
    const hookSec = panelBody.querySelector('.chapter-hook');
    if (isHook(c)) {
      hookSec.querySelector('.attrs').textContent = c.hook;
      const ev = c.hook_evidence;
      if (ev && ev.quote) {
        const evRow = document.createElement('div');
        evRow.className = 'attrs hook-evidence';
        evRow.textContent = `原文（${ev.coordinate || ''}）：${ev.quote}`;
        hookSec.append(evRow);
      }
    } else hookSec.remove();
    const battleSec = panelBody.querySelector('.chapter-battles');
    if ((c.battles || []).length) {
      const list = battleSec.querySelector('.chapter-battle-list');
      c.battles.forEach(b => {
        const row = tplEl('tpl-panel-battle');
        row.textContent =
          `${(byId.get(b.a || b.s) || {}).name || '未知'} vs ${(byId.get(b.b || b.t) || {}).name || '未知'}` +
          ` · 境界差 ${b.gap > 0 ? '+' : ''}${b.gap} · ${b.note}`;
        list.append(row);
      });
    } else battleSec.remove();
    panel.classList.add('open');
    animatePanelBody();
  }

  /* ================= 境界 ================= */
  let realmCharPage = 0;
  let realmBattlePage = 0;
  let realmTab = 'gantt'; // 顶部标签：gantt 角色境界轨迹 / battle 战斗记录

  function renderRealms() {
    const scrollTop = views.realms.scrollTop;
    // 主角（关系最多者）置顶，其余按最终修为降序
    const mainId = [...deg.entries()].sort((a, b) => b[1] - a[1])[0]?.[0];
    // 没有 power_history 的角色用 attrs.修为 补一个「仅当前境界」的推定节点：
    // 否则百科 / 图谱里看得到境界，境界轨迹里却找不到这个人。
    function inferPower(e) {
      const text = String((e.attrs || {})['修为'] || '').trim();
      if (!text) return null;
      const realm = REALMS.find(r => text.includes(r.name)
        || (r.name === '练气' && text.includes('炼气')));
      if (!realm) return null;
      const stage = (realm.stages || []).find(s => text.includes(s)) || '';
      return { ch: e.first_ch || 1, realm: realm.id, stage,
               note: '按 attrs.修为 推定，未逐章考据' };
    }
    const chars = D.entities
      .filter(e => e.type === 'character')
      .map(e => {
        const own = e.power_history || [];
        const h = own.length ? own : [inferPower(e)].filter(Boolean);
        return h.length
          ? Object.assign({}, e, { power_history: h, _inferred: !own.length })
          : null;
      })
      .filter(Boolean)
      .sort((a, b) => {
        if (a.id === mainId) return -1;
        if (b.id === mainId) return 1;
        const pa = a.power_history[a.power_history.length - 1];
        const pb = b.power_history[b.power_history.length - 1];
        return levelNum(pb) - levelNum(pa);
      });

    const realmSize = pageSizeOf('realmpage');
    const charPages = Math.max(1, Math.ceil(chars.length / realmSize));
    realmCharPage = Math.min(realmCharPage, charPages - 1);
    const pageChars = chars.slice(realmCharPage * realmSize, (realmCharPage + 1) * realmSize);

    const ladder = document.createDocumentFragment();
    REALMS.forEach(r => {
      const st = r.stages || [];
      const base = realmBaseColor(r.id);
      const seen = st.length
        ? (D.entities.flatMap(e => e.power_history || []).filter(p => p.realm === r.id).length) : 0;
      const step = tplEl('tpl-realm-step');
      step.style.background = `linear-gradient(135deg,${shade(base, 95)},${shade(base, 89)})`;
      step.style.borderColor = shade(base, 66);
      step.style.borderLeft = `3px solid ${shade(base, 48)}`;
      if (r.verified === false) {
        // 机器猜的、还没人核过的：视觉上弱一档，并在角上标来源。
        // 任务页要能一眼看出「这条不是定论」，否则错误永远没人指出。
        step.style.borderStyle = 'dashed';
        step.style.opacity = '0.82';
        step.dataset.unverified = '1';
      }
      if (r.conflicts && r.conflicts.length) {
        step.dataset.conflict = '1';
        step.title = (r.conflicts || []).map(c => `与 ${c.with} 冲突：${c.note || ''}`).join('\n');
      }
      const rn = step.querySelector('.rn');
      rn.style.color = shade(base, 32);
      const fam = (D.families || []).find(f => f.id === r.family);
      const tags = [];
      if (fam && (D.families || []).length > 1) tags.push(fam.name);
      if (r.verified === false) tags.push(`待确认${r.origin ? ' · ' + r.origin : ''}`);
      rn.textContent = r.name + (tags.length ? `（${tags.join(' · ')}）` : '');
      step.querySelector('.rs').innerHTML =
        `${st.length ? `${st.length} 个小阶` : '无细分'}<br>${seen ? `${seen} 条记录` : '&nbsp;'}`;
      const barHost = step.querySelector('.rbar');
      if (st.length) {
        st.forEach((s, j) => {
          const bar = tplEl('tpl-realm-bar');
          bar.style.background = realmTone(r.id, st.length > 1 ? j / (st.length - 1) : 0);
          bar.title = s;
          barHost.append(bar);
        });
      } else barHost.remove();
      ladder.append(step);
    });

    const W = 800, P = 4;
    const minC = 1, maxC = CURRENT_CH;
    const X = c => P + ((c - minC) / Math.max(maxC - minC, 1)) * (W - P * 2);

    // 同一境界的相邻记录做浅→深渐变；跨境界时当前段止于已知色阶，
    // 下一段换新色相并回到浅色，避免把未证实的“巅峰”画出来。
    function realmSegFill(p, next) {
      const a = realmColorOf(p);
      if (next && next.realm === p.realm) {
        const b = realmColorOf(next);
        if (b !== a) return `linear-gradient(90deg, ${a} 0%, ${b} 100%)`;
      }
      return a;
    }

    const rows = document.createDocumentFragment();
    pageChars.forEach(e => {
      const h = e.power_history;
      const inferred = e._inferred;
      const isMain = e.id === mainId;
      const row = tplEl('tpl-gantt-row');
      if (isMain) row.classList.add('main');
      const nameEl = row.querySelector('.gantt-name');
      nameEl.dataset.ent = e.id;
      nameEl.textContent = e.name + (isMain ? ' ★' : '');
      const track = row.querySelector('.gantt-track');
      h.forEach((p, i) => {
        const from = p.ch;
        const to = (i + 1 < h.length) ? h[i + 1].ch : (e.last_ch || CURRENT_CH);
        const seg = tplEl('tpl-gantt-seg');
        if (inferred) seg.classList.add('inferred');
        seg.dataset.ent = e.id;
        seg.style.left = (X(from) / W * 100).toFixed(2) + '%';
        seg.style.width = Math.max((X(to) - X(from)) / W * 100, 0.8).toFixed(2) + '%';
        seg.style.background = realmSegFill(p, h[i + 1]);
        seg.title = `${powerFull(p)} · 第${from}章${p.note ? ' · ' + p.note : ''}`;
        track.append(seg);
      });
      const latest = h[h.length - 1];
      row.querySelector('.gantt-now').textContent =
        powerFull(latest) + (inferred ? ' · 推定' : '');
      rows.append(row);
    });

    const battles = [];
    CHAPTERS.forEach(c => (c.battles || []).forEach(b => battles.push(Object.assign({ ch: c.ch }, b))));
    const battleSize = pageSizeOf('battlepage');
    const battlePages = Math.max(1, Math.ceil(battles.length / battleSize));
    realmBattlePage = Math.min(realmBattlePage, battlePages - 1);
    const pageBattles = battles.slice(realmBattlePage * battleSize, (realmBattlePage + 1) * battleSize);

    const realmTabs = [
      { key: 'gantt', title: '角色境界轨迹', total: chars.length },
      { key: 'battle', title: '战斗记录', total: battles.length }
    ];
    // 当前标签没内容（如没有战斗记录）时临时落到有内容的标签，不覆盖用户的选择
    const activeRealmTab = realmTabs.find(t => t.key === realmTab && t.total)
      || realmTabs.find(t => t.total) || realmTabs[0];

    views.realms.replaceChildren(cloneTpl('tpl-realms-page'));
    const realmTabBar = views.realms.querySelector('.realm-tabs');
    realmTabs.forEach(t => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'realm-tab' + (t.key === activeRealmTab.key ? ' on' : '');
      b.dataset.realmTab = t.key;
      b.disabled = !t.total;
      b.append(t.title);
      const n = document.createElement('span');
      n.className = 'n';
      n.textContent = t.total;
      b.append(n);
      realmTabBar.append(b);
    });
    views.realms.querySelectorAll('.realm-panel').forEach(p => {
      p.hidden = p.dataset.realmPanel !== activeRealmTab.key;
    });
    const h2ns = views.realms.querySelectorAll('h2 .n');
    h2ns[0].textContent = `${REALMS.length} 级`;
    views.realms.querySelector('.realm-ladder').append(ladder);
    h2ns[1].textContent = `横轴为章号 · 第 ${realmCharPage + 1} / ${charPages} 页`;
    views.realms.querySelector('.gantt-rows').append(rows);
    const axis = views.realms.querySelector('.gantt-axis');
    // 刻度按当前章数等距生成：原来写死的 30/60/90 在几百章的书里挤成一团、毫无信息量。
    const axisTicks = (() => {
      const end = Math.max(1, Math.round(CURRENT_CH));
      const raw = end / 4;
      const mag = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1))));
      const step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(s => s >= raw) || raw;
      const list = [1];
      for (let c = step; c < end - step * 0.4; c += step) list.push(Math.round(c));
      list.push(end);
      return Array.from(new Set(list.filter(c => c >= 1 && c <= end)));
    })();
    axisTicks.forEach(c => {
      const tick = tplEl('tpl-gantt-tick');
      tick.style.left = (X(c) / W * 100).toFixed(2) + '%';
      tick.textContent = String(c);
      axis.append(tick);
    });
    const realmPager = pagerEl(chars.length, realmCharPage, realmSize, 'realmpage', () => {
      realmCharPage = 0;
      renderRealms();
    });
    if (realmPager) views.realms.querySelector('.realm-pager').append(realmPager);

    const battleSec = views.realms.querySelector('.battle-section');
    if (!battles.length) battleSec.remove();
    else {
      battleSec.querySelector('h2 .n').textContent =
        `负值为越级挑战 · 第 ${realmBattlePage + 1} / ${battlePages} 页`;
      const list = battleSec.querySelector('.battle-list');
      pageBattles.forEach(b => {
        const pa = powerAtCh(b.a || b.s, b.ch), pb = powerAtCh(b.b || b.t, b.ch);
        const diff = levelNum(pa) - levelNum(pb);
        const row = tplEl('tpl-battle-row');
        const chEl = row.querySelector('.ch-no');
        chEl.textContent = `第 ${b.ch} 章`;
        row.querySelector('.battle-a-name').textContent = (byId.get(b.a || b.s) || {}).name || '未知';
        row.querySelector('.battle-a b').textContent = powerFull(pa);
        row.querySelector('.battle-b-name').textContent = (byId.get(b.b || b.t) || {}).name || '未知';
        row.querySelector('.battle-b b').textContent = powerFull(pb);
        const diffEl = row.querySelector('.battle-diff');
        diffEl.style.color = diff < 0 ? 'var(--danger)' : 'var(--ok)';
        diffEl.textContent = diff < 0
          ? `境界差 ${fbLayer(diff)} · 越级`
          : diff > 0 ? `境界差 +${fbLayer(diff)}` : '同阶';
        list.append(row);
      });
      const battlePager = pagerEl(battles.length, realmBattlePage, battleSize, 'battlepage', () => {
        realmBattlePage = 0;
        renderRealms();
      });
      if (battlePager) battleSec.querySelector('.battle-pager').append(battlePager);
    }
    views.realms.querySelectorAll('[data-ent]').forEach(el => {
      el.addEventListener('click', () => select(el.dataset.ent));
    });
    views.realms.querySelectorAll('[data-realmpage]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled) return;
      realmCharPage = +b.dataset.realmpage;
      renderRealms();
      const h = [...views.realms.querySelectorAll('h2')].find(x => x.textContent.trim().startsWith('各角色境界轨迹'));
      if (h) h.scrollIntoView({ block: 'start' });
    }));
    views.realms.querySelectorAll('[data-battlepage]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled) return;
      realmBattlePage = +b.dataset.battlepage;
      renderRealms();
      const h = [...views.realms.querySelectorAll('h2')].find(x => x.textContent.trim().startsWith('战斗记录'));
      if (h) h.scrollIntoView({ block: 'start' });
    }));
    views.realms.querySelectorAll('[data-realm-tab]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled || b.dataset.realmTab === realmTab) return;
      realmTab = b.dataset.realmTab;
      renderRealms();
      views.realms.scrollTop = 0;
    }));
    views.realms.scrollTop = scrollTop;
  }

  /* ================= 伏笔 ================= */
  let fsPage = 0;
  let fsFilter = 'all';
  const FS_FILTER_LABEL = { all: '全部', overdue: '已超期', planted: '待回收', evergreen: '常驻设定', paid: '有回收章', dropped: '已放弃' };
  let chByCh = new Map(CHAPTERS.map(c => [c.ch, c]));

  // chapters 切片是懒加载的：加载完成后重建索引，否则节奏页查不到章节。
  function refreshAnalysisData() {
    chByCh = new Map(CHAPTERS.map(c => [c.ch, c]));
  }

  function fsEvidence(f) {
    if (f.payoff_ch && f.payoff_ch !== f.plant_ch) {
      return {
        label: '回收章（抽取判定）', ch: f.payoff_ch,
        note: '看到第 ' + f.payoff_ch + ' 章有回收记录，正文语义仍需抽样复核'
      };
    }
    if (f.last_mention_ch && f.last_mention_ch !== f.plant_ch) {
      return {
        label: '最后提及 · 仅提及', ch: f.last_mention_ch,
        note: '之后再没出现，只能说明“又被提了一嘴”，不能视为已兑现'
      };
    }
    return { label: '无后续提及', ch: null, note: '埋下后未再出现，仍待回收或已被作者放弃' };
  }

  function fillFsEvidence(host, f) {
    const ev = fsEvidence(f);
    const c = ev.ch ? chByCh.get(ev.ch) : null;
    const el = tplEl('tpl-fs-evidence');
    el.querySelector('b').textContent = ev.label;
    el.querySelector('.fs-ev-main').textContent =
      `${ev.ch ? ` · 第 ${ev.ch} 章` : ''}${c ? `《${c.title}》` : ''} · ${ev.note}`;
    const summaryEl = el.querySelector('.fs-ev-summary');
    if (c && c.summary) {
      summaryEl.textContent = `｜章节摘要：${c.summary.slice(0, 76)}`;
    } else summaryEl.remove();
    [['.fs-ev-quote-plant', f.plant_evidence], ['.fs-ev-quote-payoff', f.payoff_evidence]]
      .forEach(([sel, e]) => {
        const quoteEl = el.querySelector(sel);
        if (e && e.quote) {
          quoteEl.textContent = `｜原文（${e.coordinate || ''}）：${e.quote}`;
        } else quoteEl.remove();
      });
    host.append(el);
  }

  function renderForeshadow() {
    const counts = { overdue: 0, planted: 0, evergreen: 0, paid: 0, dropped: 0 };
    FORESHADOWS.forEach(f => counts[fsStatus(f)]++);

    const order = { overdue: 0, planted: 1, evergreen: 2, dropped: 3, paid: 4 };
    const filtered = fsFilter === 'all'
      ? FORESHADOWS.slice()
      : FORESHADOWS.filter(f => fsStatus(f) === fsFilter);
    const sorted = filtered.sort((a, b) =>
      (order[fsStatus(a)] - order[fsStatus(b)]) || (b.importance - a.importance));
    const fsSize = pageSizeOf('fspage');
    const pages = Math.max(1, Math.ceil(sorted.length / fsSize));
    fsPage = Math.min(fsPage, pages - 1);
    const pageRows = sorted.slice(fsPage * fsSize, (fsPage + 1) * fsSize);
    const filterLabel = FS_FILTER_LABEL[fsFilter] || '全部';

    const maxC = Math.max(CURRENT_CH, ...FORESHADOWS.map(f => f.payoff_ch || 0));
    const totalCh = Math.max(Number(D.meta && D.meta.chapters) || 0, maxC, CURRENT_CH);
    const fsPct = ch => Math.max(0, Math.min(100, (Number(ch) || 0) / totalCh * 100));

    const doneTotal = (D.meta.coverage && D.meta.coverage.chapters_done) || CURRENT_CH;
    const partial = doneTotal < D.meta.chapters;
    const atCutoff = CURRENT_CH < doneTotal;
    views.foreshadow.replaceChildren(cloneTpl('tpl-foreshadow-page'));
    const sample = views.foreshadow.querySelector('.sample-note');
    if (partial || atCutoff) {
      sample.querySelector('.sn-cut').textContent = String(CURRENT_CH);
      sample.querySelector('.sn-cut2').textContent = String(CURRENT_CH);
      sample.querySelector('.sn-threshold').textContent = String(FS_THRESHOLD);
      sample.querySelector('.sn-done').textContent = atCutoff
        ? `（档案已分析到第 ${doneTotal} 章，后续默认锁定）`
        : `（全书 ${D.meta.chapters} 章中的前 ${doneTotal} 章）`;
    } else sample.remove();

    const summary = views.foreshadow.querySelector('.fs-summary');
    [
      ['all', FORESHADOWS.length, '全部', false],
      ['overdue', counts.overdue, `已超期（>${FS_THRESHOLD} 章未收）`, true],
      ['planted', counts.planted, '待回收', false],
      ['evergreen', counts.evergreen, '常驻设定', false],
      ['paid', counts.paid, '有回收章', false],
      ['dropped', counts.dropped, '已放弃', false]
    ].forEach(([key, value, label, alarm]) => {
      const card = tplEl('tpl-fs-stat');
      card.dataset.fsFilter = key;
      if (alarm) card.classList.add('alarm');
      if (fsFilter === key) card.classList.add('on');
      card.querySelector('.v').textContent = String(value);
      card.querySelector('.k').textContent = label;
      summary.append(card);
    });

    views.foreshadow.querySelector('h2 .n').textContent =
      `${filterLabel} · ${sorted.length} 条 · 第 ${fsPage + 1} / ${pages} 页`;
    const axisTotal = views.foreshadow.querySelector('.fs-axis-total');
    if (axisTotal) axisTotal.textContent = String(totalCh);
    const list = views.foreshadow.querySelector('.fs-list');
    if (!pageRows.length) list.append(cloneTpl('tpl-fs-empty'));
    else {
      pageRows.forEach(f => {
        const st = fsStatus(f);
        const meta = STATUS_META[st];
        const row = tplEl('tpl-fs-row');
        row.querySelector('.fs-content').textContent = f.content;
        const badge = row.querySelector('.fs-badge');
        badge.style.color = meta.color;
        badge.style.background = meta.bg;
        badge.textContent = meta.cn;
        row.querySelector('.fs-meta').textContent =
          `第 ${f.plant_ch} 章埋${f.payoff_ch
            ? ` · 第 ${f.payoff_ch} 章收 · 跨 ${f.payoff_ch - f.plant_ch} 章`
            : ` · 已过 ${CURRENT_CH - f.plant_ch} 章`}${!f.payoff_ch && f.last_mention_ch
            ? ` · 最后提及第 ${f.last_mention_ch} 章（沉默 ${fsSilent(f)} 章）`
            : !f.payoff_ch ? ' · 埋下后再未提及' : ''}${f.thread ? ` · 线索「${f.thread}」` : ''}`;
        fillFsEvidence(row.querySelector('.fs-evidence-host'), f);
        // 章号轴：1→总章数；填色带=埋设→回收/当前，斜纹=沉默区，竖线/菱形标出关键章
        const bar = row.querySelector('.fs-bar');
        const span = bar.querySelector('.span');
        const lastCh = f.last_mention_ch || 0;
        const leftPct = fsPct(f.plant_ch);
        // 填色带到回收章；未回收只画到最近提及（之后是沉默区斜纹，不和色带叠成实线）
        const spanEnd = f.payoff_ch || Math.max(f.plant_ch, lastCh);
        const widthPct = Math.max(fsPct(spanEnd) - leftPct, 0.8);
        span.style.left = leftPct + '%';
        span.style.width = widthPct + '%';
        span.style.background = meta.color;
        const over = bar.querySelector('.over');
        const silenceFrom = Math.max(f.plant_ch, lastCh);
        if (!f.payoff_ch && CURRENT_CH > silenceFrom) {
          over.style.left = fsPct(silenceFrom) + '%';
          over.style.width = Math.max(fsPct(CURRENT_CH) - fsPct(silenceFrom), 0.8) + '%';
        } else over.remove();
        const addTick = (cls, ch, tip) => {
          if (!(ch > 0)) return;
          const tick = document.createElement('i');
          tick.className = 'fs-tick ' + cls;
          tick.style.left = fsPct(ch) + '%';
          tick.title = tip;
          bar.append(tick);
        };
        addTick('plant', f.plant_ch, `第 ${f.plant_ch} 章埋设`);
        if (lastCh && lastCh !== f.plant_ch) addTick('last', lastCh, `第 ${lastCh} 章最近提及`);
        if (f.payoff_ch) addTick('payoff', f.payoff_ch, `第 ${f.payoff_ch} 章回收`);
        if (CURRENT_CH < totalCh) addTick('cut', CURRENT_CH, `当前进度第 ${CURRENT_CH} 章`);
        list.append(row);
      });
    }
    const pager = pagerEl(sorted.length, fsPage, fsSize, 'fspage', () => {
      fsPage = 0;
      renderForeshadow();
    });
    if (pager) views.foreshadow.querySelector('.fs-pager').append(pager);
    views.foreshadow.querySelectorAll('[data-fs-filter]').forEach(card => {
      const apply = () => {
        const next = card.dataset.fsFilter;
        if (next === fsFilter) return;
        fsFilter = next;
        fsPage = 0;
        renderForeshadow();
        views.foreshadow.scrollTop = 0;
      };
      card.addEventListener('click', apply);
      card.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); apply(); }
      });
    });
    views.foreshadow.querySelectorAll('[data-fspage]').forEach(b => b.addEventListener('click', () => {
      if (b.disabled) return;
      fsPage = +b.dataset.fspage;
      renderForeshadow();
      views.foreshadow.scrollTop = 0;
    }));
  }

