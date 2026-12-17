# 由 scripts/sync_skills.py 从 scripts/novel_atlas/batches.py 生成，请勿手改。
"""批次文件读取与批次↔章号换算：batch-*.json 的定位、解析与「每批 10 章」约定。"""

import json
from pathlib import Path

# 每批 10 章是抽取的正确性边界：batch-NN 固定覆盖全书章号 (NN-1)*10+1 .. NN*10。
# catalog.py 的相关性窗口与 chunk.py 的合并原文（chapters-batch/）共用这一处。
BATCH_CHAPTERS = 10


def batch_range(index: int) -> tuple[int, int]:
    """批次号 → 该批覆盖的章号闭区间 (start, end)。"""
    return (index - 1) * BATCH_CHAPTERS + 1, index * BATCH_CHAPTERS


def batch_of_chapter(ch: int) -> int:
    """全书章号 → 所属批次号（按每批 10 章分组）。"""
    return (ch - 1) // BATCH_CHAPTERS + 1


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
