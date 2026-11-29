"""最小二乘与因子归因(纯标准库)。

用途:把一段时间的金价涨跌,拆成"实际利率 / 美元 / 投机持仓"三块的贡献 + 残差。
只是统计归因,不是因果识别;R² 会打在页面上,低 R² 就别太当真。
"""
from __future__ import annotations


def solve(a, b):
    """高斯消元解 a x = b。"""
    n = len(a)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        pv = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= pv
        for r in range(n):
            if r == col:
                continue
            f = m[r][col]
            if f == 0:
                continue
            for j in range(col, n + 1):
                m[r][j] -= f * m[col][j]
    return [m[i][n] for i in range(n)]


def ols(y, X):
    """X 每行含截距。返回 (beta, r2, n)。"""
    n = len(y)
    if n < 8:
        return None, None, n
    k = len(X[0])
    xtx = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    xty = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    beta = solve(xtx, xty)
    if beta is None:
        return None, None, n
    yhat = [sum(beta[a] * X[i][a] for a in range(k)) for i in range(n)]
    ybar = sum(y) / n
    ss_res = sum((y[i] - yhat[i]) ** 2 for i in range(n))
    ss_tot = sum((v - ybar) ** 2 for v in y) or 1e-12
    return beta, max(0.0, 1 - ss_res / ss_tot), n


def fit_factors(rows, keys=("d_real", "d_dxy", "d_mm")):
    """rows: [{ret, d_real, d_dxy, d_mm, date}] → (beta, r2, n)。"""
    ys, xs = [], []
    for r in rows:
        if any(r.get(k) is None for k in keys) or r.get("ret") is None:
            continue
        ys.append(r["ret"])
        xs.append([1.0] + [r[k] for k in keys])
    beta, r2, n = ols(ys, xs)
    return beta, r2, n


def attribute(beta, delta, keys=("d_real", "d_dxy", "d_mm")):
    """beta=[const,b1,b2,b3],delta={d_real,d_dxy,d_mm} → [(key, contribution)]。"""
    if not beta:
        return []
    out = []
    for i, k in enumerate(keys):
        v = delta.get(k)
        if v is None:
            continue
        out.append((k, beta[i + 1] * v))
    return out
