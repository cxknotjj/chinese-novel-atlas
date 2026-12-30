# 属性键预置种子清单，拆分布局开关并取消内容暗键

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-30：「我想把一些常见的属性写入到 attr.rule.txt 中，如果后续有自定义 attr，可以接着如今的机制写入 attr.rule」；讨论后选定方案 B、种子清单由本方案给出、并确认拆走 `GENERIC_ATTR_KEYS` 中的布局开关与内容暗键 |

## 1. 原始诉求

> 我想把一些常见的属性写入到 attr.rule.txt 中，如果后续有自定义 attr，可以接着如今的机制写入 attr.rule,你怎么看我这个想法，先讨论方案
>
> 选B吧。种子清单按你的来。另外GENERIC_ATTR_KEYS这些是attr吗？你确定需要他们吗？他们是每个实体都会有的键吗？
>
> 可以，按照这个写方案吧

背景：4.52.0 起 `<书>/attrs.rules.txt` 是封闭词表（`[canon]` + `[transient]`，未声明键 `attrs_key_undeclared` 报 error），analyze 第 2.6 步要求抽取前整本起草一次。当前新书每本都要从零想一遍常见属性键，容易遗漏或各书写法不一；同时代码里还留着一份 10 键的 `GENERIC_ATTR_KEYS` 始终允许却不出现在目录里的「暗键」，其中两键甚至是地图布局开关而非小说属性。

用户确认的方向：提供一份**常见属性种子**，第 2.6 步复制为书级 `attrs.rules.txt` 并按书裁剪/增补；后续自定义 attr 仍沿用现有「父 agent / 人显式登记，子 agent 不得自行加键」的机制。并拆除 `GENERIC_ATTR_KEYS` 的两类历史包袱：布局开关单列、内容键全部并入种子（取消内容暗键）。

## 2. 目标与边界

**目标**

- 新增一份符合 `# attrs-rules/1` 格式的种子清单 `skills/novel-atlas/references/attrs.rules.seed.txt`（20 个键），第 2.6 步复制 → 裁剪 → 增补为 `<书>/attrs.rules.txt`；后续自定义 attr 按现有准入机制追加。
- `GENERIC_ATTR_KEYS` 移除：内容属性不再有「始终允许但不列在词表里」的暗键，`attrs.rules.txt` 成为内容属性的唯一真相，`catalog.py` 的「属性键约定」列出的即是全部可用内容键。
- `mainStamp` / `extent` 从内容白名单拆出为 `LAYOUT_ATTR_KEYS`：始终允许且不受内容词表剔除，确保 `clean_attrs` 与 lint 不会抹掉地图布局开关；不再混入属性键清单。
- 文档、生成块、`bug.md` 无新增、版本 4.54.0 与 skill 同步。

**非目标**

