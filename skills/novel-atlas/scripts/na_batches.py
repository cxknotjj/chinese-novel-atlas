# 由 scripts/sync_skills.py 从 scripts/novel_atlas/batches.py 生成，请勿手改。
"""批次文件读取：只负责找到、解析 batch-*.json。"""

import json
from pathlib import Path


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
