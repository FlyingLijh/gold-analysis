"""抓取原始数据 → data/raw/*.json

数据源(全部免费、无需 key):
  · 新浪财经 外盘期货/现货实时报价  hq.sinajs.cn
  · 新浪财经 外盘期货日线(2006 至今)   stock2.finance.sina.com.cn
  · 新浪财经 沪金主力连续(AU0,元/克)    stock.finance.sina.com.cn
  · 圣路易斯联储 FRED CSV(实际利率/美债/通胀预期/VIX)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
SINA_REF = "https://finance.sina.com.cn"
CST = timezone(timedelta(hours=8))


def http_get(url, headers=None, timeout=30, retries=3, encoding=None):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
            return body.decode(encoding) if encoding else body
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def sina_jsonp(url):
    txt = http_get(url, headers={"User-Agent": UA, "Referer": SINA_REF}, encoding="utf-8")
    i, j = txt.find("["), txt.rfind("]")
    if i < 0 or j < 0:
        raise RuntimeError("jsonp parse failed: " + txt[:200])
    return json.loads(txt[i: j + 1])


def kline_global(symbol):
    """外盘期货/现货日线,如 XAU / XAG / GC。"""
    url = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/"
           f"GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={symbol}")
    rows = sina_jsonp(url)
    out = []
    for r in rows:
        try:
            out.append({
                "date": r["date"],
                "o": float(r["open"]), "h": float(r["high"]),
                "l": float(r["low"]), "c": float(r["close"]),
                "v": float(r.get("volume") or 0),
            })
        except (KeyError, ValueError, TypeError):
            continue
    out.sort(key=lambda x: x["date"])
    return out


def kline_inner(symbol="AU0"):
    """国内期货连续合约日线(元/克)。"""
    url = ("https://stock.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/"
           f"InnerFuturesNewService.getDailyKLine?symbol={symbol}")
    rows = sina_jsonp(url)
    out = []
    for r in rows:
        try:
            out.append({
                "date": r["d"], "o": float(r["o"]), "h": float(r["h"]),
                "l": float(r["l"]), "c": float(r["c"]), "v": float(r.get("v") or 0),
            })
        except (KeyError, ValueError, TypeError):
            continue
    out.sort(key=lambda x: x["date"])
    return out


def sina_quotes(codes):
    url = "https://hq.sinajs.cn/list=" + ",".join(codes)
    txt = http_get(url, headers={"User-Agent": UA, "Referer": SINA_REF}, encoding="gbk")
    out = {}
    for line in txt.splitlines():
        if "=" not in line:
            continue
        key = line.split("=", 1)[0].split("_str_")[-1].strip()
        body = line.split("=", 1)[1].split('"')
        out[key] = [x for x in (body[1] if len(body) > 1 else "").split(",")]
    return out


def fred(series_id):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    txt = http_get(url, encoding="utf-8")
    rows = []
    for line in txt.strip().splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 2 or not parts[1].strip():
            continue
        try:
            rows.append({"date": parts[0], "v": float(parts[1])})
        except ValueError:
            continue
    return rows


def main():
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, "snapshot.json")
    now = datetime.now(CST).strftime("%Y-%m-%dT%H:%M:%S%z")
    payload = {"fetched_at": now, "sources": {}, "degraded": []}

    # 先继承上一次的快照:某个源临时挂掉时不至于让整页没数据
    if os.path.exists(path):
        try:
            prev = json.load(open(path, encoding="utf-8"))
            payload["sources"] = prev.get("sources", {})
            for k in ("quotes", "k_xau", "k_xag", "k_gc", "k_au0", "fred"):
                if k in prev:
                    payload[k] = prev[k]
        except Exception as exc:  # noqa: BLE001
            print("读取旧快照失败(忽略):", exc, file=sys.stderr)


    # ---- 实时报价(含跨资产:股市 / 加密 / 美元 / 沪伦价差)
    codes = ["hf_XAU", "hf_GC", "hf_SI", "gds_AUTD", "fx_susdcny", "DINIW",
             "hf_BTC", "int_sp500", "int_nasdaq", "int_dji", "s_sh000001"]
    try:
        q = sina_quotes(codes)
        payload["quotes"] = q
        payload["sources"]["quotes"] = "sina hq"
        print("quotes ok:", {k: (v[0] if v else "") for k, v in q.items()})
    except Exception as exc:  # noqa: BLE001
        payload["quotes"] = {}
        payload["sources"]["quotes"] = f"FAILED: {exc}"
        payload["degraded"].append("quotes")
        print("quotes FAILED", exc, file=sys.stderr)

    # ---- 日线历史 ----
    for name, code in (("xau", "XAU"), ("xag", "XAG"), ("gc", "GC")):
        try:
            bars = kline_global(code)
            payload[f"k_{name}"] = bars
            payload["sources"][f"k_{name}"] = f"sina GlobalFutures {code} ({len(bars)} bars)"
            print(f"k_{name}: {len(bars)} bars, last {bars[-1]['date']} {bars[-1]['c']}")
        except Exception as exc:  # noqa: BLE001
            payload["degraded"].append(f"k_{name}")
            print(f"k_{name} FAILED: {exc}", file=sys.stderr)

    try:
        bars = kline_inner("AU0")
        payload["k_au0"] = bars
        payload["sources"]["k_au0"] = f"sina InnerFutures AU0 ({len(bars)} bars)"
        print(f"k_au0: {len(bars)} bars, last {bars[-1]['date']} {bars[-1]['c']}")
    except Exception as exc:  # noqa: BLE001
        payload["degraded"].append("k_au0")
        print(f"k_au0 FAILED: {exc}", file=sys.stderr)

    # ---- FRED 宏观 ----
    payload["fred"] = {}
    for sid in ("DFII10", "DGS10", "DGS2", "T10YIE", "VIXCLS", "DTWEXBGS", "T10Y2Y",
                "DFEDTARU", "DFEDTARL", "DFF"):
        try:
            rows = fred(sid)
            payload["fred"][sid] = rows
            last = rows[-1] if rows else {}
            print(f"fred {sid}: {len(rows)} pts, last {last}")
        except Exception as exc:  # noqa: BLE001
            payload["degraded"].append(f"fred_{sid}")
            print(f"fred {sid} FAILED: {exc}", file=sys.stderr)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print("saved", path, f"{os.path.getsize(path)/1024:.0f} KB")


if __name__ == "__main__":
    main()