- 不改 `attrs.rules.txt` 的文本格式、两节语义、解析错误码与 `suggest_candidates()`。
- 不改 `briefs-NN.json`、图鉴 `collections.json` 的字段声明格式与并簇逻辑。
- 不替用户批量迁移本机或外部存量书的规则文件（只对本地样例书凡人修仙传做 3 处 `所属势力` 归一）。
- 不把种子做成代码常量或 CLI 参数；不改 `sync_skills.py` 的分发规则。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 已有部分「通用属性」内置，但混了布局开关 | `collections.py:38-41` `GENERIC_ATTR_KEYS` 10 键；`template/00-foundation.js:60-62` 注释「布局开关：不是剧透文本，替换 attrs 时要保留。目前只有这两个键被地图模型当开关读」；`map/audit.py:155-161`、`map/derived.py:577` | `mainStamp` / `extent` 不是内容属性，必须始终允许，但不该进内容白名单 |
| 内容通用键无一是「每个实体都有」 | `merge/record.py:162`、`validate/realms.py:40`（`修为`）；`validate/schema.py:86`、`places/derive.py:11,40`、`merge/places.py:139`（`所属`/`所属势力`/`驻地`）；`anomaly_rules.py:289`（`状态`/`结局`/`生死`）；`身份` 无 attrs 读取方，仅 `merge/concepts.py:10` 的 `GENERIC_CONCEPT_ALIASES` 用到同名词 | 读取方都是 `.get()` 缺省跳过，无「必须全局常驻」的必要；可按书在词表中声明 |
| 暗键只在有规则文件的书上生效 | `attrs_rules.py:117` `declared_keys` 并入 `GENERIC_ATTR_KEYS`；`attrs_rules.py:124-125` 无规则时 `clean_attrs` 直接返回；lint 同样只在 `attr_declared is not None` 时查 `attrs_key_undeclared`（`lint.py:179-186`） | 蛊真人 / 遮天无 `attrs.rules.txt`，`GENERIC_ATTR_KEYS` 对它们完全不生效；凡人 245 批实测 10 键出现 8 个，仅 `所属势力` 3 处未声明 |
| 目录不列通用键，存在「能写却看不到」 | `catalog.py:193-205` 只列 `rules["canon"]` / `rules["transient"]`；`docs/功能文档.md:151` 描述封闭词表未提通用键；`schema.md:726` 仍写着「通用键（`GENERIC_ATTR_KEYS`…）始终允许，可不列进词表」 | 取消内容暗键后目录即全部可用键，文档生成块与手写句需同步 |
| 图鉴校验也借用了该常量 | `lint.py:241`、`validate/collections.py:74` 把 `set(GENERIC_ATTR_KEYS)` 作为图鉴条目 attrs 允许键起点，随后加入图鉴字段 `key` / `aliases`（`lint.py:264-266`） | 这两处要改为不含内容键的起点，否则取消常量后导入报错；语义收窄为「图鉴条目只允许声明字段」 |
| 种子是流程资源而非生成产物 | `sync_skills.py:80-91`：`references/` 下文件一律视为 skill 自有，不参与同步也不被 prune | 种子放 `skills/novel-atlas/references/` 可随 skill 分发，零同步脚本改动 |

事实与推断：编码阶段核对 `output/凡人修仙传/out/batch-148.json` 的 3 条记录（木精洞 / 血焰宫 / 翠吟院），均为 `places[].attrs.所属势力`，且 `places/derive.py::OWNER_KEYS` 首个键就是 `所属势力`、`merge/places.py` 与 lint 文案均把势力归属约定为 `attrs.所属势力`；因此不属于应归一为 `所属` 的场景，改为在书级 `attrs.rules.txt` 的 `[canon]` 显式声明 `所属势力`。

## 4. 方案

### 4.1 种子清单（单一真相：`skills/novel-atlas/references/attrs.rules.seed.txt`）

文本遵循 `# attrs-rules/1` 格式，可被 `parse_rules_text()` 直接解析；20 键按两节组织：

```
# attrs-rules/1
[canon]
身份
所属
阵营
地位
职位
家族
种族
修为
功法
神通
法宝
体质
血脉
性格
实力
品级
持有者
师承
[transient]
状态
处境
```

选键纪律：跨题材常见、语义互斥、不与 `LAYOUT_ATTR_KEYS` 重叠；`所属势力` / `品阶` / `结局` / `生死` 等近义或回收期键不预置，确实需要时由书级规则显式登记。第 2.6 步动作固化为「复制种子 → 删掉本书不适用的键（如修真专属键）→ 增补本书专有键 → 落盘 `<书>/attrs.rules.txt`」。

### 4.2 代码契约

- `scripts/novel_atlas/collections.py`：删除 `GENERIC_ATTR_KEYS`；新增 `LAYOUT_ATTR_KEYS = frozenset({"mainStamp", "extent"})`，注释标明「地图布局开关，非内容属性，始终允许且不受内容词表剔除」。
- `scripts/novel_atlas/attrs_rules.py`：
  - 导入 `LAYOUT_ATTR_KEYS` 替代 `GENERIC_ATTR_KEYS`。
  - `declared_keys(rules)`：无规则返回 `set()`；有规则返回 `set(canon) | set(transient) | set(LAYOUT_ATTR_KEYS)`（布局开关不报 `attrs_key_undeclared`）。
  - `clean_attrs(attrs, rules, *, layout_keys=LAYOUT_ATTR_KEYS)`：允许集改为 `canon | transient | layout_keys`，再减 `removed_keys(rules)`；无规则仍返回浅拷贝。
