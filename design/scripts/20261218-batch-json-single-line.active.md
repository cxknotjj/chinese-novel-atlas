# 批次 JSON 单行输出：模板、派发要求与契约测试

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-18 |
| 所属模块 | scripts |
| 需求来源 | 用户原话（feature #2「压缩每批输出 token」低风险项） |

## 1. 原始诉求

> **2. 压缩每批输出 token**中等，直接按比例省时间。输出 1.8 万字约 1.2–1.5 万 token，`desc`、`desc_safe`、`attrs`、`attrs_safe`、`attrs_by_ch`、`chapters` 摘要占大头改 `batch_template`/schema/ 校验 / 文档 + 测试，属真改动；可先做低风险项：desc 本身不含剧透时不要求 `desc_safe` 重复写，摘要和 hook 字数上限收紧，JSON 不缩进输出

用户随后确认：只对「JSON 不缩进输出」这一项立方案。同提案的另两项已按实测数据否决（见决策记录）：`desc_safe` 是独立重写的短文本而非 `desc` 的重复（`desc==desc_safe` 仅 1/450），砍掉会让 382/450 个 `first_ch>1` 的实体在进度投影时降级为 `unbounded`；`summary`/`hook` 上限从未触顶（均值 52/10 字，上限 80/30）。

## 2. 目标与边界

**目标**

- `scripts/batch_template.md` 明确要求批次 JSON **单行输出**（不缩进、不换行），并把模板里的输出结构示例压成单行，使示例与指令一致。
- `skills/novel-atlas/references/analyze.md` 的「prompt 必须自包含」清单补上输出格式要求，父 agent 派发时必带。
- `tests/test_batch_input_docs.py` 增加文档契约测试：模板含单行要求、模板 JSON 示例块 `json.loads` 可解析且块内无换行、`analyze.md` 派发清单含单行要求。
- 不变量：批次 JSON 的字段契约（`contracts.py`）、`lint_batch.py` / `merge.py` / `validate.py` 的行为与错误码、历史批次与已合并 atlas 全部不变。

**非目标**

