#!/usr/bin/env python3
"""把被墙/被盾的源抓成静态 RSS，供 freebie-radar 以自定义 RSS 源读取。仅用标准库。"""
import html
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "feeds"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

F = [
    ("linuxdo-welfare", "rss", "LINUX DO · 福利羊毛", "https://linux.do/c/welfare/36.rss"),
    ("linuxdo-develop", "rss", "LINUX DO · 开发调优", "https://linux.do/c/develop/4.rss"),
    ("linuxdo-news", "rss", "LINUX DO · 前沿快讯", "https://linux.do/c/news/34.rss"),
    ("linuxdo-domestic", "rss", "LINUX DO · 国产替代", "https://linux.do/c/domestic/98.rss"),
    ("nodeseek-welfare", "rss", "NodeSeek · 福利情报", "https://rss.nodeseek.com/"),
    ("vpser", "rss", "VPS 优惠 · vpser", "https://www.vpser.net/feed"),
    ("giveawayoftheday", "rss", "Giveaway of the Day", "https://www.giveawayoftheday.com/feed/"),
    ("heyitsfree", "rss", "Hey It's Free", "https://heyitsfree.net/feed/"),
    ("itch-free", "rss", "itch.io 限时免费", "https://itch.io/games/on-sale.xml"),
    ("reddit-freegamefindings", "pp", "Reddit · FreeGameFindings", "https://api.pullpush.io/reddit/search/submission/?subreddit=FreeGameFindings&size=30&sort=desc&sort_type=created_utc"),
    ("reddit-freebies", "pp", "Reddit · freebies", "https://api.pullpush.io/reddit/search/submission/?subreddit=freebies&size=30&sort=desc&sort_type=created_utc"),
    ("reddit-efreebies", "pp", "Reddit · efreebies", "https://api.pullpush.io/reddit/search/submission/?subreddit=efreebies&size=30&sort=desc&sort_type=created_utc"),
    ("reddit-apphookup", "pp", "Reddit · AppHookup", "https://api.pullpush.io/reddit/search/submission/?subreddit=AppHookup&size=30&sort=desc&sort_type=created_utc"),
    ("reddit-freeebooks", "pp", "Reddit · FreeEBOOKS", "https://api.pullpush.io/reddit/search/submission/?subreddit=FreeEBOOKS&size=30&sort=desc&sort_type=created_utc"),
    ("reddit-freegamesonsteam", "pp", "Reddit · FreeGamesOnSteam", "https://api.pullpush.io/reddit/search/submission/?subreddit=FreeGamesOnSteam&size=30&sort=desc&sort_type=created_utc"),
    ("v2ex-free", "v2ex", "V2EX · 免费赠送", "https://www.v2ex.com/api/topics/show.json?node_name=free"),
    ("v2ex-deals", "v2ex", "V2EX · 优惠信息", "https://www.v2ex.com/api/topics/show.json?node_name=deals"),
    ("cheapshark-free", "cheapshark", "CheapShark 免费/1 美元内",
     "https://www.cheapshark.com/api/1.0/deals?upperPrice=1&pageSize=40"),
    ("steam-free", "steam", "Steam 限时免费",
     "https://store.steampowered.com/search/results/?query&start=0&count=50&maxprice=free&specials=1&infinite=1&cc=us&l=schinese"),
    ("tg-freegamesnews", "tg", "TG · freegamesnews", "https://t.me/s/freegamesnews"),
    ("tg-steamfreebies", "tg", "TG · steamfreebies", "https://t.me/s/steamfreebies"),
    ("tg-yunpanxunlei", "tg", "TG · yunpanxunlei", "https://t.me/s/yunpanxunlei"),
    ("tg-sharealiyun", "tg", "TG · sharealiyun", "https://t.me/s/sharealiyun"),
    ("tg-yunpans", "tg", "TG · yunpans", "https://t.me/s/yunpans"),
    ("tg-yiove", "tg", "TG · YioveComplex", "https://t.me/s/YioveComplex"),
]


def fetch(url, tries=2):
    """直连失败（403/429/超时）时退到 r.jina.ai 文本代理再试一次。"""
    headers = [
        {"User-Agent": UA, "Accept": "*/*"},
        {"User-Agent": "radar-feed-mirror/1.0 (+https://github.com/supperJoshua/radar-feed-mirror)", "Accept": "*/*"},
    ]
    last = "unknown"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers[i % len(headers)])
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.status, r.read()
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
            time.sleep(2)
    try:
        req = urllib.request.Request(
            "https://r.jina.ai/" + url,
            headers={"User-Agent": UA, "x-return-format": "text", "Accept": "*/*"},
        )
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"{last}；jina 兜底也失败：{type(e).__name__}: {e}")


def dt(v=None):
    if isinstance(v, (int, float)):
        d = datetime.fromtimestamp(v, tz=timezone.utc)
    elif isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            d = datetime.now(tz=timezone.utc)
    else:
        d = datetime.now(tz=timezone.utc)
    return format_datetime(d if d.tzinfo else d.replace(tzinfo=timezone.utc))


