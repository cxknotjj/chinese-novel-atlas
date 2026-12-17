/* Novel Atlas viewer · 图鉴（可选功能模块：只有书声明了 collections.json 才注入）
   职责：顶层「图鉴」视图的注册、渲染与首页入口；不改基础模板，无声明书的页面逐字节不变。 */
  const collectionsRoot = document.getElementById('collections');
  if (collectionsRoot) {
    const COLLECTION_KIND_LABEL = {
      worldview: '世界观', golden_finger: '金手指', technique: '功法',
      item_grade: '品阶', organization_rule: '组织规则', prophecy: '预言'
    };
    const collectionState = {};
    function collectionStateOf(cid) {
      if (!collectionState[cid]) collectionState[cid] = { sort: 'first_ch', type: 'all', fields: {}, page: 0 };
      return collectionState[cid];
    }
    function collectionList() {
      return Array.isArray(D.collections) ? D.collections : [];
    }
    function collectionMembers(c) {
      const out = [];
      (D.entities || []).forEach(e => {
        if ((e.collection || []).includes(c.id) && (c.entity_types || []).includes(e.type)) {
          out.push({ item: e, kind: 'entity', source: 'e:' + e.type, typeLabel: TYPE_NAME[e.type] || e.type });
        }
      });
      (D.concepts || []).forEach(x => {
        if ((x.collection || []).includes(c.id) && (c.concept_kinds || []).includes(x.kind)) {
          out.push({ item: x, kind: 'concept', source: 'c:' + x.kind, typeLabel: COLLECTION_KIND_LABEL[x.kind] || x.kind });
        }
      });
      return out;
    }
    function collectionVisibleCount(c) { return collectionMembers(c).length; }
    function sortCollectionRows(rows, c, sortKey) {
      const field = (c.fields || []).find(f => f.key === sortKey);
      const key = field ? sortKey : 'first_ch';
      const nameCmp = (a, b) => String(a.item.name || '').localeCompare(String(b.item.name || ''), 'zh');
      const firstCmp = (a, b) => {
        const av = typeof a.item.first_ch === 'number' ? a.item.first_ch : Infinity;
        const bv = typeof b.item.first_ch === 'number' ? b.item.first_ch : Infinity;
        return av - bv;
      };
      const valOf = row => (row.item.attrs || {})[key];
      return rows.slice().sort((a, b) => {
        let d = 0;
        if (key === 'first_ch') {
          d = firstCmp(a, b);
        } else if (field.type === 'enum') {
          const order = field.values || [];
          const ai = order.indexOf(valOf(a)), bi = order.indexOf(valOf(b));
          d = (ai < 0 ? order.length : ai) - (bi < 0 ? order.length : bi);
        } else if (field.type === 'number') {
          const av = typeof valOf(a) === 'number' ? valOf(a) : Infinity;
          const bv = typeof valOf(b) === 'number' ? valOf(b) : Infinity;
          d = av - bv;
        } else {
          const av = valOf(a), bv = valOf(b);
          const am = av == null || av === '', bm = bv == null || bv === '';
          d = am !== bm ? (am ? 1 : -1)
            : String(av == null ? '' : av).localeCompare(String(bv == null ? '' : bv), 'zh');
        }
        return d || firstCmp(a, b) || nameCmp(a, b);
      });
    }
    function filterCollectionRows(rows, c, state) {
      return rows.filter(row => {
        if (state.type !== 'all' && row.source !== state.type) return false;
        for (const f of (c.fields || [])) {
          if (f.type !== 'enum') continue;
          const want = state.fields[f.key];
          if (!want || want === 'all') continue;
          const v = (row.item.attrs || {})[f.key];
          if (String(v == null ? '' : v) !== want) return false;
        }
        return true;
      });
    }
    function collectionOption(label, value, selected) {
      const opt = document.createElement('option');
      opt.value = value;
      opt.textContent = label;
      if (selected) opt.selected = true;
      return opt;
    }
    function renderCollections() {
      const host = collectionsRoot;
      if (!host) return;
      const cols = collectionList();
      host.replaceChildren();
      if (!cols.length) return;
      const visible = cols.filter(c => collectionVisibleCount(c) > 0);
      host.append(cloneTpl('tpl-collections-page'));
      const tabsHost = host.querySelector('.collection-tabs');
      const grid = host.querySelector('.collection-grid');
      const bar = host.querySelector('.collection-bar');
      const empty = host.querySelector('.collection-empty');
      if (!visible.length) {
        tabsHost.remove(); bar.remove(); grid.remove();
        empty.hidden = false;
        empty.textContent = '当前进度下还没有可显示的图鉴：把阅读进度往后拖，或确认图鉴声明与批次标签。';
        return;
      }
      let activeId = host.dataset.activeCollection || '';
      if (!visible.some(c => c.id === activeId)) activeId = visible[0].id;
      host.dataset.activeCollection = activeId;
      const active = visible.find(c => c.id === activeId);
      visible.forEach(c => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'collection-tab' + (c.id === activeId ? ' on' : '');
        b.dataset.collectionTab = c.id;
        b.append(c.name);
        const n = document.createElement('span');
        n.className = 'n';
        n.textContent = String(collectionVisibleCount(c));
        b.append(n);
        b.addEventListener('click', () => {
          if (b.dataset.collectionTab === activeId) return;
          host.dataset.activeCollection = b.dataset.collectionTab;
          renderCollections();
          host.scrollTop = 0;
        });
        tabsHost.append(b);
      });
      const state = collectionStateOf(active.id);
      const allRows = collectionMembers(active);
      let rows = allRows;

      const filtersHost = host.querySelector('.collection-filters');
      const sources = [];
      allRows.forEach(r => {
        if (!sources.some(s => s.value === r.source)) sources.push({ value: r.source, label: r.typeLabel });
      });
      if (sources.length > 1) {
        const sel = document.createElement('select');
        sel.className = 'collection-filter';
        sel.dataset.collectionFilter = 'type';
        sel.setAttribute('aria-label', '按类型筛选');
        sel.append(collectionOption('全部类型', 'all', state.type === 'all'));
        sources.forEach(s => sel.append(collectionOption(s.label, s.value, state.type === s.value)));
        sel.addEventListener('change', () => { state.type = sel.value; state.page = 0; renderCollections(); });
        filtersHost.append(sel);
      } else state.type = 'all';
      (active.fields || []).forEach(f => {
        if (f.type !== 'enum') return;
        const vals = [];
        allRows.forEach(r => {
          const v = (r.item.attrs || {})[f.key];
          if (v != null && v !== '' && !vals.includes(String(v))) vals.push(String(v));
        });
        if (!vals.length) return;
        const order = f.values || [];
        vals.sort((a, b) => {
          const ai = order.indexOf(a), bi = order.indexOf(b);
          return (ai < 0 ? order.length : ai) - (bi < 0 ? order.length : bi);
        });
        const cur = state.fields[f.key] || 'all';
        const sel = document.createElement('select');
        sel.className = 'collection-filter';
        sel.dataset.collectionFilter = 'field:' + f.key;
        sel.setAttribute('aria-label', '按' + f.key + '筛选');
        sel.append(collectionOption('全部' + f.key, 'all', cur === 'all'));
        vals.forEach(v => sel.append(collectionOption(v, v, cur === v)));
        sel.addEventListener('change', () => { state.fields[f.key] = sel.value; state.page = 0; renderCollections(); });
        filtersHost.append(sel);
      });

      if (state.sort !== 'first_ch' && !(active.fields || []).some(f => f.key === state.sort)) {
        state.sort = 'first_ch';
      }
      rows = filterCollectionRows(allRows, active, state);
      rows = sortCollectionRows(rows, active, state.sort);

      const sortSel = host.querySelector('.collection-sort');
      sortSel.append(collectionOption('首现章', 'first_ch', state.sort === 'first_ch'));
      (active.fields || []).forEach(f => {
        sortSel.append(collectionOption('按' + f.key, f.key, state.sort === f.key));
      });
      sortSel.value = state.sort;
      sortSel.addEventListener('change', () => { state.sort = sortSel.value; state.page = 0; renderCollections(); });

      const attr = 'col_' + active.id;
      const size = pageSizeOf(attr);
      const total = rows.length;
      const pages = Math.max(1, Math.ceil(total / size));
      state.page = Math.min(Math.max(state.page, 0), pages - 1);
      const pageRows = rows.slice(state.page * size, (state.page + 1) * size);
      host.querySelector('.collection-count').textContent =
        `${active.name} · ${total} 条` + (total ? ` · 第 ${state.page + 1} / ${pages} 页` : '');
      pageRows.forEach(row => {
        const card = tplEl('tpl-collection-card');
        card.dataset.id = row.item.id;
        card.querySelector('.cc-name').textContent = row.item.name || '未命名';
        card.querySelector('.cc-type').textContent = row.typeLabel;
        const desc = card.querySelector('.cc-desc');
        desc.textContent = (row.item.desc || '').slice(0, 72);
        const badge = textSafetyBadge(row.item);
        if (badge) desc.append(badge);
        const fieldsHost = card.querySelector('.cc-fields');
        (active.fields || []).forEach(f => {
          const val = (row.item.attrs || {})[f.key];
          if (val == null || val === '') return;
          const wrap = document.createElement('div');
          wrap.className = 'cc-field';
          const dt = document.createElement('dt');
          dt.textContent = f.key;
          const dd = document.createElement('dd');
          dd.textContent = String(val);
          wrap.append(dt, dd);
          fieldsHost.append(wrap);
        });
        card.addEventListener('click', () => {
          if (row.kind === 'entity') {
            setView('graph');
            select(row.item.id, { center: true });
          } else {
            select(row.item.id);
          }
        });
        grid.append(card);
      });
      if (!total) {
        grid.remove();
        empty.hidden = false;
        empty.textContent = '当前筛选条件下没有条目。';
      } else {
        const pager = pagerEl(total, state.page, size, attr, () => {
          state.page = 0;
          renderCollections();
          host.scrollTop = 0;
        });
        if (pager) host.querySelector('.pager-host').append(pager);
        host.querySelectorAll(`[data-${attr}]`).forEach(b => {
          if (b.disabled) return;
          b.addEventListener('click', () => {
            state.page = +b.dataset[attr];
            renderCollections();
            host.scrollTop = 0;
          });
        });
      }
    }
    function decorateCollectionsHome() {
      const home = views.home;
      if (!home) return;
      const cols = collectionList();
      if (!cols.length) return;
      const host = home.querySelector('.home-entries');
      if (!host) return;
      if (host.querySelector('[data-home-view="collections"]')) return;
      const card = tplEl('tpl-home-entry');
      card.dataset.homeView = 'collections';
      const use = card.querySelector('.he-ic use');
      if (use) use.setAttribute('href', '#i-collections');
      card.querySelector('.hc-k').textContent = `${cols.length} 个图鉴`;
      card.querySelector('.hc-v').textContent = '图鉴';
      card.querySelector('.hc-n').textContent = '按书的类别收条目与字段';
      card.addEventListener('click', () => setView('collections'));
      host.append(card);
      const note = home.querySelector('.home-entries-note');
      if (note) {
        const count = host.querySelectorAll('.home-card').length;
        note.textContent = `${count} 个视图，共用同一份世界档案`;
      }
    }
    views.collections = collectionsRoot;
    VIEW_LABEL.collections = '图鉴';
    VIEW_DOMAINS.collections = ['entities', 'concepts'];
    const baseSetView = setView;
    setView = async function (v) {
      await baseSetView(v);
      if (v === 'collections') renderCollections();
      if (v === 'home') decorateCollectionsHome();
    };
  }
