# 由 scripts/sync_skills.py 从 scripts/novel_atlas/store.py 生成，请勿手改。
"""Atlas 目录读写层：把档案按域拆成 JSON 切片。

本模块是内部实现，对外入口是 slices.py 与 AtlasStore。仓库与安装包两种分发形态
下的导入由 _bootstrap.py 负责，不要把 na_* 文件当 CLI 直接执行。

切片按「领域」拆，不按页面拆：页面共享数据，按页面拆会重复存储并产生同步问题。
data.json 在迁移期仍是权威产物，atlas/ 由它确定性生成；阶段 5 之后反过来。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from .batches import batch_sort_key

SCHEMA_VERSION = 3
ATLAS_DIR = "atlas"
MANIFEST = "manifest.json"

# 切片名 → data.json 里的顶层键。spatial 把两个空间字段合成一个域。
SLICES = {
    "meta": ("meta",),
    "chapters": ("chapters",),
    "entities": ("entities",),
    "relations": ("relations",),
    "places": ("places",),
    "concepts": ("concepts",),
    "foreshadows": ("foreshadows",),
    "realms": ("realms",),
    "families": ("families",),
    "excluded": ("excluded",),
    "view_index": ("view_index",),
    "knowledge": ("knowledge",),
    "volumes": ("volumes",),
    "spatial": ("spatial_relations", "map_layout"),
    "collections": ("collections",),
    "entity_mentions": ("entity_mentions",),
    "entity_briefs": ("entity_briefs",),
}

# 可选切片：只有书有对应内容才写；老书没有这个文件，读取时跳过。
OPTIONAL_SLICES = frozenset({"collections", "entity_mentions", "entity_briefs"})
# 只留在 atlas 供 CLI / 校验、绝不注入页面的切片。
NON_WEB_SLICES = frozenset({"entity_mentions"})


def atlas_dir(book: Path) -> Path:
    return book / ATLAS_DIR


def manifest_path(book: Path) -> Path:
    return atlas_dir(book) / MANIFEST


def _canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _sha(obj) -> str:
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def _slice_value(data: dict, name: str):
    keys = SLICES[name]
    if len(keys) == 1:
        return data.get(keys[0], [] if name in OPTIONAL_SLICES or keys[0] in (
            "chapters", "entities", "relations", "places", "concepts",
            "foreshadows", "realms", "families", "excluded",
            "knowledge", "volumes", "collections") else {})
    return {k: data.get(k) for k in keys}


def _count(value) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        return len(value)
    return 1 if value is not None else 0


def atomic_write_text(path, text, *, encoding="utf-8", newline=None):
    """写同目录临时文件再 os.replace；失败清理临时文件并保留旧文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        with open(tmp, "w", encoding=encoding, newline=newline) as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return path


def replace_dir(tmp: Path, target: Path) -> Path:
    """用同父目录的 tmp 替换 target 目录；失败恢复旧目录，成功后清掉备份。"""
    tmp, target = Path(tmp), Path(target)
    old = target.with_name(f".{target.name}.old.{os.getpid()}")
    if old.exists():
        shutil.rmtree(old)
    moved_old = False
    if target.exists():
        target.rename(old)
        moved_old = True
    try:
        tmp.rename(target)
    except BaseException:
        if moved_old and old.exists() and not target.exists():
            old.rename(target)
        raise
    if old.exists():
        shutil.rmtree(old)
    return target


