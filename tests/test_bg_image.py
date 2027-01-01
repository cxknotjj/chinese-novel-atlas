"""可选整页背景图（build.py --bg-image）回归测试。

覆盖：图片 URL 解析（inline data URI / link 拷 assets/bg-<hash>）、缺图与坏格式报错、
未传参数的页面逐字节默认无背景功能、single 内联、link 外链、skill 模板同样可用。
"""

import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import build  # noqa: E402
import _bootstrap  # noqa: E402,F401
from novel_atlas.store import write_atlas  # noqa: E402

JPG_BYTES = b"\xff\xd8\xff\xe0FAKE-BG-IMAGE-0001"
MINI_ATLAS = {
    "meta": {"title": "测试书", "chapters": 1},
    "chapters": [{"ch": 1, "title": "第一章"}],
    "entities": [{"id": "e_a", "name": "甲", "first_ch": 1}],
    "relations": [], "places": [], "concepts": [], "foreshadows": [],
    "realms": [], "volumes": [], "knowledge": [],
    "spatial_relations": [], "map_layout": None,
}


def run_build(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "build.py"), *args],
        capture_output=True, text=True, encoding="utf-8")


class BgImageUrlTest(unittest.TestCase):
    def test_inline_returns_data_uri_of_exact_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "bg.jpg"
            img.write_bytes(JPG_BYTES)
            url = build.bg_image_url(img, "inline")
            self.assertTrue(url.startswith("data:image/jpeg;base64,"),
                            "jpg 背景未内联为 jpeg data URI")
            payload = url.split(",", 1)[1]
            self.assertEqual(base64.b64decode(payload), JPG_BYTES)

    def test_link_copies_hashed_asset_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "bg.jpg"
            img.write_bytes(JPG_BYTES)
            out = Path(tmp) / "site"
            url = build.bg_image_url(img, "link", out)
            self.assertRegex(url, r"^assets/bg-[0-9a-f]{12}\.jpg$",
                             "link 模式应返回 assets/bg-<hash>.jpg")
            copied = out / url
            self.assertTrue(copied.is_file(), "背景图未拷进输出 assets/")
            self.assertEqual(copied.read_bytes(), JPG_BYTES)
            self.assertEqual(build.bg_image_url(img, "link", out), url,
                             "同图重复构建应复用同一个哈希文件")
            self.assertEqual(len(list((out / "assets").glob("bg-*.jpg"))), 1)

    def test_missing_or_unsupported_image_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(SystemExit, "找不到背景图"):
                build.bg_image_url(Path(tmp) / "nope.jpg", "inline")
            bad = Path(tmp) / "bg.bmp"
            bad.write_bytes(b"BM")
            with self.assertRaisesRegex(SystemExit, "不支持的背景图格式"):
                build.bg_image_url(bad, "inline")


