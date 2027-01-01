# 地点 type 空串：lint_batch 直接报错并说明改法

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-01 |
| 所属模块 | scripts |
| 需求来源 | bug.md #99 |

## 1. 原始诉求

> 那就严格
> —— 用户原话，2027-01-01（在「严格 / 宽松」两个修法里选了严格）

> **#99 地点 `type` 写空串 `""`：lint_batch 放行，validate 规则9 报「已有 type 越界：」阻断 build（中，需要人工决断：否）**
> 现象（《云溪渡》：batch_template 说 `places[].type`「拿不准留空」、L1「不写」，抽取 agent 按字面写 `"type": ""` 时）：`lint_batch.py --all` 报 0 error 0 warning；`places.py check` 输出 `invalid … 已有 type 越界：`（冒号后为空）；`validate.py` 报 `✗ [规则9] 地点 <id> 的 type 越界：` 退出 1，`build.py` 无法通过；删掉该键后 validate 通过。根因：`lint.py:435` 用 `p.get("type") and p["type"] not in PLACE_TYPES`（空串为假被跳过），`places/place_types.py::plan` 用 `cur is not None` 判越界，两处口径不一致。修复方向：空串按缺省处理（place_types.plan 判 `cur` 非空；或 lint 明确报错并给出删键改法），validate 文案补上非法值。
> —— bug.md #99

## 2. 目标与边界

**目标**

- 批次里 `places[].type` 写成空串时，`lint_batch.py` 当场报 `place_type_invalid`，文案说明「拿不准就不写这个键」。与下游一致：空串不是「没写」，是越界值。
- 下游三处（`places.py check`、`validate.py`、merge 读地点 overrides）拒绝时把空串显示出来，不再出现冒号后面什么都没有的报错。
- 面向 agent 的文档把「拿不准留空」改成「不写」，从源头消掉歧义。

**非目标**

- 不做兼容：不在任何读者里把空串当成缺省。
- 不改错误码与等级（`place_type_invalid` / error）；`error-codes.md` 是 `diagnostics.py` 的生成物，码不变就不动。
- 不动 `places[].id` 的「可留空」：merge 对 id 的 `null`、不写、空串都能派生，语义不同。
- 不抬 `batch_template.md` 的篇幅预算。
- 不升版本、不写 CHANGELOG（AGENTS.md：小 bug 修复用 commit 记录）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 同一个字段有四个读者、两套口径 | 改前 `lint.py:542`（`p.get("type") and …`，空串为假）；`places/place_types.py:55`、`validate/places.py:35`、`merge/places.py:31`（都是 `is not None` / `in`，空串是值） | 只有第一道闸门把空串当「没写」 |
| 第一道闸门放行，后面才断 | 复现脚本（临时书目录，一条 `type: ""`、一条 `type: "river"`）：`lint_batch` 只报 river；`places.py check` 给出 `('', 'invalid')`；`validate` 报「地点 p_shan 的 type 越界：」退出 1 | 与台账一致：lint 0 error，出图前才阻断 |
| 三处拒绝的文案都看不到值 | `{cur}` 对空串输出空 | 用户看到「越界：」后面是空的，不知道错在哪 |
| 歧义来自文档 | `batch_template.md:79`、`references/analyze.md:221`：「拿不准留空」。同一份模板对 id 也写「可留空」，而 id 的 `null` / 不写 / 空串 merge 都接得住 | 「留空」在这两个字段上后果不同，模板没区分 |
| 本机档案不受影响 | 四本书的 `atlas/places.json` 与全部批次：空串 `type` 0 处（凡人 722 个地点里 326 个是未写，蛊真人、遮天全部未写） | 收紧 lint 不会卡住现有书 |
| 模板有篇幅预算 | `tests/test_batch_input_docs.py::test_template_is_trimmed`：`batch_template.md` ≤ 14500 字节；改前 14490 | 给 agent 每批读取成本设的护栏，措辞只能等长替换 |

复现脚本：`C:/Users/23220/AppData/Local/Temp/zcode_bug99_rerun.py`。

## 4. 方案

