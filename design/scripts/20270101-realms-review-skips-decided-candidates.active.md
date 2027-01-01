# 境界复核清单：低置信候选不再列出已有结论的名字

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2027-01-01 |
| 所属模块 | scripts |
| 需求来源 | bug.md #101 |

## 1. 原始诉求

> 可以，先写wip文档再执行
> —— 用户原话，2027-01-01（同意先修 #101）

> **#101 `realms.py review` 把 overrides 新增的境界列为「低置信候选（可批量 exclude）」（中，需要人工决断：否）**
> 现象（《云溪渡》扫描 0 句定义后按文档写 `realms.overrides.json`：4 个 `action: add` → `synthesize`，realms.json 4 级 conf=1.0、verified=true）：再跑 `realms.py review` 仍输出「低置信候选 2 条（多为形态误召，可批量 exclude）：元婴 conf=0.5、炼气 conf=0.5」。根因：`realms/report.py:49-50` 的低置信候选取 `scan.candidates`，只排除 `scan.realms` 里的名字，不看 overrides 新增或合成后的 `realms.json`；扫描本体已在 `candidates` 里留有孤立候选（元婴 0.5、炼气 0.5、筑基 0.7、金丹 0.7）。新手照提示 exclude 会把刚手补的境界删掉。修复方向：低置信候选按合成结果（`realms.json` 或 overrides 名集合）过滤。
> —— bug.md #101

## 2. 目标与边界

**目标**

- `realms.py review` 末尾的「低置信候选（可批量 exclude）」只列**还没有任何结论**的名字：手补进 overrides 的、在 overrides 里已排除的、在待处理清单里已确认为境界的，都不再出现。
- 判断「有没有结论」不依赖磁盘上的 `realms.json` 新不新：review 现场按 scan + overrides + 待处理清单合成一遍再比。

**非目标**

- 不改 `review` 主清单（「待确认 N 条」）：它同样不看 overrides，已 `accept` 的境界仍会带一句「确认：accept」。这条提示是幂等的，照做不会改坏数据，不在这条 bug 的范围里。
- 不改 overrides 同名条目的生效规则（同名第一条生效）。它让「照提示写 exclude」的后果取决于书写顺序，是另一件事。
- 不改提示文案；不升版本、不写 CHANGELOG（AGENTS.md：小 bug 修复用 commit 记录）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 低置信块只认扫描层的境界 | 改前 `report.py:49-50`：`scan.candidates` 里 `confidence <= 0.5` 且不在 `scan.realms` 的名字 | 根因：review 不读 overrides，也不看合成结果 |
| 候选是全集 | `scan.py:720-727`：`candidates` 由 `kept` 与 `dropped` 两部分拼成，每条带置信度 | 被丢掉的名字（不管有没有人处理过）都会留在这里 |
| 当前代码可复现 | 单句书「境界分为炼气、筑基、金丹、元婴。」→ 0 级，候选 元婴 0.5 / 炼气 0.5 / 筑基 0.7 / 金丹 0.7；overrides 手补 4 级 → `synthesize` → 4 级 conf 1.0 已核实；`review` 输出「低置信候选 2 条：元婴、炼气」 | 与台账现象一致 |
| 照提示做的后果 | 把这两个名字写成 `exclude`：排在 `add` 前 → 合成后只剩筑基、金丹，元婴与炼气消失，也不进 `excluded`；排在 `add` 后 → 静默无效 | `synth.py:23` 的 `setdefault`：同名第一条生效。要么删掉手补的境界，要么提示形同虚设 |
| 这条路今天仍然通 | 台账里云溪渡的 4 个候选来自定义句本身：条目取到了、定义句没过证据门槛被丢。#98 修的是「数量写在列表尾巴上」的写法，无量词且名字只出现一次的定义句（#98 的非目标）仍会留下同样的孤立候选 | 不是 #98 的附带修复能消掉的 |
| 同类的其它两种 | overrides 里已 `exclude` 的名字、overrides `excluded` 数组里的名字，只要在候选里且置信度 ≤ 0.5，改前同样会被再提示一遍「可批量 exclude」 | 同一个块、同一个毛病：没把「已有结论」当回事 |

复现脚本：`C:/Users/23220/AppData/Local/Temp/zcode_bug101_repro2.py`（临时目录里跑，不写书目录）。

