/* Novel Atlas viewer · 实体按进度简介与生平（可选功能：只有 atlas 有非空 entity_briefs 才注入）
   职责：扩展 cutForReader 裁剪 entity_briefs、在实体面板渲染时间轴式人物小传、
   按需懒加载切片；不改基础模板文件，无 entity_briefs 的书不注入本模块、
   不渲染生平时间轴与 has_bio 标签（基础层标签机制对所有书生效）。 */

/* BRIEF_PURE_BEGIN */
  function briefProjection(briefs, c) {
    const ids = new Set(), last = {}, lastCh = {}, profiles = {};
    (briefs || []).forEach(cp => {
      if (!cp || typeof cp.entity !== 'string') return;
      if (typeof cp.ch !== 'number') {
        if (typeof cp.desc === 'string') profiles[cp.entity] = cp.desc;
        return;
      }
      ids.add(cp.entity);
      const firstOnly = Array.isArray(cp.window) && cp.window.length === 2
        && cp.window[0] === cp.window[1];
      if (!firstOnly && (!lastCh[cp.entity] || cp.ch > lastCh[cp.entity])) {
        lastCh[cp.entity] = cp.ch;
      }
      if (cp.ch <= c && (!last[cp.entity] || cp.ch > last[cp.entity].ch)) last[cp.entity] = cp;
    });
    return { ids, last, lastCh, profiles };
  }

  function cutBriefsForReader(list, c) {
    const p = briefProjection(list, c);
    return (list || []).filter(cp => {
      if (!cp || typeof cp.entity !== 'string') return false;
      if (typeof cp.ch === 'number') return cp.ch <= c;
      return typeof cp.desc === 'string' && p.lastCh[cp.entity] !== undefined
        && c >= p.lastCh[cp.entity];
    });
  }

  // 有生平检查点的实体/地点/概念：≤最后检查点取 ≤cutoff 的最后一条概要，
  // 越过最后检查点且有 profile 记录时取完整版简介，与 cutoff.py 的 filter_data 同口径。
  // 没有检查点的条目保持 desc + unbounded；祖先闭包结构节点 (_structure_only) 不参与回写。
  function applyBriefDesc(data, briefs, c) {
    if (!data) return;
    const p = briefProjection(briefs, c);
    ['entities', 'places', 'concepts'].forEach(key => {
      if (!Array.isArray(data[key])) return;
      data[key].forEach(e => {
        if (!e || e._structure_only || !p.ids.has(e.id)) return;
        const unlocked = p.lastCh[e.id] !== undefined && c >= p.lastCh[e.id]
          && Object.prototype.hasOwnProperty.call(p.profiles, e.id);
        e.desc = unlocked ? String(p.profiles[e.id])
          : (p.last[e.id] ? String(p.last[e.id].summary || '') : '');
        e._text_safety = Object.assign({}, e._text_safety, { desc: 'safe' });
      });
    });
  }
