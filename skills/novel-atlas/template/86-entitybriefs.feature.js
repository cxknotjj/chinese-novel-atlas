/* Novel Atlas viewer · 实体按进度简介与生平（可选功能：只有 atlas 有非空 entity_briefs 才注入）
   职责：扩展 cutForReader 裁剪 entity_briefs、在实体面板按角色真实活跃区间渲染人物小传、
   按需懒加载切片；不改基础模板文件，无 entity_briefs 的书页面输出与启用前逐字节一致。 */

/* BRIEF_PURE_BEGIN */
  function cutBriefsForReader(list, c) {
    return (list || []).filter(cp => cp && cp.ch <= c);
  }
/* BRIEF_PURE_END */

  function briefEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function briefSpanText(ent) {
    const first = Number(ent && ent.first_ch);
    if (!Number.isFinite(first)) return '';
    const last = Number(ent && ent.last_ch);
    if (Number.isFinite(last) && last > first) return `活跃于第 ${first}–${last} 章`;
    if (Number.isFinite(last) && last === first) return `仅第 ${first} 章`;
    return `第 ${first} 章登场`;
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
    if (!cps.length) return;  // 无生平概要：保留原有「境界轨迹 + 关系」

    const section = briefEl('section', 'ent-brief-section');
    const title = briefEl('div', 'sec-title ent-brief-title', '生平');
    const spanText = briefSpanText(ent);
    if (spanText) title.append(briefEl('span', 'ent-brief-span', spanText));
    section.append(title);

    const tl = briefEl('div', 'ent-brief-tl');
    cps.forEach(cp => {
      const stage = briefEl('div', 'ent-brief-stage');
      if (cps.length > 1) {
        stage.append(briefEl('div', 'ent-brief-stage-range',
          briefRangeText(briefStageRange(cp, ent))));
      }
      stage.append(briefEl('p', 'ent-brief-stage-sum', cp.summary));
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

  // 包装 cutForReader：只留 ch <= cutoff 的检查点（与 cutoff.py 同口径）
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
