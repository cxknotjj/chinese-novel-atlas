# 由 scripts/sync_skills.py 从 scripts/novel_atlas/names.py 生成，请勿手改。
"""名称归一化、泛称过滤和粗粒度相似度。"""

import hashlib
import re

# 这些别名指向的是"身份"而不是"某个人"，参与归并会误伤
GENERIC_ALIASES = {
    "师兄", "师姐", "师弟", "师妹", "师父", "师傅", "师叔", "师伯",
    "长老", "前辈", "道友", "老祖", "大人", "公子", "姑娘", "小姐",
    "掌门", "宗主", "陛下", "殿下", "阁下", "兄台", "老大",
}

# 序数称谓（二夫人、三娘、五小姐……）指向位份而非具体人，不能拿来归并；
# 颜色+衣着（蓝衣人、白衣少女、青衫老者……）只是当场的视觉描述，跨批次极易撞车
GENERIC_ALIAS_RE = re.compile(
    r"^[一二三四五六七八九十]+(夫人|太太|奶奶|娘|姨|小姐|公子|少爷|爷)$"
    r"|^(蓝|白|青|灰|黑|黄|绿|红)衣(人|青年|老者|少女|女子|汉子)$"
)

# 姓氏+氏（李氏、王氏）重名极多，不能只凭名字跨阵营合并
GENERIC_NAME_RE = re.compile(r"^[\u4e00-\u9fa5]{1,2}氏$")

# 排行/亲属称谓（二哥、四师母、大小姐……）：指向排行位置，不指向具体人
GENERIC_RANK_RE = re.compile(
    r"^[一二三四五六七八九十百千万两大小老少]+"
    r"(?:哥|姐|弟|妹|叔|伯|婶|嫂|师母|师兄|师姐|师弟|师妹|小姐|少爷|公子|爷|娘|姨)$")

# 体格/年龄/外貌称谓本身不含身份信息，两个不同的人在同一段里都可能是"巨汉"。
# 这批词一旦参与并簇，会把互不相干的人串成一条（某个壮汉因"巨汉"并进另一个人，
# 再被带进主角，就是这么发生的），所以单列一份。
GENERIC_ALIAS_EXTRA = {
    "大汉", "巨汉", "恶汉", "壮汉", "汉子", "胖子", "瘦子", "矮子",
    "老者", "老翁", "老道", "老头", "青年人", "青年", "男子", "女子",
    "少女", "少妇", "妇人", "老人", "中年人", "中年男子", "中年妇人",
    "修士", "道人", "道士", "儒生", "书生", "和尚", "女子",
    "大汉", "巨汉", "黑汉", "壮汉", "精壮汉子", "魁梧汉子", "虬须大汉",
    "光头大汉", "络腮胡子大汉", "白面书生", "白须老者", "白发老者",
    # 组织职务：不指向具体的人。两个不同角色都可能被叫「大长老」，共享这类
    # 别名会把分属两派的长老并成一个人，所属与境界随之张冠李戴。
    # （掌门、宗主、师兄、道友等已在 GENERIC_ALIASES 里，不重复列。）
    "大长老", "太上长老", "门主", "教主", "族长", "家主", "堂主",
    "阁主", "岛主", "城主", "国主", "圣主", "护法",
    # 泛称称呼：叙述者对"那个老修士/小家伙"的代称，同样不指向具体的人。
    # 两个角色的记录共用这类别名，会把互不相干的人并成一条。
    "老怪物", "老家伙", "老东西", "老鬼", "老怪",
    "小家伙", "小丫头", "小娃", "小子", "此子", "此女", "此人",
    # 自称/身份代词：说话人换个场景就不指同一个人，不能当别名。
    "本侯", "本座", "本尊", "本宫", "老夫", "贫道", "在下", "晚辈",
    "妾身", "小女子", "侍妾", "道侣",
    # 身份/类称：宫主、童子、老妪……在不同语境下指不同的人或东西。
    "宫主", "少门主", "老魔", "童子", "女童", "老妪", "侏儒", "本妃",
    "仙子", "大少", "圣祖化身", "美妇", "少年", "婆婆",
}

# 「外貌/衣着修饰 + 人称」的复合写法：光头大汉、冷艳女子、蒙面修士……
_APPEARANCE = (r"(大|小|胖|瘦|高|矮|壮|精壮|魁梧|虬须|虬髯|络腮|络腮胡|秃|秃眉|光头"
               r"|披发|白发|白须|银发|灰发|锦袍|黑袍|白袍|青衫|蓝衫|灰衣|黄衫|皂袍"
               r"|黑衫|儒衫|冷艳|妖艳|艳丽|娇媚|妩媚|美艳|绝美|秀美|清秀|清丽|俏丽"
               r"|貌美|蒙面|蒙脸|面纱|干瘦|枯瘦|白净"
               r"|青袍|灰袍|紫袍|长袍|血袍|绿衫|银衫|银袍|乌衣|宫装|黄巾|红裙|白衣|黑衣"
               r"|黄衣|蓝衣|绿衣|吊眉|驼背|黑脸|红脸|黑瘦|中年|卖笔|绿毛)")
