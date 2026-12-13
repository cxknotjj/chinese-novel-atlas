"""批次字段契约的文档一致性：`contracts.py` ↔ `schema.md` ↔ `batch_template.md`。

字段清单只声明一次（`novel_atlas/contracts.py`）；改表忘更新文档、或模板示例
里冒出未声明的字段，都在这里被拦下。
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import _bootstrap  # noqa: E402,F401

from novel_atlas.contracts import BATCH_SECTIONS, render_markdown  # noqa: E402

SCHEMA = ROOT / "skills" / "novel-atlas" / "references" / "schema.md"
TEMPLATE = ROOT / "scripts" / "batch_template.md"
EXAMPLE = re.compile(r"```json\n(.*?)```", re.S)


def _example() -> dict:
    blocks = EXAMPLE.findall(TEMPLATE.read_text(encoding="utf-8"))
    if not blocks:
        raise AssertionError("batch_template.md 里找不到 json 示例")
    return json.loads(blocks[0])


class SchemaDocTest(unittest.TestCase):
    def test_generated_block_is_in_schema_doc(self):
        text = SCHEMA.read_text(encoding="utf-8")
        self.assertIn(render_markdown(), text,
                      "schema.md 的「批次输入」与 contracts.py 不一致："
                      "重跑 render_markdown() 后替换该块")


class BatchTemplateTest(unittest.TestCase):
    def test_sections_match(self):
        example = _example()
        self.assertEqual(list(example), list(BATCH_SECTIONS))

    def test_every_example_field_is_declared(self):
        example = _example()
        for name, sec in BATCH_SECTIONS.items():
            items = example[name]
            keys = set()
            for item in items:
                keys |= set(item)
            self.assertTrue(keys <= set(sec.fields),
                            f"{name} 的示例里有未声明字段：{sorted(keys - set(sec.fields))}")

    def test_required_fields_appear_in_example(self):
        example = _example()
        for name, sec in BATCH_SECTIONS.items():
            items = example[name]
            keys = set()
            for item in items:
                keys |= set(item)
            required = {f for f, spec in sec.fields.items() if spec.required}
            self.assertTrue(required <= keys,
                            f"{name} 的示例缺少必填字段：{sorted(required - keys)}")


if __name__ == "__main__":
    unittest.main()
