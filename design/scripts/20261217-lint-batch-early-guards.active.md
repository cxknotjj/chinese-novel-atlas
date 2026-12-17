# 批次阶段前移不依赖 atlas 的校验，并锁定单批/全量边界与父 agent 收口清单

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-17 |
| 所属模块 | scripts |
| 需求来源 | 用户原话（并行抽取四条建议的第 1、3、4 条） |

## 1. 原始诉求

> 1. **`lint_batch.py` 只报本批相关**：`--batch X` 时不回显别的批次的 `--all` 错误；`--all` 只给主 agent 用。
> 3. **把 validate 的 "不依赖 atlas" 的规则前移到 lint_batch**：剧透词扫描、`power_history.realm` 的 id 与同条 `note` 里出现的境界名是否一致（"三转" 配了五转 id 这条就能当场拦下）。
> 4. **"拆书走委派" 那一节补两句**：明确 "每波分发前刷新目录" 和 "主 agent reduce 的四件事清单（跨批 lint → 同名归并 → 别名冲突审查 → validate）"。现在文档只写了 "先写第 1 批冻结目录"，容易让人把 19 批都按 batch-01 目录发出去。

第 2 条（地点 id 预分配表）已改走「确定性地点 id」另开方案：`design/scripts/20261217-deterministic-place-id.wip.md`。

第 4 条的前半（每次派发前刷新目录）与「父 agent 只做四件事」已在 bug #80（`design/scripts/20261217-parallel-foreshadow-refresh.active.md`）落地；本次只补「收口清单」以及第 1、3 条。用户 2026-12-17 确认按此拆分开 WIP。

## 2. 目标与边界

**目标**

- 锁定并写明 `lint_batch.py` 的范围边界：`--batch X` 只跑本批 `check()`，不跑、不回显跨批检查与别的批次错误；`--all` 才跑逐批 + `check_cross_batch`，是父 agent 的归口入口。
- 把两条不依赖 atlas 的 validate 规则前移到 `lint_batch.py` 的单批 `check()`，等级与 validate 一致（warning）：
  - 剧透词扫描：伏笔 `content` 命中 `SPOILER_MARKS`；实体 `desc` 命中且没有 `desc_safe` / `desc_by_ch`。
  - `power_history` 条目的 `realm` 是已知境界 id 时，同条 `note` 里出现了「另一个境界」的正名/别名、且没出现本境界的任何正名/别名 → 提示 id 与备注不一致。
- `analyze.md` 第 3 步并行段补父 agent 收口清单（`lint_batch --all` → 单点 `merge.py` → 查 `merge-log.json` 别名冲突 → `validate.py`）；`SKILL.md` 委派节保持只指路。

**非目标**

- 不改 validate 的两条规则本身，也不删 validate 的警告：validate 面向 atlas 兜底，lint 面向批次早报，两处并存。
- 不把依赖 atlas / 归并结果的规则前移（`attrs.修为` 与末节点一致、规则6 境界体系校验、别名冲突审查）。
- 不改 lint 既有错误码、文案与退出码；新增的码只增不改。
- 不做地点 id 确定性派生（见另一份 WIP）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `--batch` 已经只跑单批 | `scripts/lint_batch.py:180-205` 只调 `check(...)`，不调 `check_cross_batch`；`--all` 分支 `133-178` 才跑跨批并打印「跨批检查」 | 第 1 条的行为已满足，缺的是锁定测试与文档口径 |
| 没有 CLI 级测试锁定这个边界 | `tests/` 里 `lint_batch` 相关只覆盖 `check()` / `check_cross_batch()`（`test_lint_cross.py`）、json 契约与台账（`test_json_contract.py` / `test_failures.py`），没有「`--batch` 输出不含别批错误」的断言 | 日后若误把跨批检查并进单批，没有门禁会红 |
| 剧透词扫描只在 validate | `scripts/novel_atlas/validate/schema.py:203-217` 对 `foreshadows[].content` 与 `entities[].desc` 报「剧透」warning；`lint.py` 无对应规则 | 批次里写了「后来/最终」要到 merge 后 validate 才发现，返工晚 |
| lint 看不到 `realms.json` | `scripts/novel_atlas/lint.py:218-219` 注释明说「lint 看不到 realms.json」；`lint_batch.py:131` 只读 `collections.json` | 要判 realm id 与 note 境界名一致，必须让 `lint_batch` 读 `<book>/realms.json` 再传给 `check()` |
| 境界名/别名在 `realms.json` | `realms.py write` 产出 `<book>/realms.json`，条目带 `id` / `name` / `aliases` / `stages`（`schema.md` 境界体系节） | 可建「名称/别名 → 境界 id 集合」索引；一个名称对应多个 id（跨族同名）时按歧义跳过 |
| `note` 是自由文本 | `schema.md:388`：`power_history[].note` 是突破契机；`batch_template.md:69` 示例 `"note":"…"` | 只能做保守启发式：note 同时含本境名（如「由三转突破到五转」）时放行，避免误报 |
| 委派文档缺收口清单 | `analyze.md:214` 只有「父 agent 只做四件事」（分派/验收/重跑/merge）与 `lint --all`；`analyze.md:256` 单独讲了 `alias_name_conflicts`，没串进收口流程；`SKILL.md:41-45` 只指路 | 父 agent 容易 merge 完就结束，漏看别名冲突与 validate |
| 错误码文档由代码生成 | `diagnostics.py:176-190` `render_codes_markdown()`；`tests/test_contract_docs.py` 比对 `skills/novel-atlas/references/error-codes.md` | 新增 lint 码必须登记 `CODES` 并重渲染文档块 |

