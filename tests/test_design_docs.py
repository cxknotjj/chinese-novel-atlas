"""design/ 方案文档的门禁。

规则见 AGENTS.md「开发流程与内部方案」与 design/TEMPLATE.md 开头的使用说明：
路径是 design/<module>/<yyyymmdd>-<feature>.<status>.md，状态只有 wip / active / superseded；
ACTIVE 方案不能留占位和待验证项；带 .wip.md 的方案不能进默认分支。
"""

import os
import re
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "design"
TEMPLATE = "TEMPLATE.md"
DEFAULT_BRANCH = "master"
FILENAME = re.compile(
    r"^(?P<date>\d{8})-(?P<feature>[a-z0-9]+(?:-[a-z0-9]+)*)"
    r"\.(?P<status>wip|active|superseded)\.md$")
# 这些目录不是代码模块：相关的方案归到 project，不单独建模块目录
RESERVED_MODULES = {"design", "demo", "docs", "output", "novals"}
META_KEYS = ("状态", "创建日期", "所属模块", "需求来源")
# 必备的二级章节：某个二级标题里出现这个词即可，序号和其余用词不校验
REQUIRED_SECTIONS = ("原始诉求", "目标与边界", "现状", "方案", "影响范围",
                     "测试计划与结果", "决策记录")
# 某一节正文里必须出现的小标题：(所在章节, 小标题)
REQUIRED_LABELS = (("目标与边界", "非目标"),)
PENDING = "待验证"
PLACEHOLDER = "〔"
DATED = re.compile(r"\d{4}-\d{2}-\d{2}")


def validate_path(repo_root, design_root, path):
    """返回 (问题, 信息)。没有问题时问题为 None；模板的信息也是 None。"""
    rel = path.relative_to(design_root).as_posix()
    if rel == TEMPLATE:
        return None, None
    parts = path.relative_to(design_root).parts
    match = FILENAME.fullmatch(path.name)
    if len(parts) != 2 or match is None:
        return f"方案必须是 design/<module>/<yyyymmdd>-<feature>.<status>.md：{rel}", None
    try:
        created = datetime.strptime(match["date"], "%Y%m%d").date()
    except ValueError:
        return f"文件名里的日期不合法：{rel}", None
    module, status = parts[0], match["status"]
    # 已被替代的方案留着作历史，它的模块目录后来被删了也不算错
    module_ok = module == "project" or (
        module not in RESERVED_MODULES and not module.startswith((".", "_"))
        and ((repo_root / module).is_dir() or status == "superseded"))
    if not module_ok:
        return f"模块 {module} 不是仓库根下的真实目录：{rel}", None
    return None, (module, created, status)


def section_text(text, keyword):
    """二级标题里含 keyword 的那一节正文，到下一个二级标题为止。"""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = keyword in line
        elif inside:
            out.append(line)
    return "\n".join(out)


def meta_value(text, key):
    match = re.search(rf"^\|\s*{re.escape(key)}\s*\|\s*(.*?)\s*\|\s*$", text, re.MULTILINE)
    return match.group(1) if match else None


def strip_code_spans(text):
    """去掉反引号里的内容：用 `〔〕` 提到占位符的写法，不算留有占位。"""
    return re.sub(r"`[^`\n]*`", "", text)


def is_pending(cell):
    """结果一栏还没回写：去掉加粗等标记后以「待验证」开头。"""
    return re.match(rf"^[\s*_]*{PENDING}", cell) is not None


def pending_results(section):
    """「测试计划与结果」一节里，结果一栏仍写着「待验证」的行。"""
    rows = []
    for line in section.splitlines():
        if line.lstrip().startswith("|"):
            result = line.strip().strip("|").split("|")[-1]
            if is_pending(result):
                rows.append(result.strip())
    return rows


def check_doc(path, module, created, status):
    """返回单份方案的问题列表；空列表表示通过。"""
    text = path.read_text(encoding="utf-8-sig")
    errors = []
    if not re.search(r"^# \S", text, re.MULTILINE):
        errors.append("缺少一级标题")
    for key in META_KEYS:
        if meta_value(text, key) is None:
            errors.append(f"顶部信息缺少「{key}」")
    expected = {"状态": status, "创建日期": created.isoformat(), "所属模块": module}
    for key, want in expected.items():
        got = meta_value(text, key)
        if got is not None and got.lower() != want:
            errors.append(f"顶部「{key}」是 {got}，应为 {want}")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    for keyword in REQUIRED_SECTIONS:
        if not any(keyword in heading for heading in headings):
            errors.append(f"缺少章节：{keyword}")
    for section, label in REQUIRED_LABELS:
        if label not in section_text(text, section):
            errors.append(f"「{section}」一节缺少「{label}」")
    if status != "active":
        return errors
    if PLACEHOLDER in strip_code_spans(text):
        errors.append("ACTIVE 方案仍有〔…〕占位内容")
    if pending_results(section_text(text, "测试计划与结果")):
        errors.append("ACTIVE 方案的测试结果里还有结果一栏写着「待验证」的行")
    if not DATED.search(section_text(text, "决策记录")):
        errors.append("决策记录里没有带日期的条目")
    return errors