class BgImageBuildTest(unittest.TestCase):
    def _book(self, root: Path) -> Path:
        data = root / "data"
        data.mkdir(parents=True)
        write_atlas(data, json.loads(json.dumps(MINI_ATLAS)))
        return data

    def test_default_build_has_no_bg_feature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._book(root)
            out = root / "out"
            proc = run_build("--book", str(data), "--out", str(out),
                             "--skip-validate", "--template",
                             str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("__ATLAS_BG_IMAGE__", html)
            self.assertNotIn("body::before", html, "默认构建不应带整页背景功能")
            self.assertNotIn("center 4%", html, "默认构建不应带背景图定位规则")

    def test_bg_image_inline_single(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._book(root)
            img = root / "my-bg.jpg"
            img.write_bytes(JPG_BYTES)
            out = root / "out"
            proc = run_build("--book", str(data), "--out", str(out),
                             "--skip-validate", "--bg-image", str(img),
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("body::before", html, "启用后缺少背景层样式")
            self.assertIn("mix-blend-mode: multiply", html, "背景未用正片叠底")
            self.assertIn("opacity: .2", html, "背景透明度不是 20% 淡水墨")
            self.assertIn("background-position: center 4%", html, "背景纵向定位不是 4%")
            self.assertIn("left: auto", html, "背景层未靠右收窄")
            self.assertIn("width: 46%", html, "背景右侧宽度不是 46%")
            self.assertIn("#home .home-hero .hero-art { display: none; }", html,
                          "有背景图时未隐藏首页水墨山形")
            self.assertNotIn("__ATLAS_BG_IMAGE__", html, "背景图占位未替换")
            self.assertIn("data:image/jpeg;base64,", html, "single 未内联背景图")
            payload = html.split("data:image/jpeg;base64,", 1)[1]
            payload = payload.split('"', 1)[0]
            self.assertEqual(base64.b64decode(payload), JPG_BYTES)
            self.assertIn("背景", proc.stdout)

    def test_bg_image_link_externalizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._book(root)
            img = root / "my-bg.jpg"
            img.write_bytes(JPG_BYTES)
            out = root / "site"
            proc = run_build("--book", str(data), "--out", str(out),
                             "--skip-validate", "--bg-image", str(img),
                             "--delivery", "link",
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("body::before", html)
            self.assertNotIn("__ATLAS_BG_IMAGE__", html)
            self.assertNotIn("data:image/jpeg;base64,", html, "link 不该再内联背景图")
            self.assertRegex(html, r'assets/bg-[0-9a-f]{12}\.jpg',
                             "link 页面未引用外链背景图")
            copied = list((out / "assets").glob("bg-*.jpg"))
            self.assertEqual(len(copied), 1, "背景图未拷进 assets/")
            self.assertEqual(copied[0].read_bytes(), JPG_BYTES)

    def test_missing_bg_image_fails_without_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._book(root)
            out = root / "out"
            proc = run_build("--book", str(data), "--out", str(out),
                             "--skip-validate", "--bg-image", str(root / "nope.jpg"),
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertNotEqual(proc.returncode, 0, "缺背景图时构建不应成功")
            self.assertIn("找不到背景图", proc.stdout + proc.stderr)
            self.assertFalse((out / "index.html").exists(), "失败时不应留下新页面")

    def test_skill_template_carries_feature(self):
        skill_tpl = ROOT / "skills" / "novel-atlas" / "template"
        feat = skill_tpl / "bgimage.feature.css"
        self.assertTrue(feat.is_file(), "skill 模板缺少 bgimage.feature.css（请跑 sync_skills.py）")
        base = (ROOT / "template" / "bgimage.feature.css").read_text(encoding="utf-8")
        self.assertEqual(feat.read_text(encoding="utf-8"), base,
                         "skill 背景功能样式与源不一致（请跑 sync_skills.py）")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self._book(root)
            img = root / "my-bg.jpg"
            img.write_bytes(JPG_BYTES)
            out = root / "skill-out"
            proc = run_build("--book", str(data), "--out", str(out),
                             "--skip-validate", "--bg-image", str(img),
                             "--template", str(skill_tpl / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("body::before", html, "skill 模板未注入背景功能")
            self.assertNotIn("__ATLAS_BG_IMAGE__", html)


class MetaBgImageTest(unittest.TestCase):
    """meta.json bg_image 配置化：构建默认读取、命令行覆盖写回、--no-bg-image 临时禁用。"""

    def _book(self, root: Path, meta: dict | None = None) -> Path:
        data = root / "data"
        data.mkdir(parents=True)
        write_atlas(data, json.loads(json.dumps(MINI_ATLAS)))
        doc = {"title": "测试书", "chapters": 1}
        doc.update(meta or {})
        (data / "meta.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return data

    def _read_meta(self, book: Path) -> dict:
        return json.loads((book / "meta.json").read_text(encoding="utf-8"))

    def test_meta_bg_image_relative_to_book_inline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root, meta={"bg_image": "bg.jpg"})
            (book / "bg.jpg").write_bytes(JPG_BYTES)
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--template",
                             str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("data:image/jpeg;base64,", html, "meta 配置未在 single 内联")
            payload = html.split("data:image/jpeg;base64,", 1)[1].split('"', 1)[0]
            self.assertEqual(base64.b64decode(payload), JPG_BYTES)
            self.assertIn("来源 meta.json", proc.stdout)

    def test_meta_bg_image_absolute_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root)
            img = root / "elsewhere.jpg"
            img.write_bytes(JPG_BYTES)
            self._read_meta(book)  # 触发文件存在
            (book / "meta.json").write_text(
                json.dumps({"title": "测试书", "bg_image": str(img)}, ensure_ascii=False),
                encoding="utf-8")
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--template",
                             str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertIn("data:image/jpeg;base64,",
                          (out / "index.html").read_text(encoding="utf-8"))

    def test_cli_bg_image_overrides_meta_and_writes_back_relative(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root)
            (book / "old.jpg").write_bytes(JPG_BYTES)
            (book / "new.jpg").write_bytes(JPG_BYTES + b"-new")
            self._read_meta(book)
            (book / "meta.json").write_text(
                json.dumps({"title": "测试书", "bg_image": "old.jpg"}, ensure_ascii=False),
                encoding="utf-8")
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--bg-image", str(book / "new.jpg"),
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            payload = html.split("data:image/jpeg;base64,", 1)[1].split('"', 1)[0]
            self.assertEqual(base64.b64decode(payload), JPG_BYTES + b"-new",
                             "命令行背景未覆盖 meta 配置")
            self.assertEqual(self._read_meta(book).get("bg_image"), "new.jpg",
                             "命令行背景未写回为书目录相对路径")

    def test_cli_bg_image_outside_book_writes_back_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root)
            img = root / "outside.jpg"
            img.write_bytes(JPG_BYTES)
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--bg-image", str(img),
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            stored = self._read_meta(book).get("bg_image")
            self.assertEqual(Path(stored), img.resolve(),
                             "书目录外的背景应写回绝对路径")

    def test_no_bg_image_disables_and_keeps_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root, meta={"bg_image": "bg.jpg"})
            (book / "bg.jpg").write_bytes(JPG_BYTES)
            out_on, out_off = root / "on", root / "off"
            base = ["--book", str(book), "--skip-validate", "--template",
                    str(ROOT / "template" / "viewer.html")]
            p1 = run_build(*base, "--out", str(out_on))
            p2 = run_build(*base, "--out", str(out_off), "--no-bg-image")
            self.assertEqual(p1.returncode, 0, p1.stderr or p1.stdout)
            self.assertEqual(p2.returncode, 0, p2.stderr or p2.stdout)
            self.assertIn("body::before", (out_on / "index.html").read_text(encoding="utf-8"))
            self.assertNotIn("body::before", (out_off / "index.html").read_text(encoding="utf-8"),
                             "--no-bg-image 未禁用 meta 配置的背景")
            self.assertEqual(self._read_meta(book).get("bg_image"), "bg.jpg",
                             "--no-bg-image 不应改动持久配置")

    def test_cli_empty_bg_image_clears_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root)
            (book / "bg.jpg").write_bytes(JPG_BYTES)
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--bg-image", "",
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            self.assertNotIn("body::before", (out / "index.html").read_text(encoding="utf-8"))
            self.assertNotIn("bg_image", self._read_meta(book),
                             "--bg-image \"\" 未清除持久配置")

    def test_missing_meta_bg_image_fails_without_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root, meta={"bg_image": "nope.jpg"})
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--template",
                             str(ROOT / "template" / "viewer.html"))
            self.assertNotEqual(proc.returncode, 0, "meta 背景缺图时构建不应成功")
            self.assertIn("找不到背景图", proc.stdout + proc.stderr)
            self.assertFalse((out / "index.html").exists(), "失败时不应留下新页面")
            self.assertEqual(self._read_meta(book).get("bg_image"), "nope.jpg",
                             "失败时不应改动 meta 配置")

    def test_cli_missing_bg_image_does_not_write_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = self._book(root)
            out = root / "out"
            proc = run_build("--book", str(book), "--out", str(out),
                             "--skip-validate", "--bg-image", str(root / "nope.jpg"),
                             "--template", str(ROOT / "template" / "viewer.html"))
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("bg_image", self._read_meta(book),
                             "构建失败时不应把坏路径写进 meta")


if __name__ == "__main__":
    unittest.main()