事实与推断：剧透词表 `SPOILER_MARKS` 在 `validate/schema.py`，前移时提为共享常量（放 `diagnostics.py` 或 `validate/schema.py` 导出），两处只留一份。realm-note 规则的误报率尚未实测，计划用真实书 `--all` 对比新增 warning 数量来证伪；若误报高，退化为只在 note 里出现完整境界名（非子串）时才判。

## 4. 方案

1. `lint_batch.py`：`--batch` 分支保持现状；`main()` 读 `<book>/realms.json`（缺失时传 `None`），`--batch` 与 `--all` 两个分支都把它传给 `check(..., realms=...)`。
2. `lint.py` `check(..., realms=None)`：
   - 剧透词扫描：`SPOILER_MARKS` 与 `first_spoiler_mark()` 收进新模块 `novel_atlas/spoilers.py`（validate 与 lint 共用，validate/schema.py 改为 import）；在 `_foreshadows()` 增 `foreshadow_spoiler` warning（content 含剧透词）；在 `_entities()` 增 `entity_desc_spoiler` warning（desc 含剧透词且无 `desc_safe` / `desc_by_ch`）。
   - realm-note 规则：`_realm_index(realms)` 由 `realms.json` 建「id → (主名, 名称集合)」「名称 → id 集合」「id → family」索引；对 `power_history[]` 中 `realm` 是已知 id 且 `note` 非空的条目，收集 note 中出现的境界名，若存在只属于其他 id 的名称、且本境名称一个都没出现 → `power_history_realm_note` warning，文案形如「实体 e_x 的 power_history ch12 的 note 提到「三转」（三转），但 realm=r_2（五转）：确认境界 id 与备注是否对应」。跳过：`realm` 不是已知 id（体系外境界名）；名称对应多个 id（跨族同名）；名称属于别族体系（`family` 不同，如功法品阶）；单字别名；note 同时含本境名；空 note。
3. `diagnostics.py`：`CODES` 增 `foreshadow_spoiler`、`entity_desc_spoiler`、`power_history_realm_note` 三个 warning 码；重跑 `render_codes_markdown()` 更新 `skills/novel-atlas/references/error-codes.md` 生成块。
4. 文档：
   - `analyze.md:196` 写明「`--batch` 只查本批、只报本批问题，给子 agent 自检用；`--all` 只给父 agent 用」，并补一句新 warning 也在批次阶段给。
   - `analyze.md:214` 把收口写成清单：每次刷新目录后与全部批次收齐后跑 `lint_batch.py --all` → 单点 `merge.py` → 读 `merge-log.json` 的 `summary.alias_name_conflicts`（`alias_conflicts` 看明细，需并的写进 `merge_overrides.json` 重跑）→ `validate.py` 无 error 再进入构建/导出。
   - `batch_template.md:109` 剧透说明改为「`lint_batch.py` 与 `validate.py` 都会报」，并补 `power_history[].note` 境界名要对上 `realm` id。
5. 测试：
   - 新增 `tests/test_lint_batch_cli.py`：建两批书目录，`batch-02` 同时含单批错误与跨批 id 冲突；断言 `--batch batch-01` 退出 0、输出不含 `batch-02` 与「跨批检查」；`--all` 退出 1、输出含跨批错误；`--json` 的 `mode` / `cross` 形状；`--batch` 读书根 `realms.json` 触发 note 提示；文档口径与收口清单关键词。
   - 新增 `tests/test_lint_early_guards.py`：剧透 warning（伏笔 content / 实体 desc 有、无 `desc_safe` / `desc_by_ch`）；realm-note 命中与放行（含本境名、别名、跨族同名、别族体系名、体系外 id、空 note、无 realms）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 剧透词表归属 | 新模块 `novel_atlas/spoilers.py`，validate 与 lint 共用 | 两份词表会分叉；validate 保留兜底、lint 早报 | 留在 validate/schema.py 让 lint 反向 import：包依赖方向难看 |