_ROLE = (r"(汉|汉子|大汉|巨汉|老者|老翁|老道|青年|男子|女子|少女|少妇|妇人|人|子"
         r"|修士|女修|男修|道人|道士|儒生|师叔|师伯|师兄|师弟|师姐|师妹"
         r"|中年人|中年男子|中年妇人"
         r"|美妇|老妪|童子|女童|孩童|怪物|长老|美男子|僧人|婆婆|少年)")
GENERIC_ALIAS_EXTRA_RE = re.compile(rf"^{_APPEARANCE}+{_ROLE}$|^(老|小|胖|瘦){_ROLE}$")

# 「姓氏/氏 + 外貌身份」：文姓青年、云姓老者、宋姓女子、慕姓冷艳女子……
GENERIC_DESCRIPTOR_RE = re.compile(
    r"^[\u4e00-\u9fa5]{1,2}(姓|氏)[\u4e00-\u9fa5]{0,3}"
    r"(老者|青年|中年人|中年男子|中年妇人|男子|女子|少女|少妇|妇人"
    r"|修士|女修|男修|大汉|汉子|道人|儒生|人)?$")

# 器物/兽类「修饰 + 类别」：雷珠、巨蟒、古灯、银色傀儡……是类别描述，不是专名。
# 修饰词只用颜色/材质/大小/数量/形态词表，不做任意字通配，避免误伤独有宝物正名。
_OBJECT_MOD = (
    r"(?:(?:黄|白|黑|青|红|蓝|绿|紫|灰|粉|彩|金|银|铜|铁|钢|玉|石|木|竹|纸|布|丝"
    r"|血|骨|冰|火|风|雷|电|天|地|玄|暗|明|光|幽|古|旧|新|破|残|巨|大|小|微|细|粗"
    r"|长|短|圆|方|尖|赤|碧|翠|墨|素|尸|迷你|黄金|白银|青铜|玄铁|五色|七彩|白濛濛)+"
    r"|[一二三四五六七八九十百千万几数]+(?:盏|枚|柄|把|颗|粒|条|只|头|座|件|张|道|口)?"
    r"|(?:黑|白|红|青|蓝|绿|紫|金|银|灰)色)"
)
_OBJECT_CLASS = (
    r"(?:珠|圆珠|剑|刀|枪|戟|锤|斧|鞭|弓|箭|盾|甲|幡|旗|镜|尺|细链|链|锁|环|镯|佩"
    r"|笛|琴|扇|伞|钟|鼎|塔|古灯|灯|炉|瓶|壶|杯|盘|盒|箱|袋|网|绳|索|笼|傀儡|符箓|符"
    r"|丹|丸|散|阵|图|卷|册|轴|山峰|峰|舟|船|车|轿|碑|柱|钉|针|线|丝|巨猿|猿|雕|蟒|蛇"
    r"|蛟|蜘蛛|蛛|蜂|蚁|蝎|虫|狼|虎|豹|狮|熊|象|鹰|鹤|龟|鱼|鸟|雀|麒麟|巨蟹|怪物|兽|尸|影)"
)
GENERIC_OBJECT_RE = re.compile(rf"^{_OBJECT_MOD}+{_OBJECT_CLASS}$")

# 「称谓」后缀：搭配 单字前缀（姓氏或名首字）或复姓表成泛称（白师妹、金兄、青道友、
# 欧阳道友）；两字以上名字/尊号 + 称谓（血光大人、宝花大人）是专称，不在此列。
GENERIC_TITLE_SUFFIXES = (
    "师兄", "师姐", "师弟", "师妹", "道友", "道兄", "前辈", "大人", "仙子",
    "姑娘", "长老", "公子", "小姐", "夫人", "门主", "宫主", "帮主", "教主",
    "宗主", "掌门", "庄主", "阁主", "岛主", "城主", "师叔", "师伯", "师祖",
    "师傅", "师母", "老祖", "圣祖", "殿下", "陛下", "老哥", "老弟", "兄弟",
    "姐姐", "哥哥", "少爷", "老爷", "大爷", "大娘", "仙师", "上人", "真人",
    "姑姑", "丫头", "贤弟", "贤兄", "贤侄", "贤妹",
    "兄", "姐", "哥", "弟", "妹", "叔", "伯", "婶", "嫂", "爷", "某",
)
GENERIC_COMPOUND_SURNAMES = (
    "万俟", "司马", "上官", "欧阳", "夏侯", "诸葛", "闻人", "东方", "赫连", "皇甫",
    "尉迟", "公羊", "澹台", "公冶", "宗政", "濮阳", "淳于", "单于", "太叔", "申屠",
    "公孙", "仲孙", "轩辕", "令狐", "钟离", "宇文", "长孙", "慕容", "鲜于", "闾丘",
    "司徒", "司空", "端木", "拓跋", "百里", "东郭", "呼延", "西门", "南宫", "独孤",
)


