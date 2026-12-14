#!/usr/bin/env python3
"""Apply the HW210 draft to the blog repository (run only after the go-ahead).

What it does, in order
----------------------
1. copies work/hw210/assets/*.jpg      -> <repo>/blog/assets/hw210/
2. copies work/hw210/draft/meta.json + 10 language files
                                        -> <repo>/blog_src/data/posts/hw210-0002-2019/
3. gives HW210 `sort` 0 and shifts every existing post with sort >= 0 by one
   (only the "sort" number is rewritten, the rest of each meta.json is untouched)
4. appends HW210 to the hard-coded chooser description in blog_src/build.py
5. runs `python3 blog_src/build.py --check`

Usage
-----
    python3 apply.py --repo /path/to/repo            # dry run: report only
    python3 apply.py --repo /path/to/repo --apply    # do it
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
SLUG = "hw210-0002-2019"
ASSET_KEY = "hw210"


def plan(repo: Path) -> list[str]:
    posts = repo / "blog_src" / "data" / "posts"
    out = []
    out.append(f"assets: {len(list(ASSETS.glob('*.jpg')))} jpg -> {repo / 'blog/assets' / ASSET_KEY}")
    out.append(f"post:   {DRAFT} -> {posts / SLUG}")
    for m in sorted(posts.glob("*/meta.json")):
        if m.parent.name == SLUG:
            continue
        d = json.loads(m.read_text(encoding="utf-8"))
        out.append(f"sort:   {m.parent.name}: {d['sort']} -> {d['sort'] + 1 if d['sort'] >= 0 else d['sort']}")
    out.append("build.py: append HW210 to the chooser description (if missing)")
    return out


def apply(repo: Path) -> int:
    posts = repo / "blog_src" / "data" / "posts"
    if (posts / SLUG).exists():
        print(f"! {posts / SLUG} already exists — refusing to overwrite", file=sys.stderr)
        return 2

    # 1. photos
    dst = repo / "blog" / "assets" / ASSET_KEY
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(ASSETS.glob("*.jpg")):
        shutil.copy2(f, dst / f.name)
    print(f"copied {len(list(ASSETS.glob('*.jpg')))} photos -> {dst}")

    # 2. post folder
    shutil.copytree(DRAFT, posts / SLUG, ignore=shutil.ignore_patterns("gen.py", "__pycache__", "*.pyc"))
    print(f"copied post -> {posts / SLUG}")

    # 3. sort numbers
    for m in sorted(posts.glob("*/meta.json")):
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
    if "HW210" not in text:
        ko = json.loads((posts / SLUG / "ko.json").read_text(encoding="utf-8"))
        now = ko["price"]["now"]
        m = re.search(r'"description": "(현대 음성중고유통센터의 중고 굴삭기 특가 매물 소개를 10개 국어로 제공합니다\.[^"]*)"', text)
        if not m:
            print("! chooser description line not found in build.py — add HW210 by hand", file=sys.stderr)
            return 4
        old = m.group(1)
        new = old.rstrip(".") + f", HW210 2019년식 9,336시간 {now}."
        text = text.replace(f'"description": "{old}"', f'"description": "{new}"')
        build.write_text(text, encoding="utf-8")
        print("build.py: chooser description updated")
    else:
        print("build.py: HW210 already mentioned — left as is")

    # 5. chooser lead text: "3 machines" -> "4 machines" in all 10 languages
    site_json = repo / "blog_src" / "data" / "site.json"
    stext = site_json.read_text(encoding="utf-8")
    swaps = [
        ("이번 특가 매물 3대의", "이번 특가 매물 4대의"),
        ("about the three machines", "about the four machines"),
        ("uchta texnika", "to'rtta texnika"),
        ("се техникаи", "чор техникаи"),
        ("үч техника", "төрт техника"),
        ("3 техникийн", "4 техникийн"),
        ("3 техника туралы", "4 техника туралы"),
        ("трёх машин", "четырёх машин"),
        ("ba chiếc máy", "bốn chiếc máy"),
        ("المعدات الثلاث", "المعدات الأربع"),
    ]
    for old, new in swaps:
        if old in stext:
            stext = stext.replace(old, new)
        else:
            print(f"! chooserLead: '{old}' not found in site.json (already updated?)", file=sys.stderr)
    site_json.write_text(stext, encoding="utf-8")
    print("site.json: chooser lead counts updated to 4")

    # 6. build + check
    r = subprocess.run([sys.executable, "blog_src/build.py", "--check"], cwd=repo)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    repo = Path(args.repo).resolve()
    if not (repo / "blog_src" / "build.py").is_file():
        print(f"{repo} does not look like the blog repository", file=sys.stderr)
        return 1
    if not args.apply:
        for line in plan(repo):
            print("would:", line)
        return 0
    return apply(repo)


if __name__ == "__main__":
    raise SystemExit(main())
