# 共享职务别名误并 → 机制防护落地 · 执行工作流

> **历史执行记录**：本文记录的是 2.6.1 → 2.6.2 那轮改动的完整闭环，不是当前流程文档；现行流程以 `skills/novel-atlas/SKILL.md` 与 `references/analyze.md` 为准。
>
> **适用范围与前置条件**：本文记录「两个角色共用职务/称谓别名 → 被 merge 并成一条 → 所属与境界张冠李戴」从定性与定位、代码防护、测试、重跑到重装自检的完整闭环。对应仓库形态为「仓库根 `scripts/` 源码 + `skills/novel-atlas/` 分发副本」，仅用标准库；本次改动对应版本 2.6.1 → 2.6.2，提交 `fa22b90`。下文 `<SKILL_DIR>` 指当前加载到的 skill 目录（仓库内即 `skills/novel-atlas`，安装后以实际路径为准）。
>
> **Python 解释器**：本机系统 `python` 可能低于 3.10，遇到 `write_text(newline=...)` 之类参数会直接失败；仓库内统一用 `.\.venv\Scripts\python.exe`（下文命令仍写 `python`，按你的环境替换）。
>
> 约定：每个阶段按 **目的 / 命令 / 验收判据 / 踩过的坑** 四段写。正文不维护实体数、召回率、警告数等易变数字；要看基线去 `eval/runs/`、`merge_log.json` 与 `validate.py` 的当次输出。

## 机制一览（本次落地）

| 层 | 位置 | 作用 |
| --- | --- | --- |
| 抽取 | `lint_batch.py` 的 `entity_alias_generic` 警告 | 实体别名是职务/泛称时当场提示改写，不等 merge |
| 归并 | `na_names.py` 的 `GENERIC_ALIAS_EXTRA` | 职务/称谓/外貌/姓氏描述不进别名索引，共用一个称呼也不并簇 |
| 去重 | `na_merge_entities.py` 的 `cooccurrence_blocks` | 同一批次里同时出现的两个 id 是两个人，别名不把他们连起来 |
| 排障 | `na_merge_entities.py` 的 `split_ineffective` | `merge_overrides.json` 的 `split` 没拆开时明确报错并说明原因 |
| 校验 | `na_merge_entities.py` 的 `realm_conflicts` | 一个并簇里并存两个修为值时报告，区分「跨批次进阶」与「两人误并」 |
| 口径 | `references/schema.md` / `references/analyze.md` | `aliases` 只装专称；补「两人被并成一条」的排查步骤 |

## 阶段 0 · 定性：先分清「视图不显示」与「数据被并错」

**目的**

角色在百科/图谱正常、在境界界面不显示，是前端只画 `power_history`、而百科读 `attrs.修为`；两条本该独立的人物变成一条，则是归并错误——常见表现是百科正文写着一个人的境界，境界界面却显示另一个人的。两者的修法完全不同，先定性再动代码。

**命令**

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/<书名>"
```

```bash
python eval/score.py --book "output/<书名>" --gold eval/gold/<书名>-1-800.json
```

没有对应 gold 时，直接查 `atlas/entities.json`：按正名与别名各搜一遍，看目标人物是否只剩一条、`aliases` 里是否混进了别人的称呼。

**验收判据**

- 能说出症状属于哪一类：视图缺省（前端回退）还是数据误并（归并层）。
- 数据侧能定位到具体实体：`attrs.修为` 与 `power_history` 末节点矛盾，或一条记录里混着两个人的身份。
- 评分基线已记录（实体/关系召回、地点、伏笔），供改完对比。

**踩过的坑**

- 只看页面容易误判成渲染 bug；先确认 `atlas/entities.json` 里有几条目标人物。
- `validate.py` 的「`attrs.修为` 与 `power_history` 末节点不一致」是数据侧信号，不要先改前端。
- `score.py` 与 gold 只在仓库 `eval/`，不进 skill 包；skill 用户没有这套基线。

## 阶段 1 · 定位：merge 的三条归并路径与 split 的边界

**目的**

搞清楚是谁把两条并成一条：正名归并（构建阶段）、别名 union-find，还是 `merge_overrides.json` 的白名单；同时确认 `split` 能拦住哪一层。

**仓库形态（必读）**

- 仓库根 `scripts/` 是源码；`skills/novel-atlas/scripts/` 是分发副本，由 `scripts/sync_skills.py` 生成。
- `tests/` 把仓库 `scripts/` 加入 `sys.path`，经 `_bootstrap.py` 把 `novel_atlas.*` 映射到同目录 `na_*.py` / `na_pkg_*.py`；改 `scripts/` 就是改源码。

**命令**

```bash
python scripts/sync_skills.py --check
```

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/<书名>"
```

