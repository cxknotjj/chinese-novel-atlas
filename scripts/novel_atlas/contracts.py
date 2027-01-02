"""批次字段契约：`out/batch-*.json` 的 section 与字段只在这里声明。

渲染结果写进 `references/schema.md` 的「批次输入」一节（由
`tests/test_contract_docs.py` 比对，改表忘更新文档会红）；`batch_template.md`
的 JSON 示例与这里的键必须一致。**引用字段允许的写法不在这里**——它统一由
`refs.REFERENCES` 声明，本模块只负责把它渲染成表，不复制那份声明。

这里只声明「有哪些字段」，不驱动字段级校验：现有错误码与文案是稳定契约，
泛化会降级提示（见 design/scripts/20261213-reference-and-field-contract）。
"""

from dataclasses import dataclass

from .refs import REFERENCES

MARK_BEGIN = "<!-- BEGIN batch-contract -->"
MARK_END = "<!-- END batch-contract -->"


@dataclass(frozen=True)
class FieldSpec:
    """一个字段：类型、是否必填、给作者看的一句话。"""

    kind: str
    required: bool
    note: str = ""


@dataclass(frozen=True)
class SectionSpec:
    title: str
    fields: dict[str, FieldSpec]


BATCH_SECTIONS: dict[str, SectionSpec] = {
    "entities": SectionSpec("人物 / 势力 / 器物 / 异兽", {
        "id": FieldSpec("str", False, "留空则按 name + type 派生；泛称正名跨批再现时必须沿用"
                                       "目录 id / 写 same_as / 手写可区分 id，同名不同人必须手写"),
        "name": FieldSpec("str", True, "正名"),
        "type": FieldSpec("enum", True, "character / org / item / creature"),
        "same_as": FieldSpec("str", False, "同一实体的旧 id：得知占位称呼（如泛称式正名）的真名时，"
                                            "name 写真名、id 留空、same_as 写目录里的旧实体 id；"
                                            "merge 视为同一实体并簇，派生 id 落到最终正名"),
        "important": FieldSpec("bool", False, "是否重要：true = 主角 / 核心配角 / 关键势力、器物或异兽；"
                                              "缺省等价 false；merge 任一为真即真"),
        "group": FieldSpec("str", False, "阵营；空按「其他」"),
        "parent": FieldSpec("str | null", False, "势力树的上级实体 id"),
        "aliases": FieldSpec("list[str]", False, "专称（本名 / 尊号 / 专属外号）；身份、职务、外貌、类别泛称不要写"),
        "collection": FieldSpec("list[str]", False, "所属图鉴 id（可多个；见 catalog 的图鉴契约块）"),
        "attrs": FieldSpec("object", False, "属性"),
        "attrs_by_ch": FieldSpec("object", False, "章号 → 该章可知的属性快照（按批次粒度）"),
        "lore": FieldSpec("object", False, "后期补充，配合 lore_by_ch 按章裁掉"),
        "lore_by_ch": FieldSpec("object", False, "章号 → 该章可知文本"),
        "first_ch": FieldSpec("int", True, "文本首次出现章，不是条目建立章"),
        "last_ch": FieldSpec("int | null", False, "最后一次出现章"),
        "power_history": FieldSpec("list[object]", False, "`{ch, realm, stage, note}`"),
        "ranks": FieldSpec("list", False, "同类排名等补充"),
    }),
    "relations": SectionSpec("实体之间的关系（无向）", {
        "s": FieldSpec("ref", True, "引用字段，见下方「引用字段」"),
        "t": FieldSpec("ref", True, "引用字段，见下方「引用字段」"),
        "type": FieldSpec("enum", True, "kinship / marriage / romance / service / "
                                       "mentorship / alliance / conflict / social"),
        "label": FieldSpec("str", False, "展示用短标签"),
        "weight": FieldSpec("number", False, "0–1；缺省 0.5"),
        "first_ch": FieldSpec("int", False, "这条关系首次成立/被提到的章"),
        "confidence": FieldSpec("enum", False, "high / medium / low；缺省 medium"),
        "evidence": FieldSpec("list[object]", True, "`{coordinate, quote}`，逐字摘录"),
    }),
    "chapters": SectionSpec("逐章摘要（每章一条）", {
        "ch": FieldSpec("int", True, "全书章号，不是批内序号"),
        "title": FieldSpec("str", False, "章名"),
        "words": FieldSpec("int", True, "本章字数"),
        "volume": FieldSpec("str", False, "`v1` 形式"),
        "summary": FieldSpec("str", True, "≤80 字"),
        "hook": FieldSpec("str", False, "章末钩子，≤30 字；不算钩子时不写（连同 hook_type、hook_p）"),
        "hook_type": FieldSpec("enum", False, "悬念 / 反转 / 冲突 / 危机 / 爽点 / 无；不算钩子时不写"),
        "hook_p": FieldSpec("int", False, "钩子所在段号：本章第几个非空正文行（从 1 数）；不算钩子时不写；"
                                           "merge 按原文回填 hook_evidence 并移除本字段"),
        "emotion": FieldSpec("enum", False, "爽 / 压抑 / 紧张 / 温情 / 悲 / 平"),
        "tension": FieldSpec("number", False, "0–1；按五档锚点取章内峰值："
                                             "0.1–0.2 松弛过渡 / 0.3–0.4 铺垫小摩擦 / "
                                             "0.5–0.6 正面对抗 / 0.7–0.8 重大转折高危 / "
                                             "0.9–1.0 高潮绝境"),
        "new_entities": FieldSpec("list[ref]", False, "本批首次登场，见下方「引用字段」"),
        "new_foreshadows": FieldSpec("list[ref]", False,
                                     "只写本批显式写了 id 的伏笔（id 留空派生的不写）"),
        "battles": FieldSpec("list[object]", False,
                             "`{a, b, result, gap, note}`；a/b 是人物，见下方「引用字段」"),
    }),
    "foreshadows": SectionSpec("伏笔台账", {
        "id": FieldSpec("str", False, "可留空：merge 按 content 确定性派生（f_ + 哈希）；手写 slug 或沿用目录 id 则保留"),
        "content": FieldSpec("str", True, "只写 plant_ch 当时读者看得见的东西，≤50 字"),
        "plant_ch": FieldSpec("int", True, "埋设章"),
        "plant_evidence": FieldSpec("object", True, "`{coordinate, quote}`"),
        "payoff_ch": FieldSpec("int | null", False, "回收章；未回收为 null"),
        "payoff_evidence": FieldSpec("object | null", False, "`{coordinate, quote}`"),
        "status": FieldSpec("enum", False, "planted / paid / overdue / dropped；由 merge 重算"),
        "thread": FieldSpec("str", False, "线索标签，内容相似度归并时用来区分"),
        "importance": FieldSpec("number", False, "0–1"),
        "confidence": FieldSpec("enum", False, "high / medium / low"),
        "keywords": FieldSpec("list[str]", False, "稀有专名；mentions.py 会重算覆盖"),
        "evergreen": FieldSpec("bool", False, "常驻设定，不计超期"),
        "note": FieldSpec("str", False, "回收期真相，不渲染"),
    }),
    "realms": SectionSpec("境界体系（批次只写空数组）", {}),
    "places": SectionSpec("地点（可复用）", {
        "id": FieldSpec("str", False, "可留空：merge 按规范地名确定性派生（同名同 id）；手写 id 保留"),
        "name": FieldSpec("str", True, "地名"),
        "parent": FieldSpec("str | null", False, "地理上级的地点 id 或地名，不写实体 id"),
        "level": FieldSpec("int", True, "1–4，口径见 references/place-taxonomy.md"),
        "branch": FieldSpec("enum", True, "continent / ocean / realm"),
        "type": FieldSpec("enum", False, "city / town / village / market / sect / cave / "
                                        "pass / island / mountain / water；L1 留空用 branch；"
                                        "缺省由 places.py 推断"),
        "first_ch": FieldSpec("int", False, "地名首次出现章"),
        "attrs": FieldSpec("object", False, "`attrs.所属势力` 放势力归属"),
        "aliases": FieldSpec("list[str]", False, "别名"),
    }),
    "concepts": SectionSpec("世界观 / 金手指 / 功法 / 品阶", {
        "id": FieldSpec("str", True, "`c_<slug>`"),
        "kind": FieldSpec("enum", True, "worldview / golden_finger / technique / "
                                       "item_grade / organization_rule / prophecy"),
        "name": FieldSpec("str", True, "概念名"),
        "first_ch": FieldSpec("int", False, "首次出现章"),
        "rules": FieldSpec("list[str]", False, "金手指必填"),
        "limits": FieldSpec("list[str]", False, "金手指必填：代价"),
        "aliases": FieldSpec("list[str]", False, "别名"),
        "collection": FieldSpec("list[str]", False, "所属图鉴 id（可多个；见 catalog 的图鉴契约块）"),
        "attrs": FieldSpec("object", False, "属性；图鉴字段写这里"),
        "attrs_by_ch": FieldSpec("object", False, "章号 → 该章可知的属性"),
    }),
}

