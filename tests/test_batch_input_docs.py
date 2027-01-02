"""单批抽取输入优化的文档口径：模板精简、合并原文读法、失败回灌、单行 JSON。"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "scripts" / "batch_template.md"
ANALYZE = ROOT / "skills" / "novel-atlas" / "references" / "analyze.md"
SKILL = ROOT / "skills" / "novel-atlas" / "SKILL.md"


def delegation_section():
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## 拆书走委派"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    return "\n".join(lines[start:end])


class BatchTemplateDocTest(unittest.TestCase):
    def test_rules_from_real_failures_stay_in_template(self):
        # 2027-01-01 起模板不再有单独的「常见错」一节：这些规则只在硬规则 / 补充要求各说一遍
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertNotIn("## 常见错", text)
        # concepts 必须显式 id（batch-01 的 id_missing ×8 根因）；entities/places/foreshadows 可留空派生
        self.assertIn("`concepts` 每条必须显式写 `id`", text)
        # battles 只写人物（batch-17）
        self.assertIn("`battles` 的 `a` / `b` 只能是 `character`", text)
        # 地点不是实体，不能当关系端点或 new_entities（batch-19）
        self.assertIn("不能当关系端点或写进 `new_entities`", text)
        # 证据 quote 与 pM 口径
        self.assertIn("`evidence[].quote` 逐字摘该段原文", text)
        # 硬规则 2 不再写「新条目不必自己起 id」的歧义标题
        self.assertNotIn("新条目不必自己起 id", text)

    def test_template_is_trimmed(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        size = len(text)
        # 4.37.0 加提及伴生文件、4.47.0 加首现简介伴生文件 briefs-NN.json 的精简规则、
        # 4.61.0 加 same_as 同身份声明、4.62.0 加泛称正名跨批 id 规则；
        # 2027-01-01 删掉「常见错」里与后文重复的规则后，上限放到 15000 字节；
        # 2027-01-02 改为按字符计（字节口径下中文 3 字节/字，与 token 成本偏差大），
        # 上限提到 12000 字符（当前 8711 字符，约 14908 字节）
        self.assertLessEqual(size, 12000, f"batch_template.md 又变长了：{size} 字符")
        for placeholder in ("{{REALMS}}", "{{CATALOG}}", "{{PLACES}}", "{{CONCEPTS}}",
                            "{{OPEN_FORESHADOWS}}", "{{COLLECTIONS}}",
                            "{{CH_START}}", "{{CH_END}}", "{{CHAPTERS}}"):
            self.assertIn(placeholder, text, f"模板缺少占位符 {placeholder}")
        self.assertIn("`places[].id` 可留空", text)
        self.assertIn("待归并记录", text)
        self.assertIn("f_pending", text)

    def test_merged_batch_reading_rule_in_template(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("chapters-batch/batch-NN.txt", text)
        self.assertIn("不算段落、不是正文", text)
        self.assertIn("quote` 只摘正文、不带分隔行", text)

    def test_alias_rule_in_template(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("`aliases` 只写专称", text)
        self.assertIn("entity_alias_generic", text)

    def test_generic_name_id_rule_in_template(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("同名不再自动合并", text)
        self.assertIn("generic_name_id_required", text)

    def test_single_line_json_rule_and_example(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        line = next(ln for ln in text.splitlines() if "out/batch-XX.json" in ln)
        self.assertIn("单行", line)
        self.assertIn("不要缩进", line)
        self.assertIn("不要换行", line)
        match = re.search(r"```json\n(.*?)\n```", text, re.S)
        self.assertIsNotNone(match, "模板缺少 ```json 输出结构示例")
        block = match.group(1)
        self.assertNotIn("\n", block, "输出结构示例必须是单行 JSON，与单行要求一致")
        parsed = json.loads(block)
        for key in ("entities", "relations", "chapters", "foreshadows",
                    "realms", "places", "concepts"):
            self.assertIn(key, parsed, f"输出结构示例缺少顶层键 {key}")
        self.assertIn("hook_p", parsed["chapters"][0])

    def test_tension_anchor_and_hook_rules_in_template(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("## 逐章张力与钩子", text)
        for anchor in ("0.1–0.2", "0.3–0.4", "0.5–0.6", "0.7–0.8", "0.9–1.0"):
            self.assertIn(anchor, text)
        self.assertIn("不算时 `hook`、`hook_type`、`hook_p` 都省略", text)
        self.assertIn("`hook_p`", text)
        self.assertIn("quote 由 merge 按原文回填", text)


class AnalyzeDispatchDocTest(unittest.TestCase):
    def test_merged_batch_text_documented(self):
        text = ANALYZE.read_text(encoding="utf-8")
        self.assertIn("chapters-batch/batch-NN.txt", text)
        self.assertIn("不算段落、不是正文", text)
        self.assertIn("一次 Read", text)
        self.assertIn("没有该文件时再逐章读", text)
        line = next(ln for ln in text.splitlines() if "prompt 必须自包含" in ln)
        self.assertIn("chapters-batch/batch-NN.txt", line)

    def test_failures_hints_documented(self):
        text = ANALYZE.read_text(encoding="utf-8")
        self.assertIn("failures.py", text)
        self.assertIn("hints", text)
        line = next(ln for ln in text.splitlines() if "每次派发前刷新目录" in ln)
        self.assertIn("hints", line)
        prompt = next(ln for ln in text.splitlines() if "prompt 必须自包含" in ln)
        self.assertIn("failures.py hints", prompt)

    def test_single_line_output_in_dispatch_prompt(self):
        line = next(ln for ln in ANALYZE.read_text(encoding="utf-8").splitlines()
                    if "prompt 必须自包含" in ln)
        self.assertIn("单行", line)
        self.assertIn("不缩进", line)

    def test_skill_stays_pointer_only(self):
        section = delegation_section()
        self.assertIn("references/analyze.md", section)
        for dup in ("chapters-batch", "failures.py", "常见错"):
            self.assertNotIn(dup, section, "委派规则只能写在 analyze.md 第 3 步")


if __name__ == "__main__":
    unittest.main()
