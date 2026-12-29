---
name: github-project-index
description: 刷新 GitHub 账号的公开仓库索引并同步线上页面。当用户说「更新 GitHub 索引」「GitHub 有新项目/SKILL 发布」「刷新 ai-dba.top 首页已开源工具」或需要把仓库清单重新发布到 ai-dba.top/github-projects/ 时使用。抓取仓库、对比新增、生成可检索的 HTML/Markdown 索引表、同步首页统计、部署并做公网验收。
---

# GitHub Project Index

把「GitHub 账号新增仓库 → 更新索引表格 → 同步首页统计 → 重新发布 → 公网验收」这条固定流水线做成可重复执行的动作。脚本全部参数化，换一台电脑只需改 `config.json` 与完成 `check_env.py`。

## 适用场景

- 用户说 GitHub 上又发布了新仓库 / 新 SKILL，要更新索引表格
- 要重新发布 `https://ai-dba.top/github-projects/`
- 首页「已开源工具」区块的仓库数、Pages 数与索引对不上
- 首次在新电脑上重建整套索引

不适用：单个仓库的 README 修改、给仓库补授权文件（除非用户明确要求，走文末「可选：补授权」）。

## 前置条件

| 依赖 | 说明 |
|---|---|
| `gh` CLI 已登录 | `gh auth status` 正常；需要 repo 读权限，补授权还需写权限 |
| Python 3.8+ | 仅标准库，无第三方包 |
| 部署技能 | 本机需有 `ai-dba-server-deploy` 的 `publish-static-html.ps1`，路径写在 `config.json → site.publish_script` |
| SSH 私钥 | 路径写在 `config.json → site.ssh_key`，用于读写服务器首页 |

新电脑先跑自检：

```bash
cd <本技能目录>
python scripts/check_env.py
```

输出全部 `[OK]` 才继续；`[!!]` 项按提示修 `config.json`。若只是重建本地索引、不发布，SSH 与 publish 脚本缺失可忽略。

## 一次完整更新（标准流程）

以下命令都在**本技能目录**执行，工作目录与产出目录来自 `config.json`（`work_dir` 存快照，`out_dir` 存交付件）。

### 第 1 步：抓取并对比新增

```bash
python scripts/sync_repos.py
```

输出 `================ DELTA ================` 段落会列出：

- `NEW_REPOS`：新增仓库名；每个新仓库还会打印创建/推送时间、语言、许可证、Pages、描述、根目录文件、README 或 SKILL.md 摘要
- `MISSING_FROM_GITHUB`：人工索引里有、GitHub 上已消失的仓库（改名或删除）

**有新增时必须继续第 2 步**。没有新增直接跳到第 3 步。

### 第 2 步：为新仓库写人工条目

先读该仓库的 README 或 SKILL.md（快照里已缓存 `repos_full.json` 的 `readme` 与 `extra.json` 的 `skill`，也可直接 `gh api repos/<user>/<repo>/readme`）。然后把一条记录追加到 `data/curated.json`：

```json
{
  "name": "repo-name",
  "cat": "biz | skill | work | web",
  "form": "Agent Skill / Web 应用 / 单文件 HTML 站点 / ...",
  "summary": "一句话定位，20 字以内",
  "detail": "面向谁、解决什么、交付什么、关键机制，60–110 字；只写 README/SKILL.md 里有的事实",
  "tech": "形态与技术；许可证（如 MIT、Apache-2.0、未标注）"
}
```

要点：

- `cat` 只能取 `config.json → categories` 的四个键之一，不要新造分类
- `summary` 与 `detail` 要写出「别人看完能决定要不要点进去」的信息量，禁止推断 README 没有的能力
- README 缺失或只有模板时，在 `tech` 末尾注明「无 README（说明见 SKILL.md）」或「README 仍为模板」
- 仓库没有 LICENSE 文件就写「未标注」，不要替作者假设许可；README 里口头写了「MIT License」但仓库没有 LICENSE 文件的，仍记「未标注」，在 `tech` 里注明「README 声明 MIT，仓库暂无 LICENSE 文件」
- GitHub 显示 `NOASSERTION` 但 LICENSE 正文是 MIT 的（通常因附了第三方致谢），照实写「MIT（GitHub 显示 NOASSERTION）」，`build_index.py` 会据此归一为 MIT

