"""把当日摘要推送到 iPhone(Bark)。

需要环境变量 BARK_KEY(Bark App 里的一串设备 key)。
可选:BARK_SERVER(自建服务地址,默认 https://api.day.app)、SITE_URL(点击跳转的网页地址)。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUSH = os.path.join(ROOT, "data", "push.json")


def send_failure(key, server):
    data = {"device_key": key, "title": "黄金周报生成失败",
            "body": "本期数据抓取或计算失败,网页保持上一期。请检查 GitHub Actions 日志。",
            "group": "黄金周报", "level": "timeSensitive", "sound": "alarm"}
    req = urllib.request.Request(server + "/push", data=json.dumps(data).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("bark(fail):", r.read().decode("utf-8")[:120])
    except Exception as exc:  # noqa: BLE001
        print("告警推送失败:", exc, file=sys.stderr)


def main():
    key = (os.environ.get("BARK_KEY") or "").strip()
    server = (os.environ.get("BARK_SERVER") or "https://api.day.app").rstrip("/")
    if "--fail" in sys.argv:
        if key:
            send_failure(key, server)
        return 0
    if not key:
        print("BARK_KEY 未设置,跳过推送(本地调试时正常)。", file=sys.stderr)
        return 0
    if not os.path.exists(PUSH):
        print("缺少 data/push.json,请先运行 analyze.py", file=sys.stderr)
        return 1

    if os.environ.get("PUSH_WEEKLY_ONLY") == "1" and os.environ.get("PUSH_FORCE") != "1":
        # 周一 07:00 前后才推;其余时间只更新网页,不打扰
        wd = datetime.now(timezone(timedelta(hours=8))).weekday()
        if wd != 0:
            print("非周一,跳过推送(网页照常更新)。")
            return 0

    p = json.load(open(PUSH, encoding="utf-8"))
    site = (os.environ.get("SITE_URL") or p.get("url") or "").strip()
    body_lines = [p.get("call", ""), p.get("levels", ""), p.get("headline", "")]
    body = "\n".join(x for x in body_lines if x)

    server = (os.environ.get("BARK_SERVER") or "https://api.day.app").rstrip("/")
    data = {
        "device_key": key,
        "title": p.get("title", "黄金周报"),
        "body": body,
        "group": "黄金周报",
        "icon": os.environ.get("BARK_ICON", ""),
        "level": "active",
        "sound": "bell",
    }
    if site:
        data["url"] = site if site.endswith("/") else site + "/"
        data["copy"] = data["url"]
    else:
        print("提示:SITE_URL 为空,推送里没有可点击链接。", file=sys.stderr)

    req = urllib.request.Request(
        server + "/push",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            resp = json.loads(r.read().decode("utf-8"))
        print("bark:", resp.get("code"), resp.get("message"))
        return 0 if resp.get("code") == 200 else 1
    except Exception as exc:  # noqa: BLE001
        print("Bark 推送失败:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
