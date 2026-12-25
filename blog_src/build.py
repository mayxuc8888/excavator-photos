#!/usr/bin/env python3
"""Build the static multilingual blog under `blog/`.

Source of truth
---------------
- blog_src/data/site.json                 brand, contact, languages, UI strings
- blog_src/data/posts/<slug>/meta.json    slug, photos, captions (one per language)
- blog_src/data/posts/<slug>/<lang>.json  title, price, spec rows, body blocks
- blog_src/templates/*.html               Jinja2 templates
- blog/assets/style.css                   shared stylesheet (copied as-is)
- blog/assets/<assetKey>/<file>.jpg       photos (copied from the upload folder)

Output (committed, served by GitHub Pages)
------------------------------------------
- blog/index.html                         language chooser + latest posts
- blog/<lang>/index.html                  post list per language
- blog/<lang>/<slug>.html                 one page per post per language
- robots.txt, sitemap.xml                 at the repository root

Usage
-----
    python3 blog_src/build.py            # build everything
    python3 blog_src/build.py --check    # build, then verify output

To publish a new machine: copy its photos into blog/assets/<assetKey>/, add
blog_src/data/posts/<slug>/ with meta.json + one JSON per language, then run
the build and commit `blog/`, `robots.txt` and `sitemap.xml`.
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote_plus

from jinja2 import Environment, FileSystemLoader, select_autoescape

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent                      # repository root (gh-pages branch)
BLOG = ROOT / "blog"
DATA = SRC / "data"
TEMPLATES = SRC / "templates"

LANGS = ["ko", "en", "uz", "tg", "ky", "mn", "kk", "ru", "vi", "ar"]


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html"]),
        trim_blocks=False,
        lstrip_blocks=False,
    )


def view(env_: Environment, name: str, ctx: dict) -> str:
    html = env_.get_template(name).render(**ctx)
    # strip trailing whitespace on lines that templates leave empty
    return re.sub(r"[ \t]+\n", "\n", html)


def post_url(site: dict, lang: str, slug: str) -> str:
    return f"{site['baseUrl']}/blog/{lang}/{slug}.html"


def list_url(site: dict, lang: str) -> str:
    return f"{site['baseUrl']}/blog/{lang}/"


def alternates(base: str, path_fn) -> list[dict]:
    return [{"hreflang": code, "href": base + path_fn(code)} for code in LANGS]


def jsonld(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


def direction(lang_meta: dict, code: str) -> str:
    return lang_meta[code].get("dir", "ltr")


def arrows(dir_: str) -> dict:
    """Reading-direction-aware arrows for links."""
    if dir_ == "rtl":
        return {"arrow": "←", "arrowBack": "→"}
    return {"arrow": "→", "arrowBack": "←"}


def lang_links(langs: list[dict], code: str, href_for) -> list[dict]:
    return [
        {
            "code": l["code"],
            "label": l["label"],
            "htmlLang": l["htmlLang"],
            "english": l["english"],
            "href": href_for(l),
            "current": l["code"] == code,
        }
        for l in langs
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify the generated files")
    parser.add_argument(
        "--photos-from",
        help="copy photos from this folder (work/blog_2026-12-13/{hx400l,hx520a}_upload) "
        "into blog/assets/<assetKey>/ before building",
    )
    args = parser.parse_args()

    site = load_json(DATA / "site.json")
    base = site["baseUrl"]
    MAIN_UTM = f"{base}/?utm_source=blog10&utm_medium=blog"
    langs = site["languages"]
    lang_meta = {l["code"]: l for l in langs}
    codes = [l["code"] for l in langs]
    if codes != LANGS:
        print(f"site.json languages {codes} do not match build.py LANGS {LANGS}")
        return 2

    # ---------- optional photo import ----------
    if args.photos_from:
        src_root = Path(args.photos_from)
        for meta_path in sorted((DATA / "posts").glob("*/meta.json")):
            meta = load_json(meta_path)
            src_dir = src_root / f"{meta['assetKey']}_upload"
            if not src_dir.is_dir():
                continue
            dst_dir = BLOG / "assets" / meta["assetKey"]
            dst_dir.mkdir(parents=True, exist_ok=True)
            for photo in meta["photos"]:
                shutil.copy2(src_dir / photo["file"], dst_dir / photo["file"])
            print(f"photos: {src_dir} -> {dst_dir} ({len(meta['photos'])} files)")

    # ---------- load posts ----------
    posts = []
    for meta_path in sorted((DATA / "posts").glob("*/meta.json")):
        meta = load_json(meta_path)
        folder = meta_path.parent
        model, serial = meta["slug"].split("-")[:2]
        model = meta.get("model") or model      # 표시용 모델명(없으면 슬러그 앞부분)
        content = {code: load_json(folder / f"{code}.json") for code in LANGS}
        posts.append({"meta": meta, "content": content, "model": model.upper(), "serial": serial})
    posts.sort(key=lambda p: p["meta"]["sort"])

    templates = env()

    # ---------- per-language pages ----------
    for code in LANGS:
        ui = site["ui"][code]
        contact = {
            "name": site["contact"]["name" + code.capitalize()],
            "center": site["contact"]["center" + code.capitalize()],
            "phone": site["contact"]["phone"],
            "intl": site["contact"]["phoneIntl"],
            "tel": site["contact"]["tel"],
            "whatsapp": site["contact"]["whatsapp"],
        }
        out_dir = BLOG / code
        out_dir.mkdir(parents=True, exist_ok=True)

        # --- list page ---
        items = []
        for p in posts:
            c = p["content"][code]
            items.append(
                {
                    "href": f"{p['meta']['slug']}.html",
                    "thumb": f"../assets/{p['meta']['assetKey']}/{p['meta']['hero']}",
                    "alt": p["meta"]["photos"][0]["cap"][code],
                    "badge": c["badge"],
                    "title": c["h1"],
                    "summary": c["summary"],
                    "priceWas": c["price"]["was"],
                    "priceNow": c["price"]["now"],
                }
            )
        list_ctx = {
            "site": site,
            "lang": code,
            "htmlLang": lang_meta[code]["htmlLang"],
            "langDir": direction(lang_meta, code),
            "ogLocale": lang_meta[code]["ogLocale"],
            "langs": langs,
            "langLinks": lang_links(langs, code, lambda l: f"../{l['code']}/"),
            "arrow": arrows(direction(lang_meta, code))["arrow"],
            "arrowBack": arrows(direction(lang_meta, code))["arrowBack"],
            "ui": ui,
            "contact": contact,
            "cssUrl": "../assets/style.css",
            "iconUrl": ICON,
            "nav": {"all": MAIN_UTM, "home": "../index.html", "list": "index.html"},
            "items": items,
            "page": {
                "title": ui["listTitle"],
                # 검색결과 요약용 짧은 설명(155자 이내). 없으면 본문 리드에서 잘라 쓴다.
                "description": ui.get("listMetaDesc") or ui["listLead"][:300],
                "canonical": list_url(site, code),
                "alternates": alternates(base, lambda c: f"/blog/{c}/"),
                "xdefault": list_url(site, "ko"),
                "ogType": "website",
                "ogTitle": ui["listTitle"],
                "ogImage": f"{base}/blog/assets/{posts[0]['meta']['assetKey']}/{posts[0]['meta']['hero']}",
                "ogImageAlt": posts[0]["meta"]["photos"][0]["cap"][code],
            },
            "jsonld": jsonld(
                {
                    "@context": "https://schema.org",
                    "@type": "CollectionPage",
                    "name": ui["listTitle"],
                    "description": ui["listLead"],
                    "url": list_url(site, code),
                    "inLanguage": lang_meta[code]["htmlLang"],
                    "isPartOf": {"@type": "WebSite", "name": ui["siteName"], "url": f"{base}/blog/"},
                }
            ),
        }
        (out_dir / "index.html").write_text(view(templates, "list.html", list_ctx), encoding="utf-8")

        # --- post pages ---
        for idx, p in enumerate(posts):
            meta, c = p["meta"], p["content"][code]
            hero_photo = meta["photos"][0]
            gallery = [ph for ph in meta["photos"] if ph["file"] != meta["hero"]]
            other = posts[(idx + 1) % len(posts)]
            wa_text = quote_plus(f"Inquiry: {p['model']} #{p['serial']}")
            canonical = post_url(site, code, meta["slug"])
            images = [f"{base}/blog/assets/{meta['assetKey']}/{ph['file']}" for ph in meta["photos"][:4]]
            ctx = {
                "site": site,
                "lang": code,
                "htmlLang": lang_meta[code]["htmlLang"],
                "langDir": direction(lang_meta, code),
                "ogLocale": lang_meta[code]["ogLocale"],
                "langs": langs,
                "langLinks": lang_links(
                    langs, code, lambda l: f"../{l['code']}/{meta['slug']}.html"
                ),
                "arrow": arrows(direction(lang_meta, code))["arrow"],
                "arrowBack": arrows(direction(lang_meta, code))["arrowBack"],
                "ui": ui,
                "contact": contact,
                "cssUrl": "../assets/style.css",
                "assetBase": "../assets/",
                "iconUrl": ICON,
                "nav": {
                    "all": MAIN_UTM,
                    "home": "../index.html",
                    "list": "index.html",
                    "other": f"{other['meta']['slug']}.html",
                },
                "post": meta,
                "c": c,
                "heroCaption": hero_photo["cap"][code],
                "galleryPhotos": gallery,
                "otherPost": other["content"][code],
                "waText": wa_text,
                "page": {
                    "title": c["seoTitle"],
                    "description": c["description"],
                    "canonical": canonical,
                    "alternates": alternates(base, lambda x: f"/blog/{x}/{meta['slug']}.html"),
                    "xdefault": post_url(site, "ko", meta["slug"]),
                    "ogType": "article",
                    "ogTitle": c["h1"],
                    "ogImage": f"{base}/blog/assets/{meta['assetKey']}/{meta['hero']}",
                    "ogImageAlt": hero_photo["cap"][code],
                },
                "jsonld": jsonld(
                    {
                        "@context": "https://schema.org",
                        "@type": "Product",
                        "name": f"{meta.get('brand', 'Hyundai')} {p['model']} #{p['serial']}",
                        "description": c["description"],
                        "image": images,
                        "sku": p["serial"],
                        "brand": {"@type": "Brand", "name": meta.get('brand', 'Hyundai')},
                        "category": "Used excavator",
                        "offers": {
                            "@type": "Offer",
                            "price": str(c["price"]["num"]),
                            "priceCurrency": "KRW",
                            "availability": "https://schema.org/InStock",
                            "url": canonical,
                            "seller": {
                                "@type": "Organization",
                                "name": contact["center"],
                                "telephone": site["contact"]["phoneIntl"],
                            },
                        },
                    }
                ),
            }
            (out_dir / f"{meta['slug']}.html").write_text(view(templates, "post.html", ctx), encoding="utf-8")

    # ---------- chooser (blog/index.html) ----------
    ui = site["ui"]["ko"]
    contact = {
        "name": site["contact"]["nameKo"],
        "center": site["contact"]["centerKo"],
        "phone": site["contact"]["phone"],
        "intl": site["contact"]["phoneIntl"],
        "tel": site["contact"]["tel"],
        "whatsapp": site["contact"]["whatsapp"],
    }
    chooser_items = [
        {
            "href": f"ko/{p['meta']['slug']}.html",
            "thumb": f"assets/{p['meta']['assetKey']}/{p['meta']['hero']}",
            "title": p["content"]["ko"]["h1"],
            "priceNow": p["content"]["ko"]["price"]["now"],
        }
        for p in posts
    ]
    chooser_ctx = {
        "site": site,
        "lang": "ko",
        "htmlLang": "ko",
        "langDir": "ltr",
        "ogLocale": "ko_KR",
        "langs": langs,
        "langLinks": lang_links(langs, "ko", lambda l: f"{l['code']}/"),
        "arrow": "→",
        "arrowBack": "←",
        "ui": ui,
        "contact": contact,
        "cssUrl": "assets/style.css",
        "iconUrl": ICON,
        "nav": {"all": MAIN_UTM, "home": "index.html", "list": "ko/index.html"},
        "items": chooser_items,
        "page": {
            "title": "중고 굴삭기 매물 소개 — 10개 국어 | 현대 음성중고유통센터",
            "description": "현대 음성중고유통센터 중고 굴삭기 10대를 10개 국어로 소개. HX220A 2023년식 1억 1,500만 원, HX400L 2억 6,500만 원, DX55-5K 2,900만 원 등.",
            "canonical": f"{base}/blog/",
            "alternates": alternates(base, lambda c: f"/blog/{c}/"),
            "xdefault": f"{base}/blog/",
            "ogType": "website",
            "ogTitle": "중고 굴삭기 매물 소개 — 10개 국어",
            "ogImage": f"{base}/blog/assets/{posts[0]['meta']['assetKey']}/{posts[0]['meta']['hero']}",
            "ogImageAlt": "Hyundai used excavator",
        },
        "jsonld": jsonld(
            {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": ui["siteName"],
                "url": f"{base}/blog/",
                "inLanguage": LANGS,
            }
        ),
    }
    (BLOG / "index.html").write_text(view(templates, "chooser.html", chooser_ctx), encoding="utf-8")

    # ---------- robots.txt ----------
    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")

    # ---------- sitemap.xml ----------
    entries: list[tuple[str, list[tuple[str, str]], str]] = []

    def add(loc: str, alts: list[tuple[str, str]]) -> None:
        entries.append((loc, alts, "2026-12-16"))

    add(f"{base}/", [("ko", f"{base}/")])
    add(f"{base}/blog/", [(c, f"{base}/blog/{c}/") for c in LANGS])
    for code in LANGS:
        add(f"{base}/blog/{code}/", [(c, f"{base}/blog/{c}/") for c in LANGS])
    for p in posts:
        alts = [(c, post_url(site, c, p["meta"]["slug"])) for c in LANGS]
        for code in LANGS:
            add(post_url(site, code, p["meta"]["slug"]), alts)

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    for loc, alts, lastmod in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{loc}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        for hreflang, href in alts:
            lines.append(f'    <xhtml:link rel="alternate" hreflang="{hreflang}" href="{href}"/>')
        lines.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{alts[0][1]}"/>')
        lines.append("  </url>")
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---------- report ----------
    total = sum(1 for _ in BLOG.rglob("*.html"))
    print(f"built {total} html pages in {BLOG}")
    print(f"robots.txt, sitemap.xml ({len(entries)} urls) written to {ROOT}")

    if args.check:
        return check(site, posts)
    return 0


ICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E"
    "%3Ctext y='.9em' font-size='88'%3E%F0%9F%9A%9C%3C/text%3E%3C/svg%3E"
)

# 검색결과에서 잘리지 않는 길이(제목 65자·설명 160자)
TITLE_LIMIT = 65
DESC_LIMIT = 160


def check(site: dict, posts: list[dict]) -> int:
    problems = []
    langs = site["languages"]
    lang_meta = {l["code"]: l for l in langs}
    n_lang = len(LANGS)
    hreflang_need = n_lang + 1  # one per language + x-default

    # main site + chooser
    if not (ROOT / "index.html").is_file():
        problems.append("missing main index.html")
    chooser = BLOG / "index.html"
    if not chooser.is_file():
        problems.append(f"missing {chooser}")
    else:
        html = chooser.read_text(encoding="utf-8")
        if html.count('hreflang="') < hreflang_need:
            problems.append(f"{chooser} has fewer than {hreflang_need} hreflang links")
        for l in langs:
            if f'href="{l["code"]}/"' not in html:
                problems.append(f"{chooser} does not link to {l['code']}/")

    post_pages = 0
    for code in LANGS:
        lm = lang_meta[code]
        expect_dir = lm.get("dir", "ltr")
        html_open = f'<html lang="{lm["htmlLang"]}" dir="{expect_dir}">'

        # --- list page ---
        idx = BLOG / code / "index.html"
        if not idx.is_file():
            problems.append(f"missing {idx}")
        else:
            html = idx.read_text(encoding="utf-8")
            if html_open not in html:
                problems.append(f"{idx} does not open with {html_open}")
            if html.count('rel="alternate" hreflang="') != hreflang_need:
                problems.append(
                    f"{idx} hreflang count {html.count('rel="alternate" hreflang="')} != {hreflang_need}"
                )
            if code != "ko":
                if "음성중고유통센터" in html:
                    problems.append(f"{idx} still shows the Korean center name")
                if "KEEC" not in html or "HYUNDAI ROBEX PARK, Sales Director" not in html:
                    problems.append(f"{idx} lacks KEEC / HYUNDAI ROBEX PARK, Sales Director")

        # --- post pages ---
        for p in posts:
            f = BLOG / code / f"{p['meta']['slug']}.html"
            if not f.is_file():
                problems.append(f"missing {f}")
                continue
            post_pages += 1
            html = f.read_text(encoding="utf-8")
            plain = html_lib.unescape(html)
            c = p["content"][code]
            for needle in (
                c["price"]["now"],
                c["seoTitle"],
                c["ctaNote"],
                p["meta"]["photos"][0]["cap"][code],
                'hreflang="x-default"',
                f'"price": "{c["price"]["num"]}"',
                f"https://wa.me/{site['contact']['whatsapp']}",
                f"tel:{site['contact']['tel']}",
                html_open,
            ):
                if needle not in plain:
                    problems.append(f"{f.name} ({code}) lacks {needle!r}")
            if html.count('rel="alternate" hreflang="') != hreflang_need:
                problems.append(
                    f"{f.name} ({code}) hreflang count {html.count('rel="alternate" hreflang="')} != {hreflang_need}"
                )
            if "rel=\"canonical\"" not in html:
                problems.append(f"{f} has no canonical")
            if code != "ko":
                if "음성중고유통센터" in html:
                    problems.append(f"{f.name} ({code}) still shows the Korean center name")
                if "KEEC" not in html or "HYUNDAI ROBEX PARK, Sales Director" not in html:
                    problems.append(f"{f.name} ({code}) lacks KEEC / HYUNDAI ROBEX PARK, Sales Director")
                if "Hyunmin Park" in html:
                    problems.append(f"{f.name} ({code}) still shows the old director name")
            for ph in p["meta"]["photos"]:
                img = BLOG / "assets" / p["meta"]["assetKey"] / ph["file"]
                if not img.is_file():
                    problems.append(f"missing photo {img}")
                    break

    for extra in (ROOT / "robots.txt", ROOT / "sitemap.xml"):
        if not extra.is_file():
            problems.append(f"missing {extra}")

    # --- root page technical SEO ---
    root_html = (ROOT / "index.html").read_text(encoding="utf-8")
    for needle in (
        '<meta name="description"',
        'rel="canonical"',
        '<meta name="robots"',
        'property="og:title"',
        'property="og:url"',
        'application/ld+json',
    ):
        if needle not in root_html:
            problems.append(f"index.html lacks {needle}")

    # --- 검색결과 잘림 방지(소프트 검경): 제목 65자·설명 160자 이내 ---
    warnings = []
    for f in sorted(BLOG.rglob("*.html")):
        html = f.read_text(encoding="utf-8")
        t = re.search(r"<title>(.*?)</title>", html, re.S)
        d = re.search(r'<meta name="description" content="(.*?)">', html, re.S)
        if t and len(html_lib.unescape(t.group(1)).strip()) > TITLE_LIMIT:
            warnings.append(f"{f.relative_to(ROOT)}: title {len(html_lib.unescape(t.group(1)).strip())} chars")
        if d and len(html_lib.unescape(d.group(1)).strip()) > DESC_LIMIT:
            warnings.append(f"{f.relative_to(ROOT)}: description {len(html_lib.unescape(d.group(1)).strip())} chars")

    # --- sitemap.json-like checks ---
    sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    expected_urls = 2 + n_lang + len(posts) * n_lang  # main + /blog/ + lists + posts
    url_count = sm.count("<url>")
    if url_count != expected_urls:
        problems.append(f"sitemap has {url_count} urls, expected {expected_urls}")
    for code in LANGS:
        if f"{site['baseUrl']}/blog/{code}/</loc>" not in sm:
            problems.append(f"sitemap lacks /blog/{code}/")
    for p in posts:
        for code in LANGS:
            if f"{site['baseUrl']}/blog/{code}/{p['meta']['slug']}.html</loc>" not in sm:
                problems.append(f"sitemap lacks {code}/{p['meta']['slug']}.html")
    if sm.count('hreflang="x-default"') != url_count:
        problems.append("sitemap: not every url carries an x-default alternate")
    # every url except the Korean-only main page lists all languages + x-default
    blocks = sm.split("  <url>")[1:]
    main_block = blocks[0] if blocks else ""
    if f'<loc>{site["baseUrl"]}/</loc>' not in main_block:
        problems.append("sitemap: first url is not the main page")
    if main_block.count('hreflang="') != 2:
        problems.append("sitemap: main page should list ko + x-default only")
    for b in blocks[1:]:
        if b.count('hreflang="') != hreflang_need:
            loc = b.split("<loc>")[1].split("</loc>")[0] if "<loc>" in b else "?"
            problems.append(f"sitemap: {loc} has {b.count('hreflang="')} hreflang links, expected {hreflang_need}")
    expected_links = 2 + (url_count - 1) * hreflang_need
    if sm.count('hreflang="') != expected_links:
        problems.append(
            f"sitemap: {sm.count('hreflang="')} hreflang links, expected {expected_links}"
        )

    if warnings:
        print(f"\nWARN: {len(warnings)} meta length warning(s) — search results may cut them")
        for w in warnings[:10]:
            print(" -", w)
        if len(warnings) > 10:
            print(f" ... and {len(warnings) - 10} more")
    if problems:
        print("\nCHECK FAILED:")
        for pr in problems:
            print(" -", pr)
        return 1
    print(
        f"CHECK OK: {2 + n_lang + post_pages} pages "
        f"(main + /blog/ + {n_lang} lists + {post_pages} posts), "
        f"{hreflang_need} hreflang links + x-default per page, "
        f"sitemap {url_count} urls, ar pages render dir=rtl"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
