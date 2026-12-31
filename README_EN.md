# Novel Atlas

**Turn a two-million-word web novel into a browsable world bible — read up to chapter 47, and the archive only shows what exists by chapter 47. No spoilers.**

[![GitHub stars](https://img.shields.io/github/stars/cxknotjj/chinese-novel-atlas?style=social)](https://github.com/cxknotjj/chinese-novel-atlas)
[![contract](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml/badge.svg)](https://github.com/cxknotjj/chinese-novel-atlas/actions/workflows/contract.yml)
[![version](https://img.shields.io/badge/version-4.55.0-A6314A)](CHANGELOG.md)
[![downloads](https://img.shields.io/github/downloads/cxknotjj/chinese-novel-atlas/total?color=8A7254)](https://github.com/cxknotjj/chinese-novel-atlas/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3D6B7D)](https://www.python.org/)
[![tests](https://img.shields.io/badge/tests-CI-5A7A5E)](tests/)
[![data](https://img.shields.io/badge/data-atlas%2F%20slices-8A7254)](skills/novel-atlas/references/schema.md)
[![MIT](https://img.shields.io/badge/license-MIT-5A7A5E)](LICENSE)
![Skills](https://img.shields.io/badge/Skills-1%20skill%2C%206%20flows-5A7A5E)

**[Live demo](https://deerfect.me/chinese-novel-atlas/demo/)** — 800 chapters of a real 7.2M-character web novel · [中文版](README.md) · [Data contract](skills/novel-atlas/references/schema.md)

Every main view has its own address (`?view=graph`, `?view=map`, …) so refresh and shared links stay put; add `?cutoff=349` to pin the reading progress too. The home view reports evidence coverage — how many entities, relations, places and foreshadowings carry chapter coordinates, and how many are paragraph-precise.

![Settings atlas: nine main views over one atlas archive](docs/screenshots/reader-home-fanren.png)

One `atlas/` archive projects into nine main views — overview, character graph, encyclopedia, gazetteer, world map, faction map, pacing, cultivation realms and foreshadowing — plus an anomalies sub-page reachable from the overview (and an optional collections view when the book declares `collections.json`). Drag the progress bar and the whole archive truncates to the chapter you've read.

### Page features at a glance

- **Overview**: ink-wash hero collage assembled only from shipped `atlas-kit` assets, evidence-coverage summary and anomaly index card; world-entry icons act as faint ink watermarks that turn crimson on hover. When an optional full-page background is enabled, the hero ink-wash is hidden so the two do not stack.
- **Character graph**: relation clusters; crimson hover/selection halo; top-N degree labels by default; legend collapsed by default; faint paper texture on the canvas.
- **Encyclopedia**: top category tabs with counts (characters / factions, items & creatures / realms / places / concepts); type line icons and first-chapter tags on cards.
- **Gazetteer**: L1–L4 hierarchy tree; detail view picks a generic illustration by level and place-name type, paired with a crimson level seal.
- **World map**: multi-layer base art plus a two-scale view (L3 landmark stamps on the main map, a detail drawer for children), in-page layout editor, PNG/SVG export.
- **Faction map**: faction × stronghold table with inline distribution bars; each row's stronghold list is collapsed by default to a «+ 据点 N 处» toggle that expands to place names and first chapters; reference cards (disputed / unassigned / relations) collapsed by default, with the pager above them.
- **Pacing**: one smoothed per-chapter tension curve with emotion-coloured points (爽 as a diamond), a per-chapter emotion ribbon, hook ticks and a hover crosshair; laid out at chapter width and pannable sideways across the whole book, with the Y axis pinned.
- **Realms**: top navigation with「角色境界轨迹 / 战斗记录」(realm trajectories / battle log); realm ladder, per-character trajectory Gantt chart and paginated battle records.
- **Foreshadowing**: chapter-number axis (1 → total chapters) marking plant, last mention and payoff positions, with hatched silence spans.
- **Collections (optional, custom extraction targets)**: when analysing a book you can name the categories you care most about (e.g. Gu worms, beasts, imperial weapons); the agent fills in extraction rules, examples, fields and enums into `collections.json` (or you pre-write `collections.request.json` with the category list). The page adds a Collections view with one tab per category, filtering by declared fields, sorting by first chapter or a field, pagination, and truncation by reading progress. Without a declaration the default fixed types stay and no Collections view is emitted.
- **Custom background image**: pass your own image with `--bg-image <path>` at build time for a full-page ink-wash backdrop (fixed layer, multiply blend at 20% opacity, right-docked 46%, full width on narrow screens, vertical framing `center 4%`); it also hides the hero ink-wash. Off by default and never bundled.
- **Progress-aware bios & life timeline (optional)**: analysis produces `out/mentions-NN.json` paragraph mentions for characters and `out/briefs-NN.json` first-appearance summaries for entities / places / concepts (merged into `entity_briefs` checkpoints), while analysis batches no longer write `desc`; optional `brief.py` rolling 50-chapter checkpoints (`pack/apply`) and character profiles (`profile-pack / profile-apply`, full `desc` plus optional 50-chapter `briefs`) build on them, and single-chapter first-appearance checkpoints are rejected by the optional step; descriptions in entities / places / concepts fall back to the latest visible life summary, entities with visible checkpoints show a life-timeline section, and books/entities without briefs stay unchanged (see `references/brief.md`).
- **Shared**: cross-view search from the top bar (characters / aliases / places / concepts / foreshadowing; future hits only reveal the unlock chapter); every conclusion links back to `chN[:pM]` source text; `?view=` / `?cutoff=` URLs are shareable; the reading `cutoff` applies to every view; 390px mobile layout; pagers sit at the bottom of paged views.

---

## Why this exists

A Chinese web serial runs 2,000+ chapters and several million characters. Characters, places, factions, plot threads and power levels are scattered across all of it. If a reader at chapter 300 wants to check "who is this person again?", the only options are scrolling back or searching — and searching spoils the ending.

Novel Atlas parses the whole book into a structured archive, then publishes it truncated to a reading cutoff.

## Why one skill, not a website

The product is **one Agent Skill** (Claude Code / Codex / any agent that reads `SKILL.md`) with six flows: analyze, ask, audit, compare, export and map. Its entry `SKILL.md` routes by intent and loads only the relevant `references/*.md`, so a simple question never drags in the whole 900-line manual. `index.html` is just the publication surface over the same data.

- **Every claim carries a source coordinate.** People, places, relations, plot threads and map nodes all reference `chN:pM`. Inferences without textual evidence are not written into the archive.
- **One dataset, many outputs.** Single-file settings atlas, map, setting compendium, character table, cross-book metrics.
- **Reader-facing, spoiler-free.** A `cutoff_ch` truncates characters, relations, plot threads and map layers to your reading progress.
- **Maps aren't stickers.** Hand-drawn webp base art composited with code/SVG variable layers.
- **Two-scale maps.** The main map keeps only landmark stamps, with regions sized by their landmarks rather than by artwork; click a landmark that has children to open a pixel-field detail drawer that splits it into its direct sub-places.

## Install

```bash
npx skills add cxknotjj/chinese-novel-atlas -y -g
```

The skill is **self-contained**: `novel-atlas` ships with `scripts/`, `template/` and `references/` inside it. All six flows share one copy of the CLI and viewer template, so there is nothing to clone.

The `map` flow is vendored too: flat assets and `atlas-kit/manifest.json` ship with the skill, so `atlas_map.py` works with the skill directory as project root.

### Upgrade and cleanup

- Upgrade by re-running `npx skills add cxknotjj/chinese-novel-atlas -y -g`.
- Keep only one installation: if an older marketplace/plugin copy exists (for example `~/.workbuddy/skills/webnovel-world-atlas/`) alongside a manually unzipped `novel-atlas/`, their trigger words overlap and commands may resolve to the old copy. Remove the old directory or uninstall the old plugin first.
- Manual installs should use the latest Release asset `novel-atlas-<version>.zip` (top-level directory `novel-atlas/`); a repo-root `novel-atlas.zip` is only a local build leftover and is not distributed.
- When older release notes disagree with this README, the current README and `VERSION` win. The skill directory is `novel-atlas`; the `name` in `SKILL.md` is the platform asset name `webnovel-world-atlas`.

## Quick start

```bash
# 1. split into chapters (pure text processing, no LLM)
python scripts/chunk.py --book "output/mybook" --src "path/to/novel.txt"
# realm ladder first, once for the whole book: every batch's power_history needs the same realm ids
python scripts/realms.py --book "output/mybook" write

# 2. extraction: the running agent reads 10-chapter batches and writes out/batch-XX.json
#    (no API key, no external client)

# 3. merge, track mentions, fill place levels, validate, build
python scripts/merge.py --book "output/mybook" --genre xianxia --platform qidian
python scripts/mentions.py --book "output/mybook" apply
python scripts/places.py --book "output/mybook" write   # place level/branch/type are not produced by merge
python scripts/validate.py --book "output/mybook"
python scripts/places.py --book "output/mybook" check   # hard gate before rendering
python scripts/build.py --book "output/mybook"
# optional full-page ink-wash background (off by default; image supplied by the user)
python scripts/build.py --book "output/mybook" --bg-image "path/to/art.jpg"
```

For long books (100+ chapters), split the batches across 4–8 sub-agents in parallel: the parent only dispatches, validates each batch, and runs the final merge. Output is identical to serial extraction, just faster — rules in `skills/novel-atlas/references/analyze.md`, step 2.

Point your agent at `skills/novel-atlas/` (or read its `SKILL.md` directly). No server, no external model calls at render time.

Cost reference: 720k characters (500 chapters) costs about ¥5 / $0.7 of model usage.

Time reference (measured):

| Item | Measurement |
|---|---|
| Batch size | 10 chapters (~30k Chinese characters) |
| Model / thinking effort | DeepSeek-V4.1-Flash / max |
| Extraction time per batch | 5–8 minutes (4 batches: 299–488 s, mean ~6 min) |
| Other Python scripts | Seconds |

Changing the model or thinking effort changes the timing noticeably.

## Design decisions worth arguing about

**Foreshadowing staleness is measured by silence, not by age.**
A thread planted at chapter 7 and still referenced at chapter 196 is being deliberately maintained — don't warn. A thread planted at chapter 20 and never mentioned after chapter 73 is the real problem. On the same book, judging by plant-chapter span flagged 37 overdue threads; judging by silence flagged 23, and the remaining ones were genuinely abandoned.

**Cultivation realms must be defined globally, never per batch.**
Extracting in batches of 10 chapters means each batch numbers realms independently. In practice this produced "Foundation Establishment" ranked as the *lowest* realm and an entirely empty power-history table across 105 entities. The fix: full-text scan → authoritative `realms.json` → merge-time injection.

**Every anomaly is a candidate, not a verdict.**
"Dead character reappears" might be a flashback. The tool surfaces evidence and lets the author mark it confirmed or false-positive.

## What this is not

- **Not GIS.** Maps are schematic; node positions may be randomized from containment, and carry no geographic coordinates, scale bars or real coastlines.
- **Not a SaaS.** Local by default. Manuscripts are never uploaded or used for training.
- **Not for short fiction.** The value comes from scale — 100+ chapters, 100+ characters.

## Limitations

- Entity extraction quality drops on classical/literary Chinese.
- Alias resolution degrades past ~500 characters.
- ~20% of plot threads lack a usable keyword, so their staleness falls back to plant-chapter distance (conservative).

## Acknowledgments

Chapter splitting rules and the parsing flow are adapted from the open-source reader [legado](https://github.com/gedoor/legado) (`txtTocRule` rule table and the parse logic in `TextFile.kt`).

## License

MIT. See [LICENSE](LICENSE).
