# 由 scripts/sync_skills.py 从 scripts/novel_atlas/places_taxonomy.py 生成，请勿手改。
"""地点名称 → 地理层级 / 分支的推导规则。

`level` 表示**地理类型**（大陆 > 国/州 > 城/山 > 门派/洞府），不是 parent 的
深度；`branch` 是陆地/海域/界域的粗分类。规则出处是
`references/place-taxonomy.md`。

为什么单独成模块：这套词以前只长在 `place_levels.py` 里，而 `lint.py` 要在批次
校验阶段就判「寒山门是 L4 不是 L3」，只能反向 import 入口脚本。规则属于数据
契约，放在包内，入口与规则模块都从这里取。
"""

from __future__ import annotations

# 名称类型词：用来把「父级 +1」的默认值收窄到具体类型。长词优先，避免
# 「洞府」被「府」抢先匹配。
LEVEL_HINTS = (
    (4, ("洞府", "洞天", "石室", "密室", "宗门", "宗", "门", "派", "阁", "殿",
         "堂", "院", "府", "宫", "塔", "祠", "居", "斋", "屋", "房", "庐", "舍")),
    (3, ("坊市", "集市", "城池", "山脉", "山门", "平原", "沙漠", "战场",
         "城", "镇", "村", "关", "寨", "山", "脉", "峰", "岭", "谷", "崖",
         "岛", "礁", "渊", "渡", "港", "湖", "河")),
    (2, ("内海", "外海", "王国", "帝国", "国", "州", "郡", "域", "秘境",
         "禁地", "遗迹", "群岛", "海域")),
    (1, ("大陆", "之地", "大界")),
)
BRANCH_HINTS = (
    ("ocean", ("海", "洋", "岛", "礁", "渊", "港")),
    ("realm", ("界", "秘境", "禁地", "仙界", "灵界")),
)


def type_level(name: str) -> int | None:
    for level, words in LEVEL_HINTS:
        if any(w in name for w in words):
            return level
    return None


def type_branch(name: str) -> str | None:
    for branch, words in BRANCH_HINTS:
        if any(w in name for w in words):
            return branch
    return None
