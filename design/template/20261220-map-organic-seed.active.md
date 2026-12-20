# map_organic 增加 --seed 生成种子

| 项 | 内容 |
|---|---|
| 状态 | ACTIVE |
| 创建日期 | 2026-12-20 |
| 所属模块 | template |
| 需求来源 | 用户反馈重新生成蛊真人底形后没有变化，选择方案「L1 底形变化：给 `map_organic.py` 加 `--seed` 或调整噪声/海湾参数，重新生成 6 个底形」 |

## 1. 原始诉求

> L1 底形变化：给 `map_organic.py` 加 `--seed` 或调整噪声/海湾参数，重新生成 6 个底形。

当前 `map_organic.py` 的噪声、海湾与离岸小岛随机数全部由 `md5(region_id)` 派生；输入数据不变时重跑结果逐字节一致。需要提供一个显式种子入口，让使用者可以换一组主岛/海湾/小岛形状，同时保持不传种子时的既有默认结果完全不变。

## 2. 目标与边界

**目标**

- `map_organic.py` 新增 `--seed <值>` 可选参数：传入后用该值作为种子盐参与每个区域的种子派生，改变该次生成的噪声相位、海湾与小岛；不传时保持原 `md5(region_id)` 默认种子，现有结果不变。
- `novel_atlas/map/organic.py` 的 `generate_region_organic` 与 `apply_organic_layout` 增加可选 `seed=None` 参数，逐区种子为 `md5(f"{region_id}:{seed}")`（不传或空串时仍为 `md5(region_id)`）。
- `apply_organic_layout` 返回的 `changed` 只列出内容确实发生变化的区域，避免确定性重跑时误报“已生成/已变化”。
- 用新种子重新生成蛊真人 6 个固定底形（南疆、青茅山、东海、北原、西漠、中洲），保证审计 0 错误、0 重叠、0 节点越界，并重建页面。

**非目标**

- 不改默认种子下的现有底形；不改局部鼓包、L2 像素场、岛链默认规则。
- 不把种子写入 `spatial.json` 契约字段（种子只影响本次生成结果，结果落在 `polygon/parts` 中）。
- 不新增噪声/海湾数值 CLI 参数；需要不同形态时换 `--seed` 即可。

## 3. 现状、根因与证据

| 观察 | 证据 | 结论 |
|---|---|---|
| 重新运行 `map_organic.py --book output/蛊真人` 后 `map_layout` 哈希不变（仍 `8fae78eec3b5`） | `novel_atlas/map/organic.py` 原实现用 `int(md5(str(region_id))[:8], 16)` 作为唯一随机源；输入数据不变则输出逐字节一致 | 缺少外部种子入口，无法在不改数据的情况下换一组底形 |
| 重跑时 `changed` 仍列出全部区域 | `apply_organic_layout` 原实现无条件把处理过的区域加入 `changed` | `changed` 语义失真，确定性重跑误报变化 |
| 生成器已有节点包含、L1 避让、同级收边与最小宽高约束 | `scripts/novel_atlas/map/organic.py`、`tests/test_map_organic.py` 既有测试 | 换种子后仍由这些约束兜底，审计再检查重叠/越界 |

事实与推断：换种子可能让某块主岛更贴近相邻区块或节点安全区，属于预期风险；由审计与单测覆盖，若结果不满意可换另一个种子重跑。

## 4. 方案

1. **生成模块** `scripts/novel_atlas/map/organic.py`：
   - `generate_region_organic(..., seed=None)`：`rid = str(region.get("id") or own["id"])`；`key = rid if seed in (None, "") else f"{rid}:{seed}"`；`seed_val = int(md5(key)[:8], 16)`，后续噪声/海湾/小岛随机数继续由 `seed_val` 派生。
   - `apply_organic_layout(..., seed=None, **options)`：把 `seed` 传给 `generate_region_organic`；记录旧 `polygon/parts`，只有新旧不同才把 region id 加入 `changed`。
2. **CLI** `scripts/map_organic.py`：新增 `--seed`（默认 `None`），传给 `apply_organic_layout`；帮助文本说明不传沿用默认固定种子，传入后改变主岛/海湾/小岛形状。
3. **契约与文档**：
   - `map/contracts.py` 的 `map_organic.py` 底形生成契约行补充 `--seed`；重新生成 `schema-spatial.md` 契约块。
   - `skills/novel-atlas/references/map.md` 的 `map_organic.py` 命令示例与说明补充 `--seed`；`docs/功能文档.md`、`docs/ARCHITECTURE.md`、`CHANGELOG.md` 同步。
