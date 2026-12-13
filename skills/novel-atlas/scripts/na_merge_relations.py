# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/relations.py 生成，请勿手改。
"""关系归并：重映射实体 id，按「无序实体对 + type」去重，证据取并集。

关系在数据模型里是**无向边**：`s` / `t` 只表示两端是谁，不表示方向——
度数两端各 +1、连线不画箭头、势力版图按 `sorted((s,t))` 去重，都建立在这个前提上。
批次是各自独立抽取的（长书还会并行分派），同一件事换个语序写、或后续批次补一条
新证据，都会再产生一条记录。所以去重键必须丢掉方向：

- 反向声明（`A→B` 与 `B→A`）合并成一条，而不是留两条；
- 同向重复（补证据）合并成一条，证据取并集，而不是把后一条的证据丢掉。
"""

from ..book import CONFIDENCE_OF, CONFIDENCE_RANK
from ..refs import resolve_value


def _evidence_key(ev):
    """证据去重键：优先按坐标 + 原文片段，非对象时退回其字面形式。"""
    if isinstance(ev, dict):
        return (str(ev.get("coordinate") or ""), str(ev.get("quote") or ""))
    return ("", repr(ev))


def merge_relations(batches, index):
    """重映射 id，按 `((s,t), type)` 无序去重。

    `index` 是 `refs.EntityIndex`：端点写 id 或正名都按同一口径解析。

    取值口径：

    - `weight` 取**最大**；
    - `confidence` 取**最差**：同一关系被两批各抽到一次、其中一次标了 low，
      合并结果就该是 low——否则低置信样本会在合并时被高置信那条吃掉，
      人工复核永远看不到它；
    - `first_ch` 取**最小**：两条记录的首次出现章不同，取早的那个，
      与「首现章取文本首次出现」的口径一致；
    - `evidence` 取**并集**：关系是可以被后续批次补证据的，丢一条就少一处溯源。

    保留的那条记录沿用 `weight` 最大的那份的其他字段（`label` / `desc` 等），
    它的 `s` / `t` 也原样留着——书写顺序不承载语义，不必归一化。
    """
    best = {}
    worst = {}
    firsts = {}
    evidences = {}
    seen_ev = {}
    order = []

    for _, b in batches:
        for r in b.get("relations", []):
            # 端点可以写 id，也可以写正名；范围与写法由 refs.REFERENCES 决定。
            s = resolve_value(index, "relations.s", r.get("s")) or r.get("s")
            t = resolve_value(index, "relations.t", r.get("t")) or r.get("t")
            if not s or not t or s == t:
                continue
            key = (tuple(sorted((s, t))), r.get("type"))
            w = r.get("weight")
            w = 0.5 if not isinstance(w, (int, float)) else max(0.0, min(1.0, float(w)))

            if key not in best:
                order.append(key)
            rec = dict(r)
            rec["s"], rec["t"], rec["weight"] = s, t, w
            if key not in best or w > best[key]["weight"]:
                best[key] = rec

            conf = CONFIDENCE_RANK.get(r.get("confidence"))
            if conf is not None:
                worst[key] = min(worst.get(key, conf), conf)

            ch = r.get("first_ch")
            if isinstance(ch, int) and not isinstance(ch, bool):
                firsts[key] = min(firsts.get(key, ch), ch)

            evs = r.get("evidence")
            if isinstance(evs, list) and evs:
                bucket = evidences.setdefault(key, [])
                keys = seen_ev.setdefault(key, set())
                for ev in evs:
                    ek = _evidence_key(ev)
                    if ek in keys:
                        continue
                    keys.add(ek)
                    bucket.append(ev)

    out = []
    for key in order:
        rec = best[key]
        if key in worst:
            rec["confidence"] = CONFIDENCE_OF[worst[key]]
        if key in firsts:
            rec["first_ch"] = firsts[key]
        if key in evidences:
            rec["evidence"] = evidences[key]
        out.append(rec)
    return out
