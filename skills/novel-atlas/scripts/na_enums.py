# 由 scripts/sync_skills.py 从 scripts/novel_atlas/enums.py 生成，请勿手改。
"""受控词表：跨脚本共用的枚举值。

这些集合以前散在 `validate.py`（校验口径）与 `lint.py`（批次校验口径）里，
两边各写一份 `ENTITY_TYPES`，改一边就分叉。它们描述的是**数据契约**，不是
某个脚本的实现细节，所以放在包内一处，入口与规则模块都从这里取。

只收「取值只能是这几个」的字段；level 推导这类规则不放这里（见
`places_taxonomy.py`）。
"""

from __future__ import annotations

ENTITY_TYPES = {"character", "org", "item", "creature"}

RELATION_TYPES = {"kinship", "marriage", "romance", "service",
                  "mentorship", "alliance", "conflict", "social"}

CONCEPT_KINDS = {"worldview", "golden_finger", "technique",
                 "item_grade", "organization_rule", "prophecy"}

HOOK_TYPES = {"悬念", "反转", "冲突", "危机", "爽点", "无"}

EMOTIONS = {"爽", "压抑", "紧张", "温情", "悲", "平"}

# 地点的 branch 取值：陆地 / 海域 / 界域。缺省按 continent 处理。
GEO_BRANCHES = {"continent", "ocean", "realm"}

# 地点的语义类型：与 atlas-kit/manifest.json 的 place_type 共用同一套枚举，
# 用于按类型挑自动配图素材。L1 的 continent / ocean / realm 仍由 branch 表达。
PLACE_TYPES = ("city", "town", "village", "market", "sect", "cave",
               "pass", "island", "mountain", "water")

# 实体段落提及索引（out/mentions-*.json）的匹配方式与置信度。
MENTION_MATCHES = ("name", "alias", "disguise", "title")
MENTION_CONFIDENCES = ("high", "medium", "low")

# 生平时间线关键事件 kind（entity_briefs[].events[].kind）。
EVENT_KINDS = ("realm", "relation", "identity", "acquire",
               "location", "battle", "death", "other")
BRIEF_MODES = ("full", "digest")