1. `lint.py`：`type` 存在且不在 `PLACE_TYPES` 就报 `place_type_invalid`（不再用真值判断）。空串单独说明：`地点 X 的 type 是空串：拿不准就不写这个键`；其它越界值的文案不变。
2. `diagnostics.py::shown_value`：越界报错里回显取值，空串写成「空串」。`validate/places.py`、`places/place_types.py`、`merge/places.py` 三处的越界文案用它。
3. 文档：`batch_template.md` 改为「拿不准不写此键」（受预算约束，等长替换）；`references/analyze.md` 改为「拿不准就**不写这个键**（写 `""` 空串会被 `lint_batch.py` 报 `place_type_invalid`）」；`place_types.py` 模块说明同步。
4. `tests/test_place_types.py` 补空串用例（先红后绿）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 空串怎么对待 | **严格**：lint 当场报错并说明改法（用户 2027-01-01 拍板） | 空串是模板诱导出来的畸形输入；agent 写完批次就跑 lint，当场改最便宜；不在三个读者上各加一层兼容 | 宽松：`plan`、`write_back`、`validate` 把空串当缺省（兼容代码；旧档案才用得上，本机没有） |
| 拒绝时怎么显示空串 | 文案里写「空串」，由 `diagnostics.shown_value` 统一 | 一眼知道值是什么；非空越界值的文案保持原样，与实体 / 关系 / 伏笔的同类报错一致；三个读者共用一处 | 所有值都带引号输出（改动面大，与兄弟报错不一致）；三处各写一遍条件表达式 |
| 模板措辞 | 「拿不准不写此键」 | 模板只剩 10 字节余量，完整的解释放不下；lint 报错本身会把改法说清楚，`analyze.md` 保留完整说明 | 抬高模板预算；把完整解释塞进模板 |

## 5. 影响范围、风险与回滚

- 影响：`lint_batch.py` 对批次里 `type: ""` 的地点从放行变为报 error，merge 随之拒绝（未加 `--allow-lint-errors` 时）；三处下游报错文案；两份 agent 文档与一份模块说明的措辞；`skills/novel-atlas/` 里的副本随之同步。
- 保持不变：错误码、等级、`PLACE_TYPES` 枚举、字段表、CLI 参数、模板篇幅预算；`null` 与不写仍按「没写」处理。
- 主要风险：已经在用 `"type": ""` 的旧批次重跑 lint 时会新报 error。这正是目的，文案直接给出改法；本机四本书没有这种数据。
- 回滚：revert 提交即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `lint_check`：`type: ""` → `place_type_invalid`，文案含改法；`type` 不写或 `null` → 不报 type 相关错误 | 与预期一致 | 通过（`PlaceTypeContractTest.test_empty_string_type_is_rejected_where_the_batch_is_written`，先红；`…test_absent_or_null_type_means_not_written` 作护栏） |
| 单元 / 契约 | `validate` 规则9、`place_types.plan`、`read_place_overrides`：`type: ""` 仍拒绝，文案含「空串」 | 与预期一致 | 通过（`…test_empty_string_type_is_shown_by_every_reader_that_rejects_it`，先红） |
| 复现 | 复现脚本重跑 | `lint_batch` 报出空串那条并说明改法；下游文案显示「空串」 | 通过：「地点 云隐山 的 type 是空串：拿不准就不写这个键」；validate「type 越界：空串」 |
| 命令行 | 同一份含 `"type": ""` 的批次，新旧代码各跑 `lint_batch.py --all` | 新代码多一条带改法的 error | 通过 |
| 模板预算 | `test_batch_input_docs` | ≤ 14500 字节 | 通过：14496 字节 |
| 门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests -v`；`python scripts/sync_skills.py --check`；`python scripts/sync_docs.py --check`；`python scripts/sync_version.py --check`；`python scripts/release_check.py`；样例 `validate.py --book output/fictional`、`build.py --book output/fictional` | 全绿 | 通过：1288 个测试 OK；skill 副本已同步（指纹 43524166981f）；文档生成块一致；版本标记一致（4.63.0）；发布前检查通过；validate 通过（警告 2 条为既有）；build 通过 |

## 7. 决策记录

- 2027-01-01：用户在两个修法里选了**严格**——「那就严格」。否掉的「宽松」：要在 `plan`、`write_back`、`validate` 三处把空串当缺省，是给模板诱导出来的畸形输入加兼容，而本机没有带空串的旧档案。
- 2027-01-01：查证完成（第 3 节）。台账写的两个读者之外又找到两个（`validate` 之外还有 merge 读地点 overrides），四个一起收口；其余取舍可从 AGENTS.md 与现有报错的写法推出来，按建议项记入。
- 2027-01-01 编码中的一处偏离：模板措辞原想写成带完整解释的一句，全量测试把它顶过了 14500 字节的预算（14574）。没有抬预算，改为等长的「拿不准不写此键」（14496），完整解释留在 `analyze.md`。
- 2027-01-01：测试结果回写（第 6 节），方案转 ACTIVE。
