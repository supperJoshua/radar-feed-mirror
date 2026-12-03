# radar-feed-mirror

给自托管的 [freebie-radar](https://github.com/ZiChuanLan/freebie-radar) 用的源镜像。

原因：本机网络访问不了 LINUX DO、V2EX、Reddit、Steam 搜索、Telegram 频道预览页等站点。
这个仓库用 GitHub Actions（海外 IP）每 20 分钟抓一次，把结果落成标准 RSS 2.0 放在 `feeds/`，
本地雷达再按「自定义 RSS 源」读取 `raw.githubusercontent.com` 上的静态文件。

- 产物：`feeds/<slug>.xml`（RSS 2.0）+ `status.json`（每个源的抓取结果）
- 调度：`.github/workflows/mirror.yml`，每 20 分钟一次，也可手动 `Run workflow`
- 只抓公开页面，不涉及登录态；正文只做摘要，链接指回原站
