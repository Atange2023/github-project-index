# -*- coding: utf-8 -*-
"""Onboarding check for a fresh machine: verifies tools, config paths and
remote access before running the pipeline.

Usage:
    python scripts/check_env.py [--config PATH]
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from _config import ROOT, gh, load_config, run, ssh_base


def ok(label, condition, detail=""):
    print("[%s] %-22s %s" % ("OK" if condition else "!!", label, detail))
    return bool(condition)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    args = ap.parse_args()
    try:
        cfg = load_config(args.config)
    except SystemExit as exc:
        print(exc)
        return 1
    good = True

    good &= ok("python", sys.version_info >= (3, 8), sys.version.split()[0])
    good &= ok("gh cli", shutil.which("gh") is not None, shutil.which("gh") or "not found")
    auth = gh(["auth", "status"], check=False) if shutil.which("gh") else None
    good &= ok("gh auth", auth is not None and auth.returncode == 0, "logged in" if auth and auth.returncode == 0 else "run: gh auth login")

    work, out = cfg["work_dir"], cfg["out_dir"]
    try:
        work.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
        good &= ok("work_dir", True, str(work))
        good &= ok("out_dir", True, str(out))
    except OSError as exc:
        good &= ok("writable dirs", False, str(exc))

    curated = ROOT / "data" / "curated.json"
    good &= ok("curated.json", curated.exists(), "%d entries" % (len(json.loads(curated.read_text(encoding="utf-8"))) if curated.exists() else 0))

    site, hp = cfg["site"], cfg["homepage"]
    ps1 = Path(site["publish_script"])
    good &= ok("publish script", ps1.exists(), str(ps1))
    local_home = Path(hp["local_file"])
    if local_home.exists():
        print("[OK] %-22s %s sha=%s" % ("homepage local", local_home, hashlib.sha256(local_home.read_bytes()).hexdigest()[:16]))
    else:
        print("[--] %-22s %s (not required: script will fetch live copy)" % ("homepage local", local_home))

    if not Path(site["ssh_key"]).exists():
        good &= ok("ssh key", False, site["ssh_key"] + " not found; fix config.site.ssh_key")
    else:
        r = run(ssh_base(cfg) + ["sha256sum %s" % hp["remote_file"]], check=False)
        if r.returncode == 0:
            live = r.stdout.strip().split()[0]
            good &= ok("ssh + remote file", True, "live sha=%s" % live[:16])
            if local_home.exists():
                same = hashlib.sha256(local_home.read_bytes()).hexdigest() == live
                print("     local == live: %s" % same)
        else:
            good &= ok("ssh + remote file", False, (r.stderr or r.stdout or "")[:200])

    print("\n%s" % ("ENVIRONMENT READY" if good else "SOME CHECKS FAILED - fix the !! lines above"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
