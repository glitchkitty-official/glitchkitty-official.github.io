#!/usr/bin/env python3
"""Isolated standard-library tests for the News generator; no test article is published."""
import importlib.util
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

SCRIPT = Path(__file__).with_name("build_news.py")
SPEC = importlib.util.spec_from_file_location("build_news", SCRIPT)
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


def article(status, aid, published, modified=None):
    return {
        "id": aid,
        "status": status,
        "category": "announcements",
        "datePublished": published,
        "dateModified": modified,
        "eventDate": None,
        "featured": False,
        "en": {
            "url": f"/news/{aid}.html",
            "title": "Test Story",
            "description": "A temporary test description.",
            "image": "/assets/news/test-cover.webp",
            "imageAlt": "Temporary test cover"
        },
        "ru": {
            "url": f"/ru/news/{aid}.html",
            "title": "Тестовая публикация",
            "description": "Временное тестовое описание.",
            "image": "/assets/news/test-cover.webp",
            "imageAlt": "Временная тестовая обложка"
        }
    }


class NewsPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        BUILD.ROOT = self.root
        BUILD.REGISTRY = self.root / "news/articles.json"
        BUILD.STATIC_SITEMAP = self.root / "news/sitemap-static.json"
        (self.root / "news").mkdir()
        (self.root / "assets/news").mkdir(parents=True)
        (self.root / "assets/news/test-cover.webp").write_bytes(b"test-image-placeholder")
        (self.root / "assets/home-cover.webp").write_bytes(b"home-image-placeholder")
        (self.root / "assets/icons").mkdir()
        (self.root / "assets/icons/youtube.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8"
        )
        published = article("published", "test-story", "2026-12-12", "2026-12-13")
        draft = article("draft", "draft-story", "2027-01-10")
        archived = article("archived", "archived-story", "2026-11-01")
        self.articles = [published, draft, archived]
        BUILD.REGISTRY.write_text(json.dumps({"articles": self.articles}), encoding="utf-8")
        BUILD.STATIC_SITEMAP.write_text(json.dumps({"urls": [BUILD.BASE + "/", BUILD.BASE + "/hidden.html", BUILD.BASE + "/news.html", BUILD.BASE + "/ru/news.html"]}), encoding="utf-8")
        (self.root / "index.html").write_text(
            '<!doctype html><html><head></head><body><img src="/assets/home-cover.webp" alt="Glitch Kitty homepage visual"><img src="/assets/icons/youtube.svg" alt="YouTube"></body></html>',
            encoding="utf-8"
        )
        (self.root / "hidden.html").write_text(
            '<!doctype html><html><head><meta name="robots" content="noindex,follow"></head><body><img src="/assets/home-cover.webp" alt="Hidden image"></body></html>',
            encoding="utf-8"
        )
        (self.root / "news.html").write_text(
            '<!doctype html><html><head><meta name="robots" content="index,follow"></head><body><img src="/assets/news/test-cover.webp" alt="English news archive artwork"></body></html>',
            encoding="utf-8"
        )
        (self.root / "ru").mkdir()
        (self.root / "ru/news.html").write_text(
            '<!doctype html><html lang="ru"><head><meta name="robots" content="index,follow"></head><body><img src="/assets/news/test-cover.webp" alt="Иллюстрация архива новостей"></body></html>',
            encoding="utf-8"
        )
        for lang in ("en", "ru"):
            page = self.root / self.articles[0][lang]["url"].lstrip("/")
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(
                '<!doctype html><html><head></head><body><img src="/assets/news/test-cover.webp" alt="Test article cover">preserved article content</body></html>',
                encoding="utf-8"
            )

    def tearDown(self):
        self.temp.cleanup()

    def test_registry_accepts_draft_future_but_published_pair_is_selected(self):
        loaded = BUILD.load_registry()
        self.assertEqual(len(loaded), 3)
        self.assertEqual([a["id"] for a in loaded if a["status"] == "published"], ["test-story"])

    def test_rss_is_language_specific_and_excludes_draft_archived(self):
        for lang, expected_language, expected_path in (
            ("en", "en", "/feed.xml"), ("ru", "ru", "/ru/feed.xml")
        ):
            xml = BUILD.build_rss(self.articles, lang)
            root = ET.fromstring(xml)
            self.assertEqual(root.tag, "rss")
            channel = root.find("channel")
            self.assertEqual(channel.findtext("language"), expected_language)
            self.assertEqual(len(channel.findall("item")), 1)
            item = channel.find("item")
            self.assertEqual(item.findtext("guid"), BUILD.BASE + "/news/test-story.html" if lang == "en" else BUILD.BASE + "/ru/news/test-story.html")
            atom = channel.find("{http://www.w3.org/2005/Atom}link")
            self.assertEqual(atom.attrib["href"], BUILD.BASE + expected_path)

    def test_sitemap_preserves_static_and_adds_reciprocal_alternates(self):
        root = ET.fromstring(BUILD.build_sitemap(self.articles))
        ns = {"sm": BUILD.NS["sm"], "xhtml": BUILD.NS["xhtml"]}
        locs = [node.text for node in root.findall("sm:url/sm:loc", ns)]
        self.assertIn(BUILD.BASE + "/", locs)
        self.assertIn(BUILD.BASE + "/news/test-story.html", locs)
        self.assertIn(BUILD.BASE + "/ru/news/test-story.html", locs)
        self.assertIn(BUILD.BASE + "/news.html", locs)
        self.assertIn(BUILD.BASE + "/ru/news.html", locs)
        self.assertFalse(any("draft-story" in url or "archived-story" in url for url in locs))
        image_ns = {"image": BUILD.NS["image"]}
        for node in root.findall("sm:url", ns):
            loc = node.findtext("sm:loc", namespaces=ns)
            if "test-story" in loc:
                alternates = {a.attrib["hreflang"]: a.attrib["href"] for a in node.findall("xhtml:link", ns)}
                self.assertEqual(alternates["en"], BUILD.BASE + "/news/test-story.html")
                self.assertEqual(alternates["ru"], BUILD.BASE + "/ru/news/test-story.html")
                self.assertEqual(alternates["x-default"], BUILD.BASE + "/news/test-story.html")
                self.assertEqual(node.findtext("sm:lastmod", namespaces=ns), "2026-12-13")
            image_nodes = node.findall("image:image", image_ns)
            image_locs = [item.findtext("image:loc", namespaces=image_ns) for item in image_nodes]
            if loc == BUILD.BASE + "/":
                self.assertIn(BUILD.BASE + "/assets/home-cover.webp", image_locs)
                self.assertNotIn(BUILD.BASE + "/assets/icons/youtube.svg", image_locs)
            self.assertTrue(all(Path(urlparse(url).path).suffix.lower() in BUILD.IMAGE_EXTENSIONS for url in image_locs))
            if loc == BUILD.BASE + "/news/test-story.html":
                self.assertIn(BUILD.BASE + "/assets/news/test-cover.webp", image_locs)
                caption = image_nodes[0].find("image:caption", image_ns)
                self.assertEqual(caption.text, "Test article cover")
            if loc == BUILD.BASE + "/hidden.html":
                self.assertEqual(image_nodes, [])

    def test_jsonld_injection_is_valid_and_idempotent(self):
        item = self.articles[0]
        for lang in ("en", "ru"):
            BUILD.inject_jsonld(item, lang)
            page = self.root / item[lang]["url"].lstrip("/")
            first = page.read_text(encoding="utf-8")
            BUILD.inject_jsonld(item, lang)
            second = page.read_text(encoding="utf-8")
            self.assertEqual(first, second)
            self.assertEqual(first.count(BUILD.GENERATED_START), 1)
            self.assertEqual(first.count(BUILD.GENERATED_END), 1)
            block = first.split(BUILD.GENERATED_START, 1)[1].split(BUILD.GENERATED_END, 1)[0]
            raw = block.split("<script type=\"application/ld+json\">", 1)[1].split("</script>", 1)[0]
            schema = json.loads(raw)
            self.assertEqual(schema["@type"], "NewsArticle")
            self.assertEqual(schema["inLanguage"], lang)
            self.assertEqual(schema["datePublished"], "2026-12-12")
            self.assertEqual(schema["dateModified"], "2026-12-13")
            self.assertEqual(schema["author"]["name"], "Glitch Kitty")
            self.assertEqual(schema["publisher"]["name"], "Glitch Kitty")
            self.assertEqual(schema["image"], [BUILD.BASE + "/assets/news/test-cover.webp"])
            self.assertIn("preserved article content", second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
