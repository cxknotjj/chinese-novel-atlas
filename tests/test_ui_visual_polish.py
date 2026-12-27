"""首页/侧栏与第二批视图级美化的结构契约（2026-12-18）。

覆盖：hero 用 atlas-kit 内联素材拼贴；世界入口图标恢复为右侧淡水印；侧栏
底部 Star/反馈保持原版（细金线图标钮方案已按用户要求回滚）；图谱朱砂光环 +
默认 TopN 标签 + 桌面图例折叠 + 画布纸纹；节奏逐章张力折线/情绪散点/情绪带/钩子/十字线；
伏笔章号轴；地点详情插画与地理类型印；百科类型图标 + 首现章签；版图据点分布条。

结构断言同时检查仓库源（template/）与 vendored 副本（skills/novel-atlas/template/），
以及构建出的 demo 页面。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from novel_atlas.export.assets import load_css_source as _load_css

TEMPLATE_BASES = ("template", "skills/novel-atlas/template")


def read_css(base):
    return _load_css(Path(base) / "viewer.html")


def module_js(base: Path, name: str) -> str:
    path = base / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (base / "viewer.js").read_text(encoding="utf-8")


class VisualPolishStructureTest(unittest.TestCase):
    def _assert_base(self, base: Path, label: str) -> None:
        html = (base / "viewer.html").read_text(encoding="utf-8")
        css = read_css(base)
        foundation = module_js(base, "00-foundation.js")
        graph = module_js(base, "10-graph.js")
        interaction = module_js(base, "20-graph-interaction.js")
        views = module_js(base, "30-views.js")
        wiki_geo = module_js(base, "40-wiki-geo.js")
        analysis = module_js(base, "80-analysis.js")
        boot = module_js(base, "90-search-boot.js")

        # 共享素材取值：只认 FULL_D._assets 的通用 id
        self.assertIn("function atlasAssetSrc(id)", foundation,
                      f"{label} 缺少 atlasAssetSrc")
        self.assertIn("FULL_D._assets", foundation,
                      f"{label} atlasAssetSrc 未读 FULL_D._assets")

        # hero：不再手绘渐变山形，改由 renderHeroArt 拼贴水墨素材
        self.assertNotIn('id="hx-far"', html, f"{label} hero 仍残留渐变山形 SVG")
        self.assertIn('<div class="hero-art" aria-hidden="true"></div>', html,
                      f"{label} hero-art 未清空为空容器")
        self.assertIn("function renderHeroArt(host)", views, f"{label} 缺少 renderHeroArt")
        for aid in ("ui_paper_ornate", "water_cloud_01", "terrain_far_02", "terrain_ridge_01"):
            self.assertIn(f"'{aid}'", views, f"{label} hero 拼贴未引用素材 {aid}")
        self.assertIn("renderHeroArt(home.querySelector('.hero-art'))", views,
                      f"{label} renderHome 未调用 renderHeroArt")

        # 世界入口：图标恢复为右侧水印（无框无底，悬停朱砂）
        self.assertNotIn("  #home .home-entries .he-ic { display: none; }", css,
                         f"{label} 世界入口图标仍被隐藏")
        self.assertRegex(css, r"#home \.home-entries \.he-ic \{[^}]*right: 14px",
                         f"{label} 入口图标没有回到右侧水印位")
        self.assertRegex(css, r"#home \.home-entries \.he-ic \{[^}]*background: none",
                         f"{label} 入口图标仍有底色")
        self.assertRegex(css, r"#home \.home-entries \.home-card:hover \.he-ic \{[^}]*var\(--crimson\)",
                         f"{label} 入口图标悬停未变朱砂")

        # 侧栏底部：按用户要求恢复原版 Star（GitHub 图标）/ 反馈按钮与手机端金色药丸
        self.assertNotIn('class="fb-ic"', html, f"{label} 仍残留新版反馈图标")
        self.assertNotIn('id="i-feedback"', html, f"{label} 仍残留新版反馈图标 symbol")
        self.assertIn('<svg class="fb-gh-icon"', html, f"{label} 反馈按钮缺少原版 GitHub 图标")
        if (base / "80-theme-core.css").exists():
            core = (base / "80-theme-core.css").read_text(encoding="utf-8")
            self.assertIn(".rail-gh {", core, f"{label} 原版 Star 样式未恢复")
            self.assertIn(".rail-fb {", core, f"{label} 原版反馈样式未恢复")
            footer = (base / "99-shell-footer.css").read_text(encoding="utf-8")
            self.assertIn("linear-gradient(180deg, #EAC884, #D2A355)", footer,
                          f"{label} 手机端反馈金色药丸未恢复")
            # 反馈浮层：背景图功能把 .rail / #readerBar 都设成 z-index:1，打开时必须抬升侧栏，
            # 否则浮层被进度条与正文压住叠字（手机端与桌面端都会）
            self.assertRegex(footer, r"\.rail\.fb-open \{[^}]*z-index: 14",
                             f"{label} 反馈浮层未抬升侧栏 z-index")
            self.assertIn("feedbackRail.classList.toggle('fb-open', open)", boot,
                          f"{label} 反馈开关未切换 .rail.fb-open")
        else:
            self.assertIn(".rail-gh {", css, f"{label} 原版 Star 样式未恢复")

        # 图谱：朱砂光环、悬停重绘、TopN 标签、图例默认收起、纸纹
        self.assertIn("withAlpha(CSS_VARS.crimson", graph, f"{label} 图谱节点未用朱砂光环")
        self.assertIn("function setGraphHover(id, link)", interaction,
                      f"{label} 缺少悬停重绘入口")
        self.assertIn("const topLabels = new Set();", graph, f"{label} 缺少 TopN 标签集合")
        self.assertIn("topLabels.has(n.id)", graph, f"{label} 标签条件未接 TopN")
        self.assertIn("#legend:not(.mobile-open) { display: none; }", css,
                      f"{label} 图例未默认收起")
        self.assertIn('class="graph-paper"', html, f"{label} 缺少画布纸纹层")
        self.assertIn("atlasAssetSrc('ui_paper_ornate')", boot, f"{label} 画布纸纹未取素材")
        # 云纹框九宫格：不得再用 cover 裁掉框线，角块按容器高度等比缩放（参数同地图九宫格）
        paper_block = re.search(r"#stage \.graph-paper \{[^}]*\}", css)
        self.assertIsNotNone(paper_block, f"{label} 缺少画布云纹框样式")
        paper_css = paper_block.group(0)
        self.assertIn("container-type: size", css, f"{label} 缺少尺寸容器，角块无法按高度等比缩放")
        self.assertIn("border-image-slice: 26% 17% fill", paper_css, f"{label} 云纹框未做九宫格切块")
        self.assertIn("border-image-repeat: stretch", paper_css, f"{label} 九宫格边/中段未拉伸")
        self.assertIn("border-width: min(26cqh, 25.81cqw) min(30.22cqh, 30cqw)", paper_css,
                      f"{label} 云纹框角块尺寸未按高度等比缩放并限制不超过 30% 宽")
        self.assertNotIn("background-size: cover", paper_css, f"{label} 云纹框仍被 cover 裁切")
        self.assertIn("graphPaper.style.borderImageSource", boot, f"{label} 云纹框未走 border-image")
        self.assertRegex(css, r"\.legend-toggle \{[^}]*display: inline-flex",
                         f"{label} 图例按钮桌面仍不可见")

        # 节奏：单条逐章张力折线 + 爽点/钩子 + 十字线（不再叠 20 章均值线）
        self.assertNotIn("rhythmMean", analysis, f"{label} 仍残留 20 章均值逻辑")
        self.assertNotIn('class="rh-mean"', analysis, f"{label} 仍残留均值折线")
        self.assertNotIn("rl-mean", analysis, f"{label} 图例仍残留均值项")
        self.assertIn('class="rh-shuang"', analysis, f"{label} 缺少爽点标记")
        self.assertIn('class="rh-hooks"', analysis, f"{label} 缺少钩子刻度")
        self.assertIn('class="rh-dot"', analysis, f"{label} 缺少情绪散点")
        self.assertIn('class="rh-band"', analysis, f"{label} 缺少逐章情绪带")
        self.assertIn('fill-opacity="0.9"', analysis, f"{label} 情绪散点透明度仍过低，颜色会糊掉")
        self.assertIn("emo !== '平'", analysis, f"{label} 未过滤「平」散点灰噪点")
        self.assertIn("emo === '爽'", analysis, f"{label} 未让爽点用菱形")
        self.assertIn("['rl-band', '逐章情绪带']", analysis, f"{label} 图例缺少逐章情绪带")
        self.assertNotIn("'爽点']", analysis, f"{label} 图例仍有重复的「爽点」项")
        # 滚动曲线：逐章折线、横向滚动、固定 Y 轴、滚动提示、悬停同时给均值
        self.assertIn('class="rh-raw"', analysis, f"{label} 缺少逐章张力折线")
        self.assertIn("['rl-raw', '逐章张力']", analysis, f"{label} 图例缺少逐章张力")
        self.assertIn("const rawArea", analysis, f"{label} 缺少逐章折线下方面积")
        self.assertIn("function rhythmSmoothPath(xs, ys)", analysis, f"{label} 缺少保单调平滑插值")
        self.assertIn("rhythmSmoothPath(rawXs, rawYs)", analysis, f"{label} 张力曲线未走平滑路径")
        self.assertEqual(analysis.count("class=\"rh-raw\""), 1, f"{label} 逐章折线应唯一")
        self.assertIn("const perCh = compact ? 6 : 7;", analysis, f"{label} 曲线未按章宽拉宽")
        self.assertIn('class="rh-scroll"', analysis, f"{label} 缺少横向滚动区")
        self.assertIn('class="rh-yaxis"', analysis, f"{label} 缺少固定 Y 刻度")
        self.assertIn("rh-scroll-hint", analysis, f"{label} 缺少滚动提示")
        self.assertIn("scroller.scrollLeft = rhythmScrollX", analysis, f"{label} 未保留滚动位置")
        self.assertIn("按住左右拖动查看全书", analysis, f"{label} 缺少拖动提示")
        self.assertIn("scroller.setPointerCapture(e.pointerId)", analysis, f"{label} 未接入指针拖动")
        self.assertIn("scroller.scrollLeft = startLeft - dx", analysis, f"{label} 未按拖动距离平移")
        self.assertIn("scroller.classList.add('is-dragging')", analysis, f"{label} 缺少拖动中状态")
        self.assertIn("#rhythm .rhythm-wrap .rh-scroll {", css, f"{label} 缺少滚动区样式")
        self.assertIn("cursor: grab;", css, f"{label} 滚动区缺少 grab 光标")
        self.assertIn(".rh-scroll.is-dragging { cursor: grabbing; }", css, f"{label} 缺少拖动中 grabbing 光标")
        self.assertIn("rhythmXTicks", analysis, f"{label} 缺少多档章号刻度")
        self.assertIn("#rhythm .rhythm-wrap .rh-scroll", css, f"{label} 缺少横向滚动样式")
        self.assertIn("overflow-x: auto", re.search(r"#rhythm \.rhythm-wrap \.rh-scroll \{[^}]*\}", css).group(0),
                      f"{label} 滚动区未设置横向滚动")
        self.assertIn('class="rh-cross"', analysis, f"{label} 缺少悬停十字线")
        self.assertIn("function bindRhythmChart(wrap)", analysis, f"{label} 缺少十字线绑定")
        self.assertIn("bindRhythmChart(rhythmWrap)", analysis, f"{label} 未调用十字线绑定")

        # 伏笔：章号轴与标记
        self.assertIn('class="fs-axis-note"', html, f"{label} 缺少章号轴说明")
        self.assertIn("const totalCh = Math.max(", analysis, f"{label} 缺总章数轴长")
        for tick in ("plant", "last", "payoff"):
            self.assertIn(f"addTick('{tick}'", analysis, f"{label} 缺少 {tick} 标记")
        self.assertIn(".fs-bar .fs-tick.payoff", css, f"{label} 缺少回收菱形标记样式")

        # 地点志 / 百科 / 版图
        self.assertIn("function geoArtAsset(p)", wiki_geo, f"{label} 缺少地点插画映射")
        self.assertIn("atlasAssetSrc(geoArtAsset(p))", wiki_geo, f"{label} 地点插画未用素材")
        self.assertIn('class="geo-art"', html, f"{label} 缺少地点插画容器")
        self.assertIn("function wikiTypeIcon(kind)", wiki_geo, f"{label} 缺少百科类型图标")
        self.assertIn('class="wk-ic"', html, f"{label} 缺少百科左侧图标位")
        self.assertIn("chTag.className = 'wk-ch'", wiki_geo, f"{label} 缺少首现章签")
        self.assertIn('class="power-meter"', html, f"{label} 缺少版图分布条")
        self.assertIn("const maxPlaces = Math.max(1", analysis, f"{label} 缺少据点最大值")
        self.assertIn("meter.querySelector('.pm-track i').style.width", analysis,
                      f"{label} 分布条未按据点比例设置宽度")
        # 版图每行据点清单默认折叠：native details 不带 open，缺据点时直接给缺口文案
        power_row = re.search(r'<template id="tpl-power-row">.*?</template>', html, re.S)
        self.assertIsNotNone(power_row, f"{label} 缺少版图行模板")
        self.assertIn('<details class="power-places-fold">', power_row.group(0),
                      f"{label} 据点清单未用默认折叠的 details")
        self.assertNotRegex(power_row.group(0), r'<details class="power-places-fold"[^>]*\bopen\b',
                            f"{label} 据点清单不应默认展开")
        self.assertIn('class="power-places-sum"', power_row.group(0), f"{label} 缺少据点折叠摘要")
        self.assertIn("tr.querySelector('.power-places-sum').textContent", analysis,
                      f"{label} 折叠摘要未写入据点数")
        self.assertIn("tr.querySelector('.power-places-fold').remove()", analysis,
                      f"{label} 无据点行应去掉折叠控件")
        self.assertRegex(css, r"#power \.power-places-fold summary::before \{[^}]*content: \"＋\"",
                         f"{label} 据点折叠缺少朱砂＋号")
        self.assertRegex(css, r"#power \.power-places-fold\[open\] summary::before \{ content: \"－\"; \}",
                         f"{label} 据点展开后未切成－号")

    def test_shared_template_and_vendored_skill(self):
        for rel in TEMPLATE_BASES:
            with self.subTest(path=rel):
                self._assert_base(ROOT / rel, rel)

    def test_built_demo_page(self):
        path = ROOT / "demo" / "index.html"
        if not path.exists():
            self.skipTest("demo/index.html 尚未构建")
        text = path.read_text(encoding="utf-8")
        for marker in ("atlasAssetSrc", "renderHeroArt", "rh-raw", "graph-paper", "borderImageSource",
                       "wk-ic", "geo-art", "power-meter"):
            self.assertIn(marker, text, f"demo 未包含新美化逻辑 {marker}")


if __name__ == "__main__":
    unittest.main()
