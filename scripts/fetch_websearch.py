"""用智谱的 web_search 工具"代搜",把网页内容取回来交给 DeepSeek 写分析。

为什么这样做:
  · DeepSeek 官方 API 没有搜索能力,直接问会编;
  · OpenRouter 的 :online 要充值;
  · 智谱 GLM-4-Flash 免费,且自带 web_search 工具,可以只让它"搜 + 返回结果",
    不负责写作,省下最贵的部分。

环境变量:
  ZHIPU_API_KEY   必填;缺失则整体跳过(返回 0),不影响现有流程
  ZHIPU_MODEL     默认 glm-4-flash(免费)
  ZHIPU_SEARCH_QUERIES  可选,逗号分隔,默认内置 4 条查询

输出 data/raw/websearch.json:
  {"fetched_at": "...", "model": "...", "queries": [...],
   "items": [{"query","title","url","summary","media","date"}]}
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
API = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEFAULT_MODEL = "glm-4-flash"
DEFAULT_QUERIES = (
    "金价 美联储 加息 最新",
    "黄金 机构 观点 目标价",
    "美元指数 美债收益率 黄金",
    "央行 购金 黄金 ETF 资金流",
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


def ask(key, model, query, timeout=90):
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": (f"搜索最近的新闻:{query}。"
                        "只返回检索结果,不要写分析、不要总结成一段话。"
                        "如果有日期与媒体名,一并保留。"),
        }],
        "tools": [{"type": "web_search",
                   "web_search": {"enable": True, "search_result": True}}],
        "temperature": 0.1,
        "max_tokens": 2048,
    }
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def extract(payload):
    """兼容几种返回形态:message.web_search / tool_calls / content 里的链接。"""
    items = []
    try:
        msg = (payload.get("choices") or [{}])[0].get("message") or {}
    except Exception:  # noqa: BLE001
        return items

    ws = msg.get("web_search") or []
    if isinstance(ws, dict):
        ws = ws.get("search_result") or ws.get("results") or []
    for x in ws if isinstance(ws, list) else []:
        if not isinstance(x, dict):
            continue
        items.append({
            "title": str(x.get("title") or "")[:100],
            "url": str(x.get("link") or x.get("url") or "")[:200],
            "summary": re.sub(r"\s+", " ", str(x.get("content") or x.get("summary") or ""))[:600],
            "media": str(x.get("media") or x.get("source") or "")[:40],
            "date": str(x.get("publish_date") or x.get("date") or "")[:20],
        })

    if not items:
        for call in (msg.get("tool_calls") or []):
            args = ((call.get("function") or {}).get("arguments") or "")
            try:
                obj = json.loads(args)
            except Exception:  # noqa: BLE001
                continue
            for x in (obj.get("search_result") or obj.get("results") or []):
                if isinstance(x, dict):
                    items.append({
                        "title": str(x.get("title") or "")[:100],
                        "url": str(x.get("link") or x.get("url") or "")[:200],
                        "summary": re.sub(r"\s+", " ", str(x.get("content") or ""))[:600],
                        "media": str(x.get("media") or "")[:40],
                        "date": str(x.get("publish_date") or "")[:20],
                    })
    return items


def main():
    load_env()
    key = (os.environ.get("ZHIPU_API_KEY") or "").strip()
    if not key:
        print("ZHIPU_API_KEY 未配置,跳过联网检索(保留本地新闻)。", file=sys.stderr)
        return 0
    model = (os.environ.get("ZHIPU_MODEL") or DEFAULT_MODEL).strip()
    qs = (os.environ.get("ZHIPU_SEARCH_QUERIES") or "").strip()
    queries = [q.strip() for q in qs.split(",") if q.strip()] or list(DEFAULT_QUERIES)

    os.makedirs(RAW, exist_ok=True)
    items, errors = [], []
    for q in queries[:5]:
        try:
            payload = ask(key, model, q)
            got = extract(payload)
            for x in got:
                x["query"] = q
            items.extend(got)
            print(f"  · {q}: {len(got)} 条")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "ignore")[:200]
            except Exception:  # noqa: BLE001
                pass
            errors.append(f"{q}: HTTP {exc.code} {detail}")
            print(f"  · {q}: 失败 HTTP {exc.code}", file=sys.stderr)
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

    out = {"fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
           "model": model, "queries": queries, "items": uniq[:MAX_ITEMS],
           "errors": errors}
    path = os.path.join(RAW, "websearch.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"联网检索 {len(uniq[:MAX_ITEMS])} 条 → {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