def check_design_docs(repo_root):
    """返回 (问题列表, {相对路径: 状态})。"""
    design_root = repo_root / "design"
    if not design_root.is_dir():
        return ["design 目录不存在"], {}
    errors, docs = [], {}
    for path in sorted(p for p in design_root.rglob("*") if p.is_file()):
        problem, info = validate_path(repo_root, design_root, path)
        rel = path.relative_to(design_root).as_posix()
        if problem:
            errors.append(problem)
        elif info is not None:
            docs[rel] = info[2]
            errors.extend(f"{rel}：{e}" for e in check_doc(path, *info))
    return errors, docs


def wip_gate_applies(env, branch):
    """WIP 合并门禁在默认分支和 CI 的合并检查里生效；功能分支上开发中的 WIP 不拦。"""
    if env.get("GITHUB_ACTIONS") == "true":
        return (env.get("GITHUB_EVENT_NAME") == "pull_request"
                or env.get("GITHUB_REF_NAME") == DEFAULT_BRANCH)
    return branch == DEFAULT_BRANCH


def current_branch(repo_root):
    try:
        done = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_root,
                              capture_output=True, text=True, encoding="utf-8", check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return done.stdout.strip() or None


def tracked_design_files(repo_root):
    """git 索引里 design/ 下的文件；没有 git 时返回 None。"""
    try:
        done = subprocess.run(["git", "ls-files", "-z", "--", "design"], cwd=repo_root,
                              capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return [p for p in done.stdout.decode("utf-8").split("\0") if p]


def wip_in_merge(repo_root, tracked):
    """会随这次合并进默认分支的 WIP 方案。"""
    if tracked is None:
        return sorted(p.relative_to(repo_root).as_posix()
                      for p in (repo_root / "design").rglob("*.wip.md"))
    return sorted(p for p in tracked if p.endswith(".wip.md"))


class DesignDocsTest(unittest.TestCase):
    """仓库里现有的方案必须全部合规。"""

    def test_repo_docs_follow_the_rules(self):
        errors, docs = check_design_docs(ROOT)
        self.assertEqual(errors, [], "\n".join(errors))
        self.assertTrue(docs, "design/ 下还没有任何方案")

    def test_template_has_required_sections(self):
        text = (DESIGN / TEMPLATE).read_text(encoding="utf-8")
        headings = [line for line in text.splitlines() if line.startswith("## ")]
        for keyword in REQUIRED_SECTIONS:
            self.assertTrue(any(keyword in h for h in headings), f"模板缺少章节：{keyword}")

    def test_wip_is_not_merged(self):
        if not wip_gate_applies(os.environ, current_branch(ROOT)):
            self.skipTest("不在默认分支上，WIP 合并门禁不适用")
        self.assertEqual(wip_in_merge(ROOT, tracked_design_files(ROOT)), [],
                         "WIP 方案不能合并：验证完成后改成 .active.md 再提交")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def doc(status="wip", date="2026-01-02", module="scripts", results="全部通过",
        decisions="- 2026-01-02：定了", extra=""):
    """一份最小合规方案的正文，各测试按需改坏其中一项。"""
    parts = [("1. 原始诉求", "诉求"), ("2. 目标与边界", "**目标**\n\n- x\n\n**非目标**\n\n- y"),
             ("3. 现状、根因与证据", "证据"), ("4. 方案", "做法"),
             ("5. 影响范围、风险与回滚", "影响"), ("6. 测试计划与结果", results),
             ("7. 决策记录", decisions)]
    body = "\n\n".join(f"## {heading}\n\n{text}" for heading, text in parts)
    return (f"# 标题\n\n| 项 | 内容 |\n|---|---|\n| 状态 | {status.upper()} |\n"
            f"| 创建日期 | {date} |\n| 所属模块 | {module} |\n| 需求来源 | 用户原话 |\n\n"
            f"{body}\n{extra}")


class DesignDocsRulesTest(unittest.TestCase):
    """用临时目录里的样例逐条验证规则，确保门禁不是空的。"""

    def check(self, tmp):
        root = Path(tmp)
        (root / "scripts").mkdir(exist_ok=True)
        return check_design_docs(root)[0]

    def test_valid_wip_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20260102-demo.wip.md", doc())
            self.assertEqual(self.check(tmp), [])

    def test_valid_active_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", doc("active"))
            self.assertEqual(self.check(tmp), [])

    def test_project_module_needs_no_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/project/20260102-rule.wip.md", doc(module="project"))
            self.assertEqual(self.check(tmp), [])

    def test_filename_needs_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20260102-demo.md", doc())
            self.assertTrue(any("必须是" in e for e in self.check(tmp)))

    def test_filename_needs_a_real_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20261302-demo.wip.md", doc())
            self.assertTrue(any("日期不合法" in e for e in self.check(tmp)))

    def test_module_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/nowhere/20260102-demo.wip.md", doc(module="nowhere"))
            self.assertTrue(any("模块 nowhere" in e for e in self.check(tmp)))

    def test_vanished_module_is_fine_for_superseded(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/old/20260102-demo.superseded.md", doc("superseded", module="old"))
            self.assertEqual(self.check(tmp), [])

    def test_nested_directories_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/sub/20260102-demo.wip.md", doc())
            self.assertTrue(any("必须是" in e for e in self.check(tmp)))

    def test_status_must_match_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", doc("wip"))
            self.assertTrue(any("「状态」是 WIP，应为 active" in e for e in self.check(tmp)))

    def test_date_must_match_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/20260103-demo.wip.md", doc(date="2026-01-02"))
            self.assertTrue(any("「创建日期」是 2026-01-02，应为 2026-01-03" in e for e in self.check(tmp)))

    def test_module_must_match_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "template").mkdir()
            write(Path(tmp) / "design/scripts/20260102-demo.wip.md", doc(module="template"))
            self.assertTrue(any("「所属模块」是 template，应为 scripts" in e for e in self.check(tmp)))

    def test_template_and_nothing_else_at_the_top_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "design/TEMPLATE.md", "模板内容不限\n")
            write(root / "design/scripts/20260102-demo.wip.md", doc())
            self.assertEqual(self.check(tmp), [])
            write(root / "design/README.md", "说明\n")
            self.assertTrue(any("必须是" in e and "README.md" in e for e in self.check(tmp)))

    def test_active_rejects_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("active", extra="〔待补〕")
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
            self.assertTrue(any("占位" in e for e in self.check(tmp)))

    def test_mentioning_the_placeholder_notation_is_not_a_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("active", extra="规则：不能留 `〔…〕` 占位")
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
            self.assertEqual(self.check(tmp), [])

    def test_active_rejects_pending_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            for cell in ("待验证", "**待验证**", "待验证（等真机）"):
                text = doc("active", results=f"| 单元 | 跑一遍 | 通过 | {cell} |")
                write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
                self.assertTrue(any("待验证" in e for e in self.check(tmp)), cell)

    def test_describing_an_earlier_pending_state_is_not_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("active", results="| 单元 | 命令 | 回写前各项为待验证 | 通过：回写前是待验证 |")
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
            self.assertEqual(self.check(tmp), [])

    def test_active_needs_non_goals(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("active").replace("**非目标**", "**其他**")
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
            self.assertEqual(self.check(tmp), ["scripts/20260102-demo.active.md：「目标与边界」一节缺少「非目标」"])

    def test_active_needs_dated_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("active", decisions="- 定了")
            write(Path(tmp) / "design/scripts/20260102-demo.active.md", text)
            self.assertTrue(any("带日期" in e for e in self.check(tmp)))

    def test_wip_may_still_have_placeholders_and_pending_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = doc("wip", results="单元 | 待验证", extra="〔待补〕")
            write(Path(tmp) / "design/scripts/20260102-demo.wip.md", text)
            self.assertEqual(self.check(tmp), [])

    def test_gate_applies_on_default_branch_and_ci_merges(self):
        self.assertTrue(wip_gate_applies({}, "master"))
        self.assertFalse(wip_gate_applies({}, "feature"))
        self.assertFalse(wip_gate_applies({}, None))
        pr = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "pull_request", "GITHUB_REF_NAME": "3/merge"}
        self.assertTrue(wip_gate_applies(pr, None))
        push_master = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push", "GITHUB_REF_NAME": "master"}
        self.assertTrue(wip_gate_applies(push_master, None))
        push_feature = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "push", "GITHUB_REF_NAME": "feature"}
        self.assertFalse(wip_gate_applies(push_feature, None))

    def test_wip_in_merge_uses_the_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tracked = ["design/TEMPLATE.md", "design/scripts/a.wip.md", "design/scripts/b.active.md"]
            self.assertEqual(wip_in_merge(root, tracked), ["design/scripts/a.wip.md"])
            self.assertEqual(wip_in_merge(root, ["design/scripts/b.active.md"]), [])

    def test_wip_in_merge_falls_back_to_files_without_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "design/scripts/a.wip.md", doc())
            self.assertEqual(wip_in_merge(Path(tmp), None), ["design/scripts/a.wip.md"])


if __name__ == "__main__":
    unittest.main()
