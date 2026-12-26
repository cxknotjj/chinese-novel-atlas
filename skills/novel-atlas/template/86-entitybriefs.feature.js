/* Novel Atlas viewer · 实体按进度简介与生平（可选功能：只有 atlas 有非空 entity_briefs 才注入）
   职责：扩展 cutForReader 裁剪 entity_briefs、在实体面板渲染「生平」区、按需懒加载切片；
   不改基础模板文件，无 entity_briefs 的书页面输出与启用前逐字节一致。 */

/* BRIEF_PURE_BEGIN */
  function cutBriefsForReader(list, c) {
    return (list || []).filter(cp => cp && cp.ch <= c).map(cp => {
      const x = Object.assign({}, cp);
      if (Array.isArray(cp.events)) x.events = cp.events.filter(ev => ev.ch <= c);
      if (Array.isArray(cp.state)) x.state = cp.state.filter(st => st.ch <= c);
      return x;
    });
  }

  function mergeBriefTimeline(e, cps, relations, names, realmNames) {
    const sortedCps = (cps || []).slice().sort((a, b) => a.ch - b.ch);
    return sortedCps.map(cp => {
      const lo = (cp.window && cp.window[0]) || 1;
      const hi = (cp.window && cp.window[1]) || cp.ch;
      const rawEvents = [];
      (e.power_history || []).forEach(p => {
        if (typeof p.ch !== 'number' || p.ch < lo || p.ch > hi) return;
        const rname = (realmNames && realmNames[p.realm]) || p.realm || '';
        let text = rname + (p.stage ? ' ' + p.stage : '');
        if (p.note) text += (text ? ' · ' : '') + p.note;
        rawEvents.push({ ch: p.ch, kind: 'realm', text: text, evidence: [], src: 0 });
      });
      (relations || []).forEach(r => {
        if (!r || (r.s !== e.id && r.t !== e.id)) return;
        if (typeof r.first_ch !== 'number' || r.first_ch < lo || r.first_ch > hi) return;
        const other = r.s === e.id ? r.t : r.s;
        const otherName = (names && names[other]) || '';
        const relText = r.label || r.type || '';
        const text = otherName
          ? otherName + (relText ? ' · ' + relText : '')
          : ('与' + (relText || '该角色') + '相关');
        const evs = (r.evidence || []).filter(x => {
          const coord = x && (x.coordinate || x);
          const m = String(coord || '').match(/^ch(\d+)/);
          return m && Number(m[1]) <= hi;
        });
        rawEvents.push({ ch: r.first_ch, kind: 'relation', text: text, evidence: evs, src: 0 });
      });
      (cp.events || []).forEach(ev => {
        if (!ev || typeof ev.ch !== 'number' || ev.ch < lo || ev.ch > hi) return;
        rawEvents.push({ ch: ev.ch, kind: ev.kind, text: ev.text,
                         evidence: ev.evidence || [], src: 1 });
      });
      rawEvents.sort((a, b) => (a.ch - b.ch) || (a.src - b.src)
                     || String(a.text).localeCompare(String(b.text), 'zh'));
      const seen = new Set();
      const events = [];
      rawEvents.forEach(ev => {
        const key = ev.ch + '|' + ev.kind + '|' + ev.text;
        if (seen.has(key)) return;
        seen.add(key);
        events.push({ ch: ev.ch, kind: ev.kind, text: ev.text, evidence: ev.evidence });
      });
      return { ch: cp.ch, window: cp.window, summary: cp.summary,
               state: cp.state || [], events: events };
    });
  }