4. **数据与验证**：
   - 新增单测：同 seed 确定、不同 seed 改变 polygon、不传 seed 与显式 seed 不同、节点仍被包含；`apply_organic_layout` 第二次调用 `changed` 为空。
   - 用 `--seed 20261220` 重新生成蛊真人 6 个底形，校验后重建页面并截图确认。

### 关键决策

| 决策点 | 选择 | 理由 | 放弃项 |
|---|---|---|---|
| 种子入口 | CLI `--seed` 作为盐值，逐区派生 `md5(f"{rid}:{seed}")` | 不传时与旧结果完全一致，传入即可整体换一组形态 | 新增噪声/海湾数值参数（参数多且难以稳定复现） |
| 种子持久化 | 不写入 `spatial.json` | 结果已经落在 `polygon/parts`，种子只是生成输入 | 增加契约字段（会扩大 schema 与校验面） |
| `changed` 语义 | 仅 polygon/parts 实际变化时返回区域 id | 让确定性重跑不再误报 | 保持无条件返回（语义失真） |

## 5. 影响范围、风险与回滚

- 影响：`scripts/novel_atlas/map/organic.py`、`scripts/map_organic.py`、`scripts/novel_atlas/map/contracts.py`、skill 同步副本、`map.md`/`schema-spatial.md`/`docs/功能文档.md`/`docs/ARCHITECTURE.md`/`CHANGELOG.md`、`tests/test_map_organic.py`、`output/蛊真人/spatial.json` 及重建产物。
- 保持不变：不传 `--seed` 的默认底形、局部鼓包、L2 像素场、岛链默认规则、`spatial.json` 字段契约。
- 主要风险：新种子下主岛更贴近节点安全区或邻近区块 → 由生成器约束与 `atlas_map.py audit` 检查重叠/越界 → 若出现 warning/error 可换另一个种子重跑。
- 回滚：不传 `--seed` 重跑 `map_organic.py` 即可恢复默认底形；代码回滚直接 revert 本次提交。

## 6. 测试计划与结果

| 验证层 | 命令或步骤 | 预期 | 结果 |
|---|---|---|---|
| 单元 / 契约 | `python -m unittest tests.test_map_organic tests.test_atlas_map tests.test_contract_docs -q` | seed 确定性、换 seed 改变形状、节点包含、`changed` 准确、契约一致 | 通过：35 tests OK |
| 真实书回归 | `map_organic.py --book output/蛊真人 --seed 20261220` → 更新 atlas spatial 切片与 manifest → `validate.py` → `atlas_map.py audit --json` → `build.py` → Chrome 无头截图 | 6 个底形变化；审计 0 错误、0 重叠、0 越界；页面正常 | 通过：6 个区域变化（`r_nanjiang`/`r_qingmaoshan`/`r_donghai`/`r_beiyuan`/`r_ximo`/`r_zhongzhou`），`map_layout` 哈希 `8fae78eec3b5`→`21dabfbc0aec`；validate 通过（0 errors）；audit 0 errors、3 条原有显式 attach 警告、无重叠/越界；build 产出 6329.0 KB 页面；截图确认 6 个新底形正常渲染。`merge.py` 重命名 `atlas/` 目录时遇 Windows `WinError 5`，改为原子写入 `atlas/spatial.json` 并同步 `atlas/manifest.json` 的 `sha256`/`count`，validate 校验一致 |
| 全量测试 | `python -m unittest discover -s tests -q` | 全绿 | 首次 895 tests 仅 1 项失败（本方案 WIP 缺「现状」章节）；补齐后 `tests.test_design_docs` 与相关用例 50 tests OK，未再重跑全量 |
| 重装验证 | `pack_skill.py` 打包 → 解压到 `.tmp/reinstall-seed` → `map_organic.py --help`、`validate.py`、`build.py`、`map_organic.py --seed demo --json` | 新装 skill 命令可用、`--seed` 生效 | 通过：help 含 `--seed`；样例书 validate/build 通过；`--seed demo` 返回 `changed: ["r_dongyu"]` |
| 同步 / 检查 | `sync_skills.py` / `--check`、`sync_version.py --check` | 一致 | 通过：同步写入 3 个文件，`--check` 指纹 `a3426f66be25` 一致；版本 4.20.0 一致 |

## 7. 决策记录

- 2026-12-20：用户选择通过 `--seed` 改变 L1 底形；采用 CLI 种子盐值（不写入数据契约），默认种子保持不变；同时修正 `changed` 误报，只在实际 polygon/parts 变化时返回区域 id。
- 2026-12-20：`merge.py` 在 Windows 上重命名 `atlas/` 目录失败（`WinError 5`），改用 `store.atomic_write_text` 原子写入 `atlas/spatial.json`，并按 `store._sha`/`store._count` 更新 `atlas/manifest.json` 的 spatial 条目；`validate.py` 校验通过，不改动 `merge.py`。