# 独立提及批次 `out/mentions-NN.json` 的字段表（不属于主批次 batch-*.json 的顶层键，
# 因此不进 BATCH_SECTIONS；由 render_markdown() 在同一契约块末尾渲染）。
MENTION_SECTION = SectionSpec("提及批次 `out/mentions-NN.json`（可选，与 batch-NN 同批号）", {
    "entity": FieldSpec("ref", True, "人物实体引用（仅 character），见下方「引用字段」的 `mentions[].entity`"),
    "match": FieldSpec("enum", True, "name / alias / disguise / title"),
    "confidence": FieldSpec("enum", False, "high / medium / low；缺省 medium"),
    "coords": FieldSpec("list[str]", False, "段级坐标 `chN:pM`；与 evidence 至少一项非空"),
    "evidence": FieldSpec("list[object]", False,
                          "`{coordinate, quote}`；quote 落在坐标段内；disguise / title 必填"),
})

BRIEF_SECTION = SectionSpec("首现简介批次 `out/briefs-NN.json`（与 batch-NN 同批号同一步产出）", {
    "entity": FieldSpec(
        "ref", True,
        "实体 / 地点 / 概念引用；同名跨域写 `entity:名字` / `place:名字` / `concept:名字`，"
        "其余见下方「引用字段」的 `briefs[].entity`"),
    "ch": FieldSpec("int", True, "等于该条目 first_ch，且落在本批章段内"),
    "window": FieldSpec("list[int]", True, "固定 `[ch, ch]`（单章首现检查点）"),
    "summary": FieldSpec("str", True, "依据首现批次原文内已知信息，≤100 字，无回收期措辞"),
    "coords": FieldSpec("list[str]", False, "段级坐标 `chN:pM`，只写 ≤ ch 或省略"),
})

