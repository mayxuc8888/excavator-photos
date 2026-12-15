#!/usr/bin/env python3
"""Apply the HW155A draft to the blog repository (run only after the price is confirmed).

What it does, in order
----------------------
1. copies work/hw155/assets/*.jpg        -> <repo>/blog/assets/hw155a/
2. copies work/hw155/draft/meta.json + 10 language files
                                         -> <repo>/blog_src/data/posts/hw155a-0516-2023/
3. gives HW155A `sort` 0 and shifts every existing post with sort >= 0 by one
   (only the "sort" number is rewritten, the rest of each meta.json is untouched)
4. appends HW155A to the hard-coded chooser description in blog_src/build.py
5. updates the "N machines" wording in site.json (chooserLead) from N to N+1
   in all 10 languages
6. runs `python3 blog_src/build.py --check`

Usage
-----
    python3 apply.py --repo /path/to/repo            # dry run: report only
    python3 apply.py --repo /path/to/repo --apply    # do it
    python3 apply.py --repo <copy> --apply --skip-build   # copied tree, no build
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HW = HERE.parent
ASSETS = HW / "assets"
DRAFT = HERE
SLUG = "hw155a-0516-2023"
ASSET_KEY = "hw155a"

# "N machines" wording used in site.json -> chooserLead, per language
# index = count - 1, phrases copied from the actual sentence so the match is exact
COUNT_WORDS = {
    "ko": [f"매물 {n}대의" for n in range(1, 8)],
    "en": ["one featured machine", "two featured machines", "three featured machines",
           "four featured machines", "five featured machines", "six featured machines",
           "seven featured machines"],
    "uz": ["bitta tanlangan texnika", "ikkita tanlangan texnika", "uchta tanlangan texnika",
           "to'rtta tanlangan texnika", "beshta tanlangan texnika", "oltita tanlangan texnika",
           "yettita tanlangan texnika"],
    "tg": ["як техникаи", "ду техникаи", "се техникаи", "чор техникаи",
           "панҷ техникаи", "шаш техникаи", "ҳафт техникаи"],
    "ky": ["бир тандалган техника", "эки тандалган техника", "үч тандалган техника",
           "төрт тандалган техника", "беш тандалган техника", "алты тандалган техника",
           "жети тандалган техника"],
    "mn": [f"{n} техникийн" for n in range(1, 8)],
    "kk": [f"{n} таңдаулы" for n in range(1, 8)],
    "ru": ["одной машины", "двух машин", "трёх машин", "четырёх машин",
           "пяти машин", "шести машин", "семи машин"],
    "vi": ["một chiếc máy", "hai chiếc máy", "ba chiếc máy", "bốn chiếc máy",
           "năm chiếc máy", "sáu chiếc máy", "bảy chiếc máy"],
    "ar": ["المعدة الواحدة", "المعدتين", "المعدات الثلاث", "المعدات الأربع",
           "المعدات الخمس", "المعدات الست", "المعدات السبع"],
}

# some languages word the count differently in a second place of the sentence
COUNT_WORDS_ALT = {
    "mn": [f"{n} онцлох" for n in range(1, 8)],
}


def posts(repo: Path) -> list[Path]:
    return sorted((repo / "blog_src" / "data" / "posts").glob("*/meta.json"))


def plan(repo: Path) -> list[str]:
    out = []
    out.append(f"assets: {len(list(ASSETS.glob('*.jpg')))} jpg -> {repo / 'blog/assets' / ASSET_KEY}")
    out.append(f"post:   {DRAFT} -> {repo / 'blog_src/data/posts' / SLUG}")
    for m in posts(repo):
        if m.parent.name == SLUG:
            continue
        d = json.loads(m.read_text(encoding="utf-8"))
        out.append(f"sort:   {m.parent.name}: {d['sort']} -> {d['sort'] + 1 if d['sort'] >= 0 else d['sort']}")
    out.append("build.py: append HW155 to the chooser description (if missing)")
    out.append("site.json: chooserLead machine count N -> N+1 (10 languages)")
    return out


def apply(repo: Path, skip_build: bool = False) -> int:
    posts_dir = repo / "blog_src" / "data" / "posts"
    if (posts_dir / SLUG).exists():
        print(f"! {posts_dir / SLUG} already exists — refusing to overwrite", file=sys.stderr)
        return 2

    n_before = len([m for m in posts(repo) if m.parent.name != SLUG])

    # 1. photos
    dst = repo / "blog" / "assets" / ASSET_KEY
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(ASSETS.glob("*.jpg")):
        shutil.copy2(f, dst / f.name)
    print(f"copied {len(list(ASSETS.glob('*.jpg')))} photos -> {dst}")

    # 2. post folder
    shutil.copytree(DRAFT, posts_dir / SLUG, ignore=shutil.ignore_patterns("gen.py", "__pycache__", "*.pyc"))
    print(f"copied post -> {posts_dir / SLUG}")

    # 3. sort numbers
    for m in posts(repo):
        if m.parent.name == SLUG:
            continue
        text = m.read_text(encoding="utf-8")
        cur = json.loads(text)["sort"]
        if cur < 0:
            continue
        new_text, n = re.subn(r'("sort":\s*)(-?\d+)', lambda mo: f'{mo.group(1)}{int(mo.group(2)) + 1}', text, count=1)
        if n != 1:
            print(f"! could not rewrite sort in {m}", file=sys.stderr)
            return 3
        m.write_text(new_text, encoding="utf-8")
        print(f"sort {m.parent.name}: {cur} -> {cur + 1}")

    # 4. chooser description inside build.py
    build = repo / "blog_src" / "build.py"
    text = build.read_text(encoding="utf-8")
    if "HW155" not in text:
        ko = json.loads((posts_dir / SLUG / "ko.json").read_text(encoding="utf-8"))
        now = ko["price"]["now"]
        anchor = "10개 국어로 제공합니다."
        i = text.find(anchor)
        if i < 0:
            print("! chooser description not found in build.py — add HW155A by hand", file=sys.stderr)
            return 4
        j = text.find('"', i)
        if j < 0:
            print("! chooser description end not found in build.py", file=sys.stderr)
            return 4
        insert = f", HW155 2023년식 8,252시간 {now}."
        if text[i:j].rstrip().endswith("."):
            text = text[:j - 1] + insert + text[j:]
        else:
            text = text[:j] + insert + text[j:]
        build.write_text(text, encoding="utf-8")
        print("build.py: chooser description updated")
    else:
        print("build.py: HW155 already mentioned — left as is")

    # 5. site.json chooserLead count
    site_json = repo / "blog_src" / "data" / "site.json"
    stext = site_json.read_text(encoding="utf-8")
    for lang, words in COUNT_WORDS.items():
        tables = [words] + ([COUNT_WORDS_ALT[lang]] if lang in COUNT_WORDS_ALT else [])
        hit = None
        for table in tables:
            order = [n_before - 1] + [i for i in range(len(table) - 1) if i != n_before - 1]
            for idx in order:
                if 0 <= idx < len(table) - 1 and table[idx] in stext:
                    hit = (table[idx], table[idx + 1])
                    break
            if hit:
                break
        if hit:
            n_hits = stext.count(hit[0])
            stext = stext.replace(hit[0], hit[1])
            print(f"site.json[{lang}]: '{hit[0]}' -> '{hit[1]}' ({n_hits}x)")
        else:
            print(f"! site.json[{lang}]: count wording for {n_before} not found (already updated?)", file=sys.stderr)
    site_json.write_text(stext, encoding="utf-8")

    # 6. build + check
    if skip_build:
        print("skipped build (--skip-build)")
        return 0
    r = subprocess.run([sys.executable, "blog_src/build.py", "--check"], cwd=repo)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--skip-build", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo).resolve()
    if not (repo / "blog_src" / "build.py").is_file():
        print(f"{repo} does not look like the blog repository", file=sys.stderr)
        return 1
    if not args.apply:
        for line in plan(repo):
            print("would:", line)
        return 0
    return apply(repo, skip_build=args.skip_build)


if __name__ == "__main__":
    raise SystemExit(main())
