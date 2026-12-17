#!/usr/bin/env bash
# Stage the guide.snowvillagefinder.com tree the way GitHub Pages should publish it.
# Copies the repository root and leaves out www/. Does not rewrite file bytes.
set -euo pipefail

cd "$(dirname "$0")/.."
rm -rf _site
mkdir -p _site

# .github is omitted on purpose: actions/upload-pages-artifact always strips it,
# and guide.snowvillagefinder.com/.github/ already 404s under the branch deploy.
tar \
  --exclude='./www' \
  --exclude='./.git' \
  --exclude='./.github' \
  --exclude='./_site' \
  -cf - . | tar -C _site -xf -

test ! -e _site/www
test ! -e _site/.git
test ! -e _site/.github

required=(
  CNAME
  .nojekyll
  index.html
  robots.txt
  README.md
  sitemap.xml
  sitemap-pieces-index.xml
  sitemap-pieces-1.xml
  retired-2026.html
  value-guide-faq.html
  googlea706a827e6ffab04.html
  a6de92770f7f4fdea844b4c86c121cae.txt
  photo-coming-soon.png
  photo-coming-soon-1x1.png
  photo-coming-soon-16x9.png
  values/index.html
  values/index.json
  values/1031-trick-or-treat-drive-55343.html
  checklists/index.html
  checklists/halloween.html
  checklists/snow-village-1976-1989.html
  brand/logo-3@2x.png
  scripts/apply_guide_upgrades.py
  scripts/values_index.py
)
for path in "${required[@]}"; do
  test -f "_site/$path"
done
test "$(tr -d '[:space:]' < _site/CNAME)" = "guide.snowvillagefinder.com"

python3 - << 'PY'
import filecmp
import os
import re
from pathlib import Path

root = Path(".")
site = Path("_site")
skip = {".git", ".github", "www", "_site"}
missing = []
differ = []
seen = set()

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [name for name in dirnames if name not in skip]
    for name in filenames:
        src = Path(dirpath) / name
        rel = src.relative_to(root)
        if not rel.parts or rel.parts[0] in skip:
            continue
        seen.add(rel.as_posix())
        dest = site / rel
        if not dest.is_file():
            missing.append(rel.as_posix())
        elif not filecmp.cmp(src, dest, shallow=False):
            differ.append(rel.as_posix())

extra = []
for dirpath, dirnames, filenames in os.walk(site):
    for name in filenames:
        rel = (Path(dirpath) / name).relative_to(site).as_posix()
        if rel not in seen:
            extra.append(rel)

guide_missing = []
locs = re.findall(r"<loc>(.*?)</loc>", (root / "sitemap.xml").read_text())
for loc in locs:
    if "guide.snowvillagefinder.com" not in loc:
        guide_missing.append(loc)
        continue
    path = loc.split("guide.snowvillagefinder.com", 1)[1]
    rel = path.lstrip("/")
    candidate = site / rel / "index.html" if rel == "" or rel.endswith("/") else site / rel
    if not candidate.is_file():
        guide_missing.append(f"{loc} -> {candidate}")

index_links = re.findall(r'href="(/[^"]*)"', (root / "index.html").read_text())
for href in index_links:
    rel = href.lstrip("/")
    candidate = site / rel / "index.html" if rel.endswith("/") else site / rel
    if not candidate.is_file():
        guide_missing.append(f"index.html {href} -> {candidate}")

if missing or differ or extra or guide_missing:
    print("missing from _site:", missing[:20])
    print("bytes differ:", differ[:20])
    print("unexpected in _site:", extra[:20])
    print("guide paths:", guide_missing[:20])
    raise SystemExit(1)

print(f"staged {len(seen)} guide files, {len(locs)} sitemap URLs, www/ excluded")
PY
