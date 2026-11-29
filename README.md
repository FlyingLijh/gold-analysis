# 黄金日报 · 每日研判网页

每天早上 6:50 自动抓数据、算指标、生成研判、部署网页,并把链接推到 iPhone(Bark)。

- 一页看完:XAU/USD 现价 → 今日结论 → 技术图表 → 关键价位 → 五维打分 → 宏观与资金面 → **前瞻与推演** → 复盘胜率
- 判断可验证:每天给方向、价位、触发条件、失效条件,次日自动复盘并公开胜率
- 推测与事实分开:前瞻栏目里「机构观点」「未证实推测」单独分区,传闻标可信度与验证方式

---

## 一、本地跑一遍

```bash
cd "Gold Analysis"

python3 scripts/fetch_data.py     # 抓新浪财经 + FRED(免费、无需 key),约 3MB 原始数据
python3 scripts/analyze.py        # 算指标、生成 site/data/latest.json
python3 -m http.server -d site 8000   # 打开 http://127.0.0.1:8000
```

只依赖 Python 标准库,不需要 pip install、不需要 Node。

## 二、搬到 GitHub Pages(推荐,永久在线、不用开机)

1. 新建仓库(例如 `gold-daily`),把本目录推上去:
   ```bash
   git init && git add . && git commit -m "init"
   git remote add origin git@github.com:<你的账号>/gold-daily.git
   git push -u origin main
   ```
2. 仓库 **Settings → Pages → Source: GitHub Actions**。
3. 仓库 **Settings → Secrets and variables → Actions**
   - `Secrets`:新增 `BARK_KEY` = 你的 Bark 设备 key
   - `Variables`(可选):`SITE_URL` = `https://<账号>.github.io/gold-daily/`(不填会自动拼)
4. 到 **Actions → 黄金日报·每日生成 → Run workflow** 手动跑一次,确认页面和推送都通。
5. 之后每天 22:50 UTC(北京 06:50)自动跑。

### 拿 Bark key(iPhone)

App Store 装 **Bark** → 打开 App,首页那串 `https://api.day.app/xxxxxxxx/...` 里的 `xxxxxxxx` 就是 key(也可以点“复制”)。推送只在本机与 Bark 服务器之间,不需要注册。

> 为什么是 06:50:纽约金市 05:00 北京时间收盘,此时当日 K 线完整,你起床就能看到结论。GitHub 定时任务偶尔会延迟 5–20 分钟,属正常。

## 三、每天自动做的事

```
06:50 抓行情/宏观 → 算指标与价位 → 五维打分 → 写 site/data/daily/<日期>.json
      → 部署 Pages → Bark 推送摘要+链接
      → 提交数据到仓库(历史归档累积)
```

任何一步失败,不会推旧结论,而是推一条「生成失败」告警。

## 四、判断是怎么来的(不是黑箱)

| 维度 | 权重 | 主要信号 |
|---|---|---|
| 趋势 | 30% | 均线排列、MA20 斜率、年线偏离、周线方向 |
| 动量 | 20% | RSI 水平与斜率、MACD 柱状体变化 |
| 位置 | 15% | 布林 %B、120 日区间分位、上下空间比 |
| 宏观 | 25% | 10Y 实际利率、美元指数、通胀预期(均取 20 日变化) |
| 情绪资金 | 10% | VIX、金银比 |

加权总分 ∈ [−100, +100] → 7 档方向;置信度 = 0.5×|总分| + 信号一致度,再按数据新鲜度调整。

**阻力/支撑**:分形摆动点 + 斐波那契 + 整数关口 + 均线 + 布林带 + 枢轴点 + 近期高低点 → 按 0.55×ATR 聚类 → 以「触碰次数 × 依据重合 × 时间衰减」评 1–5★。

**复盘**:同一引擎按当日及之前的数据回算历史判断,与次日实际涨跌对比,给出近 20 日胜率与方向符号准确率。没有未来函数,也不做业绩承诺。

## 五、内容怎么维护

`content/outlook.json` 是前瞻栏目的唯一数据源,五个板块:

| 字段 | 用途 | 维护频率 |
|---|---|---|
| `calendar` | 未来 14–45 天事件(日期/时间/预期/重要性/影响方向/是否已核实) | 每周 |
| `drivers` | 过去 30 天驱动因素(带来源链接) | 每周 |
| `forecasts` | 机构观点与目标价(含发布日,便于看上调/下调) | 每两周 |
| `rumors` | 未证实推测(必须写可信度 A/B/C 与验证方式) | 有则更新 |
| `themes` | 结构性主题(央行购金、关税、亚洲定价权…) | 每月 |

`scenarios`(三情景)默认由引擎按当前价位自动生成,也可在 JSON 里手工覆盖。

资金面(GLD 持仓、CFTC 净多、央行购金)放在 `flows`,属人工/周度维护,页面上已标注「非实时」。

## 六、目录结构

```
scripts/
  fetch_data.py      抓数据(带缓存回退)
  analyze.py         指标 + 价位 + 打分 + 结论 + 复盘 → site/data/*.json
  lib_indicators.py  纯标准库技术指标
  push_bark.py       Bark 推送
content/outlook.json 前瞻栏目内容
site/                发布目录(Pages 只读这里)
  index.html  archive.html  assets/  data/
.github/workflows/daily.yml
docs/01-网页内容框架.md
```

## 七、已知限制

- 行情为新浪财经免费接口,外盘有延迟(通常 15 分钟内),断供时回退缓存并在页面顶部显示告警。
- 只有日线/周线,**没有 4 小时图**;需要盘中级别要多接一个数据源。
- ETF/COT/央行数据靠人工维护,不保证每日更新。
- 判断是规则引擎的输出,用于建立纪律与复盘,不构成投资建议。