### 第 3 步：生成索引

```bash
python scripts/build_index.py --strict
```

产出（在 `out_dir`）：

- `GitHub项目索引.html`：自包含单页，全量行可搜索、按主题筛选、四列排序，项目名与在线站点可点击
- `GitHub项目索引.md`：同内容 Markdown 表，方便粘贴进文档
- `work_dir/index_deploy.html`：ASCII 文件名副本，专供发布脚本使用（避免 PowerShell 处理中文路径）
- `work_dir/index_meta.json`：总数 / Pages 数 / 主题数 / 许可分布，供后续脚本读取

`--strict` 会在存在未人工复核仓库时直接失败。出现 `UNREVIEWED` 就回第 2 步补齐，不要绕过。若 `MISSING_FROM_GITHUB` 非空，从 `curated.json` 删除对应条目后再构建。

### 第 4 步：同步首页统计（先预演，再应用）

首页「已开源工具」区块展示：N 个公开仓库、P 个启用 Pages、4 个主题分组，下方 4 处链接指向索引页。

```bash
python scripts/sync_homepage.py          # 预演，只打印计划与哈希
```

脚本会先 `scp` 拉取**线上最新首页**作为基线，只在本地改四处数字：

1. 副标题 `github.com/<user> · N个公开仓库`
2. 三张统计卡的 `oss-num`（公开仓库 / 启用 Pages / 主题分组）

**关键约定**：线上首页可能被别的流程改过（例如新增工具卡片、改 21→24 个作品）。脚本以线上版本为基线，本地旧稿另存为 `work_dir/homepage_local_stale_*.html`；不要用本地旧稿直接覆盖线上。若预演显示 `tool-card` 数量变了，脚本会直接报错。

确认输出无误后应用：

```bash
python scripts/sync_homepage.py --apply
```

脚本会：上传到临时文件 → 校验远端临时文件哈希 → 校验线上目标未被并发改动 → 备份到 `/root/deploy-backups/homepage-<时间戳>/` → 安装并校验哈希 → 同步更新本地首页副本。

### 第 5 步：发布索引页（先 PlanOnly，再正式）

发布统一走 `ai-dba-server-deploy` 的脚本（Windows PowerShell）：

```powershell
# 1. 预检（不联网、不改远端）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "<site.publish_script>" `
  -LocalHtml "<work_dir>/index_deploy.html" -Slug "github-projects" -PlanOnly

# 2. 用户确认后正式发布
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "<site.publish_script>" `
  -LocalHtml "<work_dir>/index_deploy.html" -Slug "github-projects"
```

`<site.publish_script>` 用 `config.json` 中的实际路径。脚本自带：Nginx 网关预检、目标备份、SHA-256 校验、服务器本地与公网双重验证。不要手工 `scp` 覆盖索引页。

**只有用户明确要求上线时才执行正式发布**；只让更新表格就停在第 3 步并交付文件。

### 第 6 步：公网验收

```bash
python scripts/verify_public.py
```

验收项：

- 索引页与首页均返回 200
- 公网响应与本地文件差异是「纯插入」——通常为 Cloudflare 注入的 367 字节统计脚本，`local_middle=0` 即源文件零改动
- 索引页行数等于 `index_meta.total`，无残留占位符
- 首页副标题与三张统计卡数字与索引一致，工具卡数量正常、索引链接仍在

遇到 `502 Bad Gateway` 属代理抖动，脚本自动重试 3 次。

## 新电脑迁移清单

