# Runbook · 部署路径与排错案例

## 服务器与站点

所有机器相关的值都来自 `config.json`，换机器换服务器只改配置，不改文档和脚本。

| 项 | 取值（`config.json`） | 当前账号示例 |
|---|---|---|
| 服务器 | `site.ssh_host` | `root@<server-ip>` |
| 门户根目录 | `site.portal_root` | `/root/<portal-dir>` |
| 首页文件 | `<portal_root>/index.html` | 同左 |
| 索引页地址 | `<site.public_base>/<site.slug>/` | `https://ai-dba.top/github-projects/` |
| 索引页文件 | `<portal_root>/<site.slug>/index.html` | 同左 |
| 备份目录 | `/root/deploy-backups/` 下按时间戳分目录 | `homepage-<时间戳>/`、`github-projects-<时间戳>-<uuid>/` |
| SSH 私钥 | `site.ssh_key` | 本机绝对路径 |
| 已知主机 | `site.known_hosts` | 本机 `~/.ssh/known_hosts` |
| 发布脚本 | `site.publish_script` | `ai-dba-server-deploy/scripts/publish-static-html.ps1` |

## 工作目录

| 路径 | 内容 |
|---|---|
| `<work_dir>` | `repos.jsonl`、`repos_full.json`、`extra.json`、`rows.json`、`index_meta.json`、`index_deploy.html`、`homepage_live.html`、`homepage_new.html` |
| `<out_dir>` | 交付件 `GitHub项目索引.html` 与 `.md` |
| `homepage.local_file` | 首页本地工作副本（`sync_homepage.py --apply` 后自动跟随线上版本） |

## 首页「已开源工具」区块结构

位于「已部署工具」工具网格之后、VIBE CODING 之前。结构：

```html
<section class="section" id="open-source">
  <div class="section-head">
    <h2 class="section-title">已开源工具</h2>
    <span class="section-subtitle">github.com/<user> · <N>个公开仓库</span>
  </div>
  <div class="oss-grid">
    <a href="<public_base>/<slug>/" class="oss-stat animate delay-1">
      <div class="oss-num"><N></div>
      <div class="oss-label">公开仓库</div>
      ...
    </a>
    <a ...><div class="oss-num"><P></div><div class="oss-label">启用 Pages</div>...</a>
    <a ...><div class="oss-num"><C></div><div class="oss-label">主题分组</div>...</a>
  </div>
  <div class="oss-foot">...<a href="<public_base>/<slug>/">查看完整项目索引 →</a></div>
</section>
```

样式沿用原站瑞士风格：强调色 `var(--accent)`（当前 `#ef3d1f` 红）、直角无圆角、细边框、hover 变黑边。历史上曾误用克莱因蓝 `#002FA7` 与 14px 圆角，被用户打回，后来统一回红色与直角。索引页自身使用克莱因蓝（`#002fa7`），两页配色体系不同是刻意保留的。

## 排错案例（真实发生过）

1. **首页被外部更新覆盖**：12-24 部署前发现线上首页已从 21 张卡变 24 张（新增 `ai-strategy-2027` 等三张），本地副本落后。处理方式：`scp` 拉线上文件做基线，只替换开源统计四处数字，保留全部新卡。`sync_homepage.py` 已把这条固化为默认行为。
2. **`socratic-galaxy` 默认分支不是 main**：默认分支为 `product/skill-foundation-v0.4`，用 main 提交返回 422/409。补授权脚本一律读取仓库 `default_branch`。
3. **NOASSERTION ≠ 没有许可**：创业类 Skill 与 `research-*` 的 LICENSE 正文是 MIT，因 LICENSE 里附了第三方致谢或仓库含 NOTICE.md，GitHub 识别为 NOASSERTION。索引按 MIT 记录并在 `tech` 里注明。
4. **公网比本地多 367 字节**：是 Cloudflare 注入的统计脚本，位于 `</body>` 前，字节级比对 prefix+suffix 覆盖整份文件、`local_middle=0`。不要为这 367 字节改部署。
5. **代理 502**：公网验收偶发 `Tunnel connection failed: 502 Bad Gateway`，重试即可；`verify_public.py` 内置 3 次重试。
6. **PowerShell 中文路径**：发布脚本用 PowerShell 读路径，中文文件名可能触发编码问题；因此 `build_index.py` 固定把部署副本写成 `<work_dir>/index_deploy.html`。
7. **`gh api` 翻页**：仓库列表务必带 `--paginate` 与 `per_page=100`，否则超过 30 个仓库会截断。

## 索引页设计约束

- 单文件自包含，零外链资源；表格数据以内嵌 JSON 的 `<script id="rows">` 注入
- 列：项目 / 主题 / 一句话定位 / 核心内容 / 形态与技术 / 在线与更新 / 许可证
- 支持关键词搜索、主题筛选、按最近推送 / 创建时间 / 名称 / 主题排序
- 所有网格用 `minmax(0,1fr)` 防溢出
- 采集日期取构建当天日期，不要写死

## 常用检查命令

```bash
# 线上首页当前哈希（<ssh_key>、<ssh_host>、<portal_root> 取自 config.json）
ssh -i "<ssh_key>" -o BatchMode=yes "<ssh_host>" "sha256sum <portal_root>/index.html"

# 查看门户外新增子目录
ssh -i "<ssh_key>" -o BatchMode=yes "<ssh_host>" "ls -lt <portal_root> | head -30"

# 服务器本机直连验证（绕过 Cloudflare）
curl -sS -H "Host: <public-host>" -o /dev/null -w '%{http_code}\n' http://127.0.0.1/<slug>/
```
