# 由 scripts/sync_skills.py 从 scripts/novel_atlas/map/context.py 生成，请勿手改。
"""项目根定位与 atlas-kit 资源清单：地图相关脚本的公共入口。"""

from __future__ import annotations

import os
from pathlib import Path

from ..book import read_json


def find_project_root(explicit: str | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("NOVEL_ATLAS_ROOT")
    if env:
        candidates.append(Path(env))
    # 本模块所在目录：仓库形态在 scripts/novel_atlas/map/，扁平分发在 <SKILL_DIR>/scripts/，
    # 向上都会走到同时带 atlas-kit 与 scripts/build.py 的那一层，所以不用区分形态
    candidates.append(Path(__file__).resolve().parent)
    candidates.append(Path.cwd())
    for cand in candidates:
        cand = cand.expanduser().resolve()
        for p in [cand, *cand.parents]:
            # 唯一结构：atlas-kit 下平铺的 resource_*.webp。
            if ((p / "atlas-kit" / "manifest.json").is_file()
                    and any((p / "atlas-kit").glob("resource_*.webp"))
                    and (p / "scripts" / "build.py").is_file()):
                return p
    raise SystemExit(
        "找不到 Novel Atlas 项目根：需要同时包含 atlas-kit/manifest.json、"
        "atlas-kit/resource_*.webp 与 scripts/build.py。\n"
        "也可设置 NOVEL_ATLAS_ROOT=<项目根>。"
    )


def atlas_asset_ids(root: Path) -> tuple[set[str], set[str]]:
    kit = read_json(root / "atlas-kit" / "manifest.json")
    web = [a for a in (kit.get("assets", []) + kit.get("support_assets", []))
           if a.get("web")]
    png_ids = {a["id"] for a in web}
    support_ids = {a["id"] for a in web if a.get("type") == "support" or a.get("role")}
    return png_ids, support_ids


def atlas_asset_types(root: Path) -> dict[str, str]:
    """manifest 里 web 资产的 id → type，供地图审计区分建筑/景物与背景件。"""
    kit = read_json(root / "atlas-kit" / "manifest.json")
    web = [a for a in (kit.get("assets", []) + kit.get("support_assets", []))
           if a.get("web")]
    return {a["id"]: a.get("type", "") for a in web if a.get("id")}
