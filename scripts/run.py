#!/usr/bin/env python3
"""GitHub Actions 入口：跑 mirror.py 的源表，抓取与容错都在这里重写。

相比旧版（netfetch 多通道）改了三处，核心是**把单轮耗时压住**：

1. 自带受限抓取：每个域名 4 条通道（Googlebot UA 直连 → 普通 UA 直连 →
   allorigins → codetabs），单通道超时 9 秒，单个 URL 最坏 36 秒；linux.do 直接跳过。
   旧版单 URL 最坏要 160 秒以上，9 个失败源一轮就能拖掉半小时。
2. Reddit 六个源支持兜底：PullPush 失败改走 Arctic Shift（同为 archives 型接口，
   数据中心 IP 可访问）。
3. 失败的源隔 30 秒补一轮；单轮已超过 10 分钟就不再补，保证 22 分钟的循环节奏。

产物与 mirror.py 一致：feeds/<slug>.xml + status.json（失败源沿用上一版 feed，不清空）。
"""
import importlib.util
import json
import pathlib
import sys
import time
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
TIMEOUT = 9
SKIP_HOSTS = ("linux.do",)
ROUND_BUDGET = 600


def load(mod_name):
    spec = importlib.util.spec_from_file_location(mod_name, HERE / f"{mod_name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mirror = load("mirror")
ALIAS = {"as": "pp"}


def _get(url, ua):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def fetch(url, tries=1):
    """受限多通道抓取，返回 (status, body)，与 mirror.fetch 签名一致。"""
    for host in SKIP_HOSTS:
        if host in url:
            raise RuntimeError(f"{host} 在 runner 出口 IP 上被 Cloudflare 拦截，跳过（沿用上一版 feed）")
    last = "unknown"
    channels = [
        ("bot 直连", BOT, url),
        ("直连", UA, url),
        ("allorigins", UA, "https://api.allorigins.win/raw?url=" + quote(url, safe="")),
        ("codetabs", UA, "https://api.codetabs.com/v1/proxy?quest=" + quote(url, safe="")),
    ]
    for name, ua, target in channels:
        try:
            body = _get(target, ua)
            head = body[:3000].decode("utf-8", "ignore")
            if len(body) > 400 and "Just a moment" not in head and "Attention Required" not in head:
                return 200, body
            last = f"{name} 内容异常（{len(body)}B）"
        except Exception as e:  # noqa: BLE001
            last = f"{name} {type(e).__name__}: {e}"
    raise RuntimeError(last)


mirror.fetch = fetch


def urls_for(row):
    """主地址 + 兜底地址。row 兼容 4 元组与 5 元组。"""
    url, kind = row[3], row[1]
    out = [url]
    if kind == "pp" and "subreddit=" in url:
        sub = url.split("subreddit=")[1].split("&")[0]
        out.append(
            "https://arctic-shift.photon-reddit.com/api/posts/search"
            f"?subreddit={sub}&limit=50&sort=desc"
        )
    return out


def one(kind, urls):
    last = None
    for url in urls:
        try:
            _, raw = mirror.fetch(url)
            if kind == "rss":
                text = raw.decode("utf-8", "ignore")
                if "<rss" not in text and "<feed" not in text:
                    raise RuntimeError(f"不是 RSS（{len(raw)}B）")
                n = text.count("<item") or text.count("<entry")
            else:
                title, items = mirror.conv(ALIAS.get(kind, kind), raw, url)
                if not items:
                    raise RuntimeError("解析到 0 条")
                text, n = mirror.rss(title, urls[0], items), len(items)
            return text, n
        except Exception as e:  # noqa: BLE001
            last = e
    raise last or RuntimeError("unknown")


def main():
    t0 = time.monotonic()
    mirror.OUT.mkdir(parents=True, exist_ok=True)
    status, failed = {}, []
    for row in mirror.F:
        slug, kind, name = row[0], row[1], row[2]
        urls = urls_for(row)
        try:
            text, n = one(kind, urls)
            (mirror.OUT / f"{slug}.xml").write_text(text, encoding="utf-8")
            status[slug] = {"ok": True, "name": name, "items": n}
            print(f"[ok] {slug}: {n}（{len(urls)} 通道）", flush=True)
        except Exception as e:  # noqa: BLE001
            status[slug] = {"ok": False, "name": name, "error": str(e)[:300]}
            failed.append((slug, kind, name, urls))
            print(f"[fail] {slug}: {e}", flush=True)
        time.sleep(1)

    spent = time.monotonic() - t0
    if failed and spent < ROUND_BUDGET:
        print(f"retry pass: {len(failed)} 个源（已用 {int(spent)}s），等 30s", flush=True)
        time.sleep(30)
        for slug, kind, name, urls in failed:
            try:
                text, n = one(kind, urls)
                (mirror.OUT / f"{slug}.xml").write_text(text, encoding="utf-8")
                status[slug] = {"ok": True, "name": name, "items": n, "retried": True}
                print(f"[ok-retry] {slug}: {n}", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[still-fail] {slug}: {e}", flush=True)
            time.sleep(1)

    (mirror.ROOT / "status.json").write_text(
        json.dumps(
            {k: dict(v, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
             for k, v in status.items()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    ok = sum(1 for v in status.values() if v["ok"])
    print(f"done {ok}/{len(status)} in {int(time.monotonic() - t0)}s", flush=True)


if __name__ == "__main__":
    main()
