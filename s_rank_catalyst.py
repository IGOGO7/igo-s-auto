"""TraderTV Watchlist 邮件催化剂：解析 / 缓存（2026-11-19）。

数据链路（WorkBuddy 定时任务每交易日跑）：
  邮箱 MCP 拉当天 TraderTV Watchlist → body HTML 存临时文件
  → `parse` 提取所有点名票的英文摘要 + 涨幅 + 主题（本模块，纯规则）
  → agent 翻译成中文短标签/全文
  → `seal` 校验结构 + 原子写 `s_rank_catalysts.json`（带美东 session_day）。

软件侧只读 `load_catalysts()`：换日作废、读失败返回 None（拒写语义）。
本模块无 Tk / 富途依赖，可脱离界面单跑。
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

try:
    from pytz import timezone
    US_EAST = timezone("America/New_York")
except ImportError:  # pragma: no cover
    US_EAST = None

PRE_START_HOUR = 4  # 美东 04:00 换日（与 s_rank.py 口径一致）


# ---------------- 路径 / 会话日 ----------------
def resolve_base_dir():
    if getattr(sys, "frozen", False):
        start = Path(sys.executable).resolve().parent
    else:
        start = Path(__file__).resolve().parent
    cur = start
    for _ in range(4):
        if (cur / "s_rank_L_stocks.txt").exists():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return start


BASE_DIR = resolve_base_dir()
CATALYSTS_FILE = BASE_DIR / "s_rank_catalysts.json"


def session_day(now=None):
    """美东交易日（04:00 换日）：04:00 前算前一天。"""
    if now is None:
        now = datetime.now(US_EAST) if US_EAST else datetime.now()
    if now.hour < PRE_START_HOUR:
        now = now - timedelta(days=1)
    return now.strftime("%Y-%m-%d")


# ---------------- HTML 文本清洗 ----------------
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def plain_text(fragment):
    """去掉 HTML 标签 + 反转义 + 压空白。"""
    if not fragment:
        return ""
    text = _TAG_RE.sub(" ", fragment)
    text = _html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


_TICKER_RE = re.compile(r"\b[A-Z]{1,5}\b")


def extract_tickers(text):
    """从一段读-through 文本里抽股票代码（大写短词，去掉常见英文词）。"""
    stop = {
        "THE", "AND", "FOR", "WITH", "BUT", "NOT", "CEO", "AI", "ET", "PM",
        "AM", "US", "Q3", "Q4", "Q1", "Q2", "EPS", "USD", "GDP", "FDA", "FOMC",
        "READ", "THROUGHS", "OPERATING", "COMPANY", "COMPANIES", "LINKS", "AND",
    }
    out = []
    for tok in _TICKER_RE.findall(text or ""):
        if tok in stop or len(tok) < 2:
            continue
        if tok not in out:
            out.append(tok)
    return out


# ---------------- 解析：从 body HTML 提取英文结构化数据 ----------------
def parse_tradertv_html(body):
    """解析 TraderTV Watchlist 邮件 HTML → {US.CODE: {...}}（英文，待翻译）。

    返回结构::
        {
          "source": "TraderTV Watchlist - November 19, 2026",
          "session_day_hint": "2026-11-19",     # 邮件标题里的日期（仅提示）
          "tickers": {
            "US.NVDA": {
              "en": "英文催化剂原文",
              "move": "+2.70%",
              "kind": "focus|tape|quick|theme|earnings",
              "theme": "所属主题（若有）",
              "label": "",                       # agent 填：中文短标签（≤6字）
              "text": "",                        # agent 填：中文全文
            }, ...
          }
        }
    """
    result = {"source": "", "session_day_hint": "", "tickers": {}}

    # 主题名 + 摘要（theme-name / theme-summary / theme-tickers）
    themes = []  # [(name, summary, [tickers])]
    for m in re.finditer(r'class="theme-name"[^>]*>(.*?)</div>', body, re.S):
        name = plain_text(m.group(1))
        after = body[m.end():m.end() + 2500]
        summ = ""
        sm = re.search(r'class="theme-summary"[^>]*>(.*?)</p>', after, re.S)
        if sm:
            summ = plain_text(sm.group(1))
        tm = re.search(r'class="theme-tickers"[^>]*>(.*?)</div>', after, re.S)
        tks = extract_tickers(plain_text(tm.group(1))) if tm else []
        themes.append((name, summ, tks))
    if themes:
        result["source"] = result["source"] or themes[0][0]

    def put(code, en, move, kind, theme=""):
        if not code:
            return
        if not code.startswith("US."):
            code = "US." + code
        cur = result["tickers"].get(code)
        # 优先级：focus > tape > quick > theme > earnings
        rank = {"focus": 5, "tape": 4, "quick": 3, "theme": 2, "earnings": 1}
        if cur and rank.get(cur["kind"], 0) >= rank.get(kind, 0):
            return
        result["tickers"][code] = {
            "en": en or "", "move": move or "", "kind": kind,
            "theme": theme, "label": "", "text": "",
        }

    # Stocks in Focus：story-card + data-ticker + data-premarket-move + summary + tickers
    for m in re.finditer(r'class="story-card"[^>]*?data-ticker="([A-Z]{1,5})"'
                         r'[^>]*?data-premarket-move="([^"]*)"', body, re.S):
        primary, move = m.group(1), m.group(2)
        seg = body[m.start():m.start() + 4000]
        summ = ""
        sm = re.search(r'class="summary"[^>]*>(.*?)</p>', seg, re.S)
        if sm:
            summ = plain_text(sm.group(1))
        put(primary, summ, move, "focus")
        tm = re.search(r'class="tickers"[^>]*>(.*?)</div>', seg, re.S)
        if tm:
            for t in extract_tickers(plain_text(tm.group(1))):
                put(t, f"与 {primary} 同一主题联动", "", "theme")

    # TRADING HIGHER / TRADING LOWER：tape-item 行
    for m in re.finditer(
        r'class="tape-item"[^>]*>.*?class="tape-symbol"[^>]*>.*?<strong>([A-Z]{1,5})</strong>'
        r'.*?class="tape-move"[^>]*>([^<]*)</td>.*?class="tape-detail"[^>]*>(.*?)</td>',
        body, re.S,
    ):
        put(m.group(1), plain_text(m.group(3)), plain_text(m.group(2)), "tape")

    # quick-hit：data-ticker + 强标签后的正文
    for m in re.finditer(r'class="quick-hit"[^>]*?data-ticker="([A-Z]{1,5})"[^>]*>(.*?)</div>',
                         body, re.S):
        seg = plain_text(m.group(2))
        seg = re.sub(r"^[^:]{0,60}\([A-Z]{1,5}\)\s*:\s*", "", seg)
        put(m.group(1), seg, "", "quick")

    # 主题成分股（theme-tickers 里的 read-throughs）
    for name, summ, tks in themes:
        for t in tks:
            put(t, summ or name, "", "theme", name)

    # Earnings Today：PREMARKET / AFTER HOURS
    em = re.search(r'Earnings Today(.{0,2500})', body, re.S)
    if em:
        seg = em.group(1)
        for label, kind in (("PREMARKET:", "earnings"), ("AFTER HOURS:", "earnings")):
            idx = seg.find(label)
            if idx < 0:
                continue
            chunk = seg[idx + len(label): idx + len(label) + 900]
            pair = re.search(r"<strong>([A-Z ,]{2,600})</strong>", chunk)
            if pair:
                for t in extract_tickers(pair.group(1)):
                    put(t, f"今日{('盘前' if label == 'PREMARKET:' else '盘后')}财报", "", kind)

    # 邮件标题日期 → session_day_hint
    hm = re.search(r"TraderTV Watchlist - ([A-Z][a-z]+ \d{1,2}, \d{4})", body)
    if hm:
        result["source"] = f"TraderTV Watchlist - {hm.group(1)}"
        try:
            dt = datetime.strptime(hm.group(1), "%B %d, %Y")
            result["session_day_hint"] = dt.strftime("%Y-%m-%d")
        except ValueError:
            pass

    # 稳定排序：focus/tape 在前，代码字母序
    order = {"focus": 0, "tape": 1, "quick": 2, "theme": 3, "earnings": 4}
    result["tickers"] = dict(sorted(
        result["tickers"].items(),
        key=lambda kv: (order.get(kv[1]["kind"], 9), kv[0]),
    ))
    return result


# ---------------- 读 / 写缓存 ----------------
def load_catalysts(path=None, day=None):
    """读催化剂缓存。返回 {code: {...}}；读失败 / 换日 → None（软件侧拒写语义）。

    🚨 2026-11-19 实测修：`day` 兼容 str / date / datetime 三种传法。
    软件侧 `s_rank.py` 传的是 `self.session_day`（`datetime.date` 对象），
    旧代码 `data["session_day"]`（字符串）!= date 对象 → 永远判换日 → 返回 None
    → 催化剂列全空。这里统一归一成 `YYYY-MM-DD` 字符串再比。
    """
    p = Path(path) if path else CATALYSTS_FILE
    day = day or session_day()
    # 归一成字符串：date/datetime 用 strftime，其余直接 str（兼容 str/int）
    if hasattr(day, "strftime"):
        day = day.strftime("%Y-%m-%d")
    else:
        day = str(day)
    try:
        raw = p.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("session_day") != day:
        return None
    tickers = data.get("catalysts")
    if not isinstance(tickers, dict):
        return None
    return tickers


def _atomic_write(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cat_", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def seal(payload, path=None, day=None):
    """校验 agent 翻译后的结构 + 原子写最终缓存。返回写入条数。

    payload 形如 parse 的输出，但每只票需填 `label` / `text`（中文）。
    没填中文的票会被剔除（不显示半成品）。
    """
    p = Path(path) if path else CATALYSTS_FILE
    day = day or session_day()
    # 与 load_catalysts 对称：兼容 date/datetime，避免写出不可序列化的 date 对象
    if hasattr(day, "strftime"):
        day = day.strftime("%Y-%m-%d")
    else:
        day = str(day)
    tickers = payload.get("tickers") if isinstance(payload, dict) else None
    if not isinstance(tickers, dict):
        raise ValueError("payload.tickers 必须是对象")
    clean = {}
    for code, info in tickers.items():
        if not isinstance(code, str) or not isinstance(info, dict):
            continue
        label = str(info.get("label") or "").strip()
        text = str(info.get("text") or "").strip()
        if not label and not text:
            continue
        clean[code] = {
            "label": label[:12], "text": text[:400],
            "en": str(info.get("en") or "")[:400],
            "move": str(info.get("move") or "")[:16],
            "kind": str(info.get("kind") or ""),
            "theme": str(info.get("theme") or "")[:80],
        }
    out = {
        "session_day": day,
        "source": str(payload.get("source") or ""),
        "catalysts": clean,
    }
    _atomic_write(p, json.dumps(out, ensure_ascii=False, indent=2))
    return len(clean)


# ---------------- CLI ----------------
def _cli(argv):
    if len(argv) < 2:
        print("用法: s_rank_catalyst.py parse <html文件> [输出json]", file=sys.stderr)
        print("      s_rank_catalyst.py seal <payload.json> [输出json]", file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "parse":
        body = Path(argv[2]).read_text(encoding="utf-8", errors="replace")
        out = parse_tradertv_html(body)
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(argv) >= 4:
            Path(argv[3]).write_text(text, encoding="utf-8")
            print(f"已提取 {len(out['tickers'])} 只票 → {argv[3]}")
        else:
            print(text)
        return 0
    if cmd == "seal":
        payload = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        target = argv[3] if len(argv) >= 4 else None
        n = seal(payload, target)
        print(f"已写入 {n} 只票 → {target or CATALYSTS_FILE}")
        return 0
    print(f"未知命令: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv))
