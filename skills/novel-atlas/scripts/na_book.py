# 由 scripts/sync_skills.py 从 scripts/novel_atlas/book.py 生成，请勿手改。
"""书的统一寻址：所有 CLI 只认一个位置参数 `--book <书目录>`。

为什么要有这一层：

同一本书在旧版 CLI 里有五种写法（位置参数 dir、位置参数 path、`--data`、
`--dir`、`--batch` + `--chapters` + `--meta`），每条命令都要重新拼一次路径。
拼错不报错、静默写到别处，是这套脚本最常见的出错方式。

现在把「一本书」当成一等对象：书目录里有约定好的文件名，脚本自己去找。
调用方只需要记住 `--book output/书名`。

书目录的约定（由 chunk / merge 产出，脚本不再让人手填）：

    <book>/meta.json          这本书的身份（书名/作者/题材/平台/状态）
    <book>/atlas/             档案主体（按域切片 + manifest）
    <book>/chapters/ch-*.txt  分章原文
    <book>/chapters-batch/batch-NN.txt  每批 10 章合并原文（chunk 派生，供子 agent 一次 Read）
    <book>/out/batch-*.json   抽取批次
    <book>/chunk-meta.json    分章元信息
    <book>/anomalies.json     疑点索引
    <book>/realms.json        境界体系

`meta.json` 与 `atlas/meta.json` 里的 `meta` 分工：

    meta.json          是**输入**：人写一次，之后所有命令都读它，不再重复传参
    atlas/meta.json    是**产物**：merge 每次按「命令行 > meta.json > 默认」重算并写回

这样 `--genre` / `--platform` / `--status` 只需要在第一次出现；之后为补数据
重跑 merge（改批次、补 `realms.json`、调 `merge_overrides.json`）不会再把它们
静默重置成「未标注」。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from .store import atomic_write_text

#: 抽取置信度的三档。只用于分流人工复核，不参与任何门禁——写错枚举才是错误，
#: 标低了不是。合并同一断言时取**最差**一档（一条低置信证据就足以拉低结论）。
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}
CONFIDENCE_OF = {v: k for k, v in CONFIDENCE_RANK.items()}


def add_book(ap, help_text: str = "书目录（含 atlas/ / chapters/ / out/）",
             required: bool = True, hidden: bool = False) -> None:
    """给 argparse 加上统一的 --book。

    有子命令的脚本要两边都加：主 parser 上一次（`--book X audit`），每个子 parser
    上一次且 `hidden=True`（`audit --book X`）。子 parser 用 SUPPRESS 的默认值，
    没传时不会把主 parser 已经设好的值覆盖成 None——与 `add_json` 同一个模式。
    """
    if hidden:
        ap.add_argument("--book", default=argparse.SUPPRESS, metavar="DIR",
                        help=argparse.SUPPRESS)
        return
    ap.add_argument("--book", required=required, metavar="DIR", help=help_text)


def _book_dir_for(file: Path) -> Path:
    """从误传的文件往上找真正的那一层书目录。

    最常见的误传是旧习惯 `--book <书>/data.json`（父目录就是书目录），但也有人
    传 `<书>/atlas/places.json` 或 `<书>/chapters/ch-0001.txt`——此时父目录是
    数据目录，照它去跑下一步只会得到「缺少 <书>/atlas/atlas/manifest.json」，
    把用户带进更深的死胡同。所以按「最近的、含档案迹象的祖先」来提示。
    """
    for cand in [file.parent, *file.parent.parents]:
        if ((cand / "atlas" / "manifest.json").is_file()
                or (cand / "data.json").is_file()
                or (cand / "chapters").is_dir()):
            return cand
    return file.parent


def book_of(value) -> Path:
    """把 --book 解析成存在的书目录。

    相对路径按**当前工作目录**解析，这是最容易踩的坑：agent 的 cwd 一旦不在
    项目根，所有命令都会报「找不到书目录」，而报错里不提 cwd 的话要猜好几轮。
    所以这里把 cwd、同目录的其他书、以及绝对路径写法一起给出来。
    """
    p = Path(value).expanduser()
    if p.is_file():
        raise SystemExit(f"--book 要传书目录，不是文件：{p}\n  正确写法：--book {_book_dir_for(p)}")
    if not p.is_dir():
        cwd = Path.cwd()
        lines = [f"找不到书目录 {p}", f"  当前目录 {cwd}（--book 的相对路径按它解析）"]
        parent = p.parent if str(p.parent) not in ("", ".") else cwd
        if parent.is_dir():
            # 「书」的判据放宽到 chapters/：刚分完章、还没 merge 的书也该列出来，
            # 否则新手在第一步打错字时，提示里恰好没有他刚建的那本。
            peers = sorted(x.name for x in parent.iterdir()
                           if x.is_dir()
                           and ((x / "atlas" / "manifest.json").is_file()
                                or (x / "chapters").is_dir()))
            if peers:
                shown = "、".join(peers[:8]) + ("…" if len(peers) > 8 else "")
                lines.append(f"  {parent} 下有这些书：{shown}")
        lines.append(f"  绝对路径写法：--book {p if p.is_absolute() else cwd / p}")
        raise SystemExit("\n".join(lines))
    return p.resolve()


def data_file(book: Path, must: bool = True) -> Path:
    p = book / "data.json"
    if must and not p.is_file():
        raise SystemExit(f"缺少 {p}\n  先跑 merge.py --book {book} 生成档案")
    return p


_MISSING = object()


def read_json(path, default=_MISSING):
    """读一份 JSON。缺文件时返回 default；没给 default 就报错。

    报错统一走 SystemExit 并带路径与解析位置：调用方是写小说的人和上层 agent，
    裸 traceback 只会让人去翻 Python 文档。

    default 用哨兵而不是 None：`{}` 与 `None` 都是合法的缺省值，用 None 当
    「没给」就分不出「缺文件时返回 None」和「缺文件时报错」。
    """
    p = Path(path)
    if not p.is_file():
        if default is not _MISSING:
            return default
        raise SystemExit(f"找不到文件：{p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")


def load_data(book: Path) -> dict:
    return read_json(data_file(book))


def chapters_dir(book: Path) -> Path:
    p = book / "chapters"
    if not p.is_dir():
        raise SystemExit(f"缺少 {p}\n  先跑 chunk.py --book {book} --src <原文.txt>")
    return p


def chapter_files(path) -> list[tuple[int, Path]]:
    """按章号排序的 (章号, 文件)。path 可以是书目录，也可以是 chapters/ 本身。

    章号从文件名 `ch-<N>.txt` 取，不按排序位置：补章后 `ch-0010` 会排在
    `ch-0002` 前面。目录不存在时返回空列表，由调用方决定是报错还是当空书。
    """
    d = Path(path)
    if d.name != "chapters" and (d / "chapters").is_dir():
        d = d / "chapters"
    out = []
    for p in d.glob("ch-*.txt"):
        m = re.search(r"ch-(\d+)", p.name)
        if m:
            out.append((int(m.group(1)), p))
    return sorted(out)


def read_chapters(path, up_to=None) -> list[tuple[int, str]]:
    """按章号升序读出 (章号, 原文)。up_to 只收章号不超过它的章节。

    `errors="replace"`：原文本地编码千奇百怪，半个坏字节不该让整本书读不出来。
    """
    out = []
    for ch, p in chapter_files(path):
        if up_to is not None and ch > up_to:
            continue
        out.append((ch, p.read_text(encoding="utf-8", errors="replace")))
    return out


def chunk_meta(book: Path):
    """chunk-meta.json；不存在时返回 None（校验时是可选项）。"""
    p = book / "chunk-meta.json"
    return p if p.is_file() else None


def batch_file(book: Path, value: str) -> Path:
    """--batch 既接受批次名（batch-01），也接受现成路径。"""
    p = Path(value)
    if p.is_file():
        return p
    name = value if p.suffix == ".json" else f"{value}.json"
    p = book / "out" / name
    if not p.is_file():
        raise SystemExit(f"找不到批次 {value}：既不是现成文件，也不在 {book / 'out'}")
    return p


def anomalies_file(book: Path, must: bool = False) -> Path:
    p = book / "anomalies.json"
    if must and not p.is_file():
        raise SystemExit(f"缺少 {p}\n  先跑 anomalies.py --book {book}")
    return p


def out_path(book: Path, value: str, default: str) -> Path:
    """--out 只表示产物目录：给了就用，没给就用书目录下的默认位置。"""
    return Path(value) if value else book / default


# ---- 书身份（meta.json） -------------------------------------------------
#
# 这五项是「这本书是什么」，不是「这次调用做什么」。让人每次手打有三个后果：
# 忘传 → meta 被重置成默认值且不报错（静默数据损坏）；重跑 → 两次合并结果不一致；
# 命令变长 → 记错参数的窗口变大。所以它们挪进 meta.json，命令行只作临时覆盖。

PROFILE_FIELDS = ("title", "author", "genre", "platform", "status")

PROFILE_DEFAULTS = {"genre": "未标注", "platform": "", "status": "完结"}


def meta_file(book: Path) -> Path:
    return book / "meta.json"


def read_meta(book: Path) -> dict:
    """读 meta.json；没有就当空档案（老书目录照样能跑）。"""
    p = meta_file(book)
    if not p.is_file():
        return {}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")
    if not isinstance(doc, dict):
        raise SystemExit(f"{p} 顶层应为对象，实际是 {type(doc).__name__}")
    return doc


def write_meta(book: Path, values: dict) -> Path:
    """合并写回 meta.json：空值不覆盖已有非空值，其余键原样保留。"""
    p = meta_file(book)
    doc = read_meta(book)
    changed = False
    for k, v in values.items():
        if v in (None, "", []):
            continue
        if doc.get(k) != v:
            doc[k] = v
            changed = True
    if changed or not p.is_file():
        doc.setdefault("schema_version", 1)
        from datetime import datetime, timezone

        doc["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        atomic_write_text(p, json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
    return p


def clear_meta_keys(book: Path, keys) -> Path:
    """从 meta.json 删除指定键；无变化且文件已存在时不写。

    与 write_meta 的差异：write_meta 跳过空值（用于「命令行覆盖」语义），
    本函数用于显式撤销某个持久配置（如 build.py --bg-image "" 清空背景图）。
    """
    p = meta_file(book)
    doc = read_meta(book)
    removed = [k for k in keys if k in doc]
    for k in removed:
        doc.pop(k, None)
    if removed or not p.is_file():
        doc.setdefault("schema_version", 1)
        from datetime import datetime, timezone

        doc["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        atomic_write_text(p, json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
    return p


def resolve_profile(book: Path, overrides: dict) -> tuple[dict, dict]:
    """按「命令行 > meta.json > 默认」求出书身份。

    返回 (values, origins)：values 是最终值，origins 记录每项来自哪里
    （cli / meta / default），供入口打印「这次用的是哪来的」。
    """
    meta = read_meta(book)
    # 书名等于源文件名时视为「没填」：那是切章从文件名抄来的默认值。
    # 文件名常是处理后的代号（gzr_normalized.txt），照它取名页面上会出现一个
    # 没人认识的书名；真正的书名在书名页（front-matter 的「书名：…」）。
    sf = str(meta.get("source_file") or "").strip()
    if sf and meta.get("title") and meta["title"] == Path(sf).stem:
        meta = {**meta, "title": ""}
    values, origins = {}, {}
    for k in PROFILE_FIELDS:
        raw = overrides.get(k) or ""
        if raw:
            values[k], origins[k] = raw, "cli"
        elif meta.get(k):
            values[k], origins[k] = meta[k], "meta"
        else:
            values[k], origins[k] = PROFILE_DEFAULTS.get(k, ""), "default"
    return values, origins


# ---------------- --json 输出 ----------------
#
# 这些脚本原本只打印给人看的对齐文本。要给上层（MCP / 其它程序）用时，
# 靠正则解析文本既脆弱又容易随文案改动失效，所以统一加 --json。
#
# 外壳固定四个键，其余字段由各脚本自己补：
#   ok       退出码是否为 0
#   status   ok / needs_attention / error
#   command  脚本名（有子命令时写成 "realms check"）
#   book     书目录的绝对路径
#
# status 区分 needs_attention 的原因：退出码 1 在多数脚本里表示「数据有问题、
# 需要人工处理」，不是脚本本身故障；上层不该把它当工具坏了去重试。

def add_json(ap, hidden: bool = False) -> None:
    """加 --json。

    有子命令的脚本要两边都加：主 parser 上一次（`--book X --json scan`），每个子
    parser 上一次（`--book X scan --json`）。子 parser 用 SUPPRESS 的默认值，
    没传时不会把主 parser 已经设好的 True 覆盖成 False。
    """
    if hidden:
        ap.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help=argparse.SUPPRESS)
    else:
        ap.add_argument("--json", action="store_true",
                        help="以 JSON 输出结构化结果（字段见 SKILL.md「--json 契约」）")


def emit_json(command: str, book, code: int, status: str | None = None, **fields) -> None:
    payload = {
        "ok": code == 0,
        "status": status or ("ok" if code == 0 else ("needs_attention" if code == 1 else "error")),
        "command": command,
        "book": str(book),
    }
    payload.update({k: v for k, v in fields.items() if v is not None})
    print(json.dumps(payload, ensure_ascii=False, indent=2))
