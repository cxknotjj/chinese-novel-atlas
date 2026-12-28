(function () {
  // 渲染源码按职责平铺在 template/*.js；build.py 会按文件名顺序拼到下面这个占位处。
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
  /* 按章取安全文本：attrs_by_ch 取 ≤cutoff 最后一条；简介由生平概要派生（见 cutForReader） */
  function textAt(item, field, c) {
    const by = item[field + '_by_ch'];
    if (by && typeof by === 'object') {
      const keys = Object.keys(by).map(Number)
        .filter(n => Number.isFinite(n) && n > 0).sort((a, b) => a - b);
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
    delete x.desc_by_ch;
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
        ['lore', 'lore_by_ch', 'attrs_by_ch']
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



/* Novel Atlas viewer · 系统派生标签（注册表 + 槽位）
   职责：ENTITY_TAG_RULES 声明由数据事实派生的只读标签，buildEntityTagNodes 按槽位
   统一渲染；新增派生标签只加注册项，不新增渲染分支。标签不落盘、不参与筛选。 */
  const ENTITY_TAG_RULES = [
    {
      id: 'text_safety',
      slot: 'desc',
      cls: 'spoiler-badge',
      match(item) {
        const f = (item && item._text_safety) || {};
        if (f.desc === 'hidden') return '简介按进度隐藏';
        if (f.desc === 'unbounded') return '简介含全书信息';
        return null;
      },
      title(item) {
        const f = (item && item._text_safety) || {};
        return f.desc === 'unbounded' ? '该条目来自全书视角抽取，无法可靠按章裁剪' : '';
      },
    },
    {
      id: 'geo_status',
      slot: 'geo-badges',
      cls: 'geo-badge warn',
      match(info) {
        if (!info) return null;
        if (info.disputed) return '交界 · 双方主张';
        if (info.special) return info.special;
        return null;
      },
    },
    {
      id: 'has_bio',
      slot: 'name',
      cls: 'ent-tag-bio',
      inner: 'ent-tag-bio-text',
      match(item, ctx) {
        return item && ctx && ctx.bioLastCh && ctx.bioLastCh.has(item.id) ? '生平' : null;
      },
      title: '有生平时间轴与完整介绍',
    },
  ];

  /* 有生平的实体：存在非首现单章窗口的生平检查点，与 86-entitybriefs.feature.js 的
     briefProjection().lastCh 同口径；从全书检查点算，首现起常显、不受 cutoff 影响。 */
  function bioLastChSet(briefs) {
    const out = new Set();
    (briefs || []).forEach(cp => {
      if (!cp || typeof cp.entity !== 'string' || typeof cp.ch !== 'number') return;
      const win = cp.window;
      const firstOnly = Array.isArray(win) && win.length === 2 && win[0] === win[1];
      if (!firstOnly) out.add(cp.entity);
    });
    return out;
  }

  let bioLastChCache = { briefs: null, set: new Set() };
  function bioLastChForReader() {
    const briefs = (FULL_D && FULL_D.entity_briefs) || null;
    if (bioLastChCache.briefs !== briefs) {
      bioLastChCache = { briefs, set: bioLastChSet(briefs) };
    }
    return bioLastChCache.set;
  }

  /* 随阅读进度变化的事实（cutoff / 生平检查点集合）集中在这里现取；规则 match(item, ctx) 为纯函数。 */
  function entityTagCtx() {
    return { cutoff: CURRENT_CH, bioLastCh: bioLastChForReader() };
  }

  /* 按槽位全量重算：每次渲染现取现建，不增量追加，避免进度切换后残留重复。 */
  function buildEntityTagNodes(item, ctx, slot) {
    const out = [];
    ENTITY_TAG_RULES.forEach(rule => {
      if (rule.slot !== slot) return;
      const text = rule.match(item, ctx);
      if (!text) return;
      const el = document.createElement('span');
      el.className = rule.cls;
      const title = typeof rule.title === 'function' ? rule.title(item, ctx) : rule.title;
      if (title) el.title = title;
      if (rule.inner) {
        const inner = document.createElement('span');
        inner.className = rule.inner;
        inner.textContent = text;
        el.append(inner);
      } else {
        el.textContent = text;
      }
      out.push(el);
    });
    return out;
  }


/* Novel Atlas viewer · 图谱画布与渲染
   职责：力导向布局 / 节点绘制 / 关系线 / 相机 */
  /* ================= 图谱 ================= */
  const canvas = document.getElementById('canvas');
  const ctx = canvas.getContext('2d');
  let W = 0, H = 0, DPR = Math.min(window.devicePixelRatio || 1, 2);

  /* 容器保持引用不变：其它模块通过闭包持有这些结构，
     换掉引用会让它们指向旧数据。切进度时用 buildGraphData() 原地重建。 */
  const rawNodes = [];
  const nodes = [];
  const nodeById = new Map();
  const groups = [];
  const groupAnchors = new Map();
  const links = [];
  const adj = new Map();
  let isolatedCount = 0;
  let coreCount = 0;
  let dataVersion = 0;      // 图数据重建时自增，用于失效布局子集缓存
  const GOLDEN = Math.PI * (3 - Math.sqrt(5));

  /** 确定性伪随机：[0,1)，由字符串 id 决定。
      布局不能依赖 Math.random()，否则同一本书每次打开、每张截图都不一样，
      回归测试也没法比对。用节点 id 取哈希的好处是：节点增删只影响自己，
      不会像全局种子那样把整张图的初始相位推倒重来。 */
  function hash01(s) {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return ((h >>> 0) % 1000003) / 1000003;
  }

  /** 按当前 D 重建节点与连线。
      reusePos=true 时保留同 id 节点的坐标 —— 切阅读进度只是增减节点，
      整张图重新抖成另一个形状会让人丢掉「刚才看的是哪一坨」。 */
  function buildGraphData(reusePos) {
    const prev = new Map();
    if (reusePos) nodes.forEach(n => prev.set(n.id, { x: n.x, y: n.y }));

    const fresh = D.entities.map(e => {
      const d = deg.get(e.id) || 0;
      const old = prev.get(e.id);
      return {
        id: e.id, ref: e, name: e.name,
        r: 6.8 + Math.min(d, 22) * 0.58,
        d,
        x: old ? old.x : 0, y: old ? old.y : 0,
        vx: 0, vy: 0, fixed: false,
        dimT: 0, selT: 0        // 变暗 / 选中的过渡进度，0→1 插值用
      };
    });
    rawNodes.splice(0, rawNodes.length, ...fresh);

    // 只画有关系连线的节点。孤立点没有信息量，还会把核心群挤到角落
    const visible = fresh.filter(n => n.d > 0);
    isolatedCount = fresh.length - visible.length;
    nodes.splice(0, nodes.length, ...visible);

    nodeById.clear();
    nodes.forEach(n => nodeById.set(n.id, n));

    groups.splice(0, groups.length, ...[...new Set(nodes.map(n => n.ref.group))]);
    const placed = new Set(prev.keys());
    groups.forEach((g, gi) => {
      const members = nodes.filter(n => n.ref.group === g);
      const count = members.length;

      // “其他”大多是互不相干的散点，硬塞进一个阵营会堆成一团
      if (g === '其他' || count > 42) {
        members.forEach((n, i) => {
          if (placed.has(n.id)) return;
          const a = i * GOLDEN + gi * 1.7;
          const ring = 315 + (i % 7) * 27 + (count > 42 ? 30 : 0);
          n.x = Math.cos(a) * ring * 1.12;
          n.y = Math.sin(a) * ring * 0.82;
        });
        return;
      }

      const a = (gi / Math.max(groups.length, 1)) * Math.PI * 2 - Math.PI / 2;
      const ring = 245 + Math.min(120, Math.sqrt(count) * 15);
      const cx = Math.cos(a) * ring * 1.2;
      const cy = Math.sin(a) * ring * 0.9;
      const memberR = 38 + Math.sqrt(count) * 13;
      members.forEach((n, i) => {
        if (placed.has(n.id)) return;
        const t = (i / Math.max(1, members.length)) * Math.PI * 2 + (gi % 2 ? 0.35 : 0);
        // 半径与抖动都按 id 取哈希：同一节点每次落在同一处
        const rr = memberR * (0.72 + hash01(n.id + ':r') * 0.4);
        n.x = cx + Math.cos(t) * rr + (hash01(n.id + ':x') - .5) * 12;
        n.y = cy + Math.sin(t) * rr + (hash01(n.id + ':y') - .5) * 12;
      });
    });

    groupAnchors.clear();
    groups.forEach(g => {
      const members = nodes.filter(n => n.ref.group === g);
      if (g !== '其他' && members.length > 1) {
        groupAnchors.set(g, {
          x: members.reduce((s, n) => s + n.x, 0) / members.length,
          y: members.reduce((s, n) => s + n.y, 0) / members.length
        });
      }
    });

    links.splice(0, links.length, ...D.relations.map(r => ({
      s: nodeById.get(r.s), t: nodeById.get(r.t), ref: r,
      w: r.weight || 0.5, type: r.type,
      actT: 1                  // 高亮过渡进度，初始全亮
    })).filter(l => l.s && l.t));

    adj.clear();
    links.forEach(l => {
      if (!adj.has(l.s.id)) adj.set(l.s.id, new Set());
      if (!adj.has(l.t.id)) adj.set(l.t.id, new Set());
      adj.get(l.s.id).add(l.t.id);
      adj.get(l.t.id).add(l.s.id);
    });

    coreCount = nodes.filter(n => n.ref.type === 'org' || n.d >= 3).length;
    dataVersion++;
  }
  buildGraphData(false);

  let graphScope = 'core';
  let groupFilter = '';

  function visibleNode(n) {
    if (groupFilter) return n.ref.group === groupFilter;
    if (graphScope === 'core') return n.ref.type === 'org' || n.d >= 3;
    return true;
  }
  function visibleLink(l) { return visibleNode(l.s) && visibleNode(l.t); }

  // 布局只模拟当前可见的子图：不可见节点保持原位冻结，
  // 只看单个势力时不再为整本书的节点空转。
  let simNodes = [];
  let simLinks = [];
  let simKey = null;

  function refreshSimSet() {
    const key = graphScope + '|' + groupFilter + '|' + dataVersion + '|' + nodes.length;
    if (key === simKey) return;
    simKey = key;
    simNodes = nodes.filter(visibleNode);
    const keep = new Set(simNodes);
    simLinks = links.filter(l => keep.has(l.s) && keep.has(l.t));
  }

  function ensureNodeVisible(id) {
    const n = nodeById.get(id);
    if (n && !visibleNode(n)) {
      groupFilter = '';
      graphScope = 'all';
      updateGraphTools();
    }
  }

  function updateGraphTools() {
    const core = document.getElementById('scopeCore');
    const all = document.getElementById('scopeAll');
    const sel = document.getElementById('groupFilter');
    if (!core || !all || !sel) return;
    core.textContent = `核心 ${coreCount}`;
    all.textContent = `全部 ${nodes.length}`;
    core.classList.toggle('on', graphScope === 'core');
    all.classList.toggle('on', graphScope === 'all');
    // 势力列表随数据变化：切进度后可能多出或少掉阵营，按签名重填
    if (sel.dataset.groups !== groups.join('|')) {
      sel.replaceChildren();
      const noneOpt = tplEl('tpl-map-option');
      noneOpt.value = '';
      noneOpt.textContent = '全部势力';
      sel.append(noneOpt);
      groups.forEach(g => {
        const o = tplEl('tpl-map-option');
        o.value = g;
        o.textContent = g;
        sel.append(o);
      });
      sel.dataset.groups = groups.join('|');
      if (!groups.includes(groupFilter)) groupFilter = '';   // 选中的势力已不存在
      if (!sel.dataset.bound) {
        sel.dataset.bound = '1';
        sel.addEventListener('change', () => {
          groupFilter = sel.value;
          if (groupFilter) graphScope = 'all';
          updateGraphTools();
          hoverId = hoverLink = null;
          fitView();
        });
      }
    }
    sel.value = groupFilter;
    document.getElementById('scopeCore').onclick = () => {
      graphScope = 'core'; groupFilter = ''; updateGraphTools(); fitView();
    };
    document.getElementById('scopeAll').onclick = () => {
      graphScope = 'all'; groupFilter = ''; updateGraphTools(); fitView();
    };
  }

  let view = { x: 0, y: 0, k: 1, fitK: 1 };
  let relLabelBoxes = [];
  let hoverId = null, hoverLink = null, selectId = null, alpha = 1;
  let camAnim = null;
  const ripples = [];
  let pointer = { x: 0, y: 0 };

  /* 渲染调度：静止时不再逐帧重绘。
     needsDraw 由交互/数据变化置位；animUntil 覆盖 hover、选中过渡等短动画；
     warmLeft > 0 表示布局预热还没跑完，需要持续出帧。 */
  let needsDraw = true;
  let animUntil = 0;
  let userTouched = false;      // 用户动过相机后，预热结束不再自动 fit，避免抢镜头
  let warmLeft = 0;
  let layoutWarmed = false;
  let wasSettling = false;      // 用于在布局停下的那一刻刷新缓存
  // 绘制期高频调用的小缓存：颜色混合结果、标签文字宽度
  const mixCache = new Map();
  const labelWidthCache = new Map();

  const graphStage = document.getElementById('stage');
  function graphVisible() {
    return !!graphStage && !graphStage.hidden && !document.hidden;
  }

  /* 布局缓存：按「书名 + 进度 + 节点集合」存最终坐标。
     刷新时若命中，直接落位并取景，既省掉预热也不再抖动。 */
  const LAYOUT_CACHE_PREFIX = 'novel-atlas.layout.v1.';

  function layoutCacheKey() {
    let h = 5381;
    for (let i = 0; i < nodes.length; i++) {
      const s = nodes[i].id;
      for (let j = 0; j < s.length; j++) h = ((h << 5) + h + s.charCodeAt(j)) | 0;
    }
    return LAYOUT_CACHE_PREFIX + (document.title || 'atlas') + '#' + cutoff + '#' + nodes.length + '#' + h;
  }

  function loadLayoutCache() {
    if (!nodes.length) return false;
    let raw = null;
    try { raw = localStorage.getItem(layoutCacheKey()); } catch (e) { return false; }
    if (!raw) return false;
    let arr;
    try { arr = JSON.parse(raw); } catch (e) { return false; }
    if (!Array.isArray(arr) || arr.length !== nodes.length) return false;
    // 每条是 [id, x, y]，不能直接 new Map(arr)（那会把 x 当成键值）
    const pos = new Map();
    for (let i = 0; i < arr.length; i++) {
      const it = arr[i];
      if (!Array.isArray(it) || it.length < 3) return false;
      pos.set(it[0], { x: +it[1], y: +it[2] });
    }
    for (let i = 0; i < nodes.length; i++) {
      const p = pos.get(nodes[i].id);
      if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) return false;
      nodes[i].x = p.x; nodes[i].y = p.y;
      nodes[i].vx = nodes[i].vy = 0;
    }
    return true;
  }

  function saveLayoutCache() {
    if (!nodes.length) return;
    const pos = [];
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) return;   // 坐标异常时宁可不写
      pos.push([n.id, Math.round(n.x * 10) / 10, Math.round(n.y * 10) / 10]);
    }
    try {
      localStorage.setItem(layoutCacheKey(), JSON.stringify(pos));
    } catch (e) { /* 隐私模式或空间不足时忽略 */ }
  }

  /** 布局预热：迭代次数随节点规模收缩，避免同步跑满 900 次把主线程卡死。
      小图仍能跑满，大图先粗收敛，剩余交给动画帧渐进完成。 */
  function beginWarmLayout() {
    if (!nodes.length) return;
    layoutWarmed = true;
    warmLeft = Math.max(120, Math.min(900, Math.round(100000 / nodes.length)));
    alpha = 1;
    needsDraw = true;
  }

  function finishWarmLayout() {
    if (!userTouched) {
      spreadLayoutAspect();
      normalizeLayoutScale();
      fitView();
    }
    alpha = Math.min(alpha, 0.12);   // 剩余收敛保持短促，避免长时间缓慢漂移
    saveLayoutCache();
    needsDraw = true;
  }

  window.addEventListener('pointermove', () => {
    animUntil = performance.now() + 380;
    needsDraw = true;
  }, { passive: true, capture: true });
  ['pointerdown', 'wheel', 'keydown'].forEach(ev => {
    window.addEventListener(ev, () => {
      userTouched = true;
      animUntil = performance.now() + 380;
      needsDraw = true;
    }, { passive: true, capture: true });
  });

  function mixHex(a, b, t) {
    // t 量化到 1/50，避免动画每帧产生新字符串拖垮缓存
    t = Math.round(t * 50) / 50;
    const key = a + '|' + b + '|' + t;
    const hit = mixCache.get(key);
    if (hit) return hit;
    const parse = c => {
      c = (c || '#999').replace('#', '');
      if (c.length === 3) c = c.split('').map(x => x + x).join('');
      return [parseInt(c.slice(0, 2), 16), parseInt(c.slice(2, 4), 16), parseInt(c.slice(4, 6), 16)];
    };
    const A = parse(a), B = parse(b);
    const out = `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`;
    mixCache.set(key, out);
    return out;
  }

  // 把某个节点平滑移到可视区中心；右侧详情面板展开时，中心左移，避免被面板挡住
  function centerOn(n, animate) {
    if (!n) return;
    const panelW = panel.classList.contains('open') ? Math.min(348, W * 0.48) : 0;
    const tx = (W - panelW) / 2 - n.x * view.k;
    const ty = H / 2 - n.y * view.k;
    if (!animate) { view.x = tx; view.y = ty; camAnim = null; return; }
    camAnim = { fx: view.x, fy: view.y, tx, ty, start: performance.now(), dur: 460 };
  }

  function stepCamera(now) {
    if (!camAnim) return;
    const t = Math.min(1, (now - camAnim.start) / camAnim.dur);
    const e = 1 - Math.pow(1 - t, 3);
    view.x = camAnim.fx + (camAnim.tx - camAnim.fx) * e;
    view.y = camAnim.fy + (camAnim.ty - camAnim.fy) * e;
    if (t >= 1) camAnim = null;
  }

  function pulseNode(n) {
    if (!n) return;
    ripples.push({ n, t: 0 });
    if (ripples.length > 3) ripples.shift();
  }

  function screenRoundRect(x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r);
    else {
      ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y);
      ctx.quadraticCurveTo(x + w, y, x + w, y + r);
      ctx.lineTo(x + w, y + h - r);
      ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      ctx.lineTo(x + r, y + h);
      ctx.quadraticCurveTo(x, y + h, x, y + h - r);
      ctx.lineTo(x, y + r);
      ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
    }
  }

  function drawRelationLabels(focus, hot) {
    if (!links.length || W <= 0) { relLabelBoxes = []; return; }
    const boxes = [];
    const place = (text, sx, sy, color) => {
      ctx.font = '12px ' + CSS_VARS.sans;
      const tw = ctx.measureText(text).width;
      const bw = tw + 12, bh = 17;
      const candidates = [0, 11, -11, 22, -22];
      for (const off of candidates) {
        const x = sx + off;
        const y = sy;
        const left = x - bw / 2, top = y - bh / 2;
        if (left < 4 || top < 4 || left + bw > W - 4 || top + bh > H - 4) continue;
        const box = { l: left, t: top, r: left + bw, b: top + bh };
        if (boxes.some(b => !(box.r < b.l - 2 || box.l > b.r + 2 || box.b < b.t - 2 || box.t > b.b + 2))) continue;
        boxes.push(box);
        ctx.globalAlpha = 0.95;
        screenRoundRect(left, top, bw, bh, 4);
        ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.94);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 0.9;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fillStyle = CSS_VARS.ink2;
        ctx.textAlign = 'center';
        ctx.fillText(text, x, y + 3.5);
        return true;
      }
      return false;
    };

    let candidates = [];
    if (focus) {
      candidates = links.filter(l => visibleLink(l) && hot.has(l.s.id) && hot.has(l.t.id))
        .sort((a, b) => b.w - a.w).slice(0, 16);
    } else if (!hoverLink) {
      if (view.k >= 1.1) {
        candidates = links.filter(visibleLink).sort((a, b) => b.w - a.w).slice(0, 34);
      } else {
        // 远景下只标出最重要的几条关系，避免一上来就被标签淹没
        candidates = links.filter(visibleLink).sort((a, b) => b.w - a.w).slice(0, 8);
      }
    }

    candidates.forEach(l => {
      const a = toScreen(l.s), b = toScreen(l.t);
      // 两端都远在视口外时不必测宽排版
      if (Math.max(a.x, b.x) < -80 || Math.min(a.x, b.x) > W + 80 ||
          Math.max(a.y, b.y) < -80 || Math.min(a.y, b.y) > H + 80) return;
      const dx = b.x - a.x, dy = b.y - a.y;
      const len = Math.hypot(dx, dy) || 1;
      if (len < 54) return;
      const nx = -dy / len, ny = dx / len;
      const mx = (a.x + b.x) / 2 + nx * 8;
      const my = (a.y + b.y) / 2 + ny * 8;
      const st = REL_STYLE[l.type] || REL_STYLE.social;
      place(relLabel(l), mx, my, st.color);
    });
    relLabelBoxes = boxes;
  }

  function drawLinkTooltip() {
    if (!hoverLink) return;
    const st = REL_STYLE[hoverLink.type] || REL_STYLE.social;
    const text = `${hoverLink.s.name} · ${relLabel(hoverLink)} · ${hoverLink.t.name}`;
    ctx.font = '13px ' + CSS_VARS.sans;
    const bw = ctx.measureText(text).width + 20, bh = 25;
    let left = pointer.x + 13, top = pointer.y - 36;
    if (left + bw > W - 6) left = pointer.x - bw - 13;
    if (top < 6) top = pointer.y + 14;
    if (left < 6) left = 6;
    if (top + bh > H - 6) top = H - bh - 6;
    screenRoundRect(left, top, bw, bh, 5);
    ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.97);
    ctx.fill();
    ctx.strokeStyle = st.color;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = CSS_VARS.ink;
    ctx.textAlign = 'left';
    ctx.fillText(text, left + 10, top + 16);
  }

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    W = rect.width; H = rect.height;
    if (W <= 0 || H <= 0) return;
    canvas.width = W * DPR; canvas.height = H * DPR;
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    // 尺寸变化后重新取景，避免缓存的布局在新画布上偏离中心
    if (layoutWarmed && nodes.length && !userTouched) fitView();
    needsDraw = true;
  }

  /* ---- Barnes-Hut 四叉树：把斥力从 O(n²) 降到 O(n log n) ----
     远场用质心近似，近场仍逐对精确计算，保持原有的贴靠排斥手感。 */
  const BH_THETA2 = 0.81;       // theta = 0.9
  const BH_MAX_DEPTH = 16;
  const bhPool = [];
  const bhStack = [];

  function bhAlloc(x, y, size) {
    const q = bhPool.pop();
    if (q) {
      q.x = x; q.y = y; q.size = size;
      q.cx = 0; q.cy = 0; q.mass = 0;
      q.body = null; q.bodies = null;
      q.a = q.b = q.c = q.d = null;
      return q;
    }
    return { x, y, size, cx: 0, cy: 0, mass: 0, body: null, bodies: null,
      a: null, b: null, c: null, d: null };
  }

  function bhRelease(q) {
    if (!q) return;
    bhRelease(q.a); bhRelease(q.b); bhRelease(q.c); bhRelease(q.d);
    q.body = null; q.bodies = null; q.a = q.b = q.c = q.d = null;
    bhPool.push(q);
  }

  function bhChild(q, n) {
    const h = q.size / 2;
    const right = n.x >= q.x + h, bottom = n.y >= q.y + h;
    return bottom ? (right ? q.d : q.c) : (right ? q.b : q.a);
  }

  function bhInsert(q, n, depth) {
    if (q.bodies) { q.bodies.push(n); return; }
    if (q.body) {
      if (depth >= BH_MAX_DEPTH) { q.bodies = [q.body, n]; q.body = null; return; }
      const old = q.body;
      q.body = null;
      const h = q.size / 2;
      q.a = bhAlloc(q.x, q.y, h);
      q.b = bhAlloc(q.x + h, q.y, h);
      q.c = bhAlloc(q.x, q.y + h, h);
      q.d = bhAlloc(q.x + h, q.y + h, h);
      bhInsert(bhChild(q, old), old, depth + 1);
      bhInsert(bhChild(q, n), n, depth + 1);
      return;
    }
    if (!q.a) { q.body = n; return; }
    bhInsert(bhChild(q, n), n, depth + 1);
  }

  function bhAggregate(q) {
    if (q.body) { q.mass = 1; q.cx = q.body.x; q.cy = q.body.y; return; }
    let m = 0, sx = 0, sy = 0;
    if (q.bodies) {
      for (let i = 0; i < q.bodies.length; i++) {
        const b = q.bodies[i];
        m++; sx += b.x; sy += b.y;
      }
    } else if (q.a) {
      for (let i = 0; i < 4; i++) {
        const c = i === 0 ? q.a : i === 1 ? q.b : i === 2 ? q.c : q.d;
        if (!c) continue;
        bhAggregate(c);
        if (c.mass) { m += c.mass; sx += c.cx * c.mass; sy += c.cy * c.mass; }
      }
    }
    q.mass = m;
    if (m) { q.cx = sx / m; q.cy = sy / m; }
  }

  // 近场一对节点的精确斥力（只结算到 a 自己，b 会在自己的遍历里结算）
  function bhPairForce(a, b, alpha) {
    let dx = b.x - a.x, dy = b.y - a.y;
    let d2 = dx * dx + dy * dy;
    if (d2 < 1) {
      const ang = hash01(a.id + '|' + b.id) * Math.PI * 2;
      dx = Math.cos(ang); dy = Math.sin(ang); d2 = 1;
    }
    const d = Math.sqrt(d2);
    const f = (3400 * alpha) / d2;
    const fx = (dx / d) * f, fy = (dy / d) * f;
    const minD = a.r + b.r + 16;
    if (d < minD) {
      const push = (minD - d) * 0.42 * alpha;
      a.vx -= (dx / d) * push; a.vy -= (dy / d) * push;
    }
    a.vx -= fx; a.vy -= fy;
  }

  function bhApplyForce(root, a, alpha) {
    bhStack.length = 0;
    bhStack.push(root);
    while (bhStack.length) {
      const q = bhStack.pop();
      if (!q || !q.mass) continue;
      if (q.bodies) {
        for (let i = 0; i < q.bodies.length; i++) {
          const b = q.bodies[i];
          if (b !== a) bhPairForce(a, b, alpha);
        }
        continue;
      }
      if (q.body) {
        if (q.body !== a) bhPairForce(a, q.body, alpha);
        continue;
      }
      let dx = q.cx - a.x, dy = q.cy - a.y;
      const d2 = dx * dx + dy * dy;
      if (q.size * q.size < BH_THETA2 * d2) {
        if (d2 < 1) continue;
        const d = Math.sqrt(d2);
        const f = (3400 * alpha * q.mass) / d2;
        a.vx -= (dx / d) * f; a.vy -= (dy / d) * f;
      } else if (q.a) {
        bhStack.push(q.a, q.b, q.c, q.d);
      }
    }
  }

  function bhBuild(list) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (let i = 0; i < list.length; i++) {
      const n = list[i];
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
    }
    const span = Math.max(maxX - minX, maxY - minY, 1) * 1.02 + 2;
    const root = bhAlloc(minX - 1, minY - 1, span);
    for (let i = 0; i < list.length; i++) bhInsert(root, list[i], 0);
    bhAggregate(root);
    return root;
  }

  function tick() {
    if (alpha < 0.008) return;
    const cx = (W / 2 - view.x) / view.k;
    const cy = (H / 2 - view.y) / view.k;
    const k = 0.0009 * alpha;

    // 预热阶段整图一起收敛；预热完成后只模拟当前可见子图
    let simN = nodes, simL = links;
    if (warmLeft === 0) {
      refreshSimSet();
      simN = simNodes; simL = simLinks;
    }
    if (simN.length > 1) {
      const root = bhBuild(simN);
      for (let i = 0; i < simN.length; i++) bhApplyForce(root, simN[i], alpha);
      bhRelease(root);
    }
    simL.forEach(l => {
      const dx = l.t.x - l.s.x, dy = l.t.y - l.s.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const target = 104 + (1 - l.w) * 52;
      const f = (d - target) * 0.015 * l.w * alpha;
      const fx = (dx / d) * f, fy = (dy / d) * f;
      l.s.vx += fx; l.s.vy += fy;
      l.t.vx -= fx; l.t.vy -= fy;
    });
    simN.forEach(n => {
      if (n.fixed) { n.vx = n.vy = 0; return; }
      const anchor = groupAnchors.get(n.ref.group);
      if (anchor) {
        n.vx += (anchor.x - n.x) * 0.0022 * alpha;
        n.vy += (anchor.y - n.y) * 0.0022 * alpha;
      }
      n.vx += (cx - n.x) * k * 1.15;
      n.vy += (cy - n.y) * k * 1.15;
      n.vx *= 0.87; n.vy *= 0.87;
      n.x += n.vx; n.y += n.vy;
    });
    alpha *= 0.994;
  }

  function fitView(pad) {
    if (!nodes.length || W <= 0) return;
    pad = pad || (W < 520 ? 22 : 46);
    const shown = nodes.filter(visibleNode);
    let scope = shown.length ? shown : nodes;
    // 少数游离节点会把包围盒撑大，导致主体缩在中间；按到中心的距离裁掉最远的一小撮
    if (scope.length > 24) {
      let cx = 0, cy = 0;
      scope.forEach(n => { cx += n.x; cy += n.y; });
      cx /= scope.length; cy /= scope.length;
      const ds = scope.map(n => Math.hypot(n.x - cx, n.y - cy)).sort((a, b) => a - b);
      const cut = ds[Math.min(ds.length - 1, Math.floor(ds.length * 0.94))];
      const core = scope.filter(n => Math.hypot(n.x - cx, n.y - cy) <= cut);
      if (core.length >= Math.ceil(scope.length * 0.6)) scope = core;
    }
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    scope.forEach(n => {
      minX = Math.min(minX, n.x - n.r); maxX = Math.max(maxX, n.x + n.r);
      minY = Math.min(minY, n.y - n.r); maxY = Math.max(maxY, n.y + n.r);
    });

    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const kMin = W < 520 ? 0.18 : 0.42;
    const k = Math.max(kMin, Math.min((W - pad * 2) / w, (H - pad * 2) / h, 1.8));
    view.k = k;
    view.fitK = k;      // 缩放倍数以此为基准，见 20-graph-interaction 的 wheel
    view.x = W / 2 - (minX + maxX) / 2 * k;
    view.y = H / 2 - (minY + maxY) / 2 * k;
  }

  /** 归一化布局尺度。
      力导向的最终大小受初始摆放影响，同一份数据可能收敛到 1.4 倍大小；
      fitView 的缩放有 0.42 的下限，夹不住时整张图就会溢出画布。
      这里把包围盒整体缩到「刚好装得下」——等价于 zoom out，形状不变。 */
  function normalizeLayoutScale() {
    if (!nodes.length || W <= 0) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    nodes.forEach(n => {
      minX = Math.min(minX, n.x - n.r); maxX = Math.max(maxX, n.x + n.r);
      minY = Math.min(minY, n.y - n.r); maxY = Math.max(maxY, n.y + n.r);
    });
    const pad = W < 520 ? 22 : 46, floor = W < 520 ? 0.18 : 0.42;      // floor 与 fitView 的下限一致
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const fit = Math.min((W - pad * 2) / w, (H - pad * 2) / h);
    if (fit >= floor) return;
    const s = fit / floor;
    const cx = (minX + maxX) / 2, cy = (minY + maxY) / 2;
    nodes.forEach(n => { n.x = cx + (n.x - cx) * s; n.y = cy + (n.y - cy) * s; });
  }

  // 力导向天然接近圆形；宽屏下把横向铺开，避免左右两侧大片留白
  function spreadLayoutAspect() {
    if (W < 520) return;   // 竖屏手机保持近圆形，横向铺开会溢出画布
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    nodes.forEach(n => {
      minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x);
      minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y);
    });
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    const target = Math.max(0.9, (W - 80) / Math.max(H - 80, 1));
    const ratio = w / h;
    if (ratio < target) {
      const cx = (minX + maxX) / 2;
      const sx = Math.min(2.8, target / ratio);
      nodes.forEach(n => { n.x = cx + (n.x - cx) * sx; });
    }
  }

  // 人物=圆，势力=圆角方块，器物=菱形，妖兽=三角
  function nodePath(n, rr) {
    const type = n.ref.type;
    ctx.beginPath();
    if (type === 'org') {
      const s = rr * 1.14;
      if (ctx.roundRect) ctx.roundRect(n.x - s, n.y - s, s * 2, s * 2, Math.min(5, rr * 0.36));
      else ctx.rect(n.x - s, n.y - s, s * 2, s * 2);
    } else if (type === 'item') {
      const s = rr * 1.02;
      ctx.moveTo(n.x, n.y - s); ctx.lineTo(n.x + s, n.y);
      ctx.lineTo(n.x, n.y + s); ctx.lineTo(n.x - s, n.y);
      ctx.closePath();
    } else if (type === 'creature') {
      const s = rr * 1.2;
      ctx.moveTo(n.x, n.y - s);
      ctx.lineTo(n.x + s * 0.94, n.y + s * 0.72);
      ctx.lineTo(n.x - s * 0.94, n.y + s * 0.72);
      ctx.closePath();
    } else {
      ctx.arc(n.x, n.y, rr, 0, Math.PI * 2);
    }
  }

  // 节点内的小类型图标：四类一律绘制；size 给最小可辨尺寸，笔画随节点自适应
  function drawNodeTypeIcon(type, x, y, size) {
    const s = Math.max(size, 6.2);
    ctx.save();
    ctx.translate(x, y);
    // item 节点底色偏浅，金色描边加深一档保证对比；org 用墨青，人物/妖兽用白
    ctx.strokeStyle = type === 'item' ? '#8F6B33' : type === 'org' ? '#3D6B7D' : CSS_VARS.paper2;
    ctx.lineWidth = Math.max(0.85, s * 0.08);
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    if (type === 'character') {
      ctx.arc(0, -s * 0.15, s * 0.16, 0, Math.PI * 2);
      ctx.moveTo(-s * 0.32, s * 0.38);
      ctx.quadraticCurveTo(-s * 0.3, s * 0.03, 0, s * 0.03);
      ctx.quadraticCurveTo(s * 0.3, s * 0.03, s * 0.32, s * 0.38);
    } else if (type === 'org') {
      ctx.moveTo(-s * 0.4, -s * 0.04); ctx.lineTo(0, -s * 0.32); ctx.lineTo(s * 0.4, -s * 0.04);
      ctx.moveTo(-s * 0.3, s * 0.02); ctx.lineTo(-s * 0.3, s * 0.38);
      ctx.moveTo(s * 0.3, s * 0.02); ctx.lineTo(s * 0.3, s * 0.38);
      ctx.moveTo(-s * 0.12, s * 0.38); ctx.lineTo(-s * 0.12, s * 0.16);
      ctx.lineTo(s * 0.12, s * 0.16); ctx.lineTo(s * 0.12, s * 0.38);
      ctx.moveTo(-s * 0.44, s * 0.43); ctx.lineTo(s * 0.44, s * 0.43);
    } else if (type === 'item') {
      ctx.moveTo(-s * 0.25, s * 0.34); ctx.lineTo(s * 0.27, -s * 0.32);
      ctx.lineTo(s * 0.38, -s * 0.1); ctx.lineTo(-s * 0.06, s * 0.4); ctx.closePath();
    } else if (type === 'creature') {
      ctx.moveTo(-s * 0.3, s * 0.02);
      ctx.quadraticCurveTo(-s * 0.44, s * 0.3, -s * 0.14, s * 0.34);
      ctx.lineTo(s * 0.14, s * 0.34);
      ctx.quadraticCurveTo(s * 0.44, s * 0.3, s * 0.3, s * 0.02);
      ctx.moveTo(-s * 0.36, -s * 0.2); ctx.arc(-s * 0.36, -s * 0.2, s * 0.1, 0, Math.PI * 2);
      ctx.moveTo(0, -s * 0.3); ctx.arc(0, -s * 0.3, s * 0.11, 0, Math.PI * 2);
      ctx.moveTo(s * 0.36, -s * 0.2); ctx.arc(s * 0.36, -s * 0.2, s * 0.1, 0, Math.PI * 2);
    }
    ctx.stroke();
    ctx.restore();
  }

  function draw() {
    if (W <= 0) return;
    const now = performance.now();
    ctx.clearRect(0, 0, W, H);
    ctx.save();
    ctx.translate(view.x, view.y);
    ctx.scale(view.k, view.k);

    const focus = hoverId || selectId;
    const hot = focus ? new Set([focus, ...(adj.get(focus) || [])]) : null;

    // 默认只标度数最高的一小撮节点（桌面 18 / 手机 10）；选中或悬停必标，放大后看全
    const topLabels = new Set();
    {
      const cap = W < 520 ? 10 : 18;
      nodes.filter(visibleNode).sort((a, b) => b.d - a.d).slice(0, cap)
        .forEach(n => topLabels.add(n.id));
    }

    // 视口裁剪：屏幕外（含少量余量）的节点与连线不参与绘制
    const cullPad = 32 / Math.max(view.k, 0.05);
    const vx0 = -view.x / view.k - cullPad;
    const vy0 = -view.y / view.k - cullPad;
    const vx1 = (W - view.x) / view.k + cullPad;
    const vy1 = (H - view.y) / view.k + cullPad;

    links.forEach(l => {
      if (!visibleLink(l)) return;
      if (Math.max(l.s.x, l.t.x) < vx0 || Math.min(l.s.x, l.t.x) > vx1 ||
          Math.max(l.s.y, l.t.y) < vy0 || Math.min(l.s.y, l.t.y) > vy1) return;
      const st = REL_STYLE[l.type] || REL_STYLE.social;
      const sameGroup = l.s.ref.group === l.t.ref.group;
      const isHover = l === hoverLink;
      const target = (!focus || (hot.has(l.s.id) && hot.has(l.t.id))) ? 1 : 0;
      l.actT += (target - l.actT) * 0.15;
      ctx.beginPath();
      ctx.strokeStyle = isHover ? st.color : mixHex(CSS_VARS.paper, st.color, l.actT);
      ctx.lineWidth = st.width * (0.7 + 0.3 * l.actT) * (sameGroup ? 1 : 0.78) * (isHover ? 1.9 : 1);
      ctx.globalAlpha = isHover ? 0.96 : (focus ? (0.06 + 0.94 * l.actT) : (sameGroup ? 0.52 : 0.22));
      ctx.setLineDash(st.dash);
      ctx.moveTo(l.s.x, l.s.y);
      ctx.lineTo(l.t.x, l.t.y);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    const labelQueue = [];
    nodes.forEach(n => {
      if (!visibleNode(n)) return;
      // 节点半径外扩 1.4 倍，覆盖选中呼吸环与描边后再判断是否在视口内
      if (n.x + n.r * 1.4 < vx0 || n.x - n.r * 1.4 > vx1 ||
          n.y + n.r * 1.4 < vy0 || n.y - n.r * 1.4 > vy1) return;
      const targetDim = (focus && !hot.has(n.id)) ? 1 : 0;
      n.dimT += (targetDim - n.dimT) * 0.16;
      const targetSel = n.id === selectId ? 1 : 0;
      n.selT += (targetSel - n.selT) * 0.18;

      const color = GROUP_COLOR[n.ref.group] || CSS_VARS.ink3;
      const type = n.ref.type;
      const breathe = 1 + n.selT * (0.055 + 0.022 * Math.sin(now / 320));
      const shape = type === 'org' ? 1.02 : type === 'item' ? 0.88 : type === 'creature' ? 0.98 : 1;
      // 整图缩得很远时给节点保底屏幕尺寸，避免 471 个节点缩成一片小点
      const rr = Math.max(n.r * shape, 5.2 / Math.max(view.k, 0.1)) * breathe;
      ctx.globalAlpha = 1 - n.dimT * 0.72;

      // 选中 / 悬停的朱砂光环：选中带呼吸扩散，悬停只描一圈轻环
      const isHover = n.id === hoverId;
      if (n.selT > 0.015 || isHover) {
        const hoverOnly = isHover && n.selT < 0.08;
        ctx.beginPath();
        ctx.arc(n.x, n.y, rr + (hoverOnly ? 5.5 : 4 + 4 * n.selT), 0, Math.PI * 2);
        ctx.strokeStyle = withAlpha(CSS_VARS.crimson,
          hoverOnly ? 0.42 : Math.min(0.62, 0.18 + 0.4 * n.selT));
        ctx.lineWidth = hoverOnly ? 1.2 : 1.6;
        ctx.stroke();
      }

      if (type === 'org') {
        nodePath(n, rr);
        ctx.fillStyle = mixHex(CSS_VARS.paper2, color, 0.2);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.7;
        ctx.stroke();
      } else if (type === 'item') {
        nodePath(n, rr);
        ctx.fillStyle = mixHex(CSS_VARS.paper2, color, 0.5);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.1;
        ctx.stroke();
      } else {
        nodePath(n, rr);
        ctx.fillStyle = color;
        ctx.fill();
        if (type === 'creature') {
          ctx.strokeStyle = mixHex(color, CSS_VARS.ink, 0.28);
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }

      // character / org / item / creature 四类一律绘制类型图标，不再按度数分两套阈值
      drawNodeTypeIcon(type, n.x, n.y, Math.max(rr * 0.96, 6.4));

      if (n.selT > 0.05) {
        nodePath(n, rr);
        ctx.lineWidth = 1.4 + 1.1 * n.selT;
        ctx.strokeStyle = withAlpha(CSS_VARS.crimson, 0.35 + 0.55 * n.selT);
        ctx.stroke();
      } else if (n.id === selectId) {
        nodePath(n, rr);
        ctx.lineWidth = 2.2;
        ctx.strokeStyle = CSS_VARS.crimson;
        ctx.stroke();
      }

      if (!targetDim && (n.selT > 0.2 || n.id === hoverId || view.k > 1.45 || topLabels.has(n.id))) {
        labelQueue.push({
          n, rr,
          alpha: (1 - n.dimT) * (0.55 + 0.45 * n.selT),
          bold: n.selT > 0.2 || n.id === hoverId,
        });
      }
    });
    ctx.globalAlpha = 1;

    // 标签按选中优先、度数次之排序；默认缩放下做屏幕空间避让，避免中心节点压字
    labelQueue.sort((a, b) => (b.n.selT - a.n.selT) || (b.n.d - a.n.d));
    const labelBoxes = relLabelBoxes.slice();
    labelQueue.forEach(({ n, rr, alpha, bold }) => {
      ctx.save();
      ctx.translate(n.x, n.y + rr + 11 / Math.max(view.k, 0.5));
      ctx.scale(1 / view.k, 1 / view.k);
      ctx.font = `${bold ? '600 ' : ''}12px ${CSS_VARS.sans}`;
      ctx.textAlign = 'center';
      const sx = view.x + n.x * view.k;
      const sy = view.y + (n.y + rr + 11 / Math.max(view.k, 0.5)) * view.k;
      const wKey = (bold ? 'b' : 'n') + n.name;
      let tw = labelWidthCache.get(wKey);
      if (tw === undefined) {
        tw = ctx.measureText(n.name).width;
        labelWidthCache.set(wKey, tw);
      }
      const box = { x1: sx - tw / 2 - 2, y1: sy - 13, x2: sx + tw / 2 + 2, y2: sy + 3 };
      const overlaps = labelBoxes.some(b =>
        box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1);
      if (view.k <= 1.45 && n.selT <= 0.2 && overlaps) { ctx.restore(); return; }
      labelBoxes.push(box);
      ctx.globalAlpha = alpha;
      ctx.lineWidth = 3;
      ctx.strokeStyle = withAlpha(CSS_VARS.paper2, 0.92);
      ctx.strokeText(n.name, 0, 0);
      ctx.fillStyle = CSS_VARS.ink;
      ctx.fillText(n.name, 0, 0);
      ctx.restore();
    });
    ctx.globalAlpha = 1;

    // 点击/切换节点时的扩散波纹
    for (let i = ripples.length - 1; i >= 0; i--) {
      const r = ripples[i];
      r.t += 0.026;
      if (r.t >= 1) { ripples.splice(i, 1); continue; }
      const n = r.n;
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r + 5 + r.t * 34, 0, Math.PI * 2);
      ctx.strokeStyle = withAlpha(CSS_VARS.crimson, (1 - r.t) * 0.34);
      ctx.lineWidth = 1.4 * (1 - r.t) + 0.4;
      ctx.stroke();
    }
    ctx.restore();

    ctx.save();
    drawRelationLabels(focus, hot);
    drawLinkTooltip();
    ctx.restore();
  }

  function loop() {
    const now = performance.now();
    if (!graphVisible()) { requestAnimationFrame(loop); return; }

    // 首次拿到实体数据后：优先复用上次的布局坐标，没有缓存才启动预热
    if (!layoutWarmed && nodes.length) {
      if (loadLayoutCache()) {
        layoutWarmed = true;
        alpha = 0;
        fitView();
        needsDraw = true;
      } else {
        beginWarmLayout();
      }
    }

    stepCamera(now);
    if (warmLeft > 0) {
      const chunk = Math.min(warmLeft, 12);
      for (let i = 0; i < chunk; i++) tick();
      warmLeft -= chunk;
      if (warmLeft === 0) finishWarmLayout();
    } else {
      tick();
    }

    // 只有布局在动、交互动画未结束、或状态刚变化时才重绘
    const settling = warmLeft > 0 || alpha >= 0.008;
    if (wasSettling && !settling) saveLayoutCache();   // 布局刚停下：把最新坐标写回缓存
    wasSettling = settling;
    const animating = !!camAnim || ripples.length > 0 || selectId != null || now < animUntil;
    if (settling || animating || needsDraw) {
      draw();
      needsDraw = false;
    }
    requestAnimationFrame(loop);
  }



/* Novel Atlas viewer · 图谱交互与详情面板
   职责：命中测试 / 拖拽 / 选择 / 侧栏详情 */
  function toWorld(px, py) { return { x: (px - view.x) / view.k, y: (py - view.y) / view.k }; }
  function toScreen(n) { return { x: n.x * view.k + view.x, y: n.y * view.k + view.y }; }
  function relLabel(l) { return l.ref.label || REL_CN[l.type] || '关系'; }

  /* 悬停状态变化时请求重绘：轻悬停也要画朱砂光环，不能等下一次选中/相机动画 */
  function setGraphHover(id, link) {
    if (hoverId === id && hoverLink === link) return;
    hoverId = id; hoverLink = link;
    needsDraw = true;
    animUntil = performance.now() + 260;
  }

  function pickLink(px, py) {
    let best = null, bestD = 5.5;
    links.forEach(l => {
      if (!visibleLink(l)) return;
      const a = toScreen(l.s), b = toScreen(l.t);
      const vx = b.x - a.x, vy = b.y - a.y;
      const len2 = vx * vx + vy * vy || 1;
      const t = Math.max(0, Math.min(1, ((px - a.x) * vx + (py - a.y) * vy) / len2));
      const qx = a.x + vx * t, qy = a.y + vy * t;
      const d = Math.hypot(px - qx, py - qy);
      if (d < bestD) { bestD = d; best = l; }
    });
    return best;
  }
  function pick(px, py) {
    const p = toWorld(px, py);
    let best = null, bestD = Infinity;
    nodes.forEach(n => {
      if (!visibleNode(n)) return;
      const d = Math.hypot(n.x - p.x, n.y - p.y);
      // 与绘制保持一致的保底半径，缩得很远时也能点中
      const hitR = Math.max(n.r, 5.2 / Math.max(view.k, 0.1)) + 6;
      if (d < hitR && d < bestD) { bestD = d; best = n; }
    });
    return best;
  }

  let dragNode = null, panning = false, last = null, moved = false, clickedEmpty = false;
  let pressNode = null;              // 按下时命中的节点：抬手没移动就直接选中
  let pressStart = null;             // 按下位置：触屏轻点的位移阈值
  const activePointers = new Map();  // pointerId → { x, y }，双指缩放用
  let pinch = null;                  // { d, k, world }：起始指距、起始缩放、锚点世界坐标

  function canvasPos(e) {
    const rect = canvas.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }
  function pinchAnchor() {
    const [a, b] = [...activePointers.values()];
    const rect = canvas.getBoundingClientRect();
    const mx = (a.x + b.x) / 2 - rect.left, my = (a.y + b.y) / 2 - rect.top;
    return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, k: view.k, world: toWorld(mx, my) };
  }
  function endGesture() {
    dragNode = null; panning = false; last = null;
    clickedEmpty = false; pressNode = null; pressStart = null;
    canvas.classList.remove('dragging');
  }

  canvas.addEventListener('pointerdown', e => {
    const mouse = e.pointerType === 'mouse';
    if (mouse && e.button !== 0 && e.button !== 2) return;   // 只认左键与右键
    if (!mouse) e.preventDefault();   // 触屏：别让页面滚动/缩放抢走手势
    camAnim = null;
    activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器忽略 */ }

    // 第二根手指落下：进入双指缩放，丢掉单指状态
    if (activePointers.size === 2) {
      endGesture();
      pinch = pinchAnchor();
      setGraphHover(null, null);
      canvas.classList.add('dragging');
      return;
    }
    if (activePointers.size > 2) return;

    const p = canvasPos(e);
    const n = pick(p.x, p.y);
    moved = false;
    pressStart = { x: e.clientX, y: e.clientY };
    if (mouse && e.button === 2) {
      // 右键与地图一致：只平移，不抓节点、不选中，也不弹浏览器菜单
      dragNode = null; pressNode = null; clickedEmpty = false;
      panning = true; last = { x: e.clientX, y: e.clientY };
    } else if (n) {
      // 鼠标左键 / 触屏：按在节点上就抓节点；位移很小时抬手算轻点选中。
      // 之前触屏一律平移，导致手机上节点既不能拖、轻点也常被微小抖动判定成拖动。
      clickedEmpty = false; pressNode = n;
      dragNode = n; n.fixed = true; n._px = e.clientX; n._py = e.clientY;
      panning = false; last = null;
      setGraphHover(null, null);
    } else {
      // 空白处：鼠标左键 / 单指平移
      clickedEmpty = true; pressNode = null;
      dragNode = null; panning = true; last = { x: e.clientX, y: e.clientY };
      setGraphHover(null, null);
    }
    canvas.classList.add('dragging');
  });

  // canvas 会被浏览器当成「图片」，右键默认弹「图片另存为 / 复制图片」。
  // 地图早就阻止了，图谱这里补上；右键拖拽的平移逻辑在上面。
  canvas.addEventListener('contextmenu', e => e.preventDefault());

  window.addEventListener('pointermove', e => {
    if (activePointers.has(e.pointerId)) activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    // 双指缩放：以两指中点为锚，缩放同时跟随中点平移
    if (pinch && activePointers.size >= 2) {
      const [a, b] = [...activePointers.values()];
      const rect = canvas.getBoundingClientRect();
      const mx = (a.x + b.x) / 2 - rect.left, my = (a.y + b.y) / 2 - rect.top;
      const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
      const fit = view.fitK || view.k || 1;
      const z = Math.max(0.35, Math.min(6, (pinch.k / fit) * (d / pinch.d)));
      view.k = fit * z;
      view.x = mx - pinch.world.x * view.k;
      view.y = my - pinch.world.y * view.k;
      return;
    }

    const slop = e.pointerType === 'mouse' ? 3 : 10;
    if (dragNode) {
      const p = canvasPos(e);
      if (Math.hypot(e.clientX - dragNode._px, e.clientY - dragNode._py) > slop) moved = true;
      const w = toWorld(p.x, p.y);
      dragNode.x = w.x; dragNode.y = w.y;
      alpha = Math.max(alpha, 0.28);
      return;
    }
    if (panning && last) {
      if (!moved && pressStart &&
          Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) > slop) moved = true;
      view.x += e.clientX - last.x; view.y += e.clientY - last.y;
      last = { x: e.clientX, y: e.clientY };
      return;
    }
    // 以下只服务鼠标悬停：触屏没有 hover，别在拖动时反复算命中
    if (e.pointerType !== 'mouse' || e.target !== canvas) { setGraphHover(null, null); return; }
    const p = canvasPos(e);
    if (p.x < 0 || p.y < 0 || p.x > W || p.y > H) { setGraphHover(null, null); return; }
    const n = pick(p.x, p.y);
    setGraphHover(n ? n.id : null, n ? null : pickLink(p.x, p.y));
    pointer = { x: p.x, y: p.y };
    canvas.style.cursor = (n || hoverLink) ? 'pointer' : 'grab';
  });

  function onPointerEnd(e) {
    if (!activePointers.has(e.pointerId)) return;   // 只处理自己按下过的指针
    activePointers.delete(e.pointerId);
    try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* 指针已释放 */ }

    if (pinch) {
      if (activePointers.size >= 2) { pinch = pinchAnchor(); return; }
      pinch = null;
      if (activePointers.size === 1) {
        // 还剩一指：以它当前位置继续平移，避免抬手瞬间图跳一下
        const [p] = [...activePointers.values()];
        dragNode = null; panning = true; moved = true;
        last = { x: p.x, y: p.y };
        return;
      }
      endGesture();
      return;
    }

    if (dragNode) {
      const n = dragNode;
      const dist = Math.hypot(e.clientX - n._px, e.clientY - n._py);
      const tapSlop = e.pointerType === 'mouse' ? 6 : 12;
      if (dist < tapSlop) select(n.id);
      else { n.fixed = false; saveLayoutCache(); }   // 手动拖过节点，记住这次布局
    } else if (pressNode && !moved) {
      select(pressNode.id);                    // 触屏轻点节点
    } else if (clickedEmpty && !moved) {
      selectId = null; closePanel();
    }
    endGesture();
  }
  window.addEventListener('pointerup', onPointerEnd);
  window.addEventListener('pointercancel', onPointerEnd);

  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    camAnim = null;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const before = toWorld(mx, my);
    // 倍数作用于「适配比例」，与地图 zoomMapBy 同一套语义。
    // fitView 算出的 k 随节点分布与视口在 0.42–1.4 之间浮动，用绝对上限（原 3.2）
    // 会让布局紧凑的书只能放大一点点，布局稀疏的书又能放到很大。
    const fit = view.fitK || view.k || 1;
    const z = Math.max(0.35, Math.min(6, (view.k / fit) * (e.deltaY < 0 ? 1.1 : 0.9)));
    view.k = fit * z;
    const after = toWorld(mx, my);
    view.x += (after.x - before.x) * view.k;
    view.y += (after.y - before.y) * view.k;
  }, { passive: false });

  canvas.addEventListener('dblclick', () => {
    nodes.forEach(n => { n.fixed = false; });
    alpha = 0.5;
    setTimeout(fitView, 60);
  });

  /* ================= 详情面板 ================= */
  const panel = document.getElementById('panel');
  const panelBody = document.getElementById('panelBody');

  function closePanel(keepSelection) {
    panel.classList.remove('open');
    const mobile = window.matchMedia('(max-width: 900px)').matches;
    // 手机端面板全屏，点 × 只是收起面板，保留选中态让图谱继续虚化；
    // 切视图 / 点空白仍会清空，避免选中状态串到别的页面。
    if (!(keepSelection && mobile)) selectId = null;
  }
  function animatePanelBody() {
    panelBody.classList.remove('switch-in');
    void panelBody.offsetWidth;
    panelBody.classList.add('switch-in');
  }
  document.getElementById('panelClose').addEventListener('click', () => closePanel(true));
  // Esc 同 ×：面板打开时才响应，避免抢掉搜索框与地图的 Esc
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && panel.classList.contains('open')) closePanel(true);
  });

  function relColor(t) { return (REL_STYLE[t] || REL_STYLE.social).color; }

  /* 实体面板分区折叠阈值：仅超过阈值才默认折叠，未超阈值保持展开（每次选中重算） */
  const ENT_FOLD_LIMITS = { power: 5, relations: 8, foreshadows: 5 };

  function fillPowerHistory(host, e) {
    const h = e.power_history || [];
    if (!h.length) { host.remove(); return; }
    const list = host.querySelector('.power-list');
    h.forEach(p => {
      const row = tplEl('tpl-power-history-row');
      row.querySelector('.power-ch').textContent = `第 ${p.ch} 章`;
      row.querySelector('.power-realm').textContent = powerFull(p);
      if (p.note) row.querySelector('.power-note').textContent = ' · ' + p.note;
      else row.querySelector('.power-note').remove();
      list.append(row);
    });
  }

  function select(id, opts = {}) {
    const rec = allById.get(id);
    if (!rec) return;
    if (rec._kind !== 'entity') { renderLite(rec); return; }
    // 详情抽屉在百科 / 图鉴 / 境界等视图里也能打开：调整图谱筛选、节点脉冲与
    // 镜头居中只属于图谱视图，别的视图里做只会悄悄改掉图谱状态（bug #82）。
    const inGraph = curView === 'graph';
    if (inGraph) ensureNodeVisible(id);
    selectId = id;
    const e = rec;
    const neighbors = links.filter(l => l.s.id === id || l.t.id === id)
      .map(l => ({ other: l.s.id === id ? l.t : l.s, rel: l.ref }))
      .sort((a, b) => (b.rel.weight || 0) - (a.rel.weight || 0));

    const power = powerAt(id);
    const myForeshadows = FORESHADOWS.filter(f =>
      (f.content || '').includes(e.name) ||
      (f.note || '').includes(e.name));

    panelBody.replaceChildren(cloneTpl('tpl-panel-entity'));
    const iconHost = panelBody.querySelector('.ent-icon-lg');
    const ic = entityIcon(e.type, 'entity-icon-lg');
    if (ic) iconHost.append(ic);
    const nameText = panelBody.querySelector('.ent-name-text');
    nameText.textContent = e.name;
    nameText.after(...buildEntityTagNodes(e, entityTagCtx(), 'name'));
    panelBody.querySelector('.ent-meta').textContent =
      `${TYPE_NAME[e.type] || ''} · 第 ${e.first_ch} 章登场${e.last_ch ? ` · 第 ${e.last_ch} 章退场` : ''}` +
      `${power ? ` · 当前 ${powerFull(power)}` : ''}`;
    const grp = panelBody.querySelector('.chip.grp');
    grp.style.background = GROUP_COLOR[e.group] || '#999';
    grp.textContent = e.group;
    const aliasHost = panelBody.querySelector('.alias-chips');
    (e.aliases || []).forEach(a => {
      const chip = tplEl('tpl-chip');
      chip.textContent = a;
      aliasHost.append(chip);
    });
    const descEl = panelBody.querySelector('.ent-desc');
    descEl.textContent = e.desc || '';
    descEl.append(...buildEntityTagNodes(e, entityTagCtx(), 'desc'));

    const attrsSec = panelBody.querySelector('.ent-attrs');
    if (e.attrs) {
      const attrsEl = attrsSec.querySelector('.attrs');
      Object.entries(e.attrs).forEach(([k, v], i) => {
        if (i) attrsEl.append(document.createElement('br'));
        const pair = cloneTpl('tpl-attr-pair');
        pair.querySelector('b').textContent = k;
        pair.querySelector('span').textContent = ' · ' + v;
        attrsEl.append(pair);
      });
    } else attrsSec.remove();

    fillPowerHistory(panelBody.querySelector('.ent-power-history'), e);
    const relHost = panelBody.querySelector('.ent-relations');
    neighbors.forEach(n => {
      const item = tplEl('tpl-rel-item');
      item.dataset.goto = n.other.id;
      item.querySelector('.rel-dot').style.background = relColor(n.rel.type);
      const nameEl = item.querySelector('.rel-name');
      const rowIcon = entityIcon(n.other.ref.type, 'entity-icon-sm');
      if (rowIcon) nameEl.append(rowIcon);
      nameEl.append(document.createTextNode(n.other.name));
      item.querySelector('.rel-label').textContent = n.rel.label || REL_CN[n.rel.type] || '';
      relHost.append(item);
    });

    const fsTitle = panelBody.querySelector('.ent-fs-title');
    const fsHost = panelBody.querySelector('.ent-foreshadows');
    if (myForeshadows.length) {
      myForeshadows.forEach(f => {
        const item = tplEl('tpl-rel-item');
        item.querySelector('.rel-dot').style.background = STATUS_META[fsStatus(f)].color;
        const nameEl = item.querySelector('.rel-name');
        nameEl.style.fontSize = '14px';
        nameEl.textContent = f.content;
        item.querySelector('.rel-label').remove();
        fsHost.append(item);
      });
    } else {
      const fsSection = panelBody.querySelector('.ent-fs-section');
      if (fsSection) fsSection.remove();
      else { fsTitle.remove(); fsHost.remove(); }
    }
    // 三区折叠：写计数并按阈值重算开合（不保存跨人物状态，空数据区已整块移除）
    const entFoldCounts = {
      power: (e.power_history || []).length,
      relations: neighbors.length,
      foreshadows: myForeshadows.length
    };
    panelBody.querySelectorAll('details[data-ent-fold]').forEach(d => {
      const key = d.dataset.entFold;
      const n = entFoldCounts[key] || 0;
      const num = d.querySelector('.ent-fold-n');
      if (num) num.textContent = key === 'power' ? `· ${n} 条` : `· ${n}`;
      d.open = n <= ENT_FOLD_LIMITS[key];
    });
    panel.classList.add('open');
    animatePanelBody();
    const picked = nodeById.get(id);
    if (inGraph) {
      pulseNode(picked);
      if (opts.center && picked) centerOn(picked, true);
    }
    panelBody.querySelectorAll('[data-goto]').forEach(el => {
      el.addEventListener('click', () => {
        const t = el.getAttribute('data-goto');
        select(t, { center: true });
      });
    });
  }

  function renderLite(r, opts) {
    const kindCn = r.type === 'org' ? '势力' : r._kind === 'place' ? '地点' : '设定';
    panelBody.replaceChildren(cloneTpl('tpl-panel-lite'));
    const iconHost = panelBody.querySelector('.ent-icon-lg');
    const ic = r.type ? entityIcon(r.type, 'entity-icon-lg') : null;
    if (ic) iconHost.append(ic);
    panelBody.querySelector('.ent-name-text').textContent = r.name;
    panelBody.querySelector('.ent-meta').textContent =
      `${r.type ? TYPE_NAME[r.type] : kindCn} · 第 ${r.first_ch || '?'} 章出现`;
    const extra = panelBody.querySelector('.lite-extra');
    if (r.parent) {
      const p = allById.get(r.parent);
      if (p) {
        const line = tplEl('tpl-chip-line');
        line.querySelector('.chip').textContent = `上级：${p.name}`;
        extra.append(line);
      }
    }
    if (r._kind === 'concept' && r.kind) {
      const line = tplEl('tpl-chip-line');
      line.querySelector('.chip').textContent =
        { worldview: '世界观', golden_finger: '金手指', technique: '功法',
          item_grade: '品阶', organization_rule: '组织规则', prophecy: '预言' }[r.kind] || r.kind;
      extra.append(line);
    }
    const covered = opts && Array.isArray(opts.places) ? opts.places : [];
    if (covered.length) {
      const sec = document.createElement('div');
      sec.className = 'lite-places';
      const title = document.createElement('div');
      title.className = 'sec-title';
      title.textContent = `覆盖地点 · ${covered.length}`;
      const row = document.createElement('div');
      row.className = 'geo-chip-row';
      covered.forEach(pid => {
        const p = placeById.get(pid);
        if (!p) return;
        const b = tplEl('tpl-map-child-chip');
        b.dataset.mapDetail = pid;
        b.querySelector('.geo-chip-name').textContent = p.name;
        b.querySelector('.geo-chip-ch').textContent = `第${p.first_ch || '—'}章`;
        b.addEventListener('click', () => openMapDetail(pid));
        row.append(b);
      });
      sec.append(title, row);
      extra.append(sec);
    }
    panelBody.querySelector('.ent-desc').textContent = r.desc || '';

    const rulesSec = panelBody.querySelector('.lite-rules');
    if (r.rules && r.rules.length) {
      const host = rulesSec.querySelector('.attrs');
      r.rules.forEach((x, i) => {
        if (i) host.append(document.createElement('br'));
        host.append(document.createTextNode('· ' + x));
      });
    } else rulesSec.remove();
    const limitsSec = panelBody.querySelector('.lite-limits');
    if (r.limits && r.limits.length) {
      const host = limitsSec.querySelector('.attrs');
      host.style.color = 'var(--crimson)';
      r.limits.forEach((x, i) => {
        if (i) host.append(document.createElement('br'));
        host.append(document.createTextNode('· ' + x));
      });
    } else limitsSec.remove();
    panel.classList.add('open');
    animatePanelBody();
  }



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
      nameEl.append(...buildEntityTagNodes(it, entityTagCtx(), 'name'));
      if (typeof it.first_ch === 'number' && it.first_ch > 0) {
        const chTag = document.createElement('span');
        chTag.className = 'wk-ch';
        chTag.textContent = `第 ${it.first_ch} 章`;
        nameEl.append(chTag);
      }
      const descEl = card.querySelector('.d');
      descEl.textContent = (it.desc || '').slice(0, 64);
      descEl.append(...buildEntityTagNodes(it, entityTagCtx(), 'desc'));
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
    out.push(...buildEntityTagNodes(info, entityTagCtx(), 'geo-badges'));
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
    descEl.append(...buildEntityTagNodes(p, entityTagCtx(), 'desc'));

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



/* Novel Atlas viewer · 地图数据模型与视图变换
   职责：M1/M2/2D 模型 / 分层 / 缩放 / drawMap 调度 */
  /* ================= 地图视图（M1 拓扑 / M2 证据化示意） ================= */
  // 空间关系可选：缺失或空 list 时 M2 自动回退 M1，不算错误
  let SPATIAL = Array.isArray(D.spatial_relations) ? D.spatial_relations : [];
  // 示意布局可选：data.map_layout（v2 契约），缺失时 2D 回退拓扑
  let MAP_LAYOUT = (D.map_layout && D.map_layout.mode === 'schematic') ? D.map_layout : null;
  // 有 direction/distance 证据的端点集合（徽标判定）
  const evidenceEndpoints = new Set();
  SPATIAL.forEach(r => {
    if (r.kind === 'direction' || r.kind === 'distance') { evidenceEndpoints.add(r.s); evidenceEndpoints.add(r.t); }
  });

  // 懒加载把 spatial 切片注入后，这些值必须跟着换，不能停在首屏的空值。
  function refreshMapData() {
    SPATIAL = Array.isArray(D.spatial_relations) ? D.spatial_relations : [];
    MAP_LAYOUT = (D.map_layout && D.map_layout.mode === 'schematic') ? D.map_layout : null;
    if (MAP_LAYOUT) mapRestoreSavedLayout();
    if (typeof ATLAS !== 'undefined') {
      ATLAS = (MAP_LAYOUT && MAP_LAYOUT.atlas) || {};
      ATLAS_THEME = Object.assign({
        ink: '#3B332A', accent: '#A66A45', seal: '#A93828', paper: '#E8DCC5',
        water: '#6E8E96', route: '#8A7254', muted: '#8D8070'
      }, ATLAS.palette || {});
    }
    evidenceEndpoints.clear();
    mapSubtreeCache.clear();
    mapRootColor.clear();
    SPATIAL.forEach(r => {
      if (r.kind === 'direction' || r.kind === 'distance') {
        evidenceEndpoints.add(r.s); evidenceEndpoints.add(r.t);
      }
    });
    mapModel = null;
  }
  const SPATIAL_KIND_CN = {
    direction: '方位', distance: '距离', contain: '包含', adjacent: '相邻',
    portal: '传送', travel_path: '航线/路径', road: '道路', river: '河流',
    separated_by: '相隔', in_between: '介于'
  };
  const CONF_CN = { high: '高置信', medium: '中置信', low: '低置信' };
  const CONF_COLOR = { high: '#5A7A5E', medium: '#B8925A', low: '#9A9488' };
  const M2_KINDS = new Set(['direction', 'distance', 'contain', 'adjacent']);
  // 方向语义统一为「s 位于 t 的该方位」；向量 [x, y]，x 东正、y 南正
  const DIR_VEC = {
    north_of: [0, -1], south_of: [0, 1], west_of: [-1, 0], east_of: [1, 0],
    northeast_of: [1, -1], northwest_of: [-1, -1],
    southeast_of: [1, 1], southwest_of: [-1, 1]
  };

  // 三个子视图：map2d 示意 2D（默认）/ m2 证据方位（约束求解，原样保留）/ topo 拓扑树
  let mapMode = 'map2d';
  let mapLayer = null;        // m2 / topo 用：null=默认最大根层；'all'=总览
  let map2dLayer = 'all';
  let mapSlice = 'all';
  let mapPoliticalOn = true;
  const POLITICAL_PALETTE = ['#8A6A4A', '#5F7F55', '#5A6A8A', '#8A5A6A', '#6A5A8A'];
  let mapModel = null;
  let mapHoverNode = null, mapHoverEdge = null;
  let mapView = { x: 0, y: 0, k: 1 };
  let mapDragNode = null, mapPanning = false, mapLast = null, mapMoved = false, mapPressNode = null;
  let mapEditMode = false, mapDirty = false, mapEditSelected = null, mapEditRegion = null;
  let mapFsOn = false;
  let mapHoverRegion = null, mapHoverPolitical = null, mapDragRegion = null, mapDragStart = null;
  let mapRestoredLocal = false;
  // 节点挂载素材的整体放大倍数：绘制（60）与碰撞框（本文件 stampWorldSize）必须用同一个值
  const ATLAS_STAMP_SCALE = 1.4;
  // 显式 stamp 没写 w 的默认宽度（画布宽 %）：建筑类 2.25，其他 4.5。
  const ATLAS_STAMP_DEFAULT_W = { terrain: 14, water: 10, architecture: 2.25, vegetation: 6, stamp: 4.5 };
  const ATLAS_BUILDING_STAMP_IDS = new Set(['geo_l3_market_01', 'geo_l3_town_01', 'geo_l4_grand_hall_01']);
  const ATLAS_BUILDING_STAMP_DEFAULT_W = 2.25;
  function atlasStampDefaultW(asset) {
    if (!asset) return 5;
    if (asset.type === 'architecture') return ATLAS_STAMP_DEFAULT_W.architecture;
    if (asset.type === 'stamp' && ATLAS_BUILDING_STAMP_IDS.has(asset.id)) return ATLAS_BUILDING_STAMP_DEFAULT_W;
    return ATLAS_STAMP_DEFAULT_W[asset.type] || 5;
  }
  // 自由画布：canvasMode === 'free' 时坐标不再夹在 0–W / 0–H 画布内（编排拖出后自动标记）。
  function atlasFreeCanvas() {
    return !!(MAP_LAYOUT && MAP_LAYOUT.canvasMode === 'free');
  }
  // 画布尺寸：canvas = [W, H]（默认 [100,100]）；bounded 范围 0–W / 0–H
  function canvasSizeOf(l) {
    const c = l && l.canvas;
    return Array.isArray(c) && c.length === 2 && c.every(v => typeof v === 'number' && isFinite(v) && v > 0)
      ? { w: c[0], h: c[1] } : { w: 100, h: 100 };
  }
  function atlasCanvasSize() { return canvasSizeOf(MAP_LAYOUT); }

  const mapSubtreeCache = new Map();
  function mapSubtree(rootId) {
    if (!rootId) return new Set();
    if (mapSubtreeCache.has(rootId)) return mapSubtreeCache.get(rootId);
    const out = new Set([rootId]);
    const walk = id => (placeChildren.get(id) || []).forEach(c => { out.add(c.id); walk(c.id); });
    walk(rootId);
    mapSubtreeCache.set(rootId, out);
    return out;
  }

  /* ---------- 编排模式：节点/区块刚性平移（子树联动） ---------- */

  // 地形归属：name 匹配地点（同名或含完整地点名 ≥2 字），沿 places.parent 判是否在拖拽子树内；不读 region。
  function map2dTerrainInBlock(inBlock) {
    let nameIdx = null;
    const nameIndex = () => {
      if (nameIdx) return nameIdx;
      nameIdx = new Map();
      placeById.forEach(p => {
        if (!p || !p.name) return;
        if (!nameIdx.has(p.name)) nameIdx.set(p.name, []);
        nameIdx.get(p.name).push(p.id);
      });
      return nameIdx;
    };
    return f => {
      if (!f) return false;
      const name = typeof f.name === 'string' ? f.name.trim() : '';
      if (!name) return false;
      const idx = nameIndex();
      const exact = idx.get(name);
      if (exact && exact.some(inBlock)) return true;
      let hit = false;
      idx.forEach((ids, pname) => {
        if (hit || pname.length < 2 || !name.includes(pname)) return;
        if (ids.some(inBlock)) hit = true;
      });
      return hit;
    };
  }

  function map2dRegionAtWorld(wx, wy) {
    if (!mapModel || !mapModel.map2d) return null;
    let best = null, bestLv = -1, bestArea = Infinity;
    (mapModel.regions || []).forEach(r => {
      if (!Array.isArray(r.polygon) || r.polygon.length < 3) return;
      if (!atlas2dPolyContains([wx, wy], r.polygon)) return;
      const lv = r.level || 1;
      const area = Math.abs(atlas2dArea(r.polygon));
      if (lv > bestLv || (lv === bestLv && area < bestArea)) {
        best = r; bestLv = lv; bestArea = area;
      }
    });
    return best;
  }

  function map2dBlockBounds(layout, rootId, regionId) {
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    const terrainInBlock = map2dTerrainInBlock(inBlock);
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    };
    (layout.nodes || []).forEach(n => {
      if (inBlock(n.place) || inBlock(n.layer)) add(n.x, n.y);
    });
    const addRegion = r => {
      (r.polygon || []).forEach(p => add(p[0], p[1]));
      if (Array.isArray(r.label_at)) add(r.label_at[0], r.label_at[1]);
    };
    (layout.regions || []).forEach(r => {
      if ((regionId && r.id === regionId) || inBlock(r.layer)) addRegion(r);
    });
    (layout.political_regions || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (layerIn || (ps.length && ps.every(inBlock))) addRegion(pr);
    });
    (layout.routes || []).forEach(rt => {
      if (Array.isArray(rt.curve) && inBlock(rt.s) && inBlock(rt.t)) {
        rt.curve.forEach(p => add(p[0], p[1]));
      }
    });
    const terrain = layout.terrain || {};
    const addPts = pts => (pts || []).forEach(p => { if (Array.isArray(p)) add(p[0], p[1]); });
    (terrain.ridges || []).forEach(f => { if (terrainInBlock(f)) addPts(f.points); });
    (terrain.rivers || []).forEach(f => { if (terrainInBlock(f)) addPts(f.points); });
    (terrain.lakes || []).forEach(f => { if (terrainInBlock(f)) addPts(f.polygon); });
    (terrain.islets || []).forEach(f => { if (terrainInBlock(f)) add(f.x, f.y); });
    ((layout.atlas || {}).stamps || []).forEach(s => {
      if (s && !s.attach && inBlock(s.layer)) add(s.x, s.y);
    });
    return { minX, minY, maxX, maxY };
  }

  /* ---------- 区块指标：大小 / 位置 / 同 level 重叠 ---------- */
  // 与 scripts/novel_atlas/map/overlap.py 同口径：同 level = level 相同，重叠比例 = 交集 / 较小块。
  const MAP_REGION_OVERLAP_MIN = 0.005;
  const MAP_REGION_OVERLAP_GRID = 64;
  function map2dRegionParts(r) {
    if (!r) return [];
    if (Array.isArray(r.parts) && r.parts.length) return r.parts;
    if (Array.isArray(r.polygon) && r.polygon.length >= 3) {
      return [{ polygon: r.polygon, holes: r.holes || [] }];
    }
    return [];
  }
  function map2dRegionBounds(r) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    };
    map2dRegionParts(r).forEach(part => (part.polygon || []).forEach(p => add(p[0], p[1])));
    if (!Number.isFinite(minX)) return null;
    return {
      minX, minY, maxX, maxY,
      width: maxX - minX, height: maxY - minY,
      cx: (minX + maxX) / 2, cy: (minY + maxY) / 2
    };
  }
  function map2dRegionArea(r) {
    let total = 0;
    map2dRegionParts(r).forEach(part => {
      let a = Math.abs(atlas2dArea(part.polygon || []));
      (part.holes || []).forEach(h => { a -= Math.abs(atlas2dArea(h)); });
      total += Math.max(0, a);
    });
    return total;
  }
  function map2dRegionContains(r, x, y) {
    const pt = [x, y];
    return map2dRegionParts(r).some(part =>
      atlas2dPolyContains(pt, part.polygon || [])
      && !(part.holes || []).some(h => atlas2dPolyContains(pt, h)));
  }
  function map2dRegionOverlap(a, b) {
    const ba = map2dRegionBounds(a), bb = map2dRegionBounds(b);
    if (!ba || !bb) return { area: 0, ratio: 0 };
    const x0 = Math.max(ba.minX, bb.minX), x1 = Math.min(ba.maxX, bb.maxX);
    const y0 = Math.max(ba.minY, bb.minY), y1 = Math.min(ba.maxY, bb.maxY);
    if (x1 <= x0 || y1 <= y0) return { area: 0, ratio: 0 };
    const denom = Math.min(map2dRegionArea(a), map2dRegionArea(b));
    if (!(denom > 0)) return { area: 0, ratio: 0 };
    const N = MAP_REGION_OVERLAP_GRID;
    let hit = 0;
    for (let j = 0; j < N; j++) {
      const y = y0 + (j + 0.5) * (y1 - y0) / N;
      for (let i = 0; i < N; i++) {
        const x = x0 + (i + 0.5) * (x1 - x0) / N;
        if (map2dRegionContains(a, x, y) && map2dRegionContains(b, x, y)) hit++;
      }
    }
    // 采样在边界会有误差，交集面积不超过较小块本身
    const area = Math.min((x1 - x0) * (y1 - y0) * hit / (N * N), denom);
    return { area, ratio: area / denom };
  }
  /* ---------- 固定有机底形 + 运行时局部鼓包 ----------
     节点在底形外时只在该方向做平顶余弦窗 lobe，其余顶点不变；回到底形内恢复。与 derived.py 同口径。 */
  const ATLAS_LOCAL_BULGE_MARGIN = 0.9;
  const ATLAS_LOCAL_BULGE_HALF_WIDTH = 0.32;
  const ATLAS_LOCAL_BULGE_PLATEAU = 0.06;
  const ATLAS_LOCAL_BULGE_GRID = 720;
  const ATLAS_LOCAL_BULGE_STEP = Math.PI * 2 / 360;
  const ATLAS_LOCAL_BULGE_TAU = Math.PI * 2;
  function atlasRound2(v) { return Math.floor(v * 100 + 0.5) / 100; }
  function atlasClonePoly(poly) {
    return Array.isArray(poly) ? poly.map(p => [p[0], p[1]]) : [];
  }
  function atlasClonePart(part) {
    const out = Object.assign({}, part, { polygon: atlasClonePoly(part && part.polygon) });
    if (part && Array.isArray(part.holes)) out.holes = part.holes.map(atlasClonePoly);
    return out;
  }
  function atlasPolyCentroid(poly) {
    let area = 0, cx = 0, cy = 0;
    const n = poly.length;
    for (let i = 0; i < n; i++) {
      const x1 = poly[i][0], y1 = poly[i][1];
      const x2 = poly[(i + 1) % n][0], y2 = poly[(i + 1) % n][1];
      const cr = x1 * y2 - x2 * y1;
      area += cr; cx += (x1 + x2) * cr; cy += (y1 + y2) * cr;
    }
    if (Math.abs(area) < 1e-9) {
      let sx = 0, sy = 0;
      poly.forEach(p => { sx += p[0]; sy += p[1]; });
      return [sx / n, sy / n];
    }
    return [cx / (3 * area), cy / (3 * area)];
  }
  function atlasRayPolyRadius(poly, cx, cy, dx, dy) {
    let best = Infinity;
    const n = poly.length;
    for (let i = 0; i < n; i++) {
      const ax = poly[i][0], ay = poly[i][1];
      const bx = poly[(i + 1) % n][0], by = poly[(i + 1) % n][1];
      const ex = bx - ax, ey = by - ay;
      const den = dx * ey - dy * ex;
      if (Math.abs(den) < 1e-12) continue;
      const qx = ax - cx, qy = ay - cy;
      const t = (qx * ey - qy * ex) / den;
      const u = (qx * dy - qy * dx) / den;
      if (t > 1e-9 && u >= -1e-9 && u <= 1 + 1e-9 && t < best) best = t;
    }
    return Number.isFinite(best) ? best : 0;
  }
  function atlasRegionBaseContains(basePoly, baseParts, pt) {
    const parts = (Array.isArray(baseParts) && baseParts.length)
      ? baseParts : [{ polygon: basePoly, holes: [] }];
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) continue;
      if (!atlas2dPolyContains(pt, poly)) continue;
      const holes = Array.isArray(part.holes) ? part.holes : [];
      if (holes.some(h => Array.isArray(h) && h.length >= 3 && atlas2dPolyContains(pt, h))) continue;
      return true;
    }
    return false;
  }
  function atlasLocalBulgeGeometry(basePoly, baseParts, nodePts) {
    if (!Array.isArray(basePoly) || basePoly.length < 3) return null;
    const c = atlasPolyCentroid(basePoly);
    const cx = c[0], cy = c[1];
    let area = 0;
    for (let i = 0; i < basePoly.length; i++) {
      const a = basePoly[i], b = basePoly[(i + 1) % basePoly.length];
      area += a[0] * b[1] - b[0] * a[1];
    }
    const reversed = area < 0;
    const ring = (reversed ? basePoly.slice().reverse() : basePoly).map(p => [p[0], p[1]]);
    const n = ring.length;
    const rayR = th => atlasRayPolyRadius(ring, cx, cy, Math.cos(th), Math.sin(th));
    const lobes = [];
    (nodePts || []).forEach(pt => {
      const dx = pt[0] - cx, dy = pt[1] - cy;
      const r = Math.hypot(dx, dy);
      if (r < 1e-9) return;
      const th = ((Math.atan2(dy, dx) % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
      // 只在节点确实落在底形（含离岸小岛）之外时鼓包：拖动中仍在底形内则边界保持不变
      if (!atlasRegionBaseContains(basePoly, baseParts, [pt[0], pt[1]])) {
        lobes.push([th, r + ATLAS_LOCAL_BULGE_MARGIN]);
      }
    });
    if (!lobes.length) return null;
    const angDiff = (a, b) => {
      const d = Math.abs(a - b) % ATLAS_LOCAL_BULGE_TAU;
      return d > Math.PI ? ATLAS_LOCAL_BULGE_TAU - d : d;
    };
    const win = d => {
      if (d <= ATLAS_LOCAL_BULGE_PLATEAU) return 1;
      if (d >= ATLAS_LOCAL_BULGE_HALF_WIDTH) return 0;
      return 0.5 * (1 + Math.cos(Math.PI * (d - ATLAS_LOCAL_BULGE_PLATEAU)
        / (ATLAS_LOCAL_BULGE_HALF_WIDTH - ATLAS_LOCAL_BULGE_PLATEAU)));
    };
    const lobeR = th => {
      let best = 0;
      for (let i = 0; i < lobes.length; i++) {
        const v = lobes[i][1] * win(angDiff(th, lobes[i][0]));
        if (v > best) best = v;
      }
      return best;
    };
    const fAt = th => lobeR(th) - rayR(th);
    const M = ATLAS_LOCAL_BULGE_GRID;
    const step = ATLAS_LOCAL_BULGE_TAU / M;
    const fs = new Array(M);
    let any = false;
    for (let k = 0; k < M; k++) {
      fs[k] = fAt(k * step);
      if (fs[k] > 0) any = true;
    }
    if (!any) return null;
    const intervals = [];
    let k0 = -1;
    for (let k = 0; k < M; k++) if (fs[k] <= 0) { k0 = k; break; }
    if (k0 === -1) {
      intervals.push([0, ATLAS_LOCAL_BULGE_TAU]);
    } else {
      let t = 0;
      while (t < M) {
        if (fs[(k0 + t) % M] <= 0) { t++; continue; }
        const start = t;
        while (t < M && fs[(k0 + t) % M] > 0) t++;
        let a0 = (k0 + start - 1) * step, a1 = (k0 + start) * step;
        let lo = 0, hi = 1;
        for (let it = 0; it < 30; it++) {
          const mid = (lo + hi) / 2;
          if (fAt(a0 + (a1 - a0) * mid) > 0) hi = mid; else lo = mid;
        }
        const left = a0 + (a1 - a0) * hi;
        let b0 = (k0 + t - 1) * step, b1 = (k0 + t) * step;
        lo = 0; hi = 1;
        for (let it = 0; it < 30; it++) {
          const mid = (lo + hi) / 2;
          if (fAt(b0 + (b1 - b0) * mid) > 0) lo = mid; else hi = mid;
        }
        const right = b0 + (b1 - b0) * lo;
        intervals.push([left, right]);
      }
    }
    const samples = [];
    intervals.forEach(([a, b]) => {
      const span = b - a;
      const cnt = Math.max(2, Math.ceil(span / ATLAS_LOCAL_BULGE_STEP));
      for (let i = 0; i <= cnt; i++) {
        const th = a + span * i / cnt;
        const R = Math.max(rayR(th), lobeR(th));
        samples.push({
          th: ((th % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU,
          pt: [atlasRound2(cx + Math.cos(th) * R), atlasRound2(cy + Math.sin(th) * R)]
        });
      }
    });
    const verts = [];
    for (let i = 0; i < n; i++) {
      const x = ring[i][0], y = ring[i][1];
      const dx = x - cx, dy = y - cy;
      const r = Math.hypot(dx, dy);
      const th = ((Math.atan2(dy, dx) % ATLAS_LOCAL_BULGE_TAU) + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
      const lr = r > 1e-9 ? lobeR(th) : 0;
      let vx = x, vy = y;
      if (lr > r + 1e-9) {
        vx = atlasRound2(cx + Math.cos(th) * lr);
        vy = atlasRound2(cy + Math.sin(th) * lr);
      }
      verts.push({ th, pt: [vx, vy] });
    }
    const buckets = Array.from({ length: n }, () => []);
    samples.forEach(s => {
      let bestEdge = -1, bestDelta = Infinity, bestT = 0;
      for (let i = 0; i < n; i++) {
        const th0 = verts[i].th, th1 = verts[(i + 1) % n].th;
        let delta = (th1 - th0 + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
        if (delta < 1e-9) delta = ATLAS_LOCAL_BULGE_TAU;
        if (delta > Math.PI) continue;
        const tt = (s.th - th0 + ATLAS_LOCAL_BULGE_TAU) % ATLAS_LOCAL_BULGE_TAU;
        if (tt <= delta + 1e-9 && delta < bestDelta) {
          bestDelta = delta; bestEdge = i; bestT = tt;
        }
      }
      if (bestEdge < 0) {
        let bd = Infinity;
        for (let i = 0; i < n; i++) {
          const d = Math.abs((s.th - verts[i].th + Math.PI) % ATLAS_LOCAL_BULGE_TAU - Math.PI);
          if (d < bd) { bd = d; bestEdge = i; bestT = 0; }
        }
      }
      buckets[bestEdge].push({ t: bestT, pt: s.pt });
    });
    const out = [];
    for (let i = 0; i < n; i++) {
      out.push(verts[i].pt);
      buckets[i].sort((a, b) => a.t - b.t).forEach(s => out.push(s.pt));
    }
    if (reversed) out.reverse();
    let partsOut = null;
    if (Array.isArray(baseParts) && baseParts.length) {
      partsOut = baseParts.map((part, idx) => {
        const np = Object.assign({}, part);
        if (idx === 0) np.polygon = out.map(p => [p[0], p[1]]);
        else if (Array.isArray(part.polygon)) np.polygon = atlasClonePoly(part.polygon);
        if (Array.isArray(part.holes)) np.holes = part.holes.map(atlasClonePoly);
        return np;
      });
    }
    return { polygon: out, parts: partsOut };
  }
  function atlasRegionBaseGeometry(r) {
    const hasParts = Array.isArray(r.parts) && r.parts.length > 0;
    const rawPoly = (Array.isArray(r.polygon) && r.polygon.length >= 3)
      ? r.polygon : (hasParts && r.parts[0] ? r.parts[0].polygon : r.polygon);
    const poly = hasParts
      ? atlasClonePoly(rawPoly)
      : atlasClonePoly(atlasRoundPolygon(rawPoly || [], ATLAS_REGION_ROUND_RADIUS));
    let parts = null;
    if (hasParts) {
      parts = r.parts.map(atlasClonePart);
      parts[0].polygon = atlasClonePoly(poly);
    }
    return { polygon: poly, parts };
  }
  function map2dRegionNodePoints(r, nodes) {
    const own = map2dRegionPlace(r);
    if (!own) return [];
    const sub = mapSubtree(own.id);
    const pts = [];
    (nodes || []).forEach(n => { if (sub.has(n.id)) pts.push([n.x, n.y]); });
    return pts;
  }
  function atlasRegionWithLocalBulges(r, nodes) {
    const base = r._base;
    if (!base || !Array.isArray(base.polygon) || base.polygon.length < 3) return r;
    const out = atlasLocalBulgeGeometry(base.polygon, base.parts, map2dRegionNodePoints(r, nodes));
    const reg = Object.assign({}, r);
    if (!out) {
      reg.polygon = atlasClonePoly(base.polygon);
      if (base.parts) reg.parts = base.parts.map(atlasClonePart);
      else delete reg.parts;
      return reg;
    }
    reg.polygon = out.polygon;
    if (out.parts) reg.parts = out.parts;
    else if (base.parts) reg.parts = base.parts.map(atlasClonePart);
    return reg;
  }
  /* ---------- 势力面：固定底形 + 下属位置局部鼓包（与地理区块同机制） ---------- */
  function politicalMemberIds(pr) {
    const out = new Set();
    const places = (pr && Array.isArray(pr.places)) ? pr.places : [];
    places.forEach(pid => {
      mapSubtree(pid).forEach(id => out.add(id));
    });
    return out;
  }
  // 下属区块：解析地点或 layer 落在成员子树内（行政祖先区块不算下属，不整块并入）
  function politicalIsMemberRegion(r, memberIds) {
    if (!r || !memberIds) return false;
    const own = map2dRegionPlace(r);
    return !!((own && memberIds.has(own.id)) || (r.layer && memberIds.has(r.layer)));
  }
  function politicalTargetPoints(memberIds, nodes, regions) {
    const pts = [], seen = new Set();
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      const key = x + ',' + y;
      if (seen.has(key)) return;
      seen.add(key);
      pts.push([x, y]);
    };
    // 主图隐藏的嵌套 L3/L4 成员不撑势力面轮廓（与落盘底形取点同口径）
    (nodes || []).forEach(n => { if (memberIds.has(n.id) && !n.mainHidden) add(n.x, n.y); });
    (regions || []).forEach(r => {
      if (!politicalIsMemberRegion(r, memberIds)) return;
      map2dRegionParts(r).forEach(part => {
        (part.polygon || []).forEach(p => { if (Array.isArray(p)) add(p[0], p[1]); });
      });
    });
    return pts;
  }
  function politicalEffectivePolygon(basePoly, memberIds, nodes, regions) {
    if (!Array.isArray(basePoly) || basePoly.length < 3) return atlasClonePoly(basePoly);
    const out = atlasLocalBulgeGeometry(basePoly, null, politicalTargetPoints(memberIds, nodes, regions));
    return out && Array.isArray(out.polygon) ? out.polygon : atlasClonePoly(basePoly);
  }
  function mapRefreshPoliticalRegions(moved, regionId) {
    if (!mapModel || !mapModel.map2d) return;
    (mapModel.political || []).forEach(pr => {
      if (!pr._base || !Array.isArray(pr._base.polygon) || pr._base.polygon.length < 3) return;
      const memberIds = politicalMemberIds(pr);
      let affected = false;
      memberIds.forEach(id => { if (moved.has(id)) affected = true; });
      if (!affected && regionId) {
        const r = (mapModel.regions || []).find(x => x.id === regionId);
        affected = politicalIsMemberRegion(r, memberIds);
      }
      if (!affected) return;
      pr.polygon = politicalEffectivePolygon(pr._base.polygon, memberIds, mapModel.nodes, mapModel.regions);
      pr.label_at = Array.isArray(pr._base.label_at) ? pr._base.label_at.slice()
        : politicalLabelAnchor(pr.polygon, pr.name, mapModel.regions, mapModel.nodes);
    });
  }
  function mapRefreshLocalRegions(rootId, regionId) {
    if (!mapModel || !mapModel.map2d) return;
    const moved = mapSubtree(rootId);
    const movedNodeIds = new Set();
    (mapModel.nodes || []).forEach(n => {
      if (moved.has(n.id) || (n.layer && moved.has(n.layer))) movedNodeIds.add(n.id);
    });
    (mapModel.regions || []).forEach(r => {
      if (!r._base || r.derived) return;
      const own = map2dRegionPlace(r);
      let affected = !!(regionId && r.id === regionId) || !!(r.layer && moved.has(r.layer));
      if (!affected && own) {
        const sub = mapSubtree(own.id);
        movedNodeIds.forEach(nid => { if (sub.has(nid)) affected = true; });
      }
      if (!affected) return;
      const out = atlasLocalBulgeGeometry(r._base.polygon, r._base.parts,
        map2dRegionNodePoints(r, mapModel.nodes));
      if (!out) {
        r.polygon = atlasClonePoly(r._base.polygon);
        if (r._base.parts) r.parts = r._base.parts.map(atlasClonePart);
      } else {
        r.polygon = out.polygon;
        if (out.parts) r.parts = out.parts;
        else if (r._base.parts) r.parts = r._base.parts.map(atlasClonePart);
      }
    });
    mapRefreshPoliticalRegions(moved, regionId);
  }
  function map2dApplyBlockMove(rootId, regionId, dx, dy) {
    map2dTranslateLayout(MAP_LAYOUT, rootId, regionId, dx, dy);
    map2dTranslateModel(rootId, regionId, dx, dy);
    mapRefreshLocalRegions(rootId, regionId);
  }
  // 区域对应地点：名=层根名用层根，否则可指向层内子地点（如 layer: p_nanjiang、name: 青茅山）。
  function map2dRegionPlace(r) {
    if (!r || !r.layer) return null;
    const layerP = placeById.get(r.layer);
    if (!layerP) return null;
    if (!r.name || r.name === layerP.name) return layerP;
    const cands = PLACES.filter(p => p && p.name === r.name
      && (p.id === layerP.id || atlas2dAncestorChain(p.id).some(a => a.id === layerP.id)));
    if (!cands.length) return layerP;
    cands.sort((a, b) => (placeLevel(b) - placeLevel(a))
      || (atlas2dAncestorChain(b.id).length - atlas2dAncestorChain(a.id).length));
    return cands[0];
  }
  function map2dRegionGeoLevel(r) {
    const p = map2dRegionPlace(r);
    return p ? placeLevel(p) : ((r && r.level) || 1);
  }
  function map2dRegionPlacesRelated(a, b) {
    if (!a || !b) return false;
    if (a.id === b.id) return true;
    const chainA = atlas2dAncestorChain(a.id).map(x => x.id);
    const chainB = atlas2dAncestorChain(b.id).map(x => x.id);
    return chainA.includes(b.id) || chainB.includes(a.id);
  }
  function map2dBlockRegionOf(placeId) {
    if (!placeId || !mapModel || !mapModel.map2d) return null;
    const list = mapModel.regions || [];
    const chain = atlas2dAncestorChain(placeId);
    let best = null, bestLv = -1;
    list.forEach(r => {
      const p = map2dRegionPlace(r);
      const hit = r.layer === placeId || (p && chain.some(a => a.id === p.id));
      if (!hit) return;
      const lv = map2dRegionGeoLevel(r);
      if (lv > bestLv) { best = r; bestLv = lv; }
    });
    return best;
  }
  // 区块归属地点的同父其他分支节点：地点链含父地点但不在归属子树内。
  function map2dRegionForbiddenNodes(region, nodes) {
    const own = map2dRegionPlace(region);
    if (!own) return [];
    const ownSub = mapSubtree(own.id);
    const parentId = own.parent && placeById.has(own.parent) ? own.parent : null;
    const out = [];
    (nodes || []).forEach(n => {
      if (!n || ownSub.has(n.id)) return;
      if (!parentId) { out.push(n); return; }
      if (n.id === parentId) return;
      if (atlas2dAncestorChain(n.id).some(p => p.id === parentId)) out.push(n);
    });
    return out;
  }
  // 素材框避让把节点限制在所属手写区块内：沿旧→新线段二分找仍在多边形内的最远点。
  function map2dClampPointToPoly(poly, oldX, oldY, newX, newY) {
    if (!Array.isArray(poly) || poly.length < 3) return [newX, newY];
    if (atlas2dPolyContains([newX, newY], poly)) return [newX, newY];
    let lo = 0, hi = 1;
    for (let i = 0; i < 24; i++) {
      const mid = (lo + hi) / 2;
      const x = oldX + (newX - oldX) * mid;
      const y = oldY + (newY - oldY) * mid;
      if (atlas2dPolyContains([x, y], poly)) lo = mid; else hi = mid;
    }
    return [oldX + (newX - oldX) * lo, oldY + (newY - oldY) * lo];
  }
  function map2dNodeRegionStatus(placeId) {
    if (!placeId || !mapModel || !mapModel.map2d) return null;
    const n = (mapModel.nodes || []).find(x => x.id === placeId);
    if (!n) return null;
    const r = map2dBlockRegionOf(placeId);
    if (!r) return null;
    return {
      regionId: r.id, regionName: r.name || r.id,
      level: map2dRegionGeoLevel(r), derived: !!r.derived,
      inside: map2dRegionContains(r, n.x, n.y), x: n.x, y: n.y
    };
  }
  function map2dBlockMetrics(regionId) {
    const list = (mapModel && mapModel.regions) || [];
    const region = list.find(r => r.id === regionId);
    if (!region) return null;
    const bounds = map2dRegionBounds(region);
    const area = map2dRegionArea(region);
    const level = map2dRegionGeoLevel(region);
    const myPlace = map2dRegionPlace(region);
    const overlaps = [];
    list.forEach(other => {
      if (other === region || map2dRegionGeoLevel(other) !== level) return;
      if (map2dRegionPlacesRelated(myPlace, map2dRegionPlace(other))) return;
      const res = map2dRegionOverlap(region, other);
      if (res.ratio >= MAP_REGION_OVERLAP_MIN) {
        overlaps.push({
          id: other.id, name: other.name || other.id,
          level: map2dRegionGeoLevel(other), area: res.area, ratio: res.ratio
        });
      }
    });
    overlaps.sort((a, b) => b.ratio - a.ratio);
    const nodeOverlaps = map2dRegionForbiddenNodes(region, (mapModel && mapModel.nodes) || [])
      .filter(n => map2dRegionContains(region, n.x, n.y))
      .map(n => ({ id: n.id, name: n.name || n.id, x: n.x, y: n.y }));
    return {
      id: region.id, name: region.name || region.id, level,
      derived: !!region.derived, bounds, area, overlaps, nodeOverlaps
    };
  }

  function map2dTranslateLayout(layout, rootId, regionId, dx, dy) {
    if (!layout || (!dx && !dy)) return;
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    const terrainInBlock = map2dTerrainInBlock(inBlock);
    (layout.nodes || []).forEach(n => {
      if (inBlock(n.place) || inBlock(n.layer)) { n.x += dx; n.y += dy; }
    });
    (layout.regions || []).forEach(r => {
      const own = regionId && r.id === regionId;
      if (!own && !inBlock(r.layer)) return;
      if (Array.isArray(r.polygon)) r.polygon = r.polygon.map(p => [p[0] + dx, p[1] + dy]);
      (r.parts || []).forEach(part => {
        if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
        (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
      });
      if (Array.isArray(r.label_at)) r.label_at = [r.label_at[0] + dx, r.label_at[1] + dy];
    });
    (layout.routes || []).forEach(rt => {
      if (!Array.isArray(rt.curve)) return;
      if (!(inBlock(rt.s) && inBlock(rt.t))) return;
      rt.curve = rt.curve.map(p => [p[0] + dx, p[1] + dy]);
    });
    (layout.political_regions || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (!(layerIn || (ps.length && ps.every(inBlock)))) return;
      if (Array.isArray(pr.polygon)) pr.polygon = pr.polygon.map(p => [p[0] + dx, p[1] + dy]);
      if (Array.isArray(pr.label_at)) pr.label_at = [pr.label_at[0] + dx, pr.label_at[1] + dy];
    });
    const terrain = layout.terrain || {};
    const movePts = pts => pts.map(p => (Array.isArray(p) ? [p[0] + dx, p[1] + dy] : p));
    const moveTerrain = (list, key) => (list || []).forEach(f => {
      if (!terrainInBlock(f) || !Array.isArray(f[key])) return;
      f[key] = movePts(f[key]);
    });
    moveTerrain(terrain.ridges, 'points');
    moveTerrain(terrain.rivers, 'points');
    moveTerrain(terrain.lakes, 'polygon');
    (terrain.islets || []).forEach(f => {
      if (terrainInBlock(f) && Number.isFinite(f.x) && Number.isFinite(f.y)) {
        f.x += dx; f.y += dy;
      }
    });
    ((layout.atlas || {}).stamps || []).forEach(s => {
      if (s && !s.attach && inBlock(s.layer) && Number.isFinite(s.x) && Number.isFinite(s.y)) {
        s.x += dx; s.y += dy;
      }
    });
  }

  function map2dTranslateModel(rootId, regionId, dx, dy) {
    if (!mapModel || !mapModel.map2d || (!dx && !dy)) return;
    const places = mapSubtree(rootId);
    const inBlock = id => !!(id && places.has(id));
    (mapModel.nodes || []).forEach(n => {
      if (inBlock(n.id) || inBlock(n.layer)) { n.x += dx; n.y += dy; }
    });
    (mapModel.regions || []).forEach(r => {
      const own = regionId && r.id === regionId;
      if (!own && !inBlock(r.layer)) return;
      if (Array.isArray(r.polygon)) r.polygon = r.polygon.map(p => [p[0] + dx, p[1] + dy]);
      (r.parts || []).forEach(part => {
        if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
        (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
      });
      if (r._base) {
        if (Array.isArray(r._base.polygon)) {
          r._base.polygon = r._base.polygon.map(p => [p[0] + dx, p[1] + dy]);
        }
        (r._base.parts || []).forEach(part => {
          if (part && Array.isArray(part.polygon)) part.polygon = part.polygon.map(p => [p[0] + dx, p[1] + dy]);
          (part && part.holes || []).forEach(h => { if (Array.isArray(h)) h.forEach(p => { p[0] += dx; p[1] += dy; }); });
        });
      }
      if (Array.isArray(r.label_at)) r.label_at = [r.label_at[0] + dx, r.label_at[1] + dy];
    });
    (mapModel.political || []).forEach(pr => {
      const layerIn = inBlock(pr.layer) || (Array.isArray(pr.layers) && pr.layers.some(inBlock));
      const ps = Array.isArray(pr.places) ? pr.places : [];
      if (!(layerIn || (ps.length && ps.every(inBlock)))) return;
      if (Array.isArray(pr.polygon)) pr.polygon = pr.polygon.map(p => [p[0] + dx, p[1] + dy]);
      if (Array.isArray(pr.label_at)) pr.label_at = [pr.label_at[0] + dx, pr.label_at[1] + dy];
      if (pr._base) {
        if (Array.isArray(pr._base.polygon)) pr._base.polygon = pr._base.polygon.map(p => [p[0] + dx, p[1] + dy]);
        if (Array.isArray(pr._base.label_at)) pr._base.label_at = [pr._base.label_at[0] + dx, pr._base.label_at[1] + dy];
      }
    });
  }

  function bakeResolvedLayout() {
    if (!MAP_LAYOUT || !mapModel || !mapModel.map2d) return false;
    const raw = new Map((MAP_LAYOUT.nodes || []).map(n => [n.place, n]));
    let changed = false;
    (mapModel.nodes || []).forEach(n => {
      const src = raw.get(n.id);
      if (src && (src.x !== n.x || src.y !== n.y)) {
        src.x = n.x; src.y = n.y; changed = true;
      }
    });
    return changed;
  }

  /* ---------- 编排本地保存（刷新后恢复；写回书目录仍走导出 + apply-layout） ---------- */

  function mapStorageKey() {
    const meta = (D && D.meta) || {};
    return `novel-atlas:map-layout:${meta.title || ''}:${meta.analyzed_at || ''}`;
  }

  function mapLayoutSnapshot() {
    const ml = MAP_LAYOUT || {};
    return JSON.parse(JSON.stringify({
      mode: ml.mode || 'schematic',
      canvas: ml.canvas || [100, 100],
      note: ml.note || '',
      canvasMode: ml.canvasMode || 'bounded',
      nodes: ml.nodes || [],
      regions: ml.regions || [],
      routes: ml.routes || [],
      terrain: ml.terrain || {},
      atlas: ml.atlas || {},
      political_regions: ml.political_regions || [],
      time_slices: ml.time_slices || []
    }));
  }

  function mapApplySavedLayout(saved) {
    if (!MAP_LAYOUT || !saved || typeof saved !== 'object') return false;
    let applied = false;
    if (typeof saved.canvasMode === 'string') {
      MAP_LAYOUT.canvasMode = saved.canvasMode; applied = true;
    }
    if (Array.isArray(saved.nodes)) {
      const byPlace = new Map(saved.nodes.filter(n => n && n.place).map(n => [n.place, n]));
      (MAP_LAYOUT.nodes || []).forEach(n => {
        const s = byPlace.get(n.place);
        if (!s) return;
        Object.keys(s).forEach(k => { n[k] = s[k]; });
        applied = true;
      });
    }
    if (Array.isArray(saved.regions)) {
      MAP_LAYOUT.regions = JSON.parse(JSON.stringify(saved.regions)); applied = true;
    }
    if (Array.isArray(saved.routes)) {
      MAP_LAYOUT.routes = JSON.parse(JSON.stringify(saved.routes)); applied = true;
    }
    if (Array.isArray(saved.political_regions)) {
      MAP_LAYOUT.political_regions = JSON.parse(JSON.stringify(saved.political_regions)); applied = true;
    }
    if (saved.terrain && typeof saved.terrain === 'object') {
      MAP_LAYOUT.terrain = JSON.parse(JSON.stringify(saved.terrain)); applied = true;
    }
    if (saved.atlas && typeof saved.atlas === 'object') {
      MAP_LAYOUT.atlas = JSON.parse(JSON.stringify(saved.atlas)); applied = true;
    }
    if (Array.isArray(saved.time_slices)) {
      MAP_LAYOUT.time_slices = JSON.parse(JSON.stringify(saved.time_slices)); applied = true;
    }
    return applied;
  }

  function mapRestoreSavedLayout() {
    mapRestoredLocal = false;
    if (!MAP_LAYOUT) return false;
    try {
      const raw = localStorage.getItem(mapStorageKey());
      if (!raw) return false;
      mapRestoredLocal = mapApplySavedLayout(JSON.parse(raw));
      return mapRestoredLocal;
    } catch (err) {
      return false;
    }
  }

  function mapHasSavedLayout() {
    try { return !!localStorage.getItem(mapStorageKey()); } catch (err) { return false; }
  }

  function mapSaveLocalLayout() {
    if (!MAP_LAYOUT) return false;
    try {
      localStorage.setItem(mapStorageKey(), JSON.stringify(mapLayoutSnapshot()));
      return true;
    } catch (err) {
      return false;
    }
  }

  function mapClearLocalLayout() {
    try { localStorage.removeItem(mapStorageKey()); } catch (err) { /* 忽略 */ }
  }
  function mapLayerList() {
    // 只收显式标出的地图层；后端 layers 里的邻国节点根不塞进层下拉。
    const declared = ((D._mapLevels || {}).layers || [])
      .map(l => placeById.get(l.id)).filter(p => p && p.map_layer);
    let roots = declared;
    if (!roots.length) {
      roots = PLACES.filter(p => p.map_layer);
    }
    if (!roots.length) roots = placeRoots.filter(p => !p.virtual);
    roots = roots.map(p => ({ id: p.id, name: p.name, count: mapSubtree(p.id).size }));
    roots.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh'));
    return [{ id: 'all', name: '全部', count: placeRealCount() }, ...roots];
  }
  function mapRootOf(id) {
    let cur = placeById.get(id), seen = new Set();
    while (cur && cur.parent && placeById.has(cur.parent) && !seen.has(cur.id)) {
      if (cur.map_layer || placeLevel(cur) === 1) break;
      seen.add(cur.id); cur = placeById.get(cur.parent);
    }
    return cur ? cur.id : id;
  }
  const mapRootColor = new Map();
  function mapColorOf(rootId) {
    if (!mapRootColor.has(rootId)) mapRootColor.set(rootId, PALETTE[mapRootColor.size % PALETTE.length]);
    return mapRootColor.get(rootId);
  }
  function resolvedMapLayer() {
    if (mapLayer) return mapLayer;
    const list = mapLayerList();
    return list[1] ? list[1].id : 'all';
  }
  function mapLayerNodeIds() {
    const l = resolvedMapLayer();
    if (l === 'all') return new Set(PLACES.map(p => p.id));
    return mapSubtree(l);
  }
  function mapRelsFor(ids) {
    const m2 = [], aux = [];
    SPATIAL.forEach(r => {
      if (!placeById.has(r.s) || !placeById.has(r.t) || r.s === r.t) return;
      if (!ids.has(r.s) && !ids.has(r.t)) return;
      if (M2_KINDS.has(r.kind)) m2.push(r); else aux.push(r);
    });
    return { m2, aux };
  }

  function mapTimeSlices() {
    const list = (MAP_LAYOUT && Array.isArray(MAP_LAYOUT.time_slices)) ? MAP_LAYOUT.time_slices : [];
    return list.filter(s => {
      const ch = Number(s.ch || s.first_ch || s.start_ch || 0);
      return ch > 0 && ch <= cutoff;
    });
  }
  function activeMapSlice() {
    if (mapSlice === 'all') return null;
    return mapTimeSlices().find(s => String(s.ch) === String(mapSlice)) || null;
  }
  function map2dRegionOf(placeId) {
    return (MAP_LAYOUT.regions || []).find(r =>
      r.layer && (r.layer === mapRootOf(placeId) || mapSubtree(r.layer).has(placeId)));
  }

  /* ---------- 示意 2D：读 map_layout 的近似布局 ---------- */
  function map2dRegionLayerOf(placeId) {
    const root = mapRootOf(placeId);
    const reg = (MAP_LAYOUT.regions || []).find(r => r.layer && (r.layer === root || mapSubtree(r.layer).has(placeId)));
    return reg ? reg.layer : null;
  }
  /* ---------- 示意 2D：按 places.parent 推导 L1/L2 容器面 ---------- */
  // 容器面只表达「谁包着谁」，不做真实地理；L1 由子级包络生成，L2 收紧进父级。
  function atlas2dAncestorChain(id) {
    const out = [];
    let cur = placeById.get(id);
    const seen = new Set();
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id);
      out.push(cur);
      cur = cur.parent && placeById.has(cur.parent) ? placeById.get(cur.parent) : null;
    }
    return out;
  }
  function atlas2dPolyContains(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt[1]) !== (yj > pt[1])) && (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  }
  function atlas2dHull(points) {
    const pts = points.map(p => [p[0], p[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (pts.length < 3) return pts;
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [];
    pts.forEach(p => {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop();
      lower.push(p);
    });
    const upper = [];
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop();
      upper.push(p);
    }
    lower.pop(); upper.pop();
    return lower.concat(upper);
  }
  function atlas2dCircle(c, r, n = 14) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = Math.PI * 2 * i / n;
      out.push([c[0] + Math.cos(a) * r, c[1] + Math.sin(a) * r]);
    }
    return out;
  }
  function atlas2dBufferedHull(points, margin) {
    const hull = atlas2dHull(points);
    if (!hull.length) return [];
    if (hull.length === 1) return atlas2dCircle(hull[0], Math.max(1.2, margin));
    if (hull.length === 2) {
      const [a, b] = hull;
      const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
      const r = Math.max(0.9, margin);
      const out = [];
      for (let i = 0; i <= 6; i++) {
        const t = ang - Math.PI / 2 + Math.PI * i / 6;
        out.push([b[0] + Math.cos(t) * r, b[1] + Math.sin(t) * r]);
      }
      for (let i = 0; i <= 6; i++) {
        const t = ang + Math.PI / 2 + Math.PI * i / 6;
        out.push([a[0] + Math.cos(t) * r, a[1] + Math.sin(t) * r]);
      }
      return out;
    }
    // 沿质心方向外扩固定世界距离；不按包围盒等比放大，免得小容器的面比建筑大出几圈。
    let cx = 0, cy = 0;
    hull.forEach(p => { cx += p[0]; cy += p[1]; });
    cx /= hull.length; cy /= hull.length;
    return hull.map(p => {
      const dx = p[0] - cx, dy = p[1] - cy;
      const d = Math.hypot(dx, dy) || 1;
      const t = (d + margin) / d;
      return [cx + dx * t, cy + dy * t];
    });
  }
  const ATLAS_REGION_ROUND_RADIUS = 2.2;
  // 区域边界圆角：只圆凸顶点，曲线过原顶点并向外微凸（包含原多边形）；圆角后是渲染/重叠/包含共用几何。
  function atlasRoundPolygon(poly, radius = ATLAS_REGION_ROUND_RADIUS) {
    if (!Array.isArray(poly) || poly.length < 3) return Array.isArray(poly) ? poly.map(p => [p[0], p[1]]) : [];
    const n = poly.length;
    let area = 0;
    for (let i = 0; i < n; i++) {
      const a = poly[i], b = poly[(i + 1) % n];
      area += a[0] * b[1] - b[0] * a[1];
    }
    if (Math.abs(area) < 1e-9) return poly.map(p => [p[0], p[1]]);
    const sign = area > 0 ? 1 : -1;
    const out = [];
    for (let i = 0; i < n; i++) {
      const A = poly[(i - 1 + n) % n], B = poly[i], C = poly[(i + 1) % n];
      const bax = A[0] - B[0], bay = A[1] - B[1];
      const bcx = C[0] - B[0], bcy = C[1] - B[1];
      const la = Math.hypot(bax, bay), lc = Math.hypot(bcx, bcy);
      const cross = bax * bcy - bay * bcx;
      if (la < 1e-9 || lc < 1e-9 || cross * sign >= -1e-9) {
        out.push([B[0], B[1]]);
        continue;
      }
      const d = Math.min(radius, la * 0.25, lc * 0.25);
      if (d < 0.05) {
        out.push([B[0], B[1]]);
        continue;
      }
      const uax = bax / la, uay = bay / la, ucx = bcx / lc, ucy = bcy / lc;
      const px = B[0] + uax * d, py = B[1] + uay * d;
      const qx = B[0] + ucx * d, qy = B[1] + ucy * d;
      const rx = B[0] - 0.5 * d * (uax + ucx), ry = B[1] - 0.5 * d * (uay + ucy);
      for (let k = 0; k <= 6; k++) {
        const t = k / 6, mt = 1 - t;
        out.push([
          mt * mt * px + 2 * mt * t * rx + t * t * qx,
          mt * mt * py + 2 * mt * t * ry + t * t * qy
        ]);
      }
    }
    return out;
  }
  function atlas2dArea(poly) {
    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return a / 2;
  }
  /** 区域名「正居中」锚点：优先包围盒中心；落在凹形面外时退回面积质心；不可用返回 null。 */
  function atlas2dRegionLabelPoint(poly) {
    if (!Array.isArray(poly) || poly.length < 3) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    poly.forEach(p => {
      minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0]);
      minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1]);
    });
    const bb = [(minX + maxX) / 2, (minY + maxY) / 2];
    if (atlas2dPolyContains(bb, poly)) return bb;
    let a = 0, cx = 0, cy = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      const cr = p[0] * q[1] - q[0] * p[1];
      a += cr; cx += (p[0] + q[0]) * cr; cy += (p[1] + q[1]) * cr;
    }
    a *= 0.5;
    if (Math.abs(a) < 1e-6) return null;
    const cen = [cx / (6 * a), cy / (6 * a)];
    return atlas2dPolyContains(cen, poly) ? cen : null;
  }
  /* ---------- 主图双尺度：stamp 策略 ---------- */
  const ATLAS_STAMP_POLICIES = ['all', 'landmarks', 'containers', 'none'];
  // all 保留旧配图策略：L3/L4 等一律尝试自动配图；区块仍按固定底形 + L2 像素场生成
  function atlasStampPolicy() {
    return ATLAS_STAMP_POLICIES.includes(ATLAS.stampPolicy) ? ATLAS.stampPolicy : 'landmarks';
  }
  function atlasMainIsLegacy() { return atlasStampPolicy() === 'all'; }
  function atlasMaxPerRegion() {
    const v = ATLAS.maxPerRegion;
    return typeof v === 'number' && isFinite(v) && v >= 0 ? Math.floor(v) : 2;
  }

  /** 主图 stamp 决策：mainStamp = 'explicit' | 'auto' | null。
      显式 attach 永远优先；自动配图按 stampPolicy：all 全尝试 / landmarks 只给 L3 根（attrs.mainStamp 可强制）/
      containers 只给有下辖的 L3 根（两者同一 L2 与显式合计 ≤ maxPerRegion）/ none 不配。
      上限内优先级：rank 1 → 有下辖 → first_ch 更早 → place.id。 */
  function atlasStampPriority(a, b) {
    const ch = n => (n.ref.first_ch === 0 ? 0 : (n.ref.first_ch || 9999));
    return ((a.rank === 1 ? 0 : 1) - (b.rank === 1 ? 0 : 1)) ||
      ((b.kids > 0 ? 1 : 0) - (a.kids > 0 ? 1 : 0)) ||
      (ch(a) - ch(b)) ||
      (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }
  function atlasStampPlan(nodes, explicit) {
    const policy = atlasStampPolicy();
    const groups = new Map();
    nodes.forEach(n => {
      n.mainStamp = null;
      if (explicit.has(n.id)) { n.mainStamp = 'explicit'; return; }
      if (n.stamp === false || n.unknown) return;
      if (policy === 'none') return;
      if (policy === 'all') { if (atlasAutoStamp(n)) n.mainStamp = 'auto'; return; }
      if (!n.landmark || (policy === 'containers' && !n.isContainer)) return;
      // 配不出图的地点（山脉、谷这类）不占名额
      if (!atlasAutoStamp(n)) return;
      if (!groups.has(n.parentL2)) groups.set(n.parentL2, []);
      groups.get(n.parentL2).push(n);
    });
    groups.forEach((list, key) => {
      // 显式的先占位但不参与淘汰：自动的只补剩下的名额
      const used = nodes.filter(x => x.parentL2 === key && x.landmark && x.mainStamp === 'explicit').length;
      list.sort(atlasStampPriority).slice(0, Math.max(0, atlasMaxPerRegion() - used)).forEach(n => {
        n.mainStamp = 'auto';
      });
    });
  }

  function buildAtlasRegions(authored) {
    const regions = [];
    authored.forEach(r => {
      if (!r.layer || !placeById.has(r.layer)) return;
      const lv = placeLevel(placeById.get(r.layer));
      if (lv !== 1 && lv !== 2) return;
      regions.push(Object.assign({}, r, { level: lv, derived: false }));
    });
    const listed = new Map(regions.map(r => [r.layer, r]));
    const depthOf = id => atlas2dAncestorChain(id).length;
    regions.forEach(r => {
      const parentPlace = atlas2dAncestorChain(r.layer).slice(1).find(p => listed.has(p.id));
      if (parentPlace) r.parentId = listed.get(parentPlace.id).id;
    });
    regions.sort((a, b) => depthOf(a.layer) - depthOf(b.layer) || (a.level || 1) - (b.level || 1));
    return regions;
  }
  function politicalCenter(poly) {
    if (!poly || !poly.length) return null;
    return [poly.reduce((s, p) => s + p[0], 0) / poly.length,
            poly.reduce((s, p) => s + p[1], 0) / poly.length];
  }

  /** 势力名锚点：默认多边形顶点中心；压住区域名/地点名时沿同一中轴线上下找最近空位，建模型时一次算定。 */
  function politicalLabelAnchor(poly, name, regions, nodes) {
    const base = politicalCenter(poly);
    if (!base) return null;
    const halfW = text => Math.max(1.2, Array.from(String(text || '')).length * 0.6 + 0.5);
    const boxes = [];
    (regions || []).forEach(r => {
      if ((r.level || 1) !== 2 || !r.name || !Array.isArray(r.polygon)) return;
      const c = atlas2dRegionLabelPoint(r.polygon);
      if (c) boxes.push({ x: c[0], y: c[1], hw: halfW(r.name), hh: 1.8 });
    });
    (nodes || []).forEach(n => {
      if (!n.label || !n.name) return;
      // 区域名由区域面承载，对应节点不再单独出字
      if ((regions || []).some(r => r.layer === n.id)) return;
      boxes.push({ x: n.x, y: n.y + 1.8, hw: halfW(n.name), hh: 1.5 });
    });
    const hw = halfW(name);
    const clash = (x, y) => boxes.some(b =>
      Math.abs(x - b.x) < hw + b.hw && Math.abs(y - b.y) < 1.8 + b.hh);
    for (const dy of [0, -4.5, 4.5, -9, 9, -13.5, 13.5]) {
      const y = base[1] + dy;
      if (y < 4 || y > 96) continue;
      if (!atlas2dPolyContains([base[0], y], poly)) continue;
      if (!clash(base[0], y)) return [base[0], y];
    }
    return base;
  }

  function buildMap2dModel() {
    if (!MAP_LAYOUT) {
      return {
        nodes: [], edges: [], regions: [], unknown: [], sat: null, map2d: true,
        fallback: { reason: '这份数据没有 map_layout，节点无法定位；点下方按钮切到拓扑视图，或补齐示意坐标后重建。' }
      };
    }
    const slice = activeMapSlice();
    const sliceNodes = new Set((slice && slice.nodes) || []);
    const sliceRegions = new Set((slice && slice.regions) || []);
    const sliceRoutes = new Set((slice && slice.routes) || []);
    const sliceFiltered = !!(slice && (sliceNodes.size || sliceRegions.size));
    const authoredRegions = (MAP_LAYOUT.regions || [])
      .filter(r => !sliceRegions.size || !sliceFiltered || sliceRegions.has(r.id))
      .map(r => {
        const base = atlasRegionBaseGeometry(r);
        const reg = Object.assign({}, r, {
          polygon: atlasClonePoly(base.polygon),
          _base: base
        });
        if (base.parts) reg.parts = base.parts.map(atlasClonePart);
        else delete reg.parts;
        return reg;
      });
    const rawNodes = (MAP_LAYOUT.nodes || []).filter(n => placeById.has(n.place)).filter(n => {
      if (!sliceFiltered) return true;
      if (sliceNodes.has(n.place)) return true;
      const region = map2dRegionOf(n.place);
      return !!(region && sliceRegions.has(region.id));
    });
    const nodes = rawNodes.map(n => {
      const p = placeById.get(n.place);
      const layer = n.layer || map2dRegionLayerOf(n.place);
      const kids = (placeChildren.get(n.place) || []).length;
      // level 不是 parent 深度：l3Depth 数往上有几个 L3 祖先，为 0 的 L3 才是 L3 根（主图只认它）。
      const chain = atlas2dAncestorChain(n.place);
      const level = placeLevel(p);
      const l3Depth = chain.slice(1).filter(a => placeLevel(a) === 3).length;
      const attrs = p.attrs && typeof p.attrs === 'object' ? p.attrs : {};
      const isL3Root = level === 3 && l3Depth === 0;
      // attrs.mainStamp: true 把嵌套 L3 / L4 强制提上主图，当作 L3 根地标
      const forced = attrs.mainStamp === true;
      const owner = chain.find(a => placeLevel(a) === 2) || chain.find(a => placeLevel(a) === 1);
      return {
        id: n.place, ref: p, name: p.name, x: n.x, y: n.y,
        rank: n.rank || 2, label: n.label !== false, layer,
        marker: n.marker || null, markerOffset: n.markerOffset, stamp: n.stamp,
        rootId: mapRootOf(n.place), kids,
        r: 7, evidence: evidenceEndpoints.has(n.place),
        unknown: false, inLayer: true,
        level, l3Depth, isL3Root, forcedMain: forced,
        landmark: isL3Root || (forced && level >= 3),
        // 下钻容器 = L3 根且有直接子地点；只决定点击后能不能打开局部图，不改变渲染类型
        isContainer: (isL3Root || (forced && level === 3)) && kids > 0,
        // 所在的 L2（没有 L2 时退到 L1）：maxPerRegion 按它分组
        parentL2: owner ? owner.id : '@root',
        mainStamp: null, mainHidden: false
      };
    });
    // 避让约束：节点留在所属区块内（手写多边形，否则用 L1 原始节点凸包兜底）。
    const rawL1Points = new Map();
    nodes.forEach(n => {
      const l1 = atlas2dAncestorChain(n.id).find(a => placeLevel(a) === 1);
      if (!l1) return;
      if (!rawL1Points.has(l1.id)) rawL1Points.set(l1.id, []);
      rawL1Points.get(l1.id).push([n.x, n.y]);
    });
    const rawL1Bounds = new Map();
    rawL1Points.forEach((pts, id) => rawL1Bounds.set(
      id, atlasRoundPolygon(atlas2dBufferedHull(pts, 0), ATLAS_REGION_ROUND_RADIUS)));
    const nodeBounds = new Map();
    nodes.forEach(n => {
      const chain = atlas2dAncestorChain(n.id);
      let best = null, bestLv = -1;
      authoredRegions.forEach(r => {
        if (!Array.isArray(r.polygon) || r.polygon.length < 3) return;
        const rp = map2dRegionPlace(r);
        if (!rp) return;
        if (!(r.layer === n.id || chain.some(a => a.id === rp.id))) return;
        const lv = placeLevel(rp);
        if (lv > bestLv) { best = r; bestLv = lv; }
      });
      if (best && atlas2dPolyContains([n.x, n.y], best.polygon)) {
        nodeBounds.set(n.id, best.polygon);
      } else {
        const l1 = chain.find(a => placeLevel(a) === 1);
        if (l1 && rawL1Bounds.has(l1.id)) nodeBounds.set(n.id, rawL1Bounds.get(l1.id));
      }
    });
    const moveClamped = (n, nx, ny) => {
      const poly = nodeBounds.get(n.id);
      if (poly) {
        const p = map2dClampPointToPoly(poly, n.x, n.y, nx, ny);
        nx = p[0]; ny = p[1];
      }
      n.x = nx; n.y = ny;
    };
    // 优先重叠更小的轴；被边界挡住就换另一轴，避免在区块边缘卡死。
    const applyPair = (a, b, candX, candY, ox, oy) => {
      const ax0 = a.x, ay0 = a.y, bx0 = b.x, by0 = b.y;
      const run = cand => {
        a.x = ax0; a.y = ay0; b.x = bx0; b.y = by0;
        moveClamped(a, ax0 + cand[0], ay0 + cand[1]);
        moveClamped(b, bx0 + cand[2], by0 + cand[3]);
        return [Math.abs(a.x - ax0) + Math.abs(a.y - ay0)
                + Math.abs(b.x - bx0) + Math.abs(b.y - by0), [a.x, a.y, b.x, b.y]];
      };
      const wantX = Math.abs(candX[0]) + Math.abs(candX[2]);
      const wantY = Math.abs(candY[0]) + Math.abs(candY[2]);
      const first = ox <= oy ? [candX, wantX] : [candY, wantY];
      const second = ox <= oy ? [candY, wantY] : [candX, wantX];
      const r1 = run(first[0]);
      if (r1[0] >= first[1] * 0.98) return;
      const r2 = run(second[0]);
      const chosen = r2[0] > r1[0] ? r2[1] : r1[1];
      a.x = chosen[0]; a.y = chosen[1]; b.x = chosen[2]; b.y = chosen[3];
    };
    const applySingle = (small, big, candX, candY, ox, oy) => {
      const x0 = small.x, y0 = small.y;
      const run = cand => {
        small.x = x0; small.y = y0;
        moveClamped(small, x0 + cand[0], y0 + cand[1]);
        return [Math.abs(small.x - x0) + Math.abs(small.y - y0), [small.x, small.y]];
      };
      const wantX = Math.abs(candX[0]) + Math.abs(candX[1]);
      const wantY = Math.abs(candY[0]) + Math.abs(candY[1]);
      const first = ox <= oy ? [candX, wantX] : [candY, wantY];
      const second = ox <= oy ? [candY, wantY] : [candX, wantX];
      const r1 = run(first[0]);
      if (r1[0] >= first[1] * 0.98) return;
      const r2 = run(second[0]);
      const chosen = r2[0] > r1[0] ? r2[1] : r1[1];
      small.x = chosen[0]; small.y = chosen[1];
    };
    // 主图 stamp 决策：显式 attach 永远优先，自动配图按 stampPolicy / maxPerRegion 取舍
    atlasStampPlan(nodes, new Set((((MAP_LAYOUT.atlas || {}).stamps) || [])
      .map(s => s.attach).filter(Boolean)));
    const legacyMain = atlasMainIsLegacy();
    nodes.forEach(n => {
      // 嵌套 L3 与 L4 收进局部图抽屉：主图不贴 stamp、不画标记、不出标签；显式 attach / attrs.mainStamp 例外。
      n.mainHidden = !legacyMain && n.level >= 3 && !n.landmark && n.mainStamp !== 'explicit';
    });
    // 同父节点素材不重叠：把同父节点的素材框轻微推开；父子嵌套不算冲突
    const stampWorldSize = n => {
      const spec = ((MAP_LAYOUT.atlas || {}).stamps || []).find(s => s.attach === n.id);
      let w = spec && typeof spec.w === 'number' ? spec.w * ATLAS_STAMP_SCALE : null;
      if (w == null && spec && !legacyMain) {
        // 新策略下显式条目没写 w 时按素材类型的默认宽度占位（编排器导出的条目都会带 w）
        const asset = ATLAS_STAMP_BY_ID[spec.asset];
        if (asset) w = atlasStampDefaultW(asset) * ATLAS_STAMP_SCALE;
      }
      if (w == null) {
        const pick = atlasAutoStamp(n);
        if (!pick) return null;
        const rankScale = n.rank === 1 ? 1.1 : (n.rank === 3 ? 0.85 : 1);
        const levelScale = placeLevel(n.ref) === 4 ? 0.62 : 1;
        w = pick.w * rankScale * levelScale * ATLAS_STAMP_SCALE;
      }
      // w 是世界 x 单位；竖向按画布宽高比折算屏幕比例（100x100 时仍为 3.03）
      const { w: CW, h: CH } = atlasCanvasSize();
      return { w: w + 0.3, h: w * 3.03 * CH / CW + 0.9 };
    };
    const foot = new Map();
    nodes.forEach(n => {
      // all 保持原口径（L3 及以上都参与）；其余策略只有主图确实贴 stamp 的节点占位，L2 岛屿也算
      if (legacyMain ? placeLevel(n.ref) < 3 : (!n.mainStamp || placeLevel(n.ref) < 2)) return;
      const f = stampWorldSize(n);
      if (f) { foot.set(n.id, f); n._fp = f; }
    });
    const chainIds = n => atlas2dAncestorChain(n.id).map(p => p.id);
    // 素材锚点在底边偏上（pivot 0.78），按真实框心算，否则上下两排差半个框。
    const boxCenter = (n, f) => ({ x: n.x, y: n.y - f.h * 0.28 });
    const pairConflicts = () => {
      const out = [];
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i], fa = foot.get(a.id);
        if (!fa) continue;
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j], fb = foot.get(b.id);
          if (!fb || placeLevel(a.ref) !== placeLevel(b.ref)) continue;
          if (chainIds(a).includes(b.id) || chainIds(b).includes(a.id)) continue;
          const ca = boxCenter(a, fa), cb = boxCenter(b, fb);
          const dx = cb.x - ca.x, dy = cb.y - ca.y;
          const ox = (fa.w + fb.w) / 2 + 0.2 - Math.abs(dx);
          const oy = (fa.h + fb.h) / 2 + 0.2 - Math.abs(dy);
          if (ox > 0 && oy > 0) out.push({ a, fa, b, fb, dx, dy, ox, oy });
        }
      }
      return out;
    };
    // 第一步：对称松弛，沿「推得最少」的那一轴把双方各推开一半。
    for (let pass = 0; pass < 80; pass++) {
      const list = pairConflicts();
      if (!list.length) break;
      list.forEach(c => {
        const sx = (c.dx >= 0 ? 1 : -1) * (c.ox / 2 + 0.02);
        const sy = (c.dy >= 0 ? 1 : -1) * (c.oy / 2 + 0.02);
        applyPair(c.a, c.b, [-sx, 0, sx, 0], [0, -sy, 0, sy], c.ox, c.oy);
      });
    }
    // 第二步：剩余重叠改成「小框让大框」，只移动较小的那个。
    for (let pass = 0; pass < 80; pass++) {
      const list = pairConflicts();
      if (!list.length) break;
      list.forEach(c => {
        const aBig = c.fa.w * c.fa.h >= c.fb.w * c.fb.h;
        const big = aBig ? c.a : c.b;
        const small = aBig ? c.b : c.a;
        const candX = [(small.x >= big.x ? 1 : -1) * (c.ox + 0.02), 0];
        const candY = [0, (small.y >= big.y ? 1 : -1) * (c.oy + 0.02)];
        applySingle(small, big, candX, candY, c.ox, c.oy);
      });
    }
    // bounded 仍把节点夹回 0–W / 0–H；free 不夹取，显示与编排不受限
    if (!atlasFreeCanvas()) {
      const { w: W, h: H } = atlasCanvasSize();
      nodes.forEach(n => {
        n.x = Math.max(2, Math.min(W - 2, n.x));
        n.y = Math.max(3, Math.min(H - 3, n.y));
      });
    }
    // L4 收进最近的锚点祖先：建筑要看起来在城/山里，而不是散在野外
    const nodeById = new Map(nodes.map(n => [n.id, n]));
    const chainLen = n => atlas2dAncestorChain(n.id).length;
    nodes.filter(n => placeLevel(n.ref) === 4)
      .sort((a, b) => chainLen(a) - chainLen(b))
      .forEach(n => {
        const anchor = atlas2dAncestorChain(n.id).slice(1)
          .map(p => nodeById.get(p.id))
          .find(a => a && placeLevel(a.ref) >= 3);
        if (!anchor) return;
        const dx = n.x - anchor.x, dy = n.y - anchor.y;
        const d = Math.hypot(dx, dy);
        const limit = 2.2;
        if (d <= limit) return;
        const ang = d > 0.01 ? Math.atan2(dy, dx) : 0.6;
        moveClamped(n, anchor.x + Math.cos(ang) * limit, anchor.y + Math.sin(ang) * limit);
      });
    const availLayers = new Set();
    nodes.forEach(n => { if (n.layer) availLayers.add(n.layer); });
    (MAP_LAYOUT.regions || []).forEach(r => {
      const p = placeById.get(r.layer);
      if (p && (placeLevel(p) === 1 || p.map_layer)) availLayers.add(r.layer);
    });
    // 当前选中层在本数据中不存在时，回退「全部」，不得整层隐藏成空
    const layerFilter = (map2dLayer === 'all' || availLayers.has(map2dLayer)) ? map2dLayer : 'all';
    // 固定底形 + 节点局部鼓包：节点都在底形内时结果与底形逐点一致
    const effectiveAuthored = authoredRegions.map(r => atlasRegionWithLocalBulges(r, nodes));
    const allEffectiveRegions = buildAtlasRegions(effectiveAuthored);
    let regions = allEffectiveRegions;
    if (layerFilter !== 'all') {
      // 选中某层时，祖先容器必须保留，否则 L1 底形会整块消失
      const keep = new Set([layerFilter]);
      atlas2dAncestorChain(layerFilter).forEach(p => keep.add(p.id));
      mapSubtree(layerFilter).forEach(id => keep.add(id));
      regions = regions.filter(r => !r.layer || keep.has(r.layer));
    }
    const visibleNodes = nodes.filter(n => layerFilter === 'all' || n.layer === layerFilter);
    const visibleIds = new Set(visibleNodes.map(n => n.id));
    // 区域入口节点由区域面承载，不自动配图：mainStamp 如实置空，别让模型说一套、画另一套
    const regionLayerIds = new Set(regions.map(r => r.layer).filter(Boolean));
    nodes.forEach(n => { if (n.mainStamp === 'auto' && regionLayerIds.has(n.id)) n.mainStamp = null; });
    const edges = SPATIAL
      .filter(r => visibleIds.has(r.s) && visibleIds.has(r.t))
      .map(r => ({ s: r.s, t: r.t, kind: r.kind, ref: r }));
    const routes = (MAP_LAYOUT.routes || []).filter(r => {
      if (!sliceRoutes.size) return true;
      return sliceRoutes.has(r.id) || (!r.id && visibleIds.has(r.s) && visibleIds.has(r.t));
    });
    // 势力面是叠加层：layer/layers 指向地理层，不参与 places.parent 的归属计算。
    // 有效轮廓 = 落盘固定底形 + 下属节点/下属区块位置局部鼓包（取点用未按当前层过滤的位置，切层不改形状）
    const political = (MAP_LAYOUT.political_regions || []).map((pr, i) => {
      const layers = Array.isArray(pr.layers) ? pr.layers : (pr.layer ? [pr.layer] : []);
      if (layerFilter !== 'all' && layers.length && !layers.includes(layerFilter)) return null;
      const basePoly = Array.isArray(pr.polygon) ? pr.polygon : [];
      if (basePoly.length < 3) return null;
      const memberIds = politicalMemberIds(pr);
      const polygon = politicalEffectivePolygon(basePoly, memberIds, nodes, allEffectiveRegions);
      const org = byId.get(pr.org);
      const name = pr.name || (org && org.name) || '未命名势力';
      return {
        id: pr.id || ('pr_' + i), org: pr.org,
        name,
        layer: pr.layer, layers: pr.layers,
        color: pr.color || POLITICAL_PALETTE[i % POLITICAL_PALETTE.length],
        opacity: typeof pr.opacity === 'number' ? pr.opacity : 0.16,
        polygon, label_at: Array.isArray(pr.label_at) ? pr.label_at.slice() : politicalLabelAnchor(polygon, name, regions, visibleNodes),
        places: Array.isArray(pr.places) ? pr.places.slice() : [],
        _base: { polygon: atlasClonePoly(basePoly), label_at: Array.isArray(pr.label_at) ? pr.label_at.slice() : null }
      };
    }).filter(Boolean);
    return {
      nodes: visibleNodes, edges, regions, political, unknown: [], sat: null,
      map2d: true, fallback: null, terrain: MAP_LAYOUT.terrain || null, routes
    };
  }

  /* ---------- 拓扑：places.parent 归属树（次要视图，不做美化） ---------- */
  function buildM1Model(ids, aux) {
    const nodes = [...ids].map(id => {
      const p = placeById.get(id);
      return {
        id, ref: p, name: p.name, kids: (placeChildren.get(id) || []).length,
        ch: p.first_ch || 9999, x: 0, y: 0, r: 7, rootId: mapRootOf(id)
      };
    });
    const byIdM = new Map(nodes.map(n => [n.id, n]));
    const edges = [];
    nodes.forEach(n => {
      (placeChildren.get(n.id) || []).forEach(c => {
        if (byIdM.has(c.id)) edges.push({ s: n.id, t: c.id, kind: 'parent', ref: null });
      });
    });
    aux.forEach(r => {
      if (byIdM.has(r.s) && byIdM.has(r.t)) edges.push({ s: r.s, t: r.t, kind: r.kind, ref: r });
    });

    // 确定性树形布局：叶子按 DFS 顺序排槽位，父节点取孩子中点；坐标只用于避让
    const roots = nodes.filter(n => {
      const p = placeById.get(n.id);
      return !p.parent || !byIdM.has(p.parent);
    });
    let slot = 0;
    const levelH = 76, slotW = 66;
    const assign = (pid, depth) => {
      const n = byIdM.get(pid);
      const kids = (placeChildren.get(pid) || []).filter(c => byIdM.has(c.id));
      if (!kids.length) { n.x = slot * slotW; n.y = depth * levelH; slot++; return; }
      kids.forEach(c => assign(c.id, depth + 1));
      const xs = kids.map(c => byIdM.get(c.id).x);
      n.x = (Math.min(...xs) + Math.max(...xs)) / 2;
      n.y = depth * levelH;
    };
    roots.forEach(r => assign(r.id, 0));
    nodes.forEach(n => { n.r = 6.5 + Math.min(n.kids, 8) * 1.1; });
    return { nodes, edges, unknown: [], sat: null, fallback: null };
  }

  /* ---------- M2：证据化示意地图 ---------- */
  function buildM2Model(ids) {
    const { m2 } = mapRelsFor(ids);
    const nodeIds = new Set(ids);
    m2.forEach(r => { nodeIds.add(r.s); nodeIds.add(r.t); });

    const dirRels = m2.filter(r => r.kind === 'direction');
    const distRels = m2.filter(r => r.kind === 'distance');
    const evidenceN = dirRels.length + distRels.length;
    // 层内方向/距离约束不足 3 条：不画任何坐标，回退 M1
    if (evidenceN < 3) {
      return {
        nodes: [], edges: [], unknown: [], sat: null,
        fallback: { reason: `该层方位证据不足（${evidenceN} 条方向/距离约束），已回退到 M1 拓扑图` }
      };
    }

    const nodes = [...nodeIds].map(id => {
      const p = placeById.get(id);
      return {
        id, ref: p, name: p.name, kids: (placeChildren.get(id) || []).length,
        x: 50, y: 50, r: 7, unknown: false, inLayer: ids.has(id), rootId: mapRootOf(id)
      };
    });
    const byIdM = new Map(nodes.map(n => [n.id, n]));
    const hasDir = new Set(), hasDist = new Set();
    m2.forEach(r => {
      if (r.kind === 'direction') { hasDir.add(r.s); hasDir.add(r.t); }
      if (r.kind === 'distance') { hasDist.add(r.s); hasDist.add(r.t); }
    });
    // 没有任何 direction / distance 证据的节点一律进方位未知区，绝不落进四象限
    nodes.forEach(n => { n.unknown = !hasDir.has(n.id) && !hasDist.has(n.id); });

    // 确定性初值：黄金角圆周，无随机种子
    const GOLD = Math.PI * (3 - Math.sqrt(5));
    nodes.forEach((n, i) => {
      const a = i * GOLD;
      n.x = 50 + Math.cos(a) * 26;
      n.y = 50 + Math.sin(a) * 26;
    });
    const active = nodes.filter(n => !n.unknown);

    // 轻量约束松弛：固定轮次迭代，结果确定、无漂移
    for (let round = 0; round < 140; round++) {
      m2.forEach(r => {
        if (r.kind !== 'direction') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const v = DIR_VEC[r.value];
        if (!v) return;
        a.x += v[0] * 1.6; a.y += v[1] * 1.6;
        b.x -= v[0] * 1.6; b.y -= v[1] * 1.6;
      });
      m2.forEach(r => {
        if (r.kind !== 'contain') return;
        const parent = byIdM.get(r.s), child = byIdM.get(r.t);
        if (!parent || !child || child.unknown) return;
        // contain 只把子节点拉进父节点区域，不锁象限
        child.x += (parent.x - child.x) * 0.12;
        child.y += (parent.y - child.y) * 0.12;
      });
      m2.forEach(r => {
        if (r.kind !== 'adjacent') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        if (d > 22) { a.x += dx / d * 0.5; a.y += dy / d * 0.5; b.x -= dx / d * 0.5; b.y -= dy / d * 0.5; }
      });
      m2.forEach(r => {
        if (r.kind !== 'distance') return;
        const a = byIdM.get(r.s), b = byIdM.get(r.t);
        if (!a || !b || a.unknown || b.unknown) return;
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        // distance 只作弱分离力，不把「百余里」折算成像素比例
        if (d < 14) { const push = (14 - d) / d * 0.4; a.x -= dx * push; a.y -= dy * push; b.x += dx * push; b.y += dy * push; }
      });
      for (let i = 0; i < active.length; i++) for (let j = i + 1; j < active.length; j++) {
        const a = active[i], b = active[j];
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
        if (d < 10) { const push = (10 - d) / d * 0.3; a.x -= dx * push; a.y -= dy * push; b.x += dx * push; b.y += dy * push; }
      }
      active.forEach(n => { n.x = Math.max(6, Math.min(94, n.x)); n.y = Math.max(6, Math.min(94, n.y)); });
    }

    const edges = m2
      .filter(r => byIdM.has(r.s) && byIdM.has(r.t))
      .map(r => ({ s: r.s, t: r.t, kind: r.kind, ref: r }));

    // 约束满足率（按布局后的实际方位核对）
    let dirOk = 0;
    dirRels.forEach(r => {
      const a = byIdM.get(r.s), b = byIdM.get(r.t);
      if (!a || !b || a.unknown || b.unknown) return;
      const v = DIR_VEC[r.value]; if (!v) return;
      let ok = true;
      if (v[0] < 0 && a.x >= b.x) ok = false;
      if (v[0] > 0 && a.x <= b.x) ok = false;
      if (v[1] < 0 && a.y >= b.y) ok = false;
      if (v[1] > 0 && a.y <= b.y) ok = false;
      if (ok) dirOk++;
    });
    let distOk = 0;
    distRels.forEach(r => {
      const a = byIdM.get(r.s), b = byIdM.get(r.t);
      if (!a || !b || a.unknown || b.unknown) return;
      if (Math.hypot(a.x - b.x, a.y - b.y) >= 10) distOk++;
    });
    const containRels = m2.filter(r => r.kind === 'contain');
    let contOk = 0;
    containRels.forEach(r => {
      const p = byIdM.get(r.s), c = byIdM.get(r.t);
      if (!p || !c || c.unknown) return;
      if (Math.hypot(p.x - c.x, p.y - c.y) <= 26) contOk++;
    });

    nodes.forEach(n => { n.r = 7 + Math.min(n.kids, 6) * 0.8; });
    return {
      nodes, edges,
      unknown: nodes.filter(n => n.unknown),
      sat: { direction: `${dirOk}/${dirRels.length}`, distance: `${distOk}/${distRels.length}`, region: `${contOk}/${containRels.length}` },
      fallback: null
    };
  }

  function computeMapModel() {
    if (mapMode === 'map2d') return buildMap2dModel();
    const ids = mapLayerNodeIds();
    if (mapMode === 'm2') return buildM2Model(ids);
    const { aux } = mapRelsFor(ids);
    return buildM1Model(ids, aux);
  }

  /* ---------- 自由画布：内容包围盒、越界判定与取景 ---------- */
  function map2dContentExtent(model) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const add = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (x < minX) minX = x; if (x > maxX) maxX = x;
      if (y < minY) minY = y; if (y > maxY) maxY = y;
    };
    const addPoly = poly => (poly || []).forEach(p => add(p[0], p[1]));
    ((model && model.nodes) || []).forEach(n => {
      if (n.unknown) return;
      add(n.x, n.y);
      const fp = n._fp;
      if (fp) {
        add(n.x - fp.w / 2, n.y - fp.h);
        add(n.x + fp.w / 2, n.y + fp.h * 0.25);
      }
    });
    ((model && model.regions) || []).forEach(r => {
      addPoly(r.polygon);
      if (Array.isArray(r.label_at)) add(r.label_at[0], r.label_at[1]);
    });
    ((model && model.political) || []).forEach(pr => {
      addPoly(pr.polygon);
      if (Array.isArray(pr.label_at)) add(pr.label_at[0], pr.label_at[1]);
    });
    ((model && model.routes) || []).forEach(rt => addPoly(rt.curve));
    const terrain = (model && model.terrain) || {};
    ['ridges', 'rivers'].forEach(k => (terrain[k] || []).forEach(f => addPoly(f.points)));
    (terrain.lakes || []).forEach(l => addPoly(l.polygon));
    ((ATLAS && ATLAS.stamps) || []).forEach(s => { if (!s.attach) add(s.x, s.y); });
    return { minX, minY, maxX, maxY };
  }
  function map2dExtentOutside(ext) {
    if (!ext || !Number.isFinite(ext.minX)) return false;
    const { w: W, h: H } = atlasCanvasSize();
    const eps = 0.01;
    return ext.minX < -eps || ext.minY < -eps || ext.maxX > W + eps || ext.maxY > H + eps;
  }
  function map2dContentOutside(model) {
    // 以源坐标为准：派生面/素材足迹略越出画布不算越界，已有书取景不变。
    const { w: W, h: H } = atlasCanvasSize();
    return ((model && model.nodes) || []).some(n => !n.unknown
      && (!Number.isFinite(n.x) || !Number.isFinite(n.y)
          || n.x < -0.01 || n.x > W + 0.01 || n.y < -0.01 || n.y > H + 0.01));
  }
  // 布局原始数据里是否有坐标超出画布（编排导出时据此自动写 canvasMode: "free"）
  function map2dLayoutOutside(layout) {
    if (!layout) return false;
    const { w: W, h: H } = canvasSizeOf(layout);
    let out = false;
    const chk = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      if (x < -0.01 || x > W + 0.01 || y < -0.01 || y > H + 0.01) out = true;
    };
    const chkPoly = poly => (poly || []).forEach(p => chk(p[0], p[1]));
    (layout.nodes || []).forEach(n => chk(n.x, n.y));
    (layout.regions || []).forEach(r => {
      chkPoly(r.polygon);
      if (Array.isArray(r.label_at)) chk(r.label_at[0], r.label_at[1]);
    });
    (layout.political_regions || []).forEach(pr => {
      chkPoly(pr.polygon);
      if (Array.isArray(pr.label_at)) chk(pr.label_at[0], pr.label_at[1]);
    });
    (layout.routes || []).forEach(rt => chkPoly(rt.curve));
    const terrain = layout.terrain || {};
    ['ridges', 'rivers'].forEach(k => (terrain[k] || []).forEach(f => chkPoly(f.points)));
    (terrain.lakes || []).forEach(l => chkPoly(l.polygon));
    (((layout.atlas || {}).stamps) || []).forEach(s => { if (!s.attach) chk(s.x, s.y); });
    return out;
  }

  /* ---------- 画布绘制 ---------- */
  function mapCanvas2d() {
    const canvas = document.getElementById('mapCanvas');
    return canvas ? { canvas, ctx: canvas.getContext('2d') } : null;
  }
  // 紧凑舞台条件：与 60-map.css 的 @media (max-width: 800px), (max-height: 560px) 同一组数值
  function mapCompactStageSize(width, height) {
    return width <= 800 || height <= 560;
  }
  function mapCompactStage() {
    if (typeof window === 'undefined') return false;
    return mapCompactStageSize(window.innerWidth || 0, window.innerHeight || 0);
  }
  function mapCompactFullCanvas() {
    return !!(mapModel && mapModel.map2d && map2dLayer === 'all' && !map2dContentOutside(mapModel));
  }
  function mapCompactStageHeight(rectW, vh, fullCanvas, cw, ch) {
    const vhNum = vh || 800;
    if (fullCanvas) {
      const pad = 14, cwInner = Math.max(40, rectW - pad * 2);
      const byWidth = Math.round((ch * (cwInner / cw) + pad * 2) * 100) / 100;
      const capByView = Math.max(170, Math.round(vhNum * 0.56));
      return Math.min(byWidth, capByView);
    }
    return Math.max(170, Math.min(420, Math.round(vhNum * 0.48)));
  }
  function mapSyncCompactStageHeight(stage) {
    if (!stage) return false;
    if (mapFsOn || !mapCompactStage()) {
      if (stage.style && stage.style.height) { stage.style.height = ''; return true; }
      return false;
    }
    const rectW = stage.getBoundingClientRect().width;
    if (!(rectW > 0)) return false;
    const cs = atlasCanvasSize();
    const vh = (typeof window !== 'undefined' && window.innerHeight) || 800;
    const next = mapCompactStageHeight(rectW, vh, mapCompactFullCanvas(), cs.w, cs.h) + 'px';
    if (stage.style.height !== next) { stage.style.height = next; return true; }
    return false;
  }
  // 紧凑舞台 2D 等比取景：kx=ky 严格相等，内容居中，fitKx/fitKy 同步
  function map2dCompactFit(stageW, stageH) {
    const { w: CW, h: CH } = atlasCanvasSize();
    const fullCanvas = mapCompactFullCanvas();
    let x0 = 0, y0 = 0, bw = CW, bh = CH, pad = 14;
    if (!fullCanvas) {
      pad = Math.max(14, Math.min(stageW, stageH) * 0.035);
      if (map2dLayer !== 'all') {
        let nMinX = Infinity, nMinY = Infinity, nMaxX = -Infinity, nMaxY = -Infinity, cnt = 0;
        (mapModel.nodes || []).forEach(n => {
          if (n.unknown) return;
          nMinX = Math.min(nMinX, n.x); nMaxX = Math.max(nMaxX, n.x);
          nMinY = Math.min(nMinY, n.y); nMaxY = Math.max(nMaxY, n.y);
          cnt++;
        });
        if (cnt) {
          x0 = nMinX; y0 = nMinY;
          bw = Math.max(nMaxX - nMinX, 1); bh = Math.max(nMaxY - nMinY, 1);
        }
      } else {
        const ext = map2dContentExtent(mapModel);
        x0 = Math.min(0, ext.minX); y0 = Math.min(0, ext.minY);
        bw = Math.max(Math.max(CW, ext.maxX) - x0, 1);
        bh = Math.max(Math.max(CH, ext.maxY) - y0, 1);
      }
    }
    // 全屏 100% 全览给顶部悬浮条预留安全区，避免浮条下沿遮住地图顶部地名；非全屏 topInset=0 公式不变
    const topInset = (mapFsOn && fullCanvas) ? 48 : 0;
    const availH = Math.max(40, stageH - topInset);
    const k = Math.max(0.05, Math.min((stageW - pad * 2) / bw, (availH - pad * 2) / bh));
    return {
      k, kx: k, ky: k,
      x: stageW / 2 - (x0 + bw / 2) * k,
      y: topInset + availH / 2 - (y0 + bh / 2) * k,
      fitKx: k, fitKy: k
    };
  }
  /** 双指捏合单步：先随中点平移，再以当前中点为锚调 zoomMapBy（复用唯一 0.35–6 限幅），返回新的中点与指距。 */
  function mapPinchStep(prev, ax, ay, bx, by) {
    const mx = (ax + bx) / 2, my = (ay + by) / 2;
    const d = Math.hypot(ax - bx, ay - by) || 1;
    mapView.x += mx - prev.mx;
    mapView.y += my - prev.my;
    zoomMapBy(d / (prev.d || 1), mx, my);
    return { mx, my, d };
  }
  function mapFit() {
    const stage = document.getElementById('mapStage');
    if (!stage || !mapModel || (!mapModel.nodes.length && !(mapModel.regions && mapModel.regions.length))) {
      mapView = { x: 0, y: 0, k: 1, kx: 1, ky: 1, fitKx: 1, fitKy: 1 };
      return;
    }
    const rect = stage.getBoundingClientRect();
    if (mapModel.map2d && (mapCompactStage() || mapFsOn)) {
      Object.assign(mapView, map2dCompactFit(rect.width, rect.height));
      return;
    }
    const pad = mapModel.map2d ? 26 : 42;
    let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
    if (mapModel.regions) {
      mapModel.regions.forEach(reg => (reg.polygon || []).forEach(pt => {
        minX = Math.min(minX, pt[0]); maxX = Math.max(maxX, pt[0]);
        minY = Math.min(minY, pt[1]); maxY = Math.max(maxY, pt[1]);
      }));
    }
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      minX = Math.min(minX, n.x); maxX = Math.max(maxX, n.x);
      minY = Math.min(minY, n.y); maxY = Math.max(maxY, n.y);
    });
    const w = Math.max(maxX - minX, 1), h = Math.max(maxY - minY, 1);
    if (mapModel.map2d) {
      // 2D 示意：0–W / 0–H 直接映射到底图（100% = 整张画布）；单层视图按该层节点包围盒取景。
      const { w: CW, h: CH } = atlasCanvasSize();
      const baseKx = rect.width / CW, baseKy = rect.height / CH;
      let nMinX = 1e9, nMinY = 1e9, nMaxX = -1e9, nMaxY = -1e9;
      mapModel.nodes.forEach(n => {
        if (n.unknown) return;
        nMinX = Math.min(nMinX, n.x); nMaxX = Math.max(nMaxX, n.x);
        nMinY = Math.min(nMinY, n.y); nMaxY = Math.max(nMaxY, n.y);
      });
      const hasNodes = Number.isFinite(nMinX) && Number.isFinite(nMaxX);
      if (map2dLayer !== 'all' && hasNodes) {
        const bw = Math.max(nMaxX - nMinX, 1), bh = Math.max(nMaxY - nMinY, 1);
        // x/y 乘同一个缩放倍数，保留 0–100 画布原有的横纵映射比例，不拉变形。
        const z = Math.max(0.25, Math.min(
          (rect.width - pad * 2) / (bw * baseKx),
          (rect.height - pad * 2) / (bh * baseKy)));
        mapView.kx = baseKx * z;
        mapView.ky = baseKy * z;
        mapView.k = Math.min(mapView.kx, mapView.ky);
        mapView.x = rect.width / 2 - (nMinX + nMaxX) / 2 * mapView.kx;
        mapView.y = rect.height / 2 - (nMinY + nMaxY) / 2 * mapView.ky;
      } else {
        const ext = map2dContentExtent(mapModel);
        if (!map2dContentOutside(mapModel)) {
          mapView.kx = baseKx;
          mapView.ky = baseKy;
          mapView.k = Math.min(mapView.kx, mapView.ky);
          mapView.x = 0; mapView.y = 0;
        } else {
          // 自由画布：取「0–W / 0–H 画布 ∪ 全部内容」的并集，按原横纵比例整体适配到舞台内
          const x0 = Math.min(0, ext.minX), y0 = Math.min(0, ext.minY);
          const x1 = Math.max(CW, ext.maxX), y1 = Math.max(CH, ext.maxY);
          const pad = Math.max(14, Math.min(rect.width, rect.height) * 0.035);
          const z = Math.max(0.05, Math.min(
            (rect.width - pad * 2) / ((x1 - x0) * baseKx),
            (rect.height - pad * 2) / ((y1 - y0) * baseKy)));
          mapView.kx = baseKx * z;
          mapView.ky = baseKy * z;
          mapView.k = Math.min(mapView.kx, mapView.ky);
          mapView.x = rect.width / 2 - (x0 + x1) / 2 * mapView.kx;
          mapView.y = rect.height / 2 - (y0 + y1) / 2 * mapView.ky;
        }
      }
      mapView.fitKx = mapView.kx; mapView.fitKy = mapView.ky;
    } else {
      const maxK = 1.6;
      mapView.k = Math.max(0.3, Math.min((rect.width - pad * 2) / w, (rect.height - pad * 2) / h, maxK));
      mapView.kx = mapView.ky = mapView.k;
      mapView.x = rect.width / 2 - (minX + maxX) / 2 * mapView.k;
      mapView.y = rect.height / 2 - (minY + maxY) / 2 * mapView.k;
      mapView.fitKx = mapView.kx; mapView.fitKy = mapView.ky;
    }
  }
  function mapZoomScale() {
    const fit = mapView.fitKx || mapView.kx || 1;
    const now = mapView.kx || mapView.k || 1;
    return Math.max(0.2, Math.min(8, now / fit));
  }
  function syncMapZoomLabel() {
    const all = document.querySelectorAll('.map-zoom-value');
    const fallback = document.getElementById('mapZoomValue');
    const els = all && all.length ? Array.from(all) : (fallback ? [fallback] : []);
    if (!els.length) return;
    const pct = Math.round(mapZoomScale() * 100);
    els.forEach(el => {
      el.textContent = pct + '%';
      el.title = `当前缩放 ${pct}% · 点击恢复到 100%`;
    });
  }
  function mapLabelScale() {
    const z = mapZoomScale();
    return z >= 1 ? Math.min(1.8, Math.pow(z, 0.6)) : 1;
  }
  function mToScreen(n) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: n.x * kx + mapView.x, y: n.y * ky + mapView.y };
  }
  /** 地图缩放唯一入口：倍数作用于「适配比例」而非像素；kx/ky 必须同乘避免拉变形。(ax, ay) 是缩放锚点。 */
  function zoomMapBy(f, ax, ay) {
    const kx0 = mapView.kx || mapView.k, ky0 = mapView.ky || mapView.k;
    const fx = mapView.fitKx || kx0, fy = mapView.fitKy || ky0;
    const wx = (ax - mapView.x) / kx0;
    const wy = (ay - mapView.y) / ky0;
    const z = Math.max(0.35, Math.min(6, (kx0 / fx) * f));
    mapView.kx = fx * z;
    mapView.ky = fy * z;
    mapView.k = Math.min(mapView.kx, mapView.ky);
    mapView.x = ax - wx * mapView.kx;
    mapView.y = ay - wy * mapView.ky;
  }

  function zoomBy(f) {
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    zoomMapBy(f, rect.width / 2, rect.height / 2);
    drawMap();
  }

  function mapEdgeStyle(edge) {
    if (mapMode === 'topo') {
      if (edge.kind === 'parent') return { color: '#C9C2B2', width: 1.3, dash: [], alpha: 0.85 };
      return { color: '#9A9488', width: 1.1, dash: [5, 4], alpha: 0.75 };
    }
    if (mapMode === 'map2d') {
      const dashed = ['portal', 'travel_path', 'road', 'river', 'separated_by', 'in_between'].includes(edge.kind);
      return dashed
        ? { color: '#9A9488', width: 1.1, dash: [5, 4], alpha: 0.7 }
        : { color: '#8A8578', width: 1.2, dash: [], alpha: 0.85 };
    }
    const conf = (edge.ref && edge.ref.confidence) || 'medium';
    const st = CONF_STYLE_MAP[conf] || CONF_STYLE_MAP.medium;
    return st;
  }
  const CONF_STYLE_MAP = {
    high:   { color: '#6B675E', width: 1.6, dash: [],        alpha: 0.92 },
    medium: { color: '#9A9488', width: 1.2, dash: [6, 4],   alpha: 0.7 },
    low:    { color: '#B4B2A9', width: 1.0, dash: [1.5, 3],  alpha: 0.4 }
  };

  function drawMap() {
    syncMapZoomLabel();
    const pack = mapCanvas2d();
    if (!pack || !mapModel) return;
    const { canvas, ctx } = pack;
    const stage = document.getElementById('mapStage');
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    if (mapModel.fallback) return;
    if (mapModel.map2d) { drawMap2d(ctx, rect); return; }
    if (!mapModel.nodes.length) return;

    // 边
    mapModel.edges.forEach(edge => {
      const a = mapModel.nodes.find(n => n.id === edge.s);
      const b = mapModel.nodes.find(n => n.id === edge.t);
      if (!a || !b) return;
      const sa = mToScreen(a), sb = mToScreen(b);
      const st = mapEdgeStyle(edge);
      const isHover = edge === mapHoverEdge;
      ctx.beginPath();
      ctx.strokeStyle = st.color;
      ctx.lineWidth = st.width * (isHover ? 1.7 : 1);
      ctx.globalAlpha = Math.min(1, st.alpha + (isHover ? 0.25 : 0));
      ctx.setLineDash(st.dash);
      ctx.moveTo(sa.x, sa.y); ctx.lineTo(sb.x, sb.y);
      ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    // 节点（M2 方位未知节点只进托盘，不画进四象限画布）
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      const s = mToScreen(n);
      const color = mapMode === 'm2' && !n.inLayer ? '#9A9488' : mapColorOf(n.rootId);
      ctx.beginPath();
      ctx.arc(s.x, s.y, n.r, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 1.2;
      ctx.stroke();

      const hover = n === mapHoverNode;
      const showLabel = hover || (mapMode === 'topo'
        ? (n.kids >= 1 || n.id === resolvedMapLayer())
        : (n.inLayer && (n.kids >= 1 || n.id === resolvedMapLayer())));
      if (showLabel) {
        ctx.font = `${hover ? '600 ' : ''}12px -apple-system, "PingFang SC", sans-serif`;
        ctx.fillStyle = '#2B2A26';
        ctx.textAlign = 'center';
        ctx.fillText(n.name, s.x, s.y + n.r + 13 / Math.max(mapView.k, 0.6));
      }
    });

    // 悬停提示
    if (mapHoverEdge) {
      const r = mapHoverEdge.ref;
      const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
      const text = `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · 第 ${ch} 章`;
      drawMapTooltip(ctx, text);
    } else if (mapHoverNode) {
      const n = mapHoverNode;
      const extra = mapMode === 'm2'
        ? (n.unknown ? '方位未知（无方向/距离证据）' : '示意坐标（非真实经纬度）')
        : '归属/拓扑位置，仅用于避让';
      drawMapTooltip(ctx, `${n.name} · ${extra}`);
    }
  }

  // 单文件形态没有懒加载 refreshMapData 的时机，初始化时也恢复一次本地保存的编排。
  if (MAP_LAYOUT) mapRestoreSavedLayout();



/* Novel Atlas viewer · 区块面生成器
   职责：把一组子地点的素材外壳变成贴合分布、同父区域互斥的区域轮廓。
   像素场：每个子地点一个核（位置取节点、半径按素材宽），画布纵向压到约 1/3 所以核按椭圆算；
   同父组加权 Voronoi 竞争格集，带 maxDistance 时只在半径内取格。 */

  const ATLAS_SURFACE_GRID = 150;
  // 世界 y 的 1 单位在屏幕上只有 x 的 1/3，核的视觉圆在世界坐标里是竖椭圆
  const ATLAS_SURFACE_ASPECT = 3;

  // 像素场网格参数：默认 0–100、G×G 方格；传 bounds 与 gx/gy 可铺到更大的世界矩形（宽画布/自由画布）。
  function atlas2dSurfaceGrid(o, G) {
    const b = (o && o.bounds) || null;
    const x0 = b && isFinite(b.x0) ? b.x0 : 0;
    const y0 = b && isFinite(b.y0) ? b.y0 : 0;
    const x1 = b && isFinite(b.x1) ? b.x1 : 100;
    const y1 = b && isFinite(b.y1) ? b.y1 : 100;
    const gx = (o && o.gx) || G;
    const gy = (o && o.gy) || G;
    return { x0, y0, x1, y1, gx, gy, cellX: (x1 - x0) / gx, cellY: (y1 - y0) / gy };
  }

  // 在前景格与空白格之间收集有向边（顺时针绕前景），用于连成闭合环。
  function atlas2dSurfaceEdges(mask, gx, gy) {
    const key = (i, j) => j * (gx + 1) + i;
    const map = new Map();
    const push = (i0, j0, i1, j1) => {
      const k = key(i0, j0);
      if (!map.has(k)) map.set(k, []);
      map.get(k).push({ to: key(i1, j1), dx: i1 - i0, dy: j1 - j0 });
    };
    for (let j = 0; j < gy; j++) {
      for (let i = 0; i < gx; i++) {
        if (!mask[j * gx + i]) continue;
        if (!(j > 0 && mask[(j - 1) * gx + i])) push(i, j, i + 1, j);
        if (!(i < gx - 1 && mask[j * gx + i + 1])) push(i + 1, j, i + 1, j + 1);
        if (!(j < gy - 1 && mask[(j + 1) * gx + i])) push(i + 1, j + 1, i, j + 1);
        if (!(i > 0 && mask[j * gx + i - 1])) push(i, j + 1, i, j);
      }
    }
    return map;
  }

  // 把有向边首尾相接成环；顶点处有多条出边时（对角相接）优先右转。
  function atlas2dSurfaceLoops(mask, gx, gy) {
    const edges = atlas2dSurfaceEdges(mask, gx, gy);
    const used = new Set();
    const loops = [];
    const turn = (inDx, inDy, dx, dy) => {
      const a = Math.atan2(dy, dx) - Math.atan2(inDy, inDx);
      let t = a;
      while (t <= -Math.PI) t += Math.PI * 2;
      while (t > Math.PI) t -= Math.PI * 2;
      return t;
    };
    Array.from(edges.keys()).forEach(start => {
      if (used.has(start)) return;
      const loop = [];
      let cur = start, inDx = 0, inDy = 0, first = true, guard = 0;
      while (guard++ < gx * gy * 2) {
        const outs = edges.get(cur);
        if (!outs || !outs.length) break;
        let pick = null;
        for (let k = 0; k < outs.length; k++) {
          const e = outs[k];
          if (used.has(cur + '>' + e.to)) continue;
          if (first) { pick = e; break; }
          const t = turn(inDx, inDy, e.dx, e.dy);
          if (!pick || t < turn(inDx, inDy, pick.dx, pick.dy)) pick = e;
        }
        if (!pick) break;
        used.add(cur + '>' + pick.to);
        loop.push(cur);
        cur = pick.to;
        inDx = pick.dx; inDy = pick.dy;
        first = false;
        if (cur === start) break;
      }
      if (loop.length >= 4) loops.push(loop);
    });
    return loops;
  }

  // 从网格里取出的边界是一圈 90° 台阶，必须先把台阶抹掉再平滑，
  // 否则 Chaikin 只会把每个小拐角切一下，整体仍是锯齿。
  function atlas2dSurfaceSimplify(points, tol) {
    if (!points || points.length < 4) return (points || []).slice();
    const d2seg = (p, a, b) => {
      const vx = b[0] - a[0], vy = b[1] - a[1];
      const len2 = vx * vx + vy * vy;
      if (!len2) return Math.hypot(p[0] - a[0], p[1] - a[1]);
      let t = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / len2;
      t = Math.max(0, Math.min(1, t));
      return Math.hypot(p[0] - (a[0] + vx * t), p[1] - (a[1] + vy * t));
    };
    const dp = pts => {
      if (pts.length < 3) return pts.slice();
      let idx = -1, far = tol;
      for (let i = 1; i < pts.length - 1; i++) {
        const d = d2seg(pts[i], pts[0], pts[pts.length - 1]);
        if (d > far) { far = d; idx = i; }
      }
      if (idx < 0) return [pts[0], pts[pts.length - 1]];
      const left = dp(pts.slice(0, idx + 1));
      const right = dp(pts.slice(idx));
      return left.slice(0, -1).concat(right);
    };
    // 闭合环先按最远点切成两段，再各自简化
    let far = 1, best = -1;
    for (let i = 1; i < points.length; i++) {
      const d = Math.hypot(points[i][0] - points[0][0], points[i][1] - points[0][1]);
      if (d > best) { best = d; far = i; }
    }
    const a = dp(points.slice(0, far + 1));
    const b = dp(points.slice(far).concat([points[0]]));
    const out = a.slice(0, -1).concat(b.slice(0, -1));
    return out.length >= 3 ? out : points.slice();
  }

  function atlas2dSurfaceRingArea(poly) {    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i], q = poly[(i + 1) % poly.length];
      a += p[0] * q[1] - q[0] * p[1];
    }
    return a / 2;
  }

  // 一组区域在同一张场上竞争，返回 Map<id, 掩码>；items: [{ id, kernels: [{x,y,r}], clip?, maxDistance? }]
  // opts.aspect：世界 y 1 单位 = 屏幕上 x 的 1/aspect（主图 3，局部图 1）；opts.bounds/gx/gy 指定世界矩形与网格数。
  function atlas2dSurfaceMasks(items, opts) {
    const o = opts || {};
    const G = o.grid || ATLAS_SURFACE_GRID;
    const gr = atlas2dSurfaceGrid(o, G);
    const { x0, y0, gx, gy, cellX, cellY } = gr;
    const spread = o.spread || 1.1;
    const aspect = o.aspect > 0 ? o.aspect : ATLAS_SURFACE_ASPECT;
    // 有父级的组：同父区域瓜分父级辖区；没有父级的组：只用核的势力范围。
    const fill = o.fillParent !== false;
    // maxDistance：离自己的核的距离上限（世界 x 单位，y 按画幅比例折算）；超出留空归父级。
    const reachOf = it => (typeof it.maxDistance === 'number' && isFinite(it.maxDistance) ? it.maxDistance : null);
    const owner = new Int16Array(gx * gy).fill(-1);
    const best = new Float32Array(gx * gy).fill(Infinity);
    // 全量扫描：瓜分父级时远离所有核的格也要有归属；带 maxDistance 时归属仍由所有核公平竞争。
    const scanAll = fill || items.some(it => reachOf(it) != null);
    items.forEach((it, idx) => {
      (it.kernels || []).forEach(k => {
        const r = Math.max(0.4, k.r || 1);
        const i0 = scanAll ? 0 : Math.max(0, Math.floor((k.x - r * spread - x0) / cellX));
        const i1 = scanAll ? gx - 1 : Math.min(gx - 1, Math.ceil((k.x + r * spread - x0) / cellX));
        const j0 = scanAll ? 0 : Math.max(0, Math.floor((k.y - r * spread * aspect - y0) / cellY));
        const j1 = scanAll ? gy - 1 : Math.min(gy - 1, Math.ceil((k.y + r * spread * aspect - y0) / cellY));
        for (let j = j0; j <= j1; j++) {
          const wy = y0 + (j + 0.5) * cellY;
          const ny = (wy - k.y) / (r * aspect);
          for (let i = i0; i <= i1; i++) {
            const wx = x0 + (i + 0.5) * cellX;
            const nx = (wx - k.x) / r;
            const q = Math.hypot(nx, ny);
            const g = j * gx + i;
            // 只在「更靠近自己的核」时才换归属，同父区域因此严格互斥
            if (q < best[g]) { best[g] = q; owner[g] = idx; }
          }
        }
      });
    });
    const out = new Map();
    items.forEach((it, idx) => {
      const mask = new Uint8Array(gx * gy);
      let any = false;
      const hasClip = !!(it.clip && it.clip.length >= 3);
      const needSpread = !hasClip || !fill;
      const reach = reachOf(it);
      const kernels = it.kernels || [];
      for (let j = 0; j < gy; j++) {
        const wy = y0 + (j + 0.5) * cellY;
        for (let i = 0; i < gx; i++) {
          const g = j * gx + i;
          if (owner[g] !== idx) continue;
          // 瓜分父级时不看距离，只要求这格离自己的核最近；否则限制在核的势力范围内
          if (needSpread && reach == null && best[g] > spread) continue;
          const wx = x0 + (i + 0.5) * cellX;
          // 超出自身半径的格子留空：辖区只在地标周围成形，不铺满父级
          if (reach != null) {
            let ad = Infinity;
            for (let q = 0; q < kernels.length; q++) {
              ad = Math.min(ad, Math.hypot(wx - kernels[q].x, (wy - kernels[q].y) / aspect));
            }
            if (ad > reach) continue;
          }
          if (hasClip && !atlas2dPolyContains([wx, wy], it.clip)) continue;
          mask[g] = 1;
          any = true;
        }
      }
      if (any) out.set(it.id, mask);
    });
    return out;
  }

  // 掩码形态运算：并/交/外扩/计数。外扩量是世界 x 单位，y 按画幅比例放大；父级辖区 = 自身∪子级并集再外扩 regionPadding。
  function atlas2dMaskCount(mask) {
    let n = 0;
    for (let g = 0; g < mask.length; g++) if (mask[g]) n++;
    return n;
  }
  function atlas2dMaskUnion(target, src) {
    if (!src) return target;
    for (let g = 0; g < target.length; g++) if (src[g]) target[g] = 1;
    return target;
  }
  function atlas2dMaskIntersect(target, src) {
    if (!src) { target.fill(0); return target; }
    for (let g = 0; g < target.length; g++) if (!src[g]) target[g] = 0;
    return target;
  }
  function atlas2dMaskDilate(mask, G, radius, opts) {
    const out = mask.slice();
    if (!(radius > 0)) return out;
    const { gx, gy, cellX, cellY } = atlas2dSurfaceGrid(opts, G);
    const rx = Math.max(1, Math.round(radius / cellX));
    const ry = Math.max(1, Math.round(radius * ATLAS_SURFACE_ASPECT / cellY));
    for (let j = 0; j < gy; j++) {
      for (let i = 0; i < gx; i++) {
        if (!mask[j * gx + i]) continue;
        for (let dj = -ry; dj <= ry; dj++) {
          const jj = j + dj;
          if (jj < 0 || jj >= gy) continue;
          const fy = dj / ry;
          for (let di = -rx; di <= rx; di++) {
            const ii = i + di;
            if (ii < 0 || ii >= gx) continue;
            if (di * di / (rx * rx) + fy * fy <= 1) out[jj * gx + ii] = 1;
          }
        }
      }
    }
    return out;
  }

  // 掩码 → 轮廓：可有多片（被兄弟顶开）、可带洞（内海被外海包住）
  function atlas2dSurfaceFromMask(mask, opts) {
    const o = opts || {};
    const G = o.grid || ATLAS_SURFACE_GRID;
    const { x0, y0, gx, gy, cellX, cellY } = atlas2dSurfaceGrid(o, G);
    const tol = Math.min(cellX, cellY) * 2;
    const rings = atlas2dSurfaceLoops(mask, gx, gy).map(loop => {
      const pts = loop.map(k => {
        const i = k % (gx + 1), j = Math.floor(k / (gx + 1));
        return [x0 + i * cellX, y0 + j * cellY];
      });
      return { pts: atlasChaikin(atlas2dSurfaceSimplify(pts, tol), 3), area: Math.abs(atlas2dSurfaceRingArea(pts)) };
    }).filter(r => r.pts.length >= 4);
    if (!rings.length) return null;
    // 被别的环包住就加一层深度：偶数层是外轮廓，奇数层是洞
    rings.forEach(r => {
      r.depth = 0;
      rings.forEach(other => {
        if (other !== r && other.area > r.area && atlas2dPolyContains(r.pts[0], other.pts)) r.depth++;
      });
    });
    const outers = rings.filter(r => r.depth % 2 === 0);
    if (!outers.length) return null;
    // 一个区域可能被兄弟切成好几片：全部保留，不能只留最大的一块。
    const parts = outers.map(outer => ({
      polygon: outer.pts,
      holes: rings.filter(r => r.depth % 2 === 1 && atlas2dPolyContains(r.pts[0], outer.pts)).map(r => r.pts)
    }));
    parts.sort((a, b) => Math.abs(atlas2dSurfaceRingArea(b.polygon)) - Math.abs(atlas2dSurfaceRingArea(a.polygon)));
    return { polygon: parts[0].polygon, holes: parts[0].holes, parts };
  }


/* Novel Atlas viewer · 地图纸面、地形与 stamp
   职责：纸底 / 海陆水洗 / 地形 / 山脊 / 建筑与植被 stamp */
  /* ---------- 示意 2D 绘制 ---------- */
  // 位图资产：构建时资源占位被替换为 data URI；运行时缓存 Image。
  const mapAssetCache = {};
  function mapAsset(full) {
    if (!mapAssetCache[full]) {
      const img = new Image();
      img.src = full;
      mapAssetCache[full] = img;
    }
    return mapAssetCache[full];
  }
  // cover 铺满：保持比例，允许上下/左右微裁，不变形
  function drawCover(ctx, img, rect) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.max(rect.width / iw, rect.height / ih);
    const w = iw * scale, h = ih * scale;
    ctx.drawImage(img, (rect.width - w) / 2, (rect.height - h) / 2, w, h);
    return true;
  }
  // 把图片 cover 到指定 box（保留 x/y），用于海域纹理，不能复用顶部 0,0 的 drawCover
  function drawBoxCover(ctx, img, box) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.max(box.w / iw, box.h / ih);
    const w = iw * scale, h = ih * scale;
    ctx.drawImage(img, box.x + (box.w - w) / 2, box.y + (box.h - h) / 2, w, h);
    return true;
  }
  // contain 放入给定矩形，保持比例居中
  function drawContain(ctx, img, x, y, w, h) {
    if (!img.complete || !img.naturalWidth) return false;
    const iw = img.naturalWidth, ih = img.naturalHeight;
    const scale = Math.min(w / iw, h / ih);
    const dw = iw * scale, dh = ih * scale;
    ctx.drawImage(img, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
    return true;
  }
  function drawPolyline(ctx, pts) {
    ctx.beginPath();
    pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
  }
  /* ---------- 示意 2D 绘制：atlas-kit 数据驱动 ---------- */
  // 手绘底件 webp 作为可选 stamp；路线/标记/UI 由代码绘制，位置来自 map_layout。
  let ATLAS = (MAP_LAYOUT && MAP_LAYOUT.atlas) || {};
  let ATLAS_THEME = Object.assign({
    ink: '#3B332A', accent: '#A66A45', seal: '#A93828', paper: '#E8DCC5',
    water: '#6E8E96', route: '#8A7254', muted: '#8D8070'
  }, ATLAS.palette || {});

  // 素材路径与 id 不写死：构建时把 manifest web 条目注入 _assets，这里按 type/role/web 取。
  const ASSET_MANIFEST = FULL_D._assets || {};
  const ASSET_LIST = (ASSET_MANIFEST.assets || [])
    .concat(ASSET_MANIFEST.support_assets || [])
    .filter(a => a.web && a.src);
  const EMPTY_SRC = 'data:image/gif;base64,R0lGODlhAQABAAAAACw=';
  const assetByRole = role => ASSET_LIST.find(a => a.role === role) || null;
  const assetObj = a => a ? { id: a.id, src: a.src } : null;
  const ATLAS_STAMPS = ASSET_LIST
    .filter(a => !a.role && a.type !== 'support' && a.type !== 'base')
    .map(a => ({ id: a.id, type: a.type, place_type: a.place_type || '',
                 pivot: a.pivot || ASSET_MANIFEST.pivot_default || [0.5, 0.875],
                 src: a.src }));
  const ATLAS_STAMP_BY_ID = Object.create(null);
  ATLAS_STAMPS.forEach(a => { ATLAS_STAMP_BY_ID[a.id] = a; });
  // 地点语义类型（places[].type）→ 同 place_type 的素材池；按 id 排序保证
  // 同一地点在任意 manifest 顺序下都挑到同一张。
  const ATLAS_PLACE_TYPE_STAMPS = Object.create(null);
  ATLAS_STAMPS.forEach(a => {
    if (!a.place_type) return;
    (ATLAS_PLACE_TYPE_STAMPS[a.place_type] = ATLAS_PLACE_TYPE_STAMPS[a.place_type] || []).push(a);
  });
  Object.keys(ATLAS_PLACE_TYPE_STAMPS).forEach(k => {
    ATLAS_PLACE_TYPE_STAMPS[k].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  });
  // 按地点类型自动配图时的默认宽度（画布宽百分比），沿用旧 ATLAS_AUTO_STAMP 的档位。
  const ATLAS_PLACE_TYPE_W = {
    city: 3.6, town: 3.4, village: 3.2, market: 3.4, sect: 3.6,
    cave: 3.2, pass: 3.4, island: 4.0, mountain: 4.2, water: 4.0
  };
  // 没被显式配图的节点，按标记类型挑一张通用 kit；山脉、谷、岛这类地理实体不配建筑。
  const ATLAS_AUTO_STAMP = {
    city: { asset: 'arch_city_wall_01', w: 3.6 },
    town: { asset: 'geo_l3_town_01', w: 3.4 },
    hamlet: { asset: 'geo_l3_town_01', w: 3.0 },
    village: { asset: 'arch_village_01', w: 3.2 },
    sect: { asset: 'arch_sect_gate_01', w: 3.6 },
    secret: { asset: 'arch_cave_01', w: 3.2 },
    // 素材库没有专用码头底件：渡口/港口按同类市镇底件画（arch_pass_01 是关隘，语义不符）
    dock: { asset: 'geo_l3_town_01', w: 3.2 },
    island: { asset: 'geo_l3_island_reef_01', w: 4.0 },
    reef: { asset: 'geo_l3_island_reef_01', w: 3.2 },
    // 海上的山用山形底件：岛形底件会和父级岛屿糊成两块叠在一起。
    seaPeak: { asset: 'terrain_peak_01', w: 4.2 }
  };
  function atlasAutoStamp(n) {
    if (!n || n.unknown || n.stamp === false) return null;
    // 有 place_type 时从 manifest 同类型素材按地点 id 固定挑一张；否则回退名称正则。
    const placeType = n.ref && n.ref.type;
    const pool = placeType && ATLAS_PLACE_TYPE_STAMPS[placeType];
    if (pool && pool.length) {
      const hv = atlasHash(String(n.id || (n.ref && n.ref.id) || n.name || ''));
      return { asset: pool[hv % pool.length].id,
               w: ATLAS_PLACE_TYPE_W[placeType] || 3.4 };
    }
    const name = String(n.name || '');
    if (/渡|港|埠|码头|船/.test(name)) return ATLAS_AUTO_STAMP.dock;
    // 岛礁必须用岛屿底件：没有这条规则时，未显式配图的海岛只能画成一个空心圆点
    if (/岛|屿|礁/.test(name)) return n.rank === 3 ? ATLAS_AUTO_STAMP.reef : ATLAS_AUTO_STAMP.island;
    // 海上的山/峰/崖按「海上孤峰」处理，同样不再留空点
    if (n.ref && n.ref.branch === 'ocean' && /山|峰|崖|岭/.test(name)) return ATLAS_AUTO_STAMP.seaPeak;
    const type = atlasMarkerTypeOf(n);
    if (type === 'city') {
      if (/村|寨|集|乡/.test(name)) return ATLAS_AUTO_STAMP.village;
      // 堡/镇/街和 rank3 的小地方用低墙小城，避免一路全是同款城墙
      if (/堡|镇|街/.test(name) || n.rank === 3) return ATLAS_AUTO_STAMP.hamlet;
      return n.rank === 1 ? ATLAS_AUTO_STAMP.city : ATLAS_AUTO_STAMP.town;
    }
    if (type === 'sect') return ATLAS_AUTO_STAMP.sect;
    if (type === 'secret') return ATLAS_AUTO_STAMP.secret;
    return null;
  }
  const FEATHER_CACHE = new Map();
  let ATLAS_WASH_PATTERN = null;
  // 程序化 wash 砖：替代原来的水墨洗染 webp，避免资源文件依赖
  function atlasWashTile() {
    const S = 256;
    const c = document.createElement('canvas');
    c.width = S; c.height = S;
    const g = c.getContext('2d');
    g.clearRect(0, 0, S, S);
    // 分层随机椭圆：深褐 + 浅米，模拟水墨洇开
    const blobs = [
      [0.25, 0.30, 0.22, 0.18, 0.050, 'rgba(120,96,64,'],
      [0.70, 0.42, 0.28, 0.22, 0.040, 'rgba(150,120,80,'],
      [0.48, 0.72, 0.20, 0.16, 0.045, 'rgba(130,100,70,'],
      [0.15, 0.75, 0.16, 0.12, 0.035, 'rgba(110,88,58,'],
      [0.82, 0.78, 0.18, 0.14, 0.030, 'rgba(140,112,76,'],
      [0.55, 0.18, 0.14, 0.10, 0.030, 'rgba(160,132,92,']
    ];
    blobs.forEach(([fx, fy, rw, rh, a, col]) => {
      g.save();
      g.translate(S * fx, S * fy);
      g.scale(rw * 2, rh * 2);
      const rg = g.createRadialGradient(0, 0, 0, 0, 0, 1);
      rg.addColorStop(0, col + a + ')');
      rg.addColorStop(0.7, col + (a * 0.4) + ')');
      rg.addColorStop(1, col + '0)');
      g.fillStyle = rg;
      g.beginPath();
      g.arc(0, 0, 1, 0, Math.PI * 2);
      g.fill();
      g.restore();
    });
    // 噪点细点，让拼缝处不那么「块」
    for (let i = 0; i < 220; i++) {
      const x = (i * 37 % S), y = (i * 67 % S);
      g.fillStyle = (i % 3) ? 'rgba(110,88,60,0.05)' : 'rgba(180,155,115,0.05)';
      g.fillRect(x, y, 1, 1);
    }
    c.complete = true;
    c.naturalWidth = S;
    c.naturalHeight = S;
    return c;
  }
  // 给素材四周做透明度渐隐，避免贴图硬边；结果按图片 + 羽化比例缓存。
  function featheredImage(img, feather = 0.08) {
    if (!img || !img.complete || !img.naturalWidth) return img;
    const key = img.src + '|' + feather;
    if (FEATHER_CACHE.has(key)) return FEATHER_CACHE.get(key);
    const w = img.naturalWidth, h = img.naturalHeight;
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    const g = canvas.getContext('2d');
    g.drawImage(img, 0, 0);
    const mask = document.createElement('canvas');
    mask.width = w; mask.height = h;
    const m = mask.getContext('2d');
    m.fillStyle = '#fff';
    m.fillRect(0, 0, w, h);
    m.globalCompositeOperation = 'destination-out';
    const f = Math.max(1, Math.min(w, h) * feather);
    let grad = m.createLinearGradient(0, 0, f, 0);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, 0, f, h);
    grad = m.createLinearGradient(w, 0, w - f, 0);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(w - f, 0, f, h);
    grad = m.createLinearGradient(0, 0, 0, f);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, 0, w, f);
    grad = m.createLinearGradient(0, h, 0, h - f);
    grad.addColorStop(0, 'rgba(0,0,0,1)'); grad.addColorStop(1, 'rgba(0,0,0,0)');
    m.fillStyle = grad; m.fillRect(0, h - f, w, f);
    g.globalCompositeOperation = 'destination-in';
    g.drawImage(mask, 0, 0);
    // 离屏 canvas 当作 Image 用：补齐 drawContain / stamp 依赖的尺寸字段
    canvas.complete = true;
    canvas.naturalWidth = w;
    canvas.naturalHeight = h;
    FEATHER_CACHE.set(key, canvas);
    return canvas;
  }
  const ATLAS_SUPPORT = {
    paper: (assetByRole('paper') || {}).src || EMPTY_SRC,
    sea: (assetByRole('seaTexture') || {}).src || EMPTY_SRC,
    // wash 不再依赖素材文件：没有对应 role 时退化为程序化生成
    wash: (assetByRole('wash') || {}).src || null
  };
  // L1 底形：按区域 shape 自动选用；regions[].base 可显式覆盖（id 同样来自清单）。
  const ATLAS_BASES = {
    land: assetObj(assetByRole('land')),
    sea: assetObj(assetByRole('sea')),
    void: assetObj(assetByRole('void'))
  };
  const ATLAS_BASE_BY_ID = Object.fromEntries(
    ASSET_LIST.filter(a => a.type === 'base').map(a => [a.id, assetObj(a)]));


  function atlasRgba(hex, alpha) {
    const s = String(hex || '#000').replace('#', '');
    const r = parseInt(s.slice(0, 2), 16), g = parseInt(s.slice(2, 4), 16), b = parseInt(s.slice(4, 6), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  }
  function atlasNum(v, d) { return typeof v === 'number' && isFinite(v) ? v : d; }
  function atlasPath(ctx, pts) {
    if (!pts || !pts.length) return false;
    ctx.beginPath();
    pts.forEach((p, i) => {
      const x = Array.isArray(p) ? p[0] : p.x;
      const y = Array.isArray(p) ? p[1] : p.y;
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    });
    ctx.closePath();
    return true;
  }
  function atlasBBox(pts) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    (pts || []).forEach(p => {
      const x = Array.isArray(p) ? p[0] : p.x;
      const y = Array.isArray(p) ? p[1] : p.y;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x);
      y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    });
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, x1, y1 };
  }
  function atlasPointInPoly(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1];
      const xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt.y) !== (yj > pt.y)) &&
          pt.x < (xj - xi) * (pt.y - yi) / ((yj - yi) || 1e-9) + xi) inside = !inside;
    }
    return inside;
  }
  function atlasSmoothPoints(pts, steps = 12) {
    if (!pts || pts.length < 3) return pts || [];
    const P = [pts[0], ...pts, pts[pts.length - 1]];
    const out = [];
    const cr = (p0, p1, p2, p3, t) => {
      const t2 = t * t, t3 = t2 * t;
      return {
        x: 0.5 * ((2 * p1.x) + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3),
        y: 0.5 * ((2 * p1.y) + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3)
      };
    };
    for (let i = 0; i < P.length - 3; i++) {
      for (let j = 0; j < steps; j++) out.push(cr(P[i], P[i + 1], P[i + 2], P[i + 3], j / steps));
    }
    out.push(P[P.length - 2]);
    return out;
  }
  function atlasChaikin(poly, iterations = 2) {
    if (!poly || poly.length < 3) return poly || [];
    let p = poly;
    for (let n = 0; n < iterations; n++) {
      const out = [];
      for (let i = 0; i < p.length; i++) {
        const a = p[i], b = p[(i + 1) % p.length];
        out.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25]);
        out.push([a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
      }
      p = out;
    }
    return p;
  }
  function atlasArrow(ctx, tip, from, color, scale) {
    const ang = Math.atan2(tip.y - from.y, tip.x - from.x);
    const s = 7 * (scale || 1);
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.2 * (scale || 1);
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(tip.x + Math.cos(ang + Math.PI * 0.78) * s, tip.y + Math.sin(ang + Math.PI * 0.78) * s);
    ctx.lineTo(tip.x, tip.y);
    ctx.lineTo(tip.x + Math.cos(ang - Math.PI * 0.78) * s, tip.y + Math.sin(ang - Math.PI * 0.78) * s);
    ctx.stroke();
    ctx.restore();
  }

  function atlasNodeScreen(n) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return {
      x: n.x * kx + mapView.x,
      y: (n.y + (n._markerDy || 0)) * ky + mapView.y
    };
  }
  function atlasWorldScreen(pt) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return { x: pt[0] * kx + mapView.x, y: pt[1] * ky + mapView.y };
  }
  function atlasMarkerSize(rank, rect) {
    const s = rect.width / 1440;
    if (rank === 1) return Math.round(Math.min(40, Math.max(28, 34 * s)));
    if (rank === 3) return Math.round(Math.min(28, Math.max(18, 21 * s)));
    return Math.round(Math.min(34, Math.max(22, 27 * s)));
  }
  function atlasMarkerSizeOnScreen(rank, rect) {
    return atlasMarkerSize(rank, rect) * mapZoomScale();
  }
  function atlasMarkerTypeOf(n) {
    if (n.marker === 'none') return 'none';
    const explicit = (ATLAS.markers || {})[n.id];
    if (explicit) return explicit;
    if (n.marker) return n.marker;
    const name = n.name || '';
    if (/禁地|秘境|遗迹|洞府|古墓|深渊|墟/.test(name)) return 'secret';
    if (/险|魔|绝|死|断魂|血|凶|禁/.test(name)) return 'danger';
    if (/宗|门|派|阁|殿|寺|观|山门|道观/.test(name)) return 'sect';
    if (/城|京|都|镇|堡|关|州|国|村|寨|集|市|街/.test(name)) return 'city';
    return 'place';
  }

  // 纸底九宫格：四角云纹按高度等比缩放，只拉伸四边与中段，角花不变形。
  function drawPaperNineSlice(ctx, img, rect) {
    const iw = img.naturalWidth, ih = img.naturalHeight;
    // 源图切块：横向 17%、纵向 26%，刚好包住角上的云纹
    const sx = iw * 0.17, sy = ih * 0.26;
    // 角块按「画布高 / 源图高」等比缩放；窄屏时角块最多各占 30% 宽
    const k = Math.min(rect.height / ih, rect.width * 0.3 / sx);
    // 接缝取整，避免切片之间出现半透明的细缝
    const dx = Math.round(sx * k), dy = Math.round(sy * k);
    const w = rect.width, h = rect.height;
    const x2 = w - dx, y2 = h - dy;
    const mw = iw - 2 * sx, mh = ih - 2 * sy;
    const cw = x2 - dx, ch = y2 - dy;
    // 四角：不变形
    ctx.drawImage(img, 0, 0, sx, sy, 0, 0, dx, dy);
    ctx.drawImage(img, iw - sx, 0, sx, sy, x2, 0, w - x2, dy);
    ctx.drawImage(img, 0, ih - sy, sx, sy, 0, y2, dx, h - y2);
    ctx.drawImage(img, iw - sx, ih - sy, sx, sy, x2, y2, w - x2, h - y2);
    // 四边：只沿边方向拉伸，边框线粗细不变
    ctx.drawImage(img, sx, 0, mw, sy, dx, 0, cw, dy);
    ctx.drawImage(img, sx, ih - sy, mw, sy, dx, y2, cw, h - y2);
    ctx.drawImage(img, 0, sy, sx, mh, 0, dy, dx, ch);
    ctx.drawImage(img, iw - sx, sy, sx, mh, x2, dy, w - x2, ch);
    // 中段
    ctx.drawImage(img, sx, sy, mw, mh, dx, dy, cw, ch);
  }

  function drawAtlasPaper(ctx, rect) {
    ctx.fillStyle = ATLAS_THEME.paper;
    ctx.fillRect(0, 0, rect.width, rect.height);
    const paper = mapAsset(ATLAS_SUPPORT.paper);
    const ready = paper.complete && paper.naturalWidth;
    if (!ready) { paper.onload = () => { if (curView === 'map') drawMap(); }; }

    if (ready) {
      // 纸底九宫格：角花与边框线不变形，只拉伸四边与中段
      drawPaperNineSlice(ctx, paper, rect);
    } else {
      // 素材未就绪时的代码框，避免白屏
      ctx.save();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.route, 0.5);
      ctx.lineWidth = 1.2;
      ctx.strokeRect(10.5, 10.5, rect.width - 21, rect.height - 21);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.route, 0.28);
      ctx.strokeRect(16.5, 16.5, rect.width - 33, rect.height - 33);
      ctx.restore();
    }
  }

  // 区域面按逻辑多边形直接绘制，不做 Chaikin 内缩平滑，避免角部被切掉。
  function drawAtlasRegionBase(ctx, reg, rect) {
    if (!reg || !reg.polygon) return;
    // 底形只属于 L1：子区域即使带了 base 字段、或 shape 恰好是 land，也不画大陆底图
    if ((reg.level || 1) !== 1) return;
    const spec = (reg.base && ATLAS_BASE_BY_ID[reg.base]) || ATLAS_BASES[reg.shape];
    if (!spec) return;
    const rawImg = mapAsset(spec.src);
    if (!rawImg.complete || !rawImg.naturalWidth) {
      rawImg.onload = () => { if (curView === 'map') drawMap(); };
      return;
    }
    const img = featheredImage(rawImg, atlasNum(reg.baseFeather, 0.16));
    map2dRegionParts(reg).forEach((part, idx) => {
      // 岛链（parts 里主岛之后的离岸小岛）只保留陆块底色与描边，不再铺底图
      if (idx > 0) return;
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) return;
      const pts = poly.map(p => atlasWorldScreen(p));
      if (pts.length < 3) return;
      const box = atlasBBox(pts);
      ctx.save();
      // 按本级轮廓裁切：底图仍完整展示，切线由海岸湿边收口不露硬边。
      atlasPath(ctx, pts);
      ctx.clip();
      // 大陆底图只当纹理：0.42 的墨色底图会把上面的分区色洗盖成灰蒙蒙一片
      ctx.globalAlpha = atlasNum(reg.baseOpacity, reg.shape === 'land' ? 0.26 : 0.5);
      drawContain(ctx, img, box.x, box.y, box.w, box.h);
      ctx.restore();
    });
  }

  // 嵌套区域配色：按深度分色系（父暖赭、子青绿、再深紫檀），同系内按区域 id 选变体。
  const ATLAS_TINT_FAMILIES = [
    ['#B27A4C', '#A8874F', '#B08958'],   // 赭石 / 秋香 / 黄栌
    ['#5F7F66', '#5E8A80', '#6E8A57'],   // 苔绿 / 青瓷 / 竹青
    ['#7A5F7C', '#5F7089', '#86625A']   // 紫檀 / 黛蓝 / 赭紫
  ];
  function atlasHash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function atlasShade(hex, f) {
    const n = parseInt(String(hex || '#000').replace('#', ''), 16);
    const c = v => Math.max(0, Math.min(255, Math.round(v * f)));
    return '#' + [c(n >> 16), c((n >> 8) & 255), c(n & 255)]
      .map(v => v.toString(16).padStart(2, '0')).join('');
  }
  function atlasRegionTint(reg) {
    // 海面下的二级海域用更深的靛青，才能在蓝色海面上分出内外
    if (reg.shape === 'sea') return '#3F6C76';
    if (reg.shape === 'void') return '#8A7185';
    const depth = reg.layer ? atlas2dAncestorChain(reg.layer).length : 2;
    const fam = ATLAS_TINT_FAMILIES[Math.min(ATLAS_TINT_FAMILIES.length - 1, Math.max(0, depth - 2))];
    return fam[atlasHash(String(reg.id || reg.layer || '')) % fam.length];
  }

  // L2 区域：低透明度色洗，边界处向内加深，让辖区有明确的边。
  function drawAtlasSubRegion(ctx, reg, rect, parentPoly) {
    if (!reg || !reg.polygon || reg.polygon.length < 3) return;
    const tint = atlasRegionTint(reg);
    const sea = reg.shape === 'sea';
    // 面积越大越淡，小州小国反而要实一点；上下级叠在一起时才看得出层次
    const bb = atlasBBox(reg.polygon.map(p => atlasWorldScreen(p)));
    const span = Math.max(60, Math.max(bb.w, bb.h));
    const a0 = (sea ? 0.12 : 0.15) + Math.min(0.12, 150 / span);
    // 一个区域可能由好几片组成（被兄弟顶开），每片都可带洞（内海被外海包住）
    const rings = [];
    (reg.parts && reg.parts.length ? reg.parts : [{ polygon: reg.polygon, holes: reg.holes || [] }])
      .forEach(part => {
        rings.push(part.polygon.map(p => atlasWorldScreen(p)));
        (part.holes || []).forEach(h => rings.push(h.map(p => atlasWorldScreen(p))));
      });
    if (!rings.length) return;
    const traceAll = () => {
      ctx.beginPath();
      rings.forEach(pp => {
        ctx.moveTo(pp[0].x, pp[0].y);
        for (let i = 1; i < pp.length; i++) ctx.lineTo(pp[i].x, pp[i].y);
        ctx.closePath();
      });
    };
    ctx.save();
    // 子区块一律裁在父级轮廓里（父级可能是凹多边形），保证父包住子。
    if (parentPoly && parentPoly.length >= 3) {
      const outer = parentPoly.map(p => atlasWorldScreen(p));
      if (outer.length >= 3) {
        ctx.beginPath();
        ctx.moveTo(outer[0].x, outer[0].y);
        for (let i = 1; i < outer.length; i++) ctx.lineTo(outer[i].x, outer[i].y);
        ctx.closePath();
        ctx.clip();
      }
    }
    ctx.lineJoin = 'round';
    // 1) 平涂
    traceAll();
    ctx.fillStyle = atlasRgba(tint, a0);
    ctx.fill('evenodd');
    // 2) 边界向内加深：裁进本区后沿轮廓描两道宽线，只留内侧一半，形成内沿晕边
    ctx.save();
    traceAll();
    ctx.clip('evenodd');
    [[rect.width * 0.009, a0 * 0.5], [rect.width * 0.0035, a0 * 0.65]].forEach(([half, la]) => {
      traceAll();
      ctx.strokeStyle = atlasRgba(tint, la);
      ctx.lineWidth = half * 2;
      ctx.stroke();
    });
    // 3) 水渍纹理：正片叠底压进纸里，避免整片纯色
    //    优先素材 wash；没有素材时用程序化 canvas 砖兜底，不再依赖 webp。
    if (!ATLAS_WASH_PATTERN) {
      const washImg = ATLAS_SUPPORT.wash ? mapAsset(ATLAS_SUPPORT.wash) : atlasWashTile();
      if (washImg.complete && washImg.naturalWidth) {
        ATLAS_WASH_PATTERN = ctx.createPattern(washImg, 'repeat');
      }
    }
    // 纹理锚在世界坐标：缩放/平移时跟着地图走，不会在纸面上「游」
    if (ATLAS_WASH_PATTERN && ATLAS_WASH_PATTERN.setTransform && typeof DOMMatrix === 'function') {
      const kx = mapView.kx || mapView.k || 1, ky = mapView.ky || kx;
      ATLAS_WASH_PATTERN.setTransform(new DOMMatrix([25 * kx / 1024, 0, 0, 25 * ky / 1024, mapView.x, mapView.y]));
    }
    if (ATLAS_WASH_PATTERN) {
      traceAll();
      ctx.globalCompositeOperation = 'multiply';
      ctx.globalAlpha = sea ? 0.18 : 0.26;
      ctx.fillStyle = ATLAS_WASH_PATTERN;
      ctx.fill('evenodd');
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
    }
    ctx.restore();
    // 4) 同色细线收形
    traceAll();
    ctx.strokeStyle = atlasRgba(tint, sea ? 0.34 : 0.42);
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.restore();
  }

  function drawAtlasLand(ctx, reg, rect) {
    map2dRegionParts(reg).forEach(part => {
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) return;
      const pts = poly.map(p => atlasWorldScreen(p));
      if (pts.length < 3) return;
      const b = atlasBBox(pts);
      ctx.save();
      atlasPath(ctx, pts);
      // 陆块要有可辨识的底色：只靠底形图时，大陆在纸上几乎和空白纸一样
      const g = ctx.createLinearGradient(0, b.y, 0, b.y + b.h);
      g.addColorStop(0, 'rgba(214,193,157,0.12)');
      g.addColorStop(0.55, 'rgba(208,186,148,0.17)');
      g.addColorStop(1, 'rgba(196,172,132,0.21)');
      ctx.fillStyle = g;
      ctx.fill();
      // 低频水彩斑驳，避免整块死板
      ctx.save();
      atlasPath(ctx, pts);
      ctx.clip();
      [
        [0.30, 0.30, 0.40, 0.26, 0.035],
        [0.62, 0.52, 0.30, 0.20, 0.028],
        [0.44, 0.76, 0.36, 0.16, 0.024]
      ].forEach(([fx, fy, fw, fh, a], i) => {
        ctx.beginPath();
        ctx.ellipse(b.x + b.w * fx, b.y + b.h * fy, b.w * fw, b.h * fh, 0.2, 0, Math.PI * 2);
        ctx.fillStyle = i % 2 ? `rgba(246,241,228,${a})` : `rgba(150,120,80,${a})`;
        ctx.fill();
      });
      ctx.restore();
      // 海岸湿边：宽描边 + 阴影把边界化开，再压一条很淡的墨线收形
      ctx.save();
      atlasPath(ctx, pts);
      ctx.strokeStyle = 'rgba(150,124,86,0.16)';
      ctx.lineWidth = Math.max(8, rect.width * 0.007);
      ctx.shadowColor = 'rgba(120,96,64,0.22)';
      ctx.shadowBlur = Math.max(10, rect.width * 0.009);
      ctx.stroke();
      ctx.restore();
      ctx.save();
      atlasPath(ctx, pts);
      ctx.strokeStyle = 'rgba(96,78,54,0.15)';
      ctx.lineWidth = 1.1;
      ctx.stroke();
      ctx.restore();
      ctx.restore();
    });
  }

  function drawAtlasWaterPoly(ctx, pts, rect, opt) {
    if (!pts || pts.length < 3) return;
    const screen = pts.map(p => atlasWorldScreen(p));
    const b = atlasBBox(screen);
    ctx.save();
    atlasPath(ctx, screen);
    const g = ctx.createLinearGradient(0, b.y, 0, b.y + b.h);
    g.addColorStop(0, atlasRgba(ATLAS_THEME.water, opt.top));
    g.addColorStop(0.62, atlasRgba(ATLAS_THEME.water, opt.mid));
    g.addColorStop(1, atlasRgba('#4F7179', opt.bottom));
    ctx.fillStyle = g;
    ctx.fill();

    // 低频水彩斑驳：代码生成的湿边/水痕，不依赖固定纹理
    ctx.save();
    atlasPath(ctx, screen);
    ctx.clip();
    [
      [0.22, 0.24, 0.42, 0.22, 0.05],
      [0.55, 0.16, 0.46, 0.18, 0.04],
      [0.34, 0.58, 0.34, 0.14, 0.04],
      [0.68, 0.52, 0.30, 0.16, 0.035],
      [0.15, 0.72, 0.38, 0.12, 0.03]
    ].forEach(([fx, fy, fw, fh, a], i) => {
      ctx.beginPath();
      ctx.ellipse(b.x + b.w * fx, b.y + b.h * fy, b.w * fw, b.h * fh, 0.25, 0, Math.PI * 2);
      ctx.fillStyle = i % 2 ? `rgba(246,248,242,${a})` : `rgba(58,84,91,${a})`;
      ctx.fill();
    });
    ctx.restore();

    // 可选海面纹理：默认关闭，避免固定纹理的矩形边缘
    if (opt.texture) {
      const tex = mapAsset(ATLAS_SUPPORT.sea);
      if (tex.complete && tex.naturalWidth) {
        ctx.save();
        ctx.globalAlpha = 0.18;
        ctx.clip();
        drawBoxCover(ctx, tex, b);
        ctx.restore();
      } else if (!tex.complete) tex.onload = () => { if (curView === 'map') drawMap(); };
    }

    // 波纹：clip 内横线，越靠下越淡
    ctx.save();
    atlasPath(ctx, screen);
    ctx.clip();
    const gap = Math.max(34, rect.height * 0.064);
    for (let y = b.y + gap * 1.5; y < b.y + b.h; y += gap) {
      ctx.beginPath();
      for (let x = b.x - 8; x <= b.x + b.w + 8; x += 7) {
        const yy = y + Math.sin((x - b.x) * 0.045 + y * 0.012) * 2.3;
        if (x === b.x - 8) ctx.moveTo(x, yy); else ctx.lineTo(x, yy);
      }
      ctx.strokeStyle = `rgba(244,246,241,${0.085 + Math.min(0.045, (y - b.y) / Math.max(b.h, 1) * 0.045)})`;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
    ctx.restore();

    // 海岸：先一圈模糊湿边，再压一条细墨线
    ctx.save();
    atlasPath(ctx, screen);
    ctx.strokeStyle = atlasRgba('#5B7A80', 0.20);
    ctx.lineWidth = 10;
    ctx.shadowColor = atlasRgba('#5B7A80', 0.34);
    ctx.shadowBlur = 16;
    ctx.stroke();
    ctx.restore();
    ctx.save();
    atlasPath(ctx, screen);
    ctx.strokeStyle = atlasRgba('#456469', opt.coast);
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.restore();
    ctx.restore();
  }

  function drawAtlasSea(ctx, reg, rect) {
    map2dRegionParts(reg).forEach(part => {
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) return;
      drawAtlasWaterPoly(ctx, poly, rect, {
        top: 0.12, mid: 0.27, bottom: 0.36,
        coast: 0.48,
        texture: ATLAS.seaTexture === true
      });
    });
  }
  function drawAtlasVoid(ctx, reg, rect) {
    map2dRegionParts(reg).forEach(part => {
      const poly = part && part.polygon;
      if (!Array.isArray(poly) || poly.length < 3) return;
      const pts = poly.map(p => atlasWorldScreen(p));
      ctx.save();
      atlasPath(ctx, pts);
      ctx.fillStyle = 'rgba(243,236,221,0.62)';
      ctx.shadowColor = 'rgba(90,70,40,0.20)';
      ctx.shadowBlur = 18;
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = 'rgba(201,185,143,0.80)';
      ctx.lineWidth = 1.3;
      ctx.setLineDash([7, 5]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = 'rgba(59,51,42,0.20)';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    });
  }

  // 势力面：半透明色块 + 虚线边界 + 层名标签。画在底图/地形之后、建筑与路线之前。
  function drawAtlasPolitical(ctx, rect) {
    const list = (mapModel && mapModel.political) || [];
    if (!mapPoliticalOn || !list.length) return;
    list.forEach(t => {
      const pts = atlasChaikin(t.polygon, 2).map(p => atlasWorldScreen(p));
      if (pts.length < 3) return;
      ctx.save();
      ctx.beginPath();
      pts.forEach((p, i) => { if (i) ctx.lineTo(p.x, p.y); else ctx.moveTo(p.x, p.y); });
      ctx.closePath();
      ctx.globalAlpha = t.opacity;
      ctx.fillStyle = t.color;
      ctx.fill();
      ctx.globalAlpha = 0.55;
      ctx.strokeStyle = t.color;
      ctx.lineWidth = 1.1;
      ctx.setLineDash([5, 4]);
      ctx.stroke();
      ctx.restore();
      if (t.name && t.label_at) {
        const p = atlasWorldScreen(t.label_at);
        const fs = Math.max(11, Math.min(14, rect.width / 90));
        ctx.save();
        ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        const w = ctx.measureText(t.name).width;
        ctx.fillStyle = 'rgba(243,236,221,0.76)';
        ctx.fillRect(p.x - w / 2 - 4, p.y - fs * 0.82, w + 8, fs * 1.64);
        ctx.fillStyle = atlasShade(t.color, 0.55);
        ctx.globalAlpha = 0.9;
        ctx.fillText(t.name, p.x, p.y);
        ctx.restore();
      }
    });
  }

  function drawAtlasRidgeFallback(ctx, ridge) {
    const pts = smoothWorldPoints(ridge.points).map(p => atlasWorldScreen(p));
    if (pts.length < 2) return;
    const z = mapZoomScale();
    ctx.save();
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.22);
    ctx.lineWidth = 7 * z;
    ctx.lineJoin = 'round';
    drawPolyline(ctx, pts);
    ctx.stroke();
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.55);
    ctx.lineWidth = Math.max(1.2, (ridge.width || 1.8) * 0.9) * z;
    drawPolyline(ctx, pts);
    ctx.stroke();
    ctx.restore();
  }
  function smoothWorldPoints(points) {
    const raw = (points || []).map(p => ({ x: p[0], y: p[1] }));
    return atlasSmoothPoints(raw, 10);
  }
  function drawAtlasStamp(ctx, spec, rect, nodesById) {
    const asset = ATLAS_STAMP_BY_ID[spec.asset];
    if (!asset) return false;
    const rawImg = mapAsset(asset.src);
    if (!rawImg.complete || !rawImg.naturalWidth) {
      rawImg.onload = () => { if (curView === 'map') drawMap(); };
      return false;
    }
    // 建筑/岛屿走正片叠底，白底已是中性色，羽化只需削掉贴图硬边；削多了会糊成灰团
    const typeFeather = { architecture: 0.06, stamp: 0.06 };
    const img = featheredImage(rawImg, atlasNum(spec.feather, typeFeather[asset.type] || 0.08));
    let cx = atlasNum(spec.x, 50), cy = atlasNum(spec.y, 50);
    let node = null;
    if (spec.attach) {
      if (!nodesById || !nodesById.has(spec.attach)) return false;
      node = nodesById.get(spec.attach);
      if (node.layer && map2dLayer !== 'all' && node.layer !== map2dLayer) return false;
      cx = node.x;
      cy = node.y + atlasNum(spec.offsetY, 0);
    } else if (spec.layer && map2dLayer !== 'all' && spec.layer !== map2dLayer) {
      return false;
    }
    // 挂在节点上的建筑/岛屿整体放大一档；默认宽度与碰撞框（50-map-model）共用同一个常量。
    const wWorld = atlasNum(spec.w, atlasStampDefaultW(asset))
      * (spec.attach ? ATLAS_STAMP_SCALE : 1);
    const p = atlasWorldScreen([cx, cy]);
    const x = p.x;
    const y = p.y;
    // w 是世界 x 单位（相对 100 宽基准），屏幕像素 = 世界宽 × 当前横向缩放（含缩放倍数）
    const w = wWorld * (mapView.kx || mapView.k || 1);
    const h = w * img.naturalHeight / img.naturalWidth;
    const pivot = spec.anchor === 'center' ? [0.5, 0.5] : (asset.pivot || [0.5, 0.875]);
    ctx.save();
    ctx.translate(x, y);
    if (spec.rotation) ctx.rotate(spec.rotation * Math.PI / 180);
    if (spec.flip) ctx.scale(-1, 1);
    ctx.globalAlpha = atlasNum(spec.opacity, spec.attach ? 0.95 : 0.86);
    // 正片叠底：白底让出纸色，只留墨线与设色；山形底件压在海面上也叠底，避免盖成实色。
    if (asset.type === 'architecture' || asset.type === 'stamp' || (asset.type === 'terrain' && spec.attach)) {
      ctx.globalCompositeOperation = 'multiply';
    }
    ctx.drawImage(img, -w * pivot[0], -h * pivot[1], w, h);
    ctx.restore();
    const box = { x: x - w * pivot[0] - 2, y: y - h * pivot[1] - 2, w: w + 4, h: h + 4 };
    if (node) {
      node._hasStamp = true;
      node._stampBox = box;
    }
    return { box, architecture: asset.type === 'architecture' };
  }
  function drawAtlasStamps(ctx, rect) {
    const list = Array.isArray(ATLAS.stamps) ? ATLAS.stamps.slice() : [];
    const nodes = mapModel.nodes || [];
    const nodesById = new Map(nodes.map(n => [n.id, n]));
    nodes.forEach(n => { n._hasStamp = false; n._stampBox = null; n._markerDy = 0; });
    list.sort((a, b) => atlasNum(a.order, 0) - atlasNum(b.order, 0));
    let drawn = 0;
    const boxes = [];
    const explicit = new Set();
    list.forEach(s => {
      if (s.attach) explicit.add(s.attach);
      const out = drawAtlasStamp(ctx, s, rect, nodesById);
      if (!out) return;
      drawn++;
      if (out.architecture && out.box) boxes.push({ id: s.attach || null, box: out.box });
    });
    // 自动兜底配图：all 保持原样；其余策略只画模型选定的高层地标（atlasStampPlan），细节交给局部图。
    const legacyMain = atlasMainIsLegacy();
    const regionIds = new Set((mapModel.regions || []).map(r => r.layer).filter(Boolean));
    nodes.forEach(n => {
      if (!n.id || explicit.has(n.id) || regionIds.has(n.id) || n.mainHidden) return;
      if (legacyMain ? !atlasAutoStamp(n) : n.mainStamp !== 'auto') return;
      const pick = atlasAutoStamp(n);
      if (!pick) return;
      const rankScale = n.rank === 1 ? 1.1 : (n.rank === 3 ? 0.85 : 1);
      // L4 是院落内部建筑，再小一档，才不会盖住它所属的 L3 城
      const levelScale = placeLevel(n.ref) === 4 ? 0.62 : 1;
      // 同一底件反复出现会看出「复制粘贴」：按节点 id 做确定性的翻转与 ±3° 微旋转
      const hv = atlasHash(n.id);
      const out = drawAtlasStamp(ctx, {
        asset: pick.asset, attach: n.id, w: pick.w * rankScale * levelScale,
        flip: hv % 2 === 1, rotation: (hv % 7) - 3
      }, rect, nodesById);
      if (!out) return;
      drawn++;
      if (out.architecture && out.box) boxes.push({ id: n.id, box: out.box });
    });
    return { drawn, boxes };
  }

  function drawAtlasTerrain(ctx, rect) {
    const terrain = mapModel.terrain || {};
    const nodesById = new Map((mapModel.nodes || []).map(n => [n.id, n]));
    const visibleRegions = new Set((mapModel.regions || []).map(r => r.id));
    const featureVisible = f => !f.region || visibleRegions.has(f.region);

    // 山脊：默认直接使用手绘底件 ridge；无图时退回代码墨线
    (terrain.ridges || []).filter(featureVisible).forEach((ridge, i) => {
      const pts = ridge.points || [];
      if (ATLAS.terrainStamps !== false && pts.length >= 2) {
        const b = atlasBBox(pts);
        const ridgeId = (i % 2 && ATLAS_STAMP_BY_ID.terrain_ridge_02) ? 'terrain_ridge_02' : 'terrain_ridge_01';
        const w = Math.max(8, Math.min(24, b.w * 1.35 + 5));
        drawAtlasStamp(ctx, {
          asset: ridgeId, x: b.x + b.w / 2, y: Math.min(96, b.y + b.h + 1.5),
          w, opacity: 0.62
        }, rect, nodesById);
      } else {
        drawAtlasRidgeFallback(ctx, ridge);
      }
    });

    // 河流：双线水脉，不用固定底件
    (terrain.rivers || []).filter(featureVisible).forEach(r => {
      const pts = smoothWorldPoints(r.points).map(p => atlasWorldScreen(p));
      if (pts.length < 2) return;
      const z = mapZoomScale();
      const w = Math.max(1.2, (r.width || 1) * rect.width / 100 * 0.55) * z;
      ctx.save();
      ctx.lineCap = 'round';
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.water, 0.22);
      ctx.lineWidth = w * 3.2;
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.water, 0.62);
      ctx.lineWidth = w;
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.strokeStyle = 'rgba(245,247,242,0.45)';
      ctx.lineWidth = Math.max(0.7, w * 0.35);
      drawPolyline(ctx, pts); ctx.stroke();
      ctx.restore();
    });

    (terrain.lakes || []).filter(featureVisible).forEach(lake => {
      drawAtlasWaterPoly(ctx, atlasChaikin(lake.polygon, 2), rect, {
        top: 0.18, mid: 0.34, bottom: 0.38, coast: 0.32, texture: false
      });
    });

  }



/* Novel Atlas viewer · 地图路线、标记、文字与装饰
   职责：路线 / 图标 / 地名 / 题签 / 印章 / 免责声明 */
  function drawAtlasRoutes(ctx, rect) {
    const nodesById = new Map((mapModel.nodes || []).map(n => [n.id, n]));
    const seaPolys = (mapModel.regions || []).filter(r => r.shape === 'sea' && r.polygon).map(r => r.polygon);
    const labels = [];
    // 嵌套 L3 不上主图；以它为端点的路线落到最近可见祖先，不整条消失；被层筛选隐藏的端点不吸附。
    const endpoint = id => {
      const node = nodesById.get(id);
      if (!node || !node.mainHidden || atlasMainIsLegacy()) return node || null;
      const seen = new Set([id]);
      let cur = placeById.get(id);
      while (cur && cur.parent && !seen.has(cur.parent)) {
        seen.add(cur.parent);
        cur = placeById.get(cur.parent);
        const up = cur && nodesById.get(cur.id);
        if (up && !up.mainHidden) return up;
      }
      return null;
    };
    (mapModel.routes || []).forEach(route => {
      const a = endpoint(route.s), b = endpoint(route.t);
      if (!a || !b || a === b) return;
      const world = [{ x: a.x, y: a.y }]
        .concat((route.curve || []).map(p => ({ x: p[0], y: p[1] })))
        .concat([{ x: b.x, y: b.y }]);
      const pts = atlasSmoothPoints(world, 14).map(p => atlasWorldScreen([p.x, p.y]));
      if (pts.length < 2) return;
      const sea = route.tone === 'sea' || seaPolys.some(poly =>
        atlasPointInPoly({ x: a.x, y: a.y }, poly) ||
        atlasPointInPoly({ x: b.x, y: b.y }, poly));
      const isRiver = route.kind === 'river';
      const solid = route.kind === 'road' || isRiver;
      const color = isRiver ? ATLAS_THEME.water : (sea ? '#6F8B93' : ATLAS_THEME.route);
      const alpha = sea ? 0.82 : 0.88;
      const z = mapZoomScale();
      ctx.save();
      ctx.lineCap = 'round';
      ctx.strokeStyle = atlasRgba(color, alpha);
      ctx.lineWidth = (isRiver ? 1.5 : (sea ? 2.1 : 1.9)) * z;
      ctx.setLineDash(solid ? [] : [7 * z, 5 * z]);
      drawPolyline(ctx, pts);
      ctx.stroke();
      ctx.setLineDash([]);
      // 端点：小墨点，避免“无头线段”
      if (!isRiver) {
        [pts[0], pts[pts.length - 1]].forEach(p => {
          ctx.beginPath(); ctx.arc(p.x, p.y, 2.4 * z, 0, Math.PI * 2);
          ctx.fillStyle = atlasRgba(color, 0.58); ctx.fill();
          ctx.strokeStyle = atlasRgba(ATLAS_THEME.paper, 0.7); ctx.lineWidth = 0.8 * z; ctx.stroke();
        });
      }
      if (!solid) {
        const tip = pts[pts.length - 1], from = pts[Math.max(0, pts.length - 8)];
        atlasArrow(ctx, tip, from, atlasRgba(color, 0.92), z);
      }
      ctx.restore();
      if (route.label) {
        const idx = Math.max(0, Math.floor(pts.length * 0.56));
        const p = pts[idx];
        const labelFont = 12 * mapLabelScale();
        ctx.save();
        ctx.font = `${labelFont}px -apple-system,"PingFang SC",sans-serif`;
        const tw = ctx.measureText(route.label).width;
        ctx.restore();
        labels.push({
          kind: 'route', text: route.label, x: p.x, y: p.y - labelFont * 0.8,
          w: tw + 8, h: labelFont * 1.45, priority: 3, color: sea ? '#627E86' : '#7A3B2E', font: labelFont
        });
      }
    });
    return labels;
  }

  function drawAtlasMarker(ctx, type, cx, cy, size, highlighted) {
    if (type === 'none') return;
    const u = size / 100;
    if (!u) return;
    const px = v => v / u;
    ctx.save();
    // 图标局部坐标是 0–100，缩放后必须先平移到左上角，否则整个图标会向右下偏 size/2。
    ctx.translate(cx - size / 2, cy - size / 2);
    ctx.scale(u, u);
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    if (highlighted) {
      ctx.beginPath(); ctx.arc(50, 50, 48, 0, Math.PI * 2);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.75); ctx.lineWidth = px(2.2); ctx.stroke();
    }
    ctx.beginPath(); ctx.arc(50, 50, 44, 0, Math.PI * 2);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.34); ctx.lineWidth = px(0.9); ctx.stroke();
    ctx.beginPath(); ctx.arc(50, 50, 40, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(232,220,197,0.20)'; ctx.fill();

    if (type === 'city') {
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.86); ctx.lineWidth = px(1.1);
      ctx.beginPath();
      ctx.moveTo(27, 64); ctx.lineTo(27, 50); ctx.lineTo(32, 50); ctx.lineTo(32, 46);
      ctx.lineTo(38, 46); ctx.lineTo(38, 50); ctx.lineTo(44, 50); ctx.lineTo(44, 46);
      ctx.lineTo(50, 46); ctx.lineTo(50, 50); ctx.lineTo(56, 50); ctx.lineTo(56, 46);
      ctx.lineTo(62, 46); ctx.lineTo(62, 50); ctx.lineTo(68, 50); ctx.lineTo(68, 64);
      ctx.closePath(); ctx.stroke();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.50); ctx.lineWidth = px(0.8);
      ctx.beginPath(); ctx.moveTo(27, 57); ctx.lineTo(68, 57); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(46, 64); ctx.lineTo(46, 58); ctx.lineTo(48, 55.5);
      ctx.lineTo(50, 54.5); ctx.lineTo(52.5, 55.5); ctx.lineTo(54, 58); ctx.lineTo(54, 64);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.84); ctx.lineWidth = px(1); ctx.stroke();
      ctx.beginPath(); ctx.arc(50, 60, 2.2, Math.PI, Math.PI * 2);
      ctx.fillStyle = atlasRgba(ATLAS_THEME.accent, 0.55); ctx.fill();
    } else if (type === 'sect') {
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.84); ctx.lineWidth = px(1.2);
      ctx.beginPath();
      ctx.moveTo(29, 49); ctx.quadraticCurveTo(50, 36, 71, 49); ctx.stroke();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.68); ctx.lineWidth = px(1);
      ctx.beginPath(); ctx.moveTo(27, 51); ctx.quadraticCurveTo(50, 40, 73, 51); ctx.stroke();
      ctx.lineWidth = px(1.1);
      ctx.beginPath();
      ctx.moveTo(40, 51); ctx.lineTo(40, 67); ctx.moveTo(60, 51); ctx.lineTo(60, 67);
      ctx.moveTo(36, 67); ctx.lineTo(64, 67); ctx.stroke();
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.accent, 0.68);
      ctx.beginPath();
      ctx.moveTo(46, 67); ctx.lineTo(46, 59); ctx.lineTo(48, 56);
      ctx.lineTo(50, 55); ctx.lineTo(52, 56); ctx.lineTo(54, 59); ctx.lineTo(54, 67);
      ctx.stroke();
    } else if (type === 'secret') {
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.72); ctx.lineWidth = px(1.25);
      ctx.beginPath();
      for (let a = 0; a <= Math.PI * 5; a += 0.22) {
        const r = 4.5 + a * 1.45;
        const x = 50 + Math.cos(a) * r, y = 50 + Math.sin(a) * r;
        if (a === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.beginPath(); ctx.arc(50, 50, 2.1, 0, Math.PI * 2);
      ctx.fillStyle = atlasRgba(ATLAS_THEME.seal, 0.78); ctx.fill();
      ctx.beginPath(); ctx.arc(66, 34, 1.7, 0, Math.PI * 2);
      ctx.fillStyle = atlasRgba(ATLAS_THEME.accent, 0.55); ctx.fill();
    } else if (type === 'danger') {
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.86); ctx.lineWidth = px(1.3);
      ctx.beginPath(); ctx.moveTo(50, 26); ctx.lineTo(74, 68); ctx.lineTo(26, 68); ctx.closePath(); ctx.stroke();
      ctx.lineWidth = px(1.2);
      ctx.beginPath(); ctx.moveTo(50, 43); ctx.lineTo(50, 56); ctx.stroke();
      ctx.beginPath(); ctx.arc(50, 61, 1.8, 0, Math.PI * 2);
      ctx.fillStyle = atlasRgba(ATLAS_THEME.seal, 0.86); ctx.fill();
    } else {
      ctx.beginPath(); ctx.arc(50, 50, 11, 0, Math.PI * 2);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.52); ctx.lineWidth = px(1); ctx.stroke();
      ctx.beginPath(); ctx.arc(50, 50, 3.2, 0, Math.PI * 2);
      ctx.fillStyle = atlasRgba(ATLAS_THEME.ink, 0.62); ctx.fill();
    }
    ctx.restore();
  }

  /* ---------- 主图几何符号 / 可下钻角标（双尺度） ----------
     形状表达类型：方=城/镇/村，三角=宗门/殿/观，菱=秘境/洞府/遗迹，圆=岛/礁，点=普通地点；
     大小只看 rank，颜色只表达分支或势力。 */
  const ATLAS_GLYPH_COLOR = { continent: '#4A4234', ocean: '#35606B', realm: '#7A5F7C' };
  function atlasGlyphOf(n) {
    const type = atlasMarkerTypeOf(n);
    if (type === 'none') return 'none';
    // 显式指定的标记类型优先；没指定时岛礁按名字认
    const explicit = (ATLAS.markers || {})[n.id] || n.marker;
    if (!explicit && /岛|屿|礁/.test(String(n.name || ''))) return 'circle';
    if (type === 'danger') return 'danger';
    if (type === 'city') return 'square';
    if (type === 'sect') return 'triangle';
    if (type === 'secret') return 'diamond';
    return 'dot';
  }
  function atlasGlyphColor(n) {
    // 势力面开着、且该地点被某个势力面点名时用势力色，否则用所属分支的颜色
    if (mapPoliticalOn && mapModel) {
      const t = (mapModel.political || []).find(p => (p.places || []).includes(n.id));
      if (t) return t.color;
    }
    return ATLAS_GLYPH_COLOR[(n.ref && n.ref.branch) || 'continent'] || ATLAS_GLYPH_COLOR.continent;
  }
  function atlasGlyphSize(rank, rect) {
    const s = rect.width / 1440;
    if (rank === 1) return Math.max(15, Math.min(20, 20 * s));
    if (rank === 3) return Math.max(9, Math.min(12, 12 * s));
    return Math.max(11, Math.min(15, 15 * s));
  }
  function drawAtlasGlyph(ctx, glyph, cx, cy, size, color, highlighted) {
    if (glyph === 'none' || !size) return;
    const h = size / 2;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    ctx.lineWidth = Math.max(1.1, size * 0.1);
    ctx.strokeStyle = color;
    ctx.fillStyle = 'rgba(243,236,221,0.92)';
    const poly = pts => {
      ctx.beginPath();
      pts.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
      ctx.closePath();
    };
    if (glyph === 'circle') {
      ctx.beginPath(); ctx.arc(0, 0, h * 0.72, 0, Math.PI * 2);
      ctx.fill(); ctx.stroke();
    } else if (glyph === 'square') {
      poly([[-h * 0.62, -h * 0.62], [h * 0.62, -h * 0.62], [h * 0.62, h * 0.62], [-h * 0.62, h * 0.62]]);
      ctx.fill(); ctx.stroke();
    } else if (glyph === 'triangle' || glyph === 'danger') {
      poly([[0, -h * 0.78], [h * 0.74, h * 0.56], [-h * 0.74, h * 0.56]]);
      ctx.fill(); ctx.stroke();
      if (glyph === 'danger') {
        // 险地：三角里加一道竖线和一点，保留警示语义
        ctx.beginPath(); ctx.moveTo(0, -h * 0.28); ctx.lineTo(0, h * 0.16); ctx.stroke();
        ctx.beginPath(); ctx.arc(0, h * 0.36, Math.max(0.8, ctx.lineWidth * 0.45), 0, Math.PI * 2);
        ctx.fillStyle = color; ctx.fill();
      }
    } else if (glyph === 'diamond') {
      poly([[0, -h * 0.82], [h * 0.62, 0], [0, h * 0.82], [-h * 0.62, 0]]);
      ctx.fill(); ctx.stroke();
    } else {
      ctx.beginPath(); ctx.arc(0, 0, Math.max(2, size * 0.17), 0, Math.PI * 2);
      ctx.fillStyle = color; ctx.fill();
    }
    if (highlighted) {
      ctx.beginPath(); ctx.arc(0, 0, h * 0.96, 0, Math.PI * 2);
      ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.8); ctx.lineWidth = 1.6; ctx.stroke();
    }
    ctx.restore();
  }
  // 已配素材的节点被指到时，沿素材外框亮一圈，代替原来盖在楼上的圆点图标
  function drawAtlasStampHalo(ctx, box, color) {
    ctx.save();
    const r = Math.min(10, box.w * 0.14);
    if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(box.x - 2, box.y - 2, box.w + 4, box.h + 4, r); }
    else ctx.strokeRect(box.x - 2, box.y - 2, box.w + 4, box.h + 4);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.78);
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();
  }
  // 可下钻角标：L3 根有下辖时挂一个小圆标写数量，提示这里点开还有局部图，不要完全无痕
  function drawAtlasKidsBadge(ctx, x, y, count) {
    const z = mapZoomScale();
    const text = String(count);
    const fs = Math.max(8, 10 * z);
    const r = Math.max(7, (text.length > 1 ? 9.5 : 8) * z);
    ctx.save();
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = ATLAS_THEME.seal;
    ctx.globalAlpha = 0.92;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.strokeStyle = 'rgba(243,236,221,0.9)';
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = '#F5EBD7';
    ctx.font = `600 ${fs}px -apple-system,"PingFang SC",sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, x, y + 0.5);
    ctx.restore();
  }

  function drawAtlasRegionLabel(ctx, box, text, fontPx, opt) {
    const style = opt || {};
    ctx.save();
    ctx.font = `${style.weight || 600} ${fontPx}px "Songti SC","SimSun",serif`;
    // 用实测宽度把区域名的几何中心放在区域底边中点，不依赖浏览器 textAlign 的字形余量。
    const textW = ctx.measureText(text).width;
    const textX = box.x + box.w / 2 - textW / 2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    const y = box.y + box.h / 2;
    ctx.lineWidth = Math.max(3, fontPx * 0.12);
    ctx.strokeStyle = style.halo || 'rgba(243,236,221,0.88)';
    if (style.tracking) {
      // 疏排：逐字绘制，字距 = tracking × 字号。一级地区名当「背景大字」，淡墨不压内容。
      const chars = Array.from(text);
      const gap = fontPx * style.tracking;
      const widths = chars.map(ch => ctx.measureText(ch).width);
      const total = widths.reduce((s, w) => s + w, 0) + gap * (chars.length - 1);
      let x = box.x + box.w / 2 - total / 2;
      ctx.globalAlpha = style.alpha == null ? 1 : style.alpha;
      ctx.fillStyle = style.color || ATLAS_THEME.ink;
      chars.forEach((ch, i) => {
        ctx.strokeText(ch, x, y);
        ctx.fillText(ch, x, y);
        x += widths[i] + gap;
      });
      ctx.restore();
      return;
    }
    ctx.strokeText(text, textX, y);
    ctx.fillStyle = style.color || ATLAS_THEME.ink;
    ctx.fillText(text, textX, y);
    ctx.restore();
  }

  function drawAtlasNodeLabel(ctx, cand) {
    ctx.save();
    // 图标底缘 → 文字顶缘的短引线：文字始终在图标正下方，不会看成旁边点的标签
    if (cand.anchorY != null) {
      const below = cand.y > cand.anchorY;
      ctx.beginPath();
      ctx.moveTo(cand.x, cand.anchorY + (below ? 1 : -1));
      ctx.lineTo(cand.x, cand.y + (below ? -cand.h / 2 - 1 : cand.h / 2 + 1));
      ctx.strokeStyle = 'rgba(43,42,38,0.26)';
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.font = `${cand.rank === 1 ? '600 ' : ''}${cand.font}px -apple-system,"PingFang SC",sans-serif`;
    // 用实测文字宽度反推左边界；文字盒中心 = 图标中心，引线落在同一中轴线上。
    const textW = ctx.measureText(cand.text).width;
    const textX = cand.x - textW / 2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.lineWidth = Math.max(3.2, cand.font * 0.22);
    ctx.strokeStyle = 'rgba(243,236,221,0.94)';
    ctx.strokeText(cand.text, textX, cand.y);
    ctx.fillStyle = cand.color || '#2B2A26';
    ctx.fillText(cand.text, textX, cand.y);
    ctx.restore();
  }

  function drawAtlasCompass(ctx, cx, cy, size, opacity) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(size / 100, size / 100);
    ctx.globalAlpha = opacity;
    ctx.strokeStyle = ATLAS_THEME.ink;
    ctx.fillStyle = ATLAS_THEME.ink;
    [[46, 0.36, 1.8], [40, 0.46, 1.2], [31, 0.34, 1]].forEach(([r, a, w]) => {
      ctx.beginPath(); ctx.arc(50, 50, r, 0, Math.PI * 2);
      ctx.globalAlpha = opacity * a; ctx.lineWidth = w; ctx.stroke();
    });
    ctx.globalAlpha = opacity;
    for (let i = 0; i < 24; i++) {
      const a = i * Math.PI / 12;
      const r1 = 18.5, r2 = 11;
      ctx.beginPath();
      ctx.moveTo(50 + Math.cos(a) * r1, 50 + Math.sin(a) * r1);
      ctx.lineTo(50 + Math.cos(a) * r2, 50 + Math.sin(a) * r2);
      ctx.globalAlpha = opacity * (i % 6 === 0 ? 0.55 : 0.32);
      ctx.lineWidth = 0.9;
      ctx.stroke();
    }
    ctx.globalAlpha = opacity;
    ctx.beginPath();
    ctx.moveTo(50, 50); ctx.lineTo(46.3, 26); ctx.lineTo(50, 18); ctx.lineTo(53.7, 26); ctx.closePath();
    ctx.fillStyle = atlasRgba(ATLAS_THEME.seal, 0.62); ctx.fill();
    ctx.beginPath();
    ctx.moveTo(50, 50); ctx.lineTo(46.3, 74); ctx.lineTo(50, 82); ctx.lineTo(53.7, 74); ctx.closePath();
    ctx.fillStyle = atlasRgba(ATLAS_THEME.ink, 0.48); ctx.fill();
    ctx.beginPath(); ctx.arc(50, 50, 2.6, 0, Math.PI * 2);
    ctx.fillStyle = atlasRgba(ATLAS_THEME.ink, 0.75); ctx.fill();
    ctx.restore();
  }

  function atlasTitleSpec() {
    const def = atlasDefaultTitle();
    const base = Object.assign({ x: 4.2, y: 8.8, size: 3.1, direction: 'vertical' }, ATLAS.title || {});
    const byLayer = (map2dLayer !== 'all' && ATLAS.titleByLayer) ? ATLAS.titleByLayer[map2dLayer] : null;
    const spec = Object.assign({}, base, byLayer || {});
    if (!spec.text) spec.text = def.text;
    return spec;
  }

  function atlasTitleBox(ctx, rect) {
    const spec = atlasTitleSpec();
    const fs = Math.max(11, Math.min((atlasNum(spec.size, 3.1) / 100) * rect.width, rect.height * 0.053));
    const text = spec.text || '山河舆图';
    const chars = Array.from(text);
    const vertical = spec.direction !== 'horizontal';
    const lineH = fs * 1.04;
    let w = fs * 1.65, h = chars.length * lineH + fs * 0.85;
    if (!vertical) {
      ctx.save();
      ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
      w = ctx.measureText(text).width + fs * 1.7;
      h = fs * 1.65;
      ctx.restore();
    }
    let x = (atlasNum(spec.x, 4.2) / 100) * rect.width;
    let y = (atlasNum(spec.y, 8.8) / 100) * rect.height;
    // 左上角云纹的安全区：题签不压在纸底装饰上
    const cornerW = rect.width * 0.105, cornerH = rect.height * 0.18;
    if (x < cornerW && y < cornerH) y = cornerH + 4;
    return { x, y, w, h };
  }

  function drawAtlasCartouche(ctx, rect, spec) {
    const fs = Math.max(11, Math.min((atlasNum(spec.size, 3.1) / 100) * rect.width, rect.height * 0.053));
    const text = spec.text || '山河舆图';
    const chars = Array.from(text);
    const vertical = spec.direction !== 'horizontal';
    const lineH = fs * 1.04;
    let w = fs * 1.65, h = chars.length * lineH + fs * 0.85;
    if (!vertical) {
      ctx.save();
      ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
      w = ctx.measureText(text).width + fs * 1.7;
      h = fs * 1.65;
      ctx.restore();
    }
    const x = (atlasNum(spec.x, 4.2) / 100) * rect.width;
    const y = (atlasNum(spec.y, 9) / 100) * rect.height;
    ctx.save();
    ctx.fillStyle = 'rgba(244,237,223,0.72)';
    ctx.shadowColor = 'rgba(90,70,40,0.12)';
    ctx.shadowBlur = 12;
    ctx.fillRect(x, y, w, h);
    ctx.shadowBlur = 0;
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.60);
    ctx.lineWidth = 1.6;
    ctx.strokeRect(x + 0.8, y + 0.8, w - 1.6, h - 1.6);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.34);
    ctx.lineWidth = 1;
    ctx.strokeRect(x + 4.5, y + 4.5, w - 9, h - 9);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.accent, 0.55);
    ctx.lineWidth = 1;
    const c = Math.min(9, fs * 0.38);
    [[x + 7, y + 7, 1, 1], [x + w - 7, y + 7, -1, 1],
     [x + 7, y + h - 7, 1, -1], [x + w - 7, y + h - 7, -1, -1]].forEach(([px, py, dx, dy]) => {
      ctx.beginPath(); ctx.moveTo(px + dx * c, py); ctx.lineTo(px, py); ctx.lineTo(px, py + dy * c); ctx.stroke();
    });
    ctx.fillStyle = ATLAS_THEME.ink;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
    if (vertical) {
      chars.forEach((ch, i) => ctx.fillText(ch, x + w / 2, y + fs * 0.55 + i * lineH + fs * 0.42));
    } else {
      ctx.fillText(text, x + w / 2, y + h / 2 + 1);
    }
    ctx.restore();
    return {
      frame: { x, y, w, h },
      seal: {
        x: (atlasNum(spec.sealX, (x + w / 2) / rect.width * 100)),
        y: (atlasNum(spec.sealY, (y + h + fs * 0.72) / rect.height * 100)),
        size: atlasNum(spec.sealSize, 2.55),
        ch: spec.sealCh || chars[0] || '山',
        angle: atlasNum(spec.sealAngle, -0.035)
      }
    };
  }

  function drawAtlasSeal(ctx, rect, spec) {
    const size = Math.max(16, (atlasNum(spec.size, 2.5) / 100) * rect.width);
    const cx = (atlasNum(spec.x, 6) / 100) * rect.width;
    const cy = (atlasNum(spec.y, 28) / 100) * rect.height;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(atlasNum(spec.angle, 0));
    ctx.fillStyle = ATLAS_THEME.seal;
    ctx.globalAlpha = 0.92;
    ctx.fillRect(-size / 2, -size / 2, size, size);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = 'rgba(245,235,215,0.68)';
    ctx.lineWidth = 1.2;
    ctx.strokeRect(-size / 2 + size * 0.12, -size / 2 + size * 0.12, size * 0.76, size * 0.76);
    ctx.fillStyle = '#F5EBD7';
    ctx.font = `${Math.max(10, Math.round(size * 0.52))}px "SimSun",serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(Array.from(spec.ch || '山')[0], 0, 1);
    ctx.restore();
  }

  function drawAtlasDisclaimer(ctx, rect, spec) {
    const text = spec && spec.text ? spec.text : '示意舆图 · 方位与比例非精确';
    const y = (atlasNum(spec && spec.y, 95.5) / 100) * rect.height;
    const fs = Math.max(9, Math.min(12, rect.width / 120));
    ctx.save();
    ctx.font = `${fs}px -apple-system,"PingFang SC",sans-serif`;
    const textW = ctx.measureText(text).width;
    const left = rect.width * 0.5 - (textW + fs * 2.1) / 2;
    ctx.strokeStyle = 'rgba(166,106,69,0.50)';
    ctx.lineWidth = 1;
    ctx.strokeRect(left, y - fs * 0.9, fs * 1.45, fs * 1.6);
    ctx.strokeStyle = 'rgba(166,106,69,0.28)';
    ctx.strokeRect(left + 2.2, y - fs * 0.9 + 2.2, fs * 1.45 - 4.4, fs * 1.6 - 4.4);
    ctx.fillStyle = 'rgba(141,128,112,0.88)';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, left + fs * 2.1, y);
    ctx.restore();
  }

  function atlasDefaultTitle() {
    const land = (mapModel.regions || []).find(r => r.shape === 'land' && r.name);
    const base = land ? land.name.replace(/(?:大陆|大洲|之洲)$/g, '') : '山河';
    return { text: `${base}舆图`, sealCh: Array.from(base)[0] || '山' };
  }

  // 罗盘默认落在左下方的留白里：四角是纸底云纹，压在角花上既看不清也互相打架
  function atlasCompassSpec() {
    return Object.assign({ x: 17, y: 81, size: 7.2, opacity: 0.72 }, ATLAS.compass || {});
  }

  function drawAtlasFixedUI(ctx, rect) {
    const titleSpec = atlasTitleSpec();
    const title = drawAtlasCartouche(ctx, rect, titleSpec);
    const sealSpec = Object.assign({}, title.seal, ATLAS.seal || {});
    if (map2dLayer !== 'all' && titleSpec.sealCh) sealSpec.ch = titleSpec.sealCh;
    drawAtlasSeal(ctx, rect, sealSpec);
    if (ATLAS.compass !== false) {
      const compass = atlasCompassSpec();
      drawAtlasCompass(ctx, (compass.x / 100) * rect.width, (compass.y / 100) * rect.height,
        (compass.size / 100) * rect.width, atlasNum(compass.opacity, 0.72));
    }
    drawAtlasDisclaimer(ctx, rect, ATLAS.disclaimer);
  }

  function drawMap2dLegend(ctx, rect, markerSize) {
    // 图例改由页脚文字承担；画布内不压地图，避免挡题签/罗盘
  }



/* Novel Atlas viewer · 地图场景合成
   职责：drawMap2d 的绘制顺序 / 标签避让 / 悬停提示 */
  function drawMap2d(ctx, rect) {
    const regions = mapModel.regions || [];
    const nodes = mapModel.nodes || [];
    const regionLayerIds = new Set(regions.map(r => r.layer).filter(Boolean));
    const nodesById = new Map(nodes.map(n => [n.id, n]));
    const zoomZ = mapView.fitKx ? (mapView.kx / mapView.fitKx) : 1;
    const markerSizes = {};
    const hideMarker = n => n.rank === 3 && zoomZ < 1.32;
    // all 是改动前的主图（图标标记）；其余策略下没有 stamp 的地点用几何符号。
    // 嵌套 L3 不上主图，只在编排模式里放出来，否则选不中、拖不动。
    const legacyMain = atlasMainIsLegacy();
    const showHidden = !!mapEditMode;
    const gone = n => !!(n.mainHidden && !showHidden);
    const markerSizeOf = n => {
      const type = atlasMarkerTypeOf(n);
      if (legacyMain) return type === 'none' ? 10 * mapZoomScale() : atlasMarkerSizeOnScreen(n.rank || 2, rect);
      return type === 'none' ? 0 : atlasGlyphSize(n.rank || 2, rect) * mapZoomScale();
    };
    nodes.forEach(n => { markerSizes[n.id] = markerSizeOf(n); });
    // 分层标注：缩放越远留下的名字层级越高；低于本层门槛直接收起，不参与避让。
    // L3 门槛 1.15×；rank1 主要地点不受门槛限制，始终参与避让。
    const LABEL_ZOOM_FLOOR = { 1: 0, 2: 0.6, 3: 1.15, 4: 1.4 };

    // 1) 纸底 + 内框
    drawAtlasPaper(ctx, rect);

    // 地图内容统一裁到纸面内框，避免缩放时压到边框
    const framePad = Math.max(10, rect.width * 0.018);
    ctx.save();
    ctx.beginPath();
    ctx.rect(framePad, framePad, rect.width - framePad * 2, rect.height - framePad * 2);
    ctx.clip();

    // 2) 区域：L1 底形 + 海陆水洗；L2 在父级面内叠一层淡水洗表达包裹
    const l1Regions = regions.filter(r => (r.level || 1) === 1);
    const l2Regions = regions.filter(r => r.level === 2);
    l1Regions.filter(r => r.shape === 'land').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasLand(ctx, r, rect); });
    l1Regions.filter(r => r.shape === 'void').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasVoid(ctx, r, rect); });
    l1Regions.filter(r => r.shape === 'sea').forEach(r => { drawAtlasRegionBase(ctx, r, rect); drawAtlasSea(ctx, r, rect); });
    const regionById = new Map(regions.map(r => [r.id, r]));
    l2Regions.forEach(r => {
      const parent = r.parentId ? regionById.get(r.parentId) : null;
      // cap=authored：作者手写的 L2 轮廓整体在父级轮廓之外，按作者画的走，不再裁进父级
      const clip = parent && parent.polygon && r.cap !== 'authored' ? parent.polygon : null;
      drawAtlasSubRegion(ctx, r, rect, clip);
    });

    // 3) 地形：山脊 / 河流 / 湖泊 / 岛链
    drawAtlasTerrain(ctx, rect);

    // 3.5) 势力面：叠在地理层上的政治色块，压在建筑、路线和文字之下；悬停时提亮描边
    drawAtlasPolitical(ctx, rect);
    if (mapHoverPolitical && !mapEditMode) {
      const pol = mapHoverPolitical;
      const pts = (pol.polygon || []).map(atlasWorldScreen);
      if (pts.length >= 3) {
        ctx.save();
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.closePath();
        ctx.fillStyle = atlasRgba(pol.color || '#A6314A', 0.10);
        ctx.fill();
        ctx.strokeStyle = pol.color || CSS_VARS.crimson;
        ctx.lineWidth = 1.6;
        ctx.globalAlpha = 0.85;
        ctx.stroke();
        ctx.restore();
      }
    }

    // 4) 手绘 stamp：地形之外的建筑/植被/云水
    const stampResult = drawAtlasStamps(ctx, rect) || {};
    const stampBoxes = stampResult.boxes || [];

    // 5) 路线：数据点列 → Catmull-Rom 平滑，不用固定 PNG
    const routeLabels = drawAtlasRoutes(ctx, rect);

    // 6) 标签候选：区域 > rank1 > 航路 > rank2 > rank3
    const candidates = [];
    const safePad = framePad + 9;
    const onStage = (x, y, pad = 16) => x >= safePad - pad && x <= rect.width - safePad + pad && y >= safePad - pad && y <= rect.height - safePad + pad;
    const titleBox = atlasTitleBox(ctx, rect);
    const uiBoxes = [{ x: titleBox.x - 10, y: titleBox.y - 10, w: titleBox.w + 20, h: titleBox.h + 20 }];
    if (ATLAS.compass !== false) {
      const comp = atlasCompassSpec();
      const cs = (comp.size / 100) * rect.width;
      const cx = (comp.x / 100) * rect.width, cy = (comp.y / 100) * rect.height;
      uiBoxes.push({ x: cx - cs / 2 - 6, y: cy - cs / 2 - 6, w: cs + 12, h: cs + 12 });
    }
    const ds = ATLAS.disclaimer || {};
    const dsFs = Math.max(9, Math.min(12, rect.width / 120));
    // 免责小印由 drawAtlasDisclaimer 居中绘制；避让框要按同一算法算，否则标签会让开一个空位
    const dsText = ds.text || '示意舆图 · 方位与比例非精确';
    const dsY = (atlasNum(ds.y, 95.5) / 100) * rect.height;
    const dsW = dsText.length * dsFs * 1.02 + dsFs * 2.1;
    const dsX = rect.width * 0.5 - dsW / 2;
    uiBoxes.push({ x: dsX - 4, y: dsY - dsFs * 1.1, w: dsW + 8, h: dsFs * 2.2 });
    regions.forEach(r => {
      if (!r.name) return;
      const lv = r.level || 1;
      const tint = atlasRegionTint(r);
      // 缩小后收起子区域名，只留一级地区；门槛与节点名共用同一套层级阶梯
      if (zoomZ < (LABEL_ZOOM_FLOOR[Math.min(4, lv)] || 0)) return;
      const poly = (r.polygon || []).map(atlasWorldScreen);
      if (poly.length < 3) return;
      // 一级地区名必须使用地区实体的原名：不从 layer 名称派生、不补「大陆」、不截括号。
      const regionPlace = r.layer ? nodesById.get(r.layer) : null;
      const text = String((regionPlace && regionPlace.name) || r.name || '').trim();
      if (!text) return;
      // 一级地区名：疏排大字（字距 0.5 字）；二三级区域名略放大，与地点名拉开一档
      const font = lv === 1
        ? Math.max(20, Math.min(36, rect.width * 0.027)) * mapLabelScale()
        : Math.max(12, Math.min(17, rect.width * 0.0135)) * mapLabelScale();
      const tracking = lv === 1 ? 0.5 : 0;
      const h = font * 1.3;
      ctx.save();
      ctx.font = `500 ${font}px "Songti SC","SimSun",serif`;
      // 避让框按疏排后的实际宽度算
      const tw = ctx.measureText(text).width + 12 + tracking * font * Math.max(0, Array.from(text).length - 1);
      ctx.restore();
      const fitsStage = (x, y) => x - tw / 2 >= safePad && x + tw / 2 <= rect.width - safePad &&
        y - h / 2 >= safePad && y + h / 2 <= rect.height - safePad;
      // 区域名只定一个固定锚点：一级地区用 label_at，其余取面的视觉中心。
      // 不设备用位、不做逐帧避让；固定位冲突时宁可隐藏也不换地方。
      const center = (lv === 1 && r.label_at) ? null : atlas2dRegionLabelPoint(r.polygon);
      const anchor = (lv === 1 && r.label_at)
        ? atlasWorldScreen(r.label_at)
        : (center ? atlasWorldScreen(center) : null);
      if (!anchor || !fitsStage(anchor.x, anchor.y)) return;
      candidates.push({
        kind: 'region', text, tint, x: anchor.x, y: anchor.y, level: lv,
        w: tw, h, priority: 0, font, seq: 0, group: r.id, fixed: true
      });
    });

    nodes.forEach(n => {
      if (n.label === false || regionLayerIds.has(n.id) || gone(n)) return;
      const lvl = n.ref ? placeLevel(n.ref) : 4;
      // 分层标注：缩小后先收起低级别名字，只留区域名和主要地点
      if (n.rank !== 1 && zoomZ < (LABEL_ZOOM_FLOOR[Math.min(4, lvl)] || 0)) return;
      if (n.rank === 3 && zoomZ < 1.3) return;
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id];
      if (!onStage(s.x, s.y, size)) return;
      const font = (n.rank === 1 ? Math.max(14.5, Math.min(17.5, rect.width / 68)) : Math.max(13, Math.min(15, rect.width / 80))) * mapLabelScale();
      ctx.save();
      ctx.font = `${n.rank === 1 ? '600 ' : ''}${font}px -apple-system,"PingFang SC",sans-serif`;
      const tw = ctx.measureText(n.name).width;
      ctx.restore();
      // 名字固定贴在建筑/标记底边下方、水平对齐中轴线；不提供备用位，
      // 固定位被别的文字/标记占住时宁可隐藏。
      const sb = n._stampBox;
      const bottom = sb ? sb.y + sb.h : s.y + size / 2;
      const cx = sb ? sb.x + sb.w / 2 : s.x;
      const hh = font * 1.35, tw2 = tw + 10;
      const ly = bottom - 1 + font * 0.55;
      if (ly - hh / 2 >= framePad + 2 && ly + hh / 2 <= rect.height - framePad - 2 &&
          cx - tw2 / 2 >= framePad + 2 && cx + tw2 / 2 <= rect.width - framePad - 2) {
        candidates.push({
          kind: 'node', id: n.id, text: n.name, x: cx, y: ly,
          anchorY: bottom, w: tw2, h: hh, font, rank: n.rank, level: lvl, seq: 0,
          group: 'n_' + n.id,
          priority: n.rank === 1 ? 1 : (lvl >= 4 || n.rank === 3 ? 4 : 2)
        });
      }
    });
    routeLabels.forEach(l => { if (onStage(l.x, l.y, 12)) candidates.push(l); });

    // 标记保留框：文字不得压住别的标记；rank3 远景不占位，区域层节点不占位；
    // 已配素材的节点由素材框占位，不按图标半径重复占位。
    const reserved = nodes.filter(n => !(n._hasStamp && n._stampBox) && !hideMarker(n) && !gone(n) &&
      !regionLayerIds.has(n.id) && atlasMarkerTypeOf(n) !== 'none').map(n => {
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      return { id: n.id, box: { x: s.x - size / 2 - 2, y: s.y - size / 2 - 2, w: size + 4, h: size + 4 } };
    });
    // 势力名是直接画在地图上的，不参与候选排序；把它的文字框并进障碍，
    // 让地点/区域标签避开它，避免两类文字互相压住。
    const politicalBoxes = (mapModel.political || []).filter(t => t.label_at && t.name).map(t => {
      const p = atlasWorldScreen(t.label_at);
      const fs = Math.max(11, Math.min(14, rect.width / 90));
      ctx.save();
      ctx.font = `600 ${fs}px "Songti SC","SimSun",serif`;
      const tw = ctx.measureText(t.name).width;
      ctx.restore();
      return { id: 'political_' + t.id, box: {
        x: p.x - tw / 2 - 4, y: p.y - fs * 0.82, w: tw + 8, h: fs * 1.64
      } };
    });
    const obstacles = reserved.concat(
      stampBoxes.map(sb => ({ id: sb.id || null, box: sb.box })),
      politicalBoxes
    );
    const boxHit = (a, b) => !(a.x + a.w < b.x || a.x > b.x + b.w || a.y + a.h < b.y || a.y > b.y + b.h);

    candidates.sort((a, b) => a.priority - b.priority || (a.seq || 0) - (b.seq || 0) || (a.y - b.y));
    const kept = [], dropped = [], keptGroups = new Set();
    candidates.forEach(c => {
      const box = { x: c.x - c.w / 2, y: c.y - c.h / 2, w: c.w, h: c.h };
      // 固定锚点的区域名只和同层文字、势力名比一次：不因建筑/标记/缩放换位置。
      // L1 是背景水印，不参与跨层避让；L2 之间确实叠住时按先后隐藏。
      if (c.fixed) {
        const hitPolitical = politicalBoxes.some(o => boxHit(box, o.box));
        if (hitPolitical || kept.some(k => k.level === c.level && boxHit(box, k.box))) {
          dropped.push(c); return;
        }
        kept.push(Object.assign({}, c, { box }));
        if (c.group) keptGroups.add(c.group);
        return;
      }
      // 同一地物/区域只落一个候选位，后面的位只是备份
      if (c.group && keptGroups.has(c.group)) { dropped.push(c); return; }
      const hitLabel = kept.some(k => boxHit(box, k.box));
      // 只放过「自己的标记」，绝不能因为双方都没有 id 就连建筑框也一起放过
      const hitMarker = obstacles.some(o => !(c.id && o.id === c.id) && boxHit(box, o.box));
      const hitUI = uiBoxes.some(u => boxHit(box, u));
      if (hitLabel || hitMarker || hitUI) { dropped.push(c); return; }
      kept.push(Object.assign({}, c, { box }));
      if (c.group) keptGroups.add(c.group);
    });

    // 7) 区域名
    kept.filter(c => c.kind === 'region').forEach(c => drawAtlasRegionLabel(
      ctx, c.box, c.text, c.font, c.level === 1
        // 一级地区名：淡墨疏排的背景大字，不与地点名抢注意力
        ? { weight: 500, tracking: 0.5, alpha: 0.62, halo: 'rgba(243,236,221,0.55)', color: ATLAS_THEME.ink }
        // 二三级区域名与区界同色（加深一档保证可读）
        : { weight: 500, color: c.tint ? atlasShade(c.tint, 0.72) : '#5B5145' }));

    // 8) 标记：区域层节点已由区域面承载，不再单独画小点
    nodes.forEach(n => {
      if (n.unknown || hideMarker(n) || regionLayerIds.has(n.id) || gone(n)) {
        n._markerR = 0; n._hidden = true; return;
      }
      const type = atlasMarkerTypeOf(n);
      n._hidden = type === 'none';
      if (type === 'none') { n._markerR = 0; return; }
      const stamped = n._hasStamp && n._stampBox;
      const highlighted = n === mapHoverNode || n.id === mapEditSelected;
      const s = stamped
        ? { x: n._stampBox.x + n._stampBox.w / 2, y: n._stampBox.y + n._stampBox.h / 2 }
        : atlasNodeScreen(n);
      const size = markerSizes[n.id] || atlasMarkerSizeOnScreen(n.rank || 2, rect);
      if (!onStage(s.x, s.y, size)) { n._markerR = 0; n._hidden = true; return; }
      if (stamped) {
        // 已配建筑素材的节点：符号默认收起，指到素材上才亮
        n._markerR = Math.max(12, size);
        if (highlighted) {
          if (legacyMain) drawAtlasMarker(ctx, type, s.x, s.y, size, true);
          else drawAtlasStampHalo(ctx, n._stampBox, atlasGlyphColor(n));
        }
      } else if (legacyMain) {
        drawAtlasMarker(ctx, type, s.x, s.y, size, highlighted);
        n._markerR = Math.max(12, size);
      } else {
        drawAtlasGlyph(ctx, atlasGlyphOf(n), s.x, s.y, size, atlasGlyphColor(n), highlighted);
        n._markerR = Math.max(12, size);
      }
      // 可下钻角标：有下辖的 L3 根挂一个小圆标，提示点开还有局部图
      if (!legacyMain && n.isContainer) {
        if (stamped) {
          const b = n._stampBox;
          drawAtlasKidsBadge(ctx, b.x + b.w - 4, b.y + b.h - 6, n.kids);
        } else {
          drawAtlasKidsBadge(ctx, s.x + size * 0.42, s.y + size * 0.42, n.kids);
        }
      }
    });

    // 9) 节点名 / 航路名
    kept.filter(c => c.kind === 'node').forEach(c => {
      c.color = c.rank === 1 ? '#2B2A26' : (c.level >= 4 ? '#6B6154' : '#4A4234');
      drawAtlasNodeLabel(ctx, c);
    });
    kept.filter(c => c.kind === 'route').forEach(c => {
      ctx.save();
      ctx.font = `${c.font}px -apple-system,"PingFang SC",sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = Math.max(2, c.font * 0.18);
      ctx.strokeStyle = 'rgba(243,236,221,0.92)';
      ctx.strokeText(c.text, c.x, c.y);
      ctx.fillStyle = c.color;
      ctx.fillText(c.text, c.x, c.y);
      ctx.restore();
    });

    // 9.5) 区块高亮边界：编辑模式选中/悬停；普通模式 hover 轻描边（只高亮，不改底色）
    {
      const drawRegionOutline = (r, selected) => {
        if (!r || !Array.isArray(r.polygon) || r.polygon.length < 3) return;
        const pts = r.polygon.map(atlasWorldScreen);
        ctx.save();
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.closePath();
        ctx.strokeStyle = CSS_VARS.crimson;
        ctx.lineWidth = selected ? 2.4 : 1.4;
        ctx.setLineDash(selected ? [] : [6, 4]);
        ctx.globalAlpha = selected ? 0.95 : 0.55;
        ctx.stroke();
        ctx.restore();
      };
      if (mapEditMode) {
        const activeId = mapEditRegion || (mapDragRegion && mapDragRegion.id) || null;
        (mapModel.regions || []).forEach(r => {
          if (r.id === activeId) drawRegionOutline(r, true);
          else if (mapHoverRegion && r.id === mapHoverRegion.id) drawRegionOutline(r, false);
        });
      } else if (mapHoverRegion) {
        drawRegionOutline(mapHoverRegion, false);
      }
    }

    ctx.restore();

    // 10) 固定 UI：题签、印章、罗盘、免责小印
    drawAtlasFixedUI(ctx, rect);

    // 11) 统计与调试
    let overlapPairs = 0;
    for (let i = 0; i < kept.length; i++) for (let j = i + 1; j < kept.length; j++) {
      if (boxHit(kept[i].box, kept[j].box)) overlapPairs++;
    }
    let sx0 = 1e9, sy0 = 1e9, sx1 = -1e9, sy1 = -1e9;
    kept.forEach(b => {
      sx0 = Math.min(sx0, b.box.x); sy0 = Math.min(sy0, b.box.y);
      sx1 = Math.max(sx1, b.box.x + b.box.w); sy1 = Math.max(sy1, b.box.y + b.box.h);
    });
    const useW = rect.width > 0 && sx1 > -1e8 ? +((sx1 - sx0) / rect.width).toFixed(3) : 0;
    const useH = rect.height > 0 && sy1 > -1e8 ? +((sy1 - sy0) / rect.height).toFixed(3) : 0;
    const comp = atlasCompassSpec();
    const compR = comp.size / 100 * rect.width / 2;
    let compassGap = 1e9;
    nodes.forEach(n => {
      const s = atlasNodeScreen(n);
      const size = markerSizes[n.id] || (atlasMarkerTypeOf(n) === 'none' ? 10 * mapZoomScale() : atlasMarkerSizeOnScreen(n.rank || 2, rect));
      const d = Math.hypot(s.x - comp.x / 100 * rect.width, s.y - comp.y / 100 * rect.height);
      compassGap = Math.min(compassGap, d - compR - size / 2);
    });
    mapModel._stats = {
      overlapPairs,
      textTotal: candidates.length,
      textKept: kept.length,
      textDropped: dropped.length,
      keptLabels: kept.length,
      droppedLabels: dropped.length,
      iconSizes: { marker: markerSizes[nodes[0] && nodes[0].id] || 24, rank1: atlasMarkerSizeOnScreen(1, rect), rank2: atlasMarkerSizeOnScreen(2, rect), rank3: atlasMarkerSizeOnScreen(3, rect) },
      inlineImages: 23,
      atlasRasterCount: 21,
      vectorComponents: 9,
      baseLayout: 'atlas-cover',
      regionVisible: kept.filter(b => b.kind === 'region').length,
      compassBadgeMinGapPx: Math.round(compassGap),
      nodeCount: nodes.length,
      // 双尺度验收用：主图实际贴了几张 stamp、几个几何符号；all 下 stampsDrawn 与改动前一致
      stampsDrawn: stampResult.drawn || 0,
      glyphCount: nodes.filter(n => !n._hidden && !n._hasStamp && atlasMarkerTypeOf(n) !== 'none').length,
      mainHiddenCount: nodes.filter(n => n.mainHidden).length,
      stampPolicy: atlasStampPolicy(),
      zoomZ: +zoomZ.toFixed(2),
      fitKx: +(mapView.fitKx || 0).toFixed(2),
      kx: +(mapView.kx || 0).toFixed(2),
      screenUse: { w: useW, h: useH },
      canvas: { w: Math.round(rect.width), h: Math.round(rect.height) }
    };
    let statsEl = document.getElementById('mapStats');
    if (!statsEl) {
      statsEl = document.createElement('div');
      statsEl.id = 'mapStats'; statsEl.hidden = true;
      document.body.appendChild(statsEl);
    }
    statsEl.textContent = JSON.stringify(mapModel._stats);

    // 12) 悬停提示
    if (mapHoverEdge) {
      const r = mapHoverEdge.ref;
      const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
      drawMapTooltip(ctx, `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · 第 ${ch} 章`);
    } else if (mapHoverNode) {
      const n = mapHoverNode;
      const badge = n.evidence ? '有原文方位证据' : '近似摆放';
      // 有下辖的 L3 根点开是局部图，叶子才是地点详情：悬停时先把去向说清楚
      const drill = !legacyMain && n.isContainer ? ` · 下辖 ${n.kids}，点击展开局部图` : '';
      drawMapTooltip(ctx, `${n.name} · ${badge}${drill}`);
    } else if (mapEditMode && mapHoverRegion) {
      const r = mapHoverRegion;
      drawMapTooltip(ctx, `区块 ${r.name || r.id} · L${r.level || 1}${r.derived ? ' · 派生' : ' · 手写'} · 拖动移动整块`);
    } else if (mapHoverPolitical) {
      drawMapTooltip(ctx, `势力 ${mapHoverPolitical.name} · 点击打开势力档案`);
    } else if (mapHoverRegion) {
      const place = map2dRegionPlace(mapHoverRegion);
      drawMapTooltip(ctx, `区块 ${(place && place.name) || mapHoverRegion.name || mapHoverRegion.id} · L${mapHoverRegion.level || 1} · 点击查看地点详情`);
    }
  }


/* Novel Atlas viewer · 地图交互与编排器
   职责：命中 / 图层 / 时间切片 / 编排面板 / 缩放拖拽 */

  // 编排拖拽到舞台边缘时自动平移视图：状态跨 pointermove 与 rAF 循环共享
  let mapDragPointer = null, mapEdgePanRaf = 0;

  // Blob 下载：<a> 挂进文档再 click，URL 延迟释放，避免部分浏览器取消下载
  function downloadBlobFile(name, blob) {
    const a = document.createElement('a'), url = URL.createObjectURL(blob);
    a.href = url; a.download = name; a.style.display = 'none';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function drawMapTooltip(ctx, text) {
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    ctx.font = '13px ' + CSS_VARS.sans;
    const tw = ctx.measureText(text).width;
    const bw = tw + 20, bh = 24;
    let left = mapPointer.x + 13, top = mapPointer.y - 32;
    if (left + bw > stage.clientWidth - 6) left = mapPointer.x - bw - 13;
    if (top < 6) top = mapPointer.y + 14;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(left, top, bw, bh, 5);
    else ctx.rect(left, top, bw, bh);
    ctx.fillStyle = withAlpha(CSS_VARS.paper2, 0.97);
    ctx.fill();
    ctx.strokeStyle = CSS_VARS.line;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = CSS_VARS.ink;
    ctx.textAlign = 'left';
    ctx.fillText(text, left + 10, top + 16);
  }

  function mapPickNode(px, py) {
    if (mapModel.map2d) {
      let best = null, bd = 1e9;
      mapModel.nodes.forEach(n => {
        if (n.unknown || n._hidden || atlasMarkerTypeOf(n) === 'none') return;
        // 已配素材的节点按素材矩形命中，圆点只是悬停时才出现的高亮
        const box = n._stampBox;
        if (box) {
          const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
          const inside = px >= box.x && px <= box.x + box.w && py >= box.y && py <= box.y + box.h;
          const d = Math.hypot(px - cx, py - cy);
          if (inside && d < bd) { bd = d; best = n; }
          return;
        }
        const s = atlasNodeScreen(n);
        const rad = Math.max(12, n._markerR || 12);
        const d = Math.hypot(px - s.x, py - s.y);
        if (d < rad && d < bd) { bd = d; best = n; }
      });
      return best;
    }
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const p = { x: (px - mapView.x) / kx, y: (py - mapView.y) / ky };
    let best = null, bd = Infinity;
    mapModel.nodes.forEach(n => {
      if (n.unknown) return;
      const d = Math.hypot(n.x - p.x, n.y - p.y);
      if (d < n.r + 5 && d < bd) { bd = d; best = n; }
    });
    return best;
  }
  function pointInPoly(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      if (((yi > pt.y) !== (yj > pt.y)) &&
          (pt.x < (xj - xi) * (pt.y - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  }
  function mapPickRegion(px, py) {
    if (!mapModel || !mapModel.map2d) return null;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    return map2dRegionAtWorld((px - mapView.x) / kx, (py - mapView.y) / ky);
  }
  function mapBeginBlockDrag(px, py, node, region) {
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const regionPlace = region ? map2dRegionPlace(region) : null;
    const rootId = node ? node.id : (region ? ((regionPlace && regionPlace.id) || region.layer || null) : null);
    const regionId = node ? null : (region ? region.id : null);
    return {
      nodeId: node ? node.id : null,
      regionId,
      rootId,
      startX: (px - mapView.x) / kx,
      startY: (py - mapView.y) / ky,
      bounds: map2dBlockBounds(MAP_LAYOUT || {}, rootId, regionId),
      applied: { x: 0, y: 0 }
    };
  }
  function mapApplyBlockDrag(mx, my) {
    const st = mapDragStart;
    if (!st) return;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const dx = (mx - mapView.x) / kx - st.startX;
    const dy = (my - mapView.y) / ky - st.startY;
    const stepX = dx - st.applied.x, stepY = dy - st.applied.y;
    if (!stepX && !stepY) return;
    map2dApplyBlockMove(st.rootId, st.regionId, stepX, stepY);
    st.applied.x = dx; st.applied.y = dy;
    // 拖出画布（0–W / 0–H）后自动切自由画布：后续重算模型不再夹回边界，导出也带 canvasMode: "free"
    if (MAP_LAYOUT && !atlasFreeCanvas()) {
      const b = map2dBlockBounds(MAP_LAYOUT, st.rootId, st.regionId);
      const { w: W, h: H } = atlasCanvasSize();
      if (b.minX < -0.01 || b.minY < -0.01 || b.maxX > W + 0.01 || b.maxY > H + 0.01) {
        MAP_LAYOUT.canvasMode = 'free';
      }
    }
    mapDirty = true;
    const saveBtn = document.getElementById('mapEditSave');
    if (saveBtn) saveBtn.disabled = false;
  }
  // 拖到舞台边缘 42px 内按距离加速平移视图（最大约 14px/帧），松手即停
  function mapEdgePanStep() {
    mapEdgePanRaf = 0;
    if (!mapDragStart || !mapDragPointer) return;
    const stage = document.getElementById('mapStage');
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    const EDGE = 42, MAX_SPEED = 14;
    const { x: mx, y: my } = mapDragPointer;
    let vx = 0, vy = 0;
    if (mx < EDGE) vx = -((EDGE - mx) / EDGE) * MAX_SPEED;
    else if (mx > rect.width - EDGE) vx = ((mx - (rect.width - EDGE)) / EDGE) * MAX_SPEED;
    if (my < EDGE) vy = -((EDGE - my) / EDGE) * MAX_SPEED;
    else if (my > rect.height - EDGE) vy = ((my - (rect.height - EDGE)) / EDGE) * MAX_SPEED;
    if (vx || vy) {
      // 指针靠右/靠下时视图往左/往上平移，指针下的世界坐标继续增大，节点才能继续往外拖
      mapView.x -= vx;
      mapView.y -= vy;
      mapApplyBlockDrag(mx, my);
      drawMap();
    }
    mapEdgePanRaf = requestAnimationFrame(mapEdgePanStep);
  }
  function mapEdgePanStart() {
    if (!mapEdgePanRaf) mapEdgePanRaf = requestAnimationFrame(mapEdgePanStep);
  }
  function mapEdgePanStop() {
    if (mapEdgePanRaf) { cancelAnimationFrame(mapEdgePanRaf); mapEdgePanRaf = 0; }
    mapDragPointer = null;
  }
  function mapPoliticalAt(px, py) {
    if (!mapPoliticalOn || !mapModel || !mapModel.map2d) return null;
    const list = mapModel.political || [];
    if (!list.length) return null;
    const kx = mapView.kx || mapView.k, ky = mapView.ky || mapView.k;
    const p = { x: (px - mapView.x) / kx, y: (py - mapView.y) / ky };
    for (let i = list.length - 1; i >= 0; i--) {
      if (pointInPoly(p, list[i].polygon)) return list[i];
    }
    return null;
  }
  function mapPickEdge(px, py) {
    let best = null, bd = 6;
    mapModel.edges.forEach(e => {
      const a = mapModel.nodes.find(n => n.id === e.s);
      const b = mapModel.nodes.find(n => n.id === e.t);
      if (!a || !b) return;
      const sa = mToScreen(a), sb = mToScreen(b);
      const vx = sb.x - sa.x, vy = sb.y - sa.y;
      const len2 = vx * vx + vy * vy || 1;
      const t = Math.max(0, Math.min(1, ((px - sa.x) * vx + (py - sa.y) * vy) / len2));
      const qx = sa.x + vx * t, qy = sa.y + vy * t;
      const d = Math.hypot(px - qx, py - qy);
      if (d < bd) { bd = d; best = e; }
    });
    return best;
  }

  /* ---------- 点位详情（补父级路径/子地点/空间关系） ----------
     host 可以是右侧面板，也可以是局部图抽屉：有下辖的 L3 根点开是局部图，
     叶子点开是这份详情，两者共用一个抽屉壳。opener 决定点里面的路径/子地点后去哪。 */
  function renderMapPlace(host, id, opener) {
    const p = placeById.get(id);
    if (!p) return;
    const path = placePath(p);
    const kids = placeChildren.get(id) || [];
    const rels = SPATIAL.filter(r => r.s === id || r.t === id);
    let coordNote = '', badgeNote = '', sourceNote = '归属拓扑，无坐标';
    if (mapMode === 'm2' && mapModel && !mapModel.fallback) {
      const n = mapModel.nodes.find(x => x.id === id);
      if (n) coordNote = n.unknown ? '方位未知（无方向/距离证据）'
        : `示意坐标（非真实经纬度）：(${n.x.toFixed(1)}, ${n.y.toFixed(1)})`;
      sourceNote = '约束求解示意坐标（非真实经纬度）';
    } else if (mapMode === 'map2d' && mapModel && !mapModel.fallback) {
      const n = mapModel.nodes.find(x => x.id === id);
      badgeNote = n ? (n.evidence ? ' · 有原文方位证据' : ' · 近似摆放') : '';
      sourceNote = '示意布局（非经纬度，叙事导航用近似摆放）';
    }

    host.replaceChildren(cloneTpl('tpl-panel-map-place'));
    host.querySelector('.ent-name-text').textContent = p.name;
    host.querySelector('.ent-meta').textContent =
      `地点 · 第 ${p.first_ch || '—'} 章首现${coordNote ? ` · ${coordNote}` : ''}${badgeNote}`;
    host.querySelector('.map-path-levels').textContent = `${path.length} 级路径`;
    host.querySelector('.map-kids-count').textContent = `${kids.length} 个下级地点`;
    host.querySelector('.map-source').textContent = sourceNote;
    const descEl = host.querySelector('.ent-desc');
    descEl.textContent = p.desc || '暂无档案描述。';
    descEl.append(...buildEntityTagNodes(p, entityTagCtx(), 'desc'));

    const pathHost = host.querySelector('.map-path');
    if (path.length) {
      path.forEach((x, i) => {
        if (i) pathHost.append(document.createTextNode(' › '));
        const b = tplEl('tpl-map-path-btn');
        b.dataset.mapGoto = x.id;
        b.querySelector('span').textContent = x.name;
        pathHost.append(b);
      });
    } else pathHost.textContent = '—';

    const kidsHost = host.querySelector('.map-kids');
    if (kids.length) {
      kids.forEach(k => {
        const b = tplEl('tpl-map-child-chip');
        b.dataset.mapGoto = k.id;
        b.querySelector('.geo-chip-name').textContent = k.name;
        const ch = b.querySelector('.geo-chip-ch');
        ch.textContent = `第${k.first_ch || '—'}章`;
        kidsHost.append(b);
      });
    } else {
      const empty = tplEl('tpl-geo-empty-span');
      // 子地点都在当前进度之后：明说，别让人以为档案漏了
      const future = (FULL_D.places || []).some(k => k.parent === id);
      empty.textContent = future ? '当前进度没有可见的子地点' : '无下级地点记录';
      kidsHost.append(empty);
    }

    host.querySelector('.map-rel-title').textContent = `相关空间关系 · ${rels.length}`;
    const relHost = host.querySelector('.map-rels');
    if (rels.length) {
      rels.forEach(r => {
        const otherId = r.s === id ? r.t : r.s;
        const other = placeById.get(otherId);
        const ch = (r.evidence && r.evidence.ch) || r.first_ch || '—';
        const quote = (r.evidence && r.evidence.quote) || '';
        const frag = cloneTpl('tpl-map-rel-item');
        const item = frag.querySelector('.rel-item');
        item.dataset.mapGoto = otherId;
        item.querySelector('.rel-dot').style.background = CONF_COLOR[r.confidence] || '#9A9488';
        item.querySelector('.rel-name').textContent = other ? other.name : otherId;
        item.querySelector('.rel-label').textContent =
          `${SPATIAL_KIND_CN[r.kind] || r.kind} · ${r.value || ''} · ${CONF_CN[r.confidence] || r.confidence}`;
        frag.querySelector('.geo-ev-body').textContent =
          `第 ${ch} 章 · ${quote || '（无原文摘录）'}`;
        relHost.append(frag);
      });
    } else {
      const empty = tplEl('tpl-geo-ev-empty');
      empty.textContent = '没有记录在案的空间关系。';
      relHost.append(empty);
    }
    host.querySelectorAll('[data-map-goto]').forEach(el => {
      el.addEventListener('click', () => {
        const t = el.getAttribute('data-map-goto');
        if (placeById.has(t)) opener(t);
        else if (byId.has(t)) select(t, { center: true });
      });
    });
  }
  function openMapPlace(id) {
    renderMapPlace(panelBody, id, openMapPlace);
    panel.classList.add('open');
    animatePanelBody();
  }
  // 示意 2D 下优先走局部图抽屉（容器开局部图、其余开详情，共用一个壳）；其它情况用右侧面板
  function activateMapNode(id) {
    if (!openMapNode(id)) openMapPlace(id);
  }

  /* ---------- 渲染 ---------- */
  function map2dLayerOptions() {
    if (!MAP_LAYOUT) return [];
    const layers = []; const seen = new Set();
    const push = id => { if (id && !seen.has(id)) { seen.add(id); layers.push(id); } };
    // 只收真正的地图层：L1 区域或显式标了 map_layer 的层根；L2 区块的 layer 不进入层下拉
    (MAP_LAYOUT.regions || []).forEach(r => {
      const p = placeById.get(r.layer);
      if (p && (placeLevel(p) === 1 || p.map_layer)) push(r.layer);
    });
    (MAP_LAYOUT.nodes || []).forEach(n => push(n.layer));
    return layers;
  }
  function fillMapLayerOptions(sel) {
    const levels = { all: (D._mapLevels || {}).global };
    ((D._mapLevels || {}).layers || []).forEach(l => { levels[l.id] = l.level; });
    sel.replaceChildren();
    if (mapMode === 'map2d') {
      const avail = new Set(map2dLayerOptions());
      const eff = (map2dLayer === 'all' || avail.has(map2dLayer)) ? map2dLayer : 'all';
      const opts = map2dLayerOptions().map(id => [id, (placeById.get(id) || {}).name || id]);
      opts.push(['all', '全部']);
      opts.forEach(([v, n]) => {
        const o = tplEl('tpl-map-option');
        o.value = v;
        o.textContent = n + (levels[v] ? ` · ${levels[v]}` : '');
        o.selected = v === eff;
        sel.append(o);
      });
      return;
    }
    mapLayerList().forEach(l => {
      const o = tplEl('tpl-map-option');
      o.value = l.id;
      o.textContent = `${l.name}（${l.count}）${l.id !== 'all' && levels[l.id] ? ` · ${levels[l.id]}` : ''}`;
      o.selected = l.id === resolvedMapLayer();
      sel.append(o);
    });
  }
  function fillMapSlice(host) {
    const slices = mapTimeSlices();
    host.replaceChildren();
    if (!slices.length) return;
    const frag = cloneTpl('tpl-map-slice');
    const sel = frag.querySelector('select');
    const eff = (mapSlice === 'all' || slices.some(s => String(s.ch) === mapSlice)) ? mapSlice : 'all';
    sel.querySelector('option').selected = eff === 'all';
    slices.forEach(s => {
      const o = tplEl('tpl-map-option');
      o.value = String(s.ch);
      o.textContent = `第 ${s.ch} 章 · ${s.label || '切片'}`;
      o.selected = eff === String(s.ch);
      sel.append(o);
    });
    host.append(frag);
  }
  function syncMapInspector() {
    const host = document.getElementById('mapInspector');
    if (!host) return;
    if (!mapEditMode || mapMode !== 'map2d' || !MAP_LAYOUT) { host.hidden = true; return; }
    host.hidden = false;
    const region = mapEditRegion
      ? ((mapModel && mapModel.regions) || []).find(r => r.id === mapEditRegion)
      : null;
    const nodeId = region ? null : mapEditSelected;
    const place = nodeId ? placeById.get(nodeId) : null;
    const src = nodeId
      ? ((MAP_LAYOUT && MAP_LAYOUT.nodes) || []).find(n => n.place === nodeId)
      : null;
    const modelNode = nodeId && mapModel && mapModel.nodes
      ? mapModel.nodes.find(n => n.id === nodeId) : null;
    const headB = host.querySelector('.mi-head b');
    const headSpan = host.querySelector('.mi-head span');
    const tip = host.querySelector('.mi-tip');
    if (region) {
      const layerPlace = region.layer ? placeById.get(region.layer) : null;
      const subtree = region.layer ? mapSubtree(region.layer) : new Set();
      const affected = ((mapModel && mapModel.nodes) || []).filter(n => subtree.has(n.id)).length;
      headB.textContent = region.name || (layerPlace && layerPlace.name) || region.id;
      headSpan.textContent = `区块 · L${map2dRegionGeoLevel(region)} · ${region.derived ? '派生' : '手写'}`
        + ` · 影响 ${affected} 个节点 · 拖动移动整块`;
      if (tip) tip.textContent = '拖动区块会同时移动其下节点/手写子区块；保存到本浏览器，导出写回书目录';
    } else {
      headB.textContent = place ? place.name : '未选中节点';
      headSpan.textContent = modelNode
        ? `最终坐标 (${modelNode.x.toFixed(1)}, ${modelNode.y.toFixed(1)}) · 拖拽改坐标`
        : '拖拽改坐标';
      if (tip) tip.textContent = '保存到本浏览器；导出 JSON 用 apply-layout 写回';
    }
    const blockRegion = region || (nodeId ? map2dBlockRegionOf(nodeId) : null);
    const metrics = blockRegion ? map2dBlockMetrics(blockRegion.id) : null;
    const blockBox = document.getElementById('miBlock');
    if (blockBox) {
      if (!metrics || !metrics.bounds) {
        blockBox.hidden = true;
        blockBox.replaceChildren();
      } else {
        const b = metrics.bounds;
        const pct = metrics.area / 100;
        const line1 = document.createElement('div');
        const prefix = region ? '' : `所在区块「${metrics.name}」 · `;
        line1.textContent = `${prefix}范围 x ${b.minX.toFixed(1)}–${b.maxX.toFixed(1)}`
          + ` · y ${b.minY.toFixed(1)}–${b.maxY.toFixed(1)}`
          + ` · 大小 ${b.width.toFixed(1)}×${b.height.toFixed(1)}`
          + ` · 中心 (${b.cx.toFixed(1)}, ${b.cy.toFixed(1)})`
          + ` · 面积 ${metrics.area.toFixed(1)}（画布占比 ${pct.toFixed(1)}%）`;
        const line2 = document.createElement('div');
        if (metrics.overlaps.length) {
          line2.className = 'mi-overlap';
          const top = metrics.overlaps.slice(0, 3)
            .map(o => `${o.name} ${(o.ratio * 100).toFixed(1)}%`).join('、');
          const more = metrics.overlaps.length > 3 ? ` 等 ${metrics.overlaps.length} 个` : '';
          line2.textContent = `与同 level 区块重叠（占较小块）：${top}${more}`;
        } else {
          line2.textContent = '与同 level 区块重叠（占较小块）：无';
        }
        const lines = [line1, line2];
        const status = !region && nodeId ? map2dNodeRegionStatus(nodeId) : null;
        if (status && !status.inside) {
          const line3 = document.createElement('div');
          line3.className = 'mi-overlap';
          line3.textContent = `不在所属区块「${status.regionName}」边界内`
            + `（位置 ${status.x.toFixed(1)}, ${status.y.toFixed(1)}）`;
          lines.push(line3);
        }
        if (metrics.nodeOverlaps && metrics.nodeOverlaps.length) {
          const line4 = document.createElement('div');
          line4.className = 'mi-overlap';
          const top = metrics.nodeOverlaps.slice(0, 3)
            .map(n => n.name).join('、');
          const more = metrics.nodeOverlaps.length > 3 ? ` 等 ${metrics.nodeOverlaps.length} 个` : '';
          line4.textContent = `覆盖了其他分支地点：${top}${more}`;
          lines.push(line4);
        }
        blockBox.replaceChildren(...lines);
        blockBox.hidden = false;
      }
    }
    host.querySelectorAll('.mi-node-only').forEach(el => { el.hidden = !!region; });
    const layerSel = document.getElementById('miLayer');
    layerSel.disabled = !place;
    layerSel.replaceChildren();
    const none = tplEl('tpl-map-option');
    none.value = '';
    none.textContent = '（无）';
    none.selected = !src || !src.layer;
    layerSel.append(none);
    map2dLayerOptions().forEach(id => {
      const o = tplEl('tpl-map-option');
      const p = placeById.get(id);
      o.value = id;
      o.textContent = p ? p.name : id;
      o.selected = !!(src && src.layer === id);
      layerSel.append(o);
    });
    const stampSel = document.getElementById('miStamp');
    stampSel.disabled = !place;
    stampSel.replaceChildren();
    ATLAS_STAMPS.forEach(a => {
      const o = tplEl('tpl-map-option');
      o.value = a.id;
      o.textContent = `${a.id} · ${a.type}`;
      stampSel.append(o);
    });
    document.getElementById('miAttach').disabled = !place;
    document.getElementById('miRemoveStamp').disabled = !place;
  }

  function updateMapEditButtons() {
    const can2d = mapMode === 'map2d' && !!MAP_LAYOUT;
    const persist = document.getElementById('mapEditPersist');
    if (persist) persist.disabled = !(can2d && mapEditMode && mapDirty);
    const save = document.getElementById('mapEditSave');
    // 导出随时可用，只有保存到浏览器需要先进编排
    if (save) save.disabled = !can2d;
  }

  function setMapDirty(v) {
    mapDirty = v;
    updateMapEditButtons();
  }

  function refreshMapInspector() {
    syncMapInspector();
  }

  function bindMapInspector() {
    const layerSel = document.getElementById('miLayer');
    if (!layerSel) return;
    layerSel.addEventListener('change', () => {
      const src = ((MAP_LAYOUT || {}).nodes || []).find(n => n.place === mapEditSelected);
      if (!src) return;
      src.layer = layerSel.value || null;
      setMapDirty(true);
      mapModel = computeMapModel();
      drawMap();
    });
    const attach = document.getElementById('miAttach');
    if (attach) attach.addEventListener('click', () => {
      const assetId = document.getElementById('miStamp').value;
      const asset = ATLAS_STAMP_BY_ID[assetId];
      if (!asset || !MAP_LAYOUT || !mapEditSelected) return;
      const src = (MAP_LAYOUT.nodes || []).find(n => n.place === mapEditSelected);
      if (src) delete src.stamp;          // 显式指定后不再走自动兜底
      if (!MAP_LAYOUT.atlas) MAP_LAYOUT.atlas = ATLAS;
      if (!ATLAS.stamps) ATLAS.stamps = [];
      ATLAS.stamps.push({
        asset: assetId, attach: mapEditSelected,
        w: atlasStampDefaultW(asset),
        markerOffset: asset.type === 'architecture' ? 2.2 : undefined
      });
      setMapDirty(true);
      drawMap();
    });
    const remove = document.getElementById('miRemoveStamp');
    if (remove) remove.addEventListener('click', () => {
      if (!mapEditSelected) return;
      const keep = (ATLAS.stamps || []).filter(s => s.attach !== mapEditSelected);
      ATLAS.stamps = keep;
      if (MAP_LAYOUT.atlas) MAP_LAYOUT.atlas.stamps = keep;
      // 只删显式条目会回落到自动素材，所以显式关掉这个点的兜底
      const src = (MAP_LAYOUT.nodes || []).find(n => n.place === mapEditSelected);
      if (src) src.stamp = false;
      setMapDirty(true);
      drawMap();
    });
  }

  function applyMapLayerValue(value) {
    if (mapMode === 'map2d') map2dLayer = value; else mapLayer = value;
    renderMap();
  }

  /* ---------- 地图全屏模式：原生系统全屏尽力而为 + CSS 页面内全屏兜底 ---------- */
  let mapFsListenersBound = false;
  let mapFsPushedHistory = false;
  let mapFsSavedOverflow = null;

  function nativeFsElement() {
    return document.fullscreenElement || document.webkitFullscreenElement || null;
  }
  function mapFsScrollLock(on) {
    if (!document.body || !document.body.style) return;
    if (on) {
      if (mapFsSavedOverflow === null) mapFsSavedOverflow = document.body.style.overflow || '';
      document.body.style.overflow = 'hidden';
    } else if (mapFsSavedOverflow !== null) {
      document.body.style.overflow = mapFsSavedOverflow;
      mapFsSavedOverflow = null;
    }
  }
  function requestNativeMapFs() {
    const el = document.documentElement;
    if (!el) return;
    const req = el.requestFullscreen || el.webkitRequestFullscreen;
    if (!req) return;
    try {
      const p = req.call(el);
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) { /* 不支持或被拒绝时保留页面内 CSS 全屏 */ }
  }
  function exitNativeMapFs() {
    if (!nativeFsElement()) return;
    const ex = document.exitFullscreen || document.webkitExitFullscreen;
    if (!ex) return;
    try {
      const p = ex.call(document);
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch (e) { /* 原生全屏已退出 */ }
  }
  function syncMapFsUI() {
    if (!document.body) return;
    document.body.classList.toggle('map-fs-on', mapFsOn);
    const ui = document.getElementById('mapFsUi');
    if (!ui) return;
    ui.hidden = !mapFsOn;
    if (!mapFsOn) {
      const panel = document.getElementById('mapFsPanel');
      if (panel) panel.hidden = true;
      const btn = ui.querySelector('[data-map-fs-panel]');
      if (btn) btn.setAttribute('aria-expanded', 'false');
    }
    const polT = document.getElementById('mapFsPolToggle');
    if (polT) polT.checked = mapPoliticalOn;
  }
  function enterMapFullscreen() {
    if (mapFsOn || curView !== 'map') return;
    bindMapFsGlobalListeners();
    mapFsOn = true;
    mapFsScrollLock(true);
    syncMapFsUI();
    // 100% 全览进全屏走 mapFit 的顶部安全区居中（避开浮条）；已手动放大（如 144%）保持当前中心与倍率
    const relZ = mapView.fitKx ? mapView.kx / mapView.fitKx : 1;
    mapResize(Math.abs(relZ - 1) > 0.01);
    requestNativeMapFs();
    if (!mapFsPushedHistory && typeof history !== 'undefined' && history.pushState) {
      try {
        history.pushState({ __atlasMapFs: 1 }, '');
        mapFsPushedHistory = true;
      } catch (e) { /* file:// 或受限环境忽略 */ }
    }
  }
  function exitMapFullscreen(opts) {
    const o = opts || {};
    if (!mapFsOn) return;
    mapFsOn = false;
    mapFsScrollLock(false);
    syncMapFsUI();
    if (!o.fromNativeEvent) exitNativeMapFs();
    const needBack = mapFsPushedHistory && !o.fromPopstate && !o.fromViewSwitch;
    mapFsPushedHistory = false;
    if (needBack && typeof history !== 'undefined' && history.back) {
      try { history.back(); } catch (e) { /* 历史栈不可回退时忽略 */ }
    }
    if (curView === 'map') mapResize(true);
  }
  function bindMapFsGlobalListeners() {
    if (mapFsListenersBound) return;
    mapFsListenersBound = true;
    const onFsChange = () => {
      if (mapFsOn && !nativeFsElement()) exitMapFullscreen({ fromNativeEvent: true });
    };
    document.addEventListener('fullscreenchange', onFsChange);
    document.addEventListener('webkitfullscreenchange', onFsChange);
    window.addEventListener('popstate', () => {
      if (mapFsOn) exitMapFullscreen({ fromPopstate: true });
    });
    // 捕获阶段先于 document 冒泡上的抽屉 Esc 执行：抽屉开着先放行关抽屉，抽屉已关才退全屏
    window.addEventListener('keydown', e => {
      if (e.key !== 'Escape' || !mapFsOn) return;
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (typeof mapDetailOpen === 'function' && mapDetailOpen()) return;
      exitMapFullscreen();
      e.preventDefault();
    }, true);
  }

  function renderMap() {
    const wrap = views.map;
    if (!wrap) return;
    if (mapEditMode && !mapEditSelected && !mapEditRegion && MAP_LAYOUT) {
      const first = (MAP_LAYOUT.nodes || []).find(n => placeById.has(n.place));
      mapEditSelected = first ? first.place : null;
    }
    wrap.replaceChildren(cloneTpl('tpl-map-page'));
    syncMapFsUI();
    wrap.querySelectorAll('[data-map-mode]').forEach(b => {
      b.classList.toggle('on', b.dataset.mapMode === mapMode);
    });
    fillMapLayerOptions(document.getElementById('mapLayerSel'));
    const fsLayerSel = wrap.querySelector('.map-fs-layer-sel');
    if (fsLayerSel) {
      fillMapLayerOptions(fsLayerSel);
      fsLayerSel.addEventListener('change', () => applyMapLayerValue(fsLayerSel.value));
    }
    wrap.querySelectorAll('[data-map-fs-enter]').forEach(b => b.addEventListener('click', enterMapFullscreen));
    wrap.querySelectorAll('[data-map-fs-exit]').forEach(b => b.addEventListener('click', () => exitMapFullscreen()));
    const fsPanelBtn = wrap.querySelector('[data-map-fs-panel]');
    if (fsPanelBtn) fsPanelBtn.addEventListener('click', () => {
      const panel = document.getElementById('mapFsPanel');
      if (!panel) return;
      panel.hidden = !panel.hidden;
      fsPanelBtn.setAttribute('aria-expanded', panel.hidden ? 'false' : 'true');
    });
    const fsPolWrap = document.getElementById('mapFsPolWrap');
    const fsPolToggle = document.getElementById('mapFsPolToggle');
    if (fsPolWrap && fsPolToggle) {
      fsPolWrap.hidden = !(MAP_LAYOUT && (MAP_LAYOUT.political_regions || []).length) || mapMode !== 'map2d';
      fsPolToggle.checked = mapPoliticalOn;
      fsPolToggle.onchange = () => { mapPoliticalOn = fsPolToggle.checked; drawMap(); };
    }
    fillMapSlice(wrap.querySelector('.map-slice'));
    const toggleBtn = document.getElementById('mapEditToggle');
    if (mapEditMode) toggleBtn.classList.add('on');
    toggleBtn.disabled = !(mapMode === 'map2d' && MAP_LAYOUT);
    updateMapEditButtons();
    syncMapInspector();

    wrap.querySelectorAll('[data-map-mode]').forEach(b => b.addEventListener('click', () => {
      mapMode = b.dataset.mapMode;
      if (mapMode !== 'map2d') mapEditMode = false;
      renderMap();
    }));
    const sel = document.getElementById('mapLayerSel');
    sel.addEventListener('change', () => applyMapLayerValue(sel.value));
    const sliceSel = document.getElementById('mapSliceSel');
    if (sliceSel) sliceSel.addEventListener('change', () => {
      mapSlice = sliceSel.value;
      renderMap();
    });
    const editToggle = document.getElementById('mapEditToggle');
    if (editToggle) editToggle.addEventListener('click', () => {
      mapEditMode = !mapEditMode;
      if (!mapEditMode) { mapEditSelected = null; mapEditRegion = null; mapHoverRegion = null; mapHoverPolitical = null; }
      renderMap();
    });
    const editSave = document.getElementById('mapEditSave');
    if (editSave) editSave.addEventListener('click', () => {
      if (mapEditMode && mapModel && bakeResolvedLayout()) setMapDirty(true);
      const layout = (MAP_LAYOUT || D.map_layout || {});
      const exported = {
        mode: layout.mode || 'schematic',
        canvas: layout.canvas || [100, 100],
        note: layout.note || '示意坐标、非经纬度，0–100 归一化生成画布；仅作叙事导航，节点位置不代表原文方位与精确比例',
        nodes: layout.nodes || [],
        regions: layout.regions || [],
        routes: layout.routes || [],
        terrain: layout.terrain || {},
        atlas: layout.atlas || {},
        political_regions: layout.political_regions || [],
        time_slices: layout.time_slices || []
      };
      // 编排把坐标拖出 0–100 后自动带 free 标记，apply-layout 与 audit 据此放宽坐标范围检查
      if (layout.canvasMode === 'free' || map2dLayoutOutside(layout)) exported.canvasMode = 'free';
      const payload = {
        schema: 'novel-atlas/map-layout',
        title: D.meta.title,
        exported_at: new Date().toISOString(),
        note: '节点坐标为示意布局（已含渲染避让/收拢后的最终坐标）；可用 atlas_map.py apply-layout 写回 atlas/spatial.json 与源 spatial.json',
        map_layout: exported
      };
      downloadBlobFile(`${(D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_')}-map-layout.json`,
        new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }));
      mapDirty = false;
      renderMap();
    });
    const editPersist = document.getElementById('mapEditPersist');
    if (editPersist) editPersist.addEventListener('click', () => {
      if (!mapEditMode || !MAP_LAYOUT) return;
      if (mapModel && bakeResolvedLayout()) mapDirty = true;
      if (!mapSaveLocalLayout()) {
        alert('保存失败：浏览器不允许写入本地存储（可用导出 JSON 代替）。');
        return;
      }
      setMapDirty(false);
      const tip = document.querySelector('#mapInspector .mi-tip');
      if (tip) tip.textContent = '已保存到本浏览器；刷新后仍保留';
    });
    const editReset = document.getElementById('mapEditReset');
    if (editReset) editReset.addEventListener('click', () => {
      const hasLocal = mapHasSavedLayout();
      if ((mapDirty || hasLocal) && !confirm(hasLocal
        ? '放弃本轮拖动并清除本浏览器保存的编排，重新载入？'
        : '放弃本轮拖动并重新载入？')) return;
      mapClearLocalLayout();
      location.reload();
    });
    bindMapInspector();
    document.querySelectorAll('[data-zoom]').forEach(b => b.addEventListener('click', () => {
      const act = b.dataset.zoom;
      if (act === 'in') zoomBy(1.25);
      else if (act === 'out') zoomBy(0.8);
      else if (act === 'reset') { mapFit(); drawMap(); }
      else {
        // 100% = 当前视图的适配比例；单层视图的适配点不是 (0,0)，必须走 mapFit。
        mapFit();
        drawMap();
      }
    }));

    document.querySelectorAll('[data-map-export]').forEach(b => b.addEventListener('click', () => {
      const c = document.getElementById('mapCanvas');
      if (!c) return;
      const title = (D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_');
      if (b.dataset.mapExport === 'png') {
        const a = document.createElement('a');
        a.href = c.toDataURL('image/png');
        a.download = `${title}-${mapMode}.png`;
        a.click();
        return;
      }
      const png = c.toDataURL('image/png');
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${c.width}" height="${c.height}" viewBox="0 0 ${c.width} ${c.height}"><image href="${png}" width="${c.width}" height="${c.height}"/></svg>`;
      downloadBlobFile(`${title}-${mapMode}.svg`, new Blob([svg], { type: 'image/svg+xml' }));
    }));

    mapModel = computeMapModel();
    if (mapMode === 'map2d' && map2dLayer !== 'all' && !map2dLayerOptions().includes(map2dLayer)) {
      map2dLayer = 'all';
      mapModel = computeMapModel();
    }
    if (mapMode === 'map2d' && mapSlice !== 'all' && !mapTimeSlices().some(s => String(s.ch) === mapSlice)) {
      mapSlice = 'all';
      mapModel = computeMapModel();
    }
    mapHoverNode = null; mapHoverEdge = null; mapHoverRegion = null; mapHoverPolitical = null;
    mapDragNode = null; mapDragRegion = null; mapDragStart = null;
    if (mapEditMode && bakeResolvedLayout()) setMapDirty(true);

    const note = document.getElementById('mapNote');
    const fallback = document.getElementById('mapFallback');
    const legend = document.getElementById('mapLegend');
    const tray = document.getElementById('mapTray');
    const trayHead = document.getElementById('mapTrayHead');
    const trayBody = document.getElementById('mapTrayBody');
    const footer = document.getElementById('mapFooter');

    if (mapModel.fallback) {
      const is2d = mapMode === 'map2d';
      note.textContent = is2d
        ? `地图 ${((D._mapLevels || {}).global || 'M1')} · 示意布局，不是精确经纬度；节点位置用于叙事导航`
        : `地图 ${((D._mapLevels || {}).global || 'M1')} · 归属/拓扑关系图 · 节点位置仅用于避让`;
      fallback.hidden = false;
      fallback.replaceChildren();
      const card = tplEl('tpl-map-fallback');
      card.querySelector('.fb-title').textContent = is2d ? '未提供示意布局' : '证据不足，已回退';
      card.querySelector('.fb-body').textContent = mapModel.fallback.reason;
      fallback.append(card);
      card.querySelector('#mapFallbackBtn').addEventListener('click', () => { mapMode = 'topo'; renderMap(); });
      legend.replaceChildren();
      tray.hidden = true;
      footer.replaceChildren(cloneTpl('tpl-map-footer-fallback'));
      return;
    }

    if (!mapModel.nodes.length && !(mapModel.regions && mapModel.regions.length)) {
      note.textContent = mapMode === 'map2d'
        ? '示意布局，不是精确经纬度；当前进度下没有可见地点'
        : '归属/拓扑关系图 · 当前进度下没有可见地点';
      fallback.hidden = false;
      fallback.replaceChildren(cloneTpl('tpl-map-fallback-empty'));
      legend.replaceChildren();
      tray.hidden = true;
      footer.replaceChildren();
      return;
    }

    if (mapMode === 'map2d') {
      const ml = D._mapLevels || {};
      const layer = (ml.layers || []).find(x => x.id === map2dLayer);
      const slice = activeMapSlice();
      note.textContent = `地图 ${ml.global || 'M1'}${layer ? ` · ${layer.name} ${layer.level}` : ''}${slice ? ` · ${slice.label || '时态切片'}（第 ${slice.ch} 章）` : ''} · 示意布局，不是精确经纬度；节点位置用于叙事导航${mapRestoredLocal ? ' · 已恢复本浏览器保存的编排' : ''}${mapEditMode ? ' · 编排模式：拖拽节点或区块，保存/导出' : ''}`;
      // 图例直接画在 canvas 上（见 drawMap2dLegend），DOM 图例留空并隐藏，避免空纸卡残留
      legend.replaceChildren();
      legend.style.display = 'none';
      footer.replaceChildren(cloneTpl('tpl-map-footer-2d'));
      footer.querySelector('.map-help-desk').textContent =
        `滚轮缩放 · 右键/单指拖拽平移 · 点节点看详情${mapEditMode ? ' · 拖拽节点或区块改位置' : ''}`;
      footer.querySelector('.map-help-touch').textContent =
        `双指缩放 · 单指平移 · 轻点看详情${mapEditMode ? ' · 单指拖节点/区块改位置' : ''}`;
      footer.querySelector('.map-level').textContent =
        `地图证据等级 ${ml.global || 'M1'} · ${ml.reason || ''}`;
    } else if (mapMode === 'topo') {
      note.textContent = '归属/拓扑关系图 · 节点位置仅用于避让，不代表原文方位';
      legend.style.display = '';
      const lf = cloneTpl('tpl-map-legend-topo');
      lf.querySelector('.dot').style.background = PALETTE[0];
      legend.replaceChildren(lf);
      footer.replaceChildren(cloneTpl('tpl-map-footer-topo'));
    } else {
      note.textContent = '示意坐标，非真实经纬度；局部位置不可精确到里';
      legend.style.display = '';
      legend.replaceChildren(cloneTpl('tpl-map-legend-m2'));
      const s = mapModel.sat;
      const ff = cloneTpl('tpl-map-footer-m2');
      ff.querySelector('.sat-dir').textContent = `方向 ${s.direction}`;
      ff.querySelector('.sat-dist').textContent = `距离 ${s.distance}`;
      ff.querySelector('.sat-region').textContent = `区域 ${s.region}`;
      footer.replaceChildren(ff);
    }

    // 方位未知托盘
    if (mapMode === 'm2' && mapModel.unknown.length) {
      tray.hidden = false;
      const head = cloneTpl('tpl-map-tray-head');
      head.querySelector('.map-tray-note').textContent =
        ` · ${mapModel.unknown.length} 个节点无方向/距离证据，不进入四象限`;
      trayHead.replaceChildren(head);
      const chips = document.createDocumentFragment();
      mapModel.unknown.forEach(n => {
        const b = tplEl('tpl-map-tray-chip');
        b.dataset.mapGoto = n.id;
        b.textContent = n.name;
        chips.append(b);
      });
      trayBody.replaceChildren(chips);
      trayBody.querySelectorAll('[data-map-goto]').forEach(el => {
        el.addEventListener('click', () => openMapPlace(el.dataset.mapGoto));
      });
    } else {
      tray.hidden = true;
    }

    const polWrap = document.getElementById('mapPoliticalWrap');
    const polToggle = document.getElementById('mapPoliticalToggle');
    if (polWrap && polToggle) {
      const has = !!(MAP_LAYOUT && (MAP_LAYOUT.political_regions || []).length);
      polWrap.hidden = !has || mapMode !== 'map2d';
      polToggle.checked = mapPoliticalOn;
      polToggle.onchange = () => {
        mapPoliticalOn = polToggle.checked;
        drawMap();
      };
    }

    bindMapDetailKeys();
    mapBindCanvas();
    mapResize(false);
  }

  function mapSyncCanvasBacking(canvas, stage) {
    const rect = stage.getBoundingClientRect();
    canvas.width = rect.width * DPR;
    canvas.height = rect.height * DPR;
    canvas.style.width = rect.width + 'px';
    canvas.style.height = rect.height + 'px';
    return rect;
  }
  function mapRefitIfOutside() {
    if (!map2dContentOutside(mapModel)) return;
    const stage = document.getElementById('mapStage');
    const canvas = document.getElementById('mapCanvas');
    if (!stage) return;
    mapSyncCompactStageHeight(stage);
    if (canvas) mapSyncCanvasBacking(canvas, stage);
    mapFit();
  }
  // 编排中拖节点/区块落定：松手与双指第二指落下共用同一入口（不回弹、不触发打开详情）
  function mapSettleEditDrag() {
    if (!mapDragStart) return false;
    const st = mapDragStart;
    mapEdgePanStop();
    mapDragNode = null; mapDragRegion = null; mapDragStart = null;
    mapEditSelected = st.nodeId || null;
    mapEditRegion = st.regionId || null;
    mapModel = computeMapModel();
    if (bakeResolvedLayout()) setMapDirty(true);
    refreshMapInspector();
    mapRefitIfOutside();
    drawMap();
    return true;
  }
  function mapResize(preserveView) {
    const canvas = document.getElementById('mapCanvas');
    const stage = document.getElementById('mapStage');
    if (!canvas || !stage) return;
    mapSyncCompactStageHeight(stage);
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    mapSyncCanvasBacking(canvas, stage);
    const old = preserveView && mapView.vw && mapView.vh
      ? {
        kx: mapView.kx, ky: mapView.ky, x: mapView.x, y: mapView.y,
        fitKx: mapView.fitKx, fitKy: mapView.fitKy, vw: mapView.vw, vh: mapView.vh
      }
      : null;
    mapFit();
    if (old) {
      // 窗口尺寸变化时保留当前缩放层级与画布中心对应的世界坐标；紧凑舞台保持单一倍率以维持 kx=ky
      const wx = (old.vw / 2 - old.x) / (old.kx || 1);
      const wy = (old.vh / 2 - old.y) / (old.ky || 1);
      if (mapCompactStage() || mapFsOn) {
        const z = old.fitKx ? old.kx / old.fitKx : 1;
        mapView.kx = mapView.ky = mapView.k = (mapView.fitKx || 1) * z;
      } else {
        const zx = old.fitKx ? old.kx / old.fitKx : 1;
        const zy = old.fitKy ? old.ky / old.fitKy : 1;
        mapView.kx = (mapView.fitKx || 1) * zx;
        mapView.ky = (mapView.fitKy || 1) * zy;
        mapView.k = Math.min(mapView.kx, mapView.ky);
      }
      mapView.x = rect.width / 2 - wx * mapView.kx;
      mapView.y = rect.height / 2 - wy * mapView.ky;
    }
    mapView.vw = rect.width;
    mapView.vh = rect.height;
    if (Number.isFinite(bootZoomPending) && bootZoomPending > 0) {
      const z = bootZoomPending;
      bootZoomPending = 0;
      zoomBy(z);
      return;
    }
    drawMap();
  }

  const mapPointer = { x: 0, y: 0 };
  function mapEndDrag(canvas, pointerId, clientX, clientY) {
    canvas.classList.remove('dragging');
    try { canvas.releasePointerCapture(pointerId); } catch (err) { /* 指针已释放 */ }
    if (curView === 'map') {
      const rect = canvas.getBoundingClientRect();
      const mx = clientX - rect.left, my = clientY - rect.top;
      mapHoverNode = mapPickNode(mx, my);
      mapHoverEdge = mapHoverNode ? null : mapPickEdge(mx, my);
      mapHoverPolitical = (!mapHoverNode && !mapHoverEdge && !mapEditMode) ? mapPoliticalAt(mx, my) : null;
      mapHoverRegion = (!mapHoverNode && !mapHoverEdge && !mapHoverPolitical) ? mapPickRegion(mx, my) : null;
      canvas.style.cursor = (mapHoverNode || mapHoverEdge || mapHoverPolitical) ? 'pointer'
        : (mapHoverRegion ? (mapEditMode ? 'move' : 'pointer') : 'grab');
    }
  }
  function mapBindCanvas() {
    const canvas = document.getElementById('mapCanvas');
    if (!canvas) return;
    // 手势状态随画布 DOM 生命周期：renderMap 重建画布时自然销毁，不挂 window 监听避免叠加
    const activePointers = new Map();   // 非鼠标 pointerId → { x, y }（client 坐标）
    let pinch = null;                   // { mx, my, d } 画布局部中点与指距；非 null 表示双指会话未完全结束
    let pressStart = null;              // 本次单指按下的 client 坐标（算轻点总位移阈值）

    const localXY = (cx, cy) => {
      const rect = canvas.getBoundingClientRect();
      return { x: cx - rect.left, y: cy - rect.top };
    };
    const pinchStateFromPointers = () => {
      const pts = [...activePointers.values()];
      const a = localXY(pts[0].x, pts[0].y), b = localXY(pts[1].x, pts[1].y);
      return { mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) || 1 };
    };
    const resetSingleGesture = () => {
      mapDragNode = null; mapDragRegion = null; mapDragStart = null;
      mapPanning = false; mapLast = null; mapPressNode = null;
    };
    const clearMapHover = () => {
      mapHoverNode = null; mapHoverEdge = null; mapHoverPolitical = null; mapHoverRegion = null;
    };

    canvas.onpointerdown = e => {
      const mouse = e.pointerType === 'mouse';
      // 桌面右键拖拽平移，左键点选/编辑拖拽；移动端单指平移/拖区块、双指缩放、轻点看详情。
      if (mouse && e.button !== 0 && e.button !== 2) return;
      e.preventDefault();
      if (!mouse) activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器忽略 */ }

      // 第二根或更多手指落下：编排拖动先落定，进入双指缩放/平移直到全部手指抬起
      if (!mouse && activePointers.size >= 2) {
        mapEdgePanStop();
        if (mapDragStart && mapEditMode) mapSettleEditDrag();
        resetSingleGesture();
        clearMapHover();
        mapMoved = true;
        pinch = pinchStateFromPointers();
        canvas.classList.add('dragging');
        drawMap();
        return;
      }

      const rect = canvas.getBoundingClientRect();
      const px = e.clientX - rect.left, py = e.clientY - rect.top;
      mapPointer.x = px; mapPointer.y = py;
      const n = mapPickNode(px, py);
      mapPressNode = mouse && e.button === 2 ? null : n;
      mapMoved = false;
      pressStart = { x: e.clientX, y: e.clientY };
      mapLast = { x: e.clientX, y: e.clientY };
      mapDragRegion = null;
      mapDragStart = null;
      if (mouse && e.button === 2) {
        mapDragNode = null;
        mapPanning = true;
      } else {
        mapDragNode = (mapEditMode && n) ? n : null;
        mapPanning = !mapDragNode;
        if (mapEditMode && !mapDragNode) {
          const region = mapPickRegion(px, py);
          if (region) {
            mapDragRegion = region;
            mapPanning = false;
            mapDragStart = mapBeginBlockDrag(px, py, null, region);
          }
        } else if (mapDragNode) {
          mapDragStart = mapBeginBlockDrag(px, py, mapDragNode, null);
        }
        if (mapDragStart) {
          mapDragPointer = { x: px, y: py };
          mapEdgePanStart();
        }
      }
      canvas.classList.add('dragging');
    };
    canvas.onpointermove = e => {
      if (curView !== 'map') return;
      const mouse = e.pointerType === 'mouse';
      if (!mouse && activePointers.has(e.pointerId)) {
        activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      }
      if (pinch && activePointers.size >= 2) {
        const pts = [...activePointers.values()];
        const a = localXY(pts[0].x, pts[0].y), b = localXY(pts[1].x, pts[1].y);
        pinch = mapPinchStep(pinch, a.x, a.y, b.x, b.y);
        mapMoved = true;
        clearMapHover();
        canvas.style.cursor = 'grabbing';
        drawMap();
        return;
      }
      if (!mouse && activePointers.size >= 2) return;

      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      if (mapDragStart) {
        if (!mapEditMode) return;
        if (pressStart && Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) > (mouse ? 3 : 10)) mapMoved = true;
        mapDragPointer = { x: mx, y: my };
        mapApplyBlockDrag(mx, my);
        drawMap();
        return;
      }
      if (mapPanning && mapLast) {
        const dx = e.clientX - mapLast.x, dy = e.clientY - mapLast.y;
        if (!mapMoved) {
          const fromStart = pressStart ? Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) : Math.hypot(dx, dy);
          // 触屏轻点 slop=10px（对齐图谱），鼠标 3px；子阈值更新 mapLast 防跨阈值首步跳变
          if (fromStart < (mouse ? 3 : 10)) {
            mapLast = { x: e.clientX, y: e.clientY };
            return;
          }
          mapMoved = true;
        }
        mapView.x += dx;
        mapView.y += dy;
        mapLast = { x: e.clientX, y: e.clientY };
        mapPointer.x = mx; mapPointer.y = my;
        canvas.style.cursor = 'grabbing';
        drawMap();
        return;
      }
      mapPointer.x = mx; mapPointer.y = my;
      mapHoverNode = mapPickNode(mx, my);
      mapHoverEdge = mapHoverNode ? null : mapPickEdge(mx, my);
      mapHoverPolitical = (!mapHoverNode && !mapHoverEdge && !mapEditMode) ? mapPoliticalAt(mx, my) : null;
      mapHoverRegion = (!mapHoverNode && !mapHoverEdge && !mapHoverPolitical) ? mapPickRegion(mx, my) : null;
      canvas.style.cursor = (mapHoverNode || mapHoverEdge || mapHoverPolitical) ? 'pointer'
        : (mapHoverRegion ? (mapEditMode ? 'move' : 'pointer') : 'grab');
      drawMap();
    };
    // 双指会话收尾：>=2 指重锚 pinch，=1 指转单指续移（不跳、不触发轻点），=0 指彻底清状态
    function finishPinchSession(canvas, e) {
      mapEdgePanStop();
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
      clearMapHover();
      if (activePointers.size >= 2) {
        pinch = pinchStateFromPointers();
        mapMoved = true;
        clearMapHover();
        canvas.classList.add('dragging');
        drawMap();
        return true;
      }
      pinch = null;
      resetSingleGesture();
      if (activePointers.size === 1) {
        const [p] = [...activePointers.values()];
        mapPanning = true; mapMoved = true;
        mapLast = { x: p.x, y: p.y };
        pressStart = { x: p.x, y: p.y };
        canvas.classList.add('dragging');
      } else {
        mapMoved = false; pressStart = null;
        clearMapHover();
      }
      drawMap();
      return true;
    }
    canvas.onpointerup = e => {
      const mouse = e.pointerType === 'mouse';
      if (!mouse) activePointers.delete(e.pointerId);
      if (pinch) { finishPinchSession(canvas, e); return; }
      if (mapDragStart) {
        mapSettleEditDrag();
      } else if (mapPanning && !mapMoved) {
        const rect = canvas.getBoundingClientRect();
        const mx = e.clientX - rect.left, my = e.clientY - rect.top;
        const pol = mapPressNode ? null : mapPoliticalAt(mx, my);
        if (pol) {
          const org = byId.get(pol.org);
          if (org) renderLite(org, { places: (pol.places || []).filter(pid => placeById.has(pid)) });
        } else if (mapPressNode) {
          activateMapNode(mapPressNode.id);
        } else if (!mapEditMode) {
          const region = mapPickRegion(mx, my);
          const place = region ? map2dRegionPlace(region) : null;
          if (place) openMapDetail(place.id);
        }
      }
      mapDragNode = null; mapDragRegion = null; mapDragStart = null;
      mapPanning = false; mapLast = null; mapPressNode = null;
      pressStart = null;
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
    };
    canvas.onpointercancel = e => {
      const mouse = e.pointerType === 'mouse';
      if (!mouse) activePointers.delete(e.pointerId);
      if (pinch) { finishPinchSession(canvas, e); return; }
      mapEdgePanStop();
      resetSingleGesture();
      pressStart = null;
      mapEndDrag(canvas, e.pointerId, e.clientX, e.clientY);
    };
    canvas.oncontextmenu = e => e.preventDefault();
    canvas.onwheel = e => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      zoomMapBy(e.deltaY < 0 ? 1.1 : 0.9, mx, my);
      drawMap();
    };
  }

  window.addEventListener('resize', () => { if (curView === 'map') mapResize(true); });

  // 调试/验收桥：只读暴露模型、统计与画布，不参与界面交互
  window.__atlasMap = {
    getModel: () => mapModel,
    getView: () => ({ ...mapView }),
    stats: () => (mapModel && mapModel._stats) || null,
    canvas: () => document.getElementById('mapCanvas'),
    set2dLayer: l => { map2dLayer = l; renderMap(); },
    setMode: m => { mapMode = m; renderMap(); },
    // 局部图抽屉
    openDetail: id => mapDetailJump(id),
    closeDetail: () => closeMapDetail(),
    getDetail: () => mapDetailModel,
    getDetailState: () => ({ stack: mapDetailStack.slice(), info: mapDetailInfoId })
  };



/* Novel Atlas viewer · 局部图（双尺度的第二尺度）
   职责：buildDetailModel / drawDetailMap / 抽屉壳 / 下钻与返回 / 主图定位
   主图看关系，局部图看下辖：只处理容器的直接子地点，不加载 stamp，像素场分地盘 + 几何符号 + 名字。 */

  let mapDetailStack = [];       // 抽屉里面包屑的地点 id，从外到内；栈顶是正在展示的
  let mapDetailModel = null;     // 栈顶的局部图模型
  let mapDetailInfoId = null;    // 抽屉正在显示某个地点的详情（而不是局部图）时的 id
  let mapDetailHover = null;     // 局部图里悬停/聚焦的子地点 id

  function atlasDetailView() {
    const raw = ATLAS.detailView;
    const d = raw && typeof raw === 'object' ? raw : {};
    return {
      enabled: d.enabled !== false,
      mode: d.mode === 'list' ? 'list' : 'pixel-field',
      grid: Math.max(48, Math.min(240, Math.round(atlasNum(d.grid, 120)))),
      // 从主图进来之后最多还能在抽屉里下钻几层；L4 本来就不提供下钻
      maxDepth: Math.max(1, Math.min(4, Math.floor(atlasNum(d.maxDepth, 4))))
    };
  }

  /* ---------- 模型 ---------- */
  // 局部图有自己的 0–100 正方形画布。主图纵向被压到约 1/3，换算时把 y 拉回视觉比例。
  const DETAIL_SPREAD = 30;      // 子地点离画布中心最远多少（局部单位）
  const DETAIL_SCALE_CAP = 14;   // 主图上的坐标差放大到局部画布时的倍数上限
  const DETAIL_MIN_GAP = 13;     // 两个子地点的符号+名字之间至少隔这么远

  function atlasDetailEllipse(cx, cy, rx, ry, n = 40) {
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = Math.PI * 2 * i / n;
      out.push([cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]);
    }
    return out;
  }

  // 均匀铺开：少量用固定阵型，多的用向日葵排布（黄金角，确定性的，没有随机种子）
  function atlasDetailUniform(n) {
    const fixed = {
      2: [[-19, 0], [19, 0]],
      3: [[0, -20], [-19, 13], [19, 13]],
      4: [[-18, -17], [18, -17], [-18, 17], [18, 17]],
      5: [[0, -24], [-23, -6], [23, -6], [-14, 21], [14, 21]],
      6: [[-22, -15], [0, -19], [22, -15], [-22, 15], [0, 19], [22, 15]]
    };
    if (fixed[n]) return fixed[n].map(([x, y]) => [50 + x, 50 + y]);
    const GOLD = Math.PI * (3 - Math.sqrt(5)), R = 36;
    return Array.from({ length: n }, (_, i) => {
      const r = R * Math.sqrt((i + 0.6) / n), a = i * GOLD;
      return [50 + Math.cos(a) * r, 50 + Math.sin(a) * r];
    });
  }

  // 符号碰撞：两两推开到至少 minDist，并留在父级轮廓里。建模型时一次算定，不是逐帧避让。
  function atlasDetailRelax(pts, minDist, radii) {
    for (let pass = 0; pass < 40; pass++) {
      let moved = false;
      for (let i = 0; i < pts.length; i++) {
        for (let j = i + 1; j < pts.length; j++) {
          const a = pts[i], b = pts[j];
          let dx = b.lx - a.lx, dy = b.ly - a.ly;
          let d = Math.hypot(dx, dy);
          if (d >= minDist) continue;
          if (d < 1e-6) { dx = 1; dy = (atlasHash(a.id) % 7) - 3; d = Math.hypot(dx, dy); }
          const push = (minDist - d) / 2 / d;
          a.lx -= dx * push; a.ly -= dy * push;
          b.lx += dx * push; b.ly += dy * push;
          moved = true;
        }
      }
      pts.forEach(p => {
        const dx = p.lx - 50, dy = p.ly - 50;
        const q = Math.hypot(dx / radii[0], dy / radii[1]);
        if (q > 1) { p.lx = 50 + dx / q; p.ly = 50 + dy / q; }
      });
      if (!moved) break;
    }
  }

  // 核的权重（占地盘大小）：rank1 1.3 / rank3 0.85；attrs.extent 可顶替，权重下限 0.8。
  function atlasDetailWeight(kid) {
    const ext = kid.ref && kid.ref.attrs && kid.ref.attrs.extent;
    let w = kid.rank === 1 ? 1.3 : (kid.rank === 3 ? 0.85 : 1);
    if (typeof ext === 'number' && ext > 0) w = 0.5 + 0.5 * Math.sqrt(ext);
    return Math.max(0.8, Math.min(2.5, w));
  }

  // 抽屉里还能不能继续往下展开：有下辖，且不是 L4（L4 只打开详情）
  function atlasDetailDrillable(place) {
    return !!place && placeLevel(place) <= 3 && (placeChildren.get(place.id) || []).length > 0;
  }

  /** 局部图模型：只取容器的直接子地点。coordinates 有坐标按坐标（无坐标进未定位）；
      uniform 无坐标或全挤一点时均匀铺开；list 子地点 <2 或 mode=list 时不画分区。
      像素场在父级轮廓内瓜分地盘，同父互斥。 */
  function buildDetailModel(placeId) {
    const cfg = atlasDetailView();
    const place = placeById.get(placeId);
    const model = {
      id: placeId, name: place ? place.name : placeId, level: place ? placeLevel(place) : 0,
      path: [], kids: [], parts: null, frame: null, layout: 'list', unlocated: [],
      note: '', future: 0
    };
    if (!place || !MAP_LAYOUT) return model;
    model.path = placePath(place).map(p => ({
      id: p.id, name: p.name, level: placeLevel(p), kids: (placeChildren.get(p.id) || []).length
    }));
    // 当前进度（placeChildren 已经按 cutoff 裁过）+ 时间切片下仍可见的直接子地点
    const all = placeChildren.get(placeId) || [];
    const slice = activeMapSlice();
    const sliceNodes = new Set((slice && slice.nodes) || []);
    const sliceRegions = new Set((slice && slice.regions) || []);
    const sliceOn = !!(slice && (sliceNodes.size || sliceRegions.size));
    const shown = sliceOn ? all.filter(k => {
      if (sliceNodes.has(k.id)) return true;
      const region = map2dRegionOf(k.id);
      return !!(region && sliceRegions.has(region.id));
    }) : all;
    const fullKids = (FULL_D && Array.isArray(FULL_D.places))
      ? FULL_D.places.filter(p => p.parent === placeId).length : all.length;
    model.future = Math.max(fullKids - all.length, 0) + (all.length - shown.length);

    const nodeOf = new Map((MAP_LAYOUT.nodes || []).map(n => [n.place, n]));
    model.kids = shown.map(k => {
      const n = nodeOf.get(k.id);
      const has = !!(n && isFinite(n.x) && isFinite(n.y));
      return {
        id: k.id, name: k.name, level: placeLevel(k), firstCh: k.first_ch || 0, rank: (n && n.rank) || 2,
        glyph: atlasGlyphOf({ id: k.id, name: k.name, marker: n ? n.marker : null }),
        ref: k, kids: (placeChildren.get(k.id) || []).length,
        isContainer: atlasDetailDrillable(k),
        x: has ? n.x : null, y: has ? n.y : null
      };
    });
    const kids = model.kids;
    if (!kids.length) {
      model.note = model.future ? '当前进度没有可见的子地点。' : '没有下级地点记录。';
      return model;
    }
    if (cfg.mode === 'list' || kids.length < 2) {
      model.note = cfg.mode === 'list' ? '' : `只有 ${kids.length} 个直接子地点，不画分区。`;
      return model;
    }

    const self = nodeOf.get(placeId);
    const located = kids.filter(k => k.x != null);
    let placed = null;
    if (located.length) {
      const cx0 = self && isFinite(self.x) ? self.x
        : located.reduce((s, k) => s + k.x, 0) / located.length;
      const cy0 = self && isFinite(self.y) ? self.y
        : located.reduce((s, k) => s + k.y, 0) / located.length;
      let span = 0;
      located.forEach(k => {
        span = Math.max(span, Math.abs(k.x - cx0), Math.abs(k.y - cy0) * ATLAS_SURFACE_ASPECT);
      });
      // 全挤在同一个点上（近到分不开）：坐标用不上，改按均匀铺开
      if (span * DETAIL_SCALE_CAP >= 10) {
        const s = Math.min(DETAIL_SCALE_CAP, DETAIL_SPREAD / span);
        located.forEach(k => {
          k.lx = 50 + (k.x - cx0) * s;
          k.ly = 50 + (k.y - cy0) * ATLAS_SURFACE_ASPECT * s;
        });
        placed = located;
        model.layout = 'coordinates';
        model.unlocated = kids.filter(k => k.x == null).map(k => k.id);
      }
    }
    if (!placed) {
      placed = kids;
      atlasDetailUniform(kids.length).forEach(([x, y], i) => { kids[i].lx = x; kids[i].ly = y; });
      model.layout = 'uniform';
    }

    // 父级轮廓：包住所有子地点的椭圆，作为地盘的裁剪边界
    let ex = 0, ey = 0;
    placed.forEach(k => { ex = Math.max(ex, Math.abs(k.lx - 50)); ey = Math.max(ey, Math.abs(k.ly - 50)); });
    const rx = model.layout === 'uniform' ? 46 : Math.min(46, Math.max(26, ex + 17));
    const ry = model.layout === 'uniform' ? 44 : Math.min(44, Math.max(24, ey + 15));
    atlasDetailRelax(placed, DETAIL_MIN_GAP, [rx, ry]);
    model.frame = atlasDetailEllipse(50, 50, rx, ry);

    const items = placed.map(k => ({
      id: k.id, clip: model.frame, kernels: [{ x: k.lx, y: k.ly, r: atlasDetailWeight(k) }]
    }));
    const masks = atlas2dSurfaceMasks(items, { grid: cfg.grid, aspect: 1 });
    model.parts = [];
    placed.forEach(k => {
      const mask = masks.get(k.id);
      const s = mask ? atlas2dSurfaceFromMask(mask, { grid: cfg.grid }) : null;
      if (!s) return;
      model.parts.push({ id: k.id, polygon: s.polygon, holes: s.holes || [], parts: s.parts || [] });
    });
    model.note = model.layout === 'coordinates'
      ? '按子地点在主图中的示意坐标分区；方位与比例非精确'
      : '子地点没有示意坐标：按数量均匀分区，只表达隶属，不表达方位';
    return model;
  }

  // 地盘配色跟分支走（陆青绿/海青蓝/界面紫檀），同分支内按 id 选变体。
  const DETAIL_TINTS = {
    continent: ['#5F7F66', '#6E8A57', '#A8874F'],
    ocean: ['#5E8A80', '#5F7089', '#6E8E96'],
    realm: ['#7A5F7C', '#86625A', '#8A7185']
  };
  function atlasDetailTint(id, branch) {
    const fam = DETAIL_TINTS[branch] || DETAIL_TINTS.continent;
    return fam[atlasHash(String(id)) % fam.length];
  }

  /* ---------- 抽屉壳 ---------- */
  // 栈只放能展开的容器；mapDetailInfoId 是正在看的地点；mapDetailBase/maxDepth 限制下钻层数。
  let mapDetailBase = 0;

  function mapDetailOpen() {
    const d = document.getElementById('mapDrawer');
    return d && !d.hidden ? d : null;
  }

  /** 主图节点统一去向：示意 2D 下容器开局部图，其余开地点详情，共用抽屉壳；返回 false 交右侧面板。 */
  function openMapNode(id) {
    const node = mapModel && mapModel.nodes ? mapModel.nodes.find(n => n.id === id) : null;
    if (mapMode !== 'map2d' || !mapModel || mapModel.fallback || !MAP_LAYOUT) return false;
    if (!document.getElementById('mapDrawer') || !atlasDetailView().enabled) return false;
    // 抽屉和右侧面板都在右边，别叠在一起
    if (typeof closePanel === 'function') closePanel();
    if (node && node.isContainer) mapDetailJump(id);
    else mapDetailShowInfo(id, true);
    mapDetailBase = mapDetailStack.length;
    return true;
  }

  // 从抽屉外看某个地点的详情：栈 = 它那些还能展开的祖先
  function mapDetailShowInfo(placeId, fromOutside) {
    const place = placeById.get(placeId);
    if (!place) return;
    if (fromOutside) {
      mapDetailStack = placePath(place).filter(p => atlasDetailDrillable(p)).map(p => p.id);
    }
    mapDetailInfoId = placeId;
    renderMapDetail();
  }

  // 区块/势力入口统一看地点详情：走抽屉（即使地点是 L3 容器也不开局部图）；抽屉不可用回落右侧面板
  function openMapDetail(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    if (mapMode === 'map2d' && mapModel && !mapModel.fallback && MAP_LAYOUT
        && document.getElementById('mapDrawer') && atlasDetailView().enabled) {
      if (typeof closePanel === 'function') closePanel();
      mapDetailShowInfo(placeId, true);
      mapDetailBase = mapDetailStack.length;
      return;
    }
    openMapPlace(placeId);
  }

  // 抽屉里点了一个地点：还能往下展开、也没到 maxDepth 的，换到它的局部图；否则显示它的详情
  function mapDetailFollow(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    const withinDepth = mapDetailStack.length - mapDetailBase < atlasDetailView().maxDepth;
    if (atlasDetailDrillable(place) && withinDepth) mapDetailJump(placeId);
    else mapDetailShowInfo(placeId, false);
  }

  // 下钻 / 面包屑共用：栈 = 这条路径上还能展开的祖先 + 它自己
  function mapDetailJump(placeId) {
    const place = placeById.get(placeId);
    if (!place) return;
    mapDetailStack = placePath(place)
      .filter(p => p.id === placeId || atlasDetailDrillable(p)).map(p => p.id);
    mapDetailInfoId = null;
    renderMapDetail();
  }

  function mapDetailBack() {
    if (mapDetailInfoId) { mapDetailInfoId = null; renderMapDetail(); return; }
    if (mapDetailStack.length > 1) { mapDetailStack.pop(); renderMapDetail(); }
  }

  function closeMapDetail() {
    const drawer = document.getElementById('mapDrawer');
    if (drawer) drawer.hidden = true;
    mapDetailStack = [];
    mapDetailModel = null;
    mapDetailInfoId = null;
    mapDetailHover = null;
    mapDetailBase = 0;
  }

  function renderMapDetail() {
    const drawer = document.getElementById('mapDrawer');
    if (!drawer || (!mapDetailStack.length && !mapDetailInfoId)) return;
    const top = mapDetailStack.length ? mapDetailStack[mapDetailStack.length - 1] : null;
    mapDetailModel = top && !mapDetailInfoId ? buildDetailModel(top) : null;
    mapDetailHover = null;
    drawer.hidden = false;

    // 面包屑：从最外层到当前；还能展开的祖先可以点开它自己的局部图
    const path = mapDetailInfoId
      ? placePath(placeById.get(mapDetailInfoId)).map(p => ({ id: p.id, name: p.name }))
      : (mapDetailModel ? mapDetailModel.path : []);
    const crumbs = drawer.querySelector('.md-crumbs');
    crumbs.replaceChildren();
    path.forEach((p, i) => {
      if (i) crumbs.append(document.createTextNode(' › '));
      const last = i === path.length - 1;
      if (last || !atlasDetailDrillable(placeById.get(p.id))) {
        const b = document.createElement('b');
        b.textContent = p.name;
        if (last) b.className = 'md-cur';
        crumbs.append(b);
        return;
      }
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'md-crumb';
      b.textContent = p.name;
      b.title = `展开「${p.name}」的局部图`;
      b.addEventListener('click', () => mapDetailJump(p.id));
      crumbs.append(b);
    });

    const body = drawer.querySelector('.md-body');
    body.replaceChildren();
    body.scrollTop = 0;
    const legend = drawer.querySelector('.md-legend');
    legend.replaceChildren();

    if (mapDetailInfoId) {
      // 地点详情：复用点位详情的内容，仍留在抽屉里；「返回上一层」回到栈顶的局部图
      const host = document.createElement('div');
      body.append(host);
      renderMapPlace(host, mapDetailInfoId, mapDetailFollow);
    } else if (mapDetailModel) {
      const model = mapDetailModel;
      if (model.frame && model.parts && model.parts.length) {
        const stage = tplEl('tpl-map-detail-stage');
        model.kids.filter(k => k.lx != null && model.parts.some(p => p.id === k.id)).forEach(k => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'md-kid';
          b.style.left = k.lx + '%';
          b.style.top = k.ly + '%';
          b.title = `${k.name}${k.isContainer ? ` · 下辖 ${k.kids}，点击继续展开` : ''}`;
          b.setAttribute('aria-label', b.title);
          const enter = () => { mapDetailHover = k.id; drawDetailMap(); };
          const leave = () => { mapDetailHover = null; drawDetailMap(); };
          b.addEventListener('pointerenter', enter);
          b.addEventListener('pointerleave', leave);
          b.addEventListener('focus', enter);
          b.addEventListener('blur', leave);
          b.addEventListener('click', () => mapDetailFollow(k.id));
          stage.append(b);
        });
        body.append(stage);
        if (model.unlocated.length) {
          body.append(atlasDetailChipRow('未定位（没有示意坐标）', model.unlocated));
        }
      } else {
        body.append(atlasDetailChipRow('子地点', model.kids.map(k => k.id)));
      }
      if (model.note) {
        const note = tplEl('tpl-map-detail-note');
        note.textContent = model.note;
        body.append(note);
      }
      if (model.frame) legend.append(cloneTpl('tpl-map-detail-legend'));
    }

    drawer.querySelector('#mapDetailBack').disabled = !mapDetailInfoId && mapDetailStack.length <= 1;
    drawer.querySelector('#mapDetailBack').onclick = mapDetailBack;
    drawer.querySelector('#mapDetailClose').onclick = closeMapDetail;
    drawer.querySelector('#mapDetailLocate').onclick = () => {
      const id = mapDetailInfoId || top;
      closeMapDetail();
      mapFocusNode(id);
    };
    const png = drawer.querySelector('#mapDetailPng');
    png.hidden = !!mapDetailInfoId || !mapDetailModel || !mapDetailModel.frame;
    png.onclick = () => exportDetailPng();
    bindMapDetailGesture(drawer);
    if (mapDetailModel) drawDetailMap();
  }

  // 手机按住抽屉头部下滑关闭；用 onpointerdown 赋值避免重复渲染越绑越多。
  function bindMapDetailGesture(drawer) {
    const head = drawer.querySelector('.md-head');
    head.onpointerdown = e => {
      if (e.pointerType === 'mouse') return;
      const startY = e.clientY;
      let dy = 0;
      try { head.setPointerCapture(e.pointerId); } catch (err) { /* 指针已释放 */ }
      const move = ev => {
        dy = Math.max(0, ev.clientY - startY);
        drawer.style.transition = 'none';
        drawer.style.transform = `translateY(${dy}px)`;
      };
      const end = () => {
        head.removeEventListener('pointermove', move);
        head.removeEventListener('pointerup', end);
        head.removeEventListener('pointercancel', end);
        drawer.style.transition = '';
        drawer.style.transform = '';
        if (dy > 72) closeMapDetail();
      };
      head.addEventListener('pointermove', move);
      head.addEventListener('pointerup', end);
      head.addEventListener('pointercancel', end);
    };
  }

  // 一排可点的地点 chip（未定位 / 列表回退）：点的去向和地图上一致
  function atlasDetailChipRow(title, ids) {
    const row = tplEl('tpl-map-detail-list');
    row.querySelector('.md-list-title').textContent = `${title} · ${ids.length}`;
    const host = row.querySelector('.geo-chip-row');
    ids.forEach(id => {
      const p = placeById.get(id);
      if (!p) return;
      const b = tplEl('tpl-map-child-chip');
      b.querySelector('.geo-chip-name').textContent = p.name;
      b.querySelector('.geo-chip-ch').textContent = `第${p.first_ch || '—'}章`;
      b.addEventListener('click', () => mapDetailFollow(id));
      host.append(b);
    });
    return row;
  }

  /* ---------- 绘制 ---------- */
  function drawDetailMap() {
    const canvas = document.getElementById('mapDetailCanvas');
    const model = mapDetailModel;
    if (!canvas || !model || !model.frame) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    canvas.width = Math.round(rect.width * DPR);
    canvas.height = Math.round(rect.height * DPR);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    // 纸色底：不画建筑、底形、地形，也不请求任何 stamp 素材
    ctx.fillStyle = '#F7F1E4';
    ctx.fillRect(0, 0, rect.width, rect.height);

    const k = Math.min(rect.width, rect.height) / 100;
    const view = { k, x: (rect.width - 100 * k) / 2, y: (rect.height - 100 * k) / 2 };
    const P = pt => ({ x: view.x + pt[0] * k, y: view.y + pt[1] * k });
    const trace = rings => {
      ctx.beginPath();
      rings.forEach(raw => {
        const pp = raw.map(P);
        ctx.moveTo(pp[0].x, pp[0].y);
        for (let i = 1; i < pp.length; i++) ctx.lineTo(pp[i].x, pp[i].y);
        ctx.closePath();
      });
    };
    const branch = (model.kids[0].ref && model.kids[0].ref.branch) || 'continent';

    // 1) 父级轮廓：淡水洗，先把地盘的底铺出来
    trace([model.frame]);
    ctx.fillStyle = 'rgba(232,220,197,0.55)';
    ctx.fill();

    // 2) 地盘：每个子地点一块色块 + 一圈边界线；被顶成好几片的全部保留
    model.parts.forEach(part => {
      const tint = atlasDetailTint(part.id, branch);
      (part.parts.length ? part.parts : [{ polygon: part.polygon, holes: part.holes }])
        .forEach(piece => {
          trace([piece.polygon].concat(piece.holes || []));
          ctx.fillStyle = atlasRgba(tint, 0.28);
          ctx.fill('evenodd');
          ctx.lineJoin = 'round';
          ctx.strokeStyle = atlasRgba(atlasShade(tint, 0.74), 0.9);
          ctx.lineWidth = 1.3;
          ctx.stroke();
        });
    });

    // 3) 父级轮廓收形：比地盘边界粗一档，一眼看出「这块是父级的」
    trace([model.frame]);
    ctx.strokeStyle = atlasRgba(ATLAS_THEME.ink, 0.72);
    ctx.lineWidth = 2;
    ctx.stroke();

    // 4) 几何符号 + 名字 + 可下钻角标；悬停/键盘聚焦时亮环
    const size = Math.max(18, 22 * rect.width / 520);
    const font = Math.max(13, 14 * rect.width / 520);
    model.parts.forEach(part => {
      const kid = model.kids.find(x => x.id === part.id);
      if (!kid || kid.lx == null) return;
      const s = { x: view.x + kid.lx * k, y: view.y + kid.ly * k };
      const color = atlasGlyphColor({ id: kid.id, ref: kid.ref });
      const hot = mapDetailHover === kid.id;
      drawAtlasGlyph(ctx, kid.glyph, s.x, s.y, size, color, hot);
      if (hot) {
        // 悬停时把它那块地盘再描一圈，符号和地盘对得上号
        ctx.save();
        (part.parts.length ? part.parts : [{ polygon: part.polygon, holes: part.holes }])
          .forEach(piece => {
            trace([piece.polygon].concat(piece.holes || []));
            ctx.strokeStyle = atlasRgba(ATLAS_THEME.seal, 0.85);
            ctx.lineWidth = 2;
            ctx.stroke();
          });
        ctx.restore();
      }
      ctx.save();
      ctx.font = `${kid.rank === 1 ? '600 ' : ''}${font}px -apple-system,"PingFang SC",sans-serif`;
      const tw = ctx.measureText(kid.name).width;
      ctx.restore();
      const top = s.y - size / 2;
      const ly = s.y + size / 2 - 1 + font * 0.62;
      // 贴边的名字往画布里收一点；挪过位就不再画引线，免得斜着指
      const shift = Math.max(0, (s.x + tw / 2 + 6) - rect.width) - Math.max(0, 6 - (s.x - tw / 2));
      drawAtlasNodeLabel(ctx, {
        text: kid.name, x: s.x - shift, y: ly, anchorY: shift ? null : top,
        font, rank: kid.rank, color: '#2B2A26'
      });
      if (kid.isContainer) drawAtlasKidsBadge(ctx, s.x + size * 0.42, s.y + size * 0.42, kid.kids);
    });
  }

  function exportDetailPng() {
    const canvas = document.getElementById('mapDetailCanvas');
    const model = mapDetailModel;
    if (!canvas || !model) return;
    const a = document.createElement('a');
    a.href = canvas.toDataURL('image/png');
    a.download = `${(D.meta.title || 'atlas').replace(/[\\/:*?"<>|]/g, '_')}-detail-${model.name}.png`;
    a.click();
  }

  /** 在主图中定位某个地点：关掉抽屉后把主图居中到它这里，至少放大到 1.6×。 */
  function mapFocusNode(id) {
    const n = (mapModel && mapModel.nodes ? mapModel.nodes : []).find(x => x.id === id) ||
      ((MAP_LAYOUT && MAP_LAYOUT.nodes) || []).find(x => x.place === id);
    const stage = document.getElementById('mapStage');
    if (!n || !stage || !mapView.fitKx) return;
    const z = Math.max(1.6, mapZoomScale());
    mapView.kx = mapView.fitKx * z;
    mapView.ky = mapView.fitKy * z;
    mapView.k = Math.min(mapView.kx, mapView.ky);
    mapView.x = stage.clientWidth / 2 - n.x * mapView.kx;
    mapView.y = stage.clientHeight / 2 - n.y * mapView.ky;
    drawMap();
  }

  // Esc 关闭、Backspace 返回：只在抽屉开着时接管这两个键，输入框里不拦。
  // 监听在 renderMap 里绑一次（模块顶层不碰 DOM）。
  let mapDetailKeysBound = false;
  function bindMapDetailKeys() {
    if (mapDetailKeysBound) return;
    mapDetailKeysBound = true;
    document.addEventListener('keydown', e => {
      if (mapMode !== 'map2d' || !mapDetailOpen()) return;
      const tag = (e.target && e.target.tagName) || '';
      if (e.key === 'Escape') { closeMapDetail(); e.preventDefault(); }
      else if (e.key === 'Backspace' && tag !== 'INPUT' && tag !== 'TEXTAREA') {
        mapDetailBack();
        e.preventDefault();
      }
    });
  }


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
    const hookPath = compact ? '' : pts.filter(c => c.hook).map(c =>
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
      meta.textContent = `张力 ${c.tension} · ${c.emotion || '—'}${c.hook ? ' · 有钩子' : ' · 无钩子'}`;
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
      row.querySelector('.ch-hook').textContent = c.hook || '无钩子';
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



// __ATLAS_FEATURE__ 85-collections.feature.js

// __ATLAS_FEATURE__ 86-entitybriefs.feature.js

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
      descEl.append(...buildEntityTagNodes(x.badgeItem, entityTagCtx(), 'desc'));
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

})();
