# -*- coding: utf-8 -*-
"""Verify the public index page and homepage after deployment.

Checks HTTP 200, Cloudflare-only byte injection (prefix/suffix comparison),
index row count and homepage open-source statistics.

Usage:
    python scripts/verify_public.py [--config PATH]
"""
import argparse
import json
import re
import ssl
import time
import urllib.request
from pathlib import Path

from _config import load_config, load_json


def fetch(url, retries=3):
    ctx = ssl.create_default_context()
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url + ("&" if "?" in url else "?") + "v=%d" % int(time.time()),
                headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"},
            )
            r = urllib.request.urlopen(req, context=ctx, timeout=25)
            return r.status, r.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            print("  attempt %d failed: %s %s" % (attempt, type(exc).__name__, str(exc)[:80]))
            time.sleep(2)
    raise SystemExit("ALL_ATTEMPTS_FAILED %s: %s" % (url, last))


def byte_diff(pub, local):
    pre = 0
    for a, b in zip(pub, local):
        if a != b:
            break
        pre += 1
    suf = 0
    while suf < min(len(pub), len(local)) - pre and pub[len(pub) - 1 - suf] == local[len(local) - 1 - suf]:
        suf += 1
    return pre, suf, len(local) - pre - suf, len(pub) - pre - suf


def check_index(cfg, meta):
    url = cfg["site"]["public_base"].rstrip("/") + "/" + cfg["site"]["slug"] + "/"
    print("\n== INDEX", url)
    status, pub = fetch(url)
    local = Path(meta["deploy_html"]).read_bytes()
    pre, suf, mid_local, inserted = byte_diff(pub, local)
    print("status=%d bytes_pub=%d bytes_local=%d prefix=%d suffix=%d local_middle=%d inserted=%d"
          % (status, len(pub), len(local), pre, suf, mid_local, inserted))
    if mid_local != 0:
        print("WARNING: public body differs from local beyond a pure insertion (local_middle=%d)" % mid_local)
    text = pub.decode("utf-8", "replace")
    m = re.search(r'<script id="rows" type="application/json">(.*?)</script>', text, re.S)
    rows = json.loads(m.group(1)) if m else []
    ok = status == 200 and len(rows) == meta["total"] and not any(
        p in text for p in ("__DATA__", "__CATS__", "__TITLE__", "__HEADING__", "__SUBTITLE__", "__FOOTER__"))
    print("title=%s" % (re.search(r"<title>(.*?)</title>", text, re.S).group(1) if re.search(r"<title>", text) else "?"))
    print("rows=%d expected=%d -> %s" % (len(rows), meta["total"], "OK" if ok else "FAIL"))
    return ok


def check_homepage(cfg, meta):
    url = cfg["site"]["public_base"].rstrip("/") + "/"
    hp = cfg["homepage"]
    print("\n== HOMEPAGE", url)
    status, pub = fetch(url)
    text = pub.decode("utf-8", "replace")
    new_file = cfg["work_dir"] / "homepage_new.html"
    if new_file.exists():
        local = new_file.read_bytes()
        pre, suf, mid_local, inserted = byte_diff(pub, local)
        print("bytes_pub=%d bytes_local=%d prefix=%d suffix=%d local_middle=%d inserted=%d"
              % (len(pub), len(local), pre, suf, mid_local, inserted))
        if mid_local != 0:
            print("WARNING: homepage differs from local beyond a pure insertion")
    pat = r'(<div class="oss-num">)(\d+)(</div>\s*<div class="oss-label">%s</div>)'
    nums = {}
    for label in (hp.get("repo_label", "公开仓库"), hp.get("pages_label", "启用 Pages"), hp.get("cat_label", "主题分组")):
        m = re.search(pat % re.escape(label), text)
        nums[label] = int(m.group(2)) if m else None
    sub = re.search(r"github\.com/[^<\s]+\s*·\s*(\d+)\s*%s" % re.escape(hp.get("repo_count_label", "个公开仓库")), text, re.I)
    sub_n = int(sub.group(1)) if sub else None
    cards = text.count('class="tool-card animate')
    links = text.count(cfg["site"]["public_base"].rstrip("/") + "/" + cfg["site"]["slug"] + "/")
    expect = {
        hp.get("repo_label", "公开仓库"): meta["total"],
        hp.get("pages_label", "启用 Pages"): meta["pages"],
        hp.get("cat_label", "主题分组"): meta["category_count"],
    }
    ok = status == 200 and sub_n == meta["total"] and nums == expect
    print("status=%d subtitle=%s oss-num=%s expected=%s tool_cards=%d index_links=%d -> %s"
          % (status, sub_n, nums, expect, cards, links, "OK" if ok else "FAIL"))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--index-only", action="store_true")
    ap.add_argument("--homepage-only", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    meta = load_json(cfg["work_dir"] / "index_meta.json")
    ok = True
    if not args.homepage_only:
        ok = check_index(cfg, meta) and ok
    if not args.index_only:
        ok = check_homepage(cfg, meta) and ok
    print("\nRESULT:", "ALL OK" if ok else "FAILED")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
