"""diagnostics.Report 的渲染契约与错误码表门禁。

各校验器的输出形状不同（validate 的元组、lint 的台账 dict、realms 的 rule dict、
place_levels 的三栏），但它们都只往一个 Report 里追加。这里锁住每种形状，
免得后续改 renderer 时悄悄改掉某个脚本的 JSON。
"""

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401
from novel_atlas.diagnostics import (CODES, LEVEL_ERROR, LEVEL_INFO,  # noqa: E402
                                    LEVEL_WARNING, VALIDATOR_CODES, Diagnostic,
                                    Report, chapter_of)
from novel_atlas.evidence import RULE as EVIDENCE_RULE  # noqa: E402

LINT = ROOT / "scripts" / "novel_atlas" / "lint.py"
EVIDENCE = ROOT / "scripts" / "novel_atlas" / "evidence.py"
VALIDATE_DIR = ROOT / "scripts" / "novel_atlas" / "validate"
REALMS_DIR = ROOT / "scripts" / "novel_atlas" / "realms"
PLACES_DIR = ROOT / "scripts" / "novel_atlas" / "places"
MAP_DIR = ROOT / "scripts" / "novel_atlas" / "map"
LEVEL_BY_METHOD = {"err": "error", "warn": "warning", "info": "info"}


def sample():
    report = Report()
    report.err("规则1", f"关系终点不存在：e_a（ch12 建立）")
    report.warn("字段", "实体 甲 缺少 group")
    report.info("邻接参考", "只是相邻")
    report.err("realm.rank.dup", "位置已被占用", data={"realm": "r_1"})
    report.err("evidence.not_found", data={"realm": "r_2", "quote": "引文"})
    report.err("证据", "坐标写错", detail_code="evidence_coord_format")
    return report


class RendererTest(unittest.TestCase):
    def test_pairs_keep_rule_and_message(self):
        """validate 按 (规则, 文案) 解包，build.py / project.py 都依赖这个形状。"""
        self.assertEqual(sample().pairs(LEVEL_ERROR)[0],
                         ("规则1", "关系终点不存在：e_a（ch12 建立）"))
        self.assertEqual(sample().errors[0][0], "规则1")
        self.assertEqual([m for _, m in sample().warnings], ["实体 甲 缺少 group"])

    def test_messages_are_plain_text(self):
        """lint / atlas_map 只打印文案。"""
        self.assertEqual(sample().messages(LEVEL_WARNING), ["实体 甲 缺少 group"])

    def test_records_put_detail_code_first(self):
        """failures.jsonl 的 code 优先取细码，没有就用规则名。"""
        rows = sample().records()
        self.assertEqual(rows[0], {"code": "规则1", "level": "error",
                                   "message": "关系终点不存在：e_a（ch12 建立）",
                                   "chapter": 12})
        self.assertEqual(rows[-1]["code"], "evidence_coord_format")

    def test_dicts_match_realms_shape(self):
        """realms 的条目是 {rule, 附加字段..., msg}，msg 只在有文案时出现。"""
        rows = sample().dicts(LEVEL_ERROR)
        self.assertEqual(list(rows[1]), ["rule", "realm", "msg"])
        self.assertEqual(list(rows[2]), ["rule", "realm", "quote"])

    def test_audit_rows_match_place_levels_shape(self):
        row = sample().audit_rows(LEVEL_INFO)[0]
        self.assertEqual(list(row), ["code", "place", "detail"])
        self.assertEqual(row["detail"], "只是相邻")

    def test_as_result_matches_atlas_map_shape(self):
        result = sample().as_result(stats={"nodes": 1})
        self.assertEqual(list(result), ["errors", "warnings", "stats"])
        self.assertEqual(result["stats"], {"nodes": 1})

    def test_extend_keeps_order(self):
        report = Report()
        report.extend(sample())
        report.err("规则8", "章节号重复")
        self.assertEqual(report.messages(LEVEL_ERROR)[-1], "章节号重复")
        self.assertEqual(len(report.items), 7)