1. 复制整个技能目录到目标机器的技能目录（如 `~/.workbuddy/skills/github-project-index/`）
2. 复制 `config.example.json` 为 `config.json`，再修改：
   - `github_user`：目标 GitHub 账号
   - `work_dir` / `out_dir`：本机可写的路径（**C 盘紧张时务必放 D 盘**）
   - `site.publish_script` / `site.ssh_key` / `site.known_hosts` / `site.ssh_host` / `site.portal_root`：本机实际路径与服务器
   - `homepage.local_file`：本机首页工作副本路径；文件不存在也能跑，脚本会从线上拉取
   - `notes.md_extra` / `notes.footer_extra`：按当前许可状态改文案
3. `gh auth login`，然后 `python scripts/check_env.py`
4. 按第 1→6 步执行

> `config.json` 含本机路径与服务器信息，已在 `.gitignore` 中排除，不要提交到公开仓库。

## 可选：给未标注仓库补课程授权

仅当用户明确要求时执行，先读 `references/licensing-policy.md`。默认策略：

- 代码与 Skill：Apache-2.0
- 课件、案例卡、图示：CC BY-NC-SA 4.0
- 品牌名、头像、Logo：不进 CC 授权

```bash
python scripts/apply_course_license.py                 # 只列目标
python scripts/apply_course_license.py --apply         # 逐个提交 LICENSE / CONTENT_LICENSE.md / README 声明
```

注意两点：

- 仓库 README 明确写着「尚未指定开放许可」的，先用 `--exclude` 排除，不要替作者做决定
- 并发提交偶发网关错误，脚本会打印 `FAIL`；失败项单独重跑（`--repos <name>`）即可，远端分支一律取仓库的 `default_branch`，可能是 `product/...` 之类非 main 分支

补完后重跑第 1 步与第 3 步，索引里的许可列会自动更新。

## 常见问题与硬规则

| 现象 | 处理 |
|---|---|
| `gh CLI is not authenticated` | `gh auth login` |
| 首页 `LIVE_CHANGED_DURING_SYNC` | 预演与应用之间线上首页被改，重新预演再应用 |
| 首页 `Homepage pattern matched 0 times` | 线上首页结构变了，先人工检查「已开源工具」区块的 class 是否仍为 `oss-num` / `oss-label` |
| 发布脚本报 `Slug has an explicit Nginx location` | 该 slug 被特殊路由，停手查 Nginx，不要覆盖 |
| 公网 200 但内容是「唐博士 | 工具门户」 | 请求落到了首页兜底，说明子目录未生效，检查发布脚本输出中的目标路径与备份 |
| 本地与线上首页哈希不同 | 正常：以线上为基线；脚本已把本地旧稿存到 `work_dir/homepage_local_stale_*.html` |

硬规则：

1. 正式发布前必须 `-PlanOnly` 并把计划交给用户确认；未获明确指令不部署
2. 首页只改开源统计四处数字，不动工具卡片、文案与页脚备案
3. 不改仓库里的代码或授权文件（补授权属独立可选流程，且需用户确认）
4. 新仓库描述只写 README / SKILL.md 可查的事实，宁缺勿编
5. 所有产物落到 `config.json` 指定的 `out_dir`，不要把大文件写进 C 盘用户目录

## 文件说明

| 路径 | 作用 |
|---|---|
| `config.example.json` | 配置模板；复制为 `config.json` 后填入本机路径与服务器信息 |
| `data/curated.json` | 人工撰写的分类 / 定位 / 技术许可说明，新增仓库往里加条目 |
| `templates/index.template.html` | 索引页模板，克莱因蓝配色与交互逻辑 |
| `scripts/sync_repos.py` | 抓取仓库 + README/树/语言/Pages/许可，打印增量 |
| `scripts/build_index.py` | 生成 HTML / MD / 部署副本 / meta |
| `scripts/sync_homepage.py` | 首页开源统计同步，默认预演 |
| `scripts/verify_public.py` | 两个页面的公网验收 |
| `scripts/apply_course_license.py` | 可选补授权 |
| `scripts/check_env.py` | 新电脑环境自检 |
| `references/runbook.md` | 部署细节、服务器路径、排错案例 |
| `references/licensing-policy.md` | 课程知识产权分层授权口径与依据 |
