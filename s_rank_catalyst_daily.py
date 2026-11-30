"""定时任务辅助：从落盘的 GetMessage json 提取 body → 解析 → 产出待翻译清单 /
写回中文后 seal。给自动化 agent 用，命令极简。

用法:
  python s_rank_catalyst_daily.py extract <mail.json> <todo.json>
      # 从 GetMessage 落盘 json 取 body，解析出待翻译清单到 todo.json
      # todo.json = {"source":..., "day":..., "items":[{"code":..,"en":..,"move":..,"kind":..}]}

  python s_rank_catalyst_daily.py seal <todo.json> <zh.json>
      # zh.json = {"US.NVDA": {"label":"财报超预期","text":"中文全文"}, ...}
      # 合并中文 → 写正式缓存 s_rank_catalysts.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import s_rank_catalyst as cat


def _extract_body(mail_path):
    raw = Path(mail_path).read_text(encoding="utf-8", errors="replace")
    i = raw.find('{"data"')
    obj = json.loads(raw[i:] if i >= 0 else raw)
    msg = obj["data"]["data"] if "data" in obj else obj
    return msg.get("body", ""), msg.get("subject", "")


def cmd_extract(mail_path, todo_path):
    body, subject = _extract_body(mail_path)
    parsed = cat.parse_tradertv_html(body)
    day = parsed.get("session_day_hint") or cat.session_day()
    items = []
    for code, info in parsed["tickers"].items():
        items.append({
            "code": code,
            "en": info.get("en", "")[:600],
            "move": info.get("move", ""),
            "kind": info.get("kind", ""),
            "theme": info.get("theme", ""),
        })
    out = {"source": parsed.get("source") or subject, "day": day, "items": items}
    Path(todo_path).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"EXTRACTED {len(items)} tickers, day={day} -> {todo_path}")
    return 0


def cmd_seal(todo_path, zh_path):
    todo = json.loads(Path(todo_path).read_text(encoding="utf-8"))
    zh = json.loads(Path(zh_path).read_text(encoding="utf-8"))
    day = todo.get("day") or cat.session_day()
    tickers = {}
    for item in todo["items"]:
        code = item["code"]
        trans = zh.get(code) or {}
        label = str(trans.get("label") or "").strip()
        text = str(trans.get("text") or "").strip()
        # earnings（财报日历）无实质催化：给固定标签，不要求 agent 翻译
        if item.get("kind") == "earnings" and not label:
            label = "今日财报"
            text = "今日公布财报"
        if not label and not text:
            continue
        tickers[code] = {
            "label": label[:12], "text": text[:400], "en": item.get("en", "")[:400],
            "move": item.get("move", ""), "kind": item.get("kind", ""),
            "theme": item.get("theme", ""),
        }
    payload = {"source": todo.get("source", ""), "session_day": day, "tickers": tickers}
    n = cat.seal(payload, day=day)
    print(f"SEALED {n} tickers, day={day} -> {cat.CATALYSTS_FILE}")
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    if argv[1] == "extract":
        return cmd_extract(argv[2], argv[3])
    if argv[1] == "seal":
        return cmd_seal(argv[2], argv[3])
    print(f"unknown command: {argv[1]}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
