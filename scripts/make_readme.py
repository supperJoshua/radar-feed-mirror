#!/usr/bin/env python3
"""把镜像出来的 feeds/*.xml 汇总成仓库首页 README.md。

手机打开 https://github.com/supperJoshua/radar-feed-mirror 就能直接看到
「今天能领什么」，不用连云主机、不用装客户端。
"""
import glob
import html
import pathlib
import re
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAT = {
    "game": ("reddit", "steam", "itch", "cheapshark", "isthereanydeal", "ggdeals", "auto-free", "gamerpower"),
    "pan": ("tg-pan", "yunpan"),
    "community": ("linuxdo", "nodeseek", "v2ex", "vpser", "nodeloc", "deepflood", "keylol"),
}

def group(slug):
    for g, keys in CAT.items():
        if any(k in slug for k in keys):
            return g
    return "web"

def parse(path):
    txt = path.read_text(encoding="utf-8", errors="ignore")
    out = []
    for m in re.finditer(r"<item>(.*?)</item>", txt, re.S):
        b = m.group(1)
        t = re.search(r"<title>(.*?)</title>", b, re.S)
        l = re.search(r"<link>(.*?)</link>", b, re.S)
        d = re.search(r"<pubDate>(.*?)</pubDate>", b, re.S)
        if not t or not l:
            continue
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1))).strip()
        link = html.unescape(l.group(1)).strip()
        when = None
        if d:
            try:
                when = parsedate_to_datetime(d.group(1).strip())
            except Exception:
                when = None
        out.append({"title": title, "link": link, "date": when, "slug": path.stem})
    return out

def title_of(slug):
    mapping = {
        "steam-free": "Steam 限免", "itch-free": "itch.io 限免", "cheapshark-free": "CheapShark",
        "giveawayoftheday": "Giveaway of the Day", "heyitsfree": "Hey It's Free",
        "nodeseek-welfare": "NodeSeek", "vpser": "VPS 优惠",
    }
    return mapping.get(slug, slug)

def main():
    files = sorted(glob.glob(str(ROOT / "feeds" / "*.xml")))
    items = []
    for f in files:
        items += parse(pathlib.Path(f))

    items.sort(key=lambda x: x["date"] or datetime(1970, 1, 1, tzinfo=timezone.utc), reverse=True)
    latest = items[:50]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%MZ")

    lines = [
        "# 资源雷达 · 海外源镜像",
        "",
        f"自动抓取时间：**{now}** ｜ 本文由 GitHub Actions 生成，每 20 分钟刷新一次。",
        "",
        "手机直接看这里就行；完整筛选、分类、收藏在云主机的「资源雷达」里（`127.0.0.1:8788`）。",
        "",
        "## 最新 50 条",
        "",
        "| 时间 | 条目 | 来源 |",
        "|---|---|---|",
    ]
    for it in latest:
        when = it["date"].strftime("%m-%d %H:%M") if it["date"] else "—"
        lines.append(f'| {when} | [{it["title"][:90]}]({it["link"]}) | {title_of(it["slug"])} |')

    lines += [
        "",
        "## 源状态",
        "",
        "抓取结果见 [status.json](status.json)；失败一般是对方 Cloudflare 拦截，不影响的源照常更新。",
        "",
        "## 说明",
        "",
        "- 这里只是**抓取代理**：GitHub 的出口 IP 能连 Reddit / Telegram / Steam 等，云主机直连被墙。",
        "- 云主机的资源雷达通过 `https://raw.githubusercontent.com/supperJoshua/radar-feed-mirror/main/feeds/<slug>.xml` 读取这些结果。",
        "- 要加源或改通道：编辑 `scripts/mirror.py` 或 `scripts/netfetch.py`，push 后 20 分钟内生效。",
    ]
    (ROOT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"README: {len(items)} 条总，写入 {len(latest)} 条")

if __name__ == "__main__":
    main()
