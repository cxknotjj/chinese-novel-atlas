/* Novel Atlas viewer · 版图、节奏、境界与伏笔
   职责：势力版图 / 章节节奏 / 境界表 / 伏笔 */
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
      const placesHost = tr.querySelector('.power-places');
      if (r.places.length) r.places.slice().sort(byFirstCh).forEach(pl => placesHost.append(placeChip(pl)));
      else placesHost.append(gapNode('未记录据点（数据缺口）'));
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
    const disputeHost = extras[0].querySelector('.chips');
    if (disputed.length + special.length) {
      [...disputed, ...special].forEach(pl => disputeHost.append(placeChip(pl)));
    } else disputeHost.append(gapNode('无'));
    extras[1].querySelector('h3').textContent = `未归属地点（${unassigned.length}）`;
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


  function svgLine() {
    if (!CHAPTERS.length) return '';
    const compact = window.matchMedia('(max-width: 900px)').matches;
    const W = compact ? 372 : 1200, H = compact ? 196 : 260, P = compact ? 26 : 42;
    const FS = 12;
    const minC = CHAPTERS[0].ch, maxC = CURRENT_CH;
    const X = c => P + ((c - minC) / Math.max(maxC - minC, 1)) * (W - P * 2);
    const Y = t => H - P - t * (H - P * 2 - 8);

    let path = '';
    CHAPTERS.forEach((c, i) => {
      path += (i === 0 ? 'M' : 'L') + X(c.ch).toFixed(1) + ' ' + Y(c.tension).toFixed(1) + ' ';
    });
    const area = path + `L${X(CHAPTERS[CHAPTERS.length - 1].ch).toFixed(1)} ${Y(0)} L${X(CHAPTERS[0].ch).toFixed(1)} ${Y(0)} Z`;
    const xTicks = [minC, Math.round((minC + maxC) / 2), maxC];

    return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;font-family:var(--sans)">
      <defs><linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#A3352C" stop-opacity="0.12"/>
        <stop offset="100%" stop-color="#A3352C" stop-opacity="0"/>
      </linearGradient></defs>
      ${[0.25, 0.5, 0.75, 1].map(t => `
        <line x1="${P}" y1="${Y(t)}" x2="${W - P}" y2="${Y(t)}" stroke="#E7DDCA" stroke-width="1" stroke-dasharray="2 7"/>
        <text x="${P - 8}" y="${Y(t) + 3}" font-size="${FS}" fill="#A79C87" text-anchor="end">${t}</text>`).join('')}
      <line x1="${P}" y1="${Y(0)}" x2="${W - P}" y2="${Y(0)}" stroke="#D9CEB9" stroke-width="1"/>
      <path d="${area}" fill="url(#g1)"/>
      <path d="${path}" fill="none" stroke="#A3352C" stroke-width="1.1" stroke-linejoin="round" opacity="0.45"/>
      ${CHAPTERS.map(c => `
        <circle cx="${X(c.ch).toFixed(1)}" cy="${Y(c.tension).toFixed(1)}" r="2.1"
          fill="${EMOTION_COLOR[c.emotion] || '#B4B2A9'}" fill-opacity="0.8">
          <title>第${c.ch}章 ${c.title} · 张力${c.tension}</title>
        </circle>`).join('')}
      ${xTicks.map((c, i) => `<text x="${X(c)}" y="${H - 9}" font-size="${FS}" fill="#A79C87" text-anchor="${i === 0 ? 'start' : i === xTicks.length - 1 ? 'end' : 'middle'}">第 ${c} 章</text>`).join('')}
    </svg>`;
  }

  /* 张力曲线的情绪色例：遍历 EMOTION_COLOR，不在模板里另抄一份情绪词 */
  function rhythmLegend() {
    const box = document.createElement('div');
    box.className = 'rhythm-legend';
    Object.keys(EMOTION_COLOR).forEach(name => {
      const item = document.createElement('span');
      const dot = document.createElement('i');
      dot.style.background = EMOTION_COLOR[name];
      item.append(dot, document.createTextNode(name));
      box.append(item);
    });
    return box;
  }

  /* ================= 节奏 ================= */
  let chPage = 0;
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
    const hookRate = CHAPTERS.length ? CHAPTERS.filter(c => c.hook).length / CHAPTERS.length : 0;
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
    rhythmWrap.innerHTML = svgLine();
    if (rhythmWrap.firstChild) rhythmWrap.append(rhythmLegend());
    views.rhythm.querySelectorAll('h2 .n')[1].textContent =
      `第 ${chPage + 1} / ${chPages} 页`;
    const chList = views.rhythm.querySelector('.ch-list');
    pageCh.forEach(c => {
      const row = tplEl('tpl-ch-row');
      row.dataset.ch = c.ch;
      row.querySelector('.ch-no').textContent = `第 ${c.ch} 章`;
      row.querySelector('.ch-title').textContent = c.title;
      row.querySelector('.ch-hook').textContent = c.hook || '无钩子';
      const badge = row.querySelector('.ch-badge');
      badge.style.color = EMOTION_COLOR[c.emotion] || '#888';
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
    emoChip.style.color = EMOTION_COLOR[c.emotion] || '#888';
    emoChip.textContent = c.emotion;
    if (c.hook_type) {
      const chip = tplEl('tpl-chip');
      chip.textContent = `钩子：${c.hook_type}`;
      panelBody.querySelector('.chips').append(chip);
    }
    panelBody.querySelector('.ent-desc').textContent = c.summary;
    const hookSec = panelBody.querySelector('.chapter-hook');
    if (c.hook) hookSec.querySelector('.attrs').textContent = c.hook;
    else hookSec.remove();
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
        `${st.length ? `${st.length} 个小阶` : '无细分'}${seen ? `<br>${seen} 条记录` : ''}`;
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

    views.realms.replaceChildren(cloneTpl('tpl-realms-page'));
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
        chEl.style.color = '#9A9488';
        chEl.textContent = `第 ${b.ch} 章`;
        row.querySelector('.battle-a-name').textContent = (byId.get(b.a || b.s) || {}).name || '未知';
        row.querySelector('.battle-a b').textContent = powerFull(pa);
        row.querySelector('.battle-b-name').textContent = (byId.get(b.b || b.t) || {}).name || '未知';
        row.querySelector('.battle-b b').textContent = powerFull(pb);
        const diffEl = row.querySelector('.battle-diff');
        diffEl.style.color = diff < 0 ? '#C0392B' : '#5A7A5E';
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
      summaryEl.style.color = '#A9A397';
      summaryEl.textContent = `｜章节摘要：${c.summary.slice(0, 76)}`;
    } else summaryEl.remove();
    [['.fs-ev-quote-plant', f.plant_evidence], ['.fs-ev-quote-payoff', f.payoff_evidence]]
      .forEach(([sel, e]) => {
        const quoteEl = el.querySelector(sel);
        if (e && e.quote) {
          quoteEl.style.color = '#A9A397';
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
    const list = views.foreshadow.querySelector('.fs-list');
    if (!pageRows.length) list.append(cloneTpl('tpl-fs-empty'));
    else {
      pageRows.forEach(f => {
        const st = fsStatus(f);
        const meta = STATUS_META[st];
        const end = f.payoff_ch || CURRENT_CH;
        const leftPct = (f.plant_ch / maxC) * 100;
        const widthPct = Math.max(((end - f.plant_ch) / maxC) * 100, 1);
        const overPct = f.payoff_ch ? 0 : Math.max(((CURRENT_CH - f.plant_ch) / maxC) * 100 - widthPct, 0);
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
        const bar = row.querySelector('.fs-bar .span');
        bar.style.left = leftPct + '%';
        bar.style.width = widthPct + '%';
        bar.style.background = meta.color;
        const over = row.querySelector('.fs-bar .over');
        if (overPct > 0 && st === 'overdue') {
          over.style.left = (leftPct + widthPct) + '%';
          over.style.width = overPct + '%';
        } else over.remove();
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

