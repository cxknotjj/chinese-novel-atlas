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
        return item && ctx && ctx.bioLastCh && ctx.bioLastCh.has(item.id) ? '重要人物' : null;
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
