"""纯标准库技术指标库(无第三方依赖,可在 GitHub Actions 直接跑)。

所有指标都是"因果"的:第 i 个值只依赖 <= i 的数据,
因此对全序列计算后再切片,等价于用截断数据重新计算 —— 复盘/回测可以复用。
"""
from __future__ import annotations

import math


def sma(vals, n):
    out = [None] * len(vals)
    run = 0.0
    for i, v in enumerate(vals):
        run += v
        if i >= n:
            run -= vals[i - n]
        if i >= n - 1:
            out[i] = run / n
    return out


def ema(vals, n):
    out = [None] * len(vals)
    if not vals:
        return out
    k = 2.0 / (n + 1)
    prev = vals[0]
    out[0] = prev
    for i in range(1, len(vals)):
        prev = vals[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes, n=14):
    """Wilder RSI。"""
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains, losses = 0.0, 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    ag, al = gains / n, losses / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0.0)) / n
        al = (al * (n - 1) + max(-d, 0.0)) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def macd(closes, fast=12, slow=26, signal=9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [None if (a is None or b is None) else a - b for a, b in zip(ef, es)]
    base = [x for x in line if x is not None]
    sig_tail = ema(base, signal) if base else []
    sig = [None] * len(line)
    j = 0
    for i, v in enumerate(line):
        if v is not None:
            sig[i] = sig_tail[j]
            j += 1
    hist = [None if (a is None or b is None) else a - b for a, b in zip(line, sig)]
    return line, sig, hist


def boll(closes, n=20, k=2.0):
    mid = sma(closes, n)
    up, low = [None] * len(closes), [None] * len(closes)
    for i in range(len(closes)):
        if mid[i] is None:
            continue
        win = closes[i - n + 1: i + 1]
        m = mid[i]
        sd = math.sqrt(sum((x - m) ** 2 for x in win) / n)
        up[i], low[i] = m + k * sd, m - k * sd
    return mid, up, low


def atr(highs, lows, closes, n=14):
    trs = [None] * len(closes)
    for i in range(len(closes)):
        if i == 0:
            trs[i] = highs[i] - lows[i]
        else:
            trs[i] = max(highs[i] - lows[i],
                         abs(highs[i] - closes[i - 1]),
                         abs(lows[i] - closes[i - 1]))
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    prev = sum(trs[1: n + 1]) / n
    out[n] = prev
    for i in range(n + 1, len(trs)):
        prev = (prev * (n - 1) + trs[i]) / n
        out[i] = prev
    return out


def swing_points(highs, lows, k=3, lookback=260):
    """分形摆动高低点:k 根左右都更低的 high 记为摆动高点。"""
    pts = []
    n = len(highs)
    start = max(k, n - lookback)
    for i in range(start, n - k):
        w_h = highs[i - k: i + k + 1]
        w_l = lows[i - k: i + k + 1]
        if highs[i] == max(w_h):
            pts.append({"i": i, "p": highs[i], "kind": "H"})
        elif lows[i] == min(w_l):
            pts.append({"i": i, "p": lows[i], "kind": "L"})
    return pts


def cluster(cands, tol):
    """把相近价位合并成"带",返回 {price, touches, kinds, sources, last_i}。"""
    if not cands:
        return []
    cands = sorted(cands, key=lambda c: c["p"])
    groups, cur = [], [cands[0]]
    for c in cands[1:]:
        # 以"簇中心"而不是"上一个点"判断距离,避免链式合并把整段区间吞成一个价位
        center = sum(x["p"] for x in cur) / len(cur)
        if c["p"] - center <= tol:
            cur.append(c)
        else:
            groups.append(cur)
            cur = [c]
    groups.append(cur)
    out = []
    for g in groups:
        wsum = sum(1.0 for _ in g)
        price = sum(c["p"] for c in g) / wsum
        out.append({
            "price": price,
            "members": g,
            "touches": len(g),
            "sources": sorted({c.get("src", "") for c in g if c.get("src")}),
            "last_i": max(c.get("i", 0) for c in g),
            "volume": sum(c.get("v", 0.0) for c in g),
        })
    return out


def linreg(vals):
    """简单线性回归,返回 (斜率, 截距)。"""
    n = len(vals)
    if n < 2:
        return 0.0, (vals[0] if vals else 0.0)
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(vals) / n
    den = sum((x - mx) ** 2 for x in xs) or 1e-9
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, vals)) / den
    return slope, my - slope * mx


def pct(a, b):
    if not b:
        return None
    return (a - b) / b * 100.0


def safe(x, nd=2):
    if x is None:
        return None
    return round(x, nd)
