# 把文本工具、JSON/章节读取与地点词表收进包内，并让 merge 门禁不再被 ImportError 静默跳过

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #68、#60（拆分顺序第 0 步，用户「按这个顺序开始执行吧」） |

## 1. 原始诉求

> #68 文本与章节读取工具重复。`cn2int` 在 `realms.py` 与 `chunk.py` 各一份；`load_json` 至少 5 份、`load_chapters` 至少 5 份。建议收敛到 `textnum.py`、`book.read_json/read_chapters`、`places_taxonomy.py`；入口反向依赖问题见第 60 条。
>
> #60 包内 lint 仍反向依赖入口脚本，merge 门禁可被 ImportError 静默跳过。`scripts/novel_atlas/lint.py:17-19` 仍 `from place_levels import ...`、`from validate import ...`……`scripts/novel_atlas/merge/pipeline.py:100-104` 的 `except ImportError` 会把 `_lint_check` 与 `_cross_check` 一起置空……任一失败都会静默关掉合并前门禁。
>
> 用户确认的执行顺序：68+60 → 67 → 66 → 69 → 70 → 71 → 74 → 72 → 76 → 73 → 75。

这两条必须一起做：#68 想把地点层级规则搬进包内（`places_taxonomy.py`），#60 的下限正是「包不再 import 入口脚本」。只做 #68 的搬移而不动 `lint.py` 的导入，门禁可被静默跳过的窗口还在；只做 #60 而不搬移，`lint.py` 就没有可导入的包内来源。本步是后续 66（诊断层）、67（引用解析）、69–76（拆分各入口）的前置：拆分后的模块要落在同一个公共层上，否则拆出来只是把重复复制到更多文件。

## 2. 目标与边界

**目标**

- 文本/数字工具只有一处实现：`novel_atlas/textnum.py`。
- JSON 与章节读取只有一处实现：`novel_atlas/book.py` 的 `read_json` / `read_chapters` / `chapter_files`。
- 地点层级与分支规则只有一处实现：`novel_atlas/places_taxonomy.py`；受控词表（实体类型、关系类型、概念种类、钩子、情绪、地理分支）只有一处实现：`novel_atlas/enums.py`。
- `novel_atlas/*` 内不再 import 任何入口脚本；`merge/pipeline.py` 的门禁改为顶层 import，导入失败即启动失败，不再静默关闭。
- 除 JSON 读取的报错文案外，所有脚本的输入输出、退出码与产物保持逐字节不变。

**非目标**