读三处：`output/<书名>/atlas/entities.json` 的目标记录、`merge-log.json` 的 `summary` 与 `clusters`、`merge_overrides.json` 的 `split`。

**验收判据**

- 能判定路径：**正名相同**（构建阶段已合并，`split` 拆不开）还是**共享别名**（union-find，`split` 可拦）。
- 定位到 `na_merge_entities.py` 的 `name_to_idx` / `alias_owner` / `union` / `split` 检查。

**踩过的坑**

- `split` 只对别名 union 生效；同名记录在 pool 构建阶段就合并了，写 `split` 没有任何效果。
- 共享别名的场景要先从一侧删掉那条别名，`split` 才可能生效；只改 overrides 不改数据会静默失败（2.6.2 起会报 `split_ineffective`）。
- 别急着改批次数据：根因可能在归并语义，数据侧裁剪会误伤同一人在不同批次的不同称呼。

## 阶段 2 · 改代码：抽取、归并、排障三道闸

**目的**

抽取端不写职务别名；归并端不拿职务别名并簇；`split` 没生效时必须报出来，而不是让人以为改完 overrides 就拆开了。

**源码改动**

`scripts/na_names.py`：

- `GENERIC_ALIAS_EXTRA` 补入组织职务与泛称称谓（大长老、太上长老、门主、族长、家主、堂主、护法、城主、国主等）。
- 已在 `GENERIC_ALIASES` 里的（掌门、宗主、师兄/师姐、道友、前辈）不重复列，避免同一集合里两套口径。

`scripts/lint_batch.py`：

- 实体别名命中 `is_generic_alias` 时报 `entity_alias_generic` 警告，提示只保留原文专称。

`scripts/na_merge_entities.py`：

- 别名 union-find 结束后，按最终分簇复查每条 `split`；仍在一起就记 `split_failures`，并区分 `same_name`（只能改名/加限定）与 `indirect_merge`（先删共享别名）。
- `union` 增加共现守卫：两个簇的 `_sources` 有交集（同一批次同时出现）时拒绝并簇，除非 `merge_overrides.json` 的 `merge` 白名单强制；`merge_log` 记 `cooccurrence_blocks`。
- 同样在并簇阶段收集各成员的 `attrs.修为`：一个簇里出现两个不同值就记 `realm_conflicts`，终端提示可能是跨批次进阶，也可能是两人误并。
- `merge_log` 增写 `summary.split_ineffective`、`summary.realm_conflicts` 与顶层清单；终端打印前几条原因。

**命令**

```bash
python -m unittest tests.test_merge tests.test_lint_evidence -v
```

**验收判据**

- 共用职务别名的两个角色保持两条，`summary.alias_merges` 不因它增加。
- 同名 `split` 报 `same_name`；生效的 `split` 不报。
- 职务别名报 `entity_alias_generic`，专称别名不报。

**踩过的坑**

- 只扩 `GENERIC_ALIAS_EXTRA` 不加测试，合并与检测两处口径迟早漂移；`is_generic_alias` 此前没有直接用例，要补正反例。
- 带姓氏的写法（某师兄、某长老）是专称，不能被泛称正则误伤；改完用「姓氏+称谓」的反例锁住。
- 注释与测试数据不要写具体书的角色名（`AGENTS.md` 规则），用「甲长老/乙」这类占位。

## 阶段 3 · 测试：正反例 + 全量

**目的**

用单元测试固定「职务别名不并簇」与「split 未生效要报」两条新语义，同时确认既有别名桶/白名单语义不变。

**命令**

```bash
python -m unittest tests.test_merge -v
```

```bash
python -m unittest discover -s tests -q
```

**验收判据**

- 定向用例覆盖：职务词为真、姓氏+称谓为假、共用职务别名不并、同名 `split` 报 `same_name`、生效 `split` 不报、lint 警告正反例。
- 全量通过（允许既有 skip）；既有「别名撞他人正名」「白名单放行」「别名桶自动并簇」语义不变。

**踩过的坑**

- 先 `sync_skills.py` 再跑全量：vendor 一致性用例会因副本漂移失败，别误判成逻辑回归。
- 系统 `python` 过旧会让一批用例失败在 3.10+ 参数上，先换 `.venv` 再判断是不是真回归。