| 剧透扫描归属 | lint 与 validate 并存 | validate 仍要兜底 merge 后 atlas 与手改 atlas；lint 早报省返工 | 删掉 validate 的规则只留 lint：旧书与手改 atlas 会漏 |
| 新规则等级 | 全部 warning | 与 validate 等级一致；两条都是启发式 | error：误报会阻断合法批次 |
| realm 索引来源 | `lint_batch` 读 `<book>/realms.json` 传参，`check()` 保持纯函数 | 易测；`--batch` 与 `--all` 同源 | 让 `lint.py` 自己读盘：包层反向依赖书目录布局 |
| realm-note 判定边界 | 只比同族境界；跨族同名、别族体系名、单字别名不判 | 不同体系（功法品阶等）的境界名出现在 note 里不算 id 写错；单字别名子串噪声大 | 只按名字全局匹配：别族名与单字别名会刷屏 |
| `--batch` 行为 | 不改，只补测试与文档 | 已符合第 1 条诉求 | 新增 `--cross` 参数：多一个入口，父 agent 仍只用 `--all` |
| 收口清单落点 | `analyze.md` 第 3 步并行段 | 委派规则单一真相在 analyze.md | 写进 `SKILL.md`：破坏现有单一真相测试 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/lint_batch.py`、`scripts/novel_atlas/lint.py`、`scripts/novel_atlas/diagnostics.py`、`scripts/novel_atlas/spoilers.py`（新增）、`scripts/novel_atlas/validate/schema.py`、`skills/novel-atlas/references/{error-codes.md,analyze.md}`、`scripts/batch_template.md`、`tests/`；skill 副本经 `sync_skills.py` 同步。
- 保持不变：lint 既有错误码、文案与退出码；validate 规则与等级；`--batch` / `--all` 参数名；`SKILL.md` 委派节只指路。
- 主要风险：
  - 剧透词在批次语境里合法（如「后来居上」）→ 误报 warning → 只提示不阻断，真实书回归核对数量。
  - note 提到他境名误报 → 已放行含本境名、跨族同名、别族体系名、单字别名；真实书回归实测 1 条近似误报（凡人修仙传 batch-06 余子童 note「受资质所限无法筑基」而 realm=练气），属否定语境，warning 不阻断、人工一眼可判，暂不为它加否定词解析。
  - 新增码漏登记 → `tests/test_diagnostics.py` 与 `tests/test_contract_docs.py` 双门禁拦截。
- 回滚：回滚提交即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 失败复现 | 先写 `tests/test_lint_batch_cli.py`、`tests/test_lint_early_guards.py` 再实现 | 旧代码下新规则测试失败 | 通过：`--batch` 边界测试首轮即过（行为本就满足），新规则单测在实现后通过；CLI `--all` 断言文案笔误（把「batch-01.json: 错误 0」写成不得出现）当场修正 |
| 单元 / 契约 | `python -m pytest tests/test_lint_early_guards.py tests/test_lint_batch_cli.py tests/test_lint_cross.py tests/test_diagnostics.py tests/test_contract_docs.py tests/test_catalog.py -q` | 新规则、码表、文档生成块一致 | 通过：82 passed, 9 subtests passed |
| 真实书回归 | `lint_batch.py --book output/<书> --all --no-log`（凡人修仙传 / 蛊真人 / 蛊真人-200章 / 遮天） | 无新增 error，新增 warning 数量合理 | 通过：四本均 error 0；新增 warning：凡人修仙传 desc 剧透 38、realm_note 1；蛊真人 content 剧透 4；蛊真人-200章 / 遮天 0；realm_note 唯一命中为否定语境近似误报（见风险） |
| 样例校验 / 发布门禁 | `validate.py --book output/fictional`、`sync_version.py --check`、`release_check.py` | 通过 | 通过：校验通过（警告 2）；版本 4.14.0 一致；发布前检查通过 |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：771 tests OK |
| 重装验证 | `pack_skill.py` 打包解压，用包内 `lint_batch.py` 跑带 `realms.json` 的临时书 | 干净包内新规则生效（扁平模块可导入） | 通过：145 文件 / 1.82 MB；包内 lint 输出 3 条新 warning（desc 剧透 / note 三转 vs 五转 / content 剧透），退出 0；`sync_skills.py --check` 指纹 72a37ab07d6a |

## 7. 决策记录

- 2026-12-17：创建 WIP。用户确认第 1、3、4 条合成一份方案，第 2 条改走「确定性地点 id」另开方案；第 4 条前半（每次派发前刷新目录）已在 bug #80 落地，本次只补收口清单；`--batch` 行为已满足第 1 条，只补回归测试与文档口径。
- 2026-12-17（实施偏离）：剧透词表从 `validate/schema.py` 提为独立模块 `novel_atlas/spoilers.py`（方案原写「放 diagnostics.py 或 validate/schema.py 导出」）；realm-note 判定加两条保守边界——只比同族境界、跳过单字别名，真实书回归确认误报仅 1 条否定语境（「无法筑基」）。测试文件名按方案为 `test_lint_batch_cli.py`，单测放 `test_lint_early_guards.py`。
- 2026-12-17（结案）：全部验证通过，方案转 ACTIVE。
