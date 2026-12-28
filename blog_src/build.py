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

LANGS = ["ko", "en", "uz", "tg", "ky", "mn", "kk", "ru", "vi", "ar", "es", "ur"]
# 12개 국어: 위 10개 언어는 모든 글에 필수. 스페인어(es)·우르두어(ur)는
# 일부 활성 매물에만 번역되어 있어(점진 확장) 글별로 있어도 없어도 된다.
OPTIONAL_LANGS = {"es", "ur"}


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


def alternates(base: str, path_fn, codes=None) -> list[dict]:
    """hreflang 대체 링크. codes를 주면 그 언어 페이지만 가리킨다(없는 페이지로 보내 404를 내지 않도록)."""
    return [{"hreflang": code, "href": base + path_fn(code)} for code in (codes or LANGS)]


def jsonld(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


def direction(lang_meta: dict, code: str) -> str:
    return lang_meta[code].get("dir", "ltr")


def arrows(dir_: str) -> dict:
    """Reading-direction-aware arrows for links."""
    if dir_ == "rtl":
        return {"arrow": "←", "arrowBack": "→"}
    return {"arrow": "→", "arrowBack": "←"}


def lang_links(langs: list[dict], code: str, href_for, avail_for=None) -> list[dict]:
    return [
        {
            "code": l["code"],
            "label": l["label"],
            "htmlLang": l["htmlLang"],
            "ogLocale": l["ogLocale"],
            "english": l["english"],
            "dir": l.get("dir", "ltr"),
            "href": href_for(l),
            "available": True if avail_for is None else avail_for(l),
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
        content = {code: load_json(folder / f"{code}.json") for code in LANGS if (folder / f"{code}.json").is_file()}
        missing = [c for c in LANGS if c not in content]
        bad = [c for c in missing if c not in OPTIONAL_LANGS]
        if bad:
            print(f"{meta['slug']} lacks required language files: {bad}")
            return 2
        posts.append(
            {
                "meta": meta,
                "content": content,
                "model": model.upper(),
                "serial": serial,
                "langs": [c for c in LANGS if c in content],
            }
        )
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
        lang_posts = [p for p in posts if code in p["content"]]
        og_post = lang_posts[0] if lang_posts else posts[0]

        # --- list page ---
        items = []
        for p in lang_posts:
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
                "ogImage": f"{base}/blog/assets/{og_post['meta']['assetKey']}/{og_post['meta']['hero']}",
                "ogImageAlt": og_post["meta"]["photos"][0]["cap"].get(code) or og_post["meta"]["photos"][0]["cap"]["en"],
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
        expected = {"index.html"}
        for idx, p in enumerate(lang_posts):
            meta, c = p["meta"], p["content"][code]
            expected.add(f"{meta['slug']}.html")
            hero_photo = meta["photos"][0]
            gallery = [ph for ph in meta["photos"] if ph["file"] != meta["hero"]]
            other = lang_posts[(idx + 1) % len(lang_posts)]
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
                    langs,
                    code,
                    lambda l: (
                        f"../{l['code']}/{meta['slug']}.html"
                        if l["code"] in p["langs"]
                        else f"../{l['code']}/"   # 번역 없는 언어는 해당 언어 목록으로
                    ),
                    avail_for=lambda l: l["code"] in p["langs"],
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
                    # hreflang는 이 글에 실제로 있는 언어 페이지만 가리킨다
                    "alternates": alternates(
                        base, lambda x: f"/blog/{x}/{meta['slug']}.html", p["langs"]
                    ),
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

        # 이 언어에 없는 글이 이전 빌드에서 남아 있으면 지운다(고아 페이지·혼동 방지)
        for stale in out_dir.glob("*.html"):
            if stale.name not in expected:
                stale.unlink()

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
            "title": "중고 굴삭기 매물 소개 — 12개 국어 | 현대 음성중고유통센터",
            "description": "현대 음성중고유통센터 중고 굴삭기 판매중 165대를 12개 국어(우르두어·스페인어 추가)로 소개. HX220A 1억 1,500만 원, HW145, HW155, HX300 등. 010-2503-5642",
            "canonical": f"{base}/blog/",
            "alternates": alternates(base, lambda c: f"/blog/{c}/"),
            "xdefault": f"{base}/blog/",
            "ogType": "website",
            "ogTitle": "중고 굴삭기 매물 소개 — 12개 국어",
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
        entries.append((loc, alts, "2026-12-28"))

    add(f"{base}/", [("ko", f"{base}/")])
    add(f"{base}/blog/", [(c, f"{base}/blog/{c}/") for c in LANGS])
    for code in LANGS:
        add(f"{base}/blog/{code}/", [(c, f"{base}/blog/{c}/") for c in LANGS])
    for p in posts:
        # 글별로 실제 번역이 있는 언어만 (es·ur는 번역된 글만)
        alts = [(c, post_url(site, c, p["meta"]["slug"])) for c in p["langs"]]
        for code in p["langs"]:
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
    list_hreflang_need = n_lang + 1  # 12개 언어 + x-default
    base = site["baseUrl"]

    # main site + chooser
    if not (ROOT / "index.html").is_file():
        problems.append("missing main index.html")
    chooser = BLOG / "index.html"
    if not chooser.is_file():
        problems.append(f"missing {chooser}")
    else:
        html = chooser.read_text(encoding="utf-8")
        if html.count('rel="alternate" hreflang="') != list_hreflang_need:
            problems.append(
                f"{chooser} hreflang count {html.count('rel="alternate" hreflang="')} != {list_hreflang_need}"
            )
        for l in langs:
            if f'href="{l["code"]}/"' not in html:
                problems.append(f"{chooser} does not link to {l['code']}/")

    post_pages = 0
    for code in LANGS:
        lm = lang_meta[code]
        expect_dir = lm.get("dir", "ltr")
        html_open = f'<html lang="{lm["htmlLang"]}" dir="{expect_dir}">'
        lang_posts = [p for p in posts if code in p["content"]]

        # --- list page ---
        idx = BLOG / code / "index.html"
        if not idx.is_file():
            problems.append(f"missing {idx}")
        else:
            html = idx.read_text(encoding="utf-8")
            if html_open not in html:
                problems.append(f"{idx} does not open with {html_open}")
            if html.count('rel="alternate" hreflang="') != list_hreflang_need:
                problems.append(
                    f"{idx} hreflang count {html.count('rel="alternate" hreflang="')} != {list_hreflang_need}"
                )
            cards = html.count('class="card"')
            if cards != len(lang_posts):
                problems.append(f"{idx} has {cards} cards, expected {len(lang_posts)}")
            for p in lang_posts:
                if f'href="{p["meta"]["slug"]}.html"' not in html:
                    problems.append(f"{idx} does not list {p['meta']['slug']}")
            for p in posts:
                if code not in p["content"] and f'href="{p["meta"]["slug"]}.html"' in html:
                    problems.append(f"{idx} links to untranslated {p['meta']['slug']}")
            if code != "ko":
                if "음성중고유통센터" in html:
                    problems.append(f"{idx} still shows the Korean center name")
                if "KEEC" not in html or "HYUNDAI ROBEX PARK, Sales Director" not in html:
                    problems.append(f"{idx} lacks KEEC / HYUNDAI ROBEX PARK, Sales Director")

        # --- post pages ---
        for p in posts:
            f = BLOG / code / f"{p['meta']['slug']}.html"
            if code not in p["content"]:
                if f.is_file():
                    problems.append(f"stale page without data: {f}")
                continue
            if not f.is_file():
                problems.append(f"missing {f}")
                continue
            post_pages += 1
            html = f.read_text(encoding="utf-8")
            plain = html_lib.unescape(html)
            c = p["content"][code]
            need = len(p["langs"]) + 1  # 이 글에 있는 언어 + x-default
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
            if html.count('rel="alternate" hreflang="') != need:
                problems.append(
                    f"{f.name} ({code}) hreflang count {html.count('rel="alternate" hreflang="')} != {need}"
                )
            if 'rel="canonical"' not in html:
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

    # --- hreflang: 중복 없음 + 모든 대체 링크가 실제 파일을 가리킴 ---
    alt_re = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">')
    href_re = re.compile(r'(?:href|src)="([^"]+)"')
    blog_root = BLOG.resolve()
    for f in sorted(BLOG.rglob("*.html")):
        html = f.read_text(encoding="utf-8")
        alts = alt_re.findall(html)
        seen = [c for c, _ in alts]
        if len(seen) != len(set(seen)):
            problems.append(f"{f.relative_to(ROOT)}: duplicate hreflang codes")
        for c, href in alts:
            if not href.startswith(base + "/"):
                problems.append(f"{f.relative_to(ROOT)}: hreflang {c} href off-site: {href}")
                continue
            rel = href[len(base) + 1:]
            local = ROOT / rel
            if rel.endswith("/"):
                local = local / "index.html"
            if not local.is_file():
                problems.append(f"{f.relative_to(ROOT)}: hreflang {c} -> missing {rel}")
        # --- 내부 링크 404 검사 ---
        for u in href_re.findall(html):
            u = html_lib.unescape(u)
            if u.startswith(("http://", "https://", "//", "mailto:", "tel:", "data:", "#", "javascript:")):
                continue
            path_part = u.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            target = (f.parent / path_part).resolve()
            if path_part.endswith("/"):
                target = target / "index.html"
            try:
                target.relative_to(blog_root)
            except ValueError:
                # 메인 사이트(저장소 루트)로 가는 ../index.html 등은 허용하고 실재만 확인
                if not target.is_file():
                    problems.append(f"{f.relative_to(ROOT)} links outside blog/ and is missing: {u}")
                continue
            if not target.is_file():
                problems.append(f"broken link in {f.relative_to(ROOT)}: {u}")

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

    # --- sitemap checks ---
    sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    total_post_pages = sum(len(p["langs"]) for p in posts)
    expected_urls = 2 + n_lang + total_post_pages  # main + /blog/ + lists + posts
    url_count = sm.count("<url>")
    if url_count != expected_urls:
        problems.append(f"sitemap has {url_count} urls, expected {expected_urls}")
    for code in LANGS:
        if f"{base}/blog/{code}/</loc>" not in sm:
            problems.append(f"sitemap lacks /blog/{code}/")
    for p in posts:
        for code in LANGS:
            has = f"{base}/blog/{code}/{p['meta']['slug']}.html</loc>" in sm
            if code in p["langs"] and not has:
                problems.append(f"sitemap lacks {code}/{p['meta']['slug']}.html")
            if code not in p["langs"] and has:
                problems.append(f"sitemap lists untranslated {code}/{p['meta']['slug']}.html")
    if sm.count('hreflang="x-default"') != url_count:
        problems.append("sitemap: not every url carries an x-default alternate")
    blocks = sm.split("  <url>")[1:]
    main_block = blocks[0] if blocks else ""
    if f'<loc>{base}/</loc>' not in main_block:
        problems.append("sitemap: first url is not the main page")
    if main_block.count('hreflang="') != 2:
        problems.append("sitemap: main page should list ko + x-default only")
    post_langs_by_url = {
        post_url(site, code, p["meta"]["slug"]): p["langs"] for p in posts for code in p["langs"]
    }
    list_urls = {f"{base}/blog/{c}/" for c in LANGS} | {f"{base}/blog/"}
    for b in blocks[1:]:
        loc = b.split("<loc>")[1].split("</loc>")[0] if "<loc>" in b else "?"
        cnt = b.count('hreflang="')
        if loc in list_urls:
            need = list_hreflang_need
        elif loc in post_langs_by_url:
            need = len(post_langs_by_url[loc]) + 1
        else:
            problems.append(f"sitemap: unexpected url {loc}")
            continue
        if cnt != need:
            problems.append(f"sitemap: {loc} has {cnt} hreflang links, expected {need}")
    expected_links = 2 + (n_lang + 1) * list_hreflang_need + sum(
        len(p["langs"]) * (len(p["langs"]) + 1) for p in posts
    )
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
        for pr in problems[:60]:
            print(" -", pr)
        if len(problems) > 60:
            print(f" ... and {len(problems) - 60} more")
        return 1
    es_posts = sum(1 for p in posts if "es" in p["langs"])
    ur_posts = sum(1 for p in posts if "ur" in p["langs"])
    print(
        f"CHECK OK: {2 + n_lang + post_pages} pages "
        f"(main + /blog/ + {n_lang} lists + {post_pages} posts; es {es_posts} / ur {ur_posts}), "
        f"hreflang per post = available languages + x-default, "
        f"sitemap {url_count} urls, 0 broken internal links, ur+ar pages dir=rtl"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
