# -*- coding: utf-8 -*-
"""Fetch every public repository of the configured GitHub user, enrich with
README / root tree / languages / license / Pages, then print the delta against
data/curated.json so the agent knows which entries need human-written copy.

Usage:
    python scripts/sync_repos.py [--config PATH] [--concurrency N]
"""
import argparse
import base64
import concurrent.futures
import json
import sys
from pathlib import Path

from _config import ROOT, gh, load_config, load_json, save_json

REPO_FIELDS = "{name, description, html_url, homepage, language, topics, stargazers_count, forks_count, fork, archived, private, created_at, updated_at, pushed_at, size, default_branch}"
INFO_FIELDS = "{license:.license.spdx_id,issues:.open_issues_count,subscribers:.subscribers_count,homepage:.homepage,topics:.topics,size:.size,created_at:.created_at,pushed_at:.pushed_at}"

SKILL_CANDIDATES = [
    "SKILL.md",
    "skill/SKILL.md",
    "skills/SKILL.md",
    "references/SKILL.md",
]


def fetch_snapshot(cfg):
    work = cfg["work_dir"]
    work.mkdir(parents=True, exist_ok=True)
    user = cfg["github_user"]

    auth = gh(["auth", "status"], check=False)
    if auth.returncode != 0:
        raise SystemExit("gh CLI is not authenticated. Run: gh auth login\n" + (auth.stderr or "")[:400])

    print("[1/3] listing repositories ...")
    r = gh([
        "api", "--paginate",
        "users/%s/repos?per_page=100&type=owner&sort=updated" % user,
        "--jq", ".[] | " + REPO_FIELDS,
    ])
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    repos = [json.loads(l) for l in lines]
    (work / "repos.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("      %d public repositories" % len(repos))

    print("[2/3] reading README, tree, languages, license ...")

    def work_one(repo):
        name = repo["name"]
        out = dict(repo)
        readme = gh(["api", "repos/%s/%s/readme" % (user, name), "--jq", ".content"], check=False)
        if readme.returncode == 0 and readme.stdout.strip():
            try:
                out["readme"] = base64.b64decode(readme.stdout.strip()).decode("utf-8", errors="replace")[:12000]
            except Exception as exc:  # noqa: BLE001
                out["readme"] = "DECODE_ERROR " + str(exc)
        else:
            out["readme"] = ""
        tree = gh(["api", "repos/%s/%s/git/trees/%s?recursive=1" % (user, name, repo.get("default_branch") or "main"), "--jq", "[.tree[] | {path,type,size}]"], check=False)
        try:
            out["all_files"] = json.loads(tree.stdout) if tree.returncode == 0 and tree.stdout.strip() else []
        except Exception:  # noqa: BLE001
            out["all_files"] = []
        out["root_files"] = [f for f in out["all_files"] if "/" not in f["path"]]
        langs = gh(["api", "repos/%s/%s/languages" % (user, name), "--jq", "to_entries | map({key,value}) | sort_by(-.value)"], check=False)
        try:
            out["languages"] = json.loads(langs.stdout) if langs.returncode == 0 and langs.stdout.strip() else []
        except Exception:  # noqa: BLE001
            out["languages"] = []
        info = gh(["api", "repos/%s/%s" % (user, name), "--jq", INFO_FIELDS], check=False)
        try:
            out["extra"] = json.loads(info.stdout) if info.returncode == 0 and info.stdout.strip() else {}
        except Exception:  # noqa: BLE001
            out["extra"] = {}
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        full = list(ex.map(work_one, repos))
    save_json(work / "repos_full.json", full)
    print("      %d enriched" % len(full))

    print("[3/3] checking GitHub Pages and SKILL.md ...")

    def extra_one(repo):
        name = repo["name"]
        pages = gh(["api", "repos/%s/%s/pages" % (user, name), "--jq", ".html_url"], check=False)
        pages_url = pages.stdout.strip() if pages.returncode == 0 and pages.stdout.strip() else ""
        license_id = (repo.get("extra") or {}).get("license")
        skill = ""
        if not repo.get("readme"):
            candidates = list(SKILL_CANDIDATES)
            for f in repo.get("all_files", []):
                if f["path"].lower().endswith("skill.md") and f["path"] not in candidates:
                    candidates.append(f["path"])
            for path in candidates:
                c = gh(["api", "repos/%s/%s/contents/%s" % (user, name, path), "--jq", ".content"], check=False)
                if c.returncode == 0 and c.stdout.strip():
                    try:
                        skill = base64.b64decode(c.stdout.strip()).decode("utf-8", errors="replace")[:5000]
                    except Exception:  # noqa: BLE001
                        skill = ""
                    break
        return {"name": name, "pages": pages_url, "license": license_id, "skill": skill}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        extras = list(ex.map(extra_one, full))
    save_json(work / "extra.json", extras)
    return full, {x["name"]: x for x in extras}


def print_delta(cfg, full, extras):
    curated = load_json(ROOT / "data" / "curated.json")
    curated_names = [x["name"] for x in curated]
    by_name = {r["name"]: r for r in full}
    new_names = [r["name"] for r in full if r["name"] not in set(curated_names)]
    missing = [n for n in curated_names if n not in by_name]

    print("\n================ DELTA ================")
    print("GITHUB=%d  CURATED=%d" % (len(full), len(curated_names)))
    print("NEW_REPOS=%d %s" % (len(new_names), new_names))
    print("MISSING_FROM_GITHUB=%d %s" % (len(missing), missing))
    if not new_names:
        print("No new repository. Index can be rebuilt directly (Step 3).")
    for n in new_names:
        r = by_name[n]
        e = extras.get(n, {})
        print("\n---- NEW: %s ----" % n)
        print("created=%s pushed=%s language=%s license=%s pages=%s" % (
            (r.get("created_at") or "")[:10], (r.get("pushed_at") or "")[:10],
            r.get("language"), e.get("license") or "NONE", e.get("pages") or "NONE"))
        print("description: %s" % (r.get("description") or ""))
        print("topics: %s" % (r.get("topics") or []))
        print("root: %s" % ", ".join(x["path"] for x in r.get("root_files", [])))
        head = (r.get("readme") or e.get("skill") or "").replace("\n", " ")[:700]
        print("readme_or_skill_head: %s" % (head or "EMPTY"))
        print("NEXT: append a curated entry to data/curated.json with")
        print("      {name, cat in biz|skill|work|web, form, summary, detail, tech}")
    print("=======================================")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    args = ap.parse_args()
    cfg = load_config(args.config)
    full, extras = fetch_snapshot(cfg)
    print_delta(cfg, full, extras)
    print("\nSnapshot saved under", cfg["work_dir"])


if __name__ == "__main__":
    main()
