#!/usr/bin/env python3
"""把镜像 feeds 渲染成一张手机可看的单页站（docs/index.html）。

和雷达本体用同一套「真福利」判定规则（tools/rule-review.mjs v2 的 Python 版），
这样手机/平板不连云主机也能直接看到筛过的清单。

产物：
  docs/index.html   单文件，无外部依赖，可离线打开，也可直接开 GitHub Pages
  docs/data.json    同源数据，方便以后接别的前端
"""
import glob
import html
import json
import pathlib
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
FEEDS = ROOT / "feeds"
OUT = ROOT / "docs"

PLATFORM = re.compile(r"Epic|Steam|GOG|Indiegala|itch\\.io|Prime Gaming|Humble|Fanatical|Nintendo|Switch", re.I)
FREEBIE = re.compile(r"喜加一|限时免费|限免|100%\\s*off|免费领取|白嫖|0\\s*元|零元|免费送|免单|白给|兑换码|key\\b|礼包|免费样品|free sample", re.I)
FREE = re.compile(r"\\bfree\\b|freebie|for free|giveaway", re.I)
REJECT = re.compile(r"求购|转让|出售|拼车|代购|二手|求助|请问|怎么|为什么|有没有|有人吗|加微|私信|代拍|有偿|签到|积分|抽奖|开奖|报名|问卷|讲座|直播|教程|攻略|公告|更新日志|PSA|password|密码|邀请码|开户|信用卡|证券|招聘|求职|已结束|失效", re.I)
SWEEP = re.compile(r"sweepstakes?|enter to win|\\bwinners?\\b|\\bcontest\\b|抽奖|中奖|摇号", re.I)
DISCOUNT = re.compile(r"\\d+%\\s*off|\\bonly\\s*[$¥€£]|[$¥€£]\\d+(\\.\\d+)?\\s*off|仅[$¥]\\d|折扣|券后|立减|到手价|促销价|特价|秒杀|满减", re.I)
CONTENT = re.compile(r"gift ideas|roundup|buying guide|选购指南|盘点|合集|测评|榜单|top \\d+", re.I)

GROUPS = [
    ("game", "🎮 游戏喜加一 / 限免", ("steam", "itch", "cheapshark", "ggdeals", "isthereanydeal", "gamerpower", "giveawayoftheday")),
    ("sample", "🧴 免费样品 / 实物羊毛", ("freebieshark", "freestufftimes", "freeflys", "heyitsfree", "freebies", "efreebies")),
    ("pan", "📦 网盘 / 资源", ("tg-pan", "yunpan", "yiove", "sharealiyun")),
    ("read", "📚 免费书 / 软件", ("freeebooks", "apphookup", "producthunt", "appinn", "sspai")),
    ("community", "💬 社区情报", ("linuxdo", "nodeseek", "v2ex", "vpser", "nodeloc", "deepflood", "keylol", "tg-", "reddit")),
]


def group_of(slug):
    for gid, _, keys in GROUPS:
        if any(k in slug for k in keys):
            return gid
    return "community"


def parse_feed(path):
    txt = path.read_text(encoding="utf-8", errors="ignore")
    out = []
    for m in re.finditer(r"<item>(.*?)</item>", txt, re.S):
        b = m.group(1)
        t = re.search(r"<title>(.*?)</title>", b, re.S)
        l = re.search(r"<link>(.*?)</link>", b, re.S)
        d = re.search(r"<pubDate>(.*?)</pubDate>", b, re.S)
        s = re.search(r"<description><!\\[CDATA\\[(.*?)\\]\\]></description>", b, re.S)
        if not t or not l:
            continue
        title = html.unescape(re.sub(r"<!\\[CDATA\\[|\\]\\]>", "", t.group(1))).strip()
        link = html.unescape(l.group(1)).strip()
        when = None
        if d:
            try:
                when = parsedate_to_datetime(d.group(1).strip()).astimezone(timezone.utc)
            except Exception:
                when = None
        summary = html.unescape(s.group(1)).strip()[:300] if s else ""
        out.append({"title": title, "link": link, "date": when, "summary": summary, "slug": path.stem})
    return out


def judge(it):
    title = it["title"]
    text = title + " " + it["summary"]
    if REJECT.search(title):
        return False, 0, "求助/转卖/教程"
    if SWEEP.search(text):
        return False, 0, "抽奖"
    if DISCOUNT.search(title):
        return False, 0, "折扣"
    if CONTENT.search(title) and not re.search(r"free game|限免|喜加一|兑换码|免费领取|giveaway", text, re.I):
        return False, 0, "内容型文章"
    if PLATFORM.search(text):
        return True, 5, "游戏平台限免"
    if FREEBIE.search(text):
        return True, 4, "免费领取"
    if FREE.search(text):
        return True, 3, "免费"
    return False, 0, "无免费信号"


def norm_key(title):
    return re.sub(r"[\\s\\W_]+", "", title.lower())[:44]


