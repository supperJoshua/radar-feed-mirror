#!/usr/bin/env python3
"""多级抓取：直连 → 搜索引擎 UA → 免费公共代理，返回原始字节（不破坏 RSS/JSON 结构）。

Cloudflare 对数据中心 IP 的拦截是按出口 IP 的，单一代理会单点失效，
所以这里串起多条通道。返回 (status, body)，与 mirror.py 的调用约定一致。
"""
import time
import urllib.request
from urllib.parse import quote

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Cloudflare “verified bots” 对搜索引擎 UA 常直接放行；对 linux.do 这类开了 bot 防护的站值得先试
BOT_UAS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
]

PROXIES = [
    ("allorigins", "https://api.allorigins.win/raw?url="),
    ("codetabs", "https://api.codetabs.com/v1/proxy?quest="),
    ("corsproxy", "https://corsproxy.io/?url="),
    ("jina", "https://r.jina.ai/"),
]

LAST_VIA = "unknown"


def _get(url, headers, timeout):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def fetch(url, tries=2):
    """返回 (status, body)。走的哪条通道记在模块变量 LAST_VIA 里。"""
    global LAST_VIA
    errors = []
    for ua in BOT_UAS:
        try:
            st, body = _get(url, {"User-Agent": ua, "Accept": "application/rss+xml,application/xml,*/*"}, 25)
            if len(body) > 400 and (b"<rss" in body or b"<feed" in body):
                LAST_VIA = "bot"
                return st, body
        except Exception as e:  # noqa: BLE001
            errors.append(f"bot {type(e).__name__}")
    headers = [
        {"User-Agent": UA, "Accept": "*/*"},
        {"User-Agent": "radar-feed-mirror/1.0 (+https://github.com/supperJoshua/radar-feed-mirror)", "Accept": "*/*"},
    ]
    for i in range(tries):
        try:
            st, body = _get(url, headers[i % len(headers)], 25)
            if len(body) > 400:
                LAST_VIA = "direct"
                return st, body
            errors.append(f"direct 短响应 {len(body)}B")
        except Exception as e:  # noqa: BLE001
            errors.append(f"direct {type(e).__name__}: {e}")
        time.sleep(2)
    for name, tpl in PROXIES:
        try:
            st, body = _get(tpl + quote(url, safe=""), {"User-Agent": UA, "Accept": "*/*"}, 30)
            head = body[:3000].decode("utf-8", "ignore")
            if len(body) > 400 and "Just a moment" not in head and "Attention Required" not in head:
                LAST_VIA = name
                return st, body
            errors.append(f"{name} 异常 {len(body)}B")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name} {type(e).__name__}")
        time.sleep(1)
    raise RuntimeError("；".join(errors[-4:]))
