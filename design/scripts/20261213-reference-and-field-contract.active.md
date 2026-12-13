# 把「哪个字段允许哪种引用」和「批次有哪些字段」各收成一张表

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-13 |
| 所属模块 | scripts |
| 需求来源 | bug.md #55（L1 引用契约 + L2 字段清单），用户「按这个口径写 L1/L2，伏笔映射先记成方案里的边界」 |

## 1. 原始诉求

> #55：缺少「同名场景 × 字段类型」的范围契约矩阵：`new_entities` 只认本批、`relations`/`battles` 认跨批、别名不可引用。建议参数化一组契约用例，锁住这四条边界；下次再放宽端点时不会误伤别的字段。

上一轮实测（2026-12-13）：`relations.s/t` 与 `battles.a/b` 认本批 + 目录的 id / 派生 id / 正名，不认别名；`new_entities` 在 lint 里只认本批，但 merge 用全局索引静默解析——分叉；`new_foreshadows` 只认本批字面 id，merge 侧没有任何重映射。用户追问「显式 id 在实体/境界里已经变成派生 id，改这条会不会出问题」后确认的口径：

- 存量 id 不重写，`派生` 保持「留空时的确定性兜底」；
- 要统一的是**引用写法**，不是 id 形态；
- 伏笔 id 映射（`foreshadow_id_map`）本轮不做，记为边界。

## 2. 目标与边界

**目标**

- 每个引用字段「认什么」只有一处声明：`novel_atlas/refs.py` 的 `REFERENCES`（字段 → 范围 + 允许写法）。
- `lint.check()` 的三个引用检查（关系端点、battles、new_entities/new_foreshadows）都按这张表判定，不再各自写死范围。
- `merge` 侧与 lint 同口径：`new_entities` 改成按批次局部解析，再经 `id_map` 重映射到最终 id。
- 批次字段清单只声明一次（`novel_atlas/contracts.py`），生成 `schema.md` 的字段表；`batch_template.md` 的 JSON 示例与这张表必须同键。
- 契约测试按「字段 × 范围 × 写法」参数化，别名不可引用被锁住。
- 干净批次（lint 通过）的 `atlas/` 与页面产物逐字节不变。

**非目标**

- 不做 `foreshadow_id_map`：伏笔按内容归并后 id 变化、同 id 指两件事的重映射，留待单独方案；本轮只在 `merge/cleanup.py` 打印被剔除的条数，不让它静默。
- 不重写任何存量 id，不动 `merge_overrides.json` / `spatial.json` / `mentions.json` 的键。
- 不把 330 条语义规则改成表驱动：`contracts.py` 只声明字段清单与引用形式，字段级检查保留现有专用错误码与文案。
- 不做 L3（`load_chapters` 五处收敛，bug #68）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 引用范围写在规则函数里 | `lint.py:182` 用 `known_ref`（本批 + 目录）、`:239` 用 `local_ref`（本批）、`:243` 用 `str(ref) in ids`（本批字面 id）、`:249` 用 `known_ref` | 四个检查各自决定范围与写法，改一处不影响另一处 |
| lint 与 merge 对 `new_entities` 宽严不一 | lint 只认本批（`lint.py:239`）；merge 用合并后的全局索引（`merge/chapters.py:51-56`），能解析跨批 id | 干净书看不出来；`--allow-lint-errors` 合并时，lint 判错的引用会被 merge 悄悄救回，产物与自检结论不一致 |
| merge 的引用重映射没有按字段区分 | `merge/chapters.py:51-56`：battles 与 new_entities 同一个 `index.resolve` | `new_entities` 的「本批首次登场」语义在合并阶段丢失 |
| 伏笔引用剔除无提示 | `merge/cleanup.py:17` | 数据被删掉但不报，违者无法发现 |
| 批次字段散在三处 | `batch_template.md` 的 JSON 示例、`lint.py` 的逐字段检查、`merge/*` 的读写 | 新增字段要改三处；`schema.md` 只有 atlas 契约，没有批次契约 |
| 别名不可引用如今只是「没进集合」 | `refs.py:26` 的 `name_ids` 只收正名；`batch_template.md` 第 3 条口头说明 | 没有测试锁住，放宽端点时容易连带把别名放进来 |

事实与推断：真实书（1000 章 / 100 批）的 `new_entities` 引用共 1561 条，其中 89 条指向合并后改名的 id；这些 id 都能在本批内解析到（批次里该实体的记录存在），所以改成局部解析后仍会正确重映射。待实测确认产物不变。