- 不拆 `validate.py`（#69）、`atlas_map.py`（#70）、`merge_entities`（#71）、`realms.py`（#72）、`audit.py`（#73）、`place_levels.py`（#74）、`build.py`（#75）、`chunk.py`（#76）——各自独立方案。
- 不引入统一诊断层（#66）与 `refs.EntityIndex`（#67）。
- 不改批次、`atlas/`、`meta.json` 的字段与语义；不改任何错误码。
- 不手改 `skills/novel-atlas/scripts/*`（生成产物，由 `sync_skills.py` 重建）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `cn2int` 两份，能力不同 | `realms.py:134` 只认 1–9999 与廿/卅，无「万」；`chunk.py:170` 支持万/大写数字/中阿混写（「十2章」），但对「廿1」是另一套进位 | 两份不是重复代码，是一份超集 + 一份子集；直接删任一份都会改行为 |
| 文本清洗四件套只服务 realms | `realms.py:161-233` 的 `int2cn` / `iter_sentences` / `coord` / `split_items` / `clean_candidate` 依赖同文件的 `CN_NUM`、`SENT_FIND`、`PUNCT`、`LEAD_NOISE`、`TAIL_NOISE`、`LIST_VERB_RE`、`META` | 搬移必须连常量一起搬，否则等于换个地方依赖入口 |
| `load_json` 六份 | `realms.py:1063`（缺文件返回 default）、`build.py:131`、`lint_batch.py:49`、`atlas_map.py:65`（自带两条中文报错）、`catalog.py:59`（缺文件返回 default）、`audit.py:46`/`:54`（疑点文件与 verdict 各一条） | 五种语义只差「缺文件怎么办」和「报错文案」，可用一个 `read_json(path, default=…)` 覆盖 |
| `load_chapters` 四份，形状各不相同 | `realms.py:236` → `[(ch, text)]`；`seek.py:26` → `[(ch, Path)]`；`mentions.py:48` → `(corpus, spans)`；`accuracy.py:63` → `{ch: [段]}`；`validate.py:968` 借道 `mentions` | 只有「按章号排序的 (ch, 文件)」是公共事实；拼 corpus、切段落是各脚本自己的口径，只上下两层分开收 |
| lint 反向 import 入口 | `lint.py:17` `from place_levels import type_level as place_type_level`；`lint.py:18-19` `from validate import (CONCEPT_KINDS, EMOTIONS, GEO_BRANCHES, HOOK_TYPES, RELATION_TYPES)` | `lint.py` 的模块级会连带执行 `validate.py` 的 `sys.path.insert` 与 `_bootstrap`，包与入口的依赖方向被倒挂 |
| 门禁可被静默关掉 | `merge/pipeline.py:100-104` `try: from ..lint import …  except ImportError: _lint_check = _cross_check = None`，`if _cross_check:` / `if _lint_check:` 都按 None 放行，无日志 | 一次导入失败 = 合并前所有批内与跨批检查全部失效，且用户看不到任何提示 |
| 同组常量另有重复 | `lint.py:21` 与 `validate.py:31` 各自定义 `ENTITY_TYPES`，内容完全相同 | 收进 `enums.py` 才能让 lint 不再需要 validate |

事实与推断：`realms.py:419/493/512` 与 `:387-389` 用 `cn2int(...) is None` 区分「解析失败」与「有值」。两份实现只有一处真正不同的语义：没有单位的一串数位，realms 版按**累加**（「七八层」= 15），chunk 版按**最后一位生效**（= 8）。网文里这种连写基本都是范围，两个值都不对，但境界扫描的连续序列判定建立在这个值上——换口径会让同一本书扫出另一套结果（本轮实测多出 7 个候选），所以统一实现采用累加口径，0 仍与解析失败同义。

## 4. 方案

四个纯搬移模块 + 一处导入方向修正，全部不改算法：

1. **`novel_atlas/textnum.py`**：`cn2int`（两份的并集：阿拉伯数字混写、大小写汉字、廿卅、万/千/百/十，数位按累加）、`int2cn`、`iter_sentences`、`coord`、`split_items`、`clean_candidate`，连同它们用到的常量（`CN_DIGITS`、`CN_UNITS`、`SENT_FIND`、`PUNCT`、`LEAD_NOISE`、`TAIL_NOISE`、`LIST_VERB_RE`、`META`）。
   `realms.py` 与 `chunk.py` 改为 `from novel_atlas.textnum import …`；`realms.py` 保留 `META` 的名字用于自己的框架正则（从 textnum 导入，不复制字面量）。
2. **`novel_atlas/book.py`**：
   - `chapter_files(dir)` → 按章号排序的 `[(ch, Path)]`（`dir` 可以是书目录或 `chapters/`）；
   - `read_chapters(dir, up_to=None)` → `[(ch, text)]`，沿用 `errors="replace"`；
   - `read_json(path, default=_MISSING)` → 缺文件时返回 `default`，未给 `default` 则 `SystemExit("找不到文件：…")`，解析失败 `SystemExit("… 不是合法 JSON：…")`。
   替换 `realms.py`、`seek.py`、`mentions.py`、`accuracy.py` 各自的 `load_chapters`（保留同名薄函数供测试与既有 import），以及 `build.py`、`lint_batch.py`、`atlas_map.py`、`catalog.py`、`realms.py`、`audit.py`、`book.load_data` 的 JSON 读取。