def strip(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return html.unescape(re.sub(r"[ \t]+", " ", s)).strip()


def rss(title, link, items):
    o = ['<?xml version="1.0" encoding="UTF-8"?>', "<rss version=\"2.0\"><channel>",
         f"<title>{html.escape(title)}</title>", f"<link>{html.escape(link)}</link>",
         f"<description>{html.escape(title)}（GitHub Actions 镜像）</description>",
         f"<lastBuildDate>{dt()}</lastBuildDate>"]
    for it in items:
        if not it.get("title") or not it.get("link"):
            continue
        o += ["<item>", f"<title>{html.escape(it['title'][:300])}</title>",
              f"<link>{html.escape(it['link'])}</link>",
              f"<guid>{html.escape(it['link'])}</guid>",
              f"<pubDate>{dt(it.get('date'))}</pubDate>",
              f"<description><![CDATA[{it.get('desc', '')[:1500]}]]></description>"]
        for t in it.get("tags") or []:
            o.append(f"<category>{html.escape(t)}</category>")
        o.append("</item>")
    o.append("</channel></rss>")
    return "\n".join(o)


def conv(kind, raw, url):
    if kind == "pp":
        items = []
        for d in json.loads(raw).get("data", []):
            permalink = d.get("permalink") or ""
            items.append({
                "title": d.get("title", ""),
                "link": "https://www.reddit.com" + permalink if permalink else d.get("url", ""),
                "date": d.get("created_utc"),
                "desc": (d.get("selftext") or d.get("url") or "")[:1200],
                "tags": ["reddit", d.get("subreddit", ""), d.get("link_flair_text") or ""],
            })
        sub = url.split("subreddit=")[1].split("&")[0]
        return "Reddit · " + sub, items
    if kind == "v2ex":
        items = [{"title": t.get("title", ""), "link": t.get("url") or f"https://www.v2ex.com/t/{t.get('id')}",
                  "date": t.get("created"), "desc": t.get("content", "")[:1200],
                  "tags": ["v2ex", (t.get("node") or {}).get("title", "")]} for t in json.loads(raw)]
        return "V2EX", items
    if kind == "cheapshark":
        items = []
        for d in json.loads(raw):
            app = d.get("steamAppID")
            items.append({"title": f"{d.get('title', '')}（${d.get('salePrice', '?')}）",
                          "link": f"https://store.steampowered.com/app/{app}" if app else
                                  f"https://www.cheapshark.com/redirect?dealID={d.get('dealID', '')}",
                          "desc": f"原价 ${d.get('normalPrice')} → 现价 ${d.get('salePrice')}",
                          "tags": ["cheapshark", "低价"]})
        return "CheapShark", items
    if kind == "steam":
        body = json.loads(raw).get("results_html") or ""
        items = []
        for m in re.finditer(r'<a href="(https://store\.steampowered\.com/app/\d+[^"]*)"[^>]*>(.*?)</a>', body, re.S):
            tm = re.search(r'<span class="title">(.*?)</span>', m.group(2), re.S)
            if tm:
                items.append({"title": strip(tm.group(1)), "link": m.group(1).split("?")[0],
                              "desc": "Steam 限时免费（100% off）", "tags": ["steam", "限时免费"]})
        return "Steam 限时免费", items
    # telegram
    text = raw.decode("utf-8", "ignore")
    ch = url.rstrip("/").split("/")[-1]
    items = []
    for block in re.split(r'<div class="tgme_widget_message\b', text)[1:]:
        pm = re.search(r'data-post="([^"]+)"', block)
        tm = re.search(r'<time[^>]*datetime="([^"]+)"', block)
        cm = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.S)
        body = strip(cm.group(1)) if cm else ""
        if not pm or not body:
            continue
        items.append({"title": body.split("\n")[0][:180], "link": f"https://t.me/{pm.group(1)}",
                      "date": tm.group(1) if tm else None, "desc": body[:1200],
                      "tags": ["telegram", ch]})
    return f"Telegram · {ch}", items


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    status = {}
    for slug, kind, name, url in F:
        try:
            _, raw = fetch(url)
            if kind == "rss":
                text = raw.decode("utf-8", "ignore")
                if "<rss" not in text and "<feed" not in text:
                    raise RuntimeError(f"不是 RSS（{len(raw)}B）")
                n = text.count("<item") or text.count("<entry")
            else:
                title, items = conv(kind, raw, url)
                if not items:
                    raise RuntimeError("解析到 0 条")
                text, n = rss(title, url, items), len(items)
            (OUT / f"{slug}.xml").write_text(text, encoding="utf-8")
            status[slug] = {"ok": True, "name": name, "items": n}
            print(f"[ok] {slug}: {n}")
        except Exception as e:  # noqa: BLE001
            status[slug] = {"ok": False, "name": name, "error": str(e)[:300]}
            print(f"[fail] {slug}: {e}")
        time.sleep(1)
    (ROOT / "status.json").write_text(
        json.dumps({k: dict(v, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                    for k, v in status.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"done {sum(1 for v in status.values() if v['ok'])}/{len(status)}")


if __name__ == "__main__":
    main()
