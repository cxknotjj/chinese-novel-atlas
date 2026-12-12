# 统一 catalog 的 --out 路径，保住地点布局开关，订正区域名位置文档

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-12 |
| 所属模块 | project |
| 需求来源 | bug.md #30、#13、#14；用户原话「好，修吧」 |

## 1. 原始诉求

> 好，修吧

复述需求：修 bug.md 里三条决断已定或修法无分歧、不涉及跨模块数据契约的问题。#30：`catalog.py --out` 的相对路径按书目录解析，与其它脚本的 cwd 相对不一致（决断 A：统一成 cwd）。#13：`safeCopy` 用 `attrs_safe` 整块替换 `attrs`，把 `mainStamp` / `extent` 这类布局开关一起抹掉，运行期读不到，且与读者进度无关（严重度高，修法无分歧）。#14：`web-contract.md` 对区域名位置的描述与代码及另两份文档相反（纯文档）。

## 2. 目标与边界

**目标**

- `catalog.py --out` 的相对路径与 `build.py` / `atlas_map.py` 一致，都按 cwd 解析；绝对路径不变。
- 地点带 `attrs_safe` 时，`mainStamp` 与 `extent` 仍能从运行期 `attrs` 读到，主图强制显示与区域 sizing 不受影响；剧透文本仍按 `attrs_safe` 截断。
- `web-contract.md` 的区域名位置说明与代码、`schema-spatial.md`、`map.md` 一致。
- 现有测试全部通过，新增用例覆盖前两条；skill 副本同步、重装可用。

**非目标**

- 不扩大保留字段的范围：只保留被代码当布局开关读的两个键，不做「白名单自动收集」。
- 不改 `attrs_safe` 的生成方式、抽取约定或 schema 字段。
- 不改 `atlas_map.py audit` 的规则（#12/#22 的地图层级问题另修）。
- 不改区域渲染逻辑本身（#14 只改文档，不动 `68-map-scene.js`）。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 同一套命令里两个 `--out` 语义不同 | `catalog.py:175-179` 是 `out = book / out`；`na_book.out_path()` 是 `Path(value)` 原样返回，`export.py:57` 用它 | catalog 是唯一按书目录解析的，和 SKILL.md 的「通用开关」说法冲突 |
| `mainStamp` / `extent` 在运行期读不到 | `safeCopy` 在 `template/00-foundation.js` 里 `['desc','attrs'].forEach` 整块替换；地图模型读替换后的 `p.attrs`（`50-map-model.js:362-363,842-843`） | 布局开关被剧透截断逻辑误伤 |
| 只有这两个键被当布局开关读 | `grep attrs` 全量结果里，`mainStamp`（`:843`）与 `extent`（`:362-363`）是仅有两处 | 保留范围明确，不会漏也不会滥 |
| 文档说法与代码相反 | `web-contract.md:32,36` 说底边中点、碰撞退外侧；`schema-spatial.md:125`、`map.md:76,176` 与代码（`68-map-scene.js:108-121` 取 `label_at` 或面心，放不下就隐藏）一致 | 三比一，改 `web-contract.md` |

事实与推断：改 `catalog.py` 后，SKILL.md 里 `--out catalog.md` 的示例会落到 cwd，与 `build.py` 一致；需要确认没有脚本依赖「catalog 写到书目录」这个旧行为（检索结果只有 SKILL.md 示例提到）。

## 4. 方案

### 4.1 catalog 的 --out 按 cwd 解析（#30）

- `catalog.py` 去掉 `if not out.is_absolute(): out = book / out`，`Path(args.out)` 直接用。
- SKILL.md 的 `--out` 说明保持「通用开关」；示例不变（`--out catalog.md` 现在落 cwd）。

### 4.2 safeCopy 保留布局开关（#13）

- `template/00-foundation.js` 的 `safeCopy`：替换 `attrs` 后，从**原始** `item.attrs` 里回填 `mainStamp` 与 `extent`（存在才回填）。
- 只处理这两个键，写成一个显式常量列表，注释说明「这两个是布局开关，不是剧透文本」。
- `template/50-map-model.js` 不用改：它读的 `attrs` 现在有值了。