## 4. 方案

`report.py::review`：

1. 读 overrides，和已有的 scan、待处理清单一起现场调用 `synthesize`（`synth.py`，与 `realms.py synthesize` 同一个函数）。
2. 「有结论的名字」= 合成结果的境界名 ∪ 合成结果的 `excluded` 名 ∪ overrides 里出现过的名字（`index_overrides` 的键，含别名）。
3. 低置信候选 = `scan.candidates` 里 `confidence <= 0.5` 且不在上述集合里的名字。输出格式不变。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 拿什么当「合成结果」 | review 现场调用 `synthesize` | 文档的循环是 review → 改 overrides → synthesize，review 可能在 synthesize 之前跑；现场合成永远是最新的，而且只有这一个真相源 | 读磁盘上的 `realms.json`（可能是旧的）；只看 overrides 名集合（漏掉待处理清单里确认的境界） |
| 「有结论」的范围 | 合成的境界名 + 合成的 excluded 名 + overrides 的键 | 三个来源对应三种下结论的途径：手补 / 已排除 / 改过条目。一次收口，不留「只修手补」的半截 | 只减掉 overrides 新增的名字（台账字面的最小改法） |
| 提示文案 | 不改 | 改完后这句提示本身就说得通：列出来的都是没人处理过的 | 改成「尚未处理的候选」 |
| 版本与 CHANGELOG | 不升版本、不写 CHANGELOG | AGENTS.md：小 bug 修复用 commit 记录 | 升补丁版本 |

## 5. 影响范围、风险与回滚

- 影响：`realms.py review` 终端输出的最后一段；不写任何文件。`skills/novel-atlas/` 里的副本随之同步。
- 保持不变：`review` 的主清单、待处理清单提示、结尾提示；`synthesize` / `write` 的行为；字段表、错误码、CLI 参数。
- 新增的一条失败路径：待处理清单里有 `status: realm` 却没写 `rank` 的条目时，`review` 会和 `synthesize` 一样停下并指出是哪一条（以前 review 不检查这个）。与 `read_pending`「读不出来就停，不能带着坏文件重写」的口径一致。
- 主要风险：低置信块列出的条数变少。少掉的都是已有结论的名字，是预期行为。
- 回滚：revert 提交即可。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 链路 | 临时书目录里手写 `realms.scan.json`（无境界，7 个候选均为 0.5）、`realms.overrides.json`（`add` 炼气；`exclude` 筑基；`add` 元婴并带别名元婴期；`excluded` 数组含金丹）、`realms.pending.json`（结丹 `status: realm`，带 rank）；不写 `realms.json` | 调 `review(book)`，低置信块只剩没人处理过的「散人」 | 通过（`tests/test_realms_v3.py::ReviewListTest`，先红：改前 7 个全列） |
| 复现 | 复现脚本重跑 | 手补后 `review` 不再输出低置信候选 | 通过：「低置信候选 2 条：元婴、炼气」→ 不再输出该块 |
| 真实书对比 | 遮天 / 蛊真人 / 凡人修仙传 / 云溪渡，新旧代码各跑一遍 `review`（只读），比较低置信候选行 | 只有台账场景变化 | 通过：遮天 16 条没人处理过的候选原样保留；蛊真人、凡人修仙传前后一致；云溪渡（旧扫描层 + 手补 overrides）少掉「元婴、炼气」两条 |
| 门禁 | `.venv/Scripts/python.exe -m unittest discover -s tests -v`；`python scripts/sync_skills.py --check`；`python scripts/sync_version.py --check`；`python scripts/release_check.py`；样例 `validate.py --book output/fictional`、`build.py --book output/fictional` | 全绿 | 通过：1285 个测试 OK；skill 副本已同步（指纹 2b00901618a0）；版本标记一致（4.63.0）；发布前检查通过；validate 通过（警告 2 条为既有）；build 通过 |

## 7. 决策记录

- 2027-01-01：用户同意先修 #101，要求先写 WIP 再执行。
- 2027-01-01：查证完成（第 3 节）。没有需要用户拍板的决策点：台账标「否」，两个取舍都能从代码与文档推出来，按建议项记入。
- 2027-01-01：测试结果回写（第 6 节），方案转 ACTIVE。
