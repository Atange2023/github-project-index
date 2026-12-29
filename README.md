# github-project-index

一个可移植的 Agent Skill：把「GitHub 账号新增仓库 → 更新索引表格 → 同步门户首页统计 → 重新发布 → 公网验收」这条固定流水线做成可重复执行的脚本，供其他电脑上的 Agent 直接复用。

## 能力

- 抓取 GitHub 账号下全部公开仓库，自动对比上次索引，列出新增 / 消失的仓库
- 为每个仓库生成可检索、可筛选、可排序的自包含 HTML 索引页与同内容 Markdown 表格
- 把公开仓库数、启用 Pages 数、主题分组数同步到门户首页，且始终以**线上实时首页**为基线，不覆盖他人新增的工具卡片
- 发布索引页到门户子路径并做公网验收（HTTP 200、行数、占位符、字节级比对）

## 安装

```bash
# 放入本机技能目录，例如 WorkBuddy / Claude Code / Codex 的 skills 目录
git clone https://github.com/Atange2023/github-project-index.git ~/.workbuddy/skills/github-project-index
cd ~/.workbuddy/skills/github-project-index

# 生成本机配置
cp config.example.json config.json
# 编辑 config.json：账号、工作目录、门户站点、SSH 与发布脚本路径
```

依赖：`gh` CLI 已登录、Python 3.8+（仅标准库）、部署机需有 `ai-dba-server-deploy` 的 `publish-static-html.ps1` 与服务器 SSH 访问（仅发布时需要）。

先跑环境自检：

```bash
python scripts/check_env.py
```

## 使用

把仓库交给 Agent 并安装为 Skill 后，直接用自然语言触发，例如：

- 「更新我的 GitHub 项目索引」
- 「GitHub 上新发布了 Skill，刷新索引并同步线上页面」

也可以按 `SKILL.md` 的六步手动执行：

```bash
python scripts/sync_repos.py        # 1. 抓取并对比新增
# 2. 为新仓库在 data/curated.json 补人工条目
python scripts/build_index.py --strict   # 3. 生成 HTML / Markdown / 部署副本
python scripts/sync_homepage.py          # 4. 首页统计预演
python scripts/sync_homepage.py --apply  #    确认后应用
# 5. 用 publish-static-html.ps1 先 -PlanOnly 再正式发布索引页
python scripts/verify_public.py          # 6. 公网验收
```

## 目录结构

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 完整流程、硬规则与排错（Agent 入口） |
| `config.example.json` | 配置模板；`config.json` 为本机配置且不入库 |
| `data/curated.json` | 人工撰写的分类 / 定位 / 技术许可说明 |
| `templates/index.template.html` | 索引页模板（克莱因蓝配色与交互） |
| `scripts/sync_repos.py` | 抓取仓库与 README / 目录 / 语言 / Pages / 许可，打印增量 |
| `scripts/build_index.py` | 生成 HTML / Markdown / 部署副本 / meta |
| `scripts/sync_homepage.py` | 首页开源统计同步，默认预演 |
| `scripts/verify_public.py` | 两个页面的公网验收 |
| `scripts/apply_course_license.py` | 可选：为未标注仓库补分层授权（先预演） |
| `scripts/check_env.py` | 新电脑环境自检 |
| `references/runbook.md` | 部署路径、首页区块结构与真实排错案例 |
| `references/licensing-policy.md` | 课程知识产权分层授权口径与依据 |

## 硬规则

1. 正式发布前必须 `-PlanOnly` 并把计划交给用户确认；未获明确指令不部署
2. 首页只改开源统计四处数字，不动工具卡片、文案与页脚备案
3. 不改仓库里的代码或授权文件；补授权属独立可选流程且需用户确认
4. 新仓库描述只写 README / SKILL.md 可查的事实，宁缺勿编
5. 所有产物落到 `config.json` 指定的 `out_dir`，不要把大文件写进 C 盘用户目录

## 许可

- 代码与 Skill：Apache License 2.0，见 [LICENSE](LICENSE)
- 文档与课程内容：CC BY-NC-SA 4.0，见 [CONTENT_LICENSE.md](CONTENT_LICENSE.md)