## 4. 方案

### 4.1 `refs.py`：引用契约表

```python
@dataclass(frozen=True)
class RefSpec:
    scope: str            # "local" 只本批 / "catalog" 本批 + 目录
    forms: frozenset      # {"id", "derived", "name"} 的子集；别名永远不在内
    field: str            # 展示名，如 "chapters[].new_entities"
    note: str = ""

ENTITY_FORMS = frozenset({"id", "derived", "name"})

REFERENCES = {
    "relations.s":            RefSpec("catalog", ENTITY_FORMS, "relations[].s"),
    "relations.t":            RefSpec("catalog", ENTITY_FORMS, "relations[].t"),
    "chapters.battles.a":     RefSpec("catalog", ENTITY_FORMS, "chapters[].battles[].a"),
    "chapters.battles.b":     RefSpec("catalog", ENTITY_FORMS, "chapters[].battles[].b"),
    "chapters.new_entities":  RefSpec("local",   ENTITY_FORMS, "chapters[].new_entities", "本批首次登场"),
    "chapters.new_foreshadows": RefSpec("local", frozenset({"id"}), "chapters[].new_foreshadows",
                                        "本批伏笔，只认显式 id"),
}
```

`EntityIndex` 把「字面 id」与「派生 id」拆开（`ids` / `derived_ids`），新增 `ref(value, forms)`：

1. `id`：先查 `renames`（合并阶段旧 id → 最终 id），再查 `ids`；
2. `derived`：查 `derived_ids`；
3. `name`：查 `name_ids`（唯一正名），歧义不猜。

`resolve(value)` 保持原签名，等价于 `ref(value, ENTITY_FORMS)`；`from_batches` 把派生 id 放进 `derived_ids`，`ids` 只收字面 id（`merged()` 两侧都并）。`spec_for(path)` 查表，未登记返回 `None`。

### 4.2 lint：按表判定

`known_ref` / `local_ref` 换成 `ref_ok(path, value)`：

- 取 `spec_for(path)`；索引按 `scope` 选（`local` → 本批，`catalog` → 本批 + 目录）；
- `index.ref(value, spec.forms)` 命中即通过；
- `forms` 含 `name` 时，保留「本批正名出现过就算通过」的旧语义（同名多类型已由 `entity_name_ambiguous` 单独报错，不再补一条噪音）；
- `new_foreshadows` 用 `{"id"}`，与现在的字面 id 判断等价。

### 4.3 merge：同口径

`merge_chapters` 先按批次建局部索引，`new_entities` 走 `local.ref` 再经 `index.resolve` 落到最终 id；解不出就原样保留，交给 cleanup。`merge_relations` 与 battles 仍用合并后的全局索引（它的 `scope` 是 `catalog`，重映射本来就该看全量）。`resolve_value(index, path, value)` 作为唯一入口，未登记字段直接 `KeyError`，避免新字段默认放行。

`merge/cleanup.py` 剔除引用时打印条数（实体/伏笔分开），不再静默。

### 4.4 `contracts.py`：批次字段清单

- `BATCH_SECTIONS`：7 个 section（entities / relations / chapters / foreshadows / places / concepts / realms）的字段清单，每项 `FieldSpec(kind, required, note)`；
- `render_markdown()`：生成字段表 + 引用矩阵（后者从 `REFERENCES` 渲染，不复制声明）；
- `schema.md` 新增「批次输入」一节，内容夹在 `<!-- BEGIN batch-contract -->` / `<!-- END batch-contract -->` 之间；
- 测试锁两件事：文档块与 `render_markdown()` 一致；`batch_template.md` 的 JSON 示例里每个 section 的键都在清单内、必填字段都在示例里。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| `new_foreshadows` 的范围 | 本批 + 只认显式 id | 伏笔 id 不派生（lint 强制显式），跨批引用在批次阶段无从判断；改成认正名会与「内容归并」冲突 | 认正名 / 认跨批：都要先有伏笔 id 映射，属边界 |
| `new_entities` 在 merge 侧 | 按批次局部解析后再 `id_map` 重映射 | 与 lint 同口径；否则 `--allow-lint-errors` 下自检结论与产物矛盾 | 保持全局解析：分叉继续存在 |
| 路径写法 | `"chapters.battles.a"` 这类点分字符串 | 与 JSON 层级一致，可直接当展示名的基础；不用元组，便于渲染文档 | `(section, field)` 元组：文档渲染要再拼一遍 |
| 未登记字段 | `spec_for` 返回 `None`，`resolve_value` 抛 `KeyError` | 新引用字段必须先声明，不能默默按全局索引放行 | 默认 `catalog + 全写法`：等于没契约 |
| 字段清单的用法 | 声明 + 生成文档 + 与模板示例对键；不改写现有字段级检查 | 现有错误码与文案是稳定契约，泛化会降级提示 | 表驱动全部字段校验：改动面与收益不成比例 |
| 伏笔映射 | 本轮不做，记边界 | 用户明确「先记成方案里的边界」；它要改 merge 产物 | 顺带做：会牵动 19 个后缀 id 与章节引用 |

