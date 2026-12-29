#!/usr/bin/env python3
"""Validate registered published Glitch Kitty bilingual news articles."""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://glitchkitty-official.github.io"
REGISTRY = ROOT / "news/articles.json"
CATEGORIES = {"announcements", "albums-releases", "music-videos", "project-updates", "behind-the-music"}
REQUIRED_SCHEMA = {"@context", "@type", "@id", "mainEntityOfPage", "headline", "description", "image",
                   "datePublished", "inLanguage", "author", "publisher"}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self.in_title = False
        self.metas = {}
        self.links = []
        self.times = []
        self.images = []
        self.anchors = []
        self.language_switches = []
        self.jsonld = []
        self.in_jsonld = False
        self.jsonld_text = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.metas.setdefault(key.lower(), []).append(a.get("content", ""))
        elif tag == "link":
            self.links.append(a)
        elif tag == "time" and a.get("datetime"):
            self.times.append(a["datetime"])
        elif tag == "img" and a.get("src"):
            self.images.append(a["src"])
        elif tag == "a" and a.get("href"):
            self.anchors.append(a["href"])
            if "language-switch" in (a.get("class") or "").split():
                self.language_switches.append(a)
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.in_jsonld = True
            self.jsonld_text = []

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "script" and self.in_jsonld:
            self.jsonld.append("".join(self.jsonld_text))
            self.in_jsonld = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_jsonld:
            self.jsonld_text.append(data)


def report(ok, label, detail=""):
    global failures
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures += 1


def parse_date(value, field, aid, errors):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        errors.append(f"{aid}: {field} must be YYYY-MM-DD or null")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(f"{aid}: invalid calendar date in {field}")
        return None


def local_file(url, current_path):
    parsed = urlparse(url)
    if parsed.scheme or parsed.netloc:
        if parsed.netloc != "glitchkitty-official.github.io":
            return None
        path = parsed.path
    else:
        path = parsed.path
    if not path or path.startswith("#"):
        return None
    if not path.startswith("/"):
        path = str((current_path.parent / path).as_posix())
        path = "/" + path.lstrip("/")
    candidate = (ROOT / path.lstrip("/")).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError:
        return None
    if candidate.is_dir():
        candidate = candidate / "index.html"
    return candidate


def one(values, key):
    arr = values.get(key, [])
    return arr[0] if len(arr) == 1 else None