SCOPE_TEXT = {"local": "本批", "catalog": "本批 + 目录"}
FORM_TEXT = (("id", "id"), ("derived", "派生 id"), ("name", "正名"))


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render_markdown() -> str:
    """生成「批次输入」一节的可嵌入块（含字段表与引用字段矩阵）。"""
    lines = [
        MARK_BEGIN,
        "",
        "batch 是 merge 的输入，不是最终产物；字段语义与写作要求见 "
        "`scripts/batch_template.md`。引用字段能写什么由 `novel_atlas/refs.py` 的 "
        "`REFERENCES` 声明，本表由 `novel_atlas/contracts.py` 生成，不要手改。",
        "",
    ]
    for name, sec in BATCH_SECTIONS.items():
        lines.append(f"### `{name}` · {sec.title}")
        lines.append("")
        if not sec.fields:
            lines.append("批次里固定写 `[]`；体系由 `realms.py` 生成，不在这里新建境界。")
            lines.append("")
            continue
        lines.append("| 字段 | 类型 | 必填 | 说明 |")
        lines.append("| --- | --- | --- | --- |")
        for field, spec in sec.fields.items():
            mark = "✓" if spec.required else "—"
            lines.append(f"| `{field}` | {_cell(spec.kind)} | {mark} | {_cell(spec.note)} |")
        lines.append("")

    lines.append("### 引用字段")
    lines.append("")
    lines.append("| 字段 | 范围 | 允许写法 | 说明 |")
    lines.append("| --- | --- | --- | --- |")
    for spec in REFERENCES.values():
        forms = " / ".join(text for key, text in FORM_TEXT if key in spec.forms)
        lines.append(f"| `{spec.field}` | {SCOPE_TEXT[spec.scope]} | {forms} "
                     f"| {_cell(spec.note) or '—'} |")
    lines += [
        "",
        "别名一律不可引用（别名用于并簇，不用于引用）；合并不动 id，旧 id → 最终 id "
        "的重映射在 merge 阶段完成。",
        "",
    ]
    lines.append(f"### {MENTION_SECTION.title}")
    lines.append("")
    lines += ["顶层为 `{\"mentions\": [...]}`。只记录 character 人物实体；泛称不得标 `match: alias`；",
              "`name` / `alias` 段落须含截至本批已登记的正名或非泛称别名；坐标章号须在本批章段范围内。",
              "",
              "| 字段 | 类型 | 必填 | 说明 |", "| --- | --- | --- | --- |"]
    for field, spec in MENTION_SECTION.fields.items():
        mark = "✓" if spec.required else "—"
        lines.append(f"| `{field}` | {_cell(spec.kind)} | {mark} | {_cell(spec.note)} |")
    lines += [
        f"### {BRIEF_SECTION.title}",
        "",
        "顶层为 `{\"briefs\": [...]}`。只为本批首次登场的 entities / places / concepts 各写一条",
        "首现检查点（`ch == first_ch`、`window == [ch, ch]`）；每批 `first_ch` 落在本批章段的条目"
        "必须全覆盖，缺条目或整份文件缺失 lint 报 `brief_missing_checkpoint` error、merge 拒绝合并；"
        "同名跨域可写 `entity:` / `place:` / `concept:` 前缀；分析期批次不写 `desc`。",
        "",
        "| 字段 | 类型 | 必填 | 说明 |",
        "| --- | --- | --- | --- |",
    ]
    for field, spec in BRIEF_SECTION.fields.items():
        mark = "✓" if spec.required else "—"
        lines.append(f"| `{field}` | `{_cell(spec.kind)}` | {mark} | {_cell(spec.note)} |")
    lines.append("")
    lines += [
        MARK_END,
    ]
    return "\n".join(lines)
