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
    "knowledge": ("knowledge",),
    "volumes": ("volumes",),
    "spatial": ("spatial_relations", "map_layout"),
}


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
        return data.get(keys[0], [] if keys[0] in (
            "chapters", "entities", "relations", "places", "concepts",
            "foreshadows", "realms", "knowledge", "volumes") else {})
    return {k: data.get(k) for k in keys}


def _count(value) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        return len(value)
    return 1 if value is not None else 0


def write_atlas(book: Path, data: dict) -> Path:
    """原子写出 atlas/ 与 manifest。返回 atlas 目录。"""
    target = atlas_dir(book)
    tmp = book / f".atlas.tmp.{os.getpid()}"
    old = book / f".atlas.old.{os.getpid()}"
    for d in (tmp, old):
        if d.exists():
            shutil.rmtree(d)
    tmp.mkdir()

    slices = {}
    for name in SLICES:
        value = _slice_value(data, name)
        (tmp / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        slices[name] = {"file": f"{name}.json", "count": _count(value), "sha256": _sha(value)}
    (tmp / MANIFEST).write_text(
        json.dumps({"schema_version": SCHEMA_VERSION, "slices": slices},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if target.exists():
        target.rename(old)
    tmp.rename(target)
    if old.exists():
        shutil.rmtree(old)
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
        raise SystemExit(f"缺少 {p}\n  先跑 merge.py --book {book} 生成 atlas 目录")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"{p} 不是合法 JSON：{e}")


def load_atlas(book: Path, needs=()):
    """按声明的域加载，返回顶层键字典（未声明的域不出现）。"""
    out = {}
    for name in needs:
        value = read_slice(book, name)
        if name == "spatial":
            out.update(value if isinstance(value, dict) else {})
        else:
            out[name] = value
    return out


ALL_DOMAINS = tuple(SLICES)


class AtlasStore:
    """按域懒加载的读取层。脚本声明 needs，避免整份档案进上下文。"""

    def __init__(self, book: Path, needs=()):
        self.book = Path(book)
        self.needs = tuple(needs)
        self._data = None

    @property
    def data(self) -> dict:
        if self._data is None:
            if manifest_path(self.book).is_file():
                self._data = load_atlas(self.book, self.needs)
            else:
                # 迁移期回退：旧书只有 data.json 时仍可读，按 needs 裁剪。
                # 阶段 5 会删掉这个分支。
                raw_path = self.book / "data.json"
                if not raw_path.is_file():
                    raise SystemExit(f"缺少 {manifest_path(self.book)} 与 {raw_path}\n"
                                     "  先跑 merge.py 生成 atlas 目录")
                raw = json.loads(raw_path.read_text(encoding="utf-8"))
                out = {}
                for name in self.needs:
                    if name == "spatial":
                        out.update({k: raw.get(k) for k in SLICES["spatial"]})
                    else:
                        keys = SLICES[name]
                        out[name] = raw.get(keys[0])
                self._data = out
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