## 5. 影响范围、风险与回滚

- 影响：`novel_atlas/refs.py`、`lint.py`、`contracts.py`（新增）、`merge/chapters.py`、`merge/relations.py`、`merge/cleanup.py`、`skills/novel-atlas/references/schema.md`、`scripts/batch_template.md`、`docs/ARCHITECTURE.md`、新增两份测试；`skills/novel-atlas/scripts/*` 由 `sync_skills.py` 重建。
- 保持不变：批次与 `atlas/` 的数据结构、错误码、退出码、CLI 参数、`KnownRefs` 这个名字；干净书的 `atlas/` 与 `site/index.html` 字节级不变。
- 主要风险：
  - `ids` 拆分后某处仍按「包含派生 id」使用 → 用 `resolve()` 的契约测试与真实书回归兜住；
  - `new_entities` 收紧后，`--allow-lint-errors` 的书有引用被剔除 → cleanup 现在会打印条数，能从终端发现；
  - 文档生成块与 `render_markdown()` 漂移 → 测试直接比较，改表忘更新文档就红。
- 回滚：单个提交回退；`skills/` 副本重跑 `sync_skills.py`；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `.\.venv\Scripts\python.exe -m pytest tests -q` | 全量通过；新增引用矩阵与文档一致性用例 | 通过：649 passed / 602 subtests；新增 16 条（12 条引用契约 + 4 条文档一致性） |
| 真实书回归 | 《蛊真人》副本跑改动前后 `merge` + `build` | `atlas/*.json`、`site/index.html`、`merge-log.json` 与改动前逐字节一致 | 通过：1000 章 / 100 批；`atlas/` 全文件、`merge-log.json`、`progress.json` 一致，`site/index.html` 4,542,027 字节一致；`lint_batch --all` 0 错误 · 168 警告 · 跨批 55 警告，与 HEAD 的集合相同 |
| 重装验证 | `sync_skills.py --prune` → `--check` → 解压 zip 复跑 `lint_batch --all` | 指纹零漂移，入口可用，无 ImportError | 通过：指纹 `eb58c2e3496b`（缺 0 · 旧 0 · 余 0）；zip 2.04 MB / 140 文件；解压后 `lint_batch --all` 与仓库运行同 summary / errors / warnings，`merge` 的 `atlas/chapters.json` 逐字节一致 |

## 7. 决策记录

- 2026-12-13：用户确认口径——存量 id 不改成派生；只统一引用写法；伏笔映射记为边界。
- 2026-12-13（书面自审，未经逐项确认）：`new_entities` 在 merge 侧收紧按本批，只影响 `--allow-lint-errors` 的数据，且 cleanup 会打印剔除条数。
- 2026-12-13（书面自审，未经逐项确认）：字段清单不驱动 lint 的字段级检查，只做声明、文档生成与模板对齐，避免把现成错误码换成泛化文案。
- 2026-12-13：`EntityIndex` 把字面 id 与派生 id 拆成 `ids` / `derived_ids`，`resolve()` 保留为 `ref(value, ENTITY_FORMS)` 的别名——既有 `EntityIndex(ids=…)` 的构造与测试不需要迁移。
- 2026-12-13：实现时发现「局部解析不出就回落到全局解析」会把跨批正名重新救回来（第一版即如此，被 `test_cross_batch_name_is_not_resolved` 捕获）。改为局部失败即原样保留，交给 cleanup。
- 2026-12-13：真实书 merge 多出「清理断链章节引用：实体 36 条 · 伏笔 0 条」。这 36 条在改动前也是同样被剔除（`atlas/` 逐字节一致），只是那时不打印；现在能看见，属预期输出变化。
- 2026-12-13：`contracts.py` 的文档块写进 `schema.md`，由测试比较整块文本；改表后要重跑 `render_markdown()` 替换该块。
