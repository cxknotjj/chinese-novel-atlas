# 由 scripts/sync_skills.py 从 scripts/novel_atlas/batches.py 生成，请勿手改。
"""批次文件读取：只负责找到、解析 batch-*.json，并汇总可跨批引用的实体。"""

import json
from pathlib import Path

from .names import entity_id, norm


def load_batches(d, allow_empty: bool = False):
    """读取目录下所有 batch-*.json，返回 [(文件名, JSON 对象)]。

    `allow_empty=True` 供只想「看一眼当前目录」的只读命令使用（catalog.py 在
    写第 1 批之前就要跑一次，此时还没有任何批次）。merge.py 这类必须拿到数据
    的入口保持默认 False，空目录直接报错，避免产出空档案。
    """
    files = sorted(Path(d).glob("batch-*.json"))
    if not files:
        if allow_empty:
            return []
        raise SystemExit(f"{d} 下没有 batch-*.json")
    batches = []
    for f in files:
        if f.name.endswith(".failed.json"):
            continue
        try:
            batches.append((f.name, json.loads(f.read_text(encoding="utf-8"))))
        except json.JSONDecodeError as e:
            print(f"  ⚠ 跳过 {f.name}：JSON 解析失败（{e}）")
    if not batches and not allow_empty:
        raise SystemExit(f"{d} 下没有可用的 batch-*.json")
    return batches


def collect_known(batches):
    """汇总所有批次可引用的实体 id、类型与唯一正名。

    留空 id 的实体按 merge 的规则派生 id（`entity_id(name, type)`），后续批次
    引用 catalog 打印的派生 id 或正名都能通过自检。正名只有跨批唯一 type 时
    才可解析：同名不同类型在 merge 的 `name_map` 里同样是歧义，不猜。

    返回 `{"ids", "types", "names", "name_ids"}`，供 lint 的两个入口与 merge
    前的批次复查共用，避免三处各写一份收集逻辑而再次漂移。
    """
    ids, types = set(), {}
    name_types, name_ids = {}, {}
    for _, batch in batches:
        for key in ("entities", "places", "concepts", "foreshadows", "volumes"):
            for item in batch.get(key) or []:
                if not isinstance(item, dict):
                    continue
                ident = item.get("id")
                if ident:
                    ident = str(ident)
                elif key == "entities":
                    # 新实体允许留空 id：merge 会派生，引用端允许直接写这个 id。
                    ident = entity_id(item.get("name"), item.get("type"))
                else:
                    continue
                ids.add(ident)
                if key != "entities":
                    continue
                types[ident] = item.get("type")
                nk = norm(item.get("name") or "")
                if nk:
                    name_types.setdefault(nk, set()).add(item.get("type"))
                    name_ids.setdefault(nk, set()).add(ident)
    names = {nk for nk, kinds in name_types.items() if len(kinds) == 1}
    return {
        "ids": ids,
        "types": types,
        "names": names,
        "name_ids": {nk: sorted(name_ids[nk])[0] for nk in names},
        # 同名不同类型：merge 的 name_map 也记 None，自检不猜，但要能给出专门提示。
        "ambiguous": {nk for nk, kinds in name_types.items() if len(kinds) > 1},
    }