3. **`novel_atlas/enums.py`**：`ENTITY_TYPES`、`RELATION_TYPES`、`CONCEPT_KINDS`、`HOOK_TYPES`、`EMOTIONS`、`GEO_BRANCHES`。`validate.py` 与 `lint.py` 都从这里取。
4. **`novel_atlas/places_taxonomy.py`**：`LEVEL_HINTS`、`BRANCH_HINTS`、`type_level`、`type_branch`。`place_levels.py` 与 `lint.py` 都从这里取；`place_levels.type_level` 与 `lint.place_type_level` 作为薄别名保留（`tests/test_audit_fixes.py:48-55` 依赖这两个名字）。
5. **`merge/pipeline.py`**：`from ..lint import KnownRefs, check as _lint_check, check_cross_batch as _cross_check` 提到模块顶层，删除 `try/except ImportError` 与两处 `if _cross_check:` / `if _lint_check:` 的空值分支。`lint.py` 已不再依赖入口脚本，这条 import 链不可能再因为入口而断；真断了就是安装坏了，应当启动即报错。

数据流不变：入口只做 argparse 与输出，规则与读取在包内；`skills/` 的扁平副本仍由 `sync_skills.py` 从包生成（新增模块自动映射成 `na_textnum.py` / `na_enums.py` / `na_places_taxonomy.py`）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `cn2int` 的并集语义 | 失败与数值 0 都返回 `None`；数位串按累加（realms 口径），单位取两份并集 | 「七八层」这类范围词的取值决定了境界扫描的取舍，换口径会让同一本书扫出另一套结果（实测差 7 个候选）；0 与 `None` 合并成「不是数量」后，realms 四处 `is None` 判定无需改动 | 采用 chunk 的「最后一位生效」：会让真实书的候选集变化，属于行为改变 |
| 章节读取的公共层 | 只收 `chapter_files` + `read_chapters` 两层，corpus/spans、段落切片留在各自入口 | 四份实现里只有「按章号排序」是共同事实，其余是四种不同口径，硬合并会改行为 | 一个万能 `load_chapters(mode=…)` 参数化入口 |
| 受控词表的位置 | 新建 `enums.py`，`GEO_BRANCHES` 也放这里，`places_taxonomy.py` 只放名称→层级/分支规则 | `GEO_BRANCHES` 是取值枚举，不是推导规则；放一起会让 `places_taxonomy` 变成又一个杂物间 | 全部塞进 `places_taxonomy.py`；或让 `lint` 继续借用 `validate` |
| 门禁导入失败的处置 | 顶层 import，失败即启动失败 | 静默关闭跨批检查是本轮最危险的失败模式；启动失败至少能看见堆栈 | 保留 try 但 `print` 警告：仍然可以整本跳过门禁后成功合并 |
| JSON 报错文案 | 统一为 `找不到文件：<路径>` / `<路径> 不是合法 JSON：<原因>` | `atlas_map` 的两种写法本来就是这个口径，其余脚本的裸 traceback 对写小说的人没有意义 | 保留六份各自文案 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/{textnum,enums,places_taxonomy,book,lint,merge/pipeline}.py`（新增 3 个、改 3 个）；入口 `realms.py`、`chunk.py`、`seek.py`、`mentions.py`、`accuracy.py`、`validate.py`、`place_levels.py`、`build.py`、`lint_batch.py`、`atlas_map.py`、`catalog.py`、`audit.py`；`skills/novel-atlas/scripts/*` 经 `sync_skills.py` 重建。
- 保持不变：批次与 `atlas/` 的数据结构、所有错误码与退出码、`realms.scan.json` 的判定结果、`--json` 外壳、`place_levels.type_level` 与 `lint.place_type_level` 两个公开名字。
- 主要风险：
  - 循环导入（`pipeline → lint → book`）→ 用 `python -c "import novel_atlas.merge.pipeline"` 与全量 pytest 立刻暴露；
  - `cn2int` 并集改动带回新候选 → 用真实书 `realms write` 前后 `realms.scan.json` 对比；
  - 章节读取顺序/编码由四份收成一份 → 用真实书跑 `mentions`、`seek`、`validate` 对照改动前输出。
- 回滚：单个提交回退即可，无数据迁移；已生成的 `skills/` 副本重跑 `sync_skills.py` 即恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 与改动前同数量通过（587 passed / 583 subtests） | 通过：594 passed / 583 subtests（原 587 + 新增 7 条 `tests/test_textnum.py`） |
| 契约（新增） | `tests/test_textnum.py`：`十2`、`廿1`、`一万二千`、`七八`、`零`、非法串 | 12、21、12000、15、None、None；章节按章号序读、缺目录不报错 | 通过：7 passed |
| 真实书回归 | `git worktree add` 检出 HEAD 的旧脚本，与新脚本各在一份《凡人修仙传》副本上跑 `realms write` / `mentions` / `validate` / `lint_batch --all` / `place_levels check` / `atlas_map audit` / `seek` | 除 `meta.book` 路径外逐字节一致 | 通过：`realms.scan.json`、`realms.json`、`mentions.json`、lint、place_levels、map audit 归一化路径后零差异；validate 仅路径行不同 |
| 门禁回归 | 复制包到临时目录并删掉 `lint.py`，`import novel_atlas.merge.pipeline` | 启动即 `ModuleNotFoundError`，不再静默跳过 | 通过：退出码 1，`ModuleNotFoundError: No module named 'novel_atlas.lint'` |
| 分发一致性 | `sync_skills.py --prune` → `--check` → `pack_skill.py` | 新增 `na_textnum.py` / `na_enums.py` / `na_places_taxonomy.py`，`--check` 零漂移 | 通过：指纹 `36a760036c05`，`缺 0 · 旧 0 · 余 0`；包 101 文件 2.00 MB，34 个 `na_*` |
| 重装验证 | 解压 zip，在副本上对同一本真实书跑 `lint_batch --all` / `validate` / `mentions` / `place_levels check` / `realms scan` | 与仓库输出一致，无 ImportError | 通过：五条命令退出码 0，输出与仓库归一化后一致 |

## 7. 决策记录

- 2026-12-13：按用户确认的顺序执行，本步只做 #68 + #60，不顺手拆其他入口。#68 与 #60 合并为一次提交，因为它们互相是对方的前置：`lint.py` 的地点规则必须有包内来源，包内来源又必须替换掉反向 import。
- 2026-12-13：`cn2int` 采用**累加**口径（realms 原语义）并保留 0 与失败同义，`realms` 的四处 `is None` 判定保持原样。第一版按 chunk 的「最后一位生效」实现，真实书 A/B 立刻暴露差异：候选从 117 变 124、`excluded` 从 32 变 39，均源于「七八层」「三四层」这类连写数字的取值变化。结论是范围词的数值只能二选一，选与既有扫描结果一致的那个。
- 2026-12-13：章节读取只收 `chapter_files` / `read_chapters` 两层，`mentions` 的 corpus+spans、`accuracy` 的段落字典、`seek` 的路径列表各自保留；共同事实只有「按章号排序」。
- 2026-12-13：受控词表单独放 `enums.py`（含 `ENTITY_TYPES` 与 `GEO_BRANCHES`），避免 `places_taxonomy.py` 变成新的杂物间，也避免 `lint` 为了拿枚举继续 import `validate`。
- 2026-12-13：JSON 读取错误的统一文案造成两处可见变化——`atlas_map` 的「JSON 解析失败：…」改为「… 不是合法 JSON：…」，其余脚本的裸 `JSONDecodeError` 变成带路径的 `SystemExit`。这是本步唯一对用户可见的改动，写进提交说明。