def main():
    files = sorted(FEEDS.glob("*.xml"))
    raw = []
    for f in files:
        raw.extend(parse_feed(f))

    picks, dropped = [], 0
    seen = set()
    for it in raw:
        keep, q, why = judge(it)
        if not keep:
            dropped += 1
            continue
        k = norm_key(it["title"])
        if k in seen:
            continue
        seen.add(k)
        it["quality"] = q
        it["reason"] = why
        it["group"] = group_of(it["slug"])
        picks.append(it)

    picks.sort(key=lambda x: (x["date"] or datetime(1970, 1, 1, tzinfo=timezone.utc)), reverse=True)

    status = {}
    sp = ROOT / "status.json"
    if sp.exists():
        try:
            status = json.loads(sp.read_text())
        except Exception:
            status = {}
    ok = sum(1 for v in status.values() if v.get("ok"))
    total = len(status) or 1
    newest = picks[0]["date"].strftime("%Y-%m-%d %H:%MZ") if picks and picks[0]["date"] else "—"

    rows = []
    for it in picks[:400]:
        d = it["date"].strftime("%m-%d %H:%M") if it["date"] else "—"
        title = html.escape(it["title"][:120])
        link = html.escape(it["link"], quote=True)
        g = it["group"]
        rows.append(
            f'<a class="row" data-g="{g}" data-q="{it["quality"]}" data-s="{html.escape(it["title"].lower()[:200], quote=True)}" '
            f'href="{link}" target="_blank" rel="noreferrer">'
            f'<span class="q q{it["quality"]}">{it["quality"]}</span>'
            f'<span class="t">{title}</span>'
            f'<span class="m">{d} · {html.escape(it["slug"])}</span></a>'
        )

    chips = [("", "全部")] + [(g, label) for g, label, _ in GROUPS]

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>资源雷达 · 今日可领</title>
<style>
:root{{--bg:#0d1117;--card:#161b22;--line:#232b36;--fg:#e6edf3;--dim:#8b949e;--acc:#3fb950}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif}}
header{{position:sticky;top:0;background:rgba(13,17,23,.96);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:12px 14px;z-index:9}}
h1{{font-size:17px;margin:0 0 4px}}
.meta{{color:var(--dim);font-size:12px}}
.wrap{{padding:12px 14px 60px;max-width:760px;margin:0 auto}}
input{{width:100%;margin:10px 0 8px;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--fg);font-size:15px}}
.chips{{display:flex;gap:6px;overflow-x:auto;padding-bottom:8px}}
.chip{{white-space:nowrap;padding:5px 11px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--dim);font-size:13px;cursor:pointer}}
.chip.on{{background:var(--acc);border-color:var(--acc);color:#04170a;font-weight:600}}
.row{{display:grid;grid-template-columns:28px 1fr;gap:8px;padding:11px 12px;margin-bottom:8px;border:1px solid var(--line);border-radius:12px;background:var(--card);text-decoration:none;color:inherit}}
.row:active{{border-color:var(--acc)}}
.q{{grid-row:span 2;align-self:start;width:26px;height:26px;border-radius:8px;display:grid;place-items:center;font-size:12px;font-weight:700;color:#04170a}}
.q5{{background:#3fb950}}.q4{{background:#58a6ff}}.q3{{background:#8b949e}}
.t{{font-size:14px;line-height:1.45}}
.m{{color:var(--dim);font-size:11px}}
footer{{color:var(--dim);font-size:12px;padding:0 14px 40px;max-width:760px;margin:0 auto}}
a.plain{{color:var(--acc)}}
</style></head><body>
<header>
  <h1>资源雷达 · 今日可领</h1>
  <div class="meta">可领 {len(picks)} 条（已剔抽奖/折扣/求助）｜最新一条 {newest}｜抓取源 {ok}/{total} 正常</div>
</header>
<div class="wrap">
  <input id="s" placeholder="搜索标题…">
  <div class="chips" id="chips">{''.join(f'<span class="chip{"" if g else " on"}" data-g="{g}">{label}</span>' for g, label in chips)}</div>
  <div id="list">{''.join(rows)}</div>
  <div id="empty" style="display:none;color:var(--dim);padding:30px 0;text-align:center">没有匹配的条目</div>
</div>
<footer>
  <p>数据由 GitHub Actions 每 20 分钟抓取并筛选，源为 Reddit / Telegram / Steam / CheapShark / GOG 等公开页面。<br>
  本页只做摘要与跳转，版权归原站。完整版（分类、收藏、去重更强）在云主机的「资源雷达」。</p>
  <p>抓取明细：<a class="plain" href="https://github.com/supperJoshua/radar-feed-mirror/blob/main/status.json">status.json</a></p>
</footer>
<script>
let g="",q="";
const rows=[...document.querySelectorAll(".row")],empty=document.getElementById("empty");
function apply(){{
  let n=0;
  for(const r of rows){{
    const hit=(!g||r.dataset.g===g)&&(!q||r.dataset.s.includes(q));
    r.style.display=hit?"":"none"; if(hit)n++;
  }}
  empty.style.display=n?"none":"block";
}}
document.getElementById("s").addEventListener("input",e=>{{q=e.target.value.trim().toLowerCase();apply();}});
document.querySelectorAll(".chip").forEach(c=>c.addEventListener("click",()=>{{
  document.querySelectorAll(".chip").forEach(x=>x.classList.remove("on"));
  c.classList.add("on"); g=c.dataset.g; apply();
}}));
</script>
</body></html>"""

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(doc, encoding="utf-8")
    (OUT / "data.json").write_text(json.dumps(
        [{"title": i["title"], "link": i["link"], "quality": i["quality"],
          "group": i["group"], "slug": i["slug"],
          "date": i["date"].isoformat() if i["date"] else None} for i in picks[:400]],
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"site: 抓 {len(raw)} 条 → 保留 {len(picks)}（剔除 {dropped}），源 {ok}/{total}")


if __name__ == "__main__":
    main()