def validate_page(article, lang, errors):
    item = article[lang]
    label = f"{article['id']}/{lang}"
    path = ROOT / item["url"].lstrip("/")
    if not path.is_file():
        errors.append(f"{label}: HTML file missing at {item['url']}")
        return
    raw = path.read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(raw)
    if parser.lang != lang:
        errors.append(f"{label}: html lang must be {lang}")
    canonicals = [x.get("href") for x in parser.links if x.get("rel", "").lower() == "canonical"]
    canonical = BASE + item["url"]
    if canonicals != [canonical]:
        errors.append(f"{label}: exactly one self-referencing canonical required")
    if not parser.title.strip():
        errors.append(f"{label}: title element is empty")
    elif item.get("seoTitle", item["title"]).casefold() not in parser.title.casefold():
        errors.append(f"{label}: title element does not contain the registered SEO title")
    if not one(parser.metas, "description"):
        errors.append(f"{label}: meta description missing or duplicated")
    elif one(parser.metas, "description") != item["description"]:
        errors.append(f"{label}: meta description does not match the registry")
    for key in ("og:title", "og:description", "og:url", "og:image", "twitter:card", "twitter:title",
                "twitter:description", "twitter:image"):
        if not one(parser.metas, key):
            errors.append(f"{label}: {key} missing or duplicated")
    if one(parser.metas, "og:url") != canonical:
        errors.append(f"{label}: og:url must match canonical")
    if one(parser.metas, "og:title") != item.get("socialTitle", item["title"]):
        errors.append(f"{label}: og:title does not match the registry")
    if one(parser.metas, "og:description") != item.get("socialDescription", item["description"]):
        errors.append(f"{label}: og:description does not match the registry")
    if one(parser.metas, "twitter:title") != item.get("socialTitle", item["title"]):
        errors.append(f"{label}: twitter:title does not match the registry")
    if one(parser.metas, "twitter:description") != item.get("socialDescription", item["description"]):
        errors.append(f"{label}: twitter:description does not match the registry")
    og_image = one(parser.metas, "og:image")
    if not og_image or not og_image.startswith("https://"):
        errors.append(f"{label}: og:image must be an absolute HTTPS URL")
    if not one(parser.metas, "twitter:image") or not one(parser.metas, "twitter:image").startswith("https://"):
        errors.append(f"{label}: twitter:image must be an absolute HTTPS URL")
    expected_image = BASE + item.get("articleImage", item["image"])
    if og_image != expected_image or one(parser.metas, "twitter:image") != expected_image:
        errors.append(f"{label}: social image URLs must match the registry cover image")
    if not (ROOT / item["image"].lstrip("/")).is_file():
        errors.append(f"{label}: registry cover image does not exist: {item['image']}")
    if not one(parser.metas, "twitter:card"):
        errors.append(f"{label}: Twitter card metadata missing")
    robots = " ".join(parser.metas.get("robots", [])).lower()
    if "noindex" in robots:
        errors.append(f"{label}: published article must not contain noindex")
    expected_hrefs = {
        "en": BASE + article["en"]["url"],
        "ru": BASE + article["ru"]["url"],
        "x-default": BASE + article["en"]["url"],
    }
    for hreflang, href in expected_hrefs.items():
        found = [x.get("href") for x in parser.links if x.get("rel", "").lower() == "alternate" and x.get("hreflang") == hreflang]
        if found != [href]:
            errors.append(f"{label}: hreflang {hreflang} must point to {href}")

    target_lang = "ru" if lang == "en" else "en"
    expected_switch = article[target_lang]["url"]
    if len(parser.language_switches) != 1:
        errors.append(f"{label}: exactly one visible language switch is required")
    else:
        switch = parser.language_switches[0]
        if (switch.get("href") != expected_switch or switch.get("lang") != target_lang
                or switch.get("hreflang") != target_lang):
            errors.append(
                f"{label}: visible language switch must target {expected_switch} "
                f"with lang/hreflang={target_lang}"
            )

    if article["datePublished"] not in parser.times:
        errors.append(f"{label}: visible publication time must use datePublished")
    if "example.invalid" in raw or re.search(r"\{\{[^{}]+\}\}", raw):
        errors.append(f"{label}: unresolved placeholder or example.invalid remains")

    start, end = "<!-- NEWS:GENERATED-JSONLD:START -->", "<!-- NEWS:GENERATED-JSONLD:END -->"
    if raw.count(start) != 1 or raw.count(end) != 1 or raw.index(start) > raw.index(end):
        errors.append(f"{label}: generated JSON-LD markers missing or malformed")
    else:
        block = raw[raw.index(start):raw.index(end) + len(end)]
        scripts = re.findall(r'<script\s+type=["\']application/ld\+json["\']\s*>(.*?)</script>', block, re.I | re.S)
        if len(scripts) != 1:
            errors.append(f"{label}: exactly one generated NewsArticle JSON-LD script required")
        else:
            try:
                schema = json.loads(scripts[0])
                if not REQUIRED_SCHEMA.issubset(schema):
                    errors.append(f"{label}: JSON-LD required properties missing")
                expected = {
                    "@type": "NewsArticle", "@id": canonical + "#newsarticle",
                    "headline": item["title"], "description": item["description"],
                    "datePublished": article.get("publishedAt", article["datePublished"]), "inLanguage": lang,
                    "image": [BASE + item.get("articleImage", item["image"])],
                }
                for key, value in expected.items():
                    if schema.get(key) != value:
                        errors.append(f"{label}: JSON-LD {key} does not match registry")
                if schema.get("mainEntityOfPage", {}).get("@id") != canonical:
                    errors.append(f"{label}: JSON-LD mainEntityOfPage does not match canonical")
                for key in ("author", "publisher"):
                    if schema.get(key, {}).get("name") != "Glitch Kitty":
                        errors.append(f"{label}: JSON-LD {key} must identify Glitch Kitty")
                if article.get("dateModified") and schema.get("dateModified") != article.get("modifiedAt", article["dateModified"]):
                    errors.append(f"{label}: JSON-LD dateModified does not match registry")
                if not article.get("dateModified") and "dateModified" in schema:
                    errors.append(f"{label}: JSON-LD must omit absent dateModified")
                if any(v is None or v == "" for v in schema.values()):
                    errors.append(f"{label}: JSON-LD contains empty values")
            except Exception as exc:
                errors.append(f"{label}: invalid JSON-LD JSON ({exc})")

    # Verify local images and local navigation/article links resolve.
    for value in parser.images:
        target = local_file(value, path)
        if target is not None and not target.is_file():
            errors.append(f"{label}: local image does not exist: {value}")
    for value in parser.anchors:
        if value.startswith(("mailto:", "tel:", "javascript:")) or value.startswith("#"):
            continue
        target = local_file(value, path)
        if target is not None and not target.is_file():
            errors.append(f"{label}: local link does not resolve: {value}")