/* BRIEF_PURE_END */

  const BRIEF_KIND_CN = {
    realm: '修为', relation: '关系', identity: '身份', acquire: '获得',
    location: '行踪', battle: '战事', death: '生死', other: '节点'
  };

  // 包装 cutForReader：检查点、events、state 都按当前阅读进度裁剪（与 cutoff.py 同口径）
  const entBriefBaseCut = cutForReader;
  cutForReader = function(full, cutoff) {
    const out = entBriefBaseCut(full, cutoff);
    if (full && Array.isArray(full.entity_briefs)) {
      const c = Math.max(1, Math.min(cutoff, maxChapter(full)));
      out.entity_briefs = cutBriefsForReader(full.entity_briefs, c);
    }
    return out;
  };
  if (FULL_D && Array.isArray(FULL_D.entity_briefs) && D) {
    D.entity_briefs = cutBriefsForReader(FULL_D.entity_briefs, CUTOFF);
  }

  // 实体面板可能打开的视图按 entities 依赖顺带加载 entity_briefs；基础 VIEW_DOMAINS 字面块不动。
  Object.keys(VIEW_DOMAINS).forEach(v => {
    const arr = VIEW_DOMAINS[v];
    if (arr.indexOf('entities') !== -1 && arr.indexOf('entity_briefs') === -1) {
      arr.push('entity_briefs');
    }
  });

  function briefEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function renderEntityBriefSection(id) {
    const body = document.getElementById('panelBody');
    if (!body) return;
    const old = body.querySelector('.ent-brief-section');
    if (old) old.remove();
    if (!id) return;
    const ent = allById.get(id);
    if (!ent || ent._kind !== 'entity') return;
    const cps = (D.entity_briefs || []).filter(cp => cp.entity === id)
      .sort((a, b) => a.ch - b.ch);
    if (!cps.length) return;  // 无生平数据：保留原有「境界轨迹 + 关系」

    const names = {};
    (D.entities || []).forEach(x => { names[x.id] = x.name; });
    const realmNames = {};
    (D.realms || []).forEach(r => { realmNames[r.id] = r.name; });
    const groups = mergeBriefTimeline(ent, cps, D.relations || [], names, realmNames);

    // 有生平数据时原独立「境界轨迹」并入阶段时间线，不再重复显示
    const ph = body.querySelector('.ent-power-history');
    if (ph) ph.remove();

    const section = briefEl('section', 'ent-brief-section');
    section.append(briefEl('div', 'sec-title ent-brief-title', '生平'));

    const latest = cps[cps.length - 1];
    const now = briefEl('div', 'ent-brief-now');
    now.append(briefEl('div', 'ent-brief-sub', '此刻'));
    now.append(briefEl('p', 'ent-brief-now-sum', latest.summary));
    if ((latest.state || []).length) {
      const stList = briefEl('div', 'ent-brief-state');
      latest.state.forEach(st => {
        const row = briefEl('div', 'ent-brief-state-item');
        row.append(briefEl('span', 'ent-brief-label', st.label));
        row.append(briefEl('span', 'ent-brief-state-text', st.text));
        stList.append(row);
      });
      now.append(stList);
    }
    section.append(now);

    const tl = briefEl('div', 'ent-brief-tl');
    groups.forEach(g => {
      const stage = briefEl('div', 'ent-brief-stage');
      const lo = g.window ? g.window[0] : 1;
      const hi = g.window ? g.window[1] : g.ch;
      stage.append(briefEl('div', 'ent-brief-stage-range', `第 ${lo}–${hi} 章`));
      stage.append(briefEl('p', 'ent-brief-stage-sum', g.summary));
      if (g.events.length) {
        const evHost = briefEl('div', 'ent-brief-events');
        g.events.forEach(ev => {
          const quotes = (ev.evidence || []).filter(q => q && q.quote);
          const box = quotes.length
            ? briefEl('details', 'ent-brief-ev')
            : briefEl('div', 'ent-brief-ev ent-brief-ev-plain');
          const head = quotes.length ? briefEl('summary', 'ent-brief-ev-sum')
                                     : briefEl('div', 'ent-brief-ev-sum');
          head.append(briefEl('span', 'ent-brief-ev-ch', `第 ${ev.ch} 章`));
          head.append(briefEl('span', 'ent-brief-ev-kind', BRIEF_KIND_CN[ev.kind] || ev.kind));
          head.append(briefEl('span', 'ent-brief-ev-text', ev.text));
          box.append(head);
          if (quotes.length) {
            const qHost = briefEl('div', 'ent-brief-quotes');
            quotes.forEach(q => {
              const row = briefEl('div', 'ent-brief-quote-row');
              row.append(briefEl('span', 'ent-brief-coord', q.coordinate));
              row.append(briefEl('span', 'ent-brief-quote', q.quote));
              qHost.append(row);
            });
            box.append(qHost);
          }
          evHost.append(box);
        });
        stage.append(evHost);
      }
      tl.append(stage);
    });
    section.append(tl);

    const attrsSec = body.querySelector('.ent-attrs');
    const relTitle = body.querySelector('.ent-rel-title');
    if (attrsSec && attrsSec.parentNode) {
      attrsSec.parentNode.insertBefore(section, attrsSec.nextSibling);
    } else if (relTitle && relTitle.parentNode) {
      relTitle.parentNode.insertBefore(section, relTitle);
    } else {
      body.append(section);
    }
  }

  let entBriefSliceLoading = false;
  function ensureEntBriefsLoaded() {
    if (!window.ATLAS_LAZY || loadedDomains.has('entity_briefs') || entBriefSliceLoading) return;
    entBriefSliceLoading = true;
    loadSliceScript('entity_briefs').then(() => {
      mergeDomain('entity_briefs');
      D = cutForReader(FULL_D, CUTOFF);
      window.ATLAS_DATA = D;
      entBriefSliceLoading = false;
      const p = document.getElementById('panel');
      if (selectId && p && p.classList.contains('open')) renderEntityBriefSection(selectId);
    }, () => { entBriefSliceLoading = false; });
  }

  const entBriefBaseSelect = select;
  select = function(id, opts) {
    entBriefBaseSelect(id, opts);
    renderEntityBriefSection(id);
    ensureEntBriefsLoaded();
  };

  const entBriefBaseApplyCutoff = applyCutoff;
  applyCutoff = function(n) {
    entBriefBaseApplyCutoff(n);
    const p = document.getElementById('panel');
    if (selectId && p && p.classList.contains('open')) select(selectId, { center: false });
  };
