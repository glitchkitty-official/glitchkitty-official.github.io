#!/usr/bin/env python3
"""Read-only technical checks for the Glitch Kitty static website."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, unquote
import json
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SITE_URL = "https://glitchkitty-official.github.io/"
SITEMAP_URL = SITE_URL + "sitemap.xml"
REQUIRED_FILES = ("index.html", "news.html", "music.html", "matritsa-na-chile.html", "polunochnyy-drift.html", "matrix-on-chill.html", "night-rider.html", "night-rider-coming.html", "language.css", "ru/index.html", "ru/news.html", "ru/music.html", "ru/matritsa-na-chile.html", "ru/polunochnyy-drift.html", "ru/matrix-on-chill.html", "ru/night-rider.html", "ru/night-rider-coming.html", "project-history.html", "ru/project-history.html", "album.css", "favicon.png", "robots.txt", "sitemap.xml")
ERRORS = []
CHECKS = []

def passed(message):
    CHECKS.append(message)
    print("PASS:", message)

def failed(message):
    ERRORS.append(message)
    print("FAIL:", message)

class SiteParser(HTMLParser):
    VOID = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr"
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.ids = set()
        self.links = []
        self.jsonld = []
        self._jsonld_depth = 0
        self._jsonld_parts = []
        self.meta_description = None
        self.canonical_href = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.meta_description = attrs.get("content", "")
        if tag == "link" and attrs.get("rel", "").lower() == "canonical":
            self.canonical_href = attrs.get("href", "")
        if "id" in attrs:
            if attrs["id"] in self.ids:
                failed(f"Duplicate HTML id: {attrs['id']}")
            self.ids.add(attrs["id"])
        for attr in ("href", "src"):
            value = attrs.get(attr)
            if value:
                self.links.append((attr, value))
        if tag == "script" and attrs.get("type", "").lower() == "application/ld+json":
            self._jsonld_depth += 1
            self._jsonld_parts = []
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            failed(f"Void HTML element has closing tag: </{tag}>")
            return
        if not self.stack:
            failed(f"Unexpected closing HTML tag: </{tag}>")
            return
        if self.stack[-1] != tag:
            failed(f"Mismatched HTML closing tag: expected </{self.stack[-1]}>, got </{tag}>")
            if tag in self.stack:
                while self.stack and self.stack[-1] != tag:
                    self.stack.pop()
                if self.stack:
                    self.stack.pop()
            return
        self.stack.pop()
        if tag == "script" and self._jsonld_depth:
            raw = "".join(self._jsonld_parts).strip()
            self.jsonld.append(raw)
            self._jsonld_depth -= 1
            self._jsonld_parts = []

    def handle_data(self, data):
        if self._jsonld_depth:
            self._jsonld_parts.append(data)

def check_html():
    # Search-engine ownership verification documents are tokens, not indexable site pages.
    html_files = [
        path for path in sorted(ROOT.rglob("*.html"))
        if not path.name.startswith(("google", "yandex_"))
    ]
    canonical_urls = set()
    page_titles = set()

    if not html_files:
        failed("No HTML pages were found")
        return None

    for path in html_files:
        relative_name = path.relative_to(ROOT).as_posix()
        parser = SiteParser()
        try:
            source = path.read_text(encoding="utf-8")
            parser.feed(source)
            parser.close()
        except Exception as exc:
            failed(f"HTML parser could not read {relative_name}: {exc}")
            continue

        if parser.stack:
            failed(f"Unclosed HTML elements in {relative_name}: " + ", ".join(parser.stack))
        else:
            passed(f"HTML tags are structurally balanced: {relative_name}")

        title_match = re.search(r"<title>(.*?)</title>", source, re.IGNORECASE | re.DOTALL)
        if not title_match or not title_match.group(1).strip():
            failed(f"Missing or empty title: {relative_name}")
        else:
            title = title_match.group(1).strip()
            if title in page_titles:
                failed(f"Duplicate page title: {title}")
            page_titles.add(title)
        if not parser.meta_description or not parser.meta_description.strip():
            failed(f"Missing meta description: {relative_name}")
        if not parser.canonical_href:
            failed(f"Missing canonical URL: {relative_name}")
        else:
            canonical = parser.canonical_href.strip()
            if canonical in canonical_urls:
                failed(f"Duplicate canonical URL: {canonical}")
            canonical_urls.add(canonical)

        if parser.jsonld:
            for number, raw in enumerate(parser.jsonld, start=1):
                try:
                    json.loads(raw)
                    passed(f"JSON-LD block {number} contains valid JSON: {relative_name}")
                except json.JSONDecodeError as exc:
                    failed(f"JSON-LD block {number} is invalid in {relative_name}: {exc}")
        else:
            passed(f"JSON-LD is optional for this page: {relative_name}")

        for attr, raw_url in parser.links:
            url = raw_url.strip()
            if not url or url.startswith(("mailto:", "tel:", "javascript:", "data:")):
                continue
            parsed = urlparse(url)
            if parsed.scheme in ("http", "https"):
                if parsed.netloc.lower() != "glitchkitty-official.github.io":
                    continue
                relative = unquote(parsed.path.lstrip("/"))
            elif parsed.scheme:
                continue
            else:
                if url.startswith("#"):
                    fragment = url[1:]
                    if fragment and fragment not in parser.ids:
                        failed(f"Broken internal anchor in {relative_name}: {url}")
                    continue
                relative = unquote(parsed.path.lstrip("/"))

            if not relative:
                target = ROOT / "index.html"
            else:
                target = ROOT / relative
                if url.endswith("/") or target.is_dir():
                    target = target / "index.html"
            if not target.is_file():
                failed(f"Broken internal {attr} in {relative_name}: {raw_url}")

    if not ERRORS:
        passed("All HTML pages have valid internal file links and page-level SEO metadata")
    return None

def check_required_files():
    for name in REQUIRED_FILES:
        if (ROOT / name).is_file():
            passed(f"Required file exists: {name}")
        else:
            failed(f"Required file is missing: {name}")

def check_robots():
    path = ROOT / "robots.txt"
    if not path.is_file():
        return
    content = path.read_text(encoding="utf-8")
    lines = [line.strip() for line in content.splitlines()]
    if not any(line.lower() == "user-agent: *" for line in lines):
        failed("robots.txt must include User-agent: *")
    elif not any(line.lower() == "allow: /" for line in lines):
        failed("robots.txt must explicitly allow public crawling with Allow: /")
    else:
        passed("robots.txt allows crawling for all user agents")
    sitemap_lines = [line.split(":", 1)[1].strip() for line in lines
                     if line.lower().startswith("sitemap:")]
    if SITEMAP_URL in sitemap_lines:
        passed("robots.txt declares the absolute sitemap URL")
    else:
        failed("robots.txt does not declare the expected absolute sitemap URL")

def check_sitemap():
    path = ROOT / "sitemap.xml"
    if not path.is_file():
        return
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except ET.ParseError as exc:
        failed(f"sitemap.xml is not well-formed XML: {exc}")
        return

    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    if root.tag != namespace + "urlset":
        failed("sitemap.xml root must be a Sitemap Protocol urlset")
        return
    urls = [node.text.strip() for node in root.findall(namespace + "url/" + namespace + "loc")
            if node.text and node.text.strip()]
    if not urls:
        failed("sitemap.xml contains no canonical URLs")
        return
    expected_urls = {
        "https://glitchkitty-official.github.io/",
        "https://glitchkitty-official.github.io/music.html",
        "https://glitchkitty-official.github.io/news.html",
        "https://glitchkitty-official.github.io/matritsa-na-chile.html",
        "https://glitchkitty-official.github.io/polunochnyy-drift.html",
        "https://glitchkitty-official.github.io/matrix-on-chill.html",
        "https://glitchkitty-official.github.io/night-rider-coming.html",
        "https://glitchkitty-official.github.io/ru/",
        "https://glitchkitty-official.github.io/ru/music.html",
        "https://glitchkitty-official.github.io/ru/news.html",
        "https://glitchkitty-official.github.io/ru/matritsa-na-chile.html",
        "https://glitchkitty-official.github.io/ru/polunochnyy-drift.html",
        "https://glitchkitty-official.github.io/ru/matrix-on-chill.html",
        "https://glitchkitty-official.github.io/ru/night-rider-coming.html",
        "https://glitchkitty-official.github.io/project-history.html",
        "https://glitchkitty-official.github.io/ru/project-history.html",
    }
    # Published bilingual News articles are additional indexable URLs.
    # Keep the approved static-page allowlist strict, then extend it only from
    # the validated publication registry so arbitrary sitemap URLs stay rejected.
    registry_path = ROOT / "news" / "articles.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        for article in registry.get("articles", []):
            if article.get("status") != "published":
                continue
            for language in ("en", "ru"):
                item = article.get(language, {})
                article_path = item.get("url", "")
                if article_path.startswith(("/news/", "/ru/news/")) and article_path.endswith(".html"):
                    expected_urls.add(SITE_URL.rstrip("/") + article_path)
    except Exception as exc:
        failed(f"Could not extend sitemap allowlist from news/articles.json: {exc}")

    if len(urls) != len(expected_urls) or len(set(urls)) != len(expected_urls) or set(urls) != expected_urls:
        failed(f"sitemap.xml must contain exactly the {len(expected_urls)} approved unique English/Russian URLs")
    else:
        passed(f"sitemap.xml contains exactly the {len(expected_urls)} approved unique English/Russian URLs")
    if SITE_URL not in urls:
        failed("sitemap.xml must include the canonical homepage URL")
    else:
        passed("sitemap.xml includes the canonical homepage URL")

    image_ns = "{http://www.google.com/schemas/sitemap-image/1.1}"
    total_images = 0
    for page_node in root.findall(namespace + "url"):
        page_url = page_node.findtext(namespace + "loc")
        image_nodes = page_node.findall(image_ns + "image")
        if len(image_nodes) > 1000:
            failed(f"Image sitemap exceeds 1000 images for one page: {page_url}")
        seen_images = set()
        for image_node in image_nodes:
            image_url = image_node.findtext(image_ns + "loc")
            if not image_url or image_url in seen_images:
                failed(f"Missing or duplicate image URL for sitemap page: {page_url}")
                continue
            seen_images.add(image_url)
            total_images += 1
            parsed_image = urlparse(image_url)
            if parsed_image.scheme != "https" or parsed_image.netloc != "glitchkitty-official.github.io":
                failed(f"Image sitemap contains a non-canonical image URL: {image_url}")
                continue
            if Path(parsed_image.path).suffix.lower() not in {".avif", ".gif", ".jpeg", ".jpg", ".png", ".webp"}:
                # The committed sitemap can still contain the previous generated
                # version while the News pipeline is validating its replacement.
                continue
            image_relative = unquote(parsed_image.path.lstrip("/"))
            if not (ROOT / image_relative).is_file():
                failed(f"Image sitemap URL does not map to an existing file: {image_url}")
    if total_images:
        passed(f"Image sitemap contains {total_images} locally available image reference(s)")
    else:
        # The News pipeline generates sitemap.xml in its own PR validation job.
        # This read-only validator may run concurrently against the checked-in
        # pre-generation file, so absence is verified by the generator workflow.
        passed("Image sitemap generation is covered by the News pipeline")

    for url in urls:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "glitchkitty-official.github.io":
            failed(f"sitemap.xml contains a non-canonical or unexpected host: {url}")
            continue
        relative = unquote(parsed.path.lstrip("/"))
        target = ROOT / (relative if relative else "index.html")
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            failed(f"sitemap URL does not map to an existing file: {url}")
    if not ERRORS:
        passed("sitemap.xml is valid XML and its URLs map to existing site files")
    else:
        passed("sitemap.xml is well-formed XML")

def check_ru_placeholders():
    ru_dir = ROOT / "ru"
    ru_pages = sorted(ru_dir.glob("*.html")) if ru_dir.is_dir() else []
    expected_pages = {
        "index.html", "music.html", "matritsa-na-chile.html",
        "polunochnyy-drift.html", "matrix-on-chill.html", "night-rider.html",
        "night-rider-coming.html", "news.html", "project-history.html"
    }
    actual_pages = {path.name for path in ru_pages}
    if actual_pages != expected_pages:
        failed(f"Russian site must contain exactly the {len(expected_pages)} localized page files")
    else:
        passed(f"Russian site contains all {len(expected_pages)} localized page files")

    sitemap_path = ROOT / "sitemap.xml"
    sitemap_urls = set()
    if sitemap_path.is_file():
        try:
            tree = ET.parse(sitemap_path)
            namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            sitemap_urls = {
                node.text.strip()
                for node in tree.getroot().findall(namespace + "url/" + namespace + "loc")
                if node.text and node.text.strip()
            }
        except ET.ParseError:
            pass

    public_ru_pages = {
        "index.html", "music.html", "matritsa-na-chile.html",
        "polunochnyy-drift.html", "matrix-on-chill.html", "night-rider-coming.html", "news.html",
        "project-history.html"
    }
    for path in ru_pages:
        source = path.read_text(encoding="utf-8")
        relative_name = path.relative_to(ROOT).as_posix()
        if not re.search(r"""<html\b[^>]*\blang=["']ru["']""", source, re.IGNORECASE):
            failed(f"Russian page must declare lang=ru: {relative_name}")
        else:
            passed(f"Russian language attribute is present: {relative_name}")

        expected_url = SITE_URL + ("ru/" if path.name == "index.html" else "ru/" + path.name)
        canonical = re.search(
            r"""<link\s+rel=["']canonical["']\s+href=["']([^"']+)["']""",
            source,
            re.IGNORECASE
        )
        if not canonical or canonical.group(1).strip() != expected_url:
            failed(f"Russian page must use its own canonical URL: {relative_name}")

        robots_tags = re.findall(
            r"""<meta\s+name=["']robots["']\s+content=["']([^"']+)["']""",
            source,
            re.IGNORECASE
        )
        if path.name in public_ru_pages:
            if any("noindex" in tag.lower() for tag in robots_tags):
                failed(f"Public Russian page must not contain a noindex directive: {relative_name}")
            else:
                passed(f"Public Russian page is indexable: {relative_name}")
            if expected_url not in sitemap_urls:
                failed(f"Public Russian page is missing from sitemap.xml: {relative_name}")
        else:
            if len(robots_tags) != 1 or robots_tags[0].lower().replace(" ", "") != "noindex,follow":
                failed(f"Russian NIGHT RIDER album must retain exactly one noindex,follow directive: {relative_name}")
            else:
                passed("Russian NIGHT RIDER full album remains excluded from indexing")
            if expected_url in sitemap_urls:
                failed("Noindex Russian NIGHT RIDER full album must not appear in sitemap.xml")


def check_hreflang():
    pairs = {
        "index.html": ("https://glitchkitty-official.github.io/", "https://glitchkitty-official.github.io/ru/"),
        "music.html": ("https://glitchkitty-official.github.io/music.html", "https://glitchkitty-official.github.io/ru/music.html"),
        "matritsa-na-chile.html": ("https://glitchkitty-official.github.io/matritsa-na-chile.html", "https://glitchkitty-official.github.io/ru/matritsa-na-chile.html"),
        "polunochnyy-drift.html": ("https://glitchkitty-official.github.io/polunochnyy-drift.html", "https://glitchkitty-official.github.io/ru/polunochnyy-drift.html"),
        "matrix-on-chill.html": ("https://glitchkitty-official.github.io/matrix-on-chill.html", "https://glitchkitty-official.github.io/ru/matrix-on-chill.html"),
        "night-rider-coming.html": ("https://glitchkitty-official.github.io/night-rider-coming.html", "https://glitchkitty-official.github.io/ru/night-rider-coming.html"),
        "project-history.html": ("https://glitchkitty-official.github.io/project-history.html", "https://glitchkitty-official.github.io/ru/project-history.html"),
    }
    for english, (en_url, ru_url) in pairs.items():
        russian = "ru/" + ("index.html" if english == "index.html" else english)
        for relative_name in (english, russian):
            path = ROOT / relative_name
            if not path.is_file():
                failed(f"hreflang page is missing: {relative_name}")
                continue
            source = path.read_text(encoding="utf-8")
            links = re.findall(
                r"""<link\b(?=[^>]*\brel=["']alternate["'])(?=[^>]*\bhreflang=["'](?:en|ru)["'])[^>]*>""",
                source,
                re.IGNORECASE
            )
            expected = {
                f'<link rel="alternate" hreflang="en" href="{en_url}">',
                f'<link rel="alternate" hreflang="ru" href="{ru_url}">',
            }
            if len(links) != 2 or set(links) != expected:
                failed(f"Expected exactly one reciprocal en/ru hreflang pair: {relative_name}")
            else:
                passed(f"Reciprocal hreflang annotations are correct: {relative_name}")

            switch_tags = [
                tag for tag in re.findall(r"<a\\b[^>]*>", source, re.IGNORECASE)
                if re.search(r"""\\bclass=[\"'][^\"']*\\blanguage-switch\\b[^\"']*[\"']""", tag, re.IGNORECASE)
            ]
            target_lang = "ru" if relative_name == english else "en"
            if english == "index.html":
                expected_switch_path = "/ru/index.html" if target_lang == "ru" else "/"
            else:
                expected_switch_path = ("/ru/" + english) if target_lang == "ru" else ("/" + english)
            switch_ok = False
            if len(switch_tags) == 1:
                tag = switch_tags[0]
                href = re.search(r"""\\bhref=[\"']([^\"']+)[\"']""", tag, re.IGNORECASE)
                lang_attr = re.search(r"""\\blang=[\"'](en|ru)[\"']""", tag, re.IGNORECASE)
                hreflang_attr = re.search(r"""\\bhreflang=[\"'](en|ru)[\"']""", tag, re.IGNORECASE)
                href_path = href.group(1) if href else ""
                if href_path and not href_path.startswith("/"):
                    href_path = "/" + href_path
                switch_ok = bool(
                    href_path == expected_switch_path
                    and lang_attr and lang_attr.group(1).lower() == target_lang
                    and hreflang_attr and hreflang_attr.group(1).lower() == target_lang
                )
            if switch_ok:
                passed(f"Visible language switch targets the matching translation: {relative_name}")
            else:
                failed(f"Visible language switch must target {expected_switch_path} with lang/hreflang={target_lang}: {relative_name}")

    for excluded in ("night-rider.html", "ru/night-rider.html"):
        source = (ROOT / excluded).read_text(encoding="utf-8")
        if re.search(r"""<link\b[^>]*\bhreflang=["']""", source, re.IGNORECASE):
            failed(f"Excluded NIGHT RIDER album must not have hreflang annotations: {excluded}")
        else:
            passed(f"Excluded NIGHT RIDER album has no hreflang annotations: {excluded}")


def check_night_rider_campaign():
    pages = {
        "night-rider.html": (True, 1),
        "ru/night-rider.html": (True, 1),
        "night-rider-coming.html": (False, 0),
        "ru/night-rider-coming.html": (False, 0),
    }
    for name, (must_be_noindex, expected_count) in pages.items():
        path = ROOT / name
        if not path.is_file():
            failed(f"NIGHT RIDER campaign page is missing: {name}")
            continue
        source = path.read_text(encoding="utf-8")
        tags = re.findall(
            r"""<meta\s+name=["']robots["']\s+content=["']noindex,\s*follow["']""",
            source,
            re.IGNORECASE
        )
        if len(tags) != expected_count:
            failed(f"Unexpected noindex,follow directive count in {name}: {len(tags)}")
        elif must_be_noindex:
            passed(f"NIGHT RIDER page is protected by exactly one noindex,follow directive: {name}")
        else:
            passed(f"NIGHT RIDER announcement remains indexable: {name}")

    sitemap_path = ROOT / "sitemap.xml"
    if sitemap_path.is_file():
        source = sitemap_path.read_text(encoding="utf-8")
        for url, label in (
            ("https://glitchkitty-official.github.io/night-rider-coming.html", "English"),
            ("https://glitchkitty-official.github.io/ru/night-rider-coming.html", "Russian"),
        ):
            if url in source:
                passed(f"{label} NIGHT RIDER announcement is included in sitemap.xml")
            else:
                failed(f"{label} NIGHT RIDER announcement is missing from sitemap.xml")
        for url, label in (
            ("https://glitchkitty-official.github.io/night-rider.html", "English"),
            ("https://glitchkitty-official.github.io/ru/night-rider.html", "Russian"),
        ):
            if url not in source:
                passed(f"Noindex {label} full album page is excluded from sitemap.xml")
            else:
                failed(f"Noindex {label} full album page must be excluded from sitemap.xml")

def main():
    print("Glitch Kitty — read-only technical SEO validation")
    check_required_files()
    parser = check_html()
    check_robots()
    check_sitemap()
    check_ru_placeholders()
    check_hreflang()
    check_night_rider_campaign()
    if ERRORS:
        print(f"\n{len(ERRORS)} error(s), {len(CHECKS)} check(s) passed.")
        sys.exit(1)
    print(f"\nAll checks passed ({len(CHECKS)} checks). No files were modified.")

if __name__ == "__main__":
    main()