def main():
    global failures
    failures = 0
    print("Glitch Kitty News SEO Validation\n")
    errors = []
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
            raise ValueError("registry must contain an articles array")
    except Exception as exc:
        report(False, "Registry JSON", str(exc))
        print("\nRESULT: FAIL")
        return 1
    report(True, "Registry JSON")
    archive_errors = []
    for archive, feed in (("news.html", "/feed.xml"), ("ru/news.html", "/ru/feed.xml")):
        content = (ROOT / archive).read_text(encoding="utf-8")
        if 'content="index,follow"' not in content or 'content="noindex' in content:
            archive_errors.append(f"{archive}: archive must be indexable with index,follow")
        if feed not in content or 'application/rss+xml' not in content:
            archive_errors.append(f"{archive}: RSS discovery link missing")
    sitemap_content = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    for archive_url in (BASE + "/news.html", BASE + "/ru/news.html"):
        if archive_url not in sitemap_content:
            archive_errors.append(f"{archive_url}: indexable archive missing from sitemap.xml")
    template = (ROOT / "templates/news-article-template.html").read_text(encoding="utf-8")
    if 'content="noindex,nofollow"' not in template:
        archive_errors.append("article template must remain noindex,nofollow")
    if "NEWS:GENERATED-JSONLD:START" not in template or "NEWS:GENERATED-JSONLD:END" not in template:
        archive_errors.append("article template generated JSON-LD markers missing")
    report(not archive_errors, "Archive indexation, sitemap, template exclusion and RSS discovery", "; ".join(archive_errors))
    ids, urls = set(), set()
    today = date.today()
    for article in data["articles"]:
        if not isinstance(article, dict):
            errors.append("Registry entries must be objects")
            continue
        aid = article.get("id", "<missing-id>")
        if aid in ids:
            errors.append(f"{aid}: duplicate article ID")
        ids.add(aid)
        if article.get("status") not in {"draft", "published", "archived"}:
            errors.append(f"{aid}: invalid status")
        if article.get("category") not in CATEGORIES:
            errors.append(f"{aid}: invalid category")
        pub = parse_date(article.get("datePublished"), "datePublished", aid, errors)
        mod = parse_date(article.get("dateModified"), "dateModified", aid, errors)
        parse_date(article.get("eventDate"), "eventDate", aid, errors)
        if article.get("status") == "published" and not pub:
            errors.append(f"{aid}: published entry requires datePublished")
        if pub and pub > today and article.get("status") != "draft":
            errors.append(f"{aid}: future publication date is allowed only for drafts")
        if mod and pub and mod < pub:
            errors.append(f"{aid}: dateModified precedes datePublished")
        if mod and mod > today:
            errors.append(f"{aid}: dateModified cannot be in the future")
        for lang, prefix in (("en", "/news/"), ("ru", "/ru/news/")):
            item = article.get(lang)
            if not isinstance(item, dict):
                errors.append(f"{aid}: missing {lang} metadata")
                continue
            for key in ("url", "title", "description", "image", "imageAlt"):
                if not isinstance(item.get(key), str) or not item[key].strip():
                    errors.append(f"{aid}/{lang}: missing {key}")
            url = item.get("url", "")
            if not url.startswith(prefix) or not url.endswith(".html"):
                errors.append(f"{aid}/{lang}: URL must be under {prefix}")
            if url in urls:
                errors.append(f"{aid}/{lang}: duplicate article URL {url}")
            urls.add(url)
    report(not errors, "Article IDs, registry fields and dates", "; ".join(errors[:8]))
    if errors:
        print("\nRESULT: FAIL")
        return 1

    published = [a for a in data["articles"] if a["status"] == "published"]
    page_errors = []
    for article in published:
        for lang in ("en", "ru"):
            validate_page(article, lang, page_errors)
    checks = [
        ("English article metadata", not any(re.match(r"^[^:]+/en:", e) for e in page_errors)),
        ("Russian article metadata", not any(re.match(r"^[^:]+/ru:", e) for e in page_errors)),
        ("Canonical URLs", not any("canonical" in e for e in page_errors)),
        ("Hreflang relationships", not any("hreflang" in e for e in page_errors)),
        ("Open Graph metadata", not any("og:" in e for e in page_errors)),
        ("Twitter metadata", not any("Twitter" in e or "twitter:" in e for e in page_errors)),
        ("JSON-LD NewsArticle", not any("JSON-LD" in e for e in page_errors)),
        ("Local assets and links", not any("local " in e for e in page_errors)),
        ("No unresolved placeholders", not any("placeholder" in e for e in page_errors)),
    ]
    for label, passed in checks:
        report(passed, label, "" if passed else "see article-specific errors below")
    for error in page_errors:
        print("  - " + error)
    if not published:
        print("[INFO] No published article pairs yet; no article HTML is expected.")
    print(f"\nValidated {len(published)} published bilingual article pair(s).")
    print("RESULT: " + ("PASS" if failures == 0 and not page_errors else "FAIL"))
    return 0 if failures == 0 and not page_errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
