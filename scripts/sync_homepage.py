# -*- coding: utf-8 -*-
"""Sync the open-source statistics block on the ai-dba.top homepage.

Design goals:
  * Always fetch the LIVE homepage first and use it as the baseline, so any
    external edits made after the local copy was saved are preserved.
  * Touch only the numbers inside the open-source block: the section subtitle
    count and the oss-num values for 公开仓库 / 启用 Pages / 主题分组.
  * Dry-run by default. Pass --apply to upload, backup and install atomically
    with SHA-256 verification on both sides.

Usage:
    python scripts/sync_homepage.py            # dry run, prints plan + SHA
    python scripts/sync_homepage.py --apply    # install to server
"""
import argparse
import hashlib
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from _config import load_config, load_json, run, scp_base, ssh_base


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def remote_sha(cfg, path):
    r = run(ssh_base(cfg) + ["sha256sum %s" % path])
    return r.stdout.strip().split()[0]


def fetch_live(cfg, dest):
    run(scp_base(cfg) + ["%s:%s" % (cfg["site"]["ssh_host"], cfg["homepage"]["remote_file"]), str(dest)])
    return Path(dest).read_bytes()


def sub_once(pattern, text, repl, what):
    new, n = re.subn(pattern, repl, text)
    if n != 1:
        raise SystemExit("Homepage pattern matched %d times (expected 1): %s" % (n, what))
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--apply", action="store_true", help="upload and install on the server")
    ap.add_argument("--local-file", help="override config.homepage.local_file")
    args = ap.parse_args()
    cfg = load_config(args.config)
    work = cfg["work_dir"]
    meta_path = work / "index_meta.json"
    if not meta_path.exists():
        raise SystemExit("index_meta.json missing; run scripts/build_index.py first")
    meta = load_json(meta_path)
    hp = cfg["homepage"]
    local_file = Path(args.local_file or hp["local_file"])
    remote_file = hp["remote_file"]
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")

    # 1. Baseline = live server copy
    work.mkdir(parents=True, exist_ok=True)
    live_file = work / "homepage_live.html"
    live_bytes = fetch_live(cfg, live_file)
    live_sha = sha_bytes(live_bytes)
    print("LIVE   sha=%s bytes=%d" % (live_sha, len(live_bytes)))

    local_bytes = local_file.read_bytes() if local_file.exists() else None
    if local_bytes is not None and sha_bytes(local_bytes) == live_sha:
        base_text = local_bytes.decode("utf-8")
        print("BASE   live == local, using local copy")
    elif local_bytes is not None:
        stale = work / ("homepage_local_stale_%s.html" % stamp)
        stale.write_bytes(local_bytes)
        base_text = live_bytes.decode("utf-8")
        print("BASE   local differs from live -> using LIVE as baseline (stale local saved to %s)" % stale)
    else:
        base_text = live_bytes.decode("utf-8")
        print("BASE   no local copy -> using LIVE as baseline")

    # 2. Apply the four number updates
    text = base_text
    old_sub = re.search(r"·\s*(\d+)\s*%s" % re.escape(hp.get("repo_count_label", "个公开仓库")), text)
    old_nums = {}
    for label in (hp.get("repo_label", "公开仓库"), hp.get("pages_label", "启用 Pages"), hp.get("cat_label", "主题分组")):
        m = re.search(r'<div class="oss-num">(\d+)</div>\s*<div class="oss-label">%s</div>' % re.escape(label), text)
        old_nums[label] = m.group(1) if m else "?"

    sub_pat = r"(<span class=\"section-subtitle\">github\.com/[^<]*·\s*)\d+(\s*%s</span>)" % re.escape(hp.get("repo_count_label", "个公开仓库"))
    text = sub_once(sub_pat, text, lambda m: m.group(1) + str(meta["total"]) + m.group(2), "subtitle repo count")
    values = {
        hp.get("repo_label", "公开仓库"): meta["total"],
        hp.get("pages_label", "启用 Pages"): meta["pages"],
        hp.get("cat_label", "主题分组"): meta["category_count"],
    }
    for label, val in values.items():
        pat = r'(<div class="oss-num">)\d+(</div>\s*<div class="oss-label">%s</div>)' % re.escape(label)
        text = sub_once(pat, text, lambda m, v=val: m.group(1) + str(v) + m.group(2), "oss-num " + label)

    cards_before = base_text.count('class="tool-card animate')
    cards_after = text.count('class="tool-card animate')
    if cards_before != cards_after:
        raise SystemExit("tool-card count changed unexpectedly: %d -> %d" % (cards_before, cards_after))

    new_bytes = text.encode("utf-8")
    new_sha = sha_bytes(new_bytes)
    new_file = work / "homepage_new.html"
    new_file.write_bytes(new_bytes)
    print("STATS  subtitle %s -> %s" % (old_sub.group(1) if old_sub else "?", meta["total"]))
    for label, val in values.items():
        print("       %-6s %s -> %s" % (label, old_nums.get(label, "?"), val))
    print("CARDS  %d (unchanged)" % cards_after)
    print("NEW    sha=%s bytes=%d file=%s" % (new_sha, len(new_bytes), new_file))

    if not args.apply:
        print("\nDRY RUN. No remote change was made.")
        print("Apply with: python scripts/sync_homepage.py --apply")
        return

    if new_sha == live_sha:
        print("Homepage already up to date; nothing to upload.")
        return

    # 3. Upload + verified remote install with backup
    tmp_remote = "/root/.homepage-sync-%s.html" % stamp
    run(scp_base(cfg) + [str(new_file), "%s:%s" % (cfg["site"]["ssh_host"], tmp_remote)])
    backup_dir = "/root/deploy-backups/homepage-%s" % stamp
    script = """set -eu
src='%s'
dst='%s'
expected='%s'
baseline='%s'
backup='%s'
got=$(sha256sum "$src" | awk '{print $1}')
[ "$got" = "$expected" ] || { echo "UPLOAD_HASH_MISMATCH $got"; exit 21; }
cur=$(sha256sum "$dst" | awk '{print $1}')
[ "$cur" = "$baseline" ] || { echo "LIVE_CHANGED_DURING_SYNC $cur"; exit 22; }
mkdir -p "$backup"
cp -p "$dst" "$backup/index.html"
install -m 644 "$src" "$dst"
installed=$(sha256sum "$dst" | awk '{print $1}')
[ "$installed" = "$expected" ] || { echo "INSTALL_HASH_MISMATCH $installed"; cp -p "$backup/index.html" "$dst"; exit 23; }
rm -f "$src"
echo "INSTALLED $dst"
echo "SHA256 $installed"
echo "BACKUP $backup/index.html"
""" % (tmp_remote, remote_file, new_sha, live_sha, backup_dir)
    r = run(ssh_base(cfg) + [script])
    print(r.stdout.strip())
    # keep local working copy aligned with the new live version
    if local_file.suffix.lower() in (".html", ".htm"):
        local_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(new_file, local_file)
        print("LOCAL  updated:", local_file)


if __name__ == "__main__":
    main()
