# 数据集重跑事故 → 修复上线 · 执行工作流

> **适用范围与前置条件**：本文记录一次「merge 别名过度归并」事故从诊断到上线的完整闭环，对应仓库形态为「仓库根 `scripts/` 源码 + `skills/novel-atlas/` 分发副本」，Python 3.9+、仅用标准库、不需要 API key；本次改动对应版本 1.3.1 → 1.3.2，提交 `59f5787`。下文 `<SKILL_DIR>` 指当前加载到的 skill 目录（仓库内即 `skills/novel-atlas`，安装后以实际路径为准）；跑脚本前先 `cd` 到书目录或仓库根，产出路径相对当前工作目录。
>
> **命令已按 1.4.0 的寻址契约重写**：所有脚本只认 `--book "<书目录>"`，`--out` 一律是产物目录，交付形态用 `--delivery single|assets|link`。旧版的 `--data` / `--dir` / `--workdir` / `--single` / `--external` / `--assets` 已移除，照抄 1.3.x 的历史命令会直接报 `unrecognized arguments`。
>
> 约定：每个阶段按 **目的 / 命令 / 验收判据 / 踩过的坑** 四段写；命令均为单行可直接粘贴。正文中不维护实体数、关系数、警告数、字节数、耗时等易变数字，这些只在文末附录「某次实测快照」出现，并标注为示例值。

## 阶段 0 · 诊断：从校验与疑点报告确认「别名过度归并」

**目的**

用校验结果、疑点清单和基线对照，量化「某实体把别的独立人物吸成自己别名」的规模，而不是凭一两个例子下结论；同时把本次事故与抽取阶段的缺简介、地点断链等其他问题区分开。

**命令**

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/<书名>"
```

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/<书名>" --list
```

基线对照探针（放在书目录 `spec/` 下的临时脚本，只读两份 `data.json`）：遍历新数据每个实体的 `aliases`，若别名恰好命中基线另一实体的正名，即记为「疑似把别人当别名吸收」的条目；同时统计别名条数、实体条数与基线的差值。校验结果、疑点清单与基线对照汇总进质量报告（`output/<书名>/` 下的报告 HTML），作为定性依据。

**验收判据**

- 能列出被吸并的实体清单（谁吸收了谁、吸收了哪些正名）。
- `anomalies.json` 中存在 `alias_candidate` 类疑点：「别名指向另一个实体，当前未被 merge 合并」。
- 别名条数较基线异常上涨，质量报告把「别名跨实体过度归并」列为核心问题。
- `validate.py` 报告里以「缺少 desc」为主的错误属于抽取 stub 问题，与本次归并事故分开处理，不要混为一谈。

**踩过的坑**

- 早期尝试过数据侧包扎：写临时脚本把批次里跨实体的别名直接裁掉。这会误伤同一人在不同批次的不同称呼，且根因仍在 merge 语义层；正确做法是回到归并代码加拦截与白名单，而不是改批次数据。
- 只看主角条目别名变长不足以定性；必须有基线对照或独立人物正名命中的证据链。

## 阶段 1 · 定位代码：分清源码、副本与测试映射

**目的**

确认改动落点，避免改了分发副本、漏了源码，或测试跑到旧逻辑上。

**仓库形态（必读）**

- 仓库根 `scripts/` 是源码；`skills/novel-atlas/scripts/` 是随包分发副本。
- `tests/` 把仓库 `scripts/` 加入 `sys.path`，经 `scripts/_bootstrap.py` 的扁平 finder 把 `novel_atlas.*` 模块名映射到同目录 `na_*.py`（普通模块）/ `na_pkg_*.py`（包）。因此**改 `scripts/` 就是改源码**；副本由 `scripts/sync_skills.py` 生成。
- `_bootstrap.py` 在源码形态下不启用扁平映射（仓库有真实包目录）；分发形态（脚本被平铺成 `na_*.py`）才由 finder 映射模块名。

**命令**

```bash
python scripts/sync_skills.py --check
```

