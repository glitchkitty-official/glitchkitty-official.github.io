# Glitch Kitty News — publication workflow

This folder contains the bilingual publication registry and the scripts that generate the News technical files. The website remains a static GitHub Pages site: no CMS, database, backend or paid service is involved.

## Source of truth

Edit **`news/articles.json`** to register an article pair. Do not hand-edit generated RSS feeds, the generated sitemap, or generated JSON-LD blocks.

The registry currently contains an empty `articles` array. This is intentional: Stage 2 creates infrastructure only and does not publish a sample or test article.

Each entry represents one editorial story with English and Russian page metadata:

- `id`: unique lowercase kebab-case identifier.
- `status`: `draft`, `published` or `archived`.
- `category`: one of `announcements`, `albums-releases`, `music-videos`, `project-updates`, `behind-the-music`.
- `datePublished`: actual article publication date, `YYYY-MM-DD`.
- `dateModified`: `YYYY-MM-DD` only after a substantial editorial update; otherwise `null`.
- `eventDate`: optional event/release date, independent of the article publication date; otherwise `null`.
- `featured`: boolean, for archive presentation.
- `en` and `ru`: each contains `url`, `title`, `description`, `image` and `imageAlt`.

Both language pages are required for a published pair. English URLs must live under `/news/`; Russian URLs under `/ru/news/`. Use the same article ID for both versions. Use a real image path under the website, and make sure the image file is committed.

## Where article files go

Create the English article at the exact path registered in `en.url`, normally `news/your-article-slug.html`. Create the Russian article at `ru.url`, normally `ru/news/your-article-slug.html`.

Start from `templates/news-article-template.html`. Replace all template tokens and instructional examples with real, checked content. Localize visible text and navigation. The template is deliberately `noindex,nofollow`; copied article pages must receive their own canonical, metadata and robots directive.

## Dates

`datePublished` is when the article itself is first published. It is not the album release date, event date, teaser date or announcement subject date. Keep `eventDate` separate.

Only set `dateModified` after a meaningful editorial change. Do not change it because a script ran, an image was regenerated, or the page was redeployed. The original `datePublished` never changes on an edit.

Published entries cannot have a future publication date. Drafts may have a planned date, but drafts are excluded from feeds and sitemap.

## What automation generates

The GitHub Actions workflow runs `news/scripts/build_news.py`:

1. Reads and checks the registry.
2. Builds the English `/feed.xml` and Russian `/ru/feed.xml` RSS 2.0 feeds from published entries only.
3. Rebuilds `sitemap.xml` from the manually maintained `news/sitemap-static.json` plus published article pairs. The static list preserves the site's existing indexable pages. Article pairs receive reciprocal `en`, `ru` and `x-default` sitemap alternates.
4. Inserts or replaces one marked `NewsArticle` JSON-LD block in each published HTML page. It changes only that marked block; article body and other head metadata are not rewritten.
5. Writes files only when their contents differ.

RSS `pubDate` uses `datePublished`. Stable article URLs are RSS GUIDs. Feeds, archives and templates are not sitemap entries. A meaningful `dateModified` becomes sitemap `lastmod`; no current date is fabricated.

The RSS archive discovery links and small subscription links are already present on both archive pages.

## SEO requirements for each published page

Before changing an entry to `published`, ensure both pages contain:

- Correct `<html lang="en">` or `<html lang="ru">`.
- Exactly one self-referencing canonical URL.
- A meaningful unique title and meta description.
- Open Graph title, description, canonical URL and absolute HTTPS image URL.
- Twitter card, title, description and image metadata.
- Reciprocal `hreflang="en"`, `hreflang="ru"` and `hreflang="x-default"` links. The x-default URL is the English article.
- Visible `<time datetime="YYYY-MM-DD">` matching `datePublished`.
- No `noindex` directive.
- No `example.invalid` or unresolved `{{PLACEHOLDER}}` tokens.
- Working local links and image paths.

Do not hand-write the generated NewsArticle JSON-LD. The generator owns the block between `NEWS:GENERATED-JSONLD` markers. It sets the author and publisher to Glitch Kitty and uses registry metadata.

## Validation and GitHub Actions

The workflow is `.github/workflows/news-pipeline.yml`. It runs on relevant pushes to `main`, relevant pull requests, and manual `workflow_dispatch`.

It checks registry JSON, generates the outputs, runs `news/scripts/validate_articles.py`, validates XML, checks duplicate feed IDs/URLs and sitemap exclusions, then commits changed generated files on a direct push to `main`.

The workflow uses the built-in `GITHUB_TOKEN` and only `contents: write`. GitHub suppresses new workflow runs triggered by commits made with the built-in token, preventing a self-trigger loop. The commit is still an ordinary branch commit and remains compatible with the repository's existing GitHub Pages branch publishing; this workflow does not alter Pages settings or deployment configuration. Pull-request runs validate generated output but do not push commits.

To run it manually: open **Actions → News publication pipeline → Run workflow**.

A green run means generation, article SEO checks and XML integrity checks passed. A red run includes the failing article/language/field in the log; fix the registry or page source and push again. The generator's changes are committed only after all validation steps pass.

## Practical publication checklist

1. Copy the article template into both language-specific article paths.
2. Write and fact-check the English and Russian article content.
3. Replace every template token; remove unused optional blocks and all instructional comments.
4. Add the real cover image(s) to the repository and optimize them for the web.
5. Set the page language, canonical, reciprocal hreflang, OG and Twitter metadata.
6. Set visible publication date to the actual publication date; keep event/release date separate.
7. Ensure the article pages are indexable (`index,follow` or no robots meta), unlike the archive pages and template.
8. Add one bilingual pair to `news/articles.json` with `status: "draft"` while preparing it.
9. Review the generated diff locally or through the PR checks. Change status to `published` only when both pages are ready to go live together.
10. Push/merge the publication change. GitHub Actions generates feeds, sitemap and JSON-LD, validates them, and commits generated files if needed.
11. Confirm the News pipeline and the repository's existing Pages deployment completed successfully.

## Common errors

- **Missing article HTML:** the path in the registry does not match the committed file path.
- **Invalid date:** use a real calendar date in `YYYY-MM-DD`; `dateModified` cannot be earlier than `datePublished`.
- **Future publication date:** future dates are allowed only for drafts.
- **Canonical/hreflang mismatch:** use absolute URLs on `https://glitchkitty-official.github.io`; each language canonical points to itself, while hreflang points to both versions and x-default to English.
- **Missing OG/Twitter fields:** add the required tags to both pages; OG image must be an absolute HTTPS URL.
- **Missing local asset/link:** commit the referenced file or correct the path.
- **JSON-LD mismatch:** do not edit the generated block manually; correct the registry and rerun the pipeline.
- **Placeholder detected:** replace all template tokens and remove `example.invalid` links before publishing.
- **Duplicate ID or URL:** each article pair needs a unique ID and unique EN/RU page paths.

## Static sitemap maintenance

When a permanent, indexable non-blog page is intentionally added or removed, update `news/sitemap-static.json`. Do not put News archives, templates, feeds or individual article URLs there. Article URLs are generated from the publication registry.
