"""抓取过去一天与金价相关的公开新闻标题 → data/raw/news.json

来源:新浪财经滚动新闻公开接口(无需 key)。
只保存标题 / 时间 / 链接,不抓正文;标题里没有的数字不会被模型使用。
抓取失败不影响主流程(返回 0,页面与叙事自动跳过新闻段)。
"""
from __future__ import annotations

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

CHANNELS = (2516, 2517)  # 新浪财经滚动
KEYWORDS = ("金价", "黄金", "美联储", "加息", "降息", "CPI", "非农", "国债",
            "收益率", "美元指数", "比特币", "关税", "避险", "央行", "通胀")
LIMIT = 8


def fetch(lid):
    url = (f"https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid={lid}"
           f"&num=40&page=1")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8", "ignore"))
    return (data.get("result") or {}).get("data") or []


def main():
    os.makedirs(RAW, exist_ok=True)
    seen, items = set(), []
    try:
        for lid in CHANNELS:
            for it in fetch(lid):
                title = re.sub(r"\s+", " ", str(it.get("title") or "")).strip()
                if not title or title in seen:
                    continue
                if not any(k in title for k in KEYWORDS):
                    continue
                seen.add(title)
                ts = it.get("ctime") or it.get("mtime")
                try:
                    when = datetime.fromtimestamp(int(ts), CST).strftime("%Y-%m-%d %H:%M")
                except Exception:  # noqa: BLE001
                    when = ""
                items.append({"time": when, "title": title[:80],
                              "url": str(it.get("url") or "")[:200]})
    except Exception as exc:  # noqa: BLE001
        print("新闻抓取失败(不影响主流程):", exc, file=sys.stderr)

    items.sort(key=lambda x: x["time"], reverse=True)
    items = items[:LIMIT]
    out = {"fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
           "source": "新浪财经滚动新闻(公开接口)", "items": items}
    path = os.path.join(RAW, "news.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"新闻 {len(items)} 条 → {path}")
    for x in items[:3]:
        print("  ·", x["time"], x["title"][:40])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
