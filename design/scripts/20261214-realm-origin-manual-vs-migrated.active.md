# 让手写 accept 境界落 origin:manual，迁移产物保留 migrated

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-14 |
| 所属模块 | scripts |
| 需求来源 | bug.md #46 |

## 1. 原始诉求

> 用户原话：「可以，修」（在「拿来就能修、修完立刻见效的是 #46；要我动手的话我会从它开始」之后）。

bug.md #46：手写 `realms.overrides.json` 里 `action: accept` 的条目，在 `realms.json` 里被标成 `origin: "migrated"`，读起来像从 v1 迁来的，排查「这条是谁定的」时会走错方向。建议区分 `manual`（人工写 overrides）与 `migrated`（`migrate_realms.py` 产出）。

## 2. 目标与边界

**目标**

- 手写 overrides 的 `accept` 条目（未显式写 `origin`）合成后落 `origin: "manual"`。
- `migrate_realms.py` 产出的条目仍落 `origin: "migrated"`。

**非目标**

- 不改 scan 层 / `filter_defs` / 定序 / 任何召回逻辑；#41/#42 的修复保持不动。
- 不改 overrides 的 schema、字段校验与 CLI 参数。
- 不追溯重写已经生成的 `realms.json`（它是重扫可重建的权威文件，下次 synthesize 自然更正）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| `synth.py` 把 accept 兜底成 migrated | `scripts/novel_atlas/realms/synth.py:144-145`：`"origin": patch.get("origin") or ("migrated" if patch["action"] == "accept" else "manual")` | 手写 accept 未写 origin 时误标 migrated，正是 #46 根因 |
| 迁移产物已显式写 origin | `scripts/migrate_realms.py:130`（overrides 行写 `"origin": "migrated"`）、`:92`（scan 层 realm 写 migrated） | synth 的 accept→migrated 兜底对真实迁移产物是**冗余**的，删掉不丢迁移标记 |
| 兜底只在特定分支生效 | `synth.py:104-127`：scan 中已有的 realm 走 `origin = r["origin"]`，不经兜底；`:132-149`：仅 overrides 新增（`add`/`accept` 且不在 scan）才走兜底 | 影响面窄，只需覆盖「手写 accept 新增条目」这一条路径 |
| 现有测试未覆盖该标签 | `tests/test_realms_v3.py:179-181` / `test_realms_auto.py:150-153` 的 accept 条目作用于 scan 已有 realm，origin 沿用 scan 值 | 需新增一条「scan 里没有、overrides accept 新增」的用例才能命中兜底 |

事实与推断：全部为读码确认，无需临时实测。事实清楚，无会改变实现方向的待决断点。

## 4. 方案

`scripts/novel_atlas/realms/synth.py:144-145`：把
`"origin": patch.get("origin") or ("migrated" if patch["action"] == "accept" else "manual")`
改为
`"origin": patch.get("origin") or "manual"`。

迁移产物的 `origin: "migrated"` 由 `migrate_realms.py` 显式写入，不依赖 synth 兜底；手写 accept 未写 origin 时按人工结论落 manual。一行改动，纯标签语义，不触碰召回/合成的其他分支。

测试：在境界合成测试里新增用例——scan 无某境界、overrides 以 `{action: accept}` 新增且不写 origin，断言合成后 `origin == "manual"`；另一条显式写 `"origin": "migrated"` 的 accept 仍保留 migrated。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 兜底默认值 | `manual`（去掉 accept→migrated 特判） | migrate_realms.py 已显式写 migrated，兜底只误伤手写 accept | 保留特判并在手写时要求显式写 origin——增加用户负担，且不写 origin 是合法写法 |
| 已生成的 realms.json | 不追溯重写 | 重扫可重建，下次 synthesize 自然更正 | 写迁移脚本批量改历史文件——超出范围且无必要 |
| 是否同步改 migrate_realms.py | 不改 | 它已正确显式写 migrated，无缺陷 | 顺手重构迁移脚本——扩大范围 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/realms/synth.py` 一行；对应测试文件新增用例；skill 包副本需同步。
- 保持不变：overrides schema、CLI、召回/分族/定序、`filter_defs` 证据门槛、迁移脚本产出的 migrated 标签。
- 主要风险：误把某类迁移产物判成 manual → 触发条件：用户手工从旧文件拷 accept 条目且未带 origin（此时按人工结论处理是正确口径）→ 发现：测试断言 + 全量回归 → 缓解：migrate_realms.py 官方产物都显式带 origin，不受影响。
- 回滚：单文件一行回退；产物 realms.json 重扫即可重建，无需数据清理。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_realms_v3 tests.test_realms_auto tests.test_realms_definition_sentences tests.test_skill_vendor -q` | 既有境界用例全绿；新增两条 accept origin 断言 | 通过：69 项全过 |
| 测试有效性 | 临时回退 synth.py 到修复前，单跑新增用例 | 修复前应失败 | 通过：修复前报 `'migrated' != 'manual'`，恢复后通过 |
| 全量回归 | `python -m unittest discover -s tests -q` | 全量通过 | 通过：669 项全过（基线 667 + 新增 2） |
| 重装验证 | `python scripts/sync_skills.py novel-atlas` 后 `--check`，从 skill 包入口跑 write+synthesize | skill 副本一致、手写 accept 落 manual | 通过：副本一致（指纹 5c0ed6e2d1e7）；包内 synthesize 对「补写境界」落 manual，scan 出的三境界保持 enum |
| 方案门禁 | `python -m unittest tests.test_design_docs -q` | 转 ACTIVE 后合规 | 通过：转 ACTIVE 后复跑确认 |

## 7. 决策记录

- 2026-12-14（书面自审，无需询问）：#46 无改变实现方向的待决断点——`migrate_realms.py` 已显式写 `origin: "migrated"`，synth 的 accept→migrated 兜底纯属冗余且有害，删掉即可；bug.md 本条也标「需要人工决断=否」。按建议执行。
- 2026-12-14：不追溯重写已生成的 `realms.json`，因其为可重建产物；下次 synthesize 自然更正。
