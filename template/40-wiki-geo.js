/* Novel Atlas viewer · 百科与地点志
   职责：百科分页 / 地点树 / 地点详情 */
  /* ================= 百科 ================= */
  // 分页：每页条数可选，默认 5；每个列表按 attr 各自记（仅本次浏览，不写 localStorage）
  const PAGER_SIZES = [5, 10, 20, 30, 50];
  const DEFAULT_PAGE_SIZE = 5;
  const pagerSizes = {};
  function pageSizeOf(attr) {
    return pagerSizes[attr] || DEFAULT_PAGE_SIZE;
  }
  const wikiPages = { wchar: 0, wother: 0, wplace: 0, wconcept: 0 };
  let wikiTab = 'character';

  // 分页片段：百科 / 战力 / 节奏 / 境界 / 伏笔复用，放在模块作用域。
  // onSizeChange：切换每页条数后由调用方重置页码并重渲染。
  function pagerEl(total, page, size, attr, onSizeChange) {
    const pages = Math.max(1, Math.ceil(total / size));
    // total ≤ 最小档位时无论选哪档都只有 1 页，不出分页条；否则即使当前 1 页也保留，
    // 让用户能把选大的档位调回来（否则分页条连同选择器一起消失）。
    if (total <= PAGER_SIZES[0]) return null;
    page = Math.min(Math.max(page, 0), pages - 1);
    let start = Math.max(0, page - 2);
    let end = Math.min(pages, start + 5);
    if (end - start < 5) start = Math.max(0, end - 5);

    const pager = cloneTpl('tpl-pager').firstElementChild;
    const prev = pager.querySelector('.pager-prev');
    const next = pager.querySelector('.pager-next');
    const first = pager.querySelector('.pager-first');
    const last = pager.querySelector('.pager-last');
    const gaps = pager.querySelectorAll('.pager-gap');
    const nums = pager.querySelector('.pager-nums');

    prev.dataset[attr] = page - 1;
    prev.disabled = page === 0;
    next.dataset[attr] = page + 1;
    next.disabled = page >= pages - 1;
    first.dataset[attr] = 0;
    if (start <= 0) { first.remove(); gaps[0].remove(); }
    if (end >= pages) { last.remove(); gaps[1].remove(); }
    else {
      last.dataset[attr] = pages - 1;
      last.textContent = pages;
    }

    for (let i = start; i < end; i++) {
      const b = tplEl('tpl-pager-num');
      b.dataset[attr] = i;
      b.textContent = i + 1;
      if (i === page) b.classList.add('on');
      nums.append(b);
    }
    pager.querySelector('.pager-total').textContent = `共 ${total} 条`;
    const sizeSel = document.createElement('select');
    sizeSel.className = 'pager-size';
    sizeSel.setAttribute('aria-label', '每页展示条数');
    PAGER_SIZES.forEach(n => {
      const opt = document.createElement('option');
      opt.value = String(n);
      opt.textContent = `每页 ${n} 条`;
      sizeSel.append(opt);
    });
    sizeSel.value = String(size);
    sizeSel.addEventListener('change', () => {
      pagerSizes[attr] = +sizeSel.value;
      if (typeof onSizeChange === 'function') onSizeChange();
    });
    pager.append(sizeSel);
    return pager;
  }

  /* 百科左侧类型图标：四类实体用模板线稿，地点/设定/境界用雪碧图通用图标 */
  function wikiTypeIcon(kind) {
    if (kind === 'place' || kind === 'concept' || kind === 'realm') {
      const sym = { place: 'i-geo', concept: 'i-wiki', realm: 'i-realms' }[kind];
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('class', 'ic');
      svg.setAttribute('aria-hidden', 'true');
      const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
      use.setAttribute('href', '#' + sym);
      svg.append(use);
      return svg;
    }
    return entityIcon(kind, 'entity-icon-wk') || entityIcon('item', 'entity-icon-wk');
  }

  function renderWiki() {
    const scrollTop = views.wiki.scrollTop;
    const chars = D.entities.filter(e => e.type === 'character');
    const others = D.entities.filter(e => e.type !== 'character');
    const secs = [
      { key: 'character', title: '角色', items: chars, total: chars.length, attr: 'wchar', showType: false },
      { key: 'other', title: '势力 / 器物 / 妖兽', items: others, total: others.length, attr: 'wother', showType: true },
      {
        key: 'realm', title: '境界体系', total: REALMS.length, showType: false,
        items: REALMS.map(r => ({ id: r.id, type: 'realm', first_ch: r.first_ch,
          name: r.kind === 'technique_tier' ? `${r.name}（功法层级）` : r.name,
          desc: r.desc }))
      },
      { key: 'place', title: '地点', items: D.places, total: D.places.length, attr: 'wplace', showType: false },
      { key: 'concept', title: '设定', items: D.concepts, total: D.concepts.length, attr: 'wconcept', showType: false }
    ];
    // 页码按当前数据量夹紧；切换进度后不会停在超出范围的页
    secs.forEach(s => {
      if (!s.attr) return;
      s.page = Math.min(wikiPages[s.attr],
        Math.max(1, Math.ceil(s.total / pageSizeOf(s.attr))) - 1);
      wikiPages[s.attr] = s.page;
    });

    // 当前分类还没有内容时（如实体尚未载入）临时落到第一个有内容的分类；
    // 不覆盖 wikiTab，数据到位后仍回到用户/默认选择的分类
    const active = secs.find(s => s.key === wikiTab && s.total)
      || secs.find(s => s.total) || secs[0];

    views.wiki.replaceChildren();

    // 卷题：真实 h2，与其它内页同一套题签样式
    const pageTitle = document.createElement('h2');
    pageTitle.className = 'view-title';
    pageTitle.textContent = '百科';
    views.wiki.append(pageTitle);

    // 分类切换条：贴在页顶，滚动时保持可见
    const tabs = document.createElement('div');
    tabs.className = 'wiki-tabs';
    secs.forEach(s => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'wiki-tab' + (s.key === active.key ? ' on' : '');
      b.dataset.wikiTab = s.key;
      b.disabled = !s.total;
      b.append(s.title);
      const n = document.createElement('span');
      n.className = 'n';
      n.textContent = s.total;
      b.append(n);
      tabs.append(b);
    });
    views.wiki.append(tabs);

    const frag = cloneTpl('tpl-wiki-section');
    frag.querySelector('.wt').textContent = active.title;
    const pageSize = active.attr ? pageSizeOf(active.attr) : 0;
    frag.querySelector('h2 .n').textContent = `${active.total} 条` + (active.attr
      ? ` · 第 ${active.page + 1} / ${Math.max(1, Math.ceil(active.total / pageSize))} 页` : '');
    const grid = frag.querySelector('.grid');
    const items = active.attr
      ? active.items.slice(active.page * pageSize, (active.page + 1) * pageSize)
      : active.items;
    items.forEach(it => {
      const card = tplEl('tpl-wiki-card');
      card.dataset.id = it.id;
      const kind = it.type || (active.key === 'place' ? 'place'
        : active.key === 'realm' ? 'realm'
          : active.key === 'concept' ? 'concept' : 'character');
      const icHost = card.querySelector('.wk-ic');
      const ic = wikiTypeIcon(kind);
      if (ic) icHost.append(ic);
      else icHost.remove();
      const typeEl = card.querySelector('.card-type');
      if (active.showType && it.type) {
        typeEl.querySelector('.card-type-name').textContent = TYPE_NAME[it.type] || it.type;
      } else typeEl.remove();
      const nameEl = card.querySelector('.n');
      nameEl.textContent = String(it.name || '');
      if (typeof it.first_ch === 'number' && it.first_ch > 0) {
        const chTag = document.createElement('span');
        chTag.className = 'wk-ch';
        chTag.textContent = `第 ${it.first_ch} 章`;
        nameEl.append(chTag);
      }
      const descEl = card.querySelector('.d');
      descEl.textContent = (it.desc || '').slice(0, 64);
      const badge = textSafetyBadge(it);
      if (badge) descEl.append(badge);
      grid.append(card);
    });
    if (active.attr) {
      const pager = pagerEl(active.total, active.page, pageSize, active.attr, () => {
        wikiPages[active.attr] = 0;
        renderWiki();
        views.wiki.scrollTop = 0;
      });
      if (pager) frag.querySelector('.pager-host').append(pager);
    }
    views.wiki.append(frag);

    tabs.querySelectorAll('[data-wiki-tab]').forEach(b => {
      b.addEventListener('click', () => {
        if (b.disabled || b.dataset.wikiTab === wikiTab) return;
        wikiTab = b.dataset.wikiTab;
        renderWiki();
        views.wiki.scrollTop = 0;
      });
    });
    if (active.attr) {
      views.wiki.querySelectorAll(`[data-${active.attr}]`).forEach(b => {
        if (b.disabled) return;
        b.addEventListener('click', () => {
          wikiPages[active.attr] = +b.dataset[active.attr];
          renderWiki();
          views.wiki.scrollTop = 0;
        });
      });
    }
    views.wiki.querySelectorAll('[data-id]').forEach(c => {
      c.addEventListener('click', () => {
        const id = c.dataset.id;
        const rec = allById.get(id);
        if (rec && rec._kind === 'entity') {
          // 留在当前视图打开实体详情抽屉；切图谱是用户自己的动作（bug #82）
          select(id);
        } else if (rec && rec._kind === 'place') {
          openPlace(id);
        } else if (rec) {
          renderLite(rec);
        } else {
          const r = REALMS.find(x => x.id === id);
          if (r) renderLite({ _kind: 'concept', name: r.name, desc: r.desc, first_ch: r.first_ch });
        }
      });
    });
    views.wiki.scrollTop = scrollTop;
  }

  /* ================= 地点志 ================= */
  /** 默认选中：子树最大的根地点；不依赖任何具体书名或地点 id */
  function defaultGeoPlaceId() {
    let best = placeRoots[0] || null, bestN = -1;
    placeRoots.forEach(root => {
      let n = 0;
      const stack = [root];
      while (stack.length) {
        const x = stack.pop(); n++;
        (placeChildren.get(x.id) || []).forEach(k => stack.push(k));
      }
      if (n > bestN) { bestN = n; best = root; }
    });
    return best ? best.id : '';
  }
  let geoSelected = defaultGeoPlaceId();
  const geoExpanded = new Set([...placeChildren.keys()]);

  // 懒加载 places 后，默认选中项与展开集合必须按新树重建；否则地点志打开是空的。
  function refreshGeoState() {
    geoSelected = defaultGeoPlaceId();
    geoExpanded.clear();
    [...placeChildren.keys()].forEach(k => geoExpanded.add(k));
  }

  function placeOwnerText(p, short) {
    const info = placeOwnerInfo(p);
    if (info.disputed) return short ? '交界' : info.roots.map(o => o.name).join(' / ');
    if (info.special) return info.special;
    if (!info.roots.length) return '未归属';
    const root = info.roots[0];
    if (info.direct && info.direct.id !== root.id) return short ? info.direct.name : root.name + ' · ' + info.direct.name + '辖';
    return root.name;
  }

  function ownerBadgeNodes(info) {
    const out = info.roots.map(o => {
      const b = tplEl('tpl-geo-owner-badge');
      b.textContent = o.name;
      b.dataset.org = o.id;
      return b;
    });
    if (info.disputed) {
      const s = tplEl('tpl-geo-warn-badge');
      s.textContent = '交界 · 双方主张';
      out.push(s);
    }
    if (info.special) {
      const s = tplEl('tpl-geo-warn-badge');
      s.textContent = info.special;
      out.push(s);
    }
    if (!out.length) {
      const s = tplEl('tpl-geo-empty-span');
      s.textContent = '未标注势力归属';
      out.push(s);
    }
    return out;
  }

  function geoRowNodes(p, depth) {
    const kids = placeChildren.get(p.id) || [];
    const st = placeStage(p);
    const info = placeOwnerInfo(p);
    const row = tplEl('tpl-geo-row');
    row.dataset.place = p.id;
    if (p.id === geoSelected) row.classList.add('on');
    row.style.paddingLeft = (11 + depth * 18) + 'px';
    const toggle = row.querySelector('.geo-toggle');
    toggle.dataset.toggle = p.id;
    if (!kids.length) toggle.classList.add('leaf');
    toggle.textContent = geoExpanded.has(p.id) ? '−' : '+';
    row.querySelector('.geo-dot').style.background = st.color;
    row.querySelector('.geo-name').title = p.name;
    row.querySelector('.geo-lv').classList.add('l' + placeLevel(p));
    row.querySelector('.geo-lv').textContent = 'L' + placeLevel(p);
    row.querySelector('.geo-name-text').textContent = p.name;
    row.querySelector('.geo-ch').textContent = p.first_ch ? '第' + p.first_ch + '章' : '—';
    const ownerEl = row.querySelector('.geo-owner');
    if (info.roots.length || info.special) ownerEl.classList.add('owned');
    ownerEl.title = placeOwnerText(p);
    ownerEl.textContent = placeOwnerText(p, true);
    const out = [row];
    if (geoExpanded.has(p.id)) kids.forEach(k => out.push(...geoRowNodes(k, depth + 1)));
    return out;
  }

  function placeChipEl(x) {
    const b = tplEl('tpl-geo-chip');
    b.dataset.jump = x.id;
    b.querySelector('.geo-chip-name').textContent = x.name;
    const ch = b.querySelector('.geo-chip-ch');
    ch.textContent = `第${x.first_ch || '—'}章`;
    return b;
  }

  /* 地点详情插画：按 level 与地名通名取通用件（书无关，不做具体地名映射）。 */
  const GEO_ARCH_ASSETS = ['arch_sect_gate_01', 'arch_cave_01', 'arch_village_01', 'arch_city_wall_01', 'arch_pass_01'];
  function geoArtAsset(p) {
    const lv = placeLevel(p);
    if (lv <= 1) return p && p.virtual ? 'terrain_far_02' : 'terrain_peak_01';
    const name = String((p && p.name) || '');
    if (/洞|窟|谷|秘境|遗迹|墓/.test(name)) return 'arch_cave_01';
    if (/关|隘|渡|口|峡/.test(name)) return 'arch_pass_01';
    if (/村|庄|集|镇|坊|寨|店/.test(name)) return 'arch_village_01';
    if (/城|国|京|都|府|州/.test(name)) return 'arch_city_wall_01';
    if (/宗|门|派|宫|殿|阁|楼|观|寺|山|峰/.test(name)) return 'arch_sect_gate_01';
    let h = 0;
    const key = String((p && p.id) || name);
    for (let i = 0; i < key.length; i++) h = (Math.imul(h, 31) + key.charCodeAt(i)) >>> 0;
    return GEO_ARCH_ASSETS[h % GEO_ARCH_ASSETS.length];
  }

  function fillGeoDetail(host, p) {
    const info = placeOwnerInfo(p);
    const kids = placeChildren.get(p.id) || [];
    const path = placePath(p);
    const first = chapterByCh.get(p.first_ch);
    const matches = CHAPTERS.filter(c =>
      [c.title, c.summary, c.hook].filter(Boolean).join(' ').includes(p.name));
    const evs = [];
    if (first) evs.push({ c: first, tag: '首现' });
    matches.forEach(c => {
      if (c.ch !== (first && first.ch) && evs.length < 5) evs.push({ c, tag: '点名' });
    });

    const people = D.entities.filter(e => e.type === 'character' &&
      ([e.desc, ...(e.aliases || [])].filter(Boolean).join(' ').includes(p.name)));
    const sameGroup = info.roots.length
      ? D.entities.filter(e => e.type === 'character' && info.roots.some(o => e.group === o.group))
        .sort((a, b) => (deg.get(b.id) || 0) - (deg.get(a.id) || 0)).slice(0, 7)
      : [];
    const orgRoots = info.roots.slice(0, 2);
    const seenSib = new Set();
    const allSameOwnerPlaces = orgRoots.length
      ? PLACES.filter(x => {
          if (x.id === p.id) return false;
          const xi = placeOwnerInfo(x);
          if (!xi.roots.some(r => orgRoots.some(o => o.id === r.id))) return false;
          if (seenSib.has(x.id)) return false;
          seenSib.add(x.id);
          return true;
        })
      : [];
    const sameOwnerPlaces = allSameOwnerPlaces.slice(0, 12);

    const attrs = Object.entries(p.attrs || {});
    const frag = cloneTpl('tpl-geo-detail');
    const art = frag.querySelector('.geo-art');
    if (art) {
      const src = atlasAssetSrc(geoArtAsset(p));
      if (src) {
        const img = document.createElement('img');
        img.src = src;
        img.alt = '';
        img.decoding = 'async';
        art.append(img);
      }
      const seal = document.createElement('b');
      seal.className = 'geo-art-lv l' + placeLevel(p);
      seal.textContent = 'L' + placeLevel(p);
      art.append(seal);
    }
    frag.querySelector('.geo-detail-title').textContent = p.name;
    frag.querySelector('.geo-meta').textContent =
      `${placeGeoTag(p)} · 第 ${p.first_ch || '—'} 章首现${p.virtual ? ' · 地理分支容器' : ''}`;
    const badges = frag.querySelector('.geo-badges');
    badges.prepend(...ownerBadgeNodes(info));
    badges.querySelector('.geo-child-count').textContent = `${kids.length} 个下级地点`;
    const descEl = frag.querySelector('.geo-desc');
    descEl.textContent = p.desc || '暂无档案描述。';
    const descBadge = textSafetyBadge(p);
    if (descBadge) descEl.append(descBadge);

    const kv = frag.querySelector('.geo-kv');
    const pathHost = kv.querySelector('.geo-path');
    if (path.length) {
      path.forEach((x, i) => {
        if (i) pathHost.append(document.createTextNode(' › '));
        const b = tplEl('tpl-geo-path-btn');
        b.dataset.jump = x.id;
        b.querySelector('.geo-path-lv').textContent = 'L' + placeLevel(x);
        b.querySelector('span').textContent = x.name;
        pathHost.append(b);
      });
    } else pathHost.textContent = '—';
    attrs.forEach(([k, v]) => {
      const pair = cloneTpl('tpl-geo-kv-attr');
      pair.querySelector('.k').textContent = k;
      pair.querySelector('.v').textContent = v;
      kv.append(pair);
    });

    const kidsHost = frag.querySelector('.geo-kids');
    if (kids.length) kids.forEach(k => kidsHost.append(placeChipEl(k)));
    else {
      const empty = tplEl('tpl-geo-empty-span');
      empty.textContent = '无下级地点记录';
      kidsHost.append(empty);
    }

    const orgHost = frag.querySelector('.geo-orgs');
    if (orgRoots.length) {
      orgRoots.forEach(o => {
        const card = tplEl('tpl-geo-org-card');
        card.querySelector('b').textContent = o.name;
        card.querySelector('.geo-org-desc').textContent =
          (o.desc || '暂无势力档案描述。').slice(0, 120);
        card.querySelector('.geo-org-link').dataset.org = o.id;
        orgHost.append(card);
      });
    } else {
      const card = tplEl('tpl-geo-org-card');
      card.classList.add('gap');
      card.querySelector('b').textContent = info.special || '数据缺口';
      card.querySelector('.geo-org-desc').textContent = info.special
        ? '没有单一势力归属，按原文的共管/公共区域处理；不强行挂到某一方。'
        : '只有行政/地理 parent，没有可核实的势力归属；保留为空，不猜。';
      card.querySelector('.geo-org-link').remove();
      orgHost.append(card);
    }

    const sameHost = frag.querySelector('.geo-same-owner');
    if (sameOwnerPlaces.length) {
      sameHost.querySelector('.geo-sec-title').textContent =
        `同势力其他据点（${allSameOwnerPlaces.length}${allSameOwnerPlaces.length > 12 ? '，显示前 12' : ''}）`;
      const chipRow = sameHost.querySelector('.geo-chip-row');
      sameOwnerPlaces.forEach(x => chipRow.append(placeChipEl(x)));
    } else sameHost.remove();

    const evHost = frag.querySelector('.geo-evidence');
    if (evs.length) {
      evs.forEach(({ c, tag }) => {
        const row = tplEl('tpl-geo-ev-row');
        row.dataset.ch = c.ch;
        row.querySelector('.geo-ev-ch-no').textContent = String(c.ch);
        const tagEl = row.querySelector('.geo-ev-tag');
        tagEl.textContent = tag;
        row.querySelector('.geo-ev-body b').textContent = c.title;
        row.querySelector('.geo-ev-summary').textContent =
          ' · ' + (c.summary || '').slice(0, 82);
        evHost.append(row);
      });
    } else {
      const empty = tplEl('tpl-geo-ev-empty');
      empty.textContent = '章节摘要没有直接点名此地；目前只有首现章记录，没有可附会的事件。';
      evHost.append(empty);
    }

    const peopleHost = frag.querySelector('.geo-people');
    const peopleList = people.length ? people.slice(0, 7) : sameGroup;
    if (peopleList.length) {
      peopleList.forEach(e => {
        const b = tplEl('tpl-geo-chip-ent');
        b.dataset.ent = e.id;
        const nameEl = b.querySelector('.geo-chip-name');
        const ic = entityIcon(e.type, 'entity-icon-sm');
        if (ic) b.insertBefore(ic, nameEl);
        nameEl.textContent = e.name;
        peopleHost.append(b);
      });
    } else {
      const empty = tplEl('tpl-geo-empty-span');
      empty.textContent = '档案里没有直接提到此地的人物。';
      peopleHost.append(empty);
    }
    frag.querySelector('.geo-people-note').textContent = people.length
      ? '按人物简介直接提到地名匹配；不等于此人在该地登场。'
      : sameGroup.length
        ? '这里没有直接点名的人物；上面是同势力人物（按档案归属列出，不等于在场）。'
        : '';

    host.replaceChildren(frag);
  }

  function renderGeo() {
    if (!geoSelected || !placeById.has(geoSelected)) geoSelected = defaultGeoPlaceId();
    const scrollTop = views.geo.scrollTop;
    const p = placeById.get(geoSelected);
    const counts = GEO_STAGES.map(s => ({
      ...s, count: PLACES.filter(x => placeStage(x).label === s.label).length
    }));
    views.geo.replaceChildren(cloneTpl('tpl-geo-page'));
    views.geo.querySelector('.geo-note-real').textContent = String(placeRealCount());
    views.geo.querySelector('.geo-note-virtual').textContent = String(PLACES.length - placeRealCount());
    views.geo.querySelector('.geo-note-stages').textContent = String(GEO_STAGES.length);

    const strip = views.geo.querySelector('.geo-stage-strip');
    counts.forEach(s => {
      const chip = tplEl('tpl-geo-stage-chip');
      chip.querySelector('i').style.background = s.color;
      chip.querySelector('b').textContent = s.label;
      chip.querySelector('span').textContent = `${s.count} 处 · ${s.note}`;
      strip.append(chip);
    });

    views.geo.querySelector('.geo-tree-head span').textContent =
      `${placeRealCount()} 个地点 · ${placeRoots.length} 个 L1 容器`;
    const tree = views.geo.querySelector('.geo-tree');
    placeRoots.forEach(root => {
      geoRowNodes(root, 0).forEach(n => tree.append(n));
    });

    const detail = views.geo.querySelector('.geo-detail');
    if (p) fillGeoDetail(detail, p);
    else detail.textContent = '没有地点数据。';

    views.geo.querySelectorAll('[data-toggle]').forEach(b => b.addEventListener('click', e => {
      e.stopPropagation();
      const id = b.dataset.toggle;
      if (geoExpanded.has(id)) geoExpanded.delete(id); else geoExpanded.add(id);
      renderGeo();
    }));
    views.geo.querySelectorAll('[data-place]').forEach(row => row.addEventListener('click', () => {
      geoSelected = row.dataset.place;
      renderGeo();
    }));
    views.geo.querySelectorAll('[data-jump]').forEach(b => b.addEventListener('click', e => {
      e.stopPropagation();
      const id = b.dataset.jump;
      if (!placeById.has(id)) return;
      geoSelected = id;
      renderGeo();
      const row = views.geo.querySelector(`[data-place="${id}"]`);
      if (row) row.scrollIntoView({ block: 'center' });
    }));
    views.geo.querySelectorAll('[data-ent]').forEach(b => b.addEventListener('click', e => {
      e.stopPropagation();
      setView('graph');
      select(b.dataset.ent, { center: true });
    }));
    views.geo.querySelectorAll('[data-org]').forEach(b => b.addEventListener('click', e => {
      e.stopPropagation();
      const o = byId.get(b.dataset.org);
      if (o) renderLite(o);
    }));
    views.geo.querySelectorAll('[data-ch]').forEach(row => row.addEventListener('click', () => {
      const c = chapterByCh.get(+row.dataset.ch);
      if (c) showChapter(c);
    }));
    views.geo.scrollTop = scrollTop;
  }

  function openPlace(id) {
    if (!placeById.has(id)) return;
    geoSelected = id;
    setView('geo');
  }

