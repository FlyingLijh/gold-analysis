"""用大模型生成当日叙事 → content/daily_note.json

定位
----
规则引擎负责数字(价格、指标、关键位、判断档位),本脚本只负责把数字写成
「驱动事件 / 政策与预期 / 跨资产联动 / 判断更新」四段叙事,写回
content/daily_note.json,再重跑 analyze.py 让它进入页面。

约束
----
1. 只允许使用【事实清单】里的条目,清单之外的数据、机构名、调查结果一律不许出现。
2. 输出必须是严格 JSON:{"title": str, "sections": [{"k": str, "text": str}]}。
3. 失败(无 key / 网络错 / JSON 不合法 / 内容超长)时不覆盖旧文件,退出码仍为 0,
   页面继续显示上一份叙事或整块隐藏,不让构建失败。

环境变量
--------
  LLM_API_KEY   必填;缺失则跳过
  LLM_BASE_URL  OpenAI 兼容根地址,如 https://api.deepseek.com/v1
  LLM_MODEL     模型名,如 deepseek-chat
  LLM_TIMEOUT   单次超时秒数,默认 90
  NOTE_DRY_RUN=1 只打印提示词与结果,不写文件、不重跑 analyze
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
sys.path.insert(0, os.path.join(ROOT, "scripts"))

LATEST = os.path.join(ROOT, "site", "data", "latest.json")
NOTE = os.path.join(ROOT, "content", "daily_note.json")
CST = timezone(timedelta(hours=8))

DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"


def load_env():
    """本地调试用 .env(已 gitignore);云端走 GitHub Secrets / Variables。"""
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip().lstrip("\ufeff")  # 兼容带 BOM 的编辑器
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except Exception:  # noqa: BLE001
        pass

SECTION_KEYS = ("驱动事件", "政策与预期", "跨资产联动", "判断更新")
MAX_CHARS = 3000  # 安全阀,不是风格限制;正常输出 1000–1800

SYSTEM_LOCAL = """你是黄金市场研究员,为中文研究页面写「昨日金价变动分析」。

读者关心的是周/月级别的决策,不需要行情复述,需要的是:发生了什么、为什么、接下来看什么。

写作要求:
1. 有观点:开头 2–3 句定调——价格发生了什么,这次和前几天有什么不同。不要用"综上所述"。
2. 有传导:解释"为什么动"——实际利率与持金机会成本、美元计价、风险偏好、资金流(投机持仓/ETF/央行)、
   加密资产与黄金的替代或共振、地缘与政策风险溢价。至少要走通一条传导链,而不是罗列。
3. 严格区分"预期"与"事实":已公布的数据、决议、持仓是事实;市场定价的路径(今年还加几次、概率多少)
   只能引用清单里的原话(新闻摘录里的调查、问卷、机构表态也算引用,要写清楚是谁说的),
   清单没有的概率数字一律不写。
4. 给框架而不是结论:向上站上哪个位意味着什么,向下失守哪个位意味着什么,再点出 1–2 个"裁决节点"
   (清单里的事件),说明它们各自验证或证伪什么。
5. 只用【事实清单】。优先把"联网检索结果"里的事实用起来(机构表态、调查数字、央行持仓、市场定价概率),
   引用时写明媒体与日期;机构名、人物、调查结论只能来自"联网检索结果""新闻摘录"或"机构观点"条目;
   清单之外的机构、人物、数字一律禁止编造;点位优先用 R1/R2/S1/S2 与均线数值。
6. 数字与清单一致,不要四舍五入改变量级,不要换算单位。
7. 不写投资建议、仓位、杠杆、买卖点位指令;条件推演写成"若…则…"。

结构:一个总标题(不超过 14 字)+ 一段开场(lead,2–3 句,60–120 字,不设小标题)+ 4 个小节;每节以"emoji + 3–8 字小标题"开头,正文 180–400 字;
全文 1000–1800 字,最多不超过 2500 字。每节正文可用空行分段(

)。

推荐四节(可微调措辞,顺序保持):
📉 价格状态 —— 点位、日内结构、与均线和关键位的关系
⚖️ 驱动解剖 —— 预期变化 vs 事实变化,谁在定价
🔗 跨资产与资金 —— 股市/国债/美元/加密/投机持仓至少三项,讲同向或反向
🎯 下一步的框架 —— 向上、向下各自的触发位,以及裁决节点

