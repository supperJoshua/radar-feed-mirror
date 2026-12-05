#!/usr/bin/env python3
"""多级抓取：搜索引擎 UA 直连 → 普通 UA 直连 → 免费公共代理。

返回 (status, body) 两元组，与 mirror.py 的解包方式保持一致。
Cloudflare 对数据中心 IP 的拦截按出口 IP 判定，所以串起 allorigins / codetabs /
corsproxy / jina 几条路；全部失败才抛错，由 mirror.py 记成 fail。
"""
import time
import urllib.request
from urllib.parse import quote

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Cloudflare 会把 verified bot（Googlebot / bingbot）当可信爬虫放行
BOT_UAS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.1; +http://www.bing.com/bingbot.htm)",
]

PROXIES = [
    ("allorigins", "https://api.allorigins.win/raw?url="),
    ("codetabs", "https://api.codetabs.com/v1/proxy?quest="),
    ("corsproxy", "https://corsproxy.io/?url="),
    ("jina", "https://r.jina.ai/"),
]

# runner 出口 IP 被 Cloudflare 全挡且无法翻越的域名：直接快速失败，
# 别让 4 个源 × 6 条通道 × 超时把单轮拖到 20 分钟，把循环节奏拖垮。
SKIP_HOSTS = ("linux.do",)


def _get(url, headers, timeout):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def fetch(url, tries=2):
    for host in SKIP_HOSTS:
        if host in url:
            raise RuntimeError(f"{host} 在 runner 出口 IP 上被 Cloudflare 拦截，跳过（沿用上一版 feed）")

    last = "unknown"
    for ua in BOT_UAS:
        try:
            st, body = _get(url, {"User-Agent": ua, "Accept": "*/*"}, 25)
            if len(body) > 400:
                return st, body
            last = f"bot UA 直连内容过短（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"bot UA 直连 {type(e).__name__}: {e}"

    for i in range(tries):
        ua = UA if i == 0 else "radar-feed-mirror/1.0 (+https://github.com/supperJoshua/radar-feed-mirror)"
        try:
            st, body = _get(url, {"User-Agent": ua, "Accept": "*/*"}, 25)
            if len(body) > 400:
                return st, body
            last = f"直连内容过短（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"直连 {type(e).__name__}: {e}"
        time.sleep(2)

    for name, tpl in PROXIES:
        try:
            st, body = _get(tpl + quote(url, safe=""), {"User-Agent": UA, "Accept": "*/*"}, 30)
            head = body[:3000].decode("utf-8", "ignore")
            if len(body) > 400 and "Just a moment" not in head and "Attention Required" not in head:
                return st, body
            last = f"{name} 内容异常（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"{name} {type(e).__name__}: {e}"
        time.sleep(1)
    raise RuntimeError(last)
