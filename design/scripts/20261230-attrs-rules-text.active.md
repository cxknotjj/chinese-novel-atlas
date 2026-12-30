# attrs 规则改用纯文本行格式 attrs.rules.txt（不做旧 JSON 兼容读取）

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-30 |
| 所属模块 | scripts |
| 需求来源 | 用户 2026-12-30：「attrs.rules.json只存储三种类型的值，用json存储有点浪费token了吧…用方案B吧，不做兼容读取」 |

## 1. 原始诉求

> attrs.rules.json只存储三种类型的值，用json存储有点浪费token了吧，现在凡人的attrs.rule占用了15181chars。先讨论方案
>
> 用方案B吧，不做兼容读取。写完方案就执行

`output/凡人修仙传/attrs.rules.json` 15,181 chars / 17,493 bytes，其中 475 个 `canon` 键几乎全是 `{"key": "..."},` 的 JSON 样板；同数据紧凑 JSON 约 2,660 chars，纯文本一行一键约 1,679 chars。决定改成纯文本行格式 `attrs.rules.txt`，旧 `attrs.rules.json` 不再读取。

## 2. 目标与边界

**目标**

- 新格式 `attrs.rules.txt`：首行 `# attrs-rules/1`，分节 `[canon]` / `[transient]` / `[drop]` / `[strict]`，一行一条；`key = alias1, alias2` 声明别名。
- `novel_atlas/attrs_rules.py` 改用文本解析；解析后仍组装成原来的规则 dict（`canon` / `transient` / `drop` / `strict`），下游 `build_alias_map` / `removed_keys` / `declared_keys` / `clean_attrs` / `catalog` / `lint` / `merge` 逻辑不变。
- 保留现有全部语义：规范键别名归一、`kind=transient` 的规范键（文本里 `[transient]` 带别名行）、`transient` 黑名单、`drop`、`strict`、未声明键 warning。
- 报错带行号（未知节、重复键、空键/空别名、`drop` 带别名、`[strict]` 非布尔等）。
- 文档、诊断文案、catalog 输出、测试、样例书（凡人）同步到 `attrs.rules.txt`；版本升 4.51.0 写 CHANGELOG。

**非目标**

- 不兼容读取旧 `attrs.rules.json`（不解析旧内容；若书里只有旧文件则报错提示迁移，不静默丢规则）。
- 不改 bug #90 的 catalog 文案/列表策略（另议）。
- 不改 `attrs` 归一、按章快照、lint 判定与 merge 行为。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 文件几乎全是 JSON 样板 | `output/凡人修仙传/attrs.rules.json`：475 canon（全为纯 `key`，无 aliases/kind）、11 transient、0 drop、2 aliases；15,181 chars；紧凑 JSON 2,660、纯文本 1,679 | 换成一行一键纯文本可省 ~89% 字符 |
| 解析集中在单模块 | `scripts/novel_atlas/attrs_rules.py::load_rules` 读 JSON；下游只消费规则 dict | 只改读取/解析层，下游零改动 |
| 文件名/文案散落 | `attrs_rules.py`（`RULES_FILE`、docstring）、`catalog.py` 输出头、`diagnostics.py` / `lint.py` / `merge/pipeline.py` 文案、`batch_template.md`、`schema.md`、`error-codes.md`、`docs/功能文档.md`、`tests/test_attrs_rules.py` | 需统一改到 `attrs.rules.txt` |
| 仅一本样例书有规则文件 | `find output -name "attrs.rules.*"` 只有 `output/凡人修仙传/attrs.rules.json` | 迁移这一本并核对解析结果等价 |

## 4. 方案

**格式**（`attrs.rules.txt`，UTF-8，空行与 `#` 注释忽略，节可省略）：

```
# attrs-rules/1
[canon]
下场
专长
门派 = 宗门, 宗派
[transient]
状态
处境
伤势 = 受伤
[drop]
旧键
[strict]
true
```

- 首行（第一个非空行）必须是 `# attrs-rules/1`。
- `[canon]`：规范键一行一个；`key = alias1, alias2`（别名分隔符 `,` / `，` / `、`）。
- `[transient]`：临时键；裸键进 `transient` 黑名单，带 `= 别名` 的行按 `canon` 的 `kind=transient` 条目解析（别名一并归一并移除）。
- `[drop]`：废弃键，不支持 `=`。
- `[strict]`：一行 `true` / `false`，缺省 `false`。
- 校验：节名非法/重复、内容在节外、规范键重复、空键、空别名、`drop` 含 `=`、`[strict]` 非布尔或多行，都报「第 N 行：…」；`load_rules` 汇总成 `attrs.rules.txt 声明有问题：` 并退出。

**代码改动**

1. `scripts/novel_atlas/attrs_rules.py`：
   - `RULES_FILE = "attrs.rules.txt"`；新增 `parse_rules_text(text)` 返回 `(rules, problems)`；`load_rules(root)` 读文本并解析；`validate_rules(data)` 保留为解析后 dict 的语义校验（供解析末尾复核与现有测试）。
   - 旧文件兜底：没有 `attrs.rules.txt` 但存在 `attrs.rules.json` 时 `raise SystemExit("发现旧的 attrs.rules.json：规则文件已改为 attrs.rules.txt，请转换或删除旧文件")`（不读旧内容）。