class ChapterTest(unittest.TestCase):
    def test_chapter_from_message(self):
        self.assertEqual(chapter_of("ch420 的 words 不对"), 420)
        self.assertIsNone(chapter_of("没有章号"))

    def test_coord_format_is_not_a_location(self):
        """坐标写错时文案里的 ch420 是 agent 声称的章号，不是真章号。"""
        self.assertIsNone(sample().items[-1].chapter)

    def test_diagnostic_is_frozen(self):
        d = Diagnostic(level="error", message="x")
        with self.assertRaises(Exception):
            d.message = "y"


def _emitted_codes(path, module):
    """收集一个模块里 err/warn 字面量码：名称调用取第一参数，属性调用取细码。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else None
        name = node.func.id if isinstance(node.func, ast.Name) else None
        kind = attr or name
        if kind not in ("err", "warn"):
            continue
        level = LEVEL_ERROR if kind == "err" else LEVEL_WARNING
        if module == "lint":
            arg = node.args[0] if node.args else None
        else:
            arg = node.args[2] if len(node.args) > 2 else None
            for kw in node.keywords:
                if kw.arg == "code":
                    arg = kw.value
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            found[arg.value] = level
    return found


class CodesTest(unittest.TestCase):
    def test_codes_cover_every_emitted_code(self):
        """新增 lint 规则忘了登记码，这里会红。"""
        emitted = _emitted_codes(LINT, "lint")
        emitted.update(_emitted_codes(EVIDENCE, "evidence"))
        self.assertEqual(set(emitted), set(CODES),
                         f"未登记：{set(emitted) - set(CODES)}；"
                         f"已过期：{set(CODES) - set(emitted)}")

    def test_codes_levels_match_call_sites(self):
        emitted = _emitted_codes(LINT, "lint")
        emitted.update(_emitted_codes(EVIDENCE, "evidence"))
        for code, level in emitted.items():
            self.assertEqual(CODES[code][0], level, f"{code} 的等级与调用点不一致")

    def test_every_code_has_a_note(self):
        for code, value in CODES.items():
            self.assertEqual(len(value), 2, code)
            self.assertTrue(value[1].strip(), f"{code} 缺少说明")


def _emitted_rule_levels(paths, names=None):
    """收集 report.err/warn/info 第一参数（规则标签/码）与对应等级。"""
    found = {}
    for path in paths:
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in LEVEL_BY_METHOD
                    and node.args):
                continue
            arg = node.args[0]
            code = None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                code = arg.value
            elif isinstance(arg, ast.Name) and names and arg.id in names:
                code = names[arg.id]
            if code is None:
                continue
            found.setdefault(code, set()).add(LEVEL_BY_METHOD[node.func.attr])
    return found


class ValidatorCodesTest(unittest.TestCase):
    def test_validator_registry_covers_emitted_codes_and_levels(self):
        sources = {
            "validate": (sorted(VALIDATE_DIR.glob("*.py"))
                         + [EVIDENCE, MAP_DIR / "spatial.py"],
                         {"RULE": EVIDENCE_RULE}),
            "map": (sorted(MAP_DIR.glob("*.py")), None),
            "realms": (sorted(REALMS_DIR.glob("*.py")), None),
            "place_levels": (sorted(PLACES_DIR.glob("*.py")), None),
        }
        for domain, (paths, names) in sources.items():
            with self.subTest(domain=domain):
                emitted = _emitted_rule_levels(paths, names)
                expected = {code: set(levels)
                            for code, (levels, _) in VALIDATOR_CODES[domain].items()}
                self.assertEqual(set(emitted), set(expected),
                                 f"{domain} 未登记：{set(emitted) - set(expected)}；"
                                 f"已过期：{set(expected) - set(emitted)}")
                self.assertEqual(emitted, expected,
                                 f"{domain} 的等级与调用点不一致")

    def test_lint_registry_matches_codes(self):
        expected = {code: {level} for code, (level, _) in CODES.items()}
        actual = {code: set(levels)
                  for code, (levels, _) in VALIDATOR_CODES["lint"].items()}
        self.assertEqual(actual, expected)

    def test_every_validator_code_has_a_note(self):
        for domain, codes in VALIDATOR_CODES.items():
            for code, (levels, note) in codes.items():
                self.assertTrue(levels, f"{domain}.{code} 缺等级")
                self.assertTrue(note.strip(), f"{domain}.{code} 缺少说明")


if __name__ == "__main__":
    unittest.main()