- `scripts/novel_atlas/lint.py`：`allowed_keys` 起点去掉 `GENERIC_ATTR_KEYS` 导入，图鉴条目改为空起点 `set()`（仅图鉴声明字段与 aliases 允许，非图鉴字段报既有 `collection_attrs_undeclared` warning）；`attrs_key_undeclared` 错误码与文案不变。
- `scripts/novel_atlas/validate/collections.py`：同上，去掉 `GENERIC_ATTR_KEYS` 导入，图鉴条目 `allowed_keys = set()`。
- `scripts/catalog.py`：`_attrs_rules_lines()` 不变，目录列出的规范键 + 临时键即为全部可用内容属性键；不改 `batch_template.md`（其第 9 条已指向目录「属性键约定」，且受 14250 字节体积门禁约束）。

### 4.3 文档与生成块

- `skills/novel-atlas/references/analyze.md` 第 2.6 步：示例与规则改为「复制 `<SKILL_DIR>/references/attrs.rules.seed.txt` → 裁剪 → 增补」；删除「通用键始终允许，可不列」句；写清 `mainStamp` / `extent` 为地图布局开关，不属于内容属性词表。
- `skills/novel-atlas/references/schema.md`：更新「首行 / 词表不含别名」小节，删去 `GENERIC_ATTR_KEYS` 始终允许的手写句；`sync_docs.py --write` 同步 4 份文档生成块。
- `docs/功能文档.md` 属性段落：补一句种子清单来源与布局开关单列。`CHANGELOG.md` 增 4.54.0 一节；`VERSION` 升 4.54.0；`sync_version.py --write`、`sync_skills.py` 同步。

### 4.4 样例书与测试