## 阶段 4 · 重跑与验证：顺序不能反

**目的**

用修好的归并逻辑重建 `atlas/`，再补地点层级、提及轨迹，跑校验与评分，确认修好误并的同时没有掉召回。

**命令**

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/<书名>"
```

```bash
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/<书名>" write
```

```bash
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/<书名>" audit --report "output/<书名>/place-audit.md"
```

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/<书名>" apply
```

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/<书名>"
```

```bash
python eval/score.py --book "output/<书名>" --gold eval/gold/<书名>-1-800.json
```

**验收判据**

- 目标人物仍是两条，身份、所属、`power_history` 不再互相串；`validate.py` 结果仍为「通过」。
- 评分与阶段 0 的基线逐项对比：实体召回/精确、关系召回、地点、伏笔、境界没有因过滤变严而下降。
- `merge_log.json` 的 `summary.split_ineffective` 为 0，或每条失败都能解释。

**踩过的坑**

- **`merge.py` 会从批次重建 `atlas/`**，`place_levels.py write` 与 `mentions.py apply` 写进 `atlas/` 的内容会被覆盖；顺序必须是 merge → place_levels write → place_levels audit → mentions。
- `eval/runs/` 里的 `generated_at` 与 `candidate_sha256` 每次重跑都会变，指标不变属正常，别当成回归。
- 只去掉别名、不删批次里的那条，下次重跑还会回来；要根治就改批次（或让 lint 在抽取时拦住）。

## 阶段 5 · 文档与版本

**目的**

把别名口径、排查步骤与行为变更写进 skill 文档和版本记录，并同步分发副本。

**改动位置**

- `skills/novel-atlas/references/schema.md`：`aliases` 只装专称，职务/泛称会让两人并成一条。
- `skills/novel-atlas/references/analyze.md`：失败处理表补「两个角色被并成一条」的排查步骤。
- `CHANGELOG.md`（仓库根，安装包不附带）：新增对应版本条目，写清根因、三道闸与测试。
- 版本号三处：`skills/novel-atlas/SKILL.md` frontmatter、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`（顶层与 skill 条目两处）。
- `skills/novel-atlas/_VENDORED.md` 由 `sync_skills.py` 生成，**勿手改**。

**命令**

```bash
python scripts/sync_skills.py --prune
```

```bash
python scripts/sync_skills.py --check
```

**验收判据**

- `--check` 报「与源码一致」且退出码 0。
- skill 文档里不出现 `python scripts/...`（装完没有仓库根，有测试守着）；`git diff --numstat` 无整篇重排噪声。

**踩过的坑**

- 文档保存钩子可能把整篇 Markdown 重排（标点、引用块、空格），改动行数异常时先还原再用唯一锚点插入。
- `sync_skills.py` 不带 `--prune` 时，删过的文件会留在副本里，`--check` 报「余」。

## 阶段 6 · 新用户重装自检

**目的**

以新用户视角确认分发副本自包含：脚本能跑、入口参数齐、真实数据能端到端合并。

**步骤**

1. 把 `skills/novel-atlas` 整目录复制到仓库外或 `.tmp/` 下的临时目录，模拟安装后的路径。
2. 入口逐个 `--help` 冒烟（merge、lint_batch、validate、place_levels、mentions、score 除外——评分不在包内）。
3. 用副本对真实书目录跑一次 `merge.py`，确认真实批次能端到端走通。

**验收判据**

- 各入口 `--help` 退出码 0、参数齐全。
- 副本跑 merge 的输出与源码侧一致（实体数、冲突数对得上）；之后按阶段 4 的顺序补跑 place_levels 与 mentions。

**踩过的坑**

- 在副本里跑 merge 会重写 `atlas/`，之前写入的层级与提及轨迹会被覆盖：跑完要按顺序补 `place_levels.py write`、`mentions.py apply`，再跑校验与评分。
- 安装副本路径随宿主不同，自检时不要写死旧安装目录；临时目录用完即删。

## 阶段 7 · 提交：单主题，不推送

**目的**

把代码、测试、文档、版本作为一次可回滚的提交落到本地。

**命令**

```bash
git status --short
```

```bash
git diff --numstat
```

核对范围后暂存并提交：

```bash
git commit -m "fix(merge): 职务/称谓别名不再参与并簇（2.6.2）"
```

**验收判据**