输出且只输出一个 JSON 对象,不要代码块围栏,不要解释:
{"title": "…", "lead": "2–3 句开场定调,60–120 字,不要小标题", "sections": [{"k": "📉 价格状态", "text": "…"}, {"k": "⚖️ 驱动解剖", "text": "…"},
 {"k": "🔗 跨资产与资金", "text": "…"}, {"k": "🎯 下一步的框架", "text": "…"}],
 "push": {"brief": "≤140 字的手机简报", "weekly": "≤240 字的周报结语"}}

push.brief 用一到两句讲"昨日发生了什么 + 对 4 周判断的影响",不要罗列数字;
push.weekly 讲"本周主线 + 下周看什么"。"""


SYSTEM_WEB = """你是黄金市场研究员,为中文研究页面写「昨日金价变动分析」。你具备联网检索能力,
请先检索过去 24 小时的黄金、美联储、美元、美债、加密资产相关新闻与机构观点,再动笔。

写作要求:
1. 有观点:开头 2–3 句定调——价格发生了什么,这次和前几天有什么不同。
2. 有传导:走通至少一条传导链(实际利率与机会成本、美元计价、风险偏好、资金流、加密替代/共振、政策风险溢价)。
3. 区分"预期"与"事实":已公布的数据、决议、持仓是事实;市场定价的路径要写清是谁的定价。
4. 给框架:向上站上哪个位、向下失守哪个位意味着什么,再点出 1–2 个裁决节点与它们各自验证什么。
5. 引用规则:凡引用检索到的内容,必须写明来源与日期(例如"路透 12-08""某机构 12-07 报告");
   检索不到就写"未获取",禁止编造机构、人物与数字。与【事实清单】冲突时,一律以清单为准。
6. 点位优先用清单里的 R1/R2/S1/S2 与均线数值;清单里的盘面数字必须原样使用。
7. 不写投资建议、仓位、杠杆、买卖指令;条件推演写成"若…则…"。

结构:一个总标题(不超过 14 字)+ 一段开场(lead,2–3 句,60–120 字)+ 4 个小节;
每节以"emoji + 3–8 字小标题"开头,正文 180–400 字;全文 1000–1800 字,最多不超过 2500 字。

推荐四节:📉 价格状态 / ⚖️ 驱动解剖 / 🔗 跨资产与资金 / 🎯 下一步的框架

