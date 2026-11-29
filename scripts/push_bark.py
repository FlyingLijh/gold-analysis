"""Bark 推送:三种消息

  --weekly   周一完整报告(4周/3月/12月 + 决策位 + 一句话)
  --daily    每日简报(昨日涨跌 + 是否触及关键位 + 今日事件)
  --monthly  每月 1 号:上个月的复盘(涨跌 / 归因 / 资金 / 命中)
  --alert    周中异动(触及/突破决策位、目标区间、重大数据日)
  --fail     生成失败告警
  默认 auto:周一推完整报告、每月 1 号推月报、其余日子推简报;
  异动提醒按"消息指纹"去重后另推一条。

环境变量:
  BARK_KEY      必填(Bark App 里的设备 key)
  SITE_URL      点击跳转地址(也可写在 data/push.json)
  BARK_SERVER   自建服务,默认 https://api.day.app
  PUSH_FORCE=1  忽略"周一"判断,按 auto 立即推送(手动测试用)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env():
    """本地调试用 .env(已被 gitignore),云端仍走 GitHub Secret。"""
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except Exception:  # noqa: BLE001
        pass


load_env()
PUSH = os.path.join(ROOT, "data", "push.json")
STATE = os.path.join(ROOT, "data", "push_state.json")
CST = timezone(timedelta(hours=8))


def send(server, key, title, body, url=None, level="active", sound="bell"):
    data = {"device_key": key, "title": title, "body": body, "group": "黄金周报",
            "level": level, "sound": sound, "icon": os.environ.get("BARK_ICON", "")}
    if url:
        data["url"] = url
        data["copy"] = url
    req = urllib.request.Request(server + "/push",
                                 data=json.dumps(data).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            resp = json.loads(r.read().decode("utf-8"))
        print(f"bark[{title}]:", resp.get("code"), resp.get("message"))
        return resp.get("code") == 200
    except Exception as exc:  # noqa: BLE001
        print("Bark 推送失败:", exc, file=sys.stderr)
        return False


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_state(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    args = sys.argv[1:]
    key = (os.environ.get("BARK_KEY") or "").strip()
    server = (os.environ.get("BARK_SERVER") or "https://api.day.app").rstrip("/")

    if "--test" in args:
        if not key:
            print("BARK_KEY 未设置", file=sys.stderr)
            return 1
        ok = send(server, key, "黄金周报 · 推送测试",
                  "配置成功,之后的推送会按计划送达:\n· 周一 完整报告\n· 每月 1 号 上月复盘\n· 其余日子 简报\n· 触发关键位时 异动提醒")
        return 0 if ok else 1

    if "--fail" in args:
        if key:
            send(server, key, "黄金周报生成失败",
                 "本期数据抓取或计算失败,网页保持上一期。请检查 GitHub Actions 日志。",
                 level="timeSensitive", sound="alarm")
        return 0

    if not os.path.exists(PUSH):
        print("缺少 data/push.json,请先运行 analyze.py", file=sys.stderr)
        return 1

    p = json.load(open(PUSH, encoding="utf-8"))
    site = (os.environ.get("SITE_URL") or p.get("url") or "").strip()
    site = site if (not site or site.endswith("/")) else site + "/"
    if not site:
        print("⚠️ 没有配置 SITE_URL,推送将不带链接(点了不会跳网页)。"
              "请在 .env 或 GitHub Variables 里设置。", file=sys.stderr)

    ov = os.environ.get("PUSH_TODAY")
    now = (datetime.strptime(ov, "%Y-%m-%d").replace(tzinfo=CST) if ov else datetime.now(CST))
    is_monday = now.weekday() == 0
    is_first = now.day == 1
    force = os.environ.get("PUSH_FORCE") == "1"  # 仅保留给手工测试

    if "--weekly" in args:
        modes = ["weekly"]
    elif "--daily" in args:
        modes = ["daily"]
    elif "--monthly" in args:
        modes = ["monthly"]
    elif "--alert" in args:
        modes = []
    elif "--both" in args:
        modes = ["weekly", "daily"]
    else:
        modes = []
        if is_monday:
            modes.append("weekly")
        if is_first:
            modes.append("monthly")
        if not modes:
            modes.append("daily")
    print("推送模式:", ",".join(modes) or "仅异动")
    debug = os.environ.get("PUSH_DEBUG") == "1"
    if not key or debug:
        for mo in modes:
            msg = p.get(mo) or {}
            print(f"--- [{mo}] {msg.get('title', '')}\n{msg.get('body', '(空)')}")
        if not key:
            print("BARK_KEY 未设置,只预览不发送。", file=sys.stderr)
        return 0

    ok = True
    if "weekly" in modes:
        w = p.get("weekly") or {}
        ok &= send(server, key, w.get("title", "黄金周报"), w.get("body", ""), site)
    if "daily" in modes:
        d = p.get("daily") or {}
        ok &= send(server, key, d.get("title", "黄金简报"), d.get("body", ""), site)
    if "monthly" in modes:
        m = p.get("monthly")
        if m:
            ok &= send(server, key, m.get("title", "黄金月报"), m.get("body", ""), site)
        else:
            print("当月无可用月报复盘,跳过。")

    # 异动提醒:指纹变化才发;周一报告已覆盖,不重复打扰
    alert = p.get("alert")
    if not alert:
        st = load_state()
        if st.get("last_alert_key"):
            st["last_alert_key"] = ""
            save_state(st)
    if alert and "weekly" not in modes:
        st = load_state()
        if st.get("last_alert_key") != alert.get("key"):
            send(server, key, alert.get("title", "黄金异动"), alert.get("body", ""),
                 site, level="timeSensitive", sound="alarm")
            st["last_alert_key"] = alert.get("key")
            st["last_alert_at"] = now.strftime("%Y-%m-%d %H:%M")
            save_state(st)
        else:
            print("异动提醒已推送过,跳过。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
