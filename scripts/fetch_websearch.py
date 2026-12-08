"""用智谱的「Web Search API」代搜,把网页摘要取回来交给 DeepSeek 写分析。

为什么用独立接口而不是对话里的 web_search 工具:
  · 独立接口直接返回结构化结果(标题/摘要/媒体/日期/链接),不消耗大模型 token;
  · 按次计费(search_pro 约 0.03 元/次),一天 4 次量级可忽略;
  · 支持时间范围过滤,能拿到最近一周的新闻而不是陈年页面。

环境变量:
  ZHIPU_API_KEY           必填;缺失则整体跳过(返回 0),不影响现有流程
  ZHIPU_SEARCH_ENGINE     默认 search_pro(可选 search_std 更便宜)
  ZHIPU_SEARCH_QUERIES    可选,逗号分隔,覆盖默认 4 条查询
  ZHIPU_RECENCY           默认 oneWeek(可选 oneDay / oneMonth / oneYear)

输出 data/raw/websearch.json
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CST = timezone(timedelta(hours=8))
API = "https://open.bigmodel.cn/api/paas/v4/web_search"

DEFAULT_QUERIES = (
    "金价 美联储 12月 加息 黄金 走势 分析",
    "黄金 机构 观点 目标价 最新",
    "美元指数 美债收益率 黄金 影响",
    "央行 购金 黄金ETF 资金流",
)
MAX_ITEMS = 12


def load_env():
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip().lstrip("\ufeff")
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except Exception:  # noqa: BLE001
        pass


def search(key, engine, query, recency, timeout=60):
    body = {"search_engine": engine, "search_query": query, "count": 10,
            "search_recency_filter": recency, "content_size": "high"}
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def main():
    load_env()
    key = (os.environ.get("ZHIPU_API_KEY") or "").strip()
    if not key:
        print("ZHIPU_API_KEY 未配置,跳过联网检索(保留本地新闻)。", file=sys.stderr)
        return 0
    engine = (os.environ.get("ZHIPU_SEARCH_ENGINE") or "search_pro").strip()
    recency = (os.environ.get("ZHIPU_RECENCY") or "oneWeek").strip()
    qs = (os.environ.get("ZHIPU_SEARCH_QUERIES") or "").strip()
    queries = [q.strip() for q in qs.split(",") if q.strip()] or list(DEFAULT_QUERIES)

    os.makedirs(RAW, exist_ok=True)
    items, errors = [], []
    for q in queries[:4]:
        try:
            data = search(key, engine, q, recency)
            got = data.get("search_result") or []
            for x in got:
                items.append({
                    "query": q,
                    "title": str(x.get("title") or "")[:100],
                    "url": str(x.get("link") or "")[:200],
                    "summary": re.sub(r"\s+", " ", str(x.get("content") or ""))[:700],
                    "media": str(x.get("media") or "")[:40],
                    "date": str(x.get("publish_date") or "")[:10],
                })
            print(f"  · {q}: {len(got)} 条")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "ignore")[:200]
            except Exception:  # noqa: BLE001
                pass
            errors.append(f"{q}: HTTP {exc.code} {detail}")
            print(f"  · {q}: 失败 HTTP {exc.code} {detail[:80]}", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{q}: {exc}")
            print(f"  · {q}: 失败 {exc}", file=sys.stderr)

    seen, uniq = set(), []
    for x in items:
        k = (x["title"] or x["url"])[:40]
        if not k or k in seen:
            continue
        seen.add(k)
        uniq.append(x)
    uniq.sort(key=lambda x: x.get("date", ""), reverse=True)

    out = {"fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
           "engine": engine, "recency": recency, "queries": queries,
           "items": uniq[:MAX_ITEMS], "errors": errors}
    path = os.path.join(RAW, "websearch.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print(f"联网检索 {len(uniq[:MAX_ITEMS])} 条 → {path}")
    for x in uniq[:4]:
        print(f"  · {x['date']} {x['media'][:8]} {x['title'][:34]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
