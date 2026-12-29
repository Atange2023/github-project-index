# -*- coding: utf-8 -*-
"""Optional: backfill course-IP licensing files for unlicensed repositories.

Policy (see references/licensing-policy.md):
  * Code / Skill        -> Apache-2.0 (LICENSE)
  * Course materials    -> CC BY-NC-SA 4.0 (CONTENT_LICENSE.md)
  * README gets a license statement block at the top.

Dry-run by default. Only run after the repository owner explicitly confirms
the backfill. Repositories that intentionally have no open license yet
(e.g. a README stating 尚未指定开放许可) should be excluded via --exclude.

Usage:
    python scripts/apply_course_license.py                 # list targets
    python scripts/apply_course_license.py --apply
    python scripts/apply_course_license.py --apply --exclude DOMINIC_PPT,ai-enterprise-handbook
"""
import argparse
import base64
import concurrent.futures
import json

from _config import ROOT, gh, load_config, load_json

CONTENT_LICENSE = """# 课程内容授权

本仓库中的讲义、案例卡、图示、海报等教学内容采用 Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International（CC BY-NC-SA 4.0）授权。

- 署名：课程作者 / AI 企业应用落地课程
- 非商业使用
- 衍生内容以相同协议共享
- 商标、品牌名、头像、Logo 不在授权范围内
- 第三方素材按原出处许可执行

完整协议：https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh

代码与 Skill 的授权见 [LICENSE](LICENSE)，两者分开管理。
"""

README_BLOCK = """## 授权声明

- 代码与 Skill：Apache License 2.0（详见 [LICENSE](LICENSE)）。保留版权与许可声明，改动处标注；在权属清晰的前提下允许商用与闭源分发。
- 课程内容、讲义、案例卡、图示：CC BY-NC-SA 4.0（署名、非商业、相同方式共享），详见 [CONTENT_LICENSE.md](CONTENT_LICENSE.md)。
- 品牌名、头像、Logo 不在上述授权范围内，使用需另行书面许可。
- 第三方素材按原出处许可执行。

"""


def b64(s):
    return base64.b64encode(s.encode("utf-8")).decode("ascii").replace("\n", "")


def api(path, method="GET", fields=None):
    cmd = ["api", path] + ([] if method == "GET" else ["--method", method])
    for k, v in (fields or {}).items():
        cmd += ["-f", "%s=%s" % (k, v)]
    r = gh(cmd, check=False)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def put_file(user, repo, branch, path, text, message):
    rc, out, _ = api("repos/%s/%s/contents/%s" % (user, repo, path))
    sha = None
    if rc == 0 and out:
        try:
            sha = json.loads(out).get("sha")
        except Exception:  # noqa: BLE001
            sha = None
    fields = {"message": message, "content": b64(text), "branch": branch}
    if sha:
        fields["sha"] = sha
    rc, _, err = api("repos/%s/%s/contents/%s" % (user, repo, path), "PUT", fields)
    return ("OK " + path + (" (updated)" if sha else " (created)")) if rc == 0 else ("FAIL %s: %s" % (path, err[:180]))


def process(user, repo, license_text, license_name):
    name = repo["name"]
    branch = repo.get("default_branch") or "main"
    logs = []
    if license_name == "apache-2.0":
        logs.append(put_file(user, name, branch, "LICENSE", license_text, "docs: add Apache-2.0 license for code and skills"))
        logs.append(put_file(user, name, branch, "CONTENT_LICENSE.md", CONTENT_LICENSE, "docs: add CC BY-NC-SA notice for course materials"))
    rc, out, _ = api("repos/%s/%s/contents/README.md" % (user, name))
    if rc == 0 and out:
        try:
            old = base64.b64decode(json.loads(out)["content"]).decode("utf-8", errors="replace")
            if README_BLOCK.strip() not in old:
                logs.append(put_file(user, name, branch, "README.md", README_BLOCK + old, "docs: add license statement to README"))
            else:
                logs.append("SKIP README.md (already has statement)")
        except Exception as exc:  # noqa: BLE001
            logs.append("FAIL README decode: %s" % exc)
    else:
        logs.append(put_file(user, name, branch, "README.md", README_BLOCK + "# %s\n" % name, "docs: add README with license statement"))
    return name, logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--repos", help="comma separated repo names; default = every repo without a license")
    ap.add_argument("--exclude", default="", help="comma separated repo names to skip")
    ap.add_argument("--license", default="apache-2.0", choices=["apache-2.0"])
    args = ap.parse_args()
    cfg = load_config(args.config)
    user = cfg["github_user"]
    full = load_json(cfg["work_dir"] / "repos_full.json")
    exclude = {x.strip() for x in args.exclude.split(",") if x.strip()}
    if args.repos:
        wanted = {x.strip() for x in args.repos.split(",") if x.strip()}
        targets = [r for r in full if r["name"] in wanted]
    else:
        targets = [r for r in full if not ((r.get("extra") or {}).get("license")) and r["name"] not in exclude]
    print("TARGETS %d: %s" % (len(targets), [r["name"] for r in targets]))
    if not targets:
        print("Nothing to do.")
        return
    if not args.apply:
        print("DRY RUN. Re-run with --apply after the owner confirms.")
        return
    license_text = gh(["api", "licenses/%s" % args.license, "--jq", ".body"]).stdout
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda r: process(user, r, license_text, args.license), targets))
    for name, logs in results:
        print(name, "|", " ; ".join(logs))
    (cfg["work_dir"] / "license_commit_log.json").write_text(
        json.dumps({n: l for n, l in results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nRe-run scripts/sync_repos.py afterwards to refresh license fields.")


if __name__ == "__main__":
    main()
