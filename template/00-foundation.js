/* Novel Atlas viewer · 数据、截断、颜色与公共小工具
   职责：FULL_D / D / 阅读进度 / 调色板 / 实体索引 */
  const FULL_D = window.ATLAS_DATA;
  // 首屏 core.js 自带的域；按域加载完成后再往里加。提前声明，顶栏统计也要用。
  const loadedDomains = new Set(['meta', 'realms', 'volumes', 'knowledge']);
  if (!FULL_D) {
    document.body.innerHTML = '<p style="padding:40px">未找到数据文件 data.js</p>';
    return;
  }

  /* ================= 读者进度 ================= */
  function maxChapter(data) {
    return Math.max(
      ...(data.chapters || []).map(c => c.ch),
      ((data.meta.coverage || {}).chapters_done) || 0,
      1
    );
  }
  function titleKey(data) {
    return 'novel-atlas.cutoff.' + (data.meta.title || 'untitled');
  }
  function readCutoff(data) {
    const max = maxChapter(data);
    let value = null;
    try { value = localStorage.getItem(titleKey(data)); } catch (e) {}
    let q = new URLSearchParams(location.search).get('cutoff');
    if (q === null || q === '') {
      // 兼容 #cutoff-349 / #cutoff=349 这类旧地址
      const m = String(location.hash || '').match(/cutoff[-=](\d+)/);
      if (m) q = m[1];
    }
    if (q !== null && q !== '') value = Number(q);
    value = Number(value);
    if (!Number.isFinite(value) || value <= 0) value = max;
    return Math.max(1, Math.min(Math.round(value), max));
  }
  /* 按章取安全简介：desc_by_ch / attrs_by_ch 优先；老数据标 unbounded 由 UI 打标 */
  function textAt(item, field, c) {
    const by = item[field + '_by_ch'];
    if (by && typeof by === 'object') {
      const keys = Object.keys(by).map(Number)
        .filter(n => Number.isFinite(n) && n > 0).sort((a, b) => a - b);
      if (keys.length && field === 'desc') {
        if (c >= keys[keys.length - 1]) return { value: item.desc, state: 'safe' };
        const hit = keys.filter(n => n <= c);
        if (hit.length) return { value: by[String(hit[hit.length - 1])], state: 'safe' };
        return { value: '', state: 'safe' };
      }
      const hit = keys.filter(n => n <= c);
      if (hit.length) return { value: by[String(hit[hit.length - 1])], state: 'safe' };
    }
    if (field in item) return { value: item[field], state: 'unbounded' };
    return { value: undefined, state: 'safe' };
  }
  /* 首页/顶栏字数：不足一万时保留「字」，避免 712 字被写成 0 万字 */
  function charsParts(n) {
    n = Math.max(0, Math.round(Number(n) || 0));
    return n < 10000
      ? [n.toLocaleString(), ' 字']
      : [(n / 10000).toFixed(0), ' 万字'];
  }
  function formatChars(n) {
    return charsParts(n).join('');
  }

  /* 布局开关：不是剧透文本，替换 attrs 时要保留。
     目前只有这两个键被地图模型当开关读，新增同类字段必须加到这里。 */
  const LAYOUT_ATTR_KEYS = ['mainStamp', 'extent'];
  function safeCopy(item, c) {
    const x = JSON.parse(JSON.stringify(item));
    delete x.desc_safe;
    delete x.attrs_safe;
    if (x._structure_only) return x;
    const flags = {};
    ['desc', 'attrs'].forEach(field => {
      const hit = textAt(item, field, c);
      if (hit.value !== undefined) x[field] = hit.value;
      flags[field] = hit.state;
    });
    if (item.attrs && typeof item.attrs === 'object') {
      const kept = {};
      let has = false;
      LAYOUT_ATTR_KEYS.forEach(k => {
        if (item.attrs[k] !== undefined) { kept[k] = item.attrs[k]; has = true; }
      });
      if (has) {
        const base = (x.attrs && typeof x.attrs === 'object' && !Array.isArray(x.attrs))
          ? x.attrs : {};
        x.attrs = Object.assign({}, base, kept);
      }
    }
    x._text_safety = flags;
    if (x.lore_by_ch && typeof x.lore_by_ch === 'object') {
      x.lore_by_ch = Object.fromEntries(
        Object.entries(x.lore_by_ch).filter(([k]) => Number(k) <= c));
    }
    return x;
  }
  /* 展示序号：族按 first_ch，族内按 rank → path → name。
     只决定「排在页面上第几格」，与语义无关；rank 才是原文事实，任何投影都不改它。 */
  function buildViewIndex(realms, families) {
    const famSeq = {};
    (families || []).slice()
      .sort((a, b) => (((a.first_ch ?? 1e9) - (b.first_ch ?? 1e9))
        || String(a.id || '').localeCompare(String(b.id || ''))))
      .forEach((f, i) => { famSeq[f.id] = i + 1; });
    const ordered = (realms || []).slice().sort((a, b) =>
      (((famSeq[a.family] ?? 99) - (famSeq[b.family] ?? 99))
        || ((a.rank ?? 0) - (b.rank ?? 0))
        || String(a.path || '').localeCompare(String(b.path || ''))
        || String(a.name || '').localeCompare(String(b.name || ''))));
    const out = {};
    ordered.forEach((r, i) => {
      out[r.id] = { order: i + 1, family_seq: famSeq[r.family] || 0, path_seq: 0 };
    });
    return out;
  }

  function realmOrderOf(r, index) {
    const vi = index || {};
    if (vi[r.id]) return vi[r.id].order;
    return typeof r.rank === 'number' ? r.rank : 0;
  }

  function cutForReader(full, cutoff) {
    const copy = JSON.parse(JSON.stringify(full));
    const c = Math.max(1, Math.min(cutoff, maxChapter(full)));
    const meta = full.meta || {};
    const done = (meta.coverage && meta.coverage.chapters_done) || maxChapter(full);
    const visibleEntity = e => typeof e.first_ch === 'number' && e.first_ch > 0 && e.first_ch <= c;
    const entityIds = new Set((full.entities || []).filter(visibleEntity).map(e => e.id));

    copy.entities = (full.entities || []).filter(visibleEntity).map(e => {
      const x = safeCopy(e, c);
      x.power_history = (x.power_history || []).filter(p => typeof p.ch === 'number' && p.ch <= c);
      if (typeof x.last_ch === 'number' && x.last_ch > c) x.last_ch = null;
      return x;
    });
    // 关系的 evidence 不在这里裁：页面不渲染它，也没有泄漏渠道。filter_data 会把
    // 证据全在未来的关系整条去掉（冻结副本要求 evidence 非空），页面照常显示这条关系。
    copy.relations = (full.relations || []).filter(r =>
      typeof r.first_ch !== 'number' || (r.first_ch <= c && entityIds.has(r.s) && entityIds.has(r.t)));
    copy.chapters = (full.chapters || []).filter(ch => ch.ch <= c).map(ch => {
      const x = JSON.parse(JSON.stringify(ch));
      x.battles = (x.battles || []).filter(b => entityIds.has(b.a) && entityIds.has(b.b));
      return x;
    });

    copy.foreshadows = (full.foreshadows || []).filter(f =>
      typeof f.plant_ch === 'number' && f.plant_ch <= c).map(f => {
      const x = JSON.parse(JSON.stringify(f));
      if (typeof x.payoff_ch === 'number' && x.payoff_ch > c) {
        x.payoff_ch = null; x.payoff_evidence = null;
      }
      if (typeof x.last_mention_ch === 'number' && x.last_mention_ch > c) x.last_mention_ch = null;
      // note 按契约放的是回收期的真相（schema：只参与关键词匹配、不渲染）。
      // 页面不渲染它，但搜索与实体面板会拿它做匹配：读者进度没到回收章时去掉，
      // 与 scripts 侧 filter_data 同口径；已读到最新分析章时不算未来，照常保留。
      if (x.payoff_ch == null && c < maxChapter(full)) delete x.note;
      return x;
    });

    copy.knowledge = (full.knowledge || []).filter(k => {
      const truth = typeof k.truth_ch === 'number' ? k.truth_ch : 0;
      const known = typeof k.reader_known_ch === 'number' ? k.reader_known_ch : truth;
      return truth > 0 && truth <= c && known <= c;
    }).map(k => {
      const x = JSON.parse(JSON.stringify(k));
      x.known_by = (x.known_by || []).filter(v =>
        typeof v.ch === 'number' && v.ch <= c && entityIds.has(v.entity));
      return x;
    });

    const placeById = new Map((full.places || []).map(p => [p.id, p]));
    const placeIds = new Set((full.places || []).filter(p =>
      p._structure_only || p.virtual ||
      (typeof p.first_ch === 'number' && p.first_ch > 0 && p.first_ch <= c)).map(p => p.id));
    // 祖先闭包：投影后 parent 必须存在、路径必须落到 L1；补进来的节点不带文字。
    (full.places || []).filter(p => placeIds.has(p.id)).forEach(p => {
      let cur = p;
      const seen = new Set([p.id]);
      while (cur && cur.parent && !placeIds.has(cur.parent) && !seen.has(cur.parent)) {
        seen.add(cur.parent);
        const anc = placeById.get(cur.parent);
        if (!anc) break;
        const stub = JSON.parse(JSON.stringify(anc));
        stub._structure_only = true;
        stub.desc = ''; stub.attrs = {};
        stub._text_safety = { desc: 'hidden', attrs: 'hidden' };
        ['lore', 'lore_by_ch', 'desc_by_ch', 'attrs_by_ch']
          .forEach(k => delete stub[k]);
        copy.places.push(stub);
        placeIds.add(anc.id);
        cur = anc;
      }
    });
    copy.places = copy.places.filter(p => placeIds.has(p.id)).map(p => safeCopy(p, c));
    copy.spatial_relations = (full.spatial_relations || []).filter(r =>
      placeIds.has(r.s) && placeIds.has(r.t) &&
      (typeof r.first_ch !== 'number' || r.first_ch <= c) &&
      (!r.evidence || typeof r.evidence.ch !== 'number' || r.evidence.ch <= c));
    // 与 filter_data 同口径：没有首现章的概念无从判断读者何时可知，不进投影
    copy.concepts = (full.concepts || []).filter(x =>
      typeof x.first_ch === 'number' && x.first_ch > 0 && x.first_ch <= c).map(x => safeCopy(x, c));
    // 境界表同受进度约束：第 20 章不该看到「后面还有三个大境界」。
    // 已读章节的 power_history 若引用了 first_ch 偏晚的境界，只留结构定义。
    const usedRealms = new Set();
    copy.entities.forEach(e => (e.power_history || []).forEach(p => {
      if (p.realm) usedRealms.add(p.realm);
    }));
    copy.realms = (full.realms || []).filter(r =>
      (typeof r.first_ch === 'number' ? r.first_ch : 0) <= c || usedRealms.has(r.id))
      .map(r => {
        const x = safeCopy(r, c);
        if ((typeof r.first_ch === 'number' ? r.first_ch : 0) > c) {
          x._structure_only = true;
          x.desc = ''; x.attrs = {};
          x._text_safety = { desc: 'hidden', attrs: 'hidden' };
        }
        return x;
      });
    // 裁剪后重新算展示序号：rank 是原文事实，投影不许改它，
    // 能动的只有「排在页面上第几格」。
    copy.view_index = buildViewIndex(copy.realms, full.families || []);
    copy.volumes = (full.volumes || []).filter(v =>
      (typeof v.first_ch === 'number' ? v.first_ch : 1) <= c);

    if (copy.map_layout && typeof copy.map_layout === 'object') {
      const ml = copy.map_layout;
      ml.nodes = (ml.nodes || []).filter(n => placeIds.has(n.place));
      ml.regions = (ml.regions || []).filter(r => !r.layer || placeIds.has(r.layer));
      const regionIds = new Set(ml.regions.map(r => r.id));
      ml.routes = (ml.routes || []).filter(r => placeIds.has(r.s) && placeIds.has(r.t));
      if (ml.terrain && typeof ml.terrain === 'object') {
        const keepRegion = x => !x.region || regionIds.has(x.region);
        ml.terrain = {
          ridges: (ml.terrain.ridges || []).filter(keepRegion),
          rivers: (ml.terrain.rivers || []).filter(keepRegion),
          lakes: (ml.terrain.lakes || []).filter(keepRegion)
        };
      }
      if (ml.atlas && typeof ml.atlas === 'object') {
        ml.atlas.stamps = (ml.atlas.stamps || []).filter(s =>
          (!s.attach || placeIds.has(s.attach)) && (!s.layer || placeIds.has(s.layer)));
        if (ml.atlas.markers) {
          ml.atlas.markers = Object.fromEntries(
            Object.entries(ml.atlas.markers).filter(([id]) => placeIds.has(id)));
        }
      }
      // 势力面是叠加层：势力还没登场就不画，控制的地点也只留已读到的（org 为必填）
      ml.political_regions = (ml.political_regions || [])
        .filter(pr => pr && entityIds.has(pr.org))
        .map(pr => {
          if (Array.isArray(pr.places)) pr.places = pr.places.filter(id => placeIds.has(id));
          return pr;
        })
        // 没有手写边界、可见地点又一个不剩时画不出来，与渲染侧的凸包判定一致
        .filter(pr => (Array.isArray(pr.polygon) && pr.polygon.length >= 3) || (pr.places || []).length);
    }

    const evCh = ev => {
      const m = String((ev && ev.coordinate) || '').match(/^ch(\d+)/);
      return m ? Number(m[1]) : null;
    };
    copy.anomalies = (full.anomalies || []).filter(a => {
      const rng = a.chapter_range || [];
      const end = rng.length > 1 ? Number(rng[1]) : Number(rng[0] || 0);
      if (end && end > c) return false;
      return (a.evidence || []).every(e => {
        const ch = evCh(e);
        return ch === null || ch <= c;
      });
    });

    copy._reader = {
      cutoff_ch: c,
      cut: c,
      analyzed_ch: done,
      chapter_max: maxChapter(full),
      total_chapters: meta.chapters || 0,
      analysis_complete: !!(meta.chapters && done >= meta.chapters),
      is_spoiler_safe: c < maxChapter(full)
    };
    return copy;
  }

  // let 而非 const：切换阅读进度时原地换掉，不刷新页面（见 applyCutoff）
  let CUTOFF = readCutoff(FULL_D);
  let D = cutForReader(FULL_D, CUTOFF);
  window.ATLAS_DATA = D;

  /* ================= 数据适配 ================= */
  let CHAPTERS = D.chapters || [];
  let REALMS = (D.realms || []).slice()
    .sort((a, b) => realmOrderOf(a, D.view_index) - realmOrderOf(b, D.view_index));
  let FORESHADOWS = D.foreshadows || [];
  let CURRENT_CH = (D._reader && D._reader.cutoff_ch) || Math.max(
    ...CHAPTERS.map(c => c.ch),
    (D.meta.coverage && D.meta.coverage.chapters_done) || 0,
    1
  );
  // 阈值与 scripts/merge.py、validate.py、export.py 保持一致：
  // 以「已分析到的章数」为跨度基准，下限 50 章。
  // 不能全用全书章数——只拆前 200 章时，2443 章的 15% 是 366，
  // 会让所有坑永远无法触发告警，功能形同失效。
  let FS_SPAN = Math.max(CURRENT_CH, 1);
  let FS_THRESHOLD = Math.max(50, Math.round(FS_SPAN * 0.15));

  // 阵营配色：按出现顺序动态分配，任何书都能用
  const PALETTE = ['#A6314A', '#3D6B7D', '#6B4A7A', '#B8925A', '#5A7A5E',
                   '#7A6A5A', '#7A8A9A', '#9A9488'];
  const GROUP_COLOR = {};
  [...new Set(D.entities.map(e => e.group))].forEach((g, i) => {
    GROUP_COLOR[g] = PALETTE[i % PALETTE.length];
  });
  // 每个境界用不同色相；同境界内再由浅到深表示小阶成长，突破后换色重新变浅。
  const REALM_COLOR = ['#4F7C8A', '#5C8A63', '#B08A4E', '#8C5470',
                       '#A64B45', '#6B6D8F', '#8A6A46', '#4F7F7A'];
  const REL_STYLE = {
    kinship:    { color: '#C9C2B2', width: 1.2, dash: [] },
    marriage:   { color: '#C0A06E', width: 1.8, dash: [] },
    romance:    { color: '#C97A8C', width: 1.6, dash: [5, 4] },
    service:    { color: '#D8D2C4', width: 1.0, dash: [2, 3] },
    mentorship: { color: '#9FB3BC', width: 1.2, dash: [6, 3] },
    alliance:   { color: '#A8B79C', width: 1.3, dash: [] },
    conflict:   { color: '#C25A5A', width: 1.6, dash: [1, 3] },
    social:     { color: '#D5CFC2', width: 0.9, dash: [] }
  };
  const REL_CN = {
    kinship: '血亲', marriage: '婚姻', romance: '情感', service: '主从',
    mentorship: '师承', alliance: '同盟', conflict: '敌对', social: '交游'
  };

  /* 主题色令牌：画布与内联样式不再写死旧版浅色，统一从 CSS 变量读取一次。
     脚本在文档末尾执行、样式在 <head>，此处读到的已是最终主题值。 */
  const CSS_VARS = (() => {
    const cs = getComputedStyle(document.documentElement);
    const get = (name, fallback) => cs.getPropertyValue(name).trim() || fallback;
    return {
      paper: get('--paper', '#F3EEE2'),
      paper2: get('--paper-2', '#FAF6EC'),
      paper3: get('--paper-3', '#E9E1D0'),
      ink: get('--ink', '#1F1C16'),
      ink2: get('--ink-2', '#575043'),
      ink3: get('--ink-3', '#6C6351'),
      line: get('--line', '#D9CEB9'),
      line2: get('--line-2', '#E8DFCD'),
      crimson: get('--crimson', '#A3352C'),
      sans: get('--sans', '"PingFang SC", "Microsoft YaHei", sans-serif')
    };
  })();
  function withAlpha(hex, a) {
    const h = String(hex || '').replace('#', '');
    if (h.length !== 6) return hex;
    const n = parseInt(h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }
  /* 页面素材取自构建注入的 FULL_D._assets（web=true 的条目自带 src，link/inline 通用）。
     模板只按通用 id 取图，缺图返回空串由调用方降级；不写死任何书名或文件路径。 */
  function atlasAssetSrc(id) {
    const m = FULL_D._assets || {};
    const hit = (m.assets || []).concat(m.support_assets || [])
      .find(a => a.id === id && a.src);
    return hit ? hit.src : '';
  }

  /* 实体类型图标：人物 / 势力 / 器物 / 妖兽，线稿 SVG 在 viewer.html 的模板里 */
  const TYPE_NAME = { character: '人物', org: '势力', item: '器物', creature: '妖兽' };
  /* ================= 模板克隆 =================
     页面骨架全部放在 viewer.html 的 <template> 里；
     JS 只 clone 节点并填数据，不拼 HTML 字符串。 */
  function cloneTpl(id) {
    const t = document.getElementById(id);
    if (!t) throw new Error('缺少模板 ' + id);
    return t.content.cloneNode(true);
  }
  function tplEl(id) {
    return cloneTpl(id).firstElementChild;
  }

  function entityIcon(type, cls) {
    const t = document.getElementById('tpl-icon-' + type);
    if (!t) return null;
    const el = t.content.firstElementChild.cloneNode(true);
    if (cls) el.classList.add(cls);
    el.title = TYPE_NAME[type] || type;
    return el;
  }
  /* 状态文字色需在纸面上 ≥4.5:1，徽章压平后只剩字与描边，不再靠底色托字 */
  const STATUS_META = {
    overdue: { cn: '已超期', color: '#A3352C', bg: '#FDF1EF' },
    planted: { cn: '待回收', color: '#7A5A2E', bg: '#FBF5EA' },
    evergreen: { cn: '常驻设定', color: '#4F6485', bg: '#EEF2F7' },
    paid:    { cn: '有回收章', color: '#5B7355', bg: '#EFF5EE' },
    dropped: { cn: '已放弃', color: '#6C6351', bg: '#F2EFE7' }
  };
  /* 散点/色例用柔和色 EMOTION_COLOR；文字用加深一档的 EMOTION_INK，保证可读 */
  const EMOTION_COLOR = {
    '爽': '#C0533F', '压抑': '#7A7A85', '紧张': '#B8925A',
    '温情': '#C98B9E', '悲': '#6B7A8F', '平': '#B4B2A9'
  };
  const EMOTION_INK = {
    '爽': '#A83E32', '压抑': '#5F6070', '紧张': '#7E5F2C',
    '温情': '#9C4E67', '悲': '#4F5F78', '平': '#6C6351'
  };

  /* 伏笔状态：派生，不信任存储值 */
  /** 距最后一次提及过了多久；没有提及数据时退回埋设章 */
  function fsSilent(f) {
    const last = f.last_mention_ch || f.plant_ch;
    return CURRENT_CH - last;
  }
  function fsStatus(f) {
    if (f.evergreen) return 'evergreen';   // 常驻设定不进超期统计
    if (f.payoff_ch !== null && f.payoff_ch !== undefined && f.payoff_ch !== f.plant_ch) return 'paid';
    if (f.status === 'dropped') return 'dropped';
    return fsSilent(f) > FS_THRESHOLD ? 'overdue' : 'planted';
  }

  /* ================= 建索引 =================
     全部用容器复用（clear + 重填）而不是重新赋值：
     其它模块通过闭包持有这些 Map/Set，换掉引用会让它们指向旧数据。
     applyCutoff 切换进度时调 rebuildIndexes() 原地刷新。 */
  const byId = new Map();
  const allById = new Map();
  const realmById = new Map();
  const placeById = new Map();
  const chapterByCh = new Map();
  const orgByName = new Map();
  const orgRootCache = new Map();
  const placeOwnerCache = new Map();
  const deg = new Map();
  let PLACES = [];
  let orgEntities = [];

  /* 地点阶段：优先生成自分卷（data.volumes 的卷名与章界），没有分卷时按当前进度均分。
     书名、地名、章界一律不写死在代码里。 */
  const STAGE_COLORS = ['#2A5666', '#4E7C8F', '#B8925A', '#A6314A', '#6B4A7A', '#5A7A5E'];
  let GEO_STAGES = [];
  function rebuildGeoStages() {
    const vols = (D.volumes || []).filter(v =>
      typeof v.ch_start === 'number' && v.ch_start > 0 &&
      typeof v.ch_end === 'number' && v.ch_end >= v.ch_start);
    if (vols.length >= 2) {
      GEO_STAGES = vols.map((v, i) => ({
        label: v.name || `第 ${v.ch_start}–${v.ch_end} 章`,
        max: v.ch_end,
        color: STAGE_COLORS[i % STAGE_COLORS.length],
        note: `第 ${v.ch_start}–${v.ch_end} 章`
      }));
      const last = vols[vols.length - 1];
      if (CURRENT_CH > last.ch_end) {
        GEO_STAGES.push({
          label: `第 ${last.ch_end + 1} 章以后`,
          max: 999999,
          color: STAGE_COLORS[GEO_STAGES.length % STAGE_COLORS.length],
          note: `第 ${last.ch_end + 1}–${CURRENT_CH} 章`
        });
      }
      return;
    }
    const span = Math.max(CURRENT_CH, 1), n = 4;
    GEO_STAGES = Array.from({ length: n }, (_, i) => {
      const from = Math.floor(span * i / n) + 1;
      const to = Math.round(span * (i + 1) / n);
      return {
        label: `第 ${from}–${to} 章`,
        max: i === n - 1 ? 999999 : to,
        color: STAGE_COLORS[i % STAGE_COLORS.length],
        note: `第 ${from}–${to} 章`
      };
    });
  }

  const keyName = s => String(s || '').replace(/\s+/g, '').trim();
  /* 老数据的 desc/attrs 是全书视角，投影无法按章拆开时必须显式告知读者 */
  function textSafetyBadge(item) {
    const f = (item && item._text_safety) || {};
    let text = '', title = '';
    if (f.desc === 'hidden' || f.attrs === 'hidden') text = '简介按进度隐藏';
    else if (f.desc === 'unbounded' || f.attrs === 'unbounded') {
      text = '简介含全书信息';
      title = '该条目来自全书视角抽取，无法可靠按章裁剪';
    } else return null;
    const el = tplEl('tpl-spoiler-badge');
    el.textContent = text;
    if (title) el.title = title;
    return el;
  }

  /* 地点归属树：容器复用，随阅读进度重算（截断后可能有地点消失或父级被隐藏） */
  const byFirstCh = (a, b) => {
    const ac = a.first_ch === 0 ? 0 : (a.first_ch || 9999);
    const bc = b.first_ch === 0 ? 0 : (b.first_ch || 9999);
    return ac - bc || a.name.localeCompare(b.name, 'zh');
  };
  const placeChildren = new Map();
  const placeRoots = [];
  function rebuildPlaceTree() {
    placeChildren.clear();
    placeRoots.length = 0;
    PLACES.forEach(p => {
      if (p.parent && placeById.has(p.parent)) {
        if (!placeChildren.has(p.parent)) placeChildren.set(p.parent, []);
        placeChildren.get(p.parent).push(p);
      } else {
        placeRoots.push(p);
      }
    });
    const branchOrder = { continent: 0, ocean: 1, realm: 2 };
    placeRoots.sort((a, b) =>
      ((a.geo_order ?? 99) - (b.geo_order ?? 99)) ||
      ((branchOrder[a.branch] ?? 9) - (branchOrder[b.branch] ?? 9)) ||
      byFirstCh(a, b));
    placeChildren.forEach(list => list.sort(byFirstCh));
  }

  function rebuildIndexes() {
    [byId, allById, realmById, placeById, chapterByCh, orgByName,
     orgRootCache, placeOwnerCache, deg].forEach(m => m.clear());

    D.entities.forEach(e => byId.set(e.id, e));
    D.entities.forEach(e => allById.set(e.id, Object.assign({ _kind: 'entity' }, e)));
    D.places.forEach(p => allById.set(p.id, Object.assign({ _kind: 'place' }, p)));
    D.concepts.forEach(c => allById.set(c.id, Object.assign({ _kind: 'concept' }, c)));
    REALMS.forEach(r => realmById.set(r.id, r));

    PLACES = D.places || [];
    PLACES.forEach(p => placeById.set(p.id, p));
    CHAPTERS.forEach(c => chapterByCh.set(c.ch, c));

    orgEntities = D.entities.filter(e => e.type === 'org');
    orgEntities.forEach(o => {
      [o.name, ...(o.aliases || [])].forEach(n => {
        const k = keyName(n);
        if (k && !orgByName.has(k)) orgByName.set(k, o);
      });
    });

    rebuildPlaceTree();
    rebuildGeoStages();

    D.relations.forEach(r => {
      deg.set(r.s, (deg.get(r.s) || 0) + 1);
      deg.set(r.t, (deg.get(r.t) || 0) + 1);
    });

    // 阵营配色按出现顺序动态分配，实体集合变了要重排
    Object.keys(GROUP_COLOR).forEach(k => { delete GROUP_COLOR[k]; });
    [...new Set(D.entities.map(e => e.group))].forEach((g, i) => {
      GROUP_COLOR[g] = PALETTE[i % PALETTE.length];
    });
  }
  rebuildIndexes();

  function orgRootOf(o) {
    if (!o || o.type !== 'org') return null;
    if (orgRootCache.has(o.id)) return orgRootCache.get(o.id);
    let cur = o;
    const seen = new Set();
    while (cur && cur.parent && !seen.has(cur.id)) {
      seen.add(cur.id);
      const parent = byId.get(cur.parent);
      if (!parent || parent.type !== 'org') break;
      cur = parent;
    }
    orgRootCache.set(o.id, cur);
    return cur;
  }

  function explicitPlaceOwner(p) {
    const attrs = p.attrs || {};
    for (const key of ['所属势力', '门派', '势力', '所属']) {
      const hit = orgByName.get(keyName(attrs[key]));
      if (hit) return { org: hit, key, value: attrs[key] };
    }
    return null;
  }

  function placeOwnerInfo(p) {
    if (placeOwnerCache.has(p.id)) return placeOwnerCache.get(p.id);
    const attrs = p.attrs || {};
    const desc = p.desc || '';
    let info = { roots: [], direct: null, special: null, disputed: false, basis: '' };

    const explicit = explicitPlaceOwner(p);
    if (explicit) {
      info.direct = explicit.org;
      info.roots = [orgRootOf(explicit.org)];
      info.basis = `attrs.${explicit.key} = ${explicit.value}`;
    } else if (/交界|争议/.test(desc)) {
      // 只在描述明确写「交界」时，把提到的势力都列为争议方，不靠猜
      const found = [];
      orgEntities.forEach(o => {
        const names = [o.name, ...(o.aliases || [])].filter(Boolean);
        if (names.some(n => desc.includes(n))) {
          const root = orgRootOf(o);
          if (root && !found.includes(root)) found.push(root);
        }
      });
      if (found.length > 1) {
        info.roots = found;
        info.disputed = true;
        info.basis = '描述明确为交界之地，列出双方而非单方归属';
      }
    }

    if (!info.roots.length && !info.special && p.parent) {
      const parent = placeById.get(p.parent);
      if (parent) {
        const pinfo = placeOwnerInfo(parent);
        if (pinfo.roots.length) {
          info.roots = pinfo.roots;
          info.disputed = pinfo.disputed;
          info.basis = `继承自父地点「${parent.name}」：${pinfo.basis}`;
        } else if (pinfo.special) {
          info.special = pinfo.special;
          info.basis = `继承自父地点「${parent.name}」：${pinfo.special}`;
        }
      }
    }

    if (!info.roots.length && !info.special && /共管/.test(desc)) {
      info.special = '多方共管';
      info.basis = '描述明确为多派共管，不强行归给单一势力';
    }

    placeOwnerCache.set(p.id, info);
    return info;
  }

  function placeStage(p) {
    const ch = p.first_ch || 0;
    return GEO_STAGES.find(s => ch <= s.max) || GEO_STAGES[GEO_STAGES.length - 1] || { label: '—', color: '#9A9488', note: '' };
  }

  function placeDepth(p) {
    let n = 0, cur = p, seen = new Set();
    while (cur && cur.parent && placeById.has(cur.parent) && !seen.has(cur.id)) {
      seen.add(cur.id); cur = placeById.get(cur.parent); n++;
    }
    return n;
  }
  function placePath(p) {
    const path = [];
    let cur = p, seen = new Set();
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id); path.unshift(cur);
      cur = cur.parent ? placeById.get(cur.parent) : null;
    }
    return path;
  }
  /** 地理类型：优先用数据里的 L1–L4，旧数据按 parent 深度退化。 */
  const GEO_BRANCH_CN = { continent: '大陆', ocean: '海洋', realm: '界面' };
  function placeLevel(p) {
    const n = p && Number(p.level);
    return n >= 1 && n <= 4 ? Math.round(n) : Math.min(4, placeDepth(p) + 1);
  }
  function placeBranchCN(p) {
    return GEO_BRANCH_CN[p && p.branch] || '';
  }
  function placeGeoTag(p) {
    const branch = placeBranchCN(p);
    return `L${placeLevel(p)}${branch ? ' · ' + branch : ''}`;
  }
  /** 真实剧情地点数：不含大陆/界面这类地理分支容器。 */
  function placeRealCount() {
    return PLACES.filter(p => !p.virtual).length;
  }

  function realmIndex(id) {
    const vi = (D.view_index || {})[id];
    if (vi) return vi.order;
    const r = realmById.get(id);
    return r ? (typeof r.rank === 'number' ? r.rank : 0) : 0;
  }
  function powerAt(id) {
    const e = byId.get(id);
    const h = (e && e.power_history) || [];
    if (!h.length) return null;
    let cur = h[0];
    h.forEach(p => { if (p.ch <= CURRENT_CH) cur = p; });
    return cur;
  }
  /** 指定章号时的修为（取该章或之前最后一条） */
  function powerAtCh(id, ch) {
    const e = byId.get(id);
    const h = (e && e.power_history) || [];
    let cur = null;
    h.forEach(p => { if (p.ch <= ch) cur = p; });
    return cur || h[0] || null;
  }
  function powerFull(p) {
    if (!p) return '—';
    const r = realmById.get(p.realm);
    return (r ? r.name : p.realm) + (p.stage ? '·' + p.stage : '');
  }
  /** 综合等级数：境界序 ×100 + 层数序，用于跨境界与同境界内比较 */
  function levelNum(p) {
    if (!p) return 0;
    const r = realmById.get(p.realm);
    const st = (r && r.stages) || [];
    const i = st.indexOf(p.stage);
    // 展示序号当刻度：同族内与 rank 一致；跨族只做粗略排序，不代表强弱可比
    return realmIndex(p.realm) * 100 + (i >= 0 ? i : 0);
  }
  /** 把等级差换算成可读文案：同境界内说「X 层」，跨境界说「X 级」 */
  function fbLayer(diff) {
    const a = Math.abs(diff);
    return a >= 100 ? `${Math.floor(a / 100)} 级` : `${a} 层`;
  }
  /** 境界内的层数比例 0..1，用于同境界内部的色阶渐变；无细分时按初入浅色处理 */
  function stageFrac(p) {
    if (!p) return 0;
    const r = realmById.get(p.realm);
    const st = (r && r.stages) || [];
    if (!st.length) return 0;
    const i = st.indexOf(p.stage);
    return i < 0 ? 0 : (st.length > 1 ? i / (st.length - 1) : 0);
  }
  /** 境界基色：每个境界一个色相，按 order 取色，超出后循环 */
  function realmBaseColor(realmId) {
    const ri = Math.max(realmIndex(realmId), 1);
    return REALM_COLOR[(ri - 1) % REALM_COLOR.length];
  }
  /** 境界内色阶：frac 0=初入浅色，1=巅峰深色；80% → 40% 保证在米色轨道上可辨 */
  function realmTone(realmId, frac) {
    const base = realmBaseColor(realmId);
    const f = Math.max(0, Math.min(1, Number(frac) || 0));
    return shade(base, 80 - f * 40);
  }
  /** 境界基色 + 层数明度：练气一层浅、九层深，一眼看出成长 */
  function realmColorOf(p) {
    return realmTone(p && p.realm, stageFrac(p));
  }
  function shade(hex, lightness) {
    const n = parseInt(hex.slice(1), 16);
    let r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    const max = Math.max(r, g, b) / 255, min = Math.min(r, g, b) / 255;
    let h = 0, s = 0;
    const L0 = (max + min) / 2;
    if (max !== min) {
      const d = max - min;
      s = L0 > 0.5 ? d / (2 - max - min) : d / (max + min);
      h = max === r / 255 ? ((g / 255 - b / 255) / d + (g < b ? 6 : 0))
        : max === g / 255 ? ((b / 255 - r / 255) / d + 2)
        : ((r / 255 - g / 255) / d + 4);
      h *= 60;
    }
    return `hsl(${h.toFixed(0)}, ${(s * 100).toFixed(0)}%, ${lightness.toFixed(0)}%)`;
  }

  /* ================= 顶栏 ================= */
  const analyzedCh = (D.meta.coverage && D.meta.coverage.chapters_done) || D.chapters.length;
  const isPartial = analyzedCh < D.meta.chapters;
  let cutoff = CURRENT_CH;
  document.getElementById('title').textContent = D.meta.title;
  const railSeal = document.getElementById('railSeal');
  if (railSeal) {
    const sealCh = Array.from(String(D.meta.title || ''))
      .find(ch => /[\u3400-\u9fffA-Za-z0-9]/.test(ch));
    railSeal.textContent = sealCh || '志';
    const sealLink = railSeal.closest('.rail-seal');
    if (sealLink) sealLink.title = `${D.meta.title || '小说'} · 小说设定地图集`;
  }
  document.getElementById('tag').textContent =
    [D.meta.genre, D.meta.platform, D.meta.status].filter(Boolean).join(' · ') +
    (isPartial ? ` · 已分析 ${analyzedCh} 章` : ' · 全书');

  /** 顶栏数字随进度热更新：角色/实体数与超期伏笔红点都要重算 */
  function renderHeaderStats() {
    const stats = document.getElementById('stats');
    stats.replaceChildren(cloneTpl('tpl-stats'));
    const bs = stats.querySelectorAll('b');
    const st = window.ATLAS_LAZY ? (D.meta.stats || {}) : null;
    const entitiesLoaded = !st || loadedDomains.has('entities');
    const foresLoaded = !st || loadedDomains.has('foreshadows');
    bs[0].textContent = String(cutoff);
    stats.querySelector('.cov span').textContent = String(D.meta.chapters);
    bs[1].textContent = charsParts(D.meta.chars)[0];
    const bookUnit = stats.querySelector('.book-unit');
    if (bookUnit) bookUnit.textContent = charsParts(D.meta.chars)[1];
    bs[2].textContent = String(entitiesLoaded
      ? D.entities.filter(e => e.type === 'character').length : (st.characters || 0));
    bs[3].textContent = String(entitiesLoaded ? D.entities.length : (st.entities || 0));
    const overdueCnt = foresLoaded
      ? FORESHADOWS.filter(f => fsStatus(f) === 'overdue').length : 0;
    const dot = document.getElementById('fsDot');
    if (dot) {
      dot.hidden = !overdueCnt;
      dot.title = overdueCnt ? overdueCnt + ' 个伏笔在当前进度已超期' : '';
    }
  }
  renderHeaderStats();

  /* ---------- 阅读进度控件 ---------- */
  /** 把已读比例写进 --rp，供样式自绘朱线进度（不依赖浏览器默认轨道） */
  function paintRange() {
    const range = document.getElementById('cutoff');
    if (!range) return;
    const min = Number(range.min) || 1;
    const max = Number(range.max) || 1;
    const pct = max > min ? ((Number(range.value) - min) / (max - min)) * 100 : 0;
    range.style.setProperty('--rp', pct.toFixed(2) + '%');
  }
  function renderReaderBar() {
    const max = maxChapter(FULL_D);
    const range = document.getElementById('cutoff');
    const label = document.getElementById('cutoffLabel');
    const hint = document.getElementById('readerHint');
    if (!range || !label || !hint) return;
    range.min = 1;
    range.max = max;
    range.value = cutoff;
    paintRange();
    label.textContent = `第 ${cutoff} / ${max} 章`;
    const allBtn = document.getElementById('cutoffAll');
    if (allBtn) allBtn.disabled = cutoff >= max;
    const nextBtn = document.getElementById('cutoffNext');
    if (nextBtn) nextBtn.disabled = cutoff >= max;
    const done = (FULL_D.meta.coverage && FULL_D.meta.coverage.chapters_done) || max;
    const total = FULL_D.meta.chapters || max;
    if (cutoff < max) {
      hint.className = 'reader-hint is-future';
      hint.textContent = `显示至第 ${cutoff} 章 · 之后锁定`;
      hint.title = `只显示第 1–${cutoff} 章；第 ${cutoff + 1} 章后默认锁定`;
    } else if (done < total) {
      hint.className = 'reader-hint';
      hint.textContent = `覆盖至 ${max} 章 · 共 ${total} 章`;
      hint.title = `档案覆盖到第 ${max} 章（全书 ${total} 章；后续尚未分析）`;
    } else {
      hint.className = 'reader-hint';
      hint.textContent = '全书已解锁 · 可拖动进度回看任意章节';
      hint.title = hint.textContent;
    }
  }
  /** 切换阅读进度：原地换数据 + 重渲染，不刷新页面。
      可行的前提有三条，缺一不可：
      1. 所有视图都从 D 读数据（没有各自缓存副本）
      2. render 函数幂等（清空重建，见 setView 无条件调用）
      3. 索引与图谱用容器复用（clear/splice 而非换引用），
         否则其它模块闭包里持有的还是旧 Map。 */
  function applyCutoff(n) {
    const max = maxChapter(FULL_D);
    const next = Math.max(1, Math.min(max, Math.round(n)));
    if (next === CUTOFF) return;

    CUTOFF = next;
    cutoff = next;
    try { localStorage.setItem(titleKey(FULL_D), String(next)); } catch (e) {}

    // URL 同步但不跳转：刷新或分享后仍停在同一个进度。
    // 视图参数由 setView 写，这里只认领 cutoff，别把 view 覆盖掉。
    const url = new URL(location.href);
    url.searchParams.set('cutoff', String(next));
    if (/^#\/?(?:view=|cutoff[-=])/.test(location.hash || '')) url.hash = '';
    try { history.replaceState(null, '', url.toString()); } catch (e) {}

    // 1) 换数据
    D = cutForReader(FULL_D, next);
    window.ATLAS_DATA = D;
    CHAPTERS = D.chapters || [];
    REALMS = (D.realms || []).slice()
      .sort((a, b) => realmOrderOf(a, D.view_index) - realmOrderOf(b, D.view_index));
    FORESHADOWS = D.foreshadows || [];
    CURRENT_CH = (D._reader && D._reader.cutoff_ch) || Math.max(
      ...CHAPTERS.map(c => c.ch),
      (D.meta.coverage && D.meta.coverage.chapters_done) || 0,
      1
    );
    FS_SPAN = Math.max(CURRENT_CH, 1);
    FS_THRESHOLD = Math.max(50, Math.round(FS_SPAN * 0.15));

    // 2) 重建索引与图谱（容器复用，其它模块的闭包引用仍然有效）
    rebuildIndexes();
    buildGraphData(true);            // 保留同 id 节点的坐标，只增减
    const wasGraph = curView === 'graph';
    const wasMap = curView === 'map';

    // 3) 当前选中/悬停的实体可能已被截断掉
    if (selectId && !nodeById.has(selectId)) { selectId = null; closePanel(); }
    hoverId = hoverLink = null;

    // 4) 重渲染
    renderHeaderStats();             // 顶栏角色/实体数、伏笔红点跟着变
    resetSearchIndex();              // 搜索索引必须按新进度重建
    renderLegend();                  // 图例里的阵营与孤立角色数也会变
    renderReaderBar();
    setView(curView);                // setView 无幂等短路，同视图也会重画
    updateGraphTools();
    if (wasGraph) { resize(); fitView(); alpha = Math.max(alpha, 0.25); }
    if (wasMap) drawMap();
  }

  /* ================= 按域懒加载（link 形态） =================
     data.js 只带 meta/chapters/realms 等核心字段；点标签时再注入对应域的 JS，
     然后复用 applyCutoff 那一套索引重建逻辑，避免为看一页读整份档案。 */
  const VIEW_DOMAINS = {
    home: [], graph: ['entities', 'relations'], wiki: ['entities', 'places', 'concepts'],
    geo: ['entities', 'places'], map: ['entities', 'places', 'spatial'],
    power: ['entities', 'relations', 'places', 'spatial'], rhythm: ['chapters'],
    realms: ['entities', 'relations', 'chapters'], foreshadow: ['foreshadows', 'entities', 'chapters'],
    anomalies: ['entities', 'relations', 'places', 'foreshadows']
  };
  const sliceLoads = new Map();
  function loadSliceScript(name) {
    // 已经预取过（脚本执行完、只差 merge）就直接复用，不再发第二次请求
    if (window.ATLAS_SLICES && window.ATLAS_SLICES[name] !== undefined) return Promise.resolve();
    if (sliceLoads.has(name)) return sliceLoads.get(name);
    const p = new Promise((resolve, reject) => {
      const el = document.createElement('script');
      el.src = './atlas-web/' + name + '.js';
      el.onload = resolve;
      el.onerror = () => reject(new Error('加载切片失败：' + name));
      document.head.appendChild(el);
    });
    sliceLoads.set(name, p);
    p.then(() => sliceLoads.delete(name), () => sliceLoads.delete(name));
    return p;
  }
  function mergeDomain(name) {
    const value = (window.ATLAS_SLICES || {})[name];
    if (value === undefined) return;
    if (name === 'spatial') {
      FULL_D.spatial_relations = value.spatial_relations || [];
      FULL_D.map_layout = value.map_layout || null;
    } else {
      FULL_D[name] = value;
    }
    loadedDomains.add(name);
  }
  function refreshFromFull() {
    D = cutForReader(FULL_D, CUTOFF);
    window.ATLAS_DATA = D;
    CHAPTERS = D.chapters || [];
    REALMS = (D.realms || []).slice()
      .sort((a, b) => realmOrderOf(a, D.view_index) - realmOrderOf(b, D.view_index));
    FORESHADOWS = D.foreshadows || [];
    CURRENT_CH = (D._reader && D._reader.cutoff_ch) || Math.max(
      ...CHAPTERS.map(c => c.ch),
      (D.meta.coverage && D.meta.coverage.chapters_done) || 0, 1);
    FS_SPAN = Math.max(CURRENT_CH, 1);
    FS_THRESHOLD = Math.max(50, Math.round(FS_SPAN * 0.15));
    rebuildIndexes();
    refreshGeoState();
    refreshAnalysisData();
    refreshMapData();
    buildGraphData(true);
    if (selectId && !nodeById.has(selectId)) { selectId = null; closePanel(); }
    hoverId = hoverLink = null;
    renderHeaderStats();
    resetSearchIndex();
    renderLegend();
    renderReaderBar();
    updateGraphTools();
  }
  async function loadSlicesForView(v) {
    if (!window.ATLAS_LAZY) return;
    let need;
    if (v === 'all') {
      need = [...new Set(Object.values(VIEW_DOMAINS).flat())];
    } else {
      need = VIEW_DOMAINS[v] || [];
    }
    const missing = need.filter(k => !loadedDomains.has(k));
    if (!missing.length) return false;
    await Promise.all(missing.map(k => loadSliceScript(k).then(() => mergeDomain(k))));
    refreshFromFull();
    return true;
  }
  window.ATLAS_LOAD_ALL = () => loadSlicesForView('all');

  // 切片预取：首屏视图渲染完成后，利用空闲时间把其余域的数据脚本逐个拉下来。
  // 当前视图的域由 setView 先加载，已经优先；这里只负责剩下的，按常用度排队。
  // 只加载、不 merge——真正切过去时再重建索引，避免后台无谓刷新整份数据。
  let prefetchStarted = false;
  const SLICE_PREFETCH_ORDER = ['entities', 'places', 'relations', 'spatial',
                                'chapters', 'foreshadows', 'concepts'];
  function prefetchAllSlices() {
    if (prefetchStarted || !window.ATLAS_LAZY) return;
    prefetchStarted = true;
    if (navigator.connection && navigator.connection.saveData) return;
    const fromManifest = (window.ATLAS_MANIFEST && window.ATLAS_MANIFEST.slices)
      ? Object.keys(window.ATLAS_MANIFEST.slices) : [];
    const known = [...new Set([...SLICE_PREFETCH_ORDER, ...fromManifest,
                               ...Object.values(VIEW_DOMAINS).flat()])];
    const cur = VIEW_DOMAINS[curView] || [];
    const queue = [...cur, ...known.filter(k => !cur.includes(k))];
    let i = 0;
    const step = () => {
      let name = null;
      while (i < queue.length) {
        const k = queue[i++];
        if (loadedDomains.has(k)) continue;
        if (window.ATLAS_SLICES && window.ATLAS_SLICES[k] !== undefined) continue;
        // 当前页正在加载的域不要重复排队
        if (sliceLoads.has(k)) continue;
        name = k;
        break;
      }
      if (!name) return;
      loadSliceScript(name).catch(() => {}).then(schedule);
    };
    const schedule = () => {
      if (window.requestIdleCallback) requestIdleCallback(step, { timeout: 1500 });
      else setTimeout(step, 300);
    };
    // 让首屏自己的图片/字体先走一轮，再开始后台补数据
    setTimeout(schedule, 800);
  }

  if (document.getElementById('cutoff')) {
    renderReaderBar();
    const range = document.getElementById('cutoff');
    range.addEventListener('input', () => {
      paintRange();
      document.getElementById('cutoffLabel').textContent = `第 ${range.value} / ${maxChapter(FULL_D)} 章`;
    });
    range.addEventListener('change', () => applyCutoff(Number(range.value)));
    document.getElementById('cutoffPrev').addEventListener('click', () => applyCutoff(cutoff - 10));
    document.getElementById('cutoffNext').addEventListener('click', () => applyCutoff(cutoff + 10));
    document.getElementById('cutoffAll').addEventListener('click', () => applyCutoff(maxChapter(FULL_D)));
  }

