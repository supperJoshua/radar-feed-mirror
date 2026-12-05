#!/usr/bin/env python3
"""多级抓取：直连 → 免费公共代理，返回原始字节（不破坏 RSS/JSON 结构）。

Cloudflare 对数据中心 IP 的拦截是按出口 IP 的，单一代理会单点失效，
所以这里串起 allorigins / codetabs / corsproxy / jina 四条路。
"""
import time
import urllib.request
from urllib.parse import quote

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

PROXIES = [
    ("allorigins", "https://api.allorigins.win/raw?url="),
    ("codetabs", "https://api.codetabs.com/v1/proxy?quest="),
    ("corsproxy", "https://corsproxy.io/?url="),
    ("jina", "https://r.jina.ai/"),
]


def _get(url, headers, timeout):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def fetch(url, tries=2):
    """返回 (status, body, via)。via 记录最终走了哪条通道，方便排查。"""
    headers = [
        {"User-Agent": UA, "Accept": "*/*"},
        {"User-Agent": "radar-feed-mirror/1.0 (+https://github.com/supperJoshua/radar-feed-mirror)", "Accept": "*/*"},
    ]
    last = "unknown"
    for i in range(tries):
        try:
            st, body = _get(url, headers[i % len(headers)], 25)
            if len(body) > 400:
                return st, body, "direct"
            last = f"直连内容过短（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"直连 {type(e).__name__}: {e}"
        time.sleep(2)
    for name, tpl in PROXIES:
        try:
            st, body = _get(tpl + quote(url, safe=""), {"User-Agent": UA, "Accept": "*/*"}, 30)
            head = body[:3000].decode("utf-8", "ignore")
            if len(body) > 400 and "Just a moment" not in head and "Attention Required" not in head:
                return st, body, name
            last = f"{name} 内容异常（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"{name} {type(e).__name__}: {e}"
        time.sleep(1)
    raise RuntimeError(last)
