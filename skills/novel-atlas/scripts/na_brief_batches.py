# 由 scripts/sync_skills.py 从 scripts/novel_atlas/brief_batches.py 生成，请勿手改。
"""分析期首现简介批次 `out/briefs-NN.json` 的共享小工具。

与主批次 `out/batch-NN.json` 同批号、同一分析步骤产出：只为本批首次登场的
entities / places / concepts 各写一条 `ch = first_ch`、`window = [ch, ch]` 的
首现检查点，经 lint_batch 校验、merge 汇总进 `entity_briefs`。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

BRIEF_FILE_RE = re.compile(r"^briefs-(\d+)\.json$")


def brief_batch_index(name) -> int | None:
    m = BRIEF_FILE_RE.match(Path(str(name)).name)
    return int(m.group(1)) if m else None


def brief_batch_files(out_dir) -> list[tuple[int, Path]]:
    """out/ 下全部 briefs-NN.json → [(批号, 路径)]，按批号数值排序。"""
    d = Path(out_dir)
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("briefs-*.json"):
        idx = brief_batch_index(p.name)
        if idx is not None:
            out.append((idx, p))
    return sorted(out, key=lambda x: (x[0], x[1].name))


def read_brief_docs(out_dir) -> list[tuple[int, str, dict]]:
    """读取并按批号排序返回 [(批号, 文件名, JSON 对象)]；非对象抛 SystemExit。"""
    docs = []
    for num, path in brief_batch_files(out_dir):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise SystemExit(f"{path} 不是合法 JSON：{e}")
        if not isinstance(doc, dict):
            raise SystemExit(f"{path} 顶层必须是 JSON 对象")
        docs.append((num, path.name, doc))
    return docs


def collect_brief_entries(batches, upto: int | None = None) -> list[dict]:
    """汇总批次里的 entities / places / concepts 条目（按 id 去重、first_ch 取最早）。

    供分析期首现简介校验 `ch == first_ch` 与 merge 映射使用；不修改入参。
    """
    from .batches import batch_index
    from .names import entity_id, place_id

    by_id: dict[str, dict] = {}
    for name, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        idx = batch_index(name)
        if upto is not None and idx is not None and idx > upto:
            continue
        for key, domain in (("entities", "entity"), ("places", "place"),
                            ("concepts", "concept")):
            for item in batch.get(key) or []:
                if not isinstance(item, dict):
                    continue
                ident = item.get("id")
                if not ident:
                    label = str(item.get("name") or "").strip()
                    if key == "entities":
                        ident = entity_id(item.get("name"), item.get("type"))
                    elif key == "places" and label:
                        ident = place_id(label)
                    else:
                        continue
                ident = str(ident)
                item = dict(item)
                item["id"] = ident
                item["_domain"] = domain
                old = by_id.get(ident)
                if old is None:
                    by_id[ident] = item
                else:
                    fc_old, fc_new = old.get("first_ch"), item.get("first_ch")
                    if isinstance(fc_new, int) and (not isinstance(fc_old, int) or fc_new < fc_old):
                        old["first_ch"] = fc_new
    return list(by_id.values())