def _is_title_address(an):
    for title in GENERIC_TITLE_SUFFIXES:
        if an.endswith(title):
            prefix = an[:-len(title)]
            if len(prefix) == 1 or prefix in GENERIC_COMPOUND_SURNAMES:
                return True
    return False


def is_generic_alias(a):
    """该名字是否有资格参与"别名→实体"的归并。

    泛称、序数称谓、颜色+衣着、姓氏+氏、姓氏+外貌身份、体格/外貌称谓都不算：
    它们指向身份或当场外观，跨批次极易撞车。合并与检测共用这一处判定，避免
    两边口径漂移。
    """
    an = norm(a)
    if not an or len(an) < 2:
        return True
    return (an in GENERIC_ALIASES or an in GENERIC_ALIAS_EXTRA
            or bool(GENERIC_ALIAS_RE.match(an))
            or bool(GENERIC_RANK_RE.match(an))
            or bool(GENERIC_ALIAS_EXTRA_RE.match(an))
            or bool(GENERIC_DESCRIPTOR_RE.match(an))
            or bool(GENERIC_NAME_RE.match(an))
            or bool(GENERIC_OBJECT_RE.match(an))
            or _is_title_address(an))


def alias_name_conflicts(records, name_index=None):
    """找出"某实体的别名恰好是另一个实体的正名"的情况。

    这类别名不是昵称，而是另一个人（杜东、紫灵仙子……）。直接据此并簇会把
    两个人并成一条，所以只做检测，由 merge_overrides.json 的 merge 白名单决定
    是否真的算同一人。

    records: 可迭代的 dict，需有 id / name / aliases。
    name_index: 正名 → 实体 id 的映射；不给就按 records 现场构建（同名取先出现者）。
    返回 [{"alias","owner_id","owner_name","target_id","target_name"}, ...]。
    """
    recs = list(records)
    if name_index is None:
        name_index = {}
        for r in recs:
            n = norm(r.get("name"))
            if n:
                name_index.setdefault(n, r.get("id"))
    out, seen = [], set()
    for r in recs:
        own = norm(r.get("name"))
        for a in r.get("aliases") or []:
            an = norm(a)
            if not an or an == own or is_generic_alias(an):
                continue
            target = name_index.get(an)
            if not target or target == r.get("id"):
                continue
            key = (r.get("id"), an, target)
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "alias": an,
                "owner_id": r.get("id"),
                "owner_name": r.get("name"),
                "target_id": target,
                "target_name": next((x.get("name") for x in recs
                                     if x.get("id") == target), an),
            })
    return out


def norm(s):
    """归一化名字用于匹配：去空格、去标点、全角转半角。"""
    s = (s or "").strip()
    s = s.replace("　", "").replace(" ", "")
    s = re.sub(r"[·・．.、，,（）()\[\]【】]", "", s)
    return s


def sim(a, b):
    """粗粒度相似度：完全包含或 2-gram Jaccard。"""
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if len(a) >= 2 and len(b) >= 2 and (a in b or b in a):
        return 0.75
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def entity_id(name, type_="character"):
    """新实体的确定性 id：由 name + type 派生，8 位。

    为什么不是随机 / uuid：同一本书重跑一次、换一台机器、隔一年再合并，
    都必须得到同一个 id —— 否则批次 diff 全红、页面锚点失效、merge-log 无法互证。
    8 位 = 32 bit，单本两千条实体的碰撞概率约 0.05%；真撞了由 merge 加 `_2` 兜底。

    只用于**缺 id** 的新实体；手写的可读 id 一律保留（存量批次经人工审过）。
    """
    key = f"{norm(name)}|{type_ or 'character'}"
    return "e_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def place_id(name):
    """新地点的确定性 id：由规范地名派生，8 位。

    与 entity_id 同款理由：同一本书重跑、换机器、并行分批抽取，同一规范地名
    都必须得到同一个 id——否则同一地点在兄弟批次各写各的 slug，`lint_batch
    --all` 报「地点 id 冲突」或「一个地名用了多个 id」，只能人工改批次。
    只用于**缺 id** 的地点；手写的可读 id 一律保留（存量批次经人工审过）。
    地名归一后为空时返回空串，调用方须先保证 name 非空。
    """
    key = norm(name)
    if not key:
        return ""
    return "p_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def foreshadow_id(content):
    """新伏笔的确定性 id：由 content 文本派生，8 位。

    伏笔没有正名，身份是 content 那段描述；按内容哈希派生后，不同内容不会再
    撞到同一个手写 slug（实测同一弧线两条伏笔都写成 f_huajiu_chuancheng）。
    同一伏笔换一种措辞时 hash 不同，由 merge 的内容相似度归并 + id_map 并回
    首次条目，与归并语义一致。只用于**缺 id** 的伏笔；手写可读 slug 或沿用
    目录 id 一律保留。content 归一后为空时返回空串。
    """
    key = norm(content)
    if not key:
        return ""
    return "f_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]