随后阅读 `scripts/na_names.py`（名称归一化、泛称过滤、相似度）与 `scripts/na_merge_entities.py`（实体归并：正名归并、别名 union-find、阵营修正、归并审计）。

**验收判据**

- `--check` 能报出源码与副本是否漂移（无漂移时退出码 0）。
- 定位到别名归并分支在 `na_merge_entities.py` 的 union-find 段：别名 → 实体下标索引、`alias_owner`、与正名索引 `name_to_idx` 的匹配。

**踩过的坑**

- 全量测试里有校验「源码与副本一致」的用例；副本漂移时它会失败（断言源码侧与副本侧文件数/内容不一致）。先跑同步再跑测试，不要把 vendor 一致性失败误判成逻辑回归。

## 阶段 2 · 改代码：拦截分支、泛称过滤与冲突日志

**目的**

在归并层加两道闸：① 别名撞上他人正名时默认不并簇，只记冲突；② 外貌/身份类泛称不进别名索引，阻断无关人物串链。

**源码改动**

`scripts/na_names.py` 新增四个符号：

- `GENERIC_ALIAS_EXTRA`：体格/年龄/外貌称谓集合（巨汉、老者、修士、书生等）。
- `GENERIC_ALIAS_EXTRA_RE`：「外貌/衣着修饰 + 人称」复合写法正则（光头大汉、锦袍中年人、蓝衣少女等）。
- `is_generic_alias(a)`：合并与检测共用的泛称判定（集合 + 三条正则 + 姓氏+氏），避免两边口径漂移。
- `alias_name_conflicts(records, name_index=None)`：只检测「别名恰好是另一实体正名」的情况，返回冲突明细 `[{alias, owner_id, owner_name, target_id, target_name}]`，本身不做并簇。

`scripts/na_merge_entities.py`：

- 新增 `_looks_like_alias_bucket(rec, owner_name)`：判断目标记录是「别名桶」还是另有独立记载的人物。目标无 `desc`，或 `desc` 里点名了 owner（如「外人眼中的韩立」），视为别名桶；其余当独立人物。
- 别名分支拦截：目标不是别名桶、且不在 `merge_overrides.json` 的 `merge` 白名单里 → 记入 `alias_conflicts` 并 `continue`，不执行 union；白名单显式成对才并簇。
- `merge_log` 增写 `alias_conflicts`（全部明细）与 `summary.alias_name_conflicts`（总数）；终端打印前几条冲突。

**命令**

```bash
python -m unittest tests.test_merge -v
```

**验收判据**

- 新单测通过；`merge-log.json` 的 `summary` 含 `alias_name_conflicts`，顶层含 `alias_conflicts` 明细。
- 终端出现「别名跨实体冲突 N 处……确属同一人请写进 merge_overrides.json 的 merge 白名单」类提示行。

**踩过的坑**

- 第一版实现把「别名桶」也一并拦下，导致既有「别名桶应自动并回主条」的用例失败（详见阶段 3）；判别函数就是为兼容这部分旧语义而补的。

## 阶段 3 · 测试：定向用例 + 全量口径，保留旧别名桶语义

**目的**

用单元测试固定新旧两种行为：独立人物不被吸并，别名桶仍按原逻辑自动并簇。

**命令**

定向跑实体归并用例：

```bash
python -m unittest tests.test_merge -v
```

全量口径（仓库根，标准库 unittest，无第三方依赖）：

```bash
python -m unittest discover -s tests -q
```

**第一版过激导致既有失败（必须保留的教训）**

第一版拦截过于激进：凡是「别名 = 他人正名」一律不并簇。既有用例 `test_name_and_alias_cluster_into_one_record` 因此失败——该用例里「韩老魔」是外人眼中的韩立（目标条目 `desc` 写着「外人眼中的韩立」），属于别名桶，期望仍并回韩立一条；拦截后变成两条，断言记录数不符。

据此引入 `_looks_like_alias_bucket` 判别：目标无独立简介，或简介点名 owner，才沿用旧的自动并簇；其余一律当独立人物，交 `merge_overrides.json` 的 `merge` 白名单裁决。

