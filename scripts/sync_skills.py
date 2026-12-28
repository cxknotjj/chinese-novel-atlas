#!/usr/bin/env python3
"""sync_skills.py — 把 CLI 与渲染资源同步进各 skill 目录，让 skill 装完即用。

为什么要有这个脚本：

`npx skills add` 只拷贝 `skills/<name>/` 这一个目录。如果 SKILL.md 里写
`python scripts/chunk.py`，而 `scripts/` 留在仓库根，用户装完就找不到脚本。
所以脚本必须复制进 skill 本体。

但复制会带来第二个问题：副本与源码必然发散。有人改了 `scripts/merge.py`
却忘了同步，用户装到的就是旧逻辑。所以本脚本同时提供 `--check`：
CI 用它做契约检查，源码与副本不一致就直接失败。

用法：
    python scripts/sync_skills.py            # 同步（默认）
    python scripts/sync_skills.py --check    # 只检查，漂移则退出码 1
    python scripts/sync_skills.py --prune    # 同步时删掉副本里多余的文件
    python scripts/sync_skills.py --list     # 看每个 skill 该带什么
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import (load_css_source,  # noqa: E402  (与 build 共用拼接逻辑)
                                       render_merged_viewer)
from novel_atlas.schema import NON_ENTRY_SCRIPTS  # noqa: E402

# 副本里不需要的编译产物与空目录
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}

# 不是对外入口的脚本只有一份名单（novel_atlas/schema.py）。垫片 _bootstrap.py 随包分发
# （入口都 import 它）；其余的仓库维护 / 评测工具不进副本——留在副本里会误导 agent
# 去「重新同步」一个不存在的仓库，或装上就撞「找不到 gold set」。需要的人从仓库取。
NEVER_VENDOR = NON_ENTRY_SCRIPTS - {"_bootstrap.py"}

# 仓库源码是真实包 scripts/novel_atlas/；skill 受两级目录限制，由本脚本生成
# scripts/na_*.py 扁平副本。副本是生成产物，不能手改。
PACKAGE = ROOT / "scripts" / "novel_atlas"
# 只服务仓库侧文档生成/契约测试的模块，运行时不 import，不随 skill 分发。
# 按包内相对路径匹配：map/contracts.py、validate/schema.py 与顶层模块同名，
# 但它们是运行时必需的，按文件名一刀切会把它们连带剔除，且 --check 发现不了。
REPO_ONLY_MODULES = {"contracts.py", "schema.py", "cli_contract.py"}

VENDOR = {
    "novel-atlas": {
        "scripts": "all",
        "template": True,
        "references": [],
    },
}

# 素材文件平铺在 atlas-kit/ 下，web 集合由 manifest.json 决定；代码不写素材路径。
def _viewer_assets():
    manifest = ROOT / "atlas-kit" / "manifest.json"
    if not manifest.exists():
        return []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = []
    for a in data.get("assets", []) + data.get("support_assets", []):
        rel = a.get("file") or ""
        if a.get("web") and rel.startswith("resource_") and rel.lower().endswith(".webp"):
            files.append(rel)
    return sorted(files)


VIEWER_ASSETS = _viewer_assets()

# skill 自有文件：不参与同步，也绝不能被 prune 删掉。
# audit.py / atlas_map.py 是 skill 自己维护的包装脚本，源码不在 scripts/ 下；
# references/*.md 是六个流程的说明，.md 一律视为自有（见 is_own）。
OWN_REL = {"SKILL.md", "_VENDORED.md"}


def is_own(dst_root: Path, f: Path) -> bool:
    """判断副本里的文件是否属于 skill 自己（而非同步进来的）。"""
    rel = f.relative_to(dst_root).as_posix()
    # 手写的流程文档与入口：根目录的 SKILL.md / _VENDORED.md、references/*.md
    if rel in OWN_REL or rel.startswith("references/"):
        return True
    return rel in OWN_REL


BANNER = """<!-- 由 scripts/sync_skills.py 生成，请勿手改。 -->
<!-- 改逻辑请改仓库里的 scripts、template 或 atlas-kit，然后重跑同步脚本。 -->
"""


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]



def render_script(rel: str, data: bytes) -> bytes:
    """给生成副本加来源头；有 shebang 时保留在第一行，避免破坏可执行性。

    生成内容统一为 LF：仓库工作区可能是 CRLF，混进行尾会让 diff 和 --check
    出现无意义波动。
    """
    data = data.replace(b"\r\n", b"\n")
    header = (
        f"# 由 scripts/sync_skills.py 从 {rel} 生成，请勿手改。\n"
    ).encode("utf-8")
    if data.startswith(b"#!"):
        first, sep, rest = data.partition(b"\n")
        return first + sep + header + rest
    return header + data


def entry_scripts_generated() -> dict[str, bytes]:
    """把 scripts/ 下的入口脚本与 _bootstrap.py 生成为带来源头的副本。"""
    out: dict[str, bytes] = {}
    for src in sorted((ROOT / "scripts").iterdir()):
        if not src.is_file() or src.suffix != ".py":
            continue
        if src.name in NEVER_VENDOR or src.name.startswith("na_"):
            continue
        rel = f"scripts/{src.name}"
        out[rel] = render_script(rel, src.read_bytes())
    return out


def flat_name(rel: Path) -> str:
    """包内路径 → 扁平模块文件名。映射必须与 _bootstrap.py 的 Finder 一致：
    包 __init__ 生成 na_pkg_*.py，普通模块把包内路径用下划线连接。"""
    if rel.name == "__init__.py":
        dotted = "_".join(rel.parent.parts)
        return "na_pkg_root.py" if not dotted else f"na_pkg_{dotted}.py"
    return "na_" + "_".join(rel.with_suffix("").parts) + ".py"


def flatten_package() -> dict[str, bytes]:
    """把 scripts/novel_atlas/ 生成成 skill 需要的 scripts/na_*.py。

    生成文件带注释头，提醒不要手改。
    """
    out: dict[str, bytes] = {}
    for src in sorted(PACKAGE.rglob("*.py")):
        if any(part in EXCLUDE_DIRS for part in src.parts):
            continue
        rel = src.relative_to(PACKAGE)
        if rel.as_posix() in REPO_ONLY_MODULES:
            continue
        out[f"scripts/{flat_name(rel)}"] = render_script(
            f"scripts/novel_atlas/{rel.as_posix()}", src.read_bytes())
    return out


def packaged_manifest(data: dict) -> dict:
    """把源 atlas-kit manifest 裁成 skill 包可用的版本。

    源 kit 还有 worlds/ 与 render_map.py，但 skill 包只带 web 底件；包内
    manifest 若保留这些路径，新用户按它核对就会以为包缺件。
    """
    out = copy.deepcopy(data)
    main = []
    support = []
    files = []
    for key, bucket in (("assets", main), ("support_assets", support)):
        for asset in out.get(key) or []:
            rel = str(asset.get("file") or "")
            if (asset.get("web") and rel.startswith("resource_")
                    and (ROOT / "atlas-kit" / rel).is_file()):
                bucket.append(asset)
                files.append(rel)
    out["assets"] = main
    out["support_assets"] = support
    for key in ("worlds", "renderer", "asset_count"):
        out.pop(key, None)
    out["description"] = ("跨小说的通用底件层：web 素材随 skill 内置；"
                          "小说专名、势力、坐标由书目录的 atlas/spatial.json 管理。")
    out["style"] = (f"浅绛淡彩水墨 · {len(main)} 张主底件 + "
                    f"{len(support)} 张辅助底件 webp")
    out["raster_count"] = len(files)
    out["web_asset_count"] = len(files)
    return out


def generated(skill: str) -> dict[str, bytes]:
    """生成 skill 包里不能原样复制的文件：viewer、素材引用与扁平模块。"""
    out: dict[str, bytes] = {}
    entry = (ROOT / "template" / "viewer.js").read_text(encoding="utf-8")
    # 合并时保留功能模块注入位，build 才能按数据注入 85-collections.feature.js 等脚本。
    out["template/viewer.js"] = render_merged_viewer(
        entry, ROOT / "template" / "viewer.html").encode("utf-8")
    # 仓库 CSS 源是按职责拆的多个 *.css；skill 包两级目录限制下合并为单个 viewer.css。
    # 拼接逻辑与 build 共用 load_css_source，保证字节一致。
    out["template/viewer.css"] = load_css_source(
        ROOT / "template" / "viewer.html").encode("utf-8")

    manifest = ROOT / "atlas-kit" / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    packaged = packaged_manifest(data)
    out["atlas-kit/manifest.json"] = (
        json.dumps(packaged, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for a in packaged.get("assets", []) + packaged.get("support_assets", []):
        rel = a.get("file") or ""
        if a.get("web") and rel.startswith("resource_"):
            src = ROOT / "atlas-kit" / rel
            if src.exists():
                out["atlas-kit/" + rel] = src.read_bytes()
    out.update(entry_scripts_generated())
    out.update(flatten_package())
    return out


def iter_files(src: Path, skip_vendor_tools: bool = True):
    """按稳定顺序遍历目录，跳过编译产物。

    skip_vendor_tools=True 用于扫描**源**：仓库维护脚本不参与分发。
    扫描**副本**时必须传 False，否则残留的 sync_skills.py 会被这里遮住，
    永远查不出来也删不掉。
    """
    for p in sorted(src.rglob("*")):
        if p.is_dir():
            continue
        if any(part in EXCLUDE_DIRS for part in p.parts):
            continue
        if p.suffix in EXCLUDE_SUFFIX:
            continue
        if skip_vendor_tools and p.name in NEVER_VENDOR:
            continue
        yield p


def plan(skill: str) -> list[tuple[Path, Path]]:
    """返回该 skill 需要内置的 (源文件, 目标文件) 列表。"""
    spec = VENDOR[skill]
    dst_root = SKILLS / skill
    out: list[tuple[Path, Path]] = []

    sc = spec.get("scripts")
    if sc == "all":
        for f in sorted((ROOT / "scripts").iterdir()):
            if not f.is_file() or f.name in NEVER_VENDOR:
                continue
            # .py 一律由 generated() 渲染（带来源头）；这里只复制非脚本资产。
            if f.suffix == ".py" or f.name.startswith("na_"):
                continue
            if f.suffix == ".md":
                out.append((f, dst_root / "scripts" / f.name))
    elif isinstance(sc, list):
        for name in sc:
            out.append((ROOT / "scripts" / name, dst_root / "scripts" / name))

    if spec.get("template"):
        tpl = ROOT / "template"
        # viewer.css 由 generated() 从多个 *.css 拼接生成，不在这里原样复制
        for name in ("viewer.html",):
            out.append((tpl / name, dst_root / "template" / name))
        # 可选功能模块（如图鉴）随模板平铺分发，构建时按数据决定是否注入；
        # skill 包限制两级目录，不能放进子目录。
        for f in sorted(tpl.glob("*.feature.*")):
            if f.is_file():
                out.append((f, dst_root / "template" / f.name))
        # 模板级平铺静态资产（如 entity-tag-bio.svg）由 __ASSET__:template/<name> 引用。
        for f in sorted(tpl.glob("*.svg")):
            if f.is_file():
                out.append((f, dst_root / "template" / f.name))

    return out


def check(skill: str, verbose: bool) -> tuple[int, int, int]:
    """比较源与副本。返回 (缺失, 过期, 多余)。"""
    pairs = plan(skill)
    gen = generated(skill)
    dst_root = SKILLS / skill
    missing = outdated = extra = 0
    expected = {d for _, d in pairs} | {dst_root / rel for rel in gen}

    for src, dst in pairs:
        if not src.exists():
            print(f"  ✗ 源文件不存在：{src.relative_to(ROOT)}", file=sys.stderr)
            missing += 1
            continue
        if not dst.exists():
            missing += 1
            if verbose:
                print(f"  缺  {dst.relative_to(SKILLS)}")
        elif digest(src) != digest(dst):
            outdated += 1
            if verbose:
                print(f"  旧  {dst.relative_to(SKILLS)}")

    for rel, data in gen.items():
        dst = dst_root / rel
        if not dst.exists():
            missing += 1
            if verbose:
                print(f"  缺  {dst.relative_to(SKILLS)}")
            continue
        if dst.read_bytes() != data:
            outdated += 1
            if verbose:
                print(f"  旧  {dst.relative_to(SKILLS)}")

    for f in iter_files(dst_root, skip_vendor_tools=False):
        if f in expected or is_own(dst_root, f):
            continue
        extra += 1
        if verbose:
            print(f"  余  {f.relative_to(SKILLS)}")

    return missing, outdated, extra


def sync(skill: str, prune: bool) -> tuple[int, int]:
    pairs = plan(skill)
    gen = generated(skill)
    dst_root = SKILLS / skill
    written = 0
    for src, dst in pairs:
        if not src.exists():
            print(f"  ✗ 源文件不存在：{src.relative_to(ROOT)}", file=sys.stderr)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and digest(src) == digest(dst):
            continue
        shutil.copy2(src, dst)
        written += 1

    for rel, data in gen.items():
        dst = dst_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.read_bytes() == data:
            continue
        dst.write_bytes(data)
        written += 1

    with open(dst_root / "_VENDORED.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(BANNER)
        f.write(f"\n- 整体指纹：`{manifest_digest()}`\n")

    pruned = 0
    if prune:
        expected = {d for _, d in pairs} | {dst_root / rel for rel in gen}
        for f in list(iter_files(dst_root, skip_vendor_tools=False)):
            if f in expected or is_own(dst_root, f):
                continue
            f.unlink()
            pruned += 1
        for d in list(dst_root.rglob("__pycache__")):
            shutil.rmtree(d, ignore_errors=True)
        for d in sorted(dst_root.rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()

    return written, pruned


def manifest_digest() -> str:
    """所有内置文件的整体指纹，写进 _VENDORED.md 便于人工核对。"""
    h = hashlib.sha256()
    for skill in sorted(VENDOR):
        for src, _ in plan(skill):
            if src.exists():
                h.update(src.relative_to(ROOT).as_posix().encode())
                h.update(src.read_bytes())
        for rel, data in sorted(generated(skill).items()):
            h.update(("gen:" + rel).encode())
            h.update(data)
    return h.hexdigest()[:12]


def build_parser() -> argparse.ArgumentParser:
    """只建 parser，不解析参数；供 MCP / JSON Schema 反射使用。"""
    ap = argparse.ArgumentParser(description="把 CLI 同步进 skill 目录")
    ap.add_argument("--check", action="store_true", help="只检查漂移，不写入")
    ap.add_argument("--prune", action="store_true", help="删掉副本里已不存在的文件")
    ap.add_argument("--list", action="store_true", help="列出每个 skill 内置哪些文件")
    ap.add_argument("--verbose", action="store_true", help="打印每个文件")
    ap.add_argument("skill", nargs="*", help="只处理指定 skill（默认全部）")
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()

    targets = args.skill or sorted(VENDOR)
    unknown = [t for t in targets if t not in VENDOR]
    if unknown:
        print(f"未知 skill：{', '.join(unknown)}", file=sys.stderr)
        print(f"可用的：{', '.join(sorted(VENDOR))}", file=sys.stderr)
        return 2

    if args.list:
        for skill in targets:
            pairs = plan(skill)
            size = sum(s.stat().st_size for s, _ in pairs if s.exists())
            print(f"{skill:16s} {len(pairs):3d} 个文件  {size / 1024:7.0f} KB")
            for src, _ in pairs:
                if args.verbose:
                    print(f"    {src.relative_to(ROOT)}")
        return 0

    if args.check:
        total = 0
        for skill in targets:
            m, o, e = check(skill, args.verbose)
            drift = m + o + e
            total += drift
            flag = "OK  " if drift == 0 else "漂移"
            print(f"{flag} {skill:16s} 缺 {m} · 旧 {o} · 余 {e}")
            if drift and not args.verbose:
                print(f"     修正：python scripts/sync_skills.py {skill}")
        if total:
            print(f"\n共 {total} 处漂移。skill 与源码不一致。", file=sys.stderr)
            return 1
        print(f"\n{len(targets)} 个 skill 与源码一致（指纹 {manifest_digest()}）")
        return 0

    for skill in targets:
        w, p = sync(skill, args.prune)
        note = f"，清理 {p} 个多余文件" if p else ""
        if w or p:
            print(f"同步 {skill:16s} 写入 {w} 个{note}")
        else:
            print(f"同步 {skill:16s} 已是最新")
    print(f"\n指纹 {manifest_digest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
