# 由 scripts/sync_skills.py 从 scripts/novel_atlas/batches.py 生成，请勿手改。
"""批次文件读取与分批划分：batch-*.json 的定位、解析与「批号 ↔ 章段」换算。

批次划分只在 `build_plan` 一处计算：规则是 `chunk-meta.json` 的
`chunk_params.batch_chapters`（每批章数上限，默认 10）与 `batch_chars`
（每批正文字数上限，默认 0 即不限）。批界只落在章节边界。
"""

import json
import re
from pathlib import Path

BATCH_NAME_RE = re.compile(r"^batch-(\d+)(?:\.|$)")

# 默认每批章数上限；`--batch-chapters` 与 chunk_params.batch_chapters 的默认值。
BATCH_CHAPTERS = 10
# 默认模式（不设字数预算）下，批次正文超过这条线时 chunk.py 给出警告。
BATCH_CHARS_WARN = 80000


class BatchPlan:
    """一次分批划分；`batches` 是按批号排列的 `(起章, 止章, 字数)`。"""

    def __init__(self, batches, batch_chapters=BATCH_CHAPTERS, batch_chars=0):
        self.batches = list(batches)
        self.batch_chapters = batch_chapters
        self.batch_chars = batch_chars
        self._by_chapter = {}
        if batch_chars > 0:
            for idx, (start, end, _chars) in enumerate(self.batches, 1):
                for ch in range(start, end + 1):
                    self._by_chapter[ch] = idx

    def range(self, index: int):
        """批号 → 该批覆盖的章号闭区间 `(start, end)`。

        `batch_chars = 0` 按全书章号公式算；设了预算按保留下来的章查表，
        批号不存在返回 None。
        """
        if self.batch_chars <= 0:
            return (index - 1) * self.batch_chapters + 1, index * self.batch_chapters
        if 1 <= index <= len(self.batches):
            start, end, _chars = self.batches[index - 1]
            return start, end
        return None

    def of_chapter(self, ch: int):
        """章号 → 所属批号。

        `batch_chars = 0` 按全书章号公式算；设了预算按批的章段查表，
        落在任何批之外返回 None。
        """
        if self.batch_chars <= 0:
            return (ch - 1) // self.batch_chapters + 1
        return self._by_chapter.get(ch)


def build_plan(records, batch_chars=0, batch_chapters=BATCH_CHAPTERS) -> BatchPlan:
    """章节记录（带 `ch` 与 `words`）→ `BatchPlan`。

    `batch_chars = 0`：每批最多 `batch_chapters` 章，按全书章号公式归批。
    `batch_chars > 0`：按章序贪心装整章——到章数上限或再装下一整章就超过
    预算时封批；单章字数超过预算时独占一批；批号从 1 顺序编。
    """
    recs = sorted((r for r in (records or []) if isinstance(r.get("ch"), int)),
                  key=lambda r: r["ch"])
    if batch_chars <= 0:
        groups = {}
        for r in recs:
            groups.setdefault((r["ch"] - 1) // batch_chapters + 1, []).append(r)
        batches = [(g[0]["ch"], g[-1]["ch"], sum(r.get("words") or 0 for r in g))
                   for _, g in sorted(groups.items())]
        return BatchPlan(batches, batch_chapters, 0)
    batches = []
    cur, cur_chars = [], 0
    for r in recs:
        words = r.get("words") or 0
        if cur and (len(cur) >= batch_chapters or cur_chars + words > batch_chars):
            batches.append((cur[0]["ch"], cur[-1]["ch"], cur_chars))
            cur, cur_chars = [], 0
        cur.append(r)
        cur_chars += words
    if cur:
        batches.append((cur[0]["ch"], cur[-1]["ch"], cur_chars))
    return BatchPlan(batches, batch_chapters, batch_chars)


def plan_of(meta) -> BatchPlan:
    """chunk-meta 文档 → `BatchPlan`；缺 `chunk_params` 或缺键按默认值。"""
    meta = meta or {}
    params = meta.get("chunk_params") or {}
    return build_plan(meta.get("chapters") or [],
                      batch_chars=params.get("batch_chars", 0),
                      batch_chapters=params.get("batch_chapters", BATCH_CHAPTERS))


def batch_range(index: int, meta=None):
    """批次号 → 该批覆盖的章号闭区间 (start, end)；不传 meta 按默认 10 章公式。"""
    if meta is None:
        return (index - 1) * BATCH_CHAPTERS + 1, index * BATCH_CHAPTERS
    return plan_of(meta).range(index)


def batch_of_chapter(ch: int, meta=None):
    """全书章号 → 所属批次号；不传 meta 按默认 10 章公式。"""
    if meta is None:
        return (ch - 1) // BATCH_CHAPTERS + 1
    return plan_of(meta).of_chapter(ch)


def batch_index(name) -> int | None:
    """批次文件名 / 路径 / stem → 批次号；不是 batch-N 形式返回 None。

    文件名里的数字不保证补零位数一致（batch-01 与 batch-100 混排），
    所有需要按章序处理批次的调用方都走数值排序，不能按字符串比大小。
    """
    m = BATCH_NAME_RE.match(Path(str(name)).name)
    return int(m.group(1)) if m else None


def batch_sort_key(path) -> tuple[int, int, str]:
    """批次路径的排序 key：有编号的按数值升序，解析不出编号的排最后。"""
    idx = batch_index(path)
    return (0, idx, Path(str(path)).name) if idx is not None else (1, 0, Path(str(path)).name)


def load_batches(d, allow_empty: bool = False):
    """读取目录下所有 batch-*.json，返回 [(文件名, JSON 对象)]。

    `allow_empty=True` 供只想「看一眼当前目录」的只读命令使用（catalog.py 在
    写第 1 批之前就要跑一次，此时还没有任何批次）。merge.py 这类必须拿到数据
    的入口保持默认 False，空目录直接报错，避免产出空档案。
    """
    files = sorted(Path(d).glob("batch-*.json"), key=batch_sort_key)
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