**新增用例（`AliasNameConflictTest`）**

- `test_proper_name_alias_does_not_merge_by_default`：别名撞他人正名，默认两条独立，`summary.alias_name_conflicts` 为 1，冲突明细字段齐全。
- `test_whitelisted_pair_still_merges`：overrides 白名单显式成对时仍并簇，冲突数为 0。
- `test_generic_alias_is_not_a_conflict`：泛称别名（蓝衣人等）不算冲突，也不并簇。

**验收判据**

- 定向与全量均通过；既有 `test_name_and_alias_cluster_into_one_record` 语义不变（别名桶自动并簇）。
- 新增三条用例覆盖「默认拦截 / 白名单放行 / 泛称豁免」。

**踩过的坑**

- 全量测试前先 `python scripts/sync_skills.py` 同步副本；否则 vendor 一致性用例因副本漂移失败，干扰判断。

## 阶段 4 · 真实数据探针：内存直调 merge_entities，不跑重 pipeline

**目的**

在改完代码后、正式重跑数据集前，用真实批次快速验证拦截是否生效，避免每轮都跑完整合并管线。

**为什么不能直接跑 merge 验证**

`merge.py` 全管线要读全部批次、做关系重映射、伏笔去重、器物/概念重复清理、断链清理并写盘，重且慢；改一轮跑一遍代价过高。探针脚本只在内存里调 `merge_entities(batches)`，直接看返回的实体、id 映射与 merge_log，不落盘。

**探针做法**

在书目录 `spec/` 下写临时脚本：`sys.path` 插入仓库 `scripts/`，`import _bootstrap` 后从 `novel_atlas.merge.entities` 导入 `merge_entities`；遍历 `out/batch-*.json` 构造 `(source, batch)` 列表调用；打印 `summary.output_entities` / `alias_merges` / `alias_name_conflicts`；抽查主角条目别名里是否仍含独立人物正名；列出冲突前若干条（owner、alias、target、首现章）。

**第一版效果不足 → 追到第二条漏洞：别名↔别名串链**

第一版拦截后，抽查发现韩立条目别名里仍含杜东（独立人物）。追查发现：除了「别名 → 正名」这条边，还有「别名 ↔ 别名」串链——两个无关实体共用一个非通用的外貌别名（如「巨汉」），别名索引把它们互相 union，杜东先因「巨汉」并到铁奴，再被带进韩立。补上 `GENERIC_ALIAS_EXTRA` / `GENERIC_ALIAS_EXTRA_RE` 后，外貌类泛称不进 `alias_owner` 索引，串链被切断。

**验收判据**

- 主角及主要条目别名中不再出现独立人物的正名；残留可疑称呼都进入了冲突清单，而不是被吸并。
- 冲突明细能对回具体批次与首现章。

**踩过的坑**

- 探针得到的实体数、`merge.py` 实跑产物数、截断投影实体数是三种不同口径，不能互相对账（见失败模式表第 9 条）。

## 阶段 5 · 重跑数据集：merge → 校验 → 地点层级 → 疑点 → 页面

**目的**

用修好的归并逻辑重跑整套批次，依次通过校验、地点体检、疑点生成，再出单页地图集。

**命令**（书目录为当前工作目录；`<SKILL_DIR>` 按安装位置替换）

```bash
python "<SKILL_DIR>/scripts/merge.py" --book "output/<书名>" --genre <题材> --platform <平台> --status 完结
```

```bash
python "<SKILL_DIR>/scripts/mentions.py" --book "output/<书名>" apply
```

```bash
python "<SKILL_DIR>/scripts/validate.py" --book "output/<书名>"
```

```bash
python "<SKILL_DIR>/scripts/place_levels.py" --book "output/<书名>" check
```

```bash
python "<SKILL_DIR>/scripts/anomalies.py" --book "output/<书名>"
```

```bash
python "<SKILL_DIR>/scripts/build.py" --book "output/<书名>"
```

```bash
python eval/score.py
```

