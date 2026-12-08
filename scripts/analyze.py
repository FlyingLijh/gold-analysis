"""周/月周期研判引擎(面向"未来 4 周 / 未来 3 个月",不看日内波动)

设计要点
--------
1. 分析基准是**周线**与**月线**,日线只做背景与定位。
2. 判断"定格"到周:只用已经收完的周线,所以同一周内每天重跑结论不变,
   周内只更新「当前价 vs 关键位」的跟踪,不会天天改口。
3. 复盘按周(预测未来 4 周)与按月(预测未来 3 个月)统计,而不是次日。
4. 所有宏观取值都按"周收盘日"截断,回算历史判断时不泄漏未来。
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_indicators as ti  # noqa: E402
import lib_attrib as at  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "snapshot.json")
OUTDIR = os.path.join(ROOT, "site", "data")
CONTENT = os.path.join(ROOT, "content")
CST = timezone(timedelta(hours=8))
TODAY = datetime.now(CST).strftime("%Y-%m-%d")

DIM_W = {"trend": 0.35, "momentum": 0.20, "position": 0.15, "macro": 0.25, "sentiment": 0.05}
DIM_M = {"trend": 0.40, "momentum": 0.20, "position": 0.20, "macro": 0.20}
DIM_CN = {"trend": "趋势", "momentum": "动量", "position": "位置",
          "macro": "宏观", "sentiment": "情绪"}


# ------------------------------------------------------------------ 基础
def fnum(s, d=None):
    try:
        return float(s)
    except (TypeError, ValueError):
        return d


def parse_quotes(q):
    out = {}
    x = q.get("hf_XAU") or []
    if len(x) > 7:
        out["xau"] = {"last": fnum(x[0]), "high": fnum(x[4]), "low": fnum(x[5]),
                      "prev": fnum(x[7]), "time": x[6], "date": x[12]}
    g = q.get("hf_GC") or []
    if len(g) > 7:
        out["gc"] = {"last": fnum(g[0]), "high": fnum(g[4]), "low": fnum(g[5]),
                     "prev": fnum(g[7]), "date": g[12]}
    s = q.get("hf_SI") or []
    if len(s) > 5:
        out["xag"] = {"last": fnum(s[0]), "prev": fnum(s[7]) if len(s) > 7 else None}
    a = q.get("gds_AUTD") or []
    if len(a) > 8:
        out["autd"] = {"last": fnum(a[0]), "prev": fnum(a[7]), "time": a[6], "date": a[12]}
    fx = q.get("fx_susdcny") or []
    if len(fx) > 1:
        out["usdcny"] = fnum(fx[1])
    d = q.get("DINIW") or []
    if len(d) > 7:
        out["dxy"] = {"last": fnum(d[1]), "prev": fnum(d[5]), "date": d[10] if len(d) > 10 else None}
    return out


def agg(bars, mode):
    """日线 → 周线(ISO 周)/ 月线。date 取该周期最后一个交易日。"""
    out = []
    for b in bars:
        y, m, d = (int(x) for x in b["date"].split("-"))
        if mode == "week":
            iso = datetime(y, m, d).isocalendar()
            key = (iso[0], iso[1])
        elif mode == "year":
            key = (y,)
        else:
            key = (y, m)
        if out and out[-1]["key"] == key:
            w = out[-1]
            w["h"] = max(w["h"], b["h"])
            w["l"] = min(w["l"], b["l"])
            w["c"] = b["c"]
            w["date"] = b["date"]
        else:
            out.append({"key": key, "date": b["date"], "o": b["o"], "h": b["h"],
                        "l": b["l"], "c": b["c"]})
    return out


class Frame:
    def __init__(self, bars):
        self.bars = bars
        self.dates = [b["date"] for b in bars]
        self.o = [b["o"] for b in bars]
        self.h = [b["h"] for b in bars]
        self.l = [b["l"] for b in bars]
        self.c = [b["c"] for b in bars]
        self.ma = {n: ti.sma(self.c, n) for n in (3, 4, 6, 12, 13, 20, 24, 26, 52, 60, 120, 250)}
        self.rsi = ti.rsi(self.c, 14)
        self.macd, self.sig, self.hist = ti.macd(self.c)
        self.bm, self.bu, self.bl = ti.boll(self.c, 20, 2.0)
        self.atr = ti.atr(self.h, self.l, self.c, 14)

    def at(self, i, n):
        return self.ma[n][i]


def asof_idx(series, date):
    idx = -1
    for i, (d, _) in enumerate(series):
        if d <= date:
            idx = i
        else:
            break
    return idx


def asof(series, date):
    idx = asof_idx(series, date)
    return None if idx < 0 else series[idx][1]


# ------------------------------------------------------------------ 打分
def score_frame(fr, i, ctx, monthly=False, levels=None):
    det = []

    def add(dim, val, ev):
        det.append({"dim": dim, "value": round(max(-1.0, min(1.0, val)), 2), "evidence": ev})

    c = fr.c[i]
    if not monthly:
        ma4, ma13, ma26, ma52 = fr.at(i, 4), fr.at(i, 13), fr.at(i, 26), fr.at(i, 52)
        if ma4 and ma13 and ma26:
            s = (1 if c > ma4 else -1) + (1 if ma4 > ma13 else -1) + (1 if ma13 > ma26 else -1)
            add("trend", s / 3, f"周线收盘 {c:,.0f},{'站上' if c > ma4 else '跌破'} MA4({ma4:,.0f});"
                                f"MA4 {'高于' if ma4 > ma13 else '低于'} MA13({ma13:,.0f});"
                                f"MA13 {'高于' if ma13 > ma26 else '低于'} MA26({ma26:,.0f})。")
        if ma13 and i >= 4 and fr.ma[13][i - 4]:
            sl = (ma13 / fr.ma[13][i - 4] - 1) * 100
            add("trend", max(-1, min(1, sl / 3.0)),
                f"MA13 近 4 周 {sl:+.2f}%,"
                f"{'中期均线仍在下行' if sl < -0.5 else '中期均线转上' if sl > 0.5 else '中期均线基本走平'}。")
        if ma52:
            dev = (c / ma52 - 1) * 100
            add("trend", max(-1, min(1, dev / 15)),
                f"相对 MA52({ma52:,.0f},年线){dev:+.1f}%,"
                f"{'长期空头格局' if dev < -5 else '长期多头格局' if dev > 5 else '长期中枢附近'}。")
        pts = ti.swing_points(fr.h, fr.l, k=2, lookback=40)
        highs = [p for p in pts if p["kind"] == "H"][-2:]
        lows = [p for p in pts if p["kind"] == "L"][-2:]
        if len(highs) == 2 and len(lows) == 2:
            hh = highs[1]["p"] > highs[0]["p"]
            hl = lows[1]["p"] > lows[0]["p"]
            add("trend", 1 if (hh and hl) else -1 if (not hh and not hl) else 0,
                f"周线结构:{'高点抬高' if hh else '高点下移'} + {'低点抬高' if hl else '低点下移'}。")

        r = fr.rsi[i]
        if r is not None:
            add("momentum", (r - 50) / 22,
                f"周线 RSI {r:.1f}," +
                ("超买区,中期追高风险上升" if r > 70 else "偏强" if r > 55 else "偏弱" if r < 45 else "中性") +
                (";超卖,中期修复概率上升" if r < 30 else "。"))
            if i >= 4 and fr.rsi[i - 4] is not None:
                d = r - fr.rsi[i - 4]
                add("momentum", max(-1, min(1, d / 10)), f"周线 RSI 近 4 周 {d:+.1f}。")
        if fr.hist[i] is not None and i >= 2:
            h0, h2 = fr.hist[i], fr.hist[i - 2]
            val = (0.6 if h0 > h2 else 0.25) if h0 > 0 else (-0.6 if h0 < h2 else -0.25)
            add("momentum", val, f"周线 MACD {'红柱' if h0 > 0 else '绿柱'} {h0:+.1f}"
                                 f"({'放大' if (h0 > h2) == (h0 > 0) else '收敛'})。")

        if fr.bu[i] and fr.bl[i] and fr.bu[i] > fr.bl[i]:
            pb = (c - fr.bl[i]) / (fr.bu[i] - fr.bl[i])
            add("position", -(pb - 0.5) * 1.5, f"周线布林 %B {pb:.2f},"
                f"{'贴近上轨' if pb > 0.85 else '贴近下轨' if pb < 0.15 else '中轨附近'}。")
        w52h = max(fr.h[max(0, i - 51): i + 1])
        w52l = min(fr.l[max(0, i - 51): i + 1])
        if w52h > w52l:
            pos = (c - w52l) / (w52h - w52l)
            add("position", -(pos - 0.5) * 1.5,
                f"处于 52 周区间 {w52l:,.0f}–{w52h:,.0f} 的 {pos * 100:.0f}% 分位。")
        if levels:
            r1 = levels["resistance"][0]["price"] if levels["resistance"] else c * 1.06
            s1 = levels["support"][0]["price"] if levels["support"] else c * 0.94
            up, dn = (r1 - c) / c, (c - s1) / c
            if up + dn > 0:
                add("position", (dn - up) / (up + dn) * 1.2,
                    f"距最近周线阻力 {up * 100:.1f}%,距最近支撑 {dn * 100:.1f}%。")

        ry, dx, ie = ctx.get("real_yield"), ctx.get("dxy"), ctx.get("infl")
        if ry:
            add("macro", max(-1, min(1, -ry["chg60"] / 0.30)),
                f"10Y 实际利率 {ry['last']:.2f}%(近 60 日 {ry['chg60']:+.2f}pp),"
                f"{'中期压制项' if ry['chg60'] > 0.05 else '中期支撑项' if ry['chg60'] < -0.05 else '基本走平'}。")
        if dx:
            add("macro", max(-1, min(1, -dx["chg60"] / 3.0)),
                f"美元指数近 60 日 {dx['chg60']:+.2f}%,"
                f"{'美元强势压制' if dx['chg60'] > 1 else '美元走弱支撑' if dx['chg60'] < -1 else '美元震荡'}。")
        if ie:
            add("macro", max(-1, min(1, ie["chg60"] / 0.30)) * 0.8,
                f"10Y 通胀预期 {ie['last']:.2f}%(近 60 日 {ie['chg60']:+.2f}pp)。")

        g, vx = ctx.get("gsr"), ctx.get("vix")
        if g:
            add("sentiment", max(-1, min(1, -g["chg60"] / 8)),
                f"金银比 {g['last']:.0f}(近 60 日 {g['chg60']:+.1f})。")
        if vx:
            add("sentiment", max(-1, min(1, (24 - vx["last"]) / 10)) * 0.8,
                f"VIX {vx['last']:.1f}。")
    else:
        m3, m6, m12 = fr.at(i, 3), fr.at(i, 6), fr.at(i, 12)
        if m3 and m6 and m12:
            s = (1 if c > m3 else -1) + (1 if m3 > m6 else -1) + (1 if m6 > m12 else -1)
            add("trend", s / 3, f"月线收盘 {c:,.0f},{'站上' if c > m3 else '跌破'} MA3({m3:,.0f});"
                                f"MA3 {'高于' if m3 > m6 else '低于'} MA6({m6:,.0f});"
                                f"MA6 {'高于' if m6 > m12 else '低于'} MA12({m12:,.0f})。")
        if m12 and i >= 3 and fr.ma[12][i - 3]:
            sl = (m12 / fr.ma[12][i - 3] - 1) * 100
            add("trend", max(-1, min(1, sl / 5)),
                f"MA12 近 3 个月 {sl:+.2f}%,"
                f"{'长期均线下行' if sl < -1 else '长期均线上行' if sl > 1 else '长期均线走平'}。")
        r = fr.rsi[i]
        if r is not None:
            add("momentum", (r - 50) / 25, f"月线 RSI {r:.1f}。")
        if fr.hist[i] is not None and i >= 2:
            h0, h2 = fr.hist[i], fr.hist[i - 2]
            val = (0.6 if h0 > h2 else 0.25) if h0 > 0 else (-0.6 if h0 < h2 else -0.25)
            add("momentum", val, f"月线 MACD {'红柱' if h0 > 0 else '绿柱'} {h0:+.1f}。")
        if fr.bu[i] and fr.bl[i] and fr.bu[i] > fr.bl[i]:
            pb = (c - fr.bl[i]) / (fr.bu[i] - fr.bl[i])
            add("position", -(pb - 0.5) * 1.2, f"月线布林 %B {pb:.2f}。")
        hi = max(fr.h[max(0, i - 35): i + 1])
        if hi > 0:
            dd = (c / hi - 1) * 100
            val = max(-1, min(1, (dd + 35) / 45))
            add("position", val,
                f"距 3 年高点 {hi:,.0f} 回撤 {dd:+.1f}%,"
                f"{'深度回撤,长期均值回归空间打开' if dd < -50 else '回撤中等' if dd < -20 else '接近高位'}。")
        ry = ctx.get("real_yield")
        if ry:
            lvl = ry["last"]
            add("macro", max(-1, min(1, -(lvl - 1.6) / 1.2)),
                f"实际利率 {lvl:.2f}%(长期中枢约 1.6%),"
                f"{'偏高,长期压制' if lvl > 2.2 else '偏低,长期支撑' if lvl < 1.2 else '中性'}。")
        if ctx.get("dxy"):
            add("macro", max(-1, min(1, -(ctx["dxy"]["last"] - 100) / 6)),
                f"美元指数 {ctx['dxy']['last']:.1f}(长期中枢约 100)。")

    dims = {}
    weights = DIM_M if monthly else DIM_W
    for k, w in weights.items():
        rows = [d for d in det if d["dim"] == k]
        if not rows:
            dims[k] = {"key": k, "name": DIM_CN[k], "score": 0.0, "weight": w, "evidence": []}
            continue
        sc = sum(r["value"] for r in rows) / len(rows) * 100
        dims[k] = {"key": k, "name": DIM_CN[k], "score": round(sc, 1), "weight": w,
                   "evidence": [r["evidence"] for r in rows]}
    total = sum(dims[k]["score"] * weights[k] for k in weights)
    return dims, round(total, 1), det


def score_year(mf, i, ctx, stats):
    """未来 12 个月视角:用月线长周期均线 + 年度结构 + 长期宏观。"""
    det = []

    def add(dim, val, ev):
        det.append({"dim": dim, "value": round(max(-1.0, min(1.0, val)), 2), "evidence": ev})

    c = mf.c[i]
    ma12, ma24, ma60 = mf.at(i, 12), mf.at(i, 24), mf.at(i, 60)
    if ma12 and ma24 and ma60:
        s = (1 if c > ma12 else -1) + (1 if ma12 > ma24 else -1) + (1 if ma24 > ma60 else -1)
        add("trend", s / 3, f"月线收盘 {c:,.0f} vs 1 年均线 {ma12:,.0f}、2 年 {ma24:,.0f}、5 年 {ma60:,.0f},"
                            f"{'三线多头排列' if s == 3 else '三线空头排列' if s == -3 else '均线交织'}。")
    if stats.get("ma24_slope") is not None:
        add("trend", max(-1, min(1, stats["ma24_slope"] / 8)),
            f"2 年均线近 6 个月 {stats['ma24_slope']:+.1f}%。")
    if stats.get("year_change") is not None:
        add("trend", max(-1, min(1, stats["year_change"] / 25)),
            f"今年至今 {stats['year_change']:+.1f}%,去年收于 {stats['prev_close']:,.0f}。")

    r = mf.rsi[i]
    if r is not None:
        add("momentum", (r - 50) / 25, f"月线 RSI {r:.1f}。")
    if stats.get("mom12") is not None:
        add("momentum", max(-1, min(1, stats["mom12"] / 25)),
            f"过去 12 个月涨跌 {stats['mom12']:+.1f}%。")

    dd = stats.get("dd_ath")
    if dd is not None:
        add("position", max(-1, min(1, (dd + 30) / 35)),
            f"距历史高点回撤 {dd:+.1f}%,{'深度回撤,长期均值回归空间在积累' if dd < -35 else '回撤中等' if dd < -15 else '接近历史高位'}。")
    if stats.get("range_pos") is not None:
        add("position", -(stats["range_pos"] - 0.5) * 1.4,
            f"处于近 5 年区间 {stats['r5_lo']:,.0f}–{stats['r5_hi']:,.0f} 的 {stats['range_pos'] * 100:.0f}% 分位。")

    ry = ctx.get("real_yield")
    if ry:
        add("macro", max(-1, min(1, -(ry["last"] - 1.5) / 1.3)),
            f"实际利率 {ry['last']:.2f}%,相对 1.5% 的长期中枢{'偏高' if ry['last'] > 2.2 else '偏低' if ry['last'] < 1.0 else '接近'}。")
    if ctx.get("dxy"):
        add("macro", max(-1, min(1, -(ctx["dxy"]["last"] - 100) / 8)),
            f"美元指数 {ctx['dxy']['last']:.1f}(长期中枢约 100)。")
    if stats.get("cagr") is not None:
        add("macro", max(-1, min(1, stats["cagr"] / 12)) * 0.6,
            f"2006 年以来年化 {stats['cagr']:+.1f}%。")

    weights = {"trend": 0.40, "momentum": 0.20, "position": 0.20, "macro": 0.20}
    dims = {}
    for k, w in weights.items():
        rows = [d for d in det if d["dim"] == k]
        sc = sum(r["value"] for r in rows) / len(rows) * 100 if rows else 0.0
        dims[k] = {"key": k, "name": DIM_CN[k], "score": round(sc, 1), "weight": w,
                   "evidence": [r["evidence"] for r in rows]}
    total = sum(dims[k]["score"] * weights[k] for k in weights)
    return dims, round(total, 1), det


def direction_of(s):
    if s >= 55:
        return "强烈看多", "bull3"
    if s >= 25:
        return "看多", "bull2"
    if s >= 8:
        return "中性偏多", "bull1"
    if s > -8:
        return "中性", "flat"
    if s > -25:
        return "中性偏空", "bear1"
    if s > -55:
        return "看空", "bear2"
    return "强烈看空", "bear3"


def confidence(total, det):
    sign = 1 if total > 0 else -1 if total < 0 else 0
    act = [d for d in det if abs(d["value"]) >= 0.15]
    agree = sum(1 for d in act if d["value"] * sign > 0)
    ratio = agree / len(act) if act else 0.5
    conf = 42 + 0.40 * abs(total) + (ratio - 0.5) * 18
    return max(38, min(88, round(conf))), agree, len(act)


# ------------------------------------------------------------------ 关键位
def build_levels(w, m, i, atr, c):
    cands = []

    def push(price, src, tf, v=1.0, note=""):
        if price and price > 0:
            cands.append({"p": price, "src": src, "tf": tf, "v": v, "note": note, "i": i})

    for p in ti.swing_points(w.h, w.l, k=2, lookback=156):
        push(p["p"], "摆动", "周", 1.0, w.dates[p["i"]])

    w52h = max(w.h[max(0, i - 51): i + 1])
    w52l = min(w.l[max(0, i - 51): i + 1])
    for r in (0.236, 0.382, 0.5, 0.618):
        push(w52h - (w52h - w52l) * r, "斐波那契", "周", 0.9, f"52周 {r:.3f}")

    hist_hi = max(w.h)
    for r in (0.236, 0.382, 0.5):
        push(hist_hi - (hist_hi - w52l) * r, "斐波那契", "月", 1.0, f"主跌段 {r:.3f}")

    # 近期高低点(1/4/13 周)与 52 周高低——中期最常用的实战阻力
    for span in (1, 4, 13):
        seg = range(max(0, i - span + 1), i + 1)
        push(max(w.h[k] for k in seg), "近期高", "周", 0.95, f"{span}周")
        push(min(w.l[k] for k in seg), "近期低", "周", 0.95, f"{span}周")
    push(w52h, "52周高", "周", 1.0)
    push(w52l, "52周低", "周", 1.0)

    base = math.floor(c / 100) * 100
    for k in range(-6, 7):
        push(base + k * 100, "整数", "周", 1.1)
    for k in (-50, 50):
        push(base + k, "整数", "周", 0.6)

    for n, nm in ((4, "MA4"), (13, "MA13"), (26, "MA26"), (52, "MA52")):
        push(w.at(i, n), nm, "周", 1.0)
    if m and m.c:
        j = len(m.c) - 1
        for n, nm in ((3, "M-MA3"), (6, "M-MA6"), (12, "M-MA12"), (24, "M-MA24")):
            push(m.at(j, n), nm, "月", 1.0)
        if j >= 1:
            push(m.h[j - 1], "上月高", "月", 1.0, m.dates[j - 1])
            push(m.l[j - 1], "上月低", "月", 1.0, m.dates[j - 1])
        qh = [m.h[k] for k in range(max(0, j - 2), j)]
        ql = [m.l[k] for k in range(max(0, j - 2), j)]
        if qh:
            push(max(qh), "上季高", "月", 0.9)
            push(min(ql), "上季低", "月", 0.9)

    if w.bu[i] and w.bl[i]:
        push(w.bu[i], "布林上轨", "周", 0.8)
        push(w.bl[i], "布林下轨", "周", 0.8)

    cands = [x for x in cands if c * 0.70 <= x["p"] <= c * 1.32]
    groups = ti.cluster(cands, max(atr * 0.30, c * 0.006))
    rows = []
    for g in groups:
        price = g["price"]
        n_src = len({s for s in g["sources"]})
        score = min(g["touches"], 6) / 6 * 38 + min(n_src, 4) / 4 * 30 + \
            math.exp(-max(0, i - g["last_i"]) / 52) * 16
        if abs(price % 100) < max(atr * 0.3, price * 0.0015):
            score += 14
        score = min(score, 100)
        stars = 5 if score >= 72 else 4 if score >= 58 else 3 if score >= 45 else 2 if score >= 32 else 1
        members = g.get("members", [])
        tf = "月" if any(x["tf"] == "月" for x in members) else "周"
        basis = []
        for mem in sorted(members, key=lambda x: -x["v"]):
            t = mem["src"]
            if t == "斐波那契":
                label = f"斐波那契({mem['note']})"
            elif t == "摆动":
                label = f"周线摆动点 {mem['note']}"
            elif t == "整数":
                label = f"{mem['p']:,.0f} 整数关口"
            elif t in ("近期高", "近期低", "52周高", "52周低"):
                label = f"{t}({mem['note']}) {mem['p']:,.0f}" if mem.get("note") else f"{t} {mem['p']:,.0f}"
            elif t in ("上月高", "上月低", "上季高", "上季低"):
                label = f"{t} {mem['p']:,.0f}"
            else:
                label = f"{t} {mem['p']:,.0f}"
            if label not in basis:
                basis.append(label)
            if len(basis) >= 4:
                break
        rows.append({"price": round(price, 2), "stars": stars, "tf": tf, "basis": basis,
                     "touches": g["touches"], "dist_pct": round((price / c - 1) * 100, 2),
                     "side": "res" if price > c * 1.004 else "sup" if price < c * 0.996 else "now"})

    res = sorted([r for r in rows if r["side"] == "res"], key=lambda r: r["price"])[:3]
    sup = sorted([r for r in rows if r["side"] == "sup"], key=lambda r: -r["price"])[:3]
    for k, r in enumerate(res):
        r["label"] = f"R{k + 1}"
        r["meaning"] = (f"周线站上则中期转强,上看 {res[k + 1]['price']:,.0f}"
                        if k + 1 < len(res) else "周线站上则打开上行空间")
    for k, r in enumerate(sup):
        r["label"] = f"S{k + 1}"
        r["meaning"] = (f"周线失守则中期转弱,下看 {sup[k + 1]['price']:,.0f}"
                        if k + 1 < len(sup) else "周线失守则打开下行空间")
    return {"resistance": res, "support": sup}


def detect_patterns(fr, i):
    out = []
    c = fr.c[i]
    seg = range(max(0, i - 51), i + 1)
    hh = [fr.h[j] for j in seg]
    ll = [fr.l[j] for j in seg]
    sh, _ = ti.linreg(hh)
    sl, _ = ti.linreg(ll)
    if sh < -0.5 and sl < -0.5:
        out.append({"name": "下降通道", "dir": -1,
                    "desc": f"近 52 周高点与低点同步下移(高点上倾斜率 {sh:+.1f}/周),反弹受通道上轨压制。"})
    elif sh > 0.5 and sl > 0.5:
        out.append({"name": "上升通道", "dir": 1,
                    "desc": f"近 52 周高点与低点同步上移(低点上倾斜率 {sl:+.1f}/周)。"})
    streak = 0
    for j in range(i, max(i - 8, 0), -1):
        up = fr.c[j] > fr.o[j]
        if up and streak >= 0:
            streak += 1
        elif (not up) and streak <= 0:
            streak -= 1
        else:
            break
    if abs(streak) >= 2:
        out.append({"name": f"连{'阳' if streak > 0 else '阴'} {abs(streak)} 周",
                    "dir": 1 if streak > 0 else -1,
                    "desc": "周线连续同向,中期动能延续,但注意周线级别的回抽。"})
    pts = ti.swing_points(fr.h, fr.l, k=2, lookback=120)
    highs = [p for p in pts if p["kind"] == "H"]
    lows = [p for p in pts if p["kind"] == "L"]
    for a, b in zip(highs, highs[1:]):
        if 6 <= b["i"] - a["i"] <= 40 and abs(b["p"] - a["p"]) / a["p"] < 0.02:
            mid = min(fr.l[a["i"]: b["i"] + 1])
            if (a["p"] - mid) / a["p"] > 0.05 and c < a["p"]:
                out.append({"name": "双顶", "dir": -1,
                            "desc": f"{fr.dates[a['i']]} 与 {fr.dates[b['i']]} 两次冲击 {a['p']:,.0f} 未破,颈线 {mid:,.0f}。"})
                break
    for a, b in zip(lows, lows[1:]):
        if 6 <= b["i"] - a["i"] <= 40 and abs(b["p"] - a["p"]) / a["p"] < 0.02:
            mid = max(fr.h[a["i"]: b["i"] + 1])
            if (mid - a["p"]) / a["p"] > 0.05 and c > a["p"]:
                out.append({"name": "双底", "dir": 1,
                            "desc": f"{fr.dates[a['i']]} 与 {fr.dates[b['i']]} 两次探底 {a['p']:,.0f} 未破,颈线 {mid:,.0f}。"})
                break
    win = range(max(0, i - 26), i + 1)
    jh = max(win, key=lambda j: fr.h[j])
    if jh < i - 4 and fr.h[i] >= fr.h[jh] * 0.998 and fr.rsi[i] and fr.rsi[jh]:
        if fr.rsi[i] < fr.rsi[jh] - 4:
            out.append({"name": "周线顶背离", "dir": -1,
                        "desc": f"价格接近 26 周高点但 RSI 低于 {fr.dates[jh]} 时读数,上行动能衰减。"})
    return out


def zone(dir_key, res, sup, c, wide=False):
    r1 = res[0]["price"] if res else c * 1.07
    r2 = res[1]["price"] if len(res) > 1 else r1 * 1.05
    s1 = sup[0]["price"] if sup else c * 0.93
    s2 = sup[1]["price"] if len(sup) > 1 else s1 * 0.95
    if dir_key.startswith("bull"):
        return [round(min(r1, r2) if wide else r1),
                round(max(r1, r2) * 1.03 if wide else r1 * 1.02)]
    if dir_key.startswith("bear"):
        return [round(min(s1, s2) * 0.97 if wide else s1 * 0.975),
                round(max(s1, s2) if wide else s1)]
    return [round(s1), round(r1)]


# ------------------------------------------------------------------ 昨日变动解读
def tech_read(daily, week, price, decision, today):
    """昨日日线读数 + 本周周线进度。daily 的最后一根是最近完成的交易日。"""
    d0 = len(daily.c) - 1
    if d0 < 1:
        return None
    date = daily.dates[d0]
    o, lo, hi, raw_cl = daily.o[d0], daily.l[d0], daily.h[d0], daily.c[d0]
    intraday = date == today
    # 当日尚未收线时,用实时价代替日线收盘,避免同一张卡片出现两个“最新价”
    cl = price if (intraday and price) else raw_cl
    if intraday:
        # 日线最后一根可能滞后于实时报价,把实时价并入当日区间,避免收盘位置被夹到 0/100
        lo, hi = min(lo, cl), max(hi, cl)
    chg = (cl / daily.c[d0 - 1] - 1) * 100
    rng = hi - lo
    atr = daily.atr[d0] or rng or 1.0
    close_pos = min(100.0, max(0.0, (cl - lo) / rng * 100)) if rng > 0 else 50.0
    ma = {n: daily.at(d0, n) for n in (20, 60, 120, 250)}
    dev = {n: ((cl / v - 1) * 100 if v else None) for n, v in ma.items()}
    rsi, rsi_p = daily.rsi[d0], daily.rsi[d0 - 1]
    hist, hist_p = daily.hist[d0], daily.hist[d0 - 1]
    label = "昨日" if date != today else "今日"
    r1, s1 = decision.get("R"), decision.get("S")

    rows = [{
        "k": "K线",
        "v": f"{chg:+.2f}%",
        "dir": 1 if chg > 0 else -1 if chg < 0 else 0,
        "note": (f"{label}({date[5:]}){'最新' if intraday else '收'} {cl:,.1f},振幅 {rng:,.0f} 美元"
                 f"({rng / atr:.2f}×日线 ATR),处于日内 {close_pos:.0f}% 位置"
                 f"{',实体几乎不含方向' if rng and abs(cl - o) / rng < 0.2 else ''}"
                 f"{',当日尚未收线。' if intraday else '。'}"),
    }]

    ma_bits = [f"MA{n}({ma[n]:,.0f}){'上方' if dev[n] > 0 else '下方'} {abs(dev[n]):.1f}%"
               for n in (20, 60) if dev[n] is not None]
    mom_bits = []
    if rsi is not None:
        mom_bits.append(f"日线 RSI {rsi:.1f}" + (f"(前值 {rsi_p:.1f})" if rsi_p is not None else ""))
    if hist is not None and hist_p is not None:
        mom_bits.append(f"MACD {'红柱' if hist > 0 else '绿柱'} {hist:+.1f}"
                        f"({'放大' if abs(hist) > abs(hist_p) else '收窄'})")
    note2 = ("均线:" + "、".join(ma_bits)) if ma_bits else ""
    if mom_bits:
        note2 += (";" if note2 else "") + "、".join(mom_bits)
    if note2:
        rows.append({
            "k": "均线动量",
            "v": f"RSI {rsi:.1f}" if rsi is not None else "—",
            "dir": 1 if (dev.get(20) or 0) > 0 else -1,
            "note": note2 + "。",
        })

    vs_r = None
    lv_bits = []
    if r1:
        vs_r = (price / r1 - 1) * 100
        lv_bits.append(f"紧贴 R1 {r1:,.0f}" if abs(vs_r) < 0.15
                       else f"{'站上' if vs_r > 0 else '低于'} R1 {r1:,.0f} {abs(vs_r):.1f}%")
    if s1:
        vs_s = (price / s1 - 1) * 100
        lv_bits.append(f"{'高于' if vs_s > 0 else '跌破'} S1 {s1:,.0f} {abs(vs_s):.1f}%")
    if lv_bits:
        rows.append({
            "k": "关键位",
            "v": f"{vs_r:+.2f}%" if vs_r is not None else "—",
            "dir": 0 if (vs_r is not None and abs(vs_r) < 0.15) else (1 if (vs_r or 0) > 0 else -1),
            "note": f"现价 {price:,.1f}," + "、".join(lv_bits) + "。",
        })

    if week:
        complete = week["date"] < today
        y, mo, d = (int(x) for x in week["date"].split("-"))
        start = (datetime(y, mo, d) - timedelta(days=datetime(y, mo, d).weekday())).strftime("%m-%d")
        wchg = (week["c"] / week["o"] - 1) * 100 if week.get("o") else 0.0
        rows.append({
            "k": "周线进度",
            "v": "已收线" if complete else "进行中",
            "dir": 1 if wchg > 0 else -1 if wchg < 0 else 0,
            "note": (f"本周({start} 起)自周初 {wchg:+.1f}%,现价 {price:,.1f};"
                     + ("该周线已收线并计入判断。" if complete else "周五收盘才计入周线判断。")),
        })

    return {
        "date": date, "prev_date": daily.dates[d0 - 1], "label": label,
        "stats": {
            "open": round(o, 2), "close": round(cl, 2), "bar_close": round(raw_cl, 2),
            "high": round(hi, 2), "low": round(lo, 2),
            "chg": round(chg, 2), "range": round(rng, 1), "range_atr": round(rng / atr, 2),
            "close_pos": round(close_pos), "atr": round(atr, 1),
            "prev_close": round(daily.c[d0 - 1], 2),
            "ma": {str(k): (None if v is None else round(v)) for k, v in ma.items()},
            "rsi": None if rsi is None else round(rsi, 1),
            "macd_hist": None if hist is None else round(hist, 1),
            "dev": {str(n): (None if v is None else round(v, 2)) for n, v in dev.items()},
            "price": round(price, 2),
            "vs_r1": None if vs_r is None else round(vs_r, 2),
        },
        "rows": rows,
    }


def impact_read(now, prev, changed, inval_w, decision, price, week, today):
    """单日变动对 4 周 / 3 月 / 12 月判断的影响。now/prev 为 {w4,m3,y1: {label,conf,key}}。"""
    names = {"w4": "4周", "m3": "3月", "y1": "12月"}
    same_note = {"w4": "与上周同档", "m3": "与昨日同档", "y1": "与昨日同档"}
    rows = []
    for key in ("w4", "m3", "y1"):
        n = now.get(key) or {}
        if not n.get("label"):
            continue
        ch = bool(changed.get(key))
        p = prev.get(key) or {}
        rows.append({
            "k": names[key],
            "v": f"{n['label']} {n.get('conf')}%",
            "dir": (1 if str(n.get("key", "")).startswith("bull")
                    else -1 if str(n.get("key", "")).startswith("bear") else 0),
            "changed": ch,
            "note": (f"由 {p.get('label')} {p.get('conf', '—')}% 变为 {n['label']} {n.get('conf')}%"
                     if ch and p.get("label") else same_note[key]),
        })

    r1 = decision.get("R")
    hit, status = None, ""
    if r1 and week:
        complete = week["date"] < today
        ref = week["c"] if complete else price
        hit = ref > r1
        if hit:
            status = (";本周周线已收在其上,下期按失效处理" if complete
                      else ";本周尚未收线,周五收盘是确认点")
        else:
            status = f";本周{'收盘' if complete else '现价'}距该位 {abs(ref / r1 - 1) * 100:.1f}%"
    if inval_w:
        if hit is None:
            v = "—"
        elif not hit:
            v = "未触及"
        elif week and week["date"] >= today:
            v = "已触及,待周五收盘"
        else:
            v = "已触发"
        rows.append({
            "k": "失效条件", "v": v, "dir": 1 if hit else 0,
            "note": inval_w + (status or "") + "。",
        })

    if any(changed.values()):
        hit_names = [names[k] for k in ("w4", "m3", "y1") if changed.get(k) and k in names]
        headline = "、".join(hit_names) + "判断发生变化,见下表"
    else:
        w4, m3, y1 = now.get("w4") or {}, now.get("m3") or {}, now.get("y1") or {}
        headline = (f"4周 {w4.get('label')} {w4.get('conf')}%、3月 {m3.get('label')} {m3.get('conf')}%、"
                    f"12月 {y1.get('label')} {y1.get('conf')}% 均未变化")
    return {"changed": any(changed.values()), "headline": headline, "rows": rows}


# ------------------------------------------------------------------ 外部因素
def load_daily_note(daily_date, today):
    """人工/模型撰写的当日叙事(content/daily_note.json),超过 3 天不再展示。"""
    path = os.path.join(CONTENT, "daily_note.json")
    if not os.path.exists(path):
        return None
    try:
        note = json.load(open(path, encoding="utf-8"))
        d = str(note.get("date") or "")
        gap = abs((datetime.strptime(today, "%Y-%m-%d")
                   - datetime.strptime(d, "%Y-%m-%d")).days)
    except Exception:  # noqa: BLE001
        return None
    return note if gap <= 3 else None


def parse_cross(q):
    """跨资产实时报价 → {sp500,nasdaq,dji,sse,btc,dxy} 的最新值与当日涨跌。"""
    out = {}
    for key, code in (("sp500", "int_sp500"), ("nasdaq", "int_nasdaq"),
                      ("dji", "int_dji"), ("sse", "s_sh000001")):
        row = q.get(code) or []
        if len(row) >= 4:
            last, pct = fnum(row[1]), fnum(row[3])
            if last is not None and pct is not None:
                out[key] = {"last": last, "pct": pct}
    b = q.get("hf_BTC") or []
    if len(b) > 7:
        last, prev = fnum(b[0]), fnum(b[7])
        if last and prev:
            out["btc"] = {"last": last, "pct": (last / prev - 1) * 100}
    d = q.get("DINIW") or []
    if len(d) > 7:
        last, prev = fnum(d[1]), fnum(d[5])
        if last and prev:
            out["dxy"] = {"last": last, "pct": (last / prev - 1) * 100}
    return out


def external_read(cross, FS, gold_chg, events, today):
    """股市 / 加密 / 美元 / 利率预期 / 情绪 / 政策事件 —— 只报读数与同向反向,不做因果断言。"""
    rows = []

    eq = [(n, cross[k]["pct"]) for k, n in
          (("sp500", "标普500"), ("nasdaq", "纳斯达克"), ("sse", "上证")) if cross.get(k)]
    if eq:
        avg = sum(v for _, v in eq) / len(eq)
        rows.append({
            "k": "股市", "v": f"{avg:+.2f}%", "dir": 1 if avg > 0 else -1 if avg < 0 else 0,
            "note": "、".join(f"{n} {v:+.2f}%" for n, v in eq) + "。风险偏好读数,与金价多为反向。",
        })

    bt = cross.get("btc")
    if bt:
        rows.append({
            "k": "加密", "v": f"{bt['pct']:+.2f}%", "dir": 1 if bt["pct"] > 0 else -1,
            "note": (f"BTC {bt['last']:,.0f}({bt['pct']:+.2f}%)。与金价同向多为流动性与避险共振,"
                     "反向时按替代或去杠杆解读;单日联动不足以支撑趋势判断。"),
        })

    def diff(sid, scale=100.0):
        ser = FS.get(sid) or []
        if len(ser) < 2:
            return None
        return ser[-1][1], (ser[-1][1] - ser[-2][1]) * scale

    bits, lead = [], None
    for name, sid in (("10Y 实际", "DFII10"), ("10Y 名义", "DGS10"), ("2Y 名义", "DGS2"),
                          ("10Y 通胀预期", "T10YIE")):
        t = diff(sid)
        if t:
            bits.append(f"{name} {t[0]:.2f}%({t[1]:+.0f}bp)")
            if lead is None:
                lead = t[1]
    if bits:
        rows.append({
            "k": "利率预期", "v": (f"{lead:+.0f}bp" if lead is not None else "—"),
            "dir": -1 if (lead or 0) > 0 else 1 if (lead or 0) < 0 else 0,
            "note": "、".join(bits) + "。2Y 更贴近政策路径定价;实际利率上行通常压制金价。",
        })

    hi = FS.get("DFEDTARU") or []
    lo = FS.get("DFEDTARL") or []
    eff = FS.get("DFF") or []
    if len(hi) >= 1 and len(lo) >= 1:
        up, low = hi[-1][1], lo[-1][1]
        chg = (hi[-1][1] - hi[-2][1]) if len(hi) > 1 else 0.0
        note = f"美联储目标区间 {low:.2f}%–{up:.2f}%"
        if eff:
            note += f",有效利率 {eff[-1][1]:.2f}%"
        note += "。" + ("区间刚调整,注意政策转向的时间差。" if abs(chg) > 1e-9
                        else "区间未变,边际定价看 2Y 与期货隐含路径。")
        rows.append({"k": "央行利率", "v": f"{low:.2f}–{up:.2f}%",
                     "dir": 0, "note": note})

    dxy = cross.get("dxy")
    vix = diff("VIXCLS", 1.0)
    risk_bits = []
    if dxy:
        risk_bits.append(f"美元指数 {dxy['last']:.2f}({dxy['pct']:+.2f}%)")
    if vix:
        risk_bits.append(f"VIX {vix[0]:.1f}({vix[1]:+.1f})")
    if risk_bits:
        rows.append({
            "k": "美元与情绪", "v": f"{dxy['pct']:+.2f}%" if dxy else "—",
            "dir": -1 if (dxy and dxy["pct"] > 0) else 1 if (dxy and dxy["pct"] < 0) else 0,
            "note": "、".join(risk_bits) + "。美元走强与波动率抬升通常同时压制金价。",
        })

    if events:
        e = events[0]
        imp = int(e.get("importance") or 0)
        rows.append({
            "k": "政策/事件", "v": e.get("time_cst") or "—", "dir": 0,
            "note": (f"{e.get('event')}(重要性 {imp}/5)。"
                     + (f"市场预期:{e.get('consensus')}。" if e.get("consensus") else "")
                     + "该栏来自 content/outlook.json 的人工维护,不是自动抓取的新闻。"),
        })
    else:
        rows.append({
            "k": "政策/事件", "v": "无", "dir": 0,
            "note": "人工日历里昨日与今日无标记事件;此项依赖 content/outlook.json 维护。",
        })

    sign = 1 if gold_chg > 0 else -1 if gold_chg < 0 else 0
    pairs = [("标普", cross.get("sp500", {}).get("pct")), ("BTC", bt["pct"] if bt else None)]
    same = [n for n, p in pairs if p is not None and sign and p * sign > 0]
    opp = [n for n, p in pairs if p is not None and sign and p * sign < 0]
    head = [f"金价 {gold_chg:+.2f}%"]
    if same:
        head.append("同向:" + "、".join(same))
    if opp:
        head.append("反向:" + "、".join(opp))
    if dxy:
        head.append(f"美元 {dxy['pct']:+.2f}%")
    if lead is not None:
        head.append(f"实际利率 {lead:+.0f}bp")
    return {"headline": " · ".join(head), "rows": rows}


# ------------------------------------------------------------------ 主流程
def main():
    raw = json.load(open(RAW, encoding="utf-8"))
    q = parse_quotes(raw.get("quotes", {}))
    bars, seen = [], set()
    for b in raw.get("k_xau") or []:
        if b["date"] in seen:
            continue
        seen.add(b["date"])
        bars.append(b)
    bars.sort(key=lambda b: b["date"])
    if len(bars) < 400:
        raise SystemExit("XAU 历史数据不足")

    daily = Frame(bars)
    w_all = agg(bars, "week")
    m_all = agg(bars, "month")

    w_done = [b for b in w_all if b["date"] < TODAY]
    if len(w_done) < 60:
        w_done = w_all[:-1]
    w = Frame(w_done)
    m = Frame(m_all)
    iw, im = len(w.c) - 1, len(m.c) - 1
    asof_date = w.dates[iw]
    c = w.c[iw]
    partial = len(w_all) > len(w_done)
    cur_week = w_all[-1] if partial else None

    def bounds(ds):
        y, mo, d = (int(x) for x in ds.split("-"))
        dt = datetime(y, mo, d)
        mon = dt - timedelta(days=dt.weekday())
        return mon.strftime("%Y-%m-%d"), (mon + timedelta(days=6)).strftime("%Y-%m-%d")

    ws, we = bounds(asof_date)
    nws, nwe = bounds((datetime.strptime(we, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d"))

    fred = raw.get("fred", {})
    FS = {sid: [(r["date"], r["v"]) for r in fred.get(sid, [])]
          for sid in ("DFII10", "DGS10", "DGS2", "T10YIE", "VIXCLS", "DTWEXBGS", "T10Y2Y",
                      "DFEDTARU", "DFEDTARL", "DFF")}
    xag_map = {b["date"]: b["c"] for b in (raw.get("k_xag") or [])}
    ratio = [(d, cc / xag_map[d]) for d, cc in zip(daily.dates, daily.c) if d in xag_map]

    def mblock(sid, day, back=60):
        ser = FS[sid]
        k = asof_idx(ser, day)
        if k < 1:
            return None
        return {"last": ser[k][1],
                "chg60": round(ser[k][1] - ser[max(0, k - back)][1], 3),
                "chg20": round(ser[k][1] - ser[max(0, k - 20)][1], 3),
                "asof": ser[k][0]}

    def build_ctx(day):
        dxy = None
        k = asof_idx(FS["DTWEXBGS"], day)
        if k >= 61:
            use_live = q.get("dxy") and day >= asof_date
            dxy = {"last": (q["dxy"]["last"] if use_live else FS["DTWEXBGS"][k][1]),
                   "chg60": round((FS["DTWEXBGS"][k][1] / FS["DTWEXBGS"][k - 60][1] - 1) * 100, 2)}
        gsr = None
        rk = asof_idx(ratio, day)
        if rk >= 61:
            gsr = {"last": round(ratio[rk][1], 1),
                   "chg60": round(ratio[rk][1] - ratio[rk - 60][1], 1)}
        return {"real_yield": mblock("DFII10", day), "dxy": dxy,
                "infl": mblock("T10YIE", day), "vix": mblock("VIXCLS", day), "gsr": gsr}

    ctx = build_ctx(asof_date)
    atr_list = [x for x in w.atr[max(0, iw - 12): iw + 1] if x]
    atr_med = sorted(atr_list)[len(atr_list) // 2] if atr_list else c * 0.03
    levels = build_levels(w, m, iw, atr_med, c)
    dims, total, det = score_frame(w, iw, ctx, monthly=False, levels=levels)
    conf, agree, active = confidence(total, det)
    dir_label, dir_key = direction_of(total)

    mctx = build_ctx(m.dates[im])
    mdims, mtotal, mdet = score_frame(m, im, mctx, monthly=True)
    mconf, magree, mactive = confidence(mtotal, mdet)
    mdir, mkey = direction_of(mtotal)

    m_res = [r for r in levels["resistance"] if r["tf"] == "月"] or levels["resistance"]
    m_sup = [r for r in levels["support"] if r["tf"] == "月"] or levels["support"]
    zone_w = zone(dir_key, levels["resistance"], levels["support"], c, wide=False)
    zone_m = zone(mkey, m_res, m_sup, c, wide=True)

    atr = w.atr[iw] or c * 0.03
    r1 = levels["resistance"][0]["price"] if levels["resistance"] else c * 1.06
    s1 = levels["support"][0]["price"] if levels["support"] else c * 0.94
    # 决策位:优先取 8% 内星级 >=4 的那一档(更经得起周线级别的噪音)
    def pick(lst, default):
        strong = [x for x in lst if x["stars"] >= 4 and abs(x["dist_pct"]) <= 10]
        return (strong[0]["price"] if strong else (lst[0]["price"] if lst else default))
    r_dec = pick(levels["resistance"], c * 1.06)
    s_dec = pick(levels["support"], c * 0.94)
    patterns = detect_patterns(w, iw)

    outlook = {"drivers": [], "calendar": [], "forecasts": [], "rumors": [],
               "themes": [], "scenarios": [], "flows": {}, "data_quality_note": ""}
    op = os.path.join(CONTENT, "outlook.json")
    if os.path.exists(op):
        outlook.update(json.load(open(op, encoding="utf-8")))

    # ---------------- 年度视角(未来 12 个月)
    ybars = agg(bars, "year")
    cy = ybars[-1] if ybars else None
    py = ybars[-2] if len(ybars) > 1 else cy
    ath_close = max(bars, key=lambda b: b["c"])
    yH, yL, yC = py["h"], py["l"], py["c"]
    P = (yH + yL + yC) / 3
    piv = {"P": P, "R1": 2 * P - yL, "R2": P + (yH - yL), "S1": 2 * P - yH, "S2": P - (yH - yL)}
    r5 = m.c[max(0, im - 59): im + 1]
    peak, mdd = -1e9, 0.0
    for x in m.c:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    stats = {
        "year": cy["key"][0] if cy else None,
        "open": round(cy["o"]) if cy else None,
        "high": round(cy["h"]) if cy else None,
        "low": round(cy["l"]) if cy else None,
        "last": round(c),
        "ytd": round((c / cy["o"] - 1) * 100, 2) if cy else None,
        "year_change": round((c / py["c"] - 1) * 100, 2) if py else None,
        "prev_close": round(py["c"]) if py else None,
        "mom12": round((c / m.c[im - 12] - 1) * 100, 2) if im >= 12 else None,
        "dd_ath": round((c / ath_close["c"] - 1) * 100, 2),
        "ath": round(ath_close["c"]), "ath_date": ath_close["date"],
        "ma24_slope": (round((m.at(im, 24) / m.ma[24][im - 6] - 1) * 100, 2)
                       if im >= 6 and m.at(im, 24) and m.ma[24][im - 6] else None),
        "range_pos": round((c - min(r5)) / (max(r5) - min(r5)), 3) if max(r5) > min(r5) else None,
        "r5_hi": round(max(r5)), "r5_lo": round(min(r5)),
        "cagr": round(((bars[-1]["c"] / bars[0]["c"]) ** (1 / (len(bars) / 252.0)) - 1) * 100, 1),
        "maxdd": round(mdd * 100, 1),
        "ma": {"m12": round(m.at(im, 12)) if m.at(im, 12) else None,
               "m24": round(m.at(im, 24)) if m.at(im, 24) else None,
               "m60": round(m.at(im, 60)) if m.at(im, 60) else None},
    }
    ydims, ytotal, ydet = score_year(m, im, mctx, stats)
    yconf, yagree, yactive = confidence(ytotal, ydet)
    ydir, ykey = direction_of(ytotal)

    if ykey.startswith("bear"):
        zone_y = [round(max(min(piv["S1"], piv["S2"]), c * 0.80)), round(c * 0.97)]
        headline_y = (f"年度结构仍偏空,12 个月内主看 {zone_y[0]:,.0f}–{zone_y[1]:,.0f};"
                      f"站上年内枢轴 {piv['P']:,.0f} 才算修复")
    elif ykey.startswith("bull"):
        zone_y = [round(c * 1.03), round(min(piv["R1"], c * 1.22))]
        headline_y = f"年度结构转多,12 个月内主看 {zone_y[0]:,.0f}–{zone_y[1]:,.0f}"
    else:
        zone_y = [round(max(min(piv["S1"], piv["S2"]), c * 0.85)), round(min(piv["R1"], c * 1.15))]
        headline_y = f"年度结构中性,12 个月大概率在 {zone_y[0]:,.0f}–{zone_y[1]:,.0f} 之间宽幅震荡"

    # ---------------- 每日简报(昨日变化 + 当日事件)
    bdate = daily.dates[-1]
    bprev = daily.c[-2] if len(daily.c) > 1 else daily.c[-1]
    bchg = (daily.c[-1] / bprev - 1) * 100
    px = (q.get("xau") or {}).get("last") or c

    def shift(d, n):
        return (datetime.strptime(d, "%Y-%m-%d") + timedelta(days=n)).strftime("%Y-%m-%d")

    cal = outlook.get("calendar", [])
    ev_near = sorted([e for e in cal if str(e.get("date", "")) in (bdate, TODAY)],
                     key=lambda e: -int(e.get("importance") or 0))
    news = sorted([x for x in outlook.get("drivers", [])
                   if str(x.get("date", "")) >= shift(bdate, -2)],
                  key=lambda x: x.get("date", ""), reverse=True)[:3]
    flags = []
    if px >= r_dec:
        flags.append("break_r")
    if px <= s_dec:
        flags.append("break_s")
    if zone_w[0] <= px <= zone_w[1]:
        flags.append("zone_hit")

    wd = "一二三四五六日"[datetime.strptime(bdate, "%Y-%m-%d").weekday()]
    bits = [f"昨日({bdate[5:]})收盘 {px:,.0f},{bchg:+.2f}%"]
    if "break_r" in flags:
        bits.append(f"已站上周线决策阻力 {r_dec:,.0f},中期判断面临修正")
    elif "break_s" in flags:
        bits.append(f"已跌破周线决策支撑 {s_dec:,.0f},中期转弱确认")
    elif "zone_hit" in flags:
        bits.append(f"已进入 4 周目标区间 {zone_w[0]:,.0f}–{zone_w[1]:,.0f}")
    else:
        bits.append(f"未触及关键位(距阻力 {r_dec:,.0f}、支撑 {s_dec:,.0f})")
    if ev_near:
        e0 = ev_near[0]
        bits.append(f"今日关注:{e0['time_cst']} {e0['event']}" if e0.get("time_cst") and e0["time_cst"] != "待定"
                    else f"今日关注:{e0['event']}")

    news_head = None
    if news:
        n0 = news[0]
        news_head = {"date": n0.get("date"), "title": n0.get("title"),
                     "impact": n0.get("impact"), "source": n0.get("source")}

    brief = {
        "date": bdate,
        "news_head": news_head,
        "close": round(daily.c[-1], 2),
        "chg_pct": round(bchg, 2),
        "high": round(daily.h[-1], 2),
        "low": round(daily.l[-1], 2),
        "price": round(px, 2),
        "flags": flags,
        "events": ev_near[:2],
        "news": news,
        "text": " · ".join(bits),
    }


    if dir_key.startswith("bear"):
        headline_w = f"中期仍在下行通道,周线站上 {r_dec:,.0f} 才谈得上反转"
        invalidate_w = f"周线收盘站上 {r_dec:,.0f} 并守住两周,看空判断失效"
        bias = "偏空 · 反弹减仓"
    elif dir_key.startswith("bull"):
        headline_w = f"中期结构转强,守住 {s_dec:,.0f} 看向 {r_dec:,.0f}"
        invalidate_w = f"周线收盘跌破 {s_dec:,.0f},看多判断失效"
        bias = "偏多 · 回踩分批"
    else:
        headline_w = f"中期多空僵持,{s_dec:,.0f}–{r_dec:,.0f} 区间内没有胜算"
        invalidate_w = f"周线收于 {r_dec:,.0f} 上方或 {s_dec:,.0f} 下方,区间判断失效"
        bias = "观望,等周线收盘"

    # ---- 昨日变动:技术面读数 + 对三档判断的影响
    # 周线判断周内不变,所以 4 周档位与上一周比;3 月 / 12 月用截至昨日的数据重算一遍再比。
    _, total_cmp, _ = score_frame(w, iw, ctx, monthly=False)
    cmp_dir, _ = direction_of(total_cmp)
    if iw >= 1:
        _, ptotal_cmp, pdet_cmp = score_frame(w, iw - 1, build_ctx(w.dates[iw - 1]), monthly=False)
        pconf_cmp, _, _ = confidence(ptotal_cmp, pdet_cmp)
    else:
        ptotal_cmp, pconf_cmp = total_cmp, conf
    pdir_cmp, _ = direction_of(ptotal_cmp)

    m_prev = Frame(agg(bars[:-1], "month")) if len(bars) > 420 else m
    ipv = len(m_prev.c) - 1
    pctx_m = build_ctx(m_prev.dates[ipv])
    _, mtotal_p, mdet_p = score_frame(m_prev, ipv, pctx_m, monthly=True)
    _, ytotal_p, ydet_p = score_year(m_prev, ipv, pctx_m, stats)
    mdir_p, _ = direction_of(mtotal_p)
    ydir_p, _ = direction_of(ytotal_p)
    mconf_p, _, _ = confidence(mtotal_p, mdet_p)
    yconf_p, _, _ = confidence(ytotal_p, ydet_p)

    week_now = w_all[-1] if w_all else None
    tech = tech_read(daily, week_now, px, {"R": r_dec, "S": s_dec}, TODAY)
    daily_read = None
    if tech:
        judge_now = {"w4": {"label": dir_label, "conf": conf, "key": dir_key},
                     "m3": {"label": mdir, "conf": mconf, "key": mkey},
                     "y1": {"label": ydir, "conf": yconf, "key": ykey}}
        judge_prev = {"w4": {"label": pdir_cmp, "conf": pconf_cmp},
                      "m3": {"label": mdir_p, "conf": mconf_p},
                      "y1": {"label": ydir_p, "conf": yconf_p}}
        judge_changed = {"w4": dir_label != pdir_cmp, "m3": mdir != mdir_p, "y1": ydir != ydir_p}
        daily_read = dict(tech, impact=impact_read(
            judge_now, judge_prev, judge_changed, invalidate_w,
            {"R": r_dec, "S": s_dec}, px, week_now, TODAY))
        cross = parse_cross(raw.get("quotes", {}))
        daily_read["external"] = external_read(cross, FS, tech["stats"]["chg"], ev_near[:1], TODAY)
        daily_read["note"] = load_daily_note(tech["date"], TODAY)
        try:
            np_ = os.path.join(ROOT, "data", "raw", "news.json")
            if os.path.exists(np_):
                daily_read["news"] = (json.load(open(np_, encoding="utf-8")).get("items") or [])[:6]
        except Exception:  # noqa: BLE001
            daily_read["news"] = []

    if mkey.startswith("bear"):
        headline_m = f"月线结构偏空,3 个月内主看 {zone_m[0]:,.0f}–{zone_m[1]:,.0f}"
    elif mkey.startswith("bull"):
        headline_m = f"月线结构偏多,3 个月内主看 {zone_m[0]:,.0f}–{zone_m[1]:,.0f}"
    else:
        headline_m = f"月线结构中性,3 个月内大概率在 {zone_m[0]:,.0f}–{zone_m[1]:,.0f} 消化"

    paths = [
        {"cond": f"周线收盘站上 {r_dec:,.0f}", "then": "中期转强,目标上移至月线级别阻力", "dir": 1},
        {"cond": f"周线收盘跌破 {s_dec:,.0f}", "then": "中期转弱,下看下一档支撑", "dir": -1},
        {"cond": f"周线在 {s_dec:,.0f}–{r_dec:,.0f} 之间来回", "then": "中期区间震荡,等周线收盘做选择", "dir": 0},
    ]

    dim_map = {k: v["score"] for k, v in dims.items()}
    conflict = None
    if dim_map.get("trend", 0) <= -40 and dim_map.get("position", 0) >= 20:
        conflict = ("趋势仍向下,但位置已经偏低(接近超跌区):"
                    "中期方向仍偏空,反弹可以期待,但不构成做多理由——等周线收盘站上 MA13 再谈。")
    elif dim_map.get("trend", 0) >= 40 and dim_map.get("position", 0) <= -20:
        conflict = ("趋势向上,但位置已经偏高:中期方向偏多,追高性价比差,"
                    "更合理的做法是等回踩周线均线。")

    changes = []
    if iw >= 1:
        wk = (w.c[iw] / w.c[iw - 1] - 1) * 100
        changes.append({"k": "本周涨跌", "v": f"{wk:+.2f}%", "dir": 1 if wk > 0 else -1,
                        "note": f"周线收于 {c:,.0f},区间 {w.l[iw]:,.0f}–{w.h[iw]:,.0f}"})
        posn = (c - w.l[iw]) / max(1e-9, w.h[iw] - w.l[iw]) * 100
        changes.append({"k": "周内收盘位置", "v": f"{posn:.0f}%",
                        "dir": 1 if posn > 60 else -1 if posn < 40 else 0,
                        "note": "收在周内高点附近,买盘承接强" if posn > 70
                                else "收在周内低位,卖压仍占优" if posn < 30 else "收在中段,方向未定"})
    if w.rsi[iw] is not None and iw >= 4 and w.rsi[iw - 4] is not None:
        dr = w.rsi[iw] - w.rsi[iw - 4]
        changes.append({"k": "周线 RSI", "v": f"{w.rsi[iw]:.1f}",
                        "dir": 1 if dr > 0 else -1, "note": f"近 4 周 {dr:+.1f}"})
    if w.at(iw, 13) and iw >= 4 and w.ma[13][iw - 4]:
        d13 = (w.at(iw, 13) / w.ma[13][iw - 4] - 1) * 100
        changes.append({"k": "MA13 斜率", "v": f"{d13:+.2f}%", "dir": 1 if d13 > 0 else -1,
                        "note": "中期均线仍在下行,反弹先当修复" if d13 < 0 else "中期均线转上"})
    changes.append({"k": "周线结构", "v": "高点下移" if total < 0 else "高点抬高",
                    "dir": -1 if total < 0 else 1,
                    "note": "未收复 MA13 前,下跌趋势未破坏" if total < 0 else "周线结构改善"})

    def pack(fr, keep, ma_keys):
        start = max(0, len(fr.c) - keep)
        idx = range(start, len(fr.c))

        def a(arr):
            return [None if arr[j] is None else round(arr[j], 2) for j in idx]

        return {"dates": [fr.dates[j] for j in idx],
                "candles": [[fr.o[j], fr.c[j], fr.l[j], fr.h[j]] for j in idx],
                "ma": {str(k): a(fr.ma[k]) for k in ma_keys},
                "bollUp": a(fr.bu), "bollLow": a(fr.bl), "bollMid": a(fr.bm),
                "macd": a(fr.macd), "macdSig": a(fr.sig), "macdHist": a(fr.hist),
                "rsi": a(fr.rsi)}

    chart = {
        "weekly": pack(Frame(w_all), 260, [4, 13, 26, 52]),
        "monthly": pack(Frame(m_all), 120, [3, 6, 12]),
        "daily": pack(daily, 400, [20, 60, 120, 250]),
    }

    def review_weekly():
        rows = []
        for j in range(max(60, iw - 60), iw + 1):
            _, t, _ = score_frame(w, j, build_ctx(w.dates[j]), monthly=False)
            lab, key = direction_of(t)
            fwd = (w.c[j + 4] / w.c[j] - 1) * 100 if j + 4 < len(w.c) else None
            hit = None
            if fwd is not None:
                hit = (fwd > 0 if key.startswith("bull") else fwd < 0 if key.startswith("bear")
                       else abs(fwd) < 4.0)
            rows.append({"date": w.dates[j], "call": lab, "key": key, "score": t,
                         "fwd": None if fwd is None else round(fwd, 2), "hit": hit})
        done = [r for r in rows if r["hit"] is not None]
        hits = sum(1 for r in done if r["hit"])
        bear = [r["fwd"] for r in done if r["key"].startswith("bear")]
        bull = [r["fwd"] for r in done if r["key"].startswith("bull")]
        return {"n": len(done), "hits": hits,
                "winrate": round(hits / len(done) * 100, 1) if done else None,
                "winrate12": round(sum(1 for r in done[-12:] if r["hit"]) / max(1, len(done[-12:])) * 100, 1) if done else None,
                "avg_bear": round(sum(bear) / len(bear), 2) if bear else None,
                "avg_bull": round(sum(bull) / len(bull), 2) if bull else None,
                "rows": rows[-12:],
                "method": "按周回算:每周只用当时可见的周线数据,与之后 4 周涨跌对比"}

    def review_monthly():
        rows = []
        for j in range(max(24, im - 40), im + 1):
            _, t, _ = score_frame(m, j, build_ctx(m.dates[j]), monthly=True)
            lab, key = direction_of(t)
            fwd = (m.c[j + 3] / m.c[j] - 1) * 100 if j + 3 < len(m.c) else None
            hit = None
            if fwd is not None:
                hit = (fwd > 0 if key.startswith("bull") else fwd < 0 if key.startswith("bear")
                       else abs(fwd) < 8.0)
            rows.append({"date": m.dates[j], "call": lab, "key": key, "score": t,
                         "fwd": None if fwd is None else round(fwd, 2), "hit": hit})
        done = [r for r in rows if r["hit"] is not None]
        hits = sum(1 for r in done if r["hit"])
        return {"n": len(done), "hits": hits,
                "winrate": round(hits / len(done) * 100, 1) if done else None,
                "rows": rows[-8:],
                "method": "按月回算:每月只用当时可见的月线数据,与之后 3 个月涨跌对比"}

    rw, rm = review_weekly(), review_monthly()

    def chg(n):
        return round((c / w.c[max(0, iw - n)] - 1) * 100, 2)

    ytd = next((b["c"] for b in bars if b["date"][:4] == TODAY[:4]), None)
    ath = max(bars, key=lambda b: b["c"])
    ranges = [
        {"k": "本周", "v": round((w.c[iw] / w.c[iw - 1] - 1) * 100, 2) if iw >= 1 else None},
        {"k": "本月", "v": round((c / m.c[im - 1] - 1) * 100, 2) if im >= 1 else None},
        {"k": "本季", "v": chg(13)},
        {"k": "今年", "v": round((c / ytd - 1) * 100, 2) if ytd else None},
        {"k": "距高点", "v": round((c / ath["c"] - 1) * 100, 2)},
    ]

    def fx(v, nd=2):
        return "—" if v is None else f"{v:.{nd}f}"

    ry = ctx.get("real_yield") or {}
    dgs = mblock("DGS10", asof_date) or {}
    cur = mblock("T10Y2Y", asof_date) or {}
    macro = [
        {"name": "10Y 实际利率", "value": fx(ry.get("last")), "unit": "%",
         "chg": f"{ry.get('chg60', 0):+.2f}pp" if ry else "—", "span": "60日",
         "read": "中期最重要的压制/支撑变量"},
        {"name": "美元指数", "value": fx((q.get("dxy") or {}).get("last")), "unit": "",
         "chg": f"{(ctx.get('dxy') or {}).get('chg60', 0):+.2f}%" if ctx.get("dxy") else "—",
         "span": "60日", "read": "与金价中长期负相关"},
        {"name": "10Y 名义收益率", "value": fx(dgs.get("last")), "unit": "%",
         "chg": f"{dgs.get('chg60', 0):+.2f}pp", "span": "60日", "read": "收益率上行抬高持金成本"},
        {"name": "10Y 通胀预期", "value": fx((ctx.get("infl") or {}).get("last")), "unit": "%",
         "chg": f"{(ctx.get('infl') or {}).get('chg60', 0):+.2f}pp", "span": "60日",
         "read": "抬升时中长期利多黄金"},
        {"name": "10Y-2Y 利差", "value": fx(cur.get("last")), "unit": "pp",
         "chg": f"{cur.get('chg60', 0):+.2f}pp", "span": "60日", "read": "曲线形态反映增长与政策预期"},
        {"name": "VIX", "value": fx((ctx.get("vix") or {}).get("last")), "unit": "",
         "chg": f"{(ctx.get('vix') or {}).get('chg60', 0):+.1f}", "span": "60日", "read": "避险情绪的中期水位"},
        {"name": "金银比", "value": fx((ctx.get("gsr") or {}).get("last"), 1), "unit": "",
         "chg": f"{(ctx.get('gsr') or {}).get('chg60', 0):+.1f}", "span": "60日",
         "read": "比值走低说明资金更偏好风险资产"},
        {"name": "沪伦价差", "value": "—", "unit": "%", "chg": "—", "span": "实时",
         "read": "国内实物需求温度计"},
    ]
    usdcny = q.get("usdcny") or 6.65
    if q.get("autd") and q.get("xau"):
        fair = q["xau"]["last"] * usdcny / 31.1035
        prem = (q["autd"]["last"] / fair - 1) * 100
        macro[-1]["value"] = fx(prem)
        macro[-1]["chg"] = f"{prem:+.2f}%"

    upcoming = sorted([e for e in outlook.get("calendar", []) if str(e.get("date", "")) >= TODAY],
                      key=lambda e: (e.get("date", ""), e.get("time_cst", "")))
    key_ev = [e for e in upcoming if (e.get("importance") or 0) >= 4]
    next_event = (key_ev or upcoming or [None])[0]

    p_bull = max(10, min(70, round(45 + total * 0.35)))
    p_bear = max(10, min(70, round(45 - total * 0.35)))
    scenarios = [
        {"name": "乐观(中期反转)", "prob": p_bull,
         "trigger": f"周线收盘站上 {r_dec:,.0f} 且实际利率回落",
         "target": f"{min(zone_m[1], r1 * 1.08):,.0f}–{zone_m[1]:,.0f}",
         "action": "周线确认后右侧加仓,不追日线反弹"},
        {"name": "中性(区间消化)", "prob": max(10, 100 - p_bull - p_bear),
         "trigger": f"{s_dec:,.0f}–{r_dec:,.0f} 之间来回 4 周以上",
         "target": f"{s_dec:,.0f}–{r_dec:,.0f}", "action": "区间内不追单边,等周线收盘"},
        {"name": "悲观(二次探底)", "prob": p_bear,
         "trigger": f"周线收盘跌破 {s_dec:,.0f}",
         "target": f"{zone_m[0]:,.0f}–{s_dec:,.0f}", "action": "中期转弱,反弹至周线均线减仓"},
    ]

    # ---------------- 参与方资金 + 归因 + 本轮复盘
    LOT_T = 0.00311035  # 1 手 COMEX 黄金 = 100 盎司 ≈ 3.11 公斤
    cot = []
    cot_path = os.path.join(ROOT, "data", "raw", "cot.json")
    if os.path.exists(cot_path):
        try:
            cot = json.load(open(cot_path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cot = []

    cot_by_week = {}
    for r in cot:
        yy, mm_, dd = (int(x) for x in r["date"].split("-"))
        iso = datetime(yy, mm_, dd).isocalendar()
        cot_by_week[(iso[0], iso[1])] = r

    frows, prev_mm = [], None
    for k in range(1, len(w_all)):
        b, prevb = w_all[k], w_all[k - 1]
        cN = cot_by_week.get(b["key"])
        if cN is None:
            continue
        ry_now, ry_prev = asof(FS["DFII10"], b["date"]), asof(FS["DFII10"], prevb["date"])
        dx_now, dx_prev = asof(FS["DTWEXBGS"], b["date"]), asof(FS["DTWEXBGS"], prevb["date"])
        if None in (ry_now, ry_prev, dx_now, dx_prev):
            prev_mm = cN["mm_net"]
            continue
        frows.append({
            "date": b["date"], "close": b["c"],
            "ret": (b["c"] / prevb["c"] - 1) * 100,
            "d_real": ry_now - ry_prev, "d_dxy": (dx_now / dx_prev - 1) * 100,
            "d_mm": None if prev_mm is None else (cN["mm_net"] - prev_mm) * LOT_T,
            "real": ry_now, "dxy": dx_now, "mm_net": cN["mm_net"], "oi": cN["oi"],
        })
        prev_mm = cN["mm_net"]

    beta, r2, nfit = at.fit_factors(frows[-104:], keys=("d_real", "d_dxy"))
    ATTR_KEYS = {"d_real": "实际利率", "d_dxy": "美元指数", "d_mm": "投机持仓"}
    attribution = {
        "r2": None if r2 is None else round(r2 * 100, 1),
        "n": nfit,
        "beta": None if not beta else {"const": round(beta[0], 2),
                                       "real": round(beta[1], 2),
                                       "dxy": round(beta[2], 3)},
        "note": "近两年周频回归:金价周涨跌 ~ 实际利率变化 + 美元变化。R² 只有 17%,说明大部分波动来自资金与事件,不宜把宏观当唯一原因。",
    }

    def period_stats(seg):
        s0, s1 = seg[0], seg[-1]
        ret = (s1["close"] / s0["close"] - 1) * 100
        delta = {"d_real": s1["real"] - s0["real"],
                 "d_dxy": (s1["dxy"] / s0["dxy"] - 1) * 100}
        flow_t = (s1["mm_net"] - s0["mm_net"]) * LOT_T
        pairs = at.attribute(beta, delta, keys=("d_real", "d_dxy")) if beta else []
        contrib = [{"key": k, "name": ATTR_KEYS[k], "value": round(v, 2)} for k, v in pairs]
        explained = sum(x["value"] for x in contrib)
        closes = [x["close"] for x in seg]
        peak, mdd = -1e9, 0.0
        for x in closes:
            peak = max(peak, x)
            mdd = min(mdd, x / peak - 1)
        return {"start": s0["date"], "end": s1["date"], "ret": round(ret, 2),
                "delta": {k: round(v, 3) for k, v in delta.items()},
                "flow_t": round(flow_t, 1),
                "contrib": contrib, "explained": round(explained, 2),
                "residual": round(ret - explained, 2),
                "hi": round(max(closes)), "lo": round(min(closes)),
                "mdd": round(mdd * 100, 1)}

    # 各周期的起点(用于"当时怎么判断")
    def call_at(date_str):
        j = None
        for k in range(len(w.dates)):
            if w.dates[k] >= date_str:
                j = k
                break
        if j is None or j >= len(w.c):
            return None
        _, t, _ = score_frame(w, j, build_ctx(w.dates[j]))
        lab, key = direction_of(t)
        return {"date": w.dates[j], "call": lab, "key": key, "score": t}

    def period_hits(start_str):
        hits = tot = 0
        for j in range(len(w.c)):
            if w.dates[j] < start_str or j + 4 >= len(w.c):
                continue
            _, t, _ = score_frame(w, j, build_ctx(w.dates[j]))
            lab, key = direction_of(t)
            fwd = (w.c[j + 4] / w.c[j] - 1) * 100
            hit = (fwd > 0 if key.startswith("bull") else fwd < 0 if key.startswith("bear")
                   else abs(fwd) < 4.0)
            hits += 1 if hit else 0
            tot += 1
        return (hits, tot)

    # ---- 人工维护的资金数据(央行 / ETF / 实物消费)
    manual_items = []
    fl_path = os.path.join(CONTENT, "flows.json")
    if os.path.exists(fl_path):
        try:
            manual_items = json.load(open(fl_path, encoding="utf-8")).get("items", [])
        except Exception:  # noqa: BLE001
            manual_items = []

    def make_month(ym):
        seg = [x for x in frows if x["date"][:7] == ym]
        if len(seg) < 2:
            return None
        st = period_stats(seg)
        # 价格与区间用完整周线(含最新一周),不能用 CFTC 覆盖到的周,否则会漏掉月末
        wseg = [x for x in w_all if x["date"][:7] == ym]
        if wseg:
            prev_rows = [x for x in w_all if x["date"] < ym + "-01"]
            base = prev_rows[-1]["c"] if prev_rows else wseg[0]["o"]
            closes = [x["c"] for x in wseg]
            peak, mdd = -1e9, 0.0
            for x in closes:
                peak = max(peak, x)
                mdd = min(mdd, x / peak - 1)
            st["ret"] = round((wseg[-1]["c"] / base - 1) * 100, 2)
            st["hi"] = round(max(x["h"] for x in wseg))
            st["lo"] = round(min(x["l"] for x in wseg))
            st["mdd"] = round(mdd * 100, 1)
            st["start"] = wseg[0]["date"]
            st["end"] = wseg[-1]["date"]
            st["explained"] = round(sum(c["value"] for c in st["contrib"]), 2)
            st["residual"] = round(st["ret"] - st["explained"], 2)
        label = f"{int(ym[5:])}月" + ("(至今)" if ym == TODAY[:7] else "")
        drivers_in = [d for d in outlook.get("drivers", []) if str(d.get("date", ""))[:7] == ym]
        drivers_in.sort(key=lambda d: d.get("date", ""), reverse=True)
        fresh = [it for it in manual_items if str(it.get("asof", ""))[:7] == ym]
        c0 = call_at(st["start"])
        hits, tot = period_hits(st["start"])
        parts = []
        for c in st["contrib"]:
            if c["key"] == "d_real":
                parts.append(f"实际利率 {st['delta']['d_real']:+.2f}pp → {c['value']:+.1f}pp")
            elif c["key"] == "d_dxy":
                parts.append(f"美元 {st['delta']['d_dxy']:+.1f}% → {c['value']:+.1f}pp")
        concl = (f"{label}{st['ret']:+.1f}%:" + "、".join(parts)
                 + f",模型解释 {st['explained']:+.1f}pp(R² {attribution['r2']}%),"
                 + f"其余 {st['residual']:+.1f}pp 归因于资金与事件;"
                 + f"当月管理基金净多 {st['flow_t']:+.0f} 吨。")
        if fresh:
            concl += " 当月更新的官方数据:" + "、".join(
                f"{it.get('who')} {it.get('value')}{it.get('unit', '')}({it.get('period')})"
                for it in fresh) + "。"
        else:
            concl += " 当月没有新的央行/ETF/消费数据(季度口径,等下次发布)。"
        if c0:
            concl += (f" 月初判断为{c0['call']},当月周度方向命中 {hits}/{tot}。"
                      if tot else f" 月初判断为{c0['call']},当月样本还不足以评估(需等 4 周后)。")
        return dict(st, ym=ym, label=label, drivers=drivers_in[:5], fresh=fresh,
                    call0=c0, hits=hits, total=tot, conclusion=concl)

    monthly = []
    for ym in sorted({x["date"][:7] for x in frows}, reverse=True)[:8]:
        mth = make_month(ym)
        if mth:
            monthly.append(mth)

    # ---- 数据新鲜度:每月核对所有数据源有没有最新值
    checks = []

    def add_check(name, asof, freq, max_age, auto=False, note=""):
        age = None
        try:
            age = (datetime.strptime(TODAY, "%Y-%m-%d")
                   - datetime.strptime(str(asof), "%Y-%m-%d")).days
        except Exception:  # noqa: BLE001
            pass
        checks.append({"name": name, "asof": asof, "freq": freq, "age": age,
                       "limit": max_age, "auto": auto, "note": note,
                       "status": "ok" if (age is not None and age <= max_age) else "due"})

    if cot:
        add_check("CFTC 投机持仓", cot[-1]["date"], "周度", 12, True)
    for it in manual_items:
        limit = {"日度": 5, "周度": 10, "月度": 45, "季度": 130}.get(it.get("freq"), 60)
        add_check(f"{it.get('who')} · {it.get('metric')}", it.get("asof"),
                  it.get("freq", ""), limit, False, it.get("period", ""))

    # 参与方资金表
    participants = []
    if len(cot) >= 2:
        last, prevr = cot[-1], cot[-2]
        chg = last["mm_net"] - prevr["mm_net"]
        chg4 = last["mm_net"] - cot[-5]["mm_net"] if len(cot) >= 5 else None
        participants.append({
            "who": "投机资金(管理基金)", "metric": "净多变化",
            "amount": f"{chg:+,} 手 / {chg * LOT_T:+.1f} 吨",
            "period": f"{last['date']} 当周", "freq": "周度", "lag": "约 3 天",
            "dir": "buy" if chg > 0 else "sell", "auto": True,
            "source": "CFTC 分类持仓报告",
            "detail": (f"净多 {last['mm_net']:,} 手(≈{last['mm_net'] * LOT_T:.0f} 吨),"
                       f"占总持仓 {last['mm_net'] / last['oi'] * 100:.1f}%;"
                       + (f"近 4 周 {chg4 * LOT_T:+.1f} 吨。" if chg4 is not None else "")
                       + f" 总持仓 {last['oi']:,} 手。"),
        })
    if True:
        for it in manual_items:
            participants.append({
                "who": it.get("who"), "metric": it.get("metric"),
                "amount": f"{it.get('value'):,.1f} {it.get('unit', '')}".strip(),
                "period": it.get("period"), "freq": it.get("freq"), "lag": it.get("lag"),
                "dir": it.get("dir", "flat"), "auto": False,
                "source": it.get("source"), "url": it.get("url"),
                "detail": it.get("detail", ""),
            })

    payload = {
        "mode": "weekly",
        "generated_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
        "today": TODAY,
        "quote_date": (q.get("xau") or {}).get("date") or w_all[-1]["date"],
        "asof": {"week_end": asof_date, "week": f"{ws} ~ {we}", "next_week": f"{nws} ~ {nwe}",
                 "macro": ry.get("asof", "—") if ry else "—", "partial_week": partial},
        "market": {
            "xau": {"last": (q.get("xau") or {}).get("last") or c,
                    "high": (q.get("xau") or {}).get("high"),
                    "low": (q.get("xau") or {}).get("low"),
                    "prev": (q.get("xau") or {}).get("prev")},
            "gc": q.get("gc"), "xag": q.get("xag"), "autd": q.get("autd"),
            "usdcny": usdcny, "dxy": q.get("dxy"),
        },
        "tracking": {
            "price": (q.get("xau") or {}).get("last") or c,
            "vs_r1": round(((q.get("xau") or {}).get("last") or c) / r_dec * 100 - 100, 2),
            "vs_s1": round(((q.get("xau") or {}).get("last") or c) / s_dec * 100 - 100, 2),
            "this_week": ({"o": cur_week["o"], "h": cur_week["h"], "l": cur_week["l"],
                           "c": cur_week["c"], "start": bounds(cur_week["date"])[0]}
                          if cur_week else None),
        },
        "ranges": ranges,
        "ath": {"price": ath["c"], "date": ath["date"],
                "dd": round((c / ath["c"] - 1) * 100, 2),
                "hi52": max(b["h"] for b in w_all[-52:]),
                "lo52": min(b["l"] for b in w_all[-52:])},
        "structure": {
            "weekly": {"dir": "up" if total > 8 else "down" if total < -8 else "flat",
                       "label": dir_label, "score": total,
                       "ma": [{"n": f"MA{k}", "v": round(w.at(iw, k)) if w.at(iw, k) else None}
                              for k in (4, 13, 26, 52)]},
            "monthly": {"dir": "up" if mtotal > 8 else "down" if mtotal < -8 else "flat",
                        "label": mdir, "score": mtotal,
                        "ma": [{"n": f"MA{k}", "v": round(m.at(im, k)) if m.at(im, k) else None}
                               for k in (3, 6, 12)]},
        },
        "levels": levels,
        "decision": {"R": round(r_dec, 0), "S": round(s_dec, 0)},
        "patterns": patterns,
        "indicators": {
            "weekly": {"rsi": round(w.rsi[iw], 1), "atr": round(atr), "atr_pct": round(atr / c * 100, 2),
                       "macd": round(w.macd[iw], 1), "hist": round(w.hist[iw], 1)},
            "monthly": {"rsi": round(m.rsi[im], 1), "hist": round(m.hist[im], 1)},
        },
        "scores": {"total": total, "label": dir_label, "key": dir_key, "confidence": conf,
                   "dims": [dims[k] for k in DIM_W], "agree": agree, "active": active,
                   "horizon": "未来 4 周"},
        "scores_monthly": {"total": mtotal, "label": mdir, "key": mkey, "confidence": mconf,
                           "dims": [mdims[k] for k in DIM_M], "agree": magree, "active": mactive,
                           "horizon": "未来 3 个月"},
        "scores_year": {"total": ytotal, "label": ydir, "key": ykey, "confidence": yconf,
                        "dims": [ydims[k] for k in ("trend", "momentum", "position", "macro")],
                        "agree": yagree, "active": yactive, "horizon": "未来 12 个月"},
        "year": {"stats": stats, "pivot": {k: round(v) for k, v in piv.items()},
                 "target": zone_y, "headline": headline_y,
                 "priors": {"year": py["key"][0] if py else None, "high": round(yH), "low": round(yL),
                            "close": round(yC)}},
        "verdict": {
            "w4": {"direction": dir_label, "key": dir_key, "confidence": conf,
                   "headline": headline_w, "target": zone_w, "invalidate": invalidate_w, "paths": paths},
            "m3": {"direction": mdir, "key": mkey, "confidence": mconf, "headline": headline_m,
                   "target": zone_m,
                   "invalidate": f"月线收盘站上 {zone_m[1]:,.0f} 或跌破 {zone_m[0]:,.0f},该判断失效"},
            "y1": {"direction": ydir, "key": ykey, "confidence": yconf, "headline": headline_y,
                   "target": zone_y,
                   "invalidate": f"年度枢轴 {piv['P']:,.0f} 被有效站上/跌破,该判断失效"},
            "bias": bias,
            "one_line": (f"{asof_date} 周线 | 4周{dir_label} {conf}% | 3月{mdir} {mconf}% "
                         f"| 12月{ydir} {yconf}%"),
        },
        "week_change": changes,
        "conflict": conflict,
        "brief": brief,
        "daily_read": daily_read,
        "participants": participants,
        "attribution": attribution,
        "monthly": monthly,
        "checks": checks,
        "chart": chart,
        "review": {"weekly": rw, "monthly": rm},
        "macro": macro,
        "next_event": next_event,
        "outlook": dict(outlook, scenarios=scenarios),
        "disclaimer": ("本页为个人研究记录,指标与结论由公开数据按固定规则自动生成,不构成任何投资建议。"
                       "周线判断每周定格一次,周内只做跟踪;免费行情存在延迟,请以交易平台报价为准。"),
        "sources": raw.get("sources", {}),
        "warn": ("部分数据源抓取失败,已回退缓存:" + ", ".join(raw.get("degraded") or []))
                if raw.get("degraded") else None,
    }

    os.makedirs(OUTDIR, exist_ok=True)
    os.makedirs(os.path.join(OUTDIR, "daily"), exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    for path in (os.path.join(OUTDIR, "latest.json"),
                 os.path.join(OUTDIR, "daily", f"{asof_date}.json")):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    idx_path = os.path.join(OUTDIR, "index.json")
    arch = []
    if os.path.exists(idx_path):
        try:
            arch = json.load(open(idx_path, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            arch = []
    arch = [a for a in arch if a.get("date") != asof_date]
    arch.append({"date": asof_date, "close": round(c, 2), "pct": ranges[0]["v"],
                 "call": dir_label, "key": dir_key, "conf": conf, "headline": headline_w})
    arch.sort(key=lambda a: a["date"], reverse=True)
    json.dump(arch, open(idx_path, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    # 每月 1 号推送:上个月完整复盘
    prev_ym = (datetime.strptime(TODAY, "%Y-%m-%d").replace(day=1)
               - timedelta(days=1)).strftime("%Y-%m")
    prev_review = next((m for m in monthly if m.get("ym") == prev_ym), None)
    monthly_msg = None
    if prev_review:
        m = prev_review
        attr = "、".join(f"{c['name']} {c['value']:+.1f}pp" for c in m["contrib"])
        call_txt = (f"月初判断{m['call0']['call']},周度命中 {m['hits']}/{m['total']}"
                    if m.get("call0") and m.get("total") else "月初判断见页面")
        monthly_msg = {
            "title": f"黄金月报 {m['ym']}",
            "body": (f"{m['label']} {m['ret']:+.1f}% | 区间 {m['lo']:,.0f}–{m['hi']:,.0f} | 月内回撤 {m['mdd']:.1f}%\n"
                     f"归因:{attr},模型合计 {m['explained']:+.1f}pp,其余 {m['residual']:+.1f}pp 为资金/事件\n"
                     f"管理基金净多 {m['flow_t']:+.0f} 吨;{call_txt}"),
        }

    alert = None
    big_ev = [e for e in ev_near if int(e.get("importance") or 0) >= 4]
    parts = []
    if flags:
        parts.append("flags:" + ",".join(sorted(set(flags))))
    if big_ev:
        parts.append("event:%s:%s" % (big_ev[0].get("date"), big_ev[0]["event"][:24]))
    if parts:
        alert = {"key": "|".join(parts),
                 "title": f"黄金异动 {TODAY[5:]}",
                 "body": "⚠️ " + brief["text"] + f"\n4 周判断:{dir_label}({conf}%)"}

    flow_line = ""
    if participants and participants[0].get("auto"):
        flow_line = f"\n资金:投机净多 {participants[0]['amount'].split('/')[-1].strip()}({participants[0]['period']})"

    # 模型叙事里的推送文案(daily_note.push),没有就用规则文案兜底
    mpush = ((daily_read or {}).get("note") or {}).get("push") or {}
    m_brief = (mpush.get("brief") or "").strip()
    m_weekly = (mpush.get("weekly") or "").strip()

    weekly_body = (f"4周 {dir_label} {conf}% | 3月 {mdir} {mconf}% | 12月 {ydir} {yconf}%\n"
                   f"周线决策位 阻力 {r_dec:,.0f} / 支撑 {s_dec:,.0f}\n{headline_w}" + flow_line)
    if m_weekly:
        weekly_body = (m_weekly + f"\n4周 {dir_label} {conf}% | 3月 {mdir} {mconf}% "
                       f"| 12月 {ydir} {yconf}%" + flow_line)
    news_line = ""
    if news_head:
        tag = {"bull": "利多", "bear": "利空"}.get(news_head.get("impact"), "中性")
        news_line = f"\n要闻({news_head['date'][5:]}·{tag}):{news_head['title']}"
    if m_brief:
        tail = f"关键位 R {r_dec:,.0f} / S {s_dec:,.0f}"
        if dir_label not in m_brief:
            tail += f" · 4周 {dir_label} {conf}%"
        daily_body = m_brief + "\n" + tail + news_line
    else:
        daily_body = (brief["text"] + news_line + flow_line
                      + f"\n4 周判断:{dir_label}({conf}%,周内不变)"
                      + f"\n目标区间 {zone_w[0]:,.0f}–{zone_w[1]:,.0f}")

    json.dump({
        "title": f"黄金周报 {asof_date[5:]}",
        "url": os.environ.get("SITE_URL", ""),
        "weekly": {"title": f"黄金周报 {asof_date[5:]}", "body": weekly_body},
        "daily": {"title": f"黄金简报 {TODAY[5:]}", "body": daily_body},
        "monthly": monthly_msg,
        "alert": alert,
        "alert_state": os.path.join(ROOT, "data", "push_state.json"),
    }, open(os.path.join(ROOT, "data", "push.json"), "w", encoding="utf-8"),
        ensure_ascii=False, indent=1)

    print(f"asof={asof_date} close={c:.2f} | 4周={dir_label}({total}) {conf}% "
          f"| 3月={mdir}({mtotal}) {mconf}% | R1={r1:.0f} S1={s1:.0f} "
          f"| win_w={rw['winrate']}%({rw['hits']}/{rw['n']}) win_m={rm['winrate']}%")
    print(f"wrote latest.json ({len(text)/1024:.0f} KB)")


if __name__ == "__main__":
    main()
