"""抓取 CFTC 持仓报告(COMEX 黄金,分类报告/Disaggregated)

官方历史文件:https://www.cftc.gov/files/dea/history/fut_disagg_txt_<年>.zip
每周五发布(数据截至周二),覆盖管理基金(投机)、生产商/贸易商、掉期商、未报告头寸。

输出 data/raw/cot.json:
  [{"date","oi","mm_long","mm_short","mm_net","prod_net","swap_net","nonrept_net"}]
1 手 = 100 盎司 = 3.11035 公斤,吨数换算在 engine 里做。
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone, timedelta

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/122.0 Safari/537.36"
CST = timezone(timedelta(hours=8))
GOLD_MARKET = "GOLD - COMMODITY EXCHANGE INC."


def fetch_year(year):
    url = f"https://www.cftc.gov/files/dea/history/fut_disagg_txt_{year}.zip"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        blob = r.read()
    zf = zipfile.ZipFile(io.BytesIO(blob))
    name = [n for n in zf.namelist() if n.lower().endswith(".txt")][0]
    with zf.open(name) as f:
        text = f.read().decode("utf-8", errors="ignore")
    return text


def num(row, *keys):
    """CFTC 各年文件的列名偶尔不一致(Swap_Positions / Swap__Positions),做一次容错。"""
    for k in keys:
        if k in row and row[k] not in (None, ""):
            try:
                return int(float(str(row[k]).replace(",", "").strip()))
            except ValueError:
                continue
    return 0


def parse(text):
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    for r in reader:
        if (r.get("Market_and_Exchange_Names") or "").strip().upper() != GOLD_MARKET:
            continue
        try:
            mm_l = num(r, "M_Money_Positions_Long_All")
            mm_s = num(r, "M_Money_Positions_Short_All")
            prod_l = num(r, "Prod_Merc_Positions_Long_All")
            prod_s = num(r, "Prod_Merc_Positions_Short_All")
            sw_l = num(r, "Swap_Positions_Long_All", "Swap__Positions_Long_All")
            sw_s = num(r, "Swap_Positions_Short_All", "Swap__Positions_Short_All")
            nr_l = num(r, "NonRept_Positions_Long_All", "NonRept_Pos_Long_All")
            nr_s = num(r, "NonRept_Positions_Short_All", "NonRept_Pos_Short_All")
            oi = num(r, "Open_Interest_All")
            date = r["Report_Date_as_YYYY-MM-DD"]
        except (KeyError, ValueError, TypeError):
            continue
        if not date or not mm_l and not mm_s:
            continue
        rows.append({
            "date": date, "oi": oi,
            "mm_long": mm_l, "mm_short": mm_s, "mm_net": mm_l - mm_s,
            "prod_net": prod_l - prod_s, "swap_net": sw_l - sw_s,
            "nonrept_net": nr_l - nr_s,
        })
    return rows


def main():
    os.makedirs(RAW, exist_ok=True)
    year = datetime.now(CST).year
    allrows, ok_years = {}, []
    for y in (year - 2, year - 1, year):
        try:
            rows = parse(fetch_year(y))
            for r in rows:
                allrows[r["date"]] = r
            ok_years.append(f"{y}:{len(rows)}")
        except Exception as exc:  # noqa: BLE001
            print(f"CFTC {y} 失败: {exc}", file=sys.stderr)

    rows = [allrows[d] for d in sorted(allrows)]
    if not rows:
        print("CFTC 解析为空,跳过", file=sys.stderr)
        return 1
    path = os.path.join(RAW, "cot.json")
    json.dump(rows, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    last = rows[-1]
    print(f"CFTC 金: {len(rows)} 周 ({', '.join(ok_years)}), 最新 {last['date']} "
          f"管理基金净多 {last['mm_net']:,} 手(约 {last['mm_net'] * 0.00311035:.0f} 吨), "
          f"总持仓 {last['oi']:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