/* BRIEF_PURE_END */

  function briefEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function briefStageRange(cp, ent) {
    const win = Array.isArray(cp.window) ? cp.window : [];
    let lo = Number(win[0]) || 1;
    let hi = Number(win[1]) || Number(cp.ch) || lo;
    const first = Number(ent && ent.first_ch);
    const last = Number(ent && ent.last_ch);
    if (Number.isFinite(first) && first > lo && first <= hi) lo = first;
    if (Number.isFinite(last) && last >= lo && last < hi) hi = last;
    return [lo, hi];
  }

  function briefRangeText([lo, hi]) {
    return lo === hi ? `第 ${lo} 章` : `第 ${lo}–${hi} 章`;
  }

  function briefParagraphs(summary) {
    return String(summary || '').split('；').map(s => s.trim()).filter(Boolean)
      .map(s => /[。！？!?…]$/.test(s) ? s : `${s}。`);
  }

  function renderEntityBriefSection(id) {
    const body = document.getElementById('panelBody');
    if (!body) return;
    const old = body.querySelector('.ent-brief-section');
    if (old) old.remove();
    if (!id) return;
    const ent = allById.get(id);
    if (!ent || ent._kind !== 'entity') return;
    const cps = (D.entity_briefs || []).filter(cp => cp && cp.entity === id
      && typeof cp.ch === 'number').sort((a, b) => a.ch - b.ch);
    if (!cps.length) return;  // 无生平概要：保留原有「境界轨迹 + 关系」

    const section = briefEl('details', 'ent-fold ent-brief-section');
    section.dataset.entFold = 'briefs';
    const sum = briefEl('summary', 'ent-fold-sum');
    sum.append(briefEl('span', 'ent-fold-title', '生平'));
    sum.append(briefEl('span', 'ent-fold-n', `· ${cps.length} 条`));
    section.append(sum);
    section.open = cps.length <= ENT_FOLD_LIMITS.briefs;

    const tl = briefEl('div', cps.length > 1 ? 'ent-brief-tl' : 'ent-brief-tl ent-brief-tl-single');
    cps.forEach(cp => {
      const stage = briefEl('div', 'ent-brief-stage');
      stage.append(briefEl('div', 'ent-brief-stage-range',
        briefRangeText(briefStageRange(cp, ent))));
      const stageBody = briefEl('div', 'ent-brief-stage-body');
      briefParagraphs(cp.summary).forEach(text => {
        stageBody.append(briefEl('p', 'ent-brief-stage-sum', text));
      });
      stage.append(stageBody);
      tl.append(stage);
    });
    section.append(tl);

    const attrsSec = body.querySelector('.ent-attrs');
    const relSec = body.querySelector('.ent-rel-section');
    if (attrsSec && attrsSec.parentNode) {
      attrsSec.parentNode.insertBefore(section, attrsSec.nextSibling);
    } else if (relSec && relSec.parentNode) {
      relSec.parentNode.insertBefore(section, relSec);
    } else {
      body.append(section);
    }
  }

  // 包装 cutForReader：只留 ch <= cutoff 的检查点（与 cutoff.py 同口径），并按检查点改简介
  const entBriefBaseCut = cutForReader;
  cutForReader = function(full, cutoff) {
    const out = entBriefBaseCut(full, cutoff);
    if (full && Array.isArray(full.entity_briefs)) {
      const c = Math.max(1, Math.min(cutoff, maxChapter(full)));
      out.entity_briefs = cutBriefsForReader(full.entity_briefs, c);
      applyBriefDesc(out, full.entity_briefs, c);
    }
    return out;
  };
  if (FULL_D && Array.isArray(FULL_D.entity_briefs) && D) {
    D.entity_briefs = cutBriefsForReader(FULL_D.entity_briefs, CUTOFF);
    applyBriefDesc(D, FULL_D.entity_briefs, CUTOFF);
    // 单文件形态的索引在基础模块已按未套用概要的 D 建过，回写后重建索引。
    rebuildIndexes();
  }

  // 实体面板可能打开的视图按 entities 依赖顺带加载 entity_briefs；基础 VIEW_DOMAINS 字面块不动。
  Object.keys(VIEW_DOMAINS).forEach(v => {
    const arr = VIEW_DOMAINS[v];
    if (arr.indexOf('entities') !== -1 && arr.indexOf('entity_briefs') === -1) {
      arr.push('entity_briefs');
    }
  });

  let entBriefSliceLoading = false;
  function ensureEntBriefsLoaded() {
    if (!window.ATLAS_LAZY || loadedDomains.has('entity_briefs') || entBriefSliceLoading) return;
    entBriefSliceLoading = true;
    loadSliceScript('entity_briefs').then(() => {
      mergeDomain('entity_briefs');
      D = cutForReader(FULL_D, CUTOFF);
      window.ATLAS_DATA = D;
      rebuildIndexes();
      resetSearchIndex();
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
