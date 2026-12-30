# 已知问题核查表

| 序号 | 问题标题 | 问题严重程度 | 关联问题 | 需要人工决断 | 决断结果 | 详情 | 涉及的文件 |
|---|---|---|---|---|---|---|---|
| 91 | `validate.py` 提示「境界 金丹 与 筑基 同为 first_ch=3」，属数据口径提示而非脚本错误 | 低 | — | 否 | 非缺陷（保留现状） | 现象：12 章样书 `validate.py` 输出 `! [字段] 境界 金丹 与 筑基 同为 first_ch=3，检查首现章是否被后期信息覆盖`。来源：样书 `realms.overrides.json` 中「炼气」按 ch2「刚入炼气一层」记 first_ch=2，「筑基」「金丹」按 ch3 境界总述句记 first_ch=3；`validate/realms.py::check_first_ch_groups` 对 2 个共享 first_ch 的境界提示核对，≥3 个才合并成「多半是境界体系总述句」。属预期告警，不是脚本错误；记录备查（2026-12-27 审查）。 | `scripts/novel_atlas/validate/realms.py`、`skills/novel-atlas/references/schema.md` |