最后一条在仓库根跑，用 gold set 给这次产出打分并把记录写进 `eval/runs/`；它复用
`scripts/accuracy.py` 的口径，但脚本放在 `eval/` 而不是 `scripts/`，不进 skill 包。

**验收判据**

- `validate.py` 末行为「结果：通过」（可带警告）；`place_levels.py … check` 退出码 0；`anomalies.json` 生成。
- `build.py` 输出末尾为「单文件内嵌（数据 + 素材）」；只抽了部分章时页面会标明覆盖范围，属预期。
- `eval/runs/<书名>-<章数>.json` 与 `latest.json` 已更新，`candidate.sha256` 与当前 `data.json` 一致；与上一份记录比，指标掉下来的项要在提交说明里写清原因。

**踩过的坑**

- `merge.py` 的 `--genre` / `--platform` / `--status` 在 1.4.0 及以前**不粘住**：第二次重跑省略它们会把 `meta.genre` 重置成「未标注」、platform 置空，且不报错。1.5.0 起改为写进 `meta.json` 后自动复用，重跑不必再带（这条坑正是这次改动的原因）。
- `build.py` 默认 `--delivery single`（数据与素材都内嵌）。用 `--delivery assets` / `link` 出站点形态时，分发要连 `assets/`（和 `data.js`）一起拷。
- 评分脚本在仓库 `eval/`，不要拷进 `skills/novel-atlas/scripts/`：`sync_skills.py --check` 会报「余」，而且 skill 用户没有 gold set，装上只会撞「找不到 gold set」。

## 阶段 6 · 数据侧收尾：补写被分离实体的简介

**目的**

归并拦截后，一批此前被吸进主角、现在独立成条的人物没有简介（stub）；按原文补齐 `desc` / `desc_safe`，消除缺简介校验错误。

**流程**

1. 列缺 `desc` 实体，打包上下文：章节 `summary`、原条 `attrs` / `first_ch`、命中原文片段，写成上下文文件。
2. 派子 agent 按原文为每个实体写简介，输出补丁 JSON（`id → desc`，可带 `first_ch`）。
3. 回填脚本按 `id` 匹配写回对应批次，报告「已回填 / 未匹配」。
4. 重跑 `merge.py`，让新简介进入 `data.json`；再跑校验复核。

**4 个同名拆分 `_2` 实体：写不进批次，只能从主条继承**

李氏 / 刘氏 / 王氏 / 严氏这一组同名拆分实体，其 `_2` 后缀是 merge 终局做全局 id 唯一化时才追加的；批次里只有主条 id，补丁 JSON 里不存在 `_2` 这个 id，简介无法写进批次。处理方式是 merge 之后在 `data.json` 上按 `id[:-2]` 找到同名主条，把 `desc` / `desc_safe` 复制给 `_2` 条目，再复核校验。

**验收判据**

- 回填脚本「未匹配」列表为空（已知的 `_2` 组除外）；缺简介校验错误清零；`_2` 条目 `desc` 非空。
- 新简介能回原文坐标，不补设定、不剧透未读到的内容。

**踩过的坑**

- 回填后这些实体的 `aliases` 里可能仍残留别人的名字（次生问题）；单独评估是否清理，不要混进本次回填。
- 不要试图给 `_2` 实体写批次补丁：批次阶段根本不存在该 id。

## 阶段 7 · 版本与文档：版本号、CHANGELOG 与流程文档同步

**目的**

把行为变更、新增能力、文档更新与本次数据状态写进版本记录，并同步分发副本。

**版本号出现的位置**

- `skills/novel-atlas/SKILL.md`：frontmatter `version:` 字段。
- `.claude-plugin/plugin.json`：`version` 字段。
- `.claude-plugin/marketplace.json`：顶层与 skill 条目两处 `version`。
- `CHANGELOG.md`（仓库根，安装包内不附带）：新增对应版本条目。
- `skills/novel-atlas/_VENDORED.md`：整体指纹，由 `sync_skills.py` 生成，**勿手改**。

**CHANGELOG 四段结构**

