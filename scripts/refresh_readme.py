#!/usr/bin/env python3
"""Point the README's generated images at the newest `assets` branch contents.

GitHub (and its CDN) can keep serving yesterday's copy of an image whose URL never changes, for hours or even a
day. A changing query parameter busts that cache without tying the image URL to a commit that the workflow
will remove when it force-pushes the `assets` branch.
"""
import os
import re
import sys
from pathlib import Path

sha = os.environ.get("ASSET_SHA", "")
repo = os.environ.get("GITHUB_REPOSITORY", "")
if not re.fullmatch(r"[0-9a-f]{40}", sha):
    sys.exit("ASSET_SHA is missing or not a 40-character commit SHA")
if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
    sys.exit("GITHUB_REPOSITORY is missing")

pattern = re.compile(
    r"(https://github\.com/" + re.escape(repo) + r"/blob/)(?:assets|[0-9a-f]{40})(/[\w.-]+\.svg\?raw=true)(?:&v=[\w.-]+)?"
)
path = Path(os.environ.get("README_PATH", "README.md"))
text = path.read_text(encoding="utf-8")
new, n = pattern.subn(lambda m: f"{m.group(1)}assets{m.group(2)}&v={sha}", text)
if n == 0:
    sys.exit("no generated image URLs found in the README")
if new != text:
    path.write_text(new, encoding="utf-8")
print(f"{n} image URLs now point at assets branch scan {sha[:7]}")
