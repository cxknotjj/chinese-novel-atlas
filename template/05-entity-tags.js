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
      match(item) {
        if (!item || item.important !== true) return null;
        return '重要' + (TYPE_NAME[item.type] || '人物');
      },
      title: '重要角色（important 标记）',
    },
  ];

  /* 规则 match(item, ctx) 只读实体自身字段（如 item.important）；ctx 保留随阅读进度变化的
     事实入口，供以后依赖 cutoff 的派生标签直接取用。 */
  function entityTagCtx() {
    return { cutoff: CURRENT_CH };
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