- `Added`：新增能力 / 符号（泛称过滤集合与正则、冲突检测函数、冲突日志字段）。
- `Changed`：行为变更（别名撞他人正名默认不并簇，白名单才放行；别名桶仍自动并簇）。
- `Docs`：流程文档与说明更新（`references/analyze.md` 补拦截规则与泛称过滤两段）。
- `Data`：本次数据侧状态快照（重跑后的覆盖、校验、冲突等情况）。

**「Data 不进版本库」的含义**：`Data` 段只是文字记录本次数据状态；数据产物在 `output/` 下，已被 `.gitignore` 排除，不随提交入库。

**命令**

```bash
python scripts/sync_skills.py
```

```bash
python scripts/sync_skills.py --check
```

**验收判据**

- `--check` 报告源码与副本一致、无漂移；`git diff --numstat` 各文件改动行数与预期相符，无格式噪声。
- `analyze.md` 两段新说明落在既有「merge_overrides 白名单」段落之后。

**踩过的坑**

- Markdown 保存钩子可能把整篇文档重排（标点、换行、空格全变），见失败模式表第 6 条；改文档前先确认编辑工具不会触发表格/标点规范化。

## 阶段 8 · 重装自检：打包 → 空目录模拟新装 → 冒烟 → 覆盖副本 → 哈希核对

**目的**

以新用户视角验证打包产物自包含：解压后脚本能跑、资产齐、真实数据能端到端出页；再用产物覆盖本地安装副本并逐文件核对。

**步骤与命令**

1. 打包（`--out` 是 zip **文件**路径，不是目录）：

```bash
python scripts/pack_skill.py --out _pack/novel-atlas.zip
```

2. 解压到空临时目录，模拟新用户安装；读解压包 `SKILL.md` 确认版本号。
3. 安装自检 + 脚本冒烟：

```bash
python "<解压目录>/novel-atlas/scripts/atlas_map.py" --project-root "<解压目录>/novel-atlas" info
```

入口脚本逐个 `--help`（merge、lint_batch、validate、build、place_levels、mentions、compare、seek、export、project、realms、anomalies、chunk、audit），确认退出码 0、参数齐全。
4. 端到端构建冒烟：把真实 `data.json` 放进临时书目录，跑 `build.py --book "<临时书目录>"`（默认单文件），再跑 `validate.py --book "<临时书目录>"`。
5. 用解压包覆盖安装副本（`robocopy /E`），对关键文件（`SKILL.md`、`scripts/na_names.py`、`scripts/na_merge_entities.py`、`references/analyze.md`）逐个比对哈希。
6. 仓库根再跑全量单测与 `sync_skills.py --check`；删除临时解压目录与打包临时目录。

**验收判据**

- `--help` 全部退出码 0；`atlas_map info` 能列出内置 web 资产；e2e 出单文件；src/dst 关键文件哈希一致；`--check` 无漂移；临时目录清理后工作区干净。

**踩过的坑**

- `pack_skill.py --out` 传目录名会生成同名**文件**（zip 内容、无扩展名），与后续建目录冲突，见失败模式表第 5 条。
- 安装副本路径随宿主不同，自检时不要写死旧的安装目录。

## 阶段 9 · 提交：按主题单次提交，不推送

**目的**

把本次修复（代码 + 测试 + 文档 + 版本）按单一主题提交到本地，保持提交信息能说清根因、改动与验证。

**命令**

```bash
git status --short
```

```bash
git diff --numstat
```

核对范围后暂存并提交（提交信息写入临时消息文件，`git commit -F` 读取）：

```bash
git commit -F <消息文件>
```

**验收判据**

- 单一主题提交：消息概述过度归并根因、拦截与白名单行为、泛称过滤、冲突日志、测试与文档改动、版本号变化。
- 提交前 `diff --numstat` 无格式噪声；提交后工作区干净。

**约束（AGENTS.md）**

- 禁止未经用户明确同意执行 `git push`（含 `--force` / `--force-with-lease` / `--tags` 等任意变体）；本次只提交到本地，不推送。

## 失败模式表