2. 文案同步：`scripts/catalog.py` 输出头「属性键约定（attrs.rules.txt）」、`novel_atlas/diagnostics.py` / `lint.py` / `merge/pipeline.py` 提示文案、`scripts/batch_template.md`。
3. 文档：`schema.md` 的「attrs.rules.txt 与 attrs_by_ch」一节改格式示例与字段说明；`error-codes.md`、`docs/功能文档.md` 改文件名。
4. 样例书：把 `output/凡人修仙传/attrs.rules.json` 转成 `attrs.rules.txt`（按旧文件内容生成，脚本核对解析结果与旧 JSON 等价后，把旧 json 挪到 `.tmp/old-attrs-rules/` 备份）。
5. 版本：`VERSION` 升 4.51.0，`CHANGELOG.md` 记录格式变更与迁移说明，`sync_version.py --write`、`sync_skills.py`、`sync_docs.py --check`。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 文件格式 | 纯文本行格式 `attrs.rules.txt`（方案 B） | 475 键从 15k chars 降到 ~1.7k，一行一键可读可 diff | 紧凑 JSON（方案 A，仍有标点开销）；TOML/YAML（依赖或子集麻烦） |
| 旧 JSON | 不兼容读取；只有旧文件时报错提示 | 用户明确「不做兼容读取」；报错避免静默丢规则 | 双格式读取；静默忽略旧文件 |
| 内部结构 | 解析后仍返回原规则 dict | 下游 `clean_attrs` / `catalog` / `lint` / `merge` 零改动 | 全链路改成文本结构 |
| `kind=transient` 规范键 | `[transient]` 节里带 `= 别名` 的行表达 | 不额外加节，语义与旧 JSON 等价（别名归一并移除） | 新增 `[canon-transient]` 节 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/attrs_rules.py`、`catalog.py`、`diagnostics.py`、`lint.py`、`merge/pipeline.py`、`scripts/batch_template.md`、`skills/novel-atlas/references/{schema,error-codes}.md`、`docs/功能文档.md`、`tests/test_attrs_rules.py`、`VERSION`、`CHANGELOG.md`、skill 副本；样例书 `output/凡人修仙传/attrs.rules.{json→txt}`（本地忽略目录）。
- 保持不变：规则语义（归一/剔除/strict/快照）、`clean_attrs` 等函数签名、无规则书行为、bug #90 的 catalog 行为。
- 主要风险：解析器漏掉旧格式能力（如 transient 带别名、strict）→ 发现：解析测试 + 凡人转换前后 dict 等价比对；旧书只有 json 静默失效 → 发现：`load_rules` 报错提示。
- 回滚：单次提交回滚；旧 json 留在 `.tmp/old-attrs-rules/` 可恢复。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约（先红后绿） | `python -m unittest tests.test_attrs_rules`；新增解析测试（完整样例、注释/空行、别名、transient 带别名、strict、未知节、重复键、空键/空别名、drop 带别名、旧 json 报错）；全量 `python -m unittest discover -s tests -q` | 解析结果与旧 JSON 语义等价；坏文本报行号；全量绿 | 通过：`tests.test_attrs_rules` 28 项全绿；全量 1186 tests OK（exit 0） |
| 真实书验证 | 凡人 `attrs.rules.txt` 解析结果与旧 JSON 对比（canon/transient/drop/aliases/strict 全等）；跑 `catalog.py` 看属性键约定头；`merge.py` / `validate.py` 或 `lint` 相关命令确认规则生效 | 计数与内容一致；无报错 | 通过：解析结果与旧 JSON 归一后逐项相等（475 canon / 11 transient / 2 别名 / 0 drop）；`attrs.rules.txt` 1,684 chars（旧 JSON 15,181）；`catalog.py --book output/凡人修仙传` 输出「属性键约定（attrs.rules.txt）」及别名/临时键；`validate.py` 通过（0 错误，84 既有警告）；`lint_batch.py --all` 0 错误且 0 条 `attrs_key_undeclared` |
| 全量与门禁 | `release_check.py`、`sync_version.py --check`、`sync_skills.py --check`、`sync_docs.py --check` | 全绿、版本与 skill 同步 | 通过：release_check 4.51.0、sync_version / sync_skills（指纹 65c322da8936）/ sync_docs 均 OK |

## 7. 决策记录

- 2026-12-30：讨论后用户选定方案 B（纯文本行格式 `attrs.rules.txt`），明确不做旧 JSON 兼容读取，并要求写完方案就执行。
- 2026-12-30 实现记录：`load_rules` 在只有 `attrs.rules.json` 时报错「发现旧的 attrs.rules.json：规则文件已改为 attrs.rules.txt，请转换或删除旧文件」；样例书旧 JSON 备份在 `.tmp/old-attrs-rules/凡人修仙传.attrs.rules.json`；`bug.md` #90 行的文件名引用同步改为 `attrs.rules.txt`（#90 仍待决断）。
