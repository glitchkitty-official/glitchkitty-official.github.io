#!/usr/bin/env python3
"""Generate bilingual RSS, sitemap and article NewsArticle JSON-LD."""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse, urlunsplit
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://glitchkitty-official.github.io"
REGISTRY = ROOT / "news/articles.json"
STATIC_SITEMAP = ROOT / "news/sitemap-static.json"
GENERATED_START = "<!-- NEWS:GENERATED-JSONLD:START -->"
GENERATED_END = "<!-- NEWS:GENERATED-JSONLD:END -->"
CATEGORIES = {"announcements", "albums-releases", "music-videos", "project-updates", "behind-the-music"}
LANGS = {
    "en": {"title": "Glitch Kitty News & Updates", "description": "Official Glitch Kitty news, announcements and music updates.", "path": "/feed.xml"},
    "ru": {"title": "Новости и события Glitch Kitty", "description": "Официальные новости, объявления и музыкальные обновления Glitch Kitty.", "path": "/ru/feed.xml"},
}
NS = {
    "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "xhtml": "http://www.w3.org/1999/xhtml",
    "image": "http://www.google.com/schemas/sitemap-image/1.1",
}
ET.register_namespace("", NS["sm"])
ET.register_namespace("xhtml", NS["xhtml"])
ET.register_namespace("image", NS["image"])
ET.register_namespace("atom", "http://www.w3.org/2005/Atom")

# Image sitemap is for meaningful uploaded artwork and photography, not interface icons.
IMAGE_EXTENSIONS = {".avif", ".gif", ".jpeg", ".jpg", ".png", ".webp"}


def fail(message: str) -> None:
    raise ValueError(message)


def iso_date(value, field, article_id):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        fail(f"{article_id}: {field} must use YYYY-MM-DD or null")
    try:
        return date.fromisoformat(value)
    except ValueError:
        fail(f"{article_id}: {field} is not a valid calendar date")