| # | 现象（原始报错/输出） | 根因 | 正确做法 |
| --- | --- | --- | --- |
| 1 | `merge.py --book "output/<书名>/data.json"` 报错：`--book 要传书目录，不是文件` | `--book` 要的是书目录，不是 `data.json`；传成文件时脚本直接拒绝并给出父目录 | 传目录：`python "<SKILL_DIR>/scripts/merge.py" --book "output/<书名>" --genre ...` |
| 2 | 1.3.x 上 `build.py` 默认出「素材外链 assets/」版，与文档说的「单文件」不符 | 旧版 `--assets` 默认 `auto`，无 `map_layout` 时走 `link`；1.4.0 起默认 `--delivery single`，单文件才是默认 | 什么都不带即单文件；要外链才显式 `--delivery assets`（或 `link`） |
| 3 | `build.py --out out\index.html`：`out.mkdir(parents=True, exist_ok=True)` 抛 `FileExistsError [WinError 183]` | `--out` 接收的是**目录**路径；把它传成已存在的同名文件后，`mkdir` 遇到同名文件即使 `exist_ok=True` 也报错（存在的是文件而非目录） | `--out` 传目录：`--out output/<书名>/site`；先移走旧目录再重建 |
| 4 | `project.py` 漏 `--cutoff`：`the following arguments are required: --cutoff` 直接退出 | `project.py` 的用途就是产出「只看前 N 章」的副本，章号必填 | 补 `--cutoff N`；产物默认写 `<book>/project-N/`，再对该副本跑 `build.py` |
| 5 | `pack_skill.py --out dist` 生成的是名为 `dist` 的**文件**（zip 内容、无扩展名，文件头 `PK`）；紧接着 `New-Item -ItemType Directory dist` 与之同名冲突 | `--out` 是 zip 文件路径；目录名被当成输出文件名写盘 | 先 `Rename-Item` 把该文件改成带 `.zip` 的名字，再建目录；或 `--out` 直接给带扩展名的路径（如 `_pack/novel-atlas.zip`） |
| 6 | 用 Edit 改 `references/analyze.md` 后，保存钩子把整篇 Markdown 重排（「·」→「・」、引用块被拆行、`/` 两侧空格变化）；`git diff --numstat` 从预期个位数变成 217 / 95 | 编辑器/保存钩子触发了标点与换行规范化，整文件被改写 | `git checkout -- <文件>` 还原；改用 python 按唯一锚点字符串字节级插入，写回时 `newline="\n"` 保持原行尾；再用 `git diff --numstat` 核对改动只剩新增行 |
| 7 | 4 个同名拆分 `_2` 实体（李氏 / 刘氏 / 王氏 / 严氏）在批次补丁里找不到对应 id，简介写不进去 | `_2` 后缀是 merge 终局 id 唯一化时才追加的；批次阶段只有主条 id | 不在批次层处理；merge 之后在 `data.json` 上按 `id[:-2]` 从同名主条继承 `desc` / `desc_safe` |
| 8 | `sync_skills.py` 同步后无法证明副本没漂移 | 同步写入不等于一致性验证；没有 `--check` 结果，副本可能仍有手工改动残留 | 同步后必须再跑 `python scripts/sync_skills.py --check`，退出码 0、报「与源码一致」才算数 |
| 9 | 三处实体数对不上：脚本直调 `merge_entities` 得一个数、`merge.py` 实跑得一个数、截断投影又是一个数 | 口径不同：探针只跑实体归并；`merge.py` 全管线还含器物/概念重复清理等步骤；`project.py` 按 cutoff 只保留首现章 ≤ cutoff 的实体，未来首现实体被排除 | 对账前先确认口径：实体归并输出看 `merge_log.summary.output_entities`；落盘数看 `data.json`；投影数看项目副本里的 `_reader` 元信息，不要把三者当成同一指标 |
| 10 | `place_levels.py --check .` 报错：`the following arguments are required: --book` | 1.4.0 起所有脚本统一用 `--book` 指书目录，位置参数与 `--data` 都已移除；1.5.0 起 `--check` / `--write` / `--apply` 又改成子命令 | `python "<SKILL_DIR>/scripts/place_levels.py" --book "output/<书名>" check`；`anomalies.py --book "output/<书名>"` |
| 11 | `build.py --book ... --dir site`：`unrecognized arguments: --dir` | 产物目录只有一个开关 `--out`，没有 `--dir` | `--out` 可省略（默认书目录）；要改位置才传 `--out` |
| 12 | 全量单测首次跑报 vendor / 副本一致性断言失败（源码与副本文件数或内容不一致） | 改了仓库 `scripts/` 源码，分发副本尚未同步 | 先 `python scripts/sync_skills.py` 再跑全量测试；测试通过后补 `--check` 复核 |
| 13 | 校验输出重定向到 `spec/validate-1.txt` 时报「找不到路径」 | 当前 CWD 在仓库根，`spec/` 目录在书目录下，相对路径解析不到 | 输出文件用书名目录下的完整/相对路径（`output/<书名>/spec/validate-1.txt`），或先 `cd` 进书目录 |

