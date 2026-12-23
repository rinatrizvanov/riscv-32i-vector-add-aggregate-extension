#!/usr/bin/env python3
"""Check the built project page (build/site by default) for broken links.

* every relative href/src must exist in the built site;
* every #fragment must match an id on the page;
* every link into this repository's main branch (blob/tree) must name a path
  that exists in the working tree, so the link resolves once main is pushed;
* the assets that are archival copies must be byte-identical to their sources.
With --online, other absolute http(s) links are fetched too.

Usage: python3 scripts/check_site.py [--site DIR] [--online]
"""
import argparse
import hashlib
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k):
                self.links.append(a[k])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=str(ROOT / "build/site"))
    ap.add_argument("--online", action="store_true")
    a = ap.parse_args()
    site = Path(a.site)
    p = Links()
    p.feed((site / "index.html").read_text())
    bad, external = [], set()
    for link in p.links:
        u = urlparse(link)
        if u.scheme in ("http", "https"):
            for prefix in (build_site.BLOB, build_site.TREE):
                if link.startswith(prefix):
                    if not (ROOT / link[len(prefix):]).exists():
                        bad.append(f"repository path missing: {link}")
                    break
            else:
                if link.rstrip("/").removesuffix(".git") != build_site.REPO:
                    external.add(link)
            continue
        if u.path and not (site / u.path).exists():
            bad.append(f"missing file: {link}")
        if u.fragment and not u.path and u.fragment not in p.ids:
            bad.append(f"missing anchor: {link}")
    for dst, src in build_site.ASSETS.items():
        if hashlib.sha256((site / dst).read_bytes()).digest() != hashlib.sha256((ROOT / src).read_bytes()).digest():
            bad.append(f"asset differs from source: {dst}")
    if a.online:
        for link in sorted(external | {build_site.REPO}):
            try:
                req = urllib.request.Request(link, method="HEAD", headers={"User-Agent": "link-check"})
                code = urllib.request.urlopen(req, timeout=20).status
            except Exception as e:  # noqa: BLE001
                code = e
            if code != 200:
                bad.append(f"external link {link}: {code}")
    print(f"{len(p.links)} links checked, {len(p.ids)} anchors, {len(external)} other external links"
          f"{' (fetched)' if a.online else ' (not fetched)'}: {len(bad)} problems")
    for b in bad:
        print("  " + b)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