def write_atlas(book: Path, data: dict) -> Path:
    """原子写出 atlas/ 与 manifest。返回 atlas 目录。"""
    target = atlas_dir(book)
    tmp = book / f".atlas.tmp.{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()

    slices = {}
    for name in SLICES:
        value = _slice_value(data, name)
        # 可选切片没有内容时不写出，manifest 也不记——无声明书的 atlas 逐字节不变。
        if name in OPTIONAL_SLICES and not value:
            continue
        (tmp / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        slices[name] = {"file": f"{name}.json", "count": _count(value), "sha256": _sha(value)}
    (tmp / MANIFEST).write_text(
        json.dumps({"schema_version": SCHEMA_VERSION, "slices": slices},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        replace_dir(tmp, target)
    except BaseException:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
        raise
    return target


def load_manifest(book: Path) -> dict:
    p = manifest_path(book)
    if not p.is_file():
        raise SystemExit(f"缺少 {p}\n  先跑 merge.py --book {book} 生成 atlas 目录")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")


def read_slice(book: Path, name: str):
    if name not in SLICES:
        raise SystemExit(f"未知切片 {name}；可选：{', '.join(SLICES)}")
    p = atlas_dir(book) / f"{name}.json"
    if not p.is_file():
        if name in OPTIONAL_SLICES:
            return []
        raise SystemExit(f"缺少 {p}\n  先跑 merge.py --book {book} 生成 atlas 目录")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")


def load_atlas(book: Path, needs=()):
    """按声明的域加载，返回顶层键字典（未声明的域不出现）。"""
    out = {}
    for name in needs:
        if name in OPTIONAL_SLICES and not (atlas_dir(book) / f"{name}.json").is_file():
            continue
        value = read_slice(book, name)
        if name == "spatial":
            out.update(value if isinstance(value, dict) else {})
        else:
            out[name] = value
    return out


ALL_DOMAINS = tuple(SLICES)


def batch_files(book: Path) -> list[Path]:
    """书目录下的抽取批次。批次是 atlas 的真相源，决定「下一步该 merge 还是 migrate」。"""
    out = book / "out"
    return sorted(out.glob("batch-*.json"), key=batch_sort_key) if out.is_dir() else []


def missing_atlas_message(book: Path) -> str:
    """缺 atlas/ 时的下一步提示。

    三种状态分开说，别一律叫去 migrate：migrate 只适用于「批次出现之前的老书」，
    有批次的书用它会把 data.json 这份旧快照当成结果重建，跑完还能出图，
    看不出拿到的是几天前的数据。
    """
    mp = manifest_path(book)
    batches = batch_files(book)
    if batches:
        return (f"缺少 {mp}\n"
                f"  这本书有 {len(batches)} 个批次但还没合并：先跑\n"
                f"  python \"<SKILL_DIR>/scripts/merge.py\" --book \"{book}\"\n"
                "  atlas/ 只由 merge.py 生成；目录里的 data.json 是上一次合并的旧快照，"
                "不要用它重建")
    if (book / "data.json").is_file():
        return (f"这本书只有 data.json，还没有 atlas/\n"
                f"  先运行：python \"<SKILL_DIR>/scripts/slices.py\" --book \"{book}\" migrate\n"
                "  迁移会生成 atlas/ 并删除旧 data.json；之后所有命令只认 atlas。")
    return (f"缺少 {mp}\n"
            f"  这本书还没有可合并的批次：先按 references/analyze.md 用 chunk.py 分章、"
            f"写 out/batch-*.json，再跑\n"
            f"  python \"<SKILL_DIR>/scripts/merge.py\" --book \"{book}\"\n"
            "  流程跑完之前不会生成页面")


def atlas_stale_reason(book: Path, slack: float = 1.0) -> str:
    """批次是否比 atlas 新。返回空串表示不旧。

    merge.py 写完 atlas 才算「流程走完」；之后有人补批次却没重跑 merge，
    atlas 就是半成品。这里给 build / export 一个统一判据。
    """
    from .mentions import mention_batch_files
    mp = manifest_path(book)
    batches = batch_files(book)
    inputs = list(batches) + [p for _, p in mention_batch_files(Path(book) / "out")]
    if not mp.is_file() or not inputs:
        return ""
    try:
        newest = max(p.stat().st_mtime for p in inputs)
        made = mp.stat().st_mtime
    except OSError:
        return ""
    if newest <= made + slack:
        return ""
    newest_name = max(inputs, key=lambda p: p.stat().st_mtime).name
    return (f"atlas 比批次旧：{newest_name} 在上一次 merge 之后又被改过\n"
            f"  先重跑 python \"<SKILL_DIR>/scripts/merge.py\" --book \"{book}\""
            "（数据要重新合并才和批次一致）")


class AtlasStore:
    """按域懒加载的读取层。脚本声明 needs，避免整份档案进上下文。"""

    def __init__(self, book: Path, needs=()):
        self.book = Path(book)
        self.needs = tuple(needs)
        self._data = None

    @property
    def data(self) -> dict:
        if self._data is None:
            if not manifest_path(self.book).is_file():
                raise SystemExit(missing_atlas_message(self.book))
            self._data = load_atlas(self.book, self.needs)
        return self._data

    def require(self, *names) -> dict:
        """运行中发现还需要别的域：增量加载，不重复读已加载的切片。"""
        adding = tuple(n for n in names if n not in self.needs)
        if adding:
            self.needs += adding
            self._data = None
        return self.data


def check_atlas(book: Path, data: dict | None = None) -> list[str]:
    """核对 manifest 与切片内容；给出 data 时再与源数据比对条数。"""
    errors = []
    manifest = load_manifest(book)
    if manifest.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"manifest schema_version 应为 {SCHEMA_VERSION}，当前 {manifest.get('schema_version')}")
    for name, info in (manifest.get("slices") or {}).items():
        p = atlas_dir(book) / info.get("file", "")
        if not p.is_file():
            errors.append(f"切片 {name} 缺少文件 {p.name}")
            continue
        try:
            value = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            errors.append(f"切片 {name} 不是合法 JSON")
            continue
        if _sha(value) != info.get("sha256"):
            errors.append(f"切片 {name} 内容与 manifest 校验和不一致")
        if _count(value) != info.get("count"):
            errors.append(f"切片 {name} 条数与 manifest 不一致")
        if data is not None and name in SLICES:
            expected = _count(_slice_value(data, name))
            if expected != info.get("count"):
                errors.append(f"切片 {name} 与 data.json 条数不一致")
    return errors