输出且只输出一个 JSON 对象:
{"title": "…", "lead": "…", "sections": [{"k": "📉 价格状态", "text": "…"}, …],
 "push": {"brief": "≤140 字", "weekly": "≤240 字"}}"""


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def build_facts(d: dict) -> dict:
    """从页面 payload 里抽出模型可用的最小事实集。"""
    rd = d.get("daily_read") or {}
    stats = rd.get("stats") or {}
    imp = rd.get("impact") or {}
    ext = rd.get("external") or {}
    outlook = d.get("outlook") or {}
    today = d.get("today")

    events = []
    for e in (outlook.get("calendar") or []):
        if str(e.get("date", "")) < str(today or ""):
            continue
        events.append({
            "date": e.get("date"), "time": e.get("time_cst"),
            "event": e.get("event"), "importance": e.get("importance"),
            "consensus": e.get("consensus"), "bias": e.get("bias"),
        })
    events = events[:5]

    drivers = []
    for x in (outlook.get("drivers") or [])[:4]:
        drivers.append({"date": x.get("date"), "title": x.get("title"),
                        "impact": x.get("impact"), "source": x.get("source")})

    # 过去 48 小时的新闻(人工维护的驱动库),时间窗口内才给模型
    recent_cut = ""
    try:
        recent_cut = (datetime.strptime(str(today), "%Y-%m-%d") - timedelta(days=2)).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    news = [{"date": x.get("date"), "title": x.get("title"), "impact": x.get("impact")}
            for x in (outlook.get("drivers") or [])
            if recent_cut and str(x.get("date", "")) >= recent_cut][:3]
    ws_path = os.path.join(ROOT, "data", "raw", "websearch.json")
    websearch = []
    try:
        if os.path.exists(ws_path):
            websearch = (json.load(open(ws_path, encoding="utf-8")).get("items") or [])[:8]
    except Exception:  # noqa: BLE001
        websearch = []
    auto_news = [{"time": x.get("time"), "title": x.get("title"),
                  "text": (x.get("text") or "")[:420]}
                 for x in (rd.get("news") or [])][:6]

    ma_vals = {f"MA{k}": v for k, v in (stats.get("ma") or {}).items() if v}
    forecasts = [{"institution": x.get("institution"), "target": x.get("target"),
                  "horizon": x.get("horizon"), "stance": x.get("stance"),
                  "published": x.get("published")}
                 for x in (outlook.get("forecasts") or [])][:4]
    flow = None
    if d.get("participants"):
        p0 = d["participants"][0] or {}
        flow = {"who": p0.get("who"), "amount": p0.get("amount"),
                "period": p0.get("period"), "detail": p0.get("detail")}

    levels = d.get("levels") or {}
    lv = []
    for side in ("resistance", "support"):
        for r in (levels.get(side) or [])[:2]:
            lv.append({"label": r.get("label"), "price": r.get("price"),
                       "stars": r.get("stars"), "basis": (r.get("basis") or [])[:3]})

    v = d.get("verdict") or {}
    return {
        "today": today,
        "week_end": (d.get("asof") or {}).get("week_end"),
        "price": stats.get("price") or (d.get("market") or {}).get("xau", {}).get("last"),
        "day_chg_pct": stats.get("chg"),
        "day_range": stats.get("range"),
        "close_pos_pct": stats.get("close_pos"),
        "rsi_daily": stats.get("rsi"),
        "ma_dev_pct": stats.get("dev"),
        "week_chg_from_open_pct": None,
        "tech_rows": [f"{r.get('k')}:{r.get('v')} {r.get('note')}" for r in (rd.get("rows") or [])],
        "external_rows": [f"{r.get('k')}:{r.get('v')} {r.get('note')}"
                          for r in (ext.get("rows") or [])],
        "external_headline": ext.get("headline"),
        "verdict": {
            "w4": (v.get("w4") or {}).get("direction"),
            "w4_conf": (v.get("w4") or {}).get("confidence"),
            "m3": (v.get("m3") or {}).get("direction"),
            "m3_conf": (v.get("m3") or {}).get("confidence"),
            "y1": (v.get("y1") or {}).get("direction"),
            "y1_conf": (v.get("y1") or {}).get("confidence"),
            "invalidate": (v.get("w4") or {}).get("invalidate"),
        },
        "impact": {
            "headline": imp.get("headline"),
            "rows": [f"{r.get('k')}:{r.get('v')} {r.get('note')}" for r in (imp.get("rows") or [])],
        },
        "levels": lv,
        "events": events,
        "drivers": drivers,
        "news": news,
        "auto_news": auto_news,
        "websearch": websearch,
        "ma_vals": ma_vals,
        "forecasts": forecasts,
        "flow": flow,
        "ranges": d.get("ranges"),
        "review": {"weekly_winrate": (d.get("review") or {}).get("weekly", {}).get("winrate")},
    }


def render_facts(f: dict) -> str:
    lines = ["【事实清单】"]
    for k, label in (("today", "数据日"), ("week_end", "周线判断基准日"), ("price", "现价"),
                     ("day_chg_pct", "当日涨跌%"), ("day_range", "当日振幅(美元)"),
                     ("close_pos_pct", "当日收盘位于区间%"), ("rsi_daily", "日线RSI")):
        if f.get(k) is not None:
            lines.append(f"- {label}:{f[k]}")
    if f.get("ma_vals"):
        lines.append("- 均线(绝对值):" + "、".join(f"{k} {v:,}" for k, v in f["ma_vals"].items()))
    for k, label in (("high", "当日最高"), ("low", "当日最低"), ("prev_close", "前收")):
        pass
    if f.get("ma_dev_pct"):
        dev = ", ".join(f"MA{n} {v:+.2f}%" for n, v in f["ma_dev_pct"].items() if v is not None)
        lines.append(f"- 均线偏离:{dev}")
    for title, key in (("技术面读数", "tech_rows"), ("外部因素读数", "external_rows")):
        rows = f.get(key) or []
        if rows:
            lines.append(f"- {title}:")
            lines.extend(f"  · {r}" for r in rows)
    if f.get("external_headline"):
        lines.append(f"- 同向/反向判定:{f['external_headline']}")
    v = f.get("verdict") or {}
    lines.append(f"- 判断:4周 {v.get('w4')}({v.get('w4_conf')}%),3月 {v.get('m3')}"
                 f"({v.get('m3_conf')}%),12月 {v.get('y1')}({v.get('y1_conf')}%)")
    if v.get("invalidate"):
        lines.append(f"- 失效条件:{v['invalidate']}")
    imp = f.get("impact") or {}
    if imp.get("headline"):
        lines.append(f"- 判断变化:{imp['headline']}")
    for r in (imp.get("rows") or []):
        lines.append(f"  · {r}")
    if f.get("flow"):
        fl = f["flow"]
        lines.append(f"- 资金(CFTC,{fl.get('period')}):{fl.get('who')} {fl.get('amount')};{fl.get('detail') or ''}")
    if f.get("forecasts"):
        lines.append("- 机构观点(引用时必须带机构名,不得改写数字):")
        for x in f["forecasts"]:
            lines.append(f"  · {x.get('institution')}:目标 {x.get('target')}({x.get('horizon')},"
                         f"观点 {x.get('stance')},发布 {x.get('published')})")
    if f.get("levels"):
        lines.append("- 关键位:" + ";".join(
            f"{x.get('label')} {x.get('price')}({x.get('stars')}星,依据 {'/'.join(x.get('basis') or [])})"
            for x in f["levels"]))
    if f.get("events"):
        lines.append("- 待发生事件(人工日历):")
        for e in f["events"]:
            bits = [f"{e.get('date')} {e.get('time') or ''}", str(e.get("event")),
                    f"重要性{e.get('importance')}/5"]
            if e.get("consensus"):
                bits.append(f"预期:{e['consensus']}")
            if e.get("bias"):
                bits.append(f"方向提示:{e['bias']}")
            lines.append("  · " + " | ".join(bits))
    else:
        lines.append("- 待发生事件:人工日历中没有登记")
    if f.get("websearch"):
        lines.append("- 联网检索结果(智谱搜索,可直接引用,须注明媒体与日期):")
        for x in f["websearch"]:
            bits = [x.get("date") or "", x.get("media") or "", x.get("title") or ""]
            lines.append("  · " + " | ".join(b for b in bits if b))
            if x.get("summary"):
                lines.append(f"    内容:{x['summary'][:300]}")
    if f.get("auto_news"):
        lines.append("- 过去一天的新闻(自动抓取,含正文摘录;引用时注明媒体与时间,数字只能用摘录里的):")
        for x in f["auto_news"]:
            lines.append(f"  · {x.get('time')} {x.get('title')}")
            if x.get("text"):
                lines.append(f"    摘录:{x['text']}")
    if f.get("news"):
        lines.append("- 过去 48 小时的新闻(人工维护):")
        for x in f["news"]:
            lines.append(f"  · {x.get('date')} {x.get('title')}({x.get('impact')})")
    if f.get("drivers"):
        lines.append("- 近几日驱动(人工维护,含来源):")
        for x in f["drivers"]:
            lines.append(f"  · {x.get('date')} {x.get('title')}({x.get('impact')},来源 {x.get('source')})")
    return "\n".join(lines)


def post_chat(base, key, model, system, user, timeout):
    url = base.rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0.3,
        "max_tokens": 6000,
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": "Bearer " + key,
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        status = r.status
        raw = r.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        print(f"[调试] 返回非 JSON({status}):{raw[:300]!r}", file=sys.stderr)
        return "", {}
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    meta = {"status": status, "finish": choice.get("finish_reason"),
            "usage": data.get("usage"), "reasoning": bool(msg.get("reasoning_content")),
            "body_preview": json.dumps(data, ensure_ascii=False)[:300]}
    return (content or ""), meta


def cut_to(text, cap):
    """把一段裁到 cap 字以内,尽量停在句号/逗号处。"""
    if len(text) <= cap:
        return text
    seg = text[:cap]
    for ch in ("。", "!", "?", "；", ";", "，", ",", "、"):
        k = seg.rfind(ch)
        if k >= int(cap * 0.6):
            return seg[: k + 1]
    return seg


def trim_sections(sections, limit, floor=60):
    """超字数时按比例分配预算,保证每段都有内容,不会把某一段削光。"""
    total = sum(len(x["text"]) for x in sections)
    if total <= limit or not sections:
        return sections

    # 第一步:把明显超长的段落压到均值的 1.5 倍
    avg = limit / len(sections)
    for x in sections:
        x["text"] = cut_to(x["text"], int(avg * 1.5))

    # 第二步:按当前长度占比分配预算
    for _ in range(30):
        total = sum(len(x["text"]) for x in sections)
        if total <= limit:
            break
        weights = [len(x["text"]) for x in sections]
        wsum = sum(weights) or 1
        for x, w in zip(sections, weights):
            cap = max(floor, int(limit * w / wsum))
            x["text"] = cut_to(x["text"], cap)

    # 第三步:仍超出(都被 floor 托住)时,从最长段尾部逐字削
    total = sum(len(x["text"]) for x in sections)
    while total > limit:
        target = max(sections, key=lambda x: len(x["text"]))
        if len(target["text"]) <= floor:
            break
        target["text"] = target["text"][:-1]
        total -= 1
    return sections


def parse_note(text):
    raw = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = raw.find("{"), raw.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("响应中没有 JSON 对象")
    obj = json.loads(raw[i: j + 1])
    title = str(obj.get("title") or "").strip()[:40]
    lead = re.sub(r"\s+", " ", str(obj.get("lead") or "")).strip()[:200]
    sections = []
    for s in obj.get("sections") or []:
        k = str(s.get("k") or "").strip()
        t = str(s.get("text") or "").replace("\r\n", "\n").replace("\r", "\n")
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r"\n{3,}", "\n\n", t).strip()
        if k and t:
            sections.append({"k": k, "text": t})
    if not sections:
        raise ValueError("sections 为空")
    total = sum(len(s["text"]) for s in sections)
    if total > int(MAX_CHARS * 1.25):
        raise ValueError(f"正文过长:{total} 字(上限 {MAX_CHARS}),请重写")
    sections = trim_sections(sections, MAX_CHARS)
    total = sum(len(s["text"]) for s in sections)
    if total > MAX_CHARS:
        raise ValueError(f"正文仍过长:{total} 字")
    push = obj.get("push") or {}
    brief = re.sub(r"\s+", " ", str(push.get("brief") or "")).strip()[:160]
    weekly = re.sub(r"\s+", " ", str(push.get("weekly") or "")).strip()[:260]
    return {"title": title or "当日主线", "lead": lead, "sections": sections,
            "push": {"brief": brief, "weekly": weekly}}


def main():
    load_env()
    key = (os.environ.get("LLM_API_KEY") or "").strip()
    base = (os.environ.get("LLM_BASE_URL") or "").strip() or DEFAULT_BASE
    model = (os.environ.get("LLM_MODEL") or "").strip() or DEFAULT_MODEL
    timeout = int(os.environ.get("LLM_TIMEOUT") or 90)
    dry = os.environ.get("NOTE_DRY_RUN") == "1"
    web = os.environ.get("LLM_WEB_SEARCH") == "1"
    system = SYSTEM_WEB if web else SYSTEM_LOCAL
    if web:
        print("联网模式:模型需自行检索(要求 LLM_MODEL 支持联网,如 OpenRouter 的 :online)")

    d = load_json(LATEST)
    if not d:
        print("缺少 site/data/latest.json,请先运行 analyze.py", file=sys.stderr)
        return 1
    facts = build_facts(d)
    prompt = render_facts(facts)

    if not key:
        if dry:
            print("--- 提示词(未配置 LLM_API_KEY,只预览)---")
            print(prompt)
        else:
            print("LLM_API_KEY 未配置(本地写 .env,云端写 GitHub Secrets),跳过模型叙事。",
                  file=sys.stderr)
        return 0

    if dry:
        print("--- 提示词 ---")
        print(prompt)

    text = ""
    for attempt in range(2):
        try:
            text, meta = post_chat(base, key, model, system, prompt, timeout)
            if not text:
                print(f"[调试] 空内容 status={meta.get('status')} finish={meta.get('finish')} "
                      f"usage={meta.get('usage')} 有 reasoning={meta.get('reasoning')}\n"
                      f"[调试] 响应片段:{meta.get('body_preview')}", file=sys.stderr)
                text = ""
            else:
                break
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "ignore")[:300]
            except Exception:  # noqa: BLE001
                pass
            print(f"模型接口返回 HTTP {exc.code}:{detail}", file=sys.stderr)
            if exc.code in (401, 402, 403, 404):
                return 0
        except (urllib.error.URLError, TimeoutError, OSError, KeyError) as exc:
            print(f"模型调用失败(第 {attempt + 1} 次):{exc}", file=sys.stderr)
    if not text:
        print("模型未返回内容,保留上一份叙事。", file=sys.stderr)
        return 0
    if dry:
        print("--- 原始返回 ---")
        print(text)

    try:
        note = parse_note(text)
    except Exception as exc:  # noqa: BLE001
        print(f"模型输出不可用({exc}),保留上一份叙事。", file=sys.stderr)
        return 0

    if dry:
        print("--- 解析结果 ---")
        print(json.dumps(note, ensure_ascii=False, indent=1))
        return 0

    payload = {
        "_note": "由 scripts/gen_note.py 调用模型生成;事实来自 site/data/latest.json,不引入外部信息。",
        "date": d.get("today"),
        "title": note["title"],
        "lead": note.get("lead", ""),
        "author": f"模型:{model}",
        "updated": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
        "sections": note["sections"],
        "push": note["push"],
    }
    with open(NOTE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"写入 {NOTE}({sum(len(s['text']) for s in note['sections'])} 字)")

    import analyze  # noqa: PLC0415  重跑一次,让叙事进入页面数据
    analyze.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
