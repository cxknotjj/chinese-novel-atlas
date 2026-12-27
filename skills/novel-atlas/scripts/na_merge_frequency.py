# 由 scripts/sync_skills.py 从 scripts/novel_atlas/merge/frequency.py 生成，请勿手改。
"""全文提及频次统计：按章节正文统计候选称呼的出现次数与出现章集合。

纯函数 `count_name_mentions` 与文件读取解耦，便于单测；Aho-Corasick 自动机
保证数百万字 × 数千称呼在秒级完成，并保留重叠称呼（如「甲」与「甲乙」）。
"""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from ..names import norm

CHAPTER_FILE_RE = re.compile(r"^ch-(\d+)\.txt$")


@dataclass(frozen=True)
class NameFreq:
    """一个称呼在全书的提及统计：次数与出现章集合。"""

    count: int = 0
    chapters: frozenset[int] = field(default_factory=frozenset)

    @property
    def first_ch(self) -> int | None:
        return min(self.chapters) if self.chapters else None


def _iter_texts(texts_by_ch):
    return texts_by_ch.items() if isinstance(texts_by_ch, dict) else texts_by_ch


def freq_count(name_freqs, name) -> int:
    """取某称呼的全文提及次数；兼容 NameFreq、{count} 与纯数字。"""
    if not name_freqs:
        return 0
    value = name_freqs.get(norm(name or ""))
    if value is None:
        return 0
    if hasattr(value, "count"):
        return int(value.count)
    if isinstance(value, dict):
        return int(value.get("count") or 0)
    return int(value)


def freq_chapters(name_freqs, name) -> frozenset[int]:
    """取某称呼出现过的章集合。"""
    if not name_freqs:
        return frozenset()
    value = name_freqs.get(norm(name or ""))
    if value is None:
        return frozenset()
    if hasattr(value, "chapters"):
        return frozenset(value.chapters or ())
    if isinstance(value, dict):
        return frozenset(value.get("chapters") or ())
    return frozenset()


def count_name_mentions(texts_by_ch, names) -> dict[str, NameFreq]:
    """统计每个称呼在各章正文中的子串出现次数与章集合。

    `texts_by_ch` 是 `{章号: 正文}` 或 `(章号, 正文)` 可迭代对象；
    `names` 是称呼集合（内部按 `norm` 归一、去重）。返回字典包含全部请求的
    归一化称呼（未出现为 0 次、空章集合），键为 `norm(name)`。
    """
    normalized = sorted({norm(n) for n in names or [] if isinstance(n, str) and norm(n)})
    result = {n: [0, set()] for n in normalized}
    if not normalized:
        return {}

    # Aho-Corasick 自动机：trie + fail 指针 + 输出列表。
    children: list[dict[str, int]] = [{}]
    fail: list[int] = [0]
    outputs: list[list[str]] = [[]]
    for name in normalized:
        state = 0
        for char in name:
            nxt = children[state].get(char)
            if nxt is None:
                nxt = len(children)
                children[state][char] = nxt
                children.append({})
                fail.append(0)
                outputs.append([])
            state = nxt
        outputs[state].append(name)

    queue = deque(children[0].values())
    while queue:
        state = queue.popleft()
        if outputs[fail[state]]:
            outputs[state] = outputs[state] + outputs[fail[state]]
        for char, nxt in children[state].items():
            queue.append(nxt)
            f = fail[state]
            while f and char not in children[f]:
                f = fail[f]
            fail[nxt] = children[f].get(char, 0) if char in children[f] else 0

    for ch, text in _iter_texts(texts_by_ch):
        if not isinstance(text, str) or not text:
            continue
        state = 0
        for char in text:
            while state and char not in children[state]:
                state = fail[state]
            state = children[state].get(char, 0)
            for name in outputs[state]:
                entry = result[name]
                entry[0] += 1
                entry[1].add(ch)

    return {name: NameFreq(count=count, chapters=frozenset(chs))
            for name, (count, chs) in result.items()}


def read_chapter_texts(chapters_dir) -> dict[int, str]:
    """读 `chapters/ch-NNNN.txt`，去掉空行与批次分隔行，返回 {章号: 正文}。"""
    root = Path(chapters_dir)
    if not root.is_dir():
        return {}
    texts: dict[int, str] = {}
    for path in root.iterdir():
        match = CHAPTER_FILE_RE.match(path.name)
        if not match or not path.is_file():
            continue
        lines = []
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("====="):
                continue
            lines.append(line)
        texts[int(match.group(1))] = "\n".join(lines)
    return {ch: texts[ch] for ch in sorted(texts)}


def collect_candidate_names(batches) -> set[str]:
    """从批次实体收集候选称呼（正名与别名），返回归一化后的集合。"""
    names = set()
    for _source, batch in batches or []:
        if not isinstance(batch, dict):
            continue
        for ent in batch.get("entities") or []:
            if not isinstance(ent, dict):
                continue
            for name in [ent.get("name")] + list(ent.get("aliases") or []):
                if isinstance(name, str):
                    normalized = norm(name)
                    if normalized:
                        names.add(normalized)
    return names
