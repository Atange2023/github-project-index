# -*- coding: utf-8 -*-
"""Build GitHub项目索引.html / .md from the cached snapshot + curated copy.

Usage:
    python scripts/build_index.py [--config PATH] [--strict]
"""
import argparse
import datetime
import json
import re
import sys
from collections import Counter

from _config import ROOT, load_config, load_json, save_json


def strip_md(text, limit=170):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*`_|~-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def resolve_license(extra, tech):
    lic = (extra or {}).get("license")
    if lic == "MIT" or "MIT（" in tech:
        return "MIT"
    if not lic or lic == "NOASSERTION":
        return "未标注"
    return lic


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--strict", action="store_true", help="fail when any repository lacks a curated entry")
    args = ap.parse_args()
    cfg = load_config(args.config)
    work = cfg["work_dir"]
    out = cfg["out_dir"]
    user = cfg["github_user"]
    base = cfg["index_basename"]
    cats = cfg["categories"]

    full_path, extra_path = work / "repos_full.json", work / "extra.json"
    if not full_path.exists() or not extra_path.exists():
        raise SystemExit("Snapshot missing. Run: python scripts/sync_repos.py first (%s)" % work)
    repos = {r["name"]: r for r in load_json(full_path)}
    extras = {x["name"]: x for x in load_json(extra_path)}
    curated = {x["name"]: x for x in load_json(ROOT / "data" / "curated.json")}

    rows, unreviewed = [], []
    for name, r in repos.items():
        e = extras.get(name, {})
        c = curated.get(name)
        if c:
            cat, form, summary, detail, tech = c["cat"], c["form"], c["summary"], c["detail"], c["tech"]
        else:
            unreviewed.append(name)
            readme = r.get("readme") or e.get("skill") or ""
            body = strip_md(re.sub(r"^#.*$", "", readme, count=1, flags=re.M))
            cat = "work"
            form = "待补充"
            summary = (r.get("description") or "待补充").strip()[:60]
            detail = body or "待补充"
            tech = (r.get("language") or "待补充") + "；未人工复核"
        if cat not in cats:
            raise SystemExit("Unknown category '%s' for %s" % (cat, name))
        rows.append({
            "name": name,
            "url": r["html_url"],
            "catKey": cat,
            "cat": cats[cat],
            "form": form,
            "summary": summary,
            "detail": detail,
            "tech": tech,
            "pages": e.get("pages") or "",
            "created": (r.get("created_at") or "")[:10],
            "pushed": (r.get("pushed_at") or "")[:10],
            "license": resolve_license(e, tech),
            "stars": r.get("stargazers_count", 0),
            "forks": r.get("forks_count", 0),
            "size_kb": r.get("size", 0),
            "topics": r.get("topics") or [],
            "needs_review": name in unreviewed,
        })
    stale_curated = sorted(set(curated) - set(repos))
    rows.sort(key=lambda x: x["pushed"], reverse=True)

    if not rows:
        raise SystemExit("No repository found in snapshot")
    rows_with_review = [r for r in rows if r["needs_review"]]
    print("REPOS=%d  UNREVIEWED=%d %s  STALE_CURATED=%s" % (len(rows), len(unreviewed), unreviewed, stale_curated))
    if rows_with_review:
        print("WARNING: %d repository(ies) use auto placeholder copy; add curated entries in data/curated.json before publishing." % len(rows_with_review))
    if args.strict and rows_with_review:
        raise SystemExit(2)

    today = datetime.date.today().isoformat()
    cat_counts = Counter(r["cat"] for r in rows)
    pages_count = sum(1 for r in rows if r["pages"])
    lic_counts = Counter(r["license"] for r in rows)
    mit_count = lic_counts.get("MIT", 0)
    unlabeled = [r["name"] for r in rows if r["license"] == "未标注"]
    stars_total = sum(r["stars"] for r in rows)
    forks_total = sum(r["forks"] for r in rows)
    out.mkdir(parents=True, exist_ok=True)

    # ---------------- Markdown ----------------
    md = ["# GitHub 项目索引", ""]
    md.append("> 账号：[%s](https://github.com/%s) ｜ 抓取日期：%s ｜ 公开仓库：%d 个（全部自有、非 Fork）" % (user, user, today, len(rows)))
    md.append("> 启用 GitHub Pages：%d 个 ｜ MIT 许可证：%d 个 ｜ 星标与 Fork 合计：%d" % (pages_count, mit_count, stars_total + forks_total))
    md += ["", "## 主题分布", "", "| 主题 | 数量 |", "|---|---:|"]
    for key in cats:
        md.append("| %s | %d |" % (cats[key], cat_counts.get(cats[key], 0)))
    md += ["", "## 项目总表", "", "| # | 项目 | 主题 | 形态 | 定位 | 核心内容 | 技术/许可 | 在线地址 | 最近推送 |", "|---:|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        repo_cell = "[%s](%s)" % (r["name"], r["url"])
        page_cell = "[在线站点](%s)" % r["pages"] if r["pages"] else "—"
        md.append("| %d | %s | %s | %s | %s | %s | %s / %s | %s | %s |" % (
            i, repo_cell, r["cat"], r["form"], r["summary"], r["detail"], r["tech"], r["license"], page_cell, r["pushed"]))
    md += ["", "## 说明", ""]
    md.append("- 数据来源：GitHub REST API 的仓库、README、目录、语言、Pages 与许可证信息，抓取于 %s。" % today)
    lic_line = "许可证分布：%s" % "、".join("%s %d 个" % (k, v) for k, v in sorted(lic_counts.items(), key=lambda kv: -kv[1]))
    if unlabeled:
        lic_line += "（未标注：%s）" % "、".join(unlabeled)
    md.append("- " + lic_line + "。")
    for note in cfg.get("notes", {}).get("md_extra", []):
        md.append("- " + note)
    (out / (base + ".md")).write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---------------- HTML ----------------
    tpl = (ROOT / "templates" / "index.template.html").read_text(encoding="utf-8")
    payload = [{
        "n": i + 1, "name": r["name"], "url": r["url"], "cat": r["cat"], "catKey": r["catKey"],
        "form": r["form"], "summary": r["summary"], "detail": r["detail"], "tech": r["tech"],
        "pages": r["pages"], "page": r["pages"], "pushed": r["pushed"], "created": r["created"],
        "license": r["license"], "lic": r["license"],
    } for i, r in enumerate(rows)]
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    site = cfg["site"]
    title = site["title"].format(user=user)
    heading = site["heading"].format(user=user)
    subtitle = ('数据来源 <a href="https://github.com/%s" target="_blank" rel="noopener">github.com/%s</a> '
                '的公开仓库与 README，采集日期 %s。共 %d 个自有仓库，均为非 Fork；按主题分为 %d 组，按最近推送时间排序。'
                % (user, user, today, len(rows), len(cats)))
    footer_parts = ["<p>星标与 Fork：%d 个仓库当前共 %d 星标、%d Fork。许可证分布：%s%s。</p>" % (
        len(rows), stars_total, forks_total,
        "、".join("%s %d 个" % (k, v) for k, v in sorted(lic_counts.items(), key=lambda kv: -kv[1])),
        ("（未标注：%s）" % "、".join(unlabeled)) if unlabeled else "")]
    for para in cfg.get("notes", {}).get("footer_extra", []):
        footer_parts.append("<p>%s</p>" % para)
    html = (tpl.replace("__TITLE__", title).replace("__EYEBROW__", site["eyebrow"])
            .replace("__HEADING__", heading).replace("__SUBTITLE__", subtitle)
            .replace("__FOOTER__", "\n  ".join(footer_parts)))
    html = html.replace("__DATA__", data_json).replace("__CATS__", json.dumps(cats, ensure_ascii=False))
    html = html.replace("__TOTAL__", str(len(rows)))
    if any(p in html for p in ("__DATA__", "__CATS__", "__TITLE__", "__HEADING__", "__SUBTITLE__", "__FOOTER__")):
        raise SystemExit("Unreplaced placeholder remains in HTML template")
    (out / (base + ".html")).write_text(html, encoding="utf-8")
    (work / "index_deploy.html").write_text(html, encoding="utf-8", newline="")

    save_json(work / "rows.json", rows)
    save_json(work / "index_meta.json", {
        "generated_at": today,
        "github_user": user,
        "total": len(rows),
        "pages": pages_count,
        "category_count": len(cats),
        "category_counts": dict(cat_counts),
        "license_counts": dict(lic_counts),
        "unlabeled": unlabeled,
        "unreviewed": unreviewed,
        "stars_total": stars_total,
        "forks_total": forks_total,
        "html": str(out / (base + ".html")),
        "md": str(out / (base + ".md")),
        "deploy_html": str(work / "index_deploy.html"),
    })
    print("OK total=%d pages=%d categories=%s licenses=%s" % (len(rows), pages_count, dict(cat_counts), dict(lic_counts)))
    print("HTML:", out / (base + ".html"))
    print("MD  :", out / (base + ".md"))
    print("DEPLOY COPY:", work / "index_deploy.html")


if __name__ == "__main__":
    main()
