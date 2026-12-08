"""抓取过去一天的黄金相关新闻 → data/raw/news.json

两个来源,都不需要 key:
  1) 新浪财经滚动列表(有 24 小时覆盖) → 命中关键词的条目再抓正文(artibody),得到几百字原文
  2) 新浪财经 7×24 快讯(短讯全文) → 补充"刚刚发生"的信息与市场即时读数

只保留与金价/政策/利率/美元/加密相关的条目;抓不到就返回 0,不影响构建。
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CST = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")

CHANNELS = (2516, 2517)
KEYWORDS = ("金价", "黄金", "美联储", "加息", "降息", "CPI", "PCE", "非农", "国债",
            "收益率", "美元指数", "比特币", "关税", "避险", "央行", "通胀", "白银")

MAX_ARTICLES = 6      # 抓正文的篇数
EXCERPT = 900         # 每篇正文保留字数
MAX_LIVE = 6          # 快讯条数
LIVE_CHARS = 160      # 每条快讯保留字数

BOILER = re.compile(r"^(炒股就看金麒麟分析师研报[^。]*。|来源[:：][^。]*。|【导读】[^。]*。)?")


def http(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Referer": "https://finance.sina.com.cn/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def strip_tags(s):
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def roll(lid):
    url = (f"https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid={lid}"
           f"&num=50&page=1")
    data = json.loads(http(url))
    return (data.get("result") or {}).get("data") or []


def article_text(url):
    try:
        page = http(url, timeout=15)
    except Exception:  # noqa: BLE001
        return ""
    m = re.search(r'<div[^>]+id="artibody"[^>]*>(.*?)</div>\s*<!--', page, re.S)
    if not m:
        m = re.search(r'<div[^>]+id="artibody"[^>]*>(.*?)</div>', page, re.S)
    if not m:
        return ""
    body = strip_tags(m.group(1))
    body = BOILER.sub("", body)
    return body[:EXCERPT]


def live_feed(pages=2):
    out = []
    for p in range(1, pages + 1):
        url = ("https://zhibo.sina.com.cn/api/zhibo/feed?"
               f"page={p}&page_size=30&zhibo_id=152&tag_id=0&dire=f&dpc=1")
        try:
            data = json.loads(http(url))
        except Exception:  # noqa: BLE001
            continue
        lst = ((((data.get("result") or {}).get("data") or {})
                .get("feed") or {}).get("list") or [])
        for x in lst:
            txt = strip_tags(x.get("rich_text") or x.get("text") or "")
            if not txt:
                continue
            m = re.match(r"^【([^】]{4,60})】", txt)
            title = m.group(1) if m else txt[:40]
            body = txt[m.end():].strip() if m else txt
            out.append({"time": (x.get("create_time") or "")[:16],
                        "title": title, "text": body[:LIVE_CHARS], "url": ""})
    return out


def main():
    os.makedirs(RAW, exist_ok=True)
    picked = []
    try:
        for lid in CHANNELS:
            for it in roll(lid):
                title = re.sub(r"\s+", " ", str(it.get("title") or "")).strip()
                if not title or not any(k in title for k in KEYWORDS):
                    continue
                ts = it.get("ctime") or it.get("mtime")
                try:
                    when = datetime.fromtimestamp(int(ts), CST).strftime("%Y-%m-%d %H:%M")
                except Exception:  # noqa: BLE001
                    when = ""
                u = str(it.get("url") or "")
                if any(p["title"] == title for p in picked):
                    continue
                picked.append({"time": when, "title": title[:80], "url": u, "text": ""})
    except Exception as exc:  # noqa: BLE001
        print("滚动列表抓取失败:", exc, file=sys.stderr)

    picked.sort(key=lambda x: x["time"], reverse=True)
    for it in picked[:MAX_ARTICLES]:
        if "sina.com.cn" in it["url"]:
            it["text"] = article_text(it["url"])

    lives = [x for x in live_feed() if any(k in (x["title"] + x["text"]) for k in KEYWORDS)]
    lives = lives[:MAX_LIVE]

    seen, items = set(), []
    for x in lives + picked:
        key = (x["title"] or "")[:24]
        if not key or key in seen:
            continue
        seen.add(key)
        items.append({"time": x.get("time", ""), "title": x.get("title", ""),
                      "text": x.get("text", ""), "url": x.get("url", "")})

    out = {"fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
           "source": "新浪财经(滚动正文 + 7×24 快讯)", "items": items}
    path = os.path.join(RAW, "news.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    with_text = sum(1 for x in items if x["text"])
    print(f"新闻 {len(items)} 条(有正文 {with_text} 条)→ {path}")
    for x in items[:4]:
        print("  ·", x["time"], x["title"][:36], f"[正文 {len(x['text'])} 字]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
