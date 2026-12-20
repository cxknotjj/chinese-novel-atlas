# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places/report.py 生成，请勿手改。
"""地点 level 的终端渲染与报告文件（措辞是对外契约，改动会影响用户脚本的 grep）。"""

from __future__ import annotations

from pathlib import Path


def print_audit(result: dict, quiet: bool = False) -> None:
    print(f"地点 level 审计：{result['total']} 个地点 · {len(result['roots'])} 个根"
          f" · 结构问题 {len(result['issues'])} · 较可能线索 {len(result['hints'])}"
          f" · 邻接参考 {len(result['neighbors'])}")
    print("  根：" + "、".join(f"{r['name']}(L{r['level']})" for r in result["roots"]))
    if not quiet:
        for x in result["issues"]:
            print(f"  ✗ [{x['code']}] {x['place']}：{x['detail']}")
        for x in result["hints"]:
            print(f"  ? [{x['code']}] {x['place']}：{x['detail']}")
        if result["neighbors"]:
            names = "、".join(x["place"] for x in result["neighbors"][:10])
            print(f"  · 邻接/方向参考 {len(result['neighbors'])} 条（通常不是父级）：{names}"
                  + ("…" if len(result["neighbors"]) > 10 else ""))


def audit_report(result: dict, path: Path) -> None:
    lines = ["# 地点 level 审计报告", "",
             f"- 地点 {result['total']} · 根 {len(result['roots'])}"
             f" · 结构问题 {len(result['issues'])}"
             f" · 较可能线索 {len(result['hints'])}"
             f" · 邻接参考 {len(result['neighbors'])}", "",
             "## 根节点", ""]
    lines += [f"- {r['name']}（`{r['id']}`）L{r['level']}" for r in result["roots"]]
    lines += ["", "## 结构问题", ""]
    lines += ([f"- **{x['code']}** {x['place']}：{x['detail']}" for x in result["issues"]]
              or ["- 无"])
    lines += ["", "## 较可能线索（简介 / 首现 / 重名）", "",
              "> 简介只按「包含」语气和 level 筛候选；是否改 `parent` 要回原文确认。", ""]
    if result["hints"]:
        lines += ["| 类型 | 地点 | 说明 |", "|---|---|---|"]
        for x in result["hints"]:
            lines.append(f"| {x['code']} | {x['place']} | {x['detail']} |")
    else:
        lines.append("- 无")
    lines += ["", "## 邻接 / 方向参考（通常不是父级）", ""]
    if result["neighbors"]:
        lines += ["| 地点 | 说明 |", "|---|---|"]
        for x in result["neighbors"]:
            lines.append(f"| {x['place']} | {x['detail']} |")
    else:
        lines.append("- 无")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def print_rows(rows, quiet: bool):
    for p, got, why, ok in rows:
        mark = "✓" if ok else "✗"
        lv = got.get("level", "-")
        br = got.get("branch", "-")
        if not quiet:
            print(f"  {mark} {p.get('id'):<26} {p.get('name', ''):<12} "
                  f"L{lv} {br:<10} {why}")


def print_summary(todo, filled, unknown, broken, root_suspects, total):
    print(f"\n待补 {len(todo)} 个地点：可推导 {len(filled)} · 需人工判定 {len(unknown)}"
          f"（总 {total}）")
    if unknown:
        print("  需人工补 parent 或类型的地点：" +
              "、".join(f"{p.get('name')}({why})" for p, why in unknown[:8]) +
              ("…" if len(unknown) > 8 else ""))
    if broken:
        print("  level 结构错误：" +
              "、".join(f"{p.get('name')}({p.get('id')}) L{p['level']} 没有 parent"
                       for p in broken[:8]) +
              ("…" if len(broken) > 8 else ""))
    if root_suspects:
        print("  疑似缺父级的 L1 结构：" +
              "、".join(f"{p.get('name')}({p.get('id')})" for p in root_suspects[:8]) +
              ("…" if len(root_suspects) > 8 else ""))


def write_derive_report(path: Path, data_path: Path, todo, filled, unknown,
                        broken, root_suspects, rows) -> None:
    lines = ["# 地点 level 推导报告", "",
             f"- 数据：`{data_path.as_posix()}`",
             f"- 待补 {len(todo)} · 可推导 {len(filled)} · 需人工 {len(unknown)}"
             f" · level 结构错误 {len(broken)} · L1 结构 {len(root_suspects)}", "",
             "| id | 名称 | 父级 | 推导 level | 推导 branch | 依据 | 状态 |",
             "|---|---|---|---|---|---|---|"]
    for p, got, why, ok in rows:
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s |" % (
            p.get("id"), p.get("name"), p.get("parent") or "-",
            got.get("level", "-"), got.get("branch", "-"), why,
            "已推导" if ok else "需人工"))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"  报告 {path}")


def print_written(target, count: int) -> None:
    print(f"  写入 {target}")
    print(f"  推导结果写入 place_levels.overrides.json（{count} 条），下次 merge 会读回")