- 凡人修仙传：3 处未声明的 `所属势力` 按 §3 的核对结论归一或补声明；重跑 `lint_batch.py --all`、`merge.py`、`validate.py`、`catalog.py` 确认 0 error 且 `mainStamp`/`extent` 不受影响。
- `tests/test_attrs_rules.py`：新增/迁移断言——`GENERIC_ATTR_KEYS` 不再存在、`LAYOUT_ATTR_KEYS` 始终允许且 `clean_attrs` 保留、种子文件可被 `parse_rules_text()` 解析且与 `LAYOUT_ATTR_KEYS` 不交、种子内无重复键、图鉴条目非声明字段仍只报 warning。
- 旧测试若引用 `GENERIC_ATTR_KEYS` 一并迁移；其余不批量重写。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 常见属性落点 | 种子模板复制为书级 `attrs.rules.txt`（方案 B） | 书级文件保持唯一真相；`catalog` 直接列；每本书可裁剪，封闭词表不被全局清单稀释 | A 扩全局常量（白名单越来越厚）；C 两层合并（两套来源、近义跨层难查） |
| 种子位置 | `skills/novel-atlas/references/attrs.rules.seed.txt` | 与第 2.6 步说明同处，随 skill 分发；`references/` 属 skill 自有，不改 `sync_skills.py` | `scripts/*.txt`（同步脚本只分发 .py 与 .md）；代码常量（回到 A） |
| `GENERIC_ATTR_KEYS` | 删除；布局开关单列 `LAYOUT_ATTR_KEYS`，8 个内容键并入种子 | 用户质疑成立：无一为每个实体必有；消除「允许写但目录不列」暗键 | 保留 10 键常量（继续混淆布局与内容、稀释词表） |
| 图鉴条目允许键 | 去掉通用键起点，仅图鉴声明字段 + aliases | 与取消内容暗键一致；保持 warning 级别不变 | 在图鉴里继续放行 8 个内容键（与书级词表冲突） |
| 存量书 | 不动已有规则文件，仅修凡人 3 处 `所属势力` | 避免静默改变存量书行为；新书才用种子 | 给三本老书全量套种子（会重开近义词口子） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/{collections,attrs_rules,lint}.py`、`scripts/novel_atlas/validate/collections.py`、`skills/novel-atlas/references/{attrs.rules.seed.txt,analyze.md,schema.md}`、`docs/功能文档.md`、`tests/test_attrs_rules.py`（及周边引用测试）、`VERSION`、`CHANGELOG.md`、4 份文档生成块；本地样例 `output/凡人修仙传/attrs.rules.txt` 与 3 条批次记录。
- 保持不变：`attrs.rules.txt` 文本格式与解析规则、`attrs_key_undeclared` 错误码、`suggest_candidates()`、图鉴并簇逻辑、布局开关 `mainStamp`/`extent` 的渲染行为、无规则书的旧行为。
- 主要风险：
  - **契约破坏**：外部已有规则文件的书若批次里写了原 `GENERIC_ATTR_KEYS` 内容键而未声明，升级后 lint 报 `attrs_key_undeclared` error → 缓解：`CHANGELOG.md` 明确迁移动作（把原通用键显式补进书级规则或归一），本地样例凡人已处理；这是有意的收紧而非兼容降级。
  - **种子被照抄不裁剪**：修真专属键进入都市书词表，词表膨胀、近义回潮 → 缓解：第 2.6 步把「复制 → 裁剪 → 增补」写成硬性动作。
  - **图鉴 warning 增多**：去掉通用键起点后，图鉴条目写非图鉴字段的 warning 可能增加 → 缓解：样例书全量 lint 对比前后 warning 差值，确认都是应提示的字段拼写问题。
- 回滚：单次提交回滚；样例书 3 处改动可从 `.tmp/backup_fr2` 或新备份恢复，无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_attrs_rules tests.test_collections -q` 及相关测试 | 种子可解析、20 键无重复、与 `LAYOUT_ATTR_KEYS` 不交；`clean_attrs` 保留布局开关并剔除未声明键；lint 对布局开关不报 error、对未声明内容键报 error；图鉴条目字段校验仍为 warning | 通过：40 tests OK；`SeedRulesTest` 断言 `GENERIC_ATTR_KEYS` 已移除、种子 20 键无重复且与 `LAYOUT_ATTR_KEYS` 不交；`test_layout_keys_allowed_but_content_keys_require_declaration` / `test_undeclared_generic_content_key_is_error` / 图鉴 warning 断言全过 |
| 全量 | `python -m unittest discover -s tests -q` | 全绿 | 通过：Ran 1194 tests in 100.872s，OK（skipped=1） |
| 样例书 | `output/凡人修仙传` 跑 `lint_batch.py --all`、`merge.py`、`validate.py`、`catalog.py`；对照修改前后 warning 数与 `attrs.rules.txt` | 0 error；`catalog` 列出全部可用内容键；布局开关与图鉴 warning 无异常增长 | 通过：`attrs.rules.txt` 补声明 `所属势力`；`lint_batch.py --all` 修改前后同为错误 0 · 警告 337；`merge.py` 成功，合并后木精洞 / 血焰宫 / 翠吟院均保留 `attrs.所属势力`；`validate.py` 通过（警告 49，均为既有的字段 / 跌境提示）；`catalog.py`「属性键约定」列出 47 个规范键（含 `所属势力`）与 11 个临时键，未列 `mainStamp` / `extent` |
| 门禁与重装 | `release_check.py`、`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check`、以新用户视角重装 skill 后复跑 `lint_batch.py --batch batch-01` | 版本 4.54.0 一致、指纹一致、种子随 skill 可用 | 通过：`release_check.py` OK（4.54.0）；`sync_version.py --check` OK；`sync_skills.py --check` OK（指纹 `e4c5d827e566`）；`sync_docs.py --check` OK（4 份文档）；打包解包 skill 后含 `references/attrs.rules.seed.txt`，用解包脚本跑 `lint_batch.py --book output/凡人修仙传 --batch batch-01` 退出码 0 · 错误 0 · 警告 2 |

## 7. 决策记录

- 2026-12-30：用户选定方案 B（常见属性种子复制到书级 `attrs.rules.txt`，后续自定义 attr 沿用现有机制），种子清单由本方案给出。
- 2026-12-30：用户质疑 `GENERIC_ATTR_KEYS` 是否为 attr、是否必要、是否每个实体必有；逐键查证后确认：两键是地图布局开关，八键内容属性无一为每个实体必有且代码均可缺省跳过 → 决定拆 `LAYOUT_ATTR_KEYS`、删除内容暗键、20 键种子。
- 2026-12-30：书面自审（未经额外确认）：种子放 `skills/novel-atlas/references/`（skill 自有文件，零同步脚本改动）；种子 20 键、`结局`/`生死`/`所属势力`/`品阶` 不预置；图鉴条目允许键起点改为空集；存量书不动规则文件，仅凡人 3 处 `所属势力` 按原文核对后归一或补声明。