- 不改字段集，不砍 `desc_safe` / `attrs_safe` 等安全层字段。
- 不改 `chapters[].summary` / `hook` 的字数上限。
- 不做脚本后处理压缩或自动重写批次文件：生成时 token 已经花掉，事后压平只省磁盘、不省生成成本。
- 不改 `lint_batch.py` 的校验规则，不加新错误码或 warning。
- 不改历史批次文件、`chapters/`、`chapters-batch/` 与 `catalog.py`。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 历史批次 JSON 有缩进开销 | 复测 20 批：缩进字符占 35.7%（34.3–37.1%）；复测2 20 批：15.7%（13.8–27.7%）。口径 `len(raw) − len(json.dumps(json.loads(raw), separators=(',',':')))` | 缩进是真实输出开销，但比例随 agent/模型行为漂移 |
| 模板没有单行约束，示例反而示范缩进 | `scripts/batch_template.md:5` 只写「只写一个 JSON 对象到 `out/batch-XX.json`」；第 65–89 行的 ```json 示例是 23 行缩进 JSON | 无正向指令，示例与期望格式相反 |
| 消费端不关心格式 | `lint_batch.py` / `merge.py` 均以 `json.loads` 读取；`.tmp/ab-minify` 4 份单行批次全部 `json.loads` 通过、`lint_batch` 0 error | 格式属纯存储层，改格式不改任何契约 |
| A/B 无区分力 | `.tmp/ab-minify` 中 A（原模板）与 B（单行模板 + 压平示例）落盘均 0% 缩进：共享 prompt 含「JSON 是否为单行」污染了 A 组，且子 agent 为通用 agent（默认不缩进），与生产 `s_000*` 调度 agent 不同类 | 不能引用该 A/B 证明「指令有效」或「指令无效」 |
| 同一模板两轮缩进差一倍多 | `git diff eec454e..HEAD -- scripts/batch_template.md` 为空，模板未变 | 格式由 agent 行为主导，指令效果需在下一轮真实复测中观察 |
| 收益上限 | 若生产端做到零缩进，按复测2 的 15.7% 字符折算约 4–5% 输出 token/批（BPE 对纯空白约 3–4 字符/token） | 上限明确；下限可能为 0 |

事实与推断：模板/派发指令对生产 `s_000*` agent 是否有效，现有 A/B 无法回答；本方案以「改动成本一次文档编辑、零契约风险」立项，效果验证放在下一轮真实复测的缩进比例对比。

## 4. 方案

只改模板与文档，不动任何代码路径：

1. `scripts/batch_template.md` 第 5 行改为：「只写一个**单行** JSON 对象到 `out/batch-XX.json`：不要解释、不要 Markdown 代码块、不要前后缀、不要缩进、不要换行、不要多余空白（下面的输出结构示例已压成单行，勿照抄换行）。」
2. 同文件第 65–89 行的输出结构示例压成单行：用 `json.dumps(示例, ensure_ascii=False, separators=(",", ":"))` 重新序列化（1,683 → 1,584 字符），代码块前加一句「（单行示例：实际输出也必须是一行，不要缩进、不要换行。）」。示例仍是合法 JSON；模板 12,518 → 12,632 字节（新增说明抵消了压平的节省，仍在测试上限 13,000 内）。
3. `skills/novel-atlas/references/analyze.md` 第 212 行「prompt 必须自包含」清单补「单行 JSON 输出要求（不缩进、不换行）」。
4. `tests/test_batch_input_docs.py` 增加文档契约测试：模板含单行要求关键词、模板 ```json 示例块 `json.loads` 成功且块内无换行、`analyze.md` 的「prompt 必须自包含」行含单行要求。
5. 同步与发布：`python scripts/sync_skills.py` 更新 `skills/novel-atlas/scripts/batch_template.md` 副本与 `_VENDORED.md` 指纹；按 AGENTS.md 升版本（`VERSION`、`CHANGELOG.md` 最新一节、`python scripts/sync_version.py --write` 后 `--check`）。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 执行手段 | 只改模板与派发文档（+契约测试） | 省的是生成 token，只有 prompt 侧指令能影响生成；零契约风险 | lint 加 warning（事后告警不省当批，且要新错误码）；脚本压平写回（生成已花 token，只省磁盘） |
| 模板示例 | 压平成单行 | 指令与示例一致，避免「示例示范缩进」的反向信号 | 保留多行示例 + 说明（模板更可读但信号矛盾） |
| 派发清单 | `analyze.md` 的 prompt 自包含清单补一句 | 父 agent 构造 prompt 时必带，子 agent 不读模板也能看到 | 只改模板 |
| 版本 | 升 4.16.0 + CHANGELOG | skill 分发物内容变化，按 AGENTS.md 同步版本 | 不升版本（不属小 bug 修复豁免） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/batch_template.md`、`skills/novel-atlas/references/analyze.md`、`skills/novel-atlas/scripts/batch_template.md`（sync 生成）、`skills/novel-atlas/_VENDORED.md`、`tests/test_batch_input_docs.py`、`VERSION`、`CHANGELOG.md`。
- 保持不变：批次 JSON 字段契约（`contracts.py`）、`lint_batch.py` / `merge.py` / `validate.py` 行为与错误码、历史批次、`chapters/` 与 `chapters-batch/`、`catalog.py`。
- 主要风险：
  - 指令对生产 agent 无效 → 收益 0 → 下一轮复测对比缩进比例发现；无副作用，接受。
  - 单行示例降低模板可读性 → 模板面向 agent；人排查可 `json.tool` 格式化；可接受。
  - 模板占位符或体积被破坏 → 既有 `test_template_is_trimmed`（≤13,000 字节、9 个占位符）与新增示例单行断言兜底。
  - `.wip.md` 在 master 上不能进 git 索引 → 验证完成转 `.active.md` 后再提交。
- 回滚：回滚单个提交即可；无数据迁移。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_batch_input_docs tests.test_design_docs -v` | 新断言先红后绿；模板示例单行可解析 | 通过：`test_batch_input_docs` 8 tests OK、`test_design_docs` 25 tests OK；对 HEAD 旧模板验证新断言为红（第 5 行无「单行」「不要缩进」、示例含换行），改后全绿 |
| 全量测试 | `python -m unittest discover -s tests` | 全绿 | 通过：829 tests OK（97.3 s，exit 0） |
| 真实书回归 | 用 `.tmp/ab-minify/bookB/out/batch-17.json`（单行）与 `output/蛊真人-200章-复测2/out/batch-17.json`（缩进）分别跑 `lint_batch.py --batch batch-17` | 两种格式均 0 error，行为不变 | 通过：两者均「错误 0 · 警告 0」、exit 0 |
| 同步 / 版本 | `python scripts/sync_skills.py --check && python scripts/sync_version.py --check && python scripts/release_check.py` | 副本一致、版本一致 | 通过：skill 指纹 9019d50a9910 一致；版本 4.16.0 一致；`release_check.py`「OK 发布前检查通过（4.16.0）」 |
| 重装验证 | `python scripts/pack_skill.py --out .tmp/release/novel-atlas-check.zip` 解压检查包内 `batch_template.md` | 包内模板含单行要求、示例为单行 | 通过：145 文件 / 1.82 MB；包内模板第 5 行含「单行」「不要缩进」，示例单行且 `json.loads` 成功 |

## 7. 决策记录

- 2026-12-18：创建 WIP。来源为 feature #2 提案的低风险项；同提案另两项（`desc_safe` 可选、摘要/hook 收紧）按实测否决：`desc==desc_safe` 仅 1/450、safe 是独立短文本（desc 均 43 字 / safe 均 13 字），砍掉会使 382/450 个 `first_ch>1` 的实体投影降级；summary 均值 52 / max 78（上限 80）、hook 均值 10 / max 17（上限 30），上限未触顶。
- 2026-12-18：`.tmp/ab-minify` 的 A/B 无区分力（共享 prompt 含「是否单行」污染 A 组 + 通用 agent 默认零缩进），不作为收益证据；收益按复测2 实测缩进比例 15.7% 字符（约 4–5% token）记为上限。
- 2026-12-18：grill 确认三项——① 执行范围只到「模板 + 派发文档 + 契约测试」，不加 lint warning、不做脚本压平写回（省的是生成 token，事后处理不省）；② 模板输出结构示例压平成单行；③ 本次一并升 4.16.0 + CHANGELOG，按 AGENTS.md 走 sync_version / sync_skills。
- 2026-12-18（实施偏离）：示例前说明句落为「（单行示例：实际输出也必须是一行，不要缩进、不要换行。）」；模板实际 12,632 字节（压平示例省 99 字符、新增两处说明略增，仍 ≤13,000 上限）；`analyze.md` 措辞为「单行 JSON 输出要求（不缩进、不换行）」。
- 2026-12-18（结案）：全部验证通过，方案转 ACTIVE。