def load_registry():
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    except Exception as exc:
        fail(f"Cannot read {REGISTRY.relative_to(ROOT)}: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
        fail("news/articles.json must contain an articles array")
    seen_ids, seen_urls = set(), set()
    today = date.today()
    for a in data["articles"]:
        if not isinstance(a, dict):
            fail("Every registry entry must be an object")
        aid = a.get("id")
        if not isinstance(aid, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", aid):
            fail(f"Invalid article id: {aid!r}")
        if aid in seen_ids:
            fail(f"Duplicate article id: {aid}")
        seen_ids.add(aid)
        if a.get("status") not in {"draft", "published", "archived"}:
            fail(f"{aid}: status must be draft, published or archived")
        if a.get("category") not in CATEGORIES:
            fail(f"{aid}: unsupported category {a.get('category')!r}")
        published = iso_date(a.get("datePublished"), "datePublished", aid)
        modified = iso_date(a.get("dateModified"), "dateModified", aid)
        iso_date(a.get("eventDate"), "eventDate", aid)
        for stamp, field in (("publishedAt", "datePublished"), ("modifiedAt", "dateModified")):
            if stamp in a:
                instant = datetime.fromisoformat(a[stamp])
                if instant.tzinfo is None or instant.date().isoformat() != a[field]:
                    fail(f"{aid}: {stamp} requires an offset and a matching {field}")
        if a["status"] == "published" and not published:
            fail(f"{aid}: published articles require datePublished")
        if published and published > today and a["status"] != "draft":
            fail(f"{aid}: future datePublished is allowed only for drafts")
        if modified and published and modified < published:
            fail(f"{aid}: dateModified cannot precede datePublished")
        if modified and modified > today:
            fail(f"{aid}: dateModified cannot be in the future")
        if not isinstance(a.get("featured", False), bool):
            fail(f"{aid}: featured must be boolean")
        for lang, prefix in (("en", "/news/"), ("ru", "/ru/news/")):
            item = a.get(lang)
            if not isinstance(item, dict):
                fail(f"{aid}: missing {lang} metadata object")
            for key in ("url", "title", "description", "image", "imageAlt"):
                if not isinstance(item.get(key), str) or not item[key].strip():
                    fail(f"{aid}/{lang}: {key} is required")
            path = item["url"]
            if not path.startswith(prefix) or not path.endswith(".html") or path.startswith("//") or ".." in Path(path).parts:
                fail(f"{aid}/{lang}: URL must be a safe {prefix}*.html path")
            if path in seen_urls:
                fail(f"{aid}/{lang}: duplicate article URL {path}")
            seen_urls.add(path)
            if not item["image"].startswith("/") or item["image"].startswith("//"):
                fail(f"{aid}/{lang}: image must be a site-root-relative path")
            if "articleImage" in item and (
                not isinstance(item["articleImage"], str)
                or not item["articleImage"].startswith("/")
                or item["articleImage"].startswith("//")
            ):
                fail(f"{aid}/{lang}: articleImage must be a site-root-relative path")
    return data["articles"]


def absolute(path):
    return BASE + path if path.startswith("/") else path


def jsonld_for(article, lang):
    item = article[lang]
    canonical = absolute(item["url"])
    data = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "@id": canonical + "#newsarticle",
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "headline": item["title"],
        "description": item["description"],
        "image": [absolute(item.get("articleImage", item["image"]))],
        "datePublished": article.get("publishedAt", article["datePublished"]),
        "inLanguage": lang,
        "author": {"@type": "Organization", "name": "Glitch Kitty"},
        "publisher": {"@type": "Organization", "name": "Glitch Kitty"},
        "articleSection": article["category"].replace("-", " ").title(),
    }
    if article.get("dateModified"):
        data["dateModified"] = article.get("modifiedAt", article["dateModified"])
    return data


def inject_jsonld(article, lang):
    item = article[lang]
    path = ROOT / item["url"].lstrip("/")
    if not path.is_file():
        fail(f"{article['id']}/{lang}: article HTML does not exist: {item['url']}")
    html = path.read_text(encoding="utf-8")
    block = (GENERATED_START + "\n<script type=\"application/ld+json\">\n" +
             json.dumps(jsonld_for(article, lang), ensure_ascii=False, indent=2) +
             "\n</script>\n" + GENERATED_END)
    if GENERATED_START in html or GENERATED_END in html:
        if html.count(GENERATED_START) != 1 or html.count(GENERATED_END) != 1:
            fail(f"{article['id']}/{lang}: malformed generated JSON-LD markers")
        start = html.index(GENERATED_START)
        end = html.index(GENERATED_END, start) + len(GENERATED_END)
        html = html[:start] + block + html[end:]
    else:
        if "</head>" not in html.lower():
            fail(f"{article['id']}/{lang}: cannot find </head> for JSON-LD insertion")
        match = re.search(r"</head\s*>", html, re.I)
        html = html[:match.start()] + block + "\n" + html[match.start():]
    write_if_changed(path, html)


def write_if_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")
        print(f"[WRITE] {path.relative_to(ROOT)}")
    else:
        print(f"[UNCHANGED] {path.relative_to(ROOT)}")


def build_rss(articles, lang):
    channel = LANGS[lang]
    ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    for tag, value in (("title", channel["title"]), ("link", BASE + ("/ru/" if lang == "ru" else "/")),
                       ("description", channel["description"]), ("language", lang)):
        ET.SubElement(ch, tag).text = value
    ET.SubElement(ch, "{http://www.w3.org/2005/Atom}link", {
        "href": BASE + channel["path"], "rel": "self", "type": "application/rss+xml"
    })
    ordered = sorted((a for a in articles if a["status"] == "published"),
                     key=lambda a: a["datePublished"], reverse=True)
    for a in ordered:
        item_data = a[lang]
        item = ET.SubElement(ch, "item")
        for tag, value in (("title", item_data["title"]), ("link", absolute(item_data["url"])),
                           ("description", item_data["description"]), ("guid", absolute(item_data["url"]))):
            node = ET.SubElement(item, tag)
            node.text = value
            if tag == "guid":
                node.set("isPermaLink", "true")
        pub = (datetime.fromisoformat(a["publishedAt"]).astimezone(timezone.utc) if a.get("publishedAt")
               else datetime.combine(date.fromisoformat(a["datePublished"]), datetime.min.time(), tzinfo=timezone.utc))
        ET.SubElement(item, "pubDate").text = format_datetime(pub, usegmt=True)
        ET.SubElement(item, "category").text = a["category"].replace("-", " ").title()
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode", xml_declaration=False) + "\n"


class SitemapImageParser(HTMLParser):
    """Collect crawlable image sources and detect pages excluded by robots meta."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and (attrs.get("name") or "").lower() == "robots":
            if "noindex" in (attrs.get("content") or "").lower():
                self.noindex = True
        elif tag == "img" and attrs.get("src"):
            self.images.append((attrs["src"].strip(), (attrs.get("alt") or "").strip()))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def image_file_for_url(image_url):
    parsed = urlparse(image_url)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != urlparse(BASE).netloc.lower():
        return None
    if Path(parsed.path).suffix.lower() not in IMAGE_EXTENSIONS:
        return None
    relative = unquote(parsed.path.lstrip("/"))
    target = (ROOT / relative).resolve()
    if ROOT.resolve() not in target.parents or not target.is_file():
        return None
    return target


def add_image_entries(sitemap_root):
    """Attach images found in each indexable sitemap page to its URL entry."""
    image_tag = "{" + NS["image"] + "}image"
    image_loc_tag = "{" + NS["image"] + "}loc"
    image_caption_tag = "{" + NS["image"] + "}caption"
    for page_node in sitemap_root.findall("{" + NS["sm"] + "}url"):
        page_url = page_node.findtext("{" + NS["sm"] + "}loc")
        parsed_page = urlparse(page_url or "")
        relative = unquote(parsed_page.path.lstrip("/"))
        page_path = (ROOT / relative).resolve()
        if parsed_page.path.endswith("/") or page_path.is_dir():
            page_path = page_path / "index.html"
        if ROOT.resolve() not in page_path.parents or not page_path.is_file():
            fail(f"Cannot read sitemap page for image discovery: {page_url}")
        parser = SitemapImageParser()
        try:
            parser.feed(page_path.read_text(encoding="utf-8"))
            parser.close()
        except Exception as exc:
            fail(f"Cannot parse sitemap page for images ({page_url}): {exc}")
        if parser.noindex:
            continue

        seen_images = set()
        for source, alt in parser.images:
            if not source or source.startswith(("data:", "blob:", "javascript:")):
                continue
            parsed_image = urlparse(urljoin(page_url, source))
            if parsed_image.scheme not in {"http", "https"}:
                continue
            image_url = urlunsplit((parsed_image.scheme, parsed_image.netloc,
                                    parsed_image.path, parsed_image.query, ""))
            if image_url in seen_images or image_file_for_url(image_url) is None:
                continue
            seen_images.add(image_url)
            image_node = ET.SubElement(page_node, image_tag)
            ET.SubElement(image_node, image_loc_tag).text = image_url
            if alt:
                ET.SubElement(image_node, image_caption_tag).text = alt
        if len(seen_images) > 1000:
            fail(f"Google Image Sitemap limit exceeded (1000 images per page): {page_url}")


def build_sitemap(articles):
    try:
        static_data = json.loads(STATIC_SITEMAP.read_text(encoding="utf-8"))
        static_urls = static_data["urls"]
    except Exception as exc:
        fail(f"Cannot read news/sitemap-static.json: {exc}")
    root = ET.Element("{" + NS["sm"] + "}urlset")
    seen = set()
    for url in static_urls:
        if not isinstance(url, str) or not url.startswith(BASE + "/") and url != BASE + "/":
            fail(f"Invalid static sitemap URL: {url!r}")
        if url in seen:
            fail(f"Duplicate static sitemap URL: {url}")
        seen.add(url)
        node = ET.SubElement(root, "{" + NS["sm"] + "}url")
        ET.SubElement(node, "{" + NS["sm"] + "}loc").text = url
    for a in articles:
        if a["status"] != "published":
            continue
        en, ru = a["en"], a["ru"]
        en_url, ru_url = absolute(en["url"]), absolute(ru["url"])
        alternates = (("en", en_url), ("ru", ru_url), ("x-default", en_url))
        for lang, item, url in (("en", en, en_url), ("ru", ru, ru_url)):
            if url in seen:
                fail(f"Duplicate sitemap URL: {url}")
            seen.add(url)
            node = ET.SubElement(root, "{" + NS["sm"] + "}url")
            ET.SubElement(node, "{" + NS["sm"] + "}loc").text = url
            if a.get("dateModified"):
                ET.SubElement(node, "{" + NS["sm"] + "}lastmod").text = a["dateModified"]
            for hreflang, href in alternates:
                ET.SubElement(node, "{" + NS["xhtml"] + "}link", {
                    "rel": "alternate", "hreflang": hreflang, "href": href
                })
    add_image_entries(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def main():
    try:
        articles = load_registry()
        published = [a for a in articles if a["status"] == "published"]
        for a in published:
            for lang in ("en", "ru"):
                inject_jsonld(a, lang)
        write_if_changed(ROOT / "feed.xml", build_rss(articles, "en"))
        write_if_changed(ROOT / "ru/feed.xml", build_rss(articles, "ru"))
        write_if_changed(ROOT / "sitemap.xml", build_sitemap(articles))
        print(f"Generated infrastructure for {len(published)} published bilingual article pair(s).")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
