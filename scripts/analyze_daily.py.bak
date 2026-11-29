"""由原始数据生成当日研判 JSON → site/data/latest.json + site/data/daily/<date>.json

流程:解析报价 → 计算指标(因果)→ 生成阻力/支撑带 → 五维打分 → 结论卡
     → 前瞻内容合并 → 近 40 日引擎回算复盘 → 输出。
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_indicators as ti  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "snapshot.json")
OUTDIR = os.path.join(ROOT, "site", "data")
CONTENT = os.path.join(ROOT, "content")
CST = timezone(timedelta(hours=8))

DIM_WEIGHTS = {"trend": 0.30, "momentum": 0.20, "position": 0.15,
               "macro": 0.25, "sentiment": 0.10}
DIM_NAMES = {"trend": "趋势", "momentum": "动量", "position": "位置",
             "macro": "宏观", "sentiment": "情绪资金"}


# ----------------------------------------------------------------- 工具
def fnum(s, default=None):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def parse_quotes(q):
    out = {}
    xau = q.get("hf_XAU") or []
    if len(xau) > 7:
        out["xau"] = {"last": fnum(xau[0]), "high": fnum(xau[4]), "low": fnum(xau[5]),
                      "prev": fnum(xau[7]), "time": xau[6], "date": xau[12],
                      "name": xau[13] if len(xau) > 13 else "伦敦金"}
    gc = q.get("hf_GC") or []
    if len(gc) > 7:
        out["gc"] = {"last": fnum(gc[0]), "high": fnum(gc[4]), "low": fnum(gc[5]),
                     "prev": fnum(gc[7]), "time": gc[6], "date": gc[12], "name": "纽约黄金"}
    si = q.get("hf_SI") or []
    if len(si) > 5:
        out["xag"] = {"last": fnum(si[0]), "high": fnum(si[4]), "low": fnum(si[5]),
                      "prev": fnum(si[7]) if len(si) > 7 else None}
    autd = q.get("gds_AUTD") or []
    if len(autd) > 8:
        out["autd"] = {"last": fnum(autd[0]), "high": fnum(autd[4]), "low": fnum(autd[5]),
                       "prev": fnum(autd[7]), "open": fnum(autd[8]), "time": autd[6],
                       "date": autd[12]}
    fx = q.get("fx_susdcny") or []
    if len(fx) > 1:
        out["usdcny"] = fnum(fx[1])
    dxy = q.get("DINIW") or []
    if len(dxy) > 7:
        out["dxy"] = {"last": fnum(dxy[1]), "prev": fnum(dxy[5]), "high": fnum(dxy[6]),
                      "low": fnum(dxy[7]), "date": dxy[10] if len(dxy) > 10 else None}
    return out


def weekly(daily):
    """日线 → 周线(ISO 周),date 取该周最后一个交易日。"""
    out = []
    for b in daily:
        y, m, d = (int(x) for x in b["date"].split("-"))
        iso = datetime(y, m, d).isocalendar()
        key = (iso[0], iso[1])
        if out and out[-1]["key"] == key:
            w = out[-1]
            w["h"] = max(w["h"], b["h"])
            w["l"] = min(w["l"], b["l"])
            w["c"] = b["c"]
            w["date"] = b["date"]
            w["v"] += b["v"]
        else:
            out.append({"key": key, "date": b["date"], "o": b["o"], "h": b["h"],
                        "l": b["l"], "c": b["c"], "v": b["v"]})
    return out


def asof(series, date):
    """取 date 当日或之前最近一个值(series: [(date, value)])。"""
    val = None
    for d, v in series:
        if d <= date:
            val = v
        else:
            break
    return val


def asof_idx(series, date):
    idx = -1
    for i, (d, _) in enumerate(series):
        if d <= date:
            idx = i
        else:
            break
    return idx


# ----------------------------------------------------------------- 指标准备
class Series:
    def __init__(self, bars):
        self.bars = bars
        self.dates = [b["date"] for b in bars]
        self.o = [b["o"] for b in bars]
        self.h = [b["h"] for b in bars]
        self.l = [b["l"] for b in bars]
        self.c = [b["c"] for b in bars]
        self.c = [x for x in self.c]
        self.v = [b["v"] for b in bars]
        self.ma5 = ti.sma(self.c, 5)
        self.ma10 = ti.sma(self.c, 10)
        self.ma20 = ti.sma(self.c, 20)
        self.ma60 = ti.sma(self.c, 60)
        self.ma120 = ti.sma(self.c, 120)
        self.ma250 = ti.sma(self.c, 250)
        self.boll_mid, self.boll_up, self.boll_low = ti.boll(self.c, 20, 2.0)
        self.rsi = ti.rsi(self.c, 14)
        self.macd, self.macd_sig, self.macd_hist = ti.macd(self.c)
        self.atr = ti.atr(self.h, self.l, self.c, 14)

    def win(self, arr, i, n):
        seg = arr[max(0, i - n + 1): i + 1]
        seg = [x for x in seg if x is not None]
        return seg


# ----------------------------------------------------------------- 阻力支撑
SRC_CN = {
    "swing": "摆动高低点", "fib": "斐波那契", "int": "整数关口",
    "ma20": "MA20", "ma60": "MA60", "ma120": "MA120", "ma250": "MA250",
    "boll": "布林带", "pivot": "枢轴点", "hi": "区间高点", "lo": "区间低点",
}


def build_levels(s, i):
    c = s.c[i]
    atr = s.atr[i] or (c * 0.02)
    n = len(s.c)
    cands = []

    # 1) 分形摆动点(近 300 根)
    pts = ti.swing_points(s.h, s.l, k=3, lookback=300)
    for p in pts:
        if 0 <= p["i"] < n:
            cands.append({"p": p["p"], "src": "swing", "i": p["i"], "v": 1.0,
                          "kind": p["kind"]})

    # 2) 斐波那契(近 200 根区间)
    seg = range(max(0, i - 199), i + 1)
    hi = max(s.h[j] for j in seg)
    lo = min(s.l[j] for j in seg)
    for r in (0.236, 0.382, 0.5, 0.618, 0.786):
        cands.append({"p": hi - (hi - lo) * r, "src": "fib", "i": i, "v": 1.0,
                      "note": f"{r:.3f}"})

    # 3) 整数关口(±12%)
    for k in range(-8, 9):
        p = (math.floor(c / 50) + k) * 50
        if p > 0 and abs(p - c) / c <= 0.12:
            cands.append({"p": p, "src": "int", "i": i, "v": 1.2 if p % 100 == 0 else 0.8})

    # 4) 均线
    for name, arr in (("ma20", s.ma20), ("ma60", s.ma60),
                      ("ma120", s.ma120), ("ma250", s.ma250)):
        if arr[i]:
            cands.append({"p": arr[i], "src": name, "i": i, "v": 1.0})

    # 5) 布林带
    for name, arr in (("boll", s.boll_up), ("boll", s.boll_low)):
        if arr[i]:
            cands.append({"p": arr[i], "src": name, "i": i, "v": 0.8})

    # 6) 枢轴点(以最后一根 K 线计算)
    H, L, C = s.h[i], s.l[i], s.c[i]
    P = (H + L + C) / 3
    for name, p in (("pivot", P), ("pivot", 2 * P - L), ("pivot", P + (H - L)),
                    ("pivot", 2 * P - H), ("pivot", P - (H - L))):
        cands.append({"p": p, "src": name, "i": i, "v": 0.7})

    # 7) 近期高低点(最后一根、5 日、20/60/120 日)——最贴近实战的短周期阻力
    for span in (1, 5, 20, 60, 120):
        w = range(max(0, i - span + 1), i + 1)
        tag = "前一日" if span == 1 else f"{span}日"
        cands.append({"p": max(s.h[j] for j in w), "src": "hi", "i": i,
                      "v": 0.95 if span <= 5 else 0.9, "note": tag})
        cands.append({"p": min(s.l[j] for j in w), "src": "lo", "i": i,
                      "v": 0.95 if span <= 5 else 0.9, "note": tag})

    cands = [x for x in cands if c * 0.72 <= x["p"] <= c * 1.36]
    clusters = ti.cluster(cands, max(atr * 0.55, c * 0.0025))
    rows = []
    for g in clusters:
        price = g["price"]
        touches = min(g["touches"], 6)
        recency = math.exp(-max(0, i - g["last_i"]) / 60.0)
        n_src = len(g["sources"])
        score = (touches / 6.0) * 40 + min(n_src, 4) / 4.0 * 25 + recency * 15
        if abs(price % 100) < max(atr * 0.25, price * 0.001):
            score += 12
        elif abs(price % 50) < max(atr * 0.25, price * 0.001):
            score += 6
        score = min(score, 100)
        stars = 5 if score >= 75 else 4 if score >= 60 else 3 if score >= 48 else 2 if score >= 35 else 1
        # 依据写成"来源 + 具体价位",避免出现"整数关口 3615"这类自相矛盾的描述
        members = sorted(g.get("members", []), key=lambda x: -x.get("v", 0))
        seen_src, basis = set(), []
        for m in members:
            src = m.get("src")
            if src in seen_src:
                continue
            seen_src.add(src)
            note = m.get("note")
            label = SRC_CN.get(src, src)
            if src == "fib" and note:
                label = f"斐波那契 {note}"
            elif src == "int":
                label = f"{m['p']:,.0f} 整数关口"
            elif src in ("hi", "lo"):
                label = f"{note}{'高点' if src == 'hi' else '低点'} {m['p']:,.0f}"
            else:
                label = f"{label} {m['p']:,.0f}"
            basis.append(label)
            if len(basis) >= 4:
                break
        rows.append({"price": round(price, 2), "strength": round(score), "stars": stars,
                     "touches": g["touches"], "basis": basis,
                     "dist_pct": round((price / c - 1) * 100, 2),
                     "side": "res" if price > c * 1.001 else "sup" if price < c * 0.999 else "now"})

    res = sorted([r for r in rows if r["side"] == "res"], key=lambda r: r["price"])[:3]
    sup = sorted([r for r in rows if r["side"] == "sup"], key=lambda r: -r["price"])[:3]
    for idx, r in enumerate(res):
        r["label"] = f"R{idx + 1}"
    for idx, r in enumerate(sup):
        r["label"] = f"S{idx + 1}"

    # 突破/失守后的下一个目标
    above = sorted([r["price"] for r in rows if r["price"] > c])
    below = sorted([r["price"] for r in rows if r["price"] < c], reverse=True)
    for r in res:
        nxt = [p for p in above if p > r["price"] + atr * 0.3]
        r["meaning"] = f"站上则打开至 {nxt[0]:,.0f}" if nxt else "站上则创区间新高"
    for r in sup:
        nxt = [p for p in below if p < r["price"] - atr * 0.3]
        r["meaning"] = f"失守则下看 {nxt[0]:,.0f}" if nxt else "失守则打开下行空间"

    return {"resistance": res, "support": sup,
            "pivot": {"P": round(P, 2), "R1": round(2 * P - L, 2), "S1": round(2 * P - H, 2)}}


# ----------------------------------------------------------------- 形态
def detect_patterns(s, i):
    out = []
    c = s.c[i]
    # 通道
    seg = range(max(0, i - 59), i + 1)
    hh = [s.h[j] for j in seg]
    ll = [s.l[j] for j in seg]
    sh, _ = ti.linreg(hh)
    sl, _ = ti.linreg(ll)
    if sh < -0.05 and sl < -0.05:
        out.append({"name": "下降通道", "dir": -1,
                    "desc": f"近 60 日高点与低点同步下移(高点上倾斜率 {sh:+.2f}/日),反弹受通道上轨压制。"})
    elif sh > 0.05 and sl > 0.05:
        out.append({"name": "上升通道", "dir": 1,
                    "desc": f"近 60 日高点与低点同步上移(低点上倾斜率 {sl:+.2f}/日)。"})

    # 连续阴阳
    streak = 0
    for j in range(i, max(i - 8, 0), -1):
        if s.c[j] > s.o[j]:
            if streak >= 0:
                streak += 1
            else:
                break
        else:
            if streak <= 0:
                streak -= 1
            else:
                break
    if abs(streak) >= 3:
        out.append({"name": f"连{'阳' if streak > 0 else '阴'} {abs(streak)} 根", "dir": 1 if streak > 0 else -1,
                    "desc": "短期动能延续,但连续同向后波动放大,注意回踩。"})

    # 跳空
    if i > 0 and s.l[i] > s.h[i - 1] * 1.001:
        out.append({"name": "向上跳空", "dir": 1,
                    "desc": f"今日最低 {s.l[i]:,.0f} 高于昨日最高 {s.h[i - 1]:,.0f},缺口未回补前偏强。"})
    if i > 0 and s.h[i] < s.l[i - 1] * 0.999:
        out.append({"name": "向下跳空", "dir": -1, "desc": "缺口上方形成压力。"})

    # 双顶/双底
    pts = ti.swing_points(s.h, s.l, k=3, lookback=160)
    highs = [p for p in pts if p["kind"] == "H"]
    lows = [p for p in pts if p["kind"] == "L"]
    for a, b in zip(highs, highs[1:]):
        if 20 <= b["i"] - a["i"] <= 100 and abs(b["p"] - a["p"]) / a["p"] < 0.015:
            mid = min(s.l[a["i"]: b["i"] + 1])
            if (a["p"] - mid) / a["p"] > 0.03 and c < a["p"]:
                out.append({"name": "双顶", "dir": -1,
                            "desc": f"{s.dates[a['i']]} 与 {s.dates[b['i']]} 两次冲击 {a['p']:,.0f} 未破,颈线 {mid:,.0f}。"})
                break
    for a, b in zip(lows, lows[1:]):
        if 20 <= b["i"] - a["i"] <= 100 and abs(b["p"] - a["p"]) / a["p"] < 0.015:
            mid = max(s.h[a["i"]: b["i"] + 1])
            if (mid - a["p"]) / a["p"] > 0.03 and c > a["p"]:
                out.append({"name": "双底", "dir": 1,
                            "desc": f"{s.dates[a['i']]} 与 {s.dates[b['i']]} 两次探底 {a['p']:,.0f} 未破,颈线 {mid:,.0f}。"})
                break

    # RSI 背离
    win = range(max(0, i - 40), i + 1)
    j_hi = max(win, key=lambda j: s.h[j])
    if j_hi < i - 5 and s.h[i] >= s.h[j_hi] * 0.999 and s.rsi[i] and s.rsi[j_hi]:
        if s.rsi[i] < s.rsi[j_hi] - 3:
            out.append({"name": "顶背离", "dir": -1,
                        "desc": f"价格创 40 日新高但 RSI 低于 {s.dates[j_hi]} 时读数,上行动能衰减。"})
    j_lo = min(win, key=lambda j: s.l[j])
    if j_lo < i - 5 and s.l[i] <= s.l[j_lo] * 1.001 and s.rsi[i] and s.rsi[j_lo]:
        if s.rsi[i] > s.rsi[j_lo] + 3:
            out.append({"name": "底背离", "dir": 1,
                        "desc": f"价格创 40 日新低但 RSI 高于 {s.dates[j_lo]} 时读数,下行动能衰减。"})

    # 均线状态
    if s.ma20[i] and s.ma60[i]:
        for k in range(1, 6):
            j = i - k
            if j >= 1 and s.ma20[j] and s.ma60[j]:
                if s.ma20[j - 1] <= s.ma60[j - 1] and s.ma20[j] > s.ma60[j]:
                    out.append({"name": "MA20 上穿 MA60", "dir": 1,
                                "desc": f"{s.dates[j]} 金叉,中期结构转强的早期信号。"})
                    break
                if s.ma20[j - 1] >= s.ma60[j - 1] and s.ma20[j] < s.ma60[j]:
                    out.append({"name": "MA20 下穿 MA60", "dir": -1,
                                "desc": f"{s.dates[j]} 死叉,中期结构走弱。"})
                    break

    # 布林带宽(波动率)
    if s.boll_up[i] and s.boll_low[i] and s.boll_mid[i]:
        bw = (s.boll_up[i] - s.boll_low[i]) / s.boll_mid[i] * 100
        hist = []
        for j in range(max(0, i - 120), i + 1):
            if s.boll_up[j] and s.boll_low[j] and s.boll_mid[j]:
                hist.append((s.boll_up[j] - s.boll_low[j]) / s.boll_mid[j] * 100)
        if hist:
            rank = sum(1 for x in hist if x < bw) / len(hist) * 100
            state = "极窄(酝酿突破)" if rank < 20 else "极宽(波动率高企)" if rank > 80 else "中性"
            out.append({"name": "布林带宽", "dir": 0,
                        "desc": f"带宽 {bw:.1f}%,处于近 120 日 {rank:.0f}% 分位,{state}。"})
    return out


# ----------------------------------------------------------------- 五维打分
def signal_frame(s, i, ctx):
    """返回 (dims, total, details)。所有输入均为 i 及之前的数据。"""
    c = s.c[i]
    det = []
    dims = {}

    def add(dim, key, name, val, weight, ev):
        det.append({"dim": dim, "key": key, "name": name,
                    "value": round(max(-1.0, min(1.0, val)), 2),
                    "weight": weight, "evidence": ev})

    # ---------------- 趋势 30%
    ma20, ma60, ma120, ma250 = s.ma20[i], s.ma60[i], s.ma120[i], s.ma250[i]
    if ma20 and ma60 and ma120:
        sc = (1 if c > ma20 else -1) + (1 if ma20 > ma60 else -1) + (1 if ma60 > ma120 else -1)
        add("trend", "align", "均线排列", sc / 3.0, 0.35,
            f"收盘 {c:,.0f} {'高于' if c > ma20 else '低于'} MA20({ma20:,.0f});"
            f"MA20 {'高于' if ma20 > ma60 else '低于'} MA60({ma60:,.0f});"
            f"MA60 {'高于' if ma60 > ma120 else '低于'} MA120({ma120:,.0f})。")
    if ma20 and i >= 5 and s.ma20[i - 5]:
        sl = (ma20 - s.ma20[i - 5]) / s.ma20[i - 5] * 100
        add("trend", "slope", "MA20 斜率", max(-1, min(1, sl / 1.5)), 0.20,
            f"MA20 近 5 日 {sl:+.2f}%,{'走平/向下' if sl < 0.2 else '向上'}。")
    if ma250:
        dev = (c / ma250 - 1) * 100
        add("trend", "long", "年线偏离", max(-1, min(1, dev / 12)), 0.15,
            f"价格相对 MA250({ma250:,.0f}) {dev:+.1f}%,长期{'多头' if dev > 0 else '空头'}结构。")
    wk = ctx.get("weekly_trend")
    if wk is not None:
        add("trend", "week", "周线方向", wk, 0.30, ctx.get("weekly_note", "周线方向。"))

    # ---------------- 动量 20%
    rsi = s.rsi[i]
    if rsi is not None:
        add("momentum", "rsi", "RSI(14)", (rsi - 50) / 20.0, 0.40,
            f"RSI {rsi:.1f},{'偏强' if rsi > 55 else '偏弱' if rsi < 45 else '中性'}区间"
            f"{';超买,警惕回落' if rsi > 72 else ';超卖,存在修复需求' if rsi < 28 else ''}。")
        if i >= 5 and s.rsi[i - 5] is not None:
            d5 = rsi - s.rsi[i - 5]
            add("momentum", "rsi_slope", "RSI 斜率", max(-1, min(1, d5 / 8.0)), 0.25,
                f"RSI 近 5 日 {d5:+.1f},{'动能回升' if d5 > 0 else '动能走弱'}。")
    if s.macd_hist[i] is not None and i >= 2 and s.macd_hist[i - 2] is not None:
        h0, h2 = s.macd_hist[i], s.macd_hist[i - 2]
        if h0 > 0:
            val = 0.55 if h0 > h2 else 0.25
        else:
            val = -0.55 if h0 < h2 else -0.25
        add("momentum", "macd", "MACD 柱", val, 0.35,
            f"MACD {'红柱' if h0 > 0 else '绿柱'} {h0:+.1f}"
            f"({'放大' if (h0 > h2) == (h0 > 0) else '收敛'}),DIF {s.macd[i]:+.1f} / DEA {s.macd_sig[i]:+.1f}。")

    # ---------------- 位置 15%
    if s.boll_up[i] and s.boll_low[i] and s.boll_up[i] > s.boll_low[i]:
        pb = (c - s.boll_low[i]) / (s.boll_up[i] - s.boll_low[i])
        add("position", "boll", "布林位置", -(pb - 0.5) * 1.6, 0.40,
            f"布林 %B = {pb:.2f},{'贴近上轨,追高风险大' if pb > 0.85 else '贴近下轨,超跌' if pb < 0.15 else '处于中轨附近'}。")
    w120 = range(max(0, i - 119), i + 1)
    hi120 = max(s.h[j] for j in w120)
    lo120 = min(s.l[j] for j in w120)
    if hi120 > lo120:
        pos = (c - lo120) / (hi120 - lo120)
        add("position", "range", "区间位置", -(pos - 0.5) * 1.6, 0.35,
            f"处于近 120 日 {lo120:,.0f}–{hi120:,.0f} 区间的 {pos * 100:.0f}% 分位。")
    w30 = range(max(0, i - 29), i + 1)
    hi30, lo30 = max(s.h[j] for j in w30), min(s.l[j] for j in w30)
    up, dn = (hi30 - c) / c, (c - lo30) / c
    if up + dn > 0:
        add("position", "sr_room", "上下空间", (dn - up) / (up + dn), 0.25,
            f"距 30 日高点 {up * 100:.1f}%,距 30 日低点 {dn * 100:.1f}%。")

    # ---------------- 宏观 25%
    ry = ctx.get("real_yield")
    if ry:
        d = ry["chg20"]
        add("macro", "real", "实际利率", max(-1, min(1, -d / 0.25)), 0.40,
            f"10Y 实际利率 {ry['last']:.2f}%(近 20 日 {d:+.2f}pp),"
            f"{'上行,持有黄金的机会成本上升' if d > 0.02 else '下行,对金价构成支撑' if d < -0.02 else '基本走平'}。")
    dx = ctx.get("dxy")
    if dx:
        add("macro", "dxy", "美元指数", max(-1, min(1, -dx["chg20"] / 2.2)), 0.35,
            f"美元指数 {dx['last']:.1f}(近 20 日 {dx['chg20']:+.2f}%),"
            f"{'走强压制金价' if dx['chg20'] > 0.3 else '走弱利多金价' if dx['chg20'] < -0.3 else '窄幅震荡'}。")
    ie = ctx.get("infl")
    if ie:
        add("macro", "infl", "通胀预期", max(-1, min(1, ie["chg20"] / 0.25)) * 0.8, 0.25,
            f"10Y 盈亏平衡通胀 {ie['last']:.2f}%(近 20 日 {ie['chg20']:+.2f}pp)。")

    # ---------------- 情绪资金 10%
    vx = ctx.get("vix")
    if vx:
        lvl = max(-1, min(1, (22 - vx["last"]) / 12))
        chg = max(-1, min(1, -vx["chg5"] / 6))
        add("sentiment", "vix", "VIX 风险偏好", 0.5 * lvl + 0.5 * chg, 0.40,
            f"VIX {vx['last']:.1f}(5 日 {vx['chg5']:+.1f}),"
            f"{'避险情绪高企' if vx['last'] > 25 else '风险偏好平稳' if vx['last'] < 18 else '情绪中性偏谨慎'}。")
    rt = ctx.get("gsr")
    if rt:
        add("sentiment", "gsr", "金银比", max(-1, min(1, -rt["chg20"] / 6)), 0.35,
            f"金银比 {rt['last']:.0f}(近 20 日 {rt['chg20']:+.1f}%),"
            f"{'白银相对走强,风险偏好回升' if rt['chg20'] < -1 else '资金偏向黄金避险' if rt['chg20'] > 1 else '比值稳定'}。")

    # 汇总
    for dim in DIM_WEIGHTS:
        rows = [d for d in det if d["dim"] == dim]
        tw = sum(r["weight"] for r in rows) or 1.0
        score = sum(r["value"] * r["weight"] for r in rows) / tw * 100
        dims[dim] = {"key": dim, "name": DIM_NAMES[dim], "score": round(score, 1),
                     "weight": DIM_WEIGHTS[dim], "evidence": rows}
    total = sum(dims[k]["score"] * DIM_WEIGHTS[k] for k in DIM_WEIGHTS)
    return dims, round(total, 1), det


def direction_of(score):
    if score >= 60:
        return "强烈看多", "bull3"
    if score >= 30:
        return "看多", "bull2"
    if score >= 10:
        return "中性偏多", "bull1"
    if score > -10:
        return "中性", "flat"
    if score > -30:
        return "中性偏空", "bear1"
    if score > -60:
        return "看空", "bear2"
    return "强烈看空", "bear3"


def consistency(det, total):
    sign = 1 if total > 0 else -1 if total < 0 else 0
    active = [d for d in det if abs(d["value"]) >= 0.15]
    agree = sum(1 for d in active if d["value"] * sign > 0)
    return agree, len(active)


# ----------------------------------------------------------------- 主流程
def main():
    raw = json.load(open(RAW, encoding="utf-8"))
    q = parse_quotes(raw.get("quotes", {}))
    bars = raw.get("k_xau") or []
    if len(bars) < 300:
        raise SystemExit("XAU 历史数据不足,无法计算指标")

    # 去重 + 排序
    seen, clean = set(), []
    for b in bars:
        if b["date"] in seen:
            continue
        seen.add(b["date"])
        clean.append(b)
    bars = clean
    s = Series(bars)
    i = len(bars) - 1
    date = s.dates[i]
    c = s.c[i]

    wbars = weekly(bars)
    wc = [b["c"] for b in wbars]
    wk_dates = [wb["date"] for wb in wbars]
    week_of_day, cur = [], -1
    for d in s.dates:
        while cur + 1 < len(wk_dates) and wk_dates[cur + 1] <= d:
            cur += 1
        week_of_day.append(cur)

    def weekly_state(j):
        """第 j 天"周线是否站上 4 周均线":用已结束的周 + 本周至今收盘,不含未来数据。"""
        w = week_of_day[j]
        closes = wc[max(0, w - 3):w] + [s.c[j]]
        if len(closes) < 4:
            return 0
        return 1 if s.c[j] > sum(closes) / len(closes) else -1

    # ---- 宏观环境:所有取值都按"日期 <= 当日",复盘回算时不泄漏未来
    fred = raw.get("fred", {})
    FSER = {sid: [(r["date"], r["v"]) for r in fred.get(sid, [])]
            for sid in ("DFII10", "DGS10", "T10YIE", "VIXCLS", "DTWEXBGS", "T10Y2Y")}
    xag_map = {b["date"]: b["c"] for b in (raw.get("k_xag") or [])}
    ratio_ser = [(d, cc / xag_map[d]) for d, cc in zip(s.dates, s.c) if d in xag_map]
    usdcny = q.get("usdcny") or 6.65

    def mblock(sid, day):
        ser = FSER[sid]
        idx = asof_idx(ser, day)
        if idx < 1:
            return None
        return {"last": ser[idx][1],
                "chg20": round(ser[idx][1] - ser[max(0, idx - 20)][1], 3),
                "chg5": round(ser[idx][1] - ser[max(0, idx - 5)][1], 3),
                "asof": ser[idx][0]}

    def build_ctx(day, j):
        dxy = None
        hser = FSER["DTWEXBGS"]
        hi = asof_idx(hser, day)
        if hi >= 21:
            chg = (hser[hi][1] / hser[hi - 20][1] - 1) * 100
            dxy = {"last": (q["dxy"]["last"] if (q.get("dxy") and j == i) else hser[hi][1]),
                   "chg20": round(chg, 2), "asof": hser[hi][0]}
        gsr = None
        gi = asof_idx(ratio_ser, day)
        if gi >= 21:
            gsr = {"last": round(ratio_ser[gi][1], 1),
                   "chg20": round(ratio_ser[gi][1] - ratio_ser[gi - 20][1], 1)}
        wt = weekly_state(j)
        note = (f"周线收盘{'站上' if wt > 0 else '跌破'} 4 周均线(含本周至今),"
                f"周线趋势{'偏多' if wt > 0 else '偏空'}。") if wt else "周线样本不足。"
        return {"weekly_trend": wt, "weekly_note": note,
                "real_yield": mblock("DFII10", day), "dxy": dxy,
                "infl": mblock("T10YIE", day), "vix": mblock("VIXCLS", day),
                "gsr": gsr}

    ctx = build_ctx(date, i)
    weekly_trend = ctx["weekly_trend"]
    real_yield, dxy, infl, vix, gsr = (ctx["real_yield"], ctx["dxy"], ctx["infl"],
                                       ctx["vix"], ctx["gsr"])
    dgs10 = mblock("DGS10", date)
    curve = mblock("T10Y2Y", date)
    premium = None
    cny_g = None
    if q.get("autd") and q["autd"].get("last") and q.get("xau"):
        cny_g = q["autd"]["last"]
        fair = q["xau"]["last"] * usdcny / 31.1035
        premium = round((cny_g / fair - 1) * 100, 2)

    dims, total, det = signal_frame(s, i, ctx)
    agree, active = consistency(det, total)
    dir_label, dir_key = direction_of(total)
    conf = 42 + 0.42 * abs(total) + (agree / active - 0.5) * 16 if active else 50
    conf = max(40, min(90, round(conf)))

    levels = build_levels(s, i)
    patterns = detect_patterns(s, i)
    atr = s.atr[i] or c * 0.02

    res, sup = levels["resistance"], levels["support"]
    r1 = res[0]["price"] if res else c * 1.03
    r2 = res[1]["price"] if len(res) > 1 else r1 * 1.02
    s1 = sup[0]["price"] if sup else c * 0.97
    s2 = sup[1]["price"] if len(sup) > 1 else s1 * 0.98

    # 结论文案
    if dir_key in ("bull3", "bull2"):
        headline = f"多头结构占优,守住 {s1:,.0f} 则上攻 {r1:,.0f}"
        bias = "回踩分批"
    elif dir_key == "bull1":
        headline = f"偏强但 {r1:,.0f} 压力未破,突破前不宜追高"
        bias = "持有观察"
    elif dir_key == "flat":
        headline = f"多空僵持于 {s1:,.0f}–{r1:,.0f},等方向选择"
        bias = "观望"
    elif dir_key == "bear1":
        headline = f"反弹在 {r1:,.0f} 下方受阻,失守 {s1:,.0f} 前仅视为超跌修复"
        bias = "反弹减仓"
    else:
        headline = f"空头趋势延续,反抽 {r1:,.0f} 不过则下看 {s1:,.0f}"
        bias = "顺势偏空"

    paths = [
        {"cond": f"站上 {r1:,.0f} 并收于其上", "then": f"打开至 {r2:,.0f}", "dir": 1},
        {"cond": f"失守 {s1:,.0f}", "then": f"下看 {s2:,.0f}", "dir": -1},
        {"cond": f"在 {s1:,.0f}–{r1:,.0f} 间横盘", "then": "维持区间震荡,不追单边", "dir": 0},
    ]
    invalidate = (f"收盘价站上 {r2:,.0f}(R2)则看空判断失效;"
                  f"收盘价跌破 {s2:,.0f}(S2)则看多判断失效。")

    # 区间涨跌
    def chg_over(n):
        j = max(0, i - n)
        return round((c / s.c[j] - 1) * 100, 2)

    ytd_start = next((b["c"] for b in bars if b["date"][:4] == date[:4]), None)
    ath_bars = max(bars, key=lambda b: b["c"])
    ranges = [{"k": "周", "v": chg_over(5)}, {"k": "月", "v": chg_over(21)},
              {"k": "季", "v": chg_over(63)},
              {"k": "年内", "v": round((c / ytd_start - 1) * 100, 2) if ytd_start else None},
              {"k": "距高点", "v": round((c / ath_bars["c"] - 1) * 100, 2)}]

    # ---- 图表数据(近 520 日)
    start = max(0, len(bars) - 400)
    idxs = range(start, len(bars))

    def arr(a):
        return [None if a[j] is None else round(a[j], 2) for j in idxs]

    chart_daily = {
        "dates": [s.dates[j] for j in idxs],
        "candles": [[s.o[j], s.c[j], s.l[j], s.h[j]] for j in idxs],
        "ma20": arr(s.ma20), "ma60": arr(s.ma60), "ma120": arr(s.ma120),
        "ma250": arr(s.ma250),
        "bollUp": arr(s.boll_up), "bollLow": arr(s.boll_low), "bollMid": arr(s.boll_mid),
        "macd": arr(s.macd), "macdSig": arr(s.macd_sig), "macdHist": arr(s.macd_hist),
        "rsi": arr(s.rsi),
    }

    wstart = max(0, len(wbars) - 200)
    w_idx = range(wstart, len(wbars))
    wma20 = ti.sma(wc, 20)
    w_boll_mid, w_boll_up, w_boll_low = ti.boll(wc, 20, 2.0)
    w_rsi = ti.rsi(wc, 14)
    w_macd, w_macd_sig, w_macd_hist = ti.macd(wc)

    def warr(a):
        return [None if a[j] is None else round(a[j], 2) for j in w_idx]

    chart_weekly = {
        "dates": [wbars[j]["date"] for j in w_idx],
        "candles": [[wbars[j]["o"], wbars[j]["c"], wbars[j]["l"], wbars[j]["h"]] for j in w_idx],
        "ma20": warr(ti.sma(wc, 20)), "ma60": None,
        "ma120": warr(ti.sma(wc, 120)), "ma250": None,
        "bollUp": warr(w_boll_up), "bollLow": warr(w_boll_low), "bollMid": warr(w_boll_mid),
        "macd": warr(w_macd), "macdSig": warr(w_macd_sig), "macdHist": warr(w_macd_hist),
        "rsi": warr(w_rsi),
    }

    # ---- 复盘(全历史因果回算)
    rows = []
    for j in range(max(300, len(bars) - 60), len(bars)):
        d_j = s.dates[j]
        _, t_j, _ = signal_frame(s, j, build_ctx(d_j, j))
        nxt = (s.c[j + 1] / s.c[j] - 1) * 100 if j + 1 < len(bars) else None
        lab, key = direction_of(t_j)
        hit = None
        if nxt is not None:
            if key in ("bull1", "bull2", "bull3"):
                hit = nxt > 0
            elif key in ("bear1", "bear2", "bear3"):
                hit = nxt < 0
            else:
                hit = abs(nxt) < 0.5 * (s.atr[j] / s.c[j] * 100)
        rows.append({"date": d_j, "score": t_j, "call": lab, "key": key,
                     "next_pct": None if nxt is None else round(nxt, 2), "hit": hit})

    scored = [r for r in rows if r["hit"] is not None]
    hits = sum(1 for r in scored if r["hit"])
    last20 = scored[-20:] if len(scored) >= 20 else scored
    srows = [r for r in rows if r["next_pct"] is not None]
    sign_acc = round(sum(1 for r in srows if (r["score"] > 0) == (r["next_pct"] > 0))
                     / len(srows) * 100, 1) if srows else None
    review = {
        "sign_acc": sign_acc,
        "n": len(scored), "hits": hits,
        "winrate": round(hits / len(scored) * 100, 1) if scored else None,
        "winrate20": round(sum(1 for r in last20 if r["hit"]) / len(last20) * 100, 1) if last20 else None,
        "rows": rows[-12:],
        "yesterday": rows[-2] if len(rows) >= 2 else None,
        "method": "历史判断由同一引擎按当日及之前数据回算,不构成业绩承诺。",
    }

    # ---- 宏观卡片
    def fmt(v, nd=2):
        return "—" if v is None else f"{v:.{nd}f}"

    macro_cards = [
        {"key": "real", "name": "10Y 实际利率", "value": fmt(real_yield["last"] if real_yield else None),
         "unit": "%", "chg": f"{real_yield['chg20']:+.2f}pp" if real_yield else "—",
         "span": "20日", "asof": real_yield["asof"] if real_yield else "—",
         "read": "高位真实利率抬升持金成本" if real_yield and real_yield["last"] > 1.5 else "低实际利率利好黄金",
         "dir": -1 if real_yield and real_yield["chg20"] > 0 else 1},
        {"key": "dxy", "name": "美元指数", "value": fmt(q["dxy"]["last"] if q.get("dxy") else None),
         "unit": "", "chg": f"{dxy['chg20']:+.2f}%" if dxy else "—", "span": "20日",
         "asof": dxy["asof"] if dxy else "—", "read": "美元强弱直接影响以美元计价的黄金",
         "dir": -1 if dxy and dxy["chg20"] > 0 else 1},
        {"key": "dgs10", "name": "10Y 名义收益率", "value": fmt(dgs10["last"] if dgs10 else None),
         "unit": "%", "chg": f"{dgs10['chg20']:+.2f}pp" if dgs10 else "—", "span": "20日",
         "asof": dgs10["asof"] if dgs10 else "—", "read": "名义利率上行通常压制金价", "dir": -1},
        {"key": "infl", "name": "10Y 通胀预期", "value": fmt(infl["last"] if infl else None),
         "unit": "%", "chg": f"{infl['chg20']:+.2f}pp" if infl else "—", "span": "20日",
         "asof": infl["asof"] if infl else "—", "read": "通胀预期抬升利于抗通胀配置", "dir": 1},
        {"key": "curve", "name": "10Y-2Y 利差", "value": fmt(curve["last"] if curve else None),
         "unit": "pp", "chg": f"{curve['chg20']:+.2f}pp" if curve else "—", "span": "20日",
         "asof": curve["asof"] if curve else "—",
         "read": "曲线形态反映增长与降息预期", "dir": 0},
        {"key": "vix", "name": "VIX", "value": fmt(vix["last"] if vix else None), "unit": "",
         "chg": f"{vix['chg5']:+.1f}" if vix else "—", "span": "5日",
         "asof": vix["asof"] if vix else "—", "read": "避险情绪升温时黄金受益", "dir": 1},
        {"key": "gsr", "name": "金银比", "value": fmt(gsr["last"] if gsr else None, 1), "unit": "",
         "chg": f"{gsr['chg20']:+.1f}" if gsr else "—", "span": "20日", "asof": date,
         "read": "比值走低说明资金更偏好白银/风险资产", "dir": -1 if gsr and gsr["chg20"] > 0 else 1},
        {"key": "premium", "name": "沪伦价差", "value": fmt(premium), "unit": "%",
         "chg": f"{premium:+.2f}%" if premium is not None else "—", "span": "实时",
         "asof": q["autd"]["date"] if q.get("autd") else "—",
         "read": "升水扩大反映国内实物/投资需求偏强", "dir": 1 if premium and premium > 0 else -1},
    ]

    # ---- 行情快照
    xau = q.get("xau") or {}
    prev = xau.get("prev") or s.c[-2] if len(s.c) > 1 else None
    last = xau.get("last") or c
    chg = last - prev if prev else None
    pct = chg / prev * 100 if prev else None

    market = {
        "xau": {"last": round(last, 2), "prev": prev, "chg": round(chg, 2) if chg is not None else None,
                "pct": round(pct, 2) if pct is not None else None,
                "high": xau.get("high"), "low": xau.get("low"),
                "time": xau.get("time"), "date": xau.get("date") or date},
        "gc": q.get("gc"),
        "xag": q.get("xag"),
        "autd": q.get("autd"),
        "usdcny": usdcny,
        "dxy": q.get("dxy"),
        "cny_g": cny_g,
        "cny_g_fair": round(last * usdcny / 31.1035, 2),
    }

    quote_date = market["xau"]["date"]
    try:
        wd = datetime.strptime(quote_date, "%Y-%m-%d").weekday()
    except Exception:  # noqa: BLE001
        wd = 0
    weekend = wd >= 5

    # ---- 前瞻内容
    outlook = {"drivers": [], "calendar": [], "forecasts": [], "rumors": [],
               "themes": [], "scenarios": [], "flows": {}, "data_quality_note": ""}
    op = os.path.join(CONTENT, "outlook.json")
    if os.path.exists(op):
        outlook.update(json.load(open(op, encoding="utf-8")))

    today_str = datetime.now(CST).strftime("%Y-%m-%d")
    cal_all = outlook.get("calendar", [])
    upcoming = sorted([e for e in cal_all if str(e.get("date", "")) > today_str],
                      key=lambda e: (e.get("date", ""), e.get("time_cst", "")))
    key_ev = [e for e in upcoming if (e.get("importance") or 0) >= 4]
    next_event = (key_ev or upcoming or [None])[0] or (sorted(
        [e for e in cal_all if str(e.get("date", "")) >= today_str],
        key=lambda e: e.get("date", ""))[:1] or [None])[0]
    next_event = (key_ev[0] if key_ev else (upcoming[0] if upcoming else next_event))

    # 情景:围绕当前价位的三档,概率来自五维得分
    p_bull = max(10, min(70, 45 + total * 0.3))
    p_bear = max(10, min(70, 45 - total * 0.3))
    p_neu = max(10, 100 - p_bull - p_bear)
    if outlook.get("scenarios"):
        scenarios = outlook["scenarios"]
    else:
        scenarios = [
            {"name": "乐观(突破)", "prob": round(p_bull), "trigger": f"站上 {r1:,.0f} 且美元走弱、实际利率回落",
             "target": f"{r1:,.0f}–{r2:,.0f}", "action": "突破跟进,回踩不破持有"},
            {"name": "中性(震荡)", "prob": round(p_neu), "trigger": f"{s1:,.0f}–{r1:,.0f} 区间内反复",
             "target": f"{s1:,.0f}–{r1:,.0f}", "action": "区间内高抛低吸,不追单边"},
            {"name": "悲观(回落)", "prob": round(p_bear), "trigger": f"失守 {s1:,.0f} 且实际利率继续上行",
             "target": f"{s2:,.0f}–{s2 * 0.985:,.0f}", "action": "反弹减仓,等待止跌信号"},
        ]

    payload = {
        "date": date,
        "quote_date": quote_date,
        "weekend": weekend,
        "generated_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
        "asof": {
            "spot": f"{quote_date} {market['xau'].get('time') or ''}(北京时间)".strip(),
            "fred": real_yield["asof"] if real_yield else "—",
            "note": "周末/休市期间显示最近一个交易日收盘与最新盘后报价",
        },
        "market": market,
        "ranges": ranges,
        "ath": {"price": ath_bars["c"], "date": ath_bars["date"],
                "dd": round((c / ath_bars["c"] - 1) * 100, 2),
                "hi52": max(b["h"] for b in bars[-252:]),
                "lo52": min(b["l"] for b in bars[-252:])},
        "trend": {
            "d": {"dir": "up" if s.ma20[i] and c > s.ma20[i] else "down",
                  "label": "日线" + ("偏多" if s.ma20[i] and c > s.ma20[i] else "偏空")},
            "w": {"dir": "up" if weekly_trend > 0 else "down",
                  "label": "周线" + ("偏多" if weekly_trend > 0 else "偏空")},
            "arrows": ("↑" if s.ma20[i] and c > s.ma20[i] else "↓") + ("↑" if weekly_trend > 0 else "↓"),
            "resonance": "日线与周线同向" if (s.ma20[i] and c > s.ma20[i]) == (weekly_trend > 0) else "日线与周线背离",
        },
        "levels": levels,
        "patterns": patterns,
        "indicators": {
            "ma20": round(s.ma20[i], 2), "ma60": round(s.ma60[i], 2),
            "ma120": round(s.ma120[i], 2), "ma250": round(s.ma250[i], 2),
            "rsi": round(s.rsi[i], 1), "atr": round(atr, 2),
            "atr_pct": round(atr / c * 100, 2),
            "boll_up": round(s.boll_up[i], 2), "boll_low": round(s.boll_low[i], 2),
            "macd": round(s.macd[i], 2), "macd_sig": round(s.macd_sig[i], 2),
            "macd_hist": round(s.macd_hist[i], 2),
        },
        "chart": {"daily": chart_daily, "weekly": chart_weekly},
        "scores": {
            "total": total, "label": dir_label, "key": dir_key,
            "dims": [dims[k] for k in ("trend", "momentum", "position", "macro", "sentiment")],
            "consistency": {"agree": agree, "total": active},
        },
        "verdict": {
            "direction": dir_label, "key": dir_key, "confidence": conf,
            "headline": headline, "bias": bias,
            "key_levels": {"R1": round(r1, 2), "R2": round(r2, 2), "S1": round(s1, 2), "S2": round(s2, 2)},
            "paths": paths, "invalidate": invalidate,
            "one_line": f"{dir_label} {conf}%|{headline}",
        },
        "macro": macro_cards,
        "next_event": next_event,
        "outlook": dict(outlook, scenarios=scenarios),
        "review": review,
        "disclaimer": ("本页为个人研究记录,指标与结论由公开数据按固定规则自动生成,不构成任何投资建议。"
                       "免费行情存在延迟与误差,请以交易所/交易平台报价为准。黄金为高波动品种,决策请自行承担风险。"),
        "sources": raw.get("sources", {}),
        "warn": ("部分数据源抓取失败,已回退到上一份缓存:" + ", ".join(raw.get("degraded") or []))
                if raw.get("degraded") else None,
    }

    os.makedirs(OUTDIR, exist_ok=True)
    os.makedirs(os.path.join(OUTDIR, "daily"), exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    for path in (os.path.join(OUTDIR, "latest.json"),
                 os.path.join(OUTDIR, "daily", f"{quote_date}.json")):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print(f"wrote {path} ({len(text)/1024:.0f} KB)")
    print(f"date={date} close={c:.2f} score={total} {dir_label} conf={conf}% "
          f"R1={r1:.0f} S1={s1:.0f} winrate={review['winrate']}% ({review['hits']}/{review['n']})")

    # ---- 归档索引(历史页面用)
    idx_path = os.path.join(OUTDIR, "index.json")
    archive = []
    if os.path.exists(idx_path):
        try:
            archive = json.load(open(idx_path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            archive = []
    archive = [a for a in archive if a.get("date") != quote_date]
    archive.append({"date": quote_date, "close": round(last, 2),
                    "pct": round(pct, 2) if pct is not None else None,
                    "call": dir_label, "key": dir_key, "conf": conf,
                    "headline": headline})
    archive.sort(key=lambda a: a["date"], reverse=True)
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(archive, f, ensure_ascii=False, indent=0)

    # 供推送脚本使用
    with open(os.path.join(ROOT, "data", "push.json"), "w", encoding="utf-8") as f:
        json.dump({
            "title": f"黄金日报 {quote_date[5:]}",
            "call": f"{last:,.0f} {'▲' if (pct or 0) >= 0 else '▼'}{abs(pct or 0):.2f}% | {dir_label} {conf}%",
            "levels": f"阻力 {r1:,.0f}/{r2:,.0f} 支撑 {s1:,.0f}/{s2:,.0f}",
            "headline": headline,
            "url": os.environ.get("SITE_URL", ""),
        }, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