- 单一主题：抽取提示、归并过滤、`split` 报告、文档、测试、版本号一起进；提交信息写清根因与验证。
- 提交后 `git status` 只剩用户自己的未暂存改动（如 `AGENTS.md` 的规则补充），不被顺带提交。

**约束（AGENTS.md）**

- 禁止未经用户明确同意执行 `git push`（含 `--force` / `--force-with-lease` / `--tags` 等任意变体）；本次只提交到本地。

## 失败模式表

| # | 现象（原始报错/输出） | 根因 | 正确做法 |
| --- | --- | --- | --- |
| 1 | `merge_overrides.json` 里写了 `split`，重跑后两条仍在一条记录里 | 同名记录在 pool 构建阶段已合并，`split` 只拦别名 union | 改名或用限定名区分；2.6.2 起看 `summary.split_ineffective` 的 `same_name` 提示 |
| 2 | 删了一条共享别名后 `split` 仍无效 | 别名只是其中一条边，同名或第三方记录仍把两组连在一起 | 先看 `split_failures` 的 `reason`：同名只能改名，`indirect_merge` 要找共享别名/白名单 |
| 3 | 校验通过但角色境界仍显示成别人的 | 只修了声明的字段，没查 `aliases` 里是否混入别人的称呼 | 按阶段 0 查 `atlas/entities.json`：一条记录里出现两个人的身份就是误并；`merge-log.json` 的 `realm_conflicts` 会列出同一簇里的两套修为值，回到阶段 1 |
| 4 | 重跑 merge 后地点层级又缺、提及轨迹消失 | `merge.py` 从批次重建 `atlas/`，覆盖了后处理写入 | 固定顺序：merge → place_levels write → mentions apply → validate → score |
| 5 | 系统 `python` 跑测试批量失败，报 `unexpected keyword argument 'newline'` 一类 | 系统解释器低于 3.10，源码用了较新的标准库参数 | 用仓库 `.\.venv\Scripts\python.exe` 重跑再判断 |
| 6 | PowerShell 里多行/带引号的临时脚本报语法错 | shell 解析与 Python 字符串互相干扰 | 用 Write 把脚本写到 `.tmp/*.py`，再 `python .tmp/x.py` 执行 |
| 7 | `sync_skills.py` 跑完仍报副本漂移 | 只同步未校验；或有手工改动残留 | 同步后再跑 `--check`，退出码 0 且报「与源码一致」才算数 |
| 8 | 全量单测 vendor 用例失败 | 改了 `scripts/` 但副本未同步 | 先 `sync_skills.py --prune` 再跑全量 |
| 9 | `merge.py --book "output/<书名>/data.json"` 报 `--book 要传书目录` | `--book` 只认书目录 | 传 `output/<书名>`，具体文件由脚本自己找 |
| 10 | `place_levels.py --check .` 报缺 `--book` | 统一寻址后位置参数与 `--check` 开关都改过 | `place_levels.py --book "output/<书名>" check`（写回用 `write`） |
| 11 | skill 文档里写 `python scripts/merge.py` 被测试拦下 | 安装后的 skill 没有仓库根 | 文档命令一律用 `<SKILL_DIR>/scripts/...`；仓库根命令只写在 `WORKFLOW.md` 这类仓内文档 |
| 12 | 重跑评分后 `eval/runs/` 两个文件总在变 | `generated_at` 与 `candidate_sha256` 每次都变 | 只对比指标字段；指标不变就照常提交记录 |

## 下次照着做的 checklist

- [ ] 定性：查 `atlas/entities.json` 有几人、`validate` 是否报境界与轨迹矛盾；记下评分基线
- [ ] 定位：判断同名还是共享别名；确认 `split` 属于哪一层，别对同名写 `split`
- [ ] 代码：`na_names.py` 职务/泛称词 → `lint_batch.py` 警告 → `na_merge_entities.py` split 复查与 `realm_conflicts`
- [ ] 测试：职务/专称正反例、共用别名不并、split 报告、lint 正反例；先同步副本再跑全量
- [ ] 重跑：merge → place_levels write → place_levels audit → mentions apply → validate → score；逐项对比基线
- [ ] 文档版本：schema / analyze / CHANGELOG / 三处版本号；`sync_skills.py --prune` 后 `--check`
- [ ] 重装：复制副本到临时目录 → 入口 `--help` → 真实书 merge 端到端 → 补跑后处理 → 清理
- [ ] 提交：`git status` / `git diff --numstat` 核对，单主题提交，不 push，不混入用户自己的改动
