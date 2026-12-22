# JAV档案馆（awesomejav）

一个面向手机浏览的个人影片档案站：自动收集新上架作品，按关注的演员和偏好标签整理，支持收藏、关注、不感兴趣和已浏览记录，数据在多台设备间云端同步。

线上地址：<https://jav.xxznote.eu.org>（访问需年满 18 岁）

## 主要功能

### 浏览与发现
- **首页推荐**：展示最新上架作品，按「踩过」的偏好自动降权，减少不想看的内容（`public/rank.js`）。
- **精选 · 按演员归档**：精选作品按演员分组展示，方便集中浏览。
- **作品详情页**（`#/v/<番号>`）：封面、番号、标题、演员、片商、系列、标签、发售日期，以及剧照图集。
- **演员专辑**（`#/fav/<演员>`）：查看某位演员的全部作品，每部都能点进详情。
- **已浏览自动隐藏**：看过的作品不再出现在首页，统一放到「我的 › 已浏览」。

### 个人功能（需登录）
- **注册 / 登录**：账号密码登录，手机端登录长期有效，不会自动过期。
- **收藏**：一键收藏作品，点击即时响应，后台同步到云端。
- **关注演员**（`#/following`）：关注后优先推荐该演员的新作品。
- **不感兴趣**：对作品点「减少推荐」，系统会学习你的偏好（演员、系列、片商、标签），之后少推类似内容；可在「我的 › 不感兴趣」中查看或撤销。
- **已浏览记录**：自动记录看过的作品，在「我的 › 已浏览」中查看。
- **上传截图**：可为作品上传自己的截图，单张不超过 3MB，每个番号最多 40 张，存储在 Vercel Blob。
- **离线提示**：网络不可用时显示离线页面。

### 数据更新
- `scrape.py`：从 javtext / javtxt 等镜像抓取新上架作品，生成作品数据和封面。
- `dedupe.py`：作品去重。
- `javtext_watch/`：读取用户的关注、偏好、不感兴趣和已浏览记录，生成个性化推荐，已看过和不感兴趣的作品会被跳过。
- `sync_drive_uploads.py`：把 Google Drive 中的截图同步进站点图集并生成缩略图。
- `deploy.py`：打包并部署到 Vercel（务必使用 `--no-scrape`，否则会先触发抓取）。

## 技术架构

| 部分 | 说明 |
|------|------|
| 前端 | 纯静态单页应用（`public/index.html`、`app.js`、`auth.js`、`style.css`），基于 hash 路由，适配手机屏幕 |
| 后端 | Vercel Serverless Functions（`api/`）：`register`、`login`、`logout`、`me`、`upload`、`feed-prefs` |
| 存储 | Vercel Blob：用户记录 `users/{name}/…json`（保留最近 5 个版本）、会话 `sessions/{token}.json`、用户上传的截图；封面 / 缩略图 / 剧照（`covers/`、`thumbs/`、`samples/`）也在 Blob 上，前端通过 `public/asset-base.json` 的 `base` URL 加载 |
| 同步 | 收藏、关注、不感兴趣、已浏览先本地即时生效，再通过串行队列在后台写入云端，失败自动重试并提示 |
| 部署 | Vercel 或 **Cloudflare Workers**（`deploy_cloudflare.py`）；静态图与 `data.json` 在 R2；自定义域名 `jav.xxznote.eu.org` |

## 目录结构

```
api/              Serverless 接口（登录、注册、个人数据、上传、推荐偏好）
public/           前端页面与脚本
javtext_watch/    个性化推荐脚本
scrape.py         新作品抓取
dedupe.py         去重
deploy.py         部署脚本
sync_drive_uploads.py  Drive 截图同步
vercel.json       Vercel 配置
```

## 环境变量

| 变量 | 用途 |
|------|------|
| `BLOB_READ_WRITE_TOKEN` | Vercel Blob 读写（未配置 R2 时回退） |
| `R2_ACCOUNT_ID` / `R2_BUCKET` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | API 与会话/用户 JSON；`r2_sync.py` 上传静态资源 |
| `R2_PUBLIC_BASE` | R2 公共 URL（封面/`data.json`）；写入 `asset-base.json` |
| `CLOUDFLARE_API_TOKEN` | `wrangler deploy`（Cloudflare 重新上线） |
| `FEED_KEY` | 保护 `/api/feed-prefs` 推荐偏好接口 |

## 说明

本仓库只包含代码和配置。封面、缩略图、剧照等图片以及作品 data JSON 都不入库，已在 `.gitignore` 中排除。

### 静态图片与部署体积

- 抓取脚本仍会把封面 / 剧照写入本机 `public/covers/`、`public/thumbs/`、`public/samples/`（便于上传到 Blob）。
- **Vercel 部署包不再包含这些目录**（见 `deploy.py` 的 `DEPLOY_SKIP_PREFIXES`）；线上由 Blob 提供，路径与本地一致，例如 `covers/ABC-123.jpg` → `{base}/covers/ABC-123.jpg`。
- 封面与目录 JSON 在 R2：`python3 r2_sync.py --write-asset-base` 后 `public/asset-base.json` 指向 `R2_PUBLIC_BASE`。
- **Cloudflare 重新上线**：`python3 deploy_cloudflare.py`（先 `r2_sync`，再 `wrangler deploy`）；Worker 内复用现有 `api/*.js`，`/data.json` 等从 R2 代理。
- Vercel 部署仍可用 `deploy.py --no-scrape`；当设置 `R2_PUBLIC_BASE` 时自动把 `/data.json` rewrite 到 R2。