### 4.3 订正区域名位置文档（#14）

- `web-contract.md:32,36` 改成与代码一致：区域名取 `label_at`（仅 L1）或面心；放不下（`fitsStage` 不过）就隐藏，不换位；固定标签只与势力名和同层已保留标签比较。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| catalog --out 的方向 | 改成 cwd（用户决断 A） | 与其它脚本统一，避免同一套命令两个语义 | 只写文档说明「书目录相对」：语义仍分裂 |
| 保留哪些 attrs 键 | 只 `mainStamp` + `extent` 两个显式常量 | 代码里仅这两处当布局开关读；白名单自动收集会引入猜测 | 整块保留原始 attrs：剧透文本会漏出去 |
| #14 改哪边 | 只改 `web-contract.md` | 代码 + 两份文档一致，单独一份说反了 | 改代码去贴合文档：为一份文档改渲染行为不划算 |

## 5. 影响范围、风险与回滚

- 影响：`scripts/catalog.py`、`template/00-foundation.js`、`skills/novel-atlas/references/web-contract.md`、skill 副本、`CHANGELOG.md`、版本号、新增测试；读者向文档 `SKILL.md`、`references/analyze.md`、`references/schema.md`、`WORKFLOW.md`（补 `--out` 解析口径与布局键保留，见 §7 末条）。
- 保持不变：`attrs_safe` 的生成与截断规则；区域渲染逻辑；`atlas_map.py audit`。
- 主要风险：
  - 同一次 build 里 `catalog --out` 落到 cwd，旧脚本若假设书目录相对会找不到文件 → 触发条件是外部脚本硬编码该路径；仓库内检索无此依赖。
  - 保留字段选漏 → 表现为某个布局开关仍失效 → 用「grep 全部 attrs 读取点」核对，当前只有两个。
- 回滚：单次提交，`git revert`。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元：catalog 路径 | `.venv/Scripts/python.exe -m pytest tests/test_catalog.py -q` | `--out rel.md` 落 cwd、书目录不产文件 | 通过：两个用例都改成在独立 cwd 下跑，断言文件在 cwd 且书目录没有 |
| 单元：safeCopy 保留 | `.venv/Scripts/python.exe -m pytest tests/test_layout_attrs_js.py -q` | 两键保留、剧透文本仍截断、无 attrs_safe 时原样 | 通过：3 passed（node 执行模板 JS） |
| 全量 / CI | `.venv/Scripts/python.exe -m pytest tests -q`；`-m unittest discover -s tests` | 通过 / OK | 通过：570 passed、583 subtests；Ran 556 tests，OK |
| 副本与重装 | `sync_skills.py --check`；打包解压、入口冒烟、重装包上跑 catalog `--out` | 一致、可用、落 cwd | 通过：指纹 46de81ed9411；catalog/merge/build/validate 入口 OK；重装包上 `--out probe.md` 落在 cwd |

## 7. 决策记录

- 2026-12-12：用户要求核对 bug.md 并挑可修的；核对后确认 12 条都未修完，推荐 #30/#13/#14 这一组（决断已定或修法无分歧、不涉及跨模块契约），用户答「好，修吧」。
- 2026-12-12：#30 按已有决断 A 改 catalog 为 cwd 相对；#13 只保留 `mainStamp` / `extent` 两个布局键；#14 只改 `web-contract.md`。
- 2026-12-12（补漏）：用户指出「这次修复没写文档」。核对后确认原方案只列了 `web-contract.md`，漏了读者向的三处——`SKILL.md` 与 `analyze.md` 的「`--out` 相对路径按当前目录」口径（原来只写了 `--book` 按 cwd，catalog 示例 `--out catalog.md` 落点无说明）、`schema.md` 投影章节的「布局开关在 safe 替换后保留」契约。已补：`SKILL.md` 参数表与路径段、`analyze.md` 参数总述与第 3 步示例、`WORKFLOW.md` 阶段 3 示例、`schema.md` 文本投影段（并写明新增布局键要加进 `LAYOUT_ATTR_KEYS`）。属同一变动的文档收尾，不升版本。