## 附录 · 某次实测快照（示例值，随书与随版本变化，不作契约）

> 以下数字来自《凡人修仙传》前 800 章在 1.3.2 上的一次实跑，仅用于说明各口径长什么样；换书、换批次或换版本后都会变，不能当成验收阈值。

- 实体口径：探针直调 `merge_entities` 847；`merge.py` 落盘 `data.json` 831；截断投影 829（按 cutoff 排除未来首现实体）。
- 关系 986；地点 211（投影可见）；伏笔 393；疑点 257；别名跨实体冲突 20 处。
- 章节覆盖：800 / 2443（部分覆盖，页面会标明范围）。
- `validate.py`：通过 · 警告 171（字段 3、跌境 2、剧透 9、长度 157）。
- 单文件 `index.html`：1.3.x 的外链版 1593.2 KB，显式内联后为单文件；1.4.0 起默认就是单文件。安装包打包产物约 2 MB 量级、文件数 90 余。
- 数据收尾：19 条实体按原文补写简介并回填批次；4 个 `_2` 实体从同名主条继承简介。
- 提交 `59f5787`：12 个文件，新增 329 行、删除 11 行；版本 1.3.1 → 1.3.2；未推送。

## 下次照着做的 checklist

- [ ] 诊断：`validate.py` + `anomalies.py` + 基线对照清单，确认过度归并规模并与缺简介等其他问题分开
- [ ] 定位：确认改仓库 `scripts/` 源码；阅读 `_bootstrap.py` 映射关系；`sync_skills.py --check` 记录初始漂移状态
- [ ] 代码：`na_names.py` 泛称集合/正则/判定/冲突检测落地；`na_merge_entities.py` 拦截分支、别名桶判别、冲突日志字段落地
- [ ] 测试：定向用例通过后跑全量 `discover -s tests -q`；既有名用例语义不变；先同步副本再测
- [ ] 探针：临时脚本内存直调 `merge_entities` 抽查主角别名；确认无独立人物正名残留，可疑项都进冲突清单
- [ ] 重跑：merge（首次带 genre/platform/status，此后由 meta.json 记住）→ mentions apply → validate → place_levels check → anomalies → build（默认单文件，疑点视图加 `--with-anomalies`）→ `eval/score.py` 落盘评分记录
- [ ] 收尾：缺简介实体打包上下文 → 子 agent 按原文写 → 回填批次 → 重跑 merge；`_2` 组 merge 后从主条继承
- [ ] 版本：SKILL.md / plugin.json / marketplace.json 三处版本号 + CHANGELOG（Added/Changed/Docs/Data）+ analyze.md；sync 后 --check 无漂移
- [ ] 重装：打包到带 `.zip` 路径 → 空目录解压 → atlas_map info + 全部 CLI 逐个 --help 冒烟（数量以 `scripts/` 下入口为准） → 真实数据 e2e → robocopy 覆盖副本 → 哈希逐个核对 → 全量测试 + --check → 清理临时目录
- [ ] 提交：`git status` / `diff --numstat` 核对无噪声；单主题提交；**不 push**
