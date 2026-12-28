#!/usr/bin/env python3
"""GitHub Actions 入口：跑 mirror.py 的源表，但换掉三件事。

1. 抓取用 netfetch.fetch（多通道：bot UA 直连 → 普通 UA 直连 → 公共代理，并跳过 linux.do）；
2. 每个源支持兜底地址：Reddit 主用 PullPush，失败改走 Arctic Shift（同为 archives，数据中心 IP 可访问）；
3. 本轮失败的源隔 45 秒再补一轮，避免单次 429/超时把源判死。

产物与 mirror.py 一致：feeds/<slug>.xml + status.json（失败源沿用上一版 feed，不会被清空）。
"""
import importlib.util
import json
import pathlib
import sys
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load(mod_name):
    spec = importlib.util.spec_from_file_location(mod_name, HERE / f"{mod_name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mirror = load("mirror")
mirror.fetch = load("netfetch").fetch

# kind -> conv 用的解析器（Arctic Shift 与 PullPush 返回同形，直接复用 pp 解析）
ALIAS = {"as": "pp"}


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
    mirror.OUT.mkdir(parents=True, exist_ok=True)
    status, failed = {}, []
    for row in mirror.F:
        slug, kind, name = row[0], row[1], row[2]
        urls = urls_for(row)
        try:
            text, n = one(kind, urls)
            (mirror.OUT / f"{slug}.xml").write_text(text, encoding="utf-8")
            status[slug] = {"ok": True, "name": name, "items": n}
            print(f"[ok] {slug}: {n}（{len(urls)} 通道）")
        except Exception as e:  # noqa: BLE001
            status[slug] = {"ok": False, "name": name, "error": str(e)[:300]}
            failed.append((slug, kind, name, urls))
            print(f"[fail] {slug}: {e}")
        time.sleep(1)

    if failed:
        print(f"retry pass: {len(failed)} 个源，等 45s")
        time.sleep(45)
        for slug, kind, name, urls in failed:
            try:
                text, n = one(kind, urls)
                (mirror.OUT / f"{slug}.xml").write_text(text, encoding="utf-8")
                status[slug] = {"ok": True, "name": name, "items": n, "retried": True}
                print(f"[ok-retry] {slug}: {n}")
            except Exception as e:  # noqa: BLE001
                print(f"[still-fail] {slug}: {e}")
            time.sleep(2)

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
    print(f"done {ok}/{len(status)}")


if __name__ == "__main__":
    main()
