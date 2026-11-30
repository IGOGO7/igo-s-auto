"""
盘前 S 线监控

票池来源：
1. 同一窗口两个主页面：「S组」与「大盘股」，不另开独立窗口。
2. 「同步 S」从牛牛自定义组 S 拉取到本地（写入 stocks.txt）。
3. 「同步大盘股」从牛牛自定义组「大盘股」拉取（写入 large_cap_stocks.txt）。
   OpenAPI 不能按名字直接运行选股器策略，请把选股器「大盘股」结果保存到同名自定义组。
4. S 组上下两栏：上栏盘高/盘低/5M收；下栏与大盘股同布局（盘前换手率/相对强度，可点表头排序）。
5. 大盘股页只显示盘前换手率和相对强度（不显示盘高/盘低/5M收与 S 线信号）；
   相对强度与 S 组同一算法：昨收日 K + ETH 完整 5M 收 − QQQ；流通股仍用快照；
   点表头可排序；点「加入」写入 S 组并立刻写回牛牛。
6. 大盘股页可「一键清空」：清空牛牛「大盘股」自选组，并同步清空本地列表（无确认弹窗）。
7. S 组点表头「删」可一键清空：清空牛牛 S 组并同步清空本地列表；单行「删」仍只删该股票。
8. 启动时读取本地缓存；文件不存在则为空，需先同步。
9. 程序排序为主：S 组上下栏统一按下方表头（换手率/相对强度）排序；点表头或「写回排序」后重建牛牛 S 组顺序。
   大盘股只在本程序内排序，不写回牛牛。请关闭牛牛自选页的「智能排序」，否则客户端可能再次打乱顺序。

盘前与监控：
1. 美东 04:00-09:25 统计当天盘前高、盘前低和盘前成交量。
2. 昨日收盘价和昨日最高价固定读取上一交易日不复权日 K。
3. S 组上栏：股票代码、盘前高点、盘前低点、最新完整 5 分钟 K 收盘价，以及相对 QQQ；
   下栏：盘前换手率（盘前量/流通股）与相对强度（与大盘股页同列）。
4. 点击股票代码，可手动切换绿色重点标签；标签在下一监控日美东 04:00 自动清空。
5. 已点绿的股票，在美东 09:30-09:35（开盘首 5 分钟）用常规盘实时价检测是否触及盘前低点；
   触及后盘低单元格显示橙色底（09:35 后熄灭）。
6. 双击盘前低点可手动修改；修改后该单元格底色变蓝；手动值当日有效。
7. S = 盘前高点；昨日收盘价仅作相对强弱计算参考。
8. 美东 04:00 盘前起读取最新完整 5 分钟 K；完整 K 收盘价 > 盘前高点时，5M收盘价单元格显示柔和绿色描边呼吸效果。
9. 相对 QQQ = 个股相对昨收涨幅 − QQQ 相对昨收涨幅。
10. 16:00 后继续确认并读取 15:55-16:00 最后一根常规盘完整 5 分钟 K。

界面与记忆：
1. 浅色主题；顶部在「S组」与「大盘股」间切换；S 组上下栏固定各占一半高度。
2. 关闭时保存窗口几何；下次启动恢复。
3. 表格隐藏右侧滚动条，使用鼠标滚轮浏览。
4. 盘前换手率 = 盘前成交量 / 流通股本 × 100%；界面把该百分比再 ×100 显示（如 0.85% → 85），并附盘前量；颜色差→红、好→绿。

市场广度与 API 优化：
1. 美东 08:00 起调用富途 get_rise_fall_distribution(Market.US)，与完整 5 分钟 K 边界对齐刷新。
2. 盘前历史 K 线刷新约每 5 分钟，09:26 仍强制精确锁定。
3. 开盘触及检测仅 09:30-09:35，对点绿股票批量 get_market_snapshot。
"""


import math
import re
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytz
from futu import (
    AuType,
    KLType,
    Market,
    ModifyUserSecurityOp,
    OpenQuoteContext,
    RET_OK,
    Session,
    SubType,
)


# ============================================================
# 配置
# ============================================================

FUTU_HOST = "127.0.0.1"
FUTU_PORT = 11111

# 主窗口票池：牛牛自定义组 S。首次使用前请在富途牛牛中手动创建名为 S 的组。
FUTU_WATCH_GROUP_NAME = "S"
# 大盘股页面：对应选股器策略「大盘股」。OpenAPI 无法按策略名运行选股器，
# 请把该策略结果保存到同名自定义组后再点「同步大盘股」。
FUTU_SCREENER_GROUP_NAME = "大盘股"

# 富途 modify_user_security 单次批量上限，避免一次提交过多代码。
FUTU_GROUP_BATCH_SIZE = 30
# 写回牛牛排序的防抖（秒级），避免强度刷新时频繁打接口（限额约 10 次/30 秒）。
FUTU_ORDER_PUSH_DELAY_MS = 2_500
# get_market_snapshot 单次代码数量上限（留余量）。
FUTU_SNAPSHOT_BATCH_SIZE = 200

US_EAST = pytz.timezone("US/Eastern")

PRE_START = datetime.strptime("04:00:00", "%H:%M:%S").time()
# 盘前高低点只统计到 09:25（包含 time_key=09:25 的 1 分钟 K）。
PRE_END = datetime.strptime("09:25:00", "%H:%M:%S").time()
# 09:25 这一根 1 分钟 K 到 09:26 才完整，因此 09:26 起锁定盘前高低点。
PRE_LOCK_TIME = datetime.strptime("09:26:00", "%H:%M:%S").time()
# 最新完整 5 分钟收盘价从美东 04:00 盘前开始监控。
# 第一根完整 K 为 04:00-04:05，因此 04:05 起才有可确认收盘价。
FIVE_MINUTE_START = PRE_START
FIRST_5M_END = datetime.strptime("04:05:00", "%H:%M:%S").time()
RTH_FIRST_5M_END = datetime.strptime("09:35:00", "%H:%M:%S").time()
OPEN_TIME = datetime.strptime("09:30:00", "%H:%M:%S").time()
# 点绿股票仅在开盘首 5 分钟用实时价检测是否触及盘前低。
OPEN_TOUCH_END = RTH_FIRST_5M_END
CLOSE_TIME = datetime.strptime("16:00:00", "%H:%M:%S").time()
# 开盘触及检测：所有点绿股票合并为一次快照，最多每秒一批。
OPEN_TOUCH_CHECK_SECONDS = 1

# 个股相对强弱基准：始终跟踪 QQQ 的昨收与同时间完整 5M 收。
BENCHMARK_CODE = "US.QQQ"
# 实盘监控统一使用不复权原始价格，和富途报价/分时图显示口径一致。
# 昨收、盘前高低点和 5 分钟收盘价必须使用同一价格口径。
PRICE_AUTYPE = AuType.NONE

# 五分钟边界后等待几秒，让 OpenD 完成上一根 K 的最终收盘更新。
# 例如 09:35:00 到达边界后，09:35:03 才确认 09:30-09:35。
KLINE_CONFIRM_DELAY_SECONDS = 3
KLINE_RETRY_SECONDS = 5

# 盘前高低点使用历史 1 分钟 K 全量回看；5 分钟刷新足够覆盖低频日内需求。
# 09:26 锁定时仍会强制再取一次完整盘前数据，因此不会影响最终盘前高低点。
PM_REFRESH_MS = 5 * 60_000
KLINE_CHECK_MS = 1_000

# 富途直接提供全美股涨跌分布，一次请求即可获得市场广度，
# 不占订阅额度，也不占历史 K 线额度。
# 与完整 5 分钟 K 边界对齐刷新（不再用墙上时钟满 5 分钟）。
MARKET_BREADTH_TIMER_MS = 30_000
# 市场广度从美东 08:00 起统计；首根可对齐的完整 5M 为 08:00-08:05。
MARKET_BREADTH_START = datetime.strptime("08:00:00", "%H:%M:%S").time()
MARKET_BREADTH_FIRST_BOUNDARY = datetime.strptime("08:05:00", "%H:%M:%S").time()
MARKET_BREADTH_END = CLOSE_TIME
MARKET_BREADTH_STRONG_SHARE = 0.60
MARKET_BREADTH_WEAK_SHARE = 0.40

# 查询昨日收盘价时向前覆盖足够多的自然日，自动跨周末和休市日。
PREVIOUS_CLOSE_LOOKBACK_DAYS = 20


# ============================================================
# 股票列表文件
# ============================================================

# 打包成 exe 后写到可执行文件旁，避免写入 PyInstaller 临时目录。
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
STOCKS_FILE = BASE_DIR / "stocks.txt"
LARGE_CAP_STOCKS_FILE = BASE_DIR / "large_cap_stocks.txt"
MANUAL_HIGHLIGHTS_FILE = BASE_DIR / "highlighted_stocks.txt"
MANUAL_PM_LOWS_FILE = BASE_DIR / "manual_pm_lows.txt"
TOUCHED_PM_LOWS_FILE = BASE_DIR / "touched_pm_lows.txt"
WINDOW_GEOMETRY_FILE = BASE_DIR / "window_geometry.txt"


def normalize_stock_code(value):
    """把 NVDA、us.nvda 等输入统一为 US.NVDA。"""

    code = value.strip().upper()

    if not code:
        return None

    if not code.startswith("US."):
        code = f"US.{code}"

    if not re.fullmatch(r"US\.[A-Z0-9][A-Z0-9.\-]*", code):
        return None

    return code


def load_stock_file(path, fallback=None):
    """读取股票文件，忽略空行、注释及重复代码。"""

    try:
        with path.open("r", encoding="utf-8") as file:
            result = []
            seen = set()

            for line in file:
                text = line.strip()

                if not text or text.startswith("#"):
                    continue

                code = normalize_stock_code(text)

                if code is None or code in seen:
                    continue

                seen.add(code)
                result.append(code)

            if result or fallback is None:
                return result

    except FileNotFoundError:
        if fallback is None:
            return []

        print(f"未找到 {path.name}，使用空票池")

    except OSError as error:
        if fallback is None:
            print(f"读取 {path.name} 失败：{error}")
        else:
            print(f"读取 {path.name} 失败，使用空票池：{error}")

    return list(fallback or [])


def save_stock_file(path, stocks, label):
    """保存股票列表。"""

    try:
        content = "\n".join(stocks)

        if content:
            content += "\n"

        path.write_text(content, encoding="utf-8")

    except OSError as error:
        print(f"保存{label}失败：{error}")


def load_daily_highlights(path, session_day):
    """
    读取当前监控日的手动重点标签。

    文件首行记录监控日。若文件属于旧监控日，直接返回空集合，
    避免程序隔天重新启动时恢复昨日的手动标签。
    """

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return set()
    except OSError as error:
        print(f"读取手动高亮列表失败：{error}")
        return set()

    expected_header = f"# SESSION_DAY={session_day.isoformat()}"

    if not lines or lines[0].strip() != expected_header:
        return set()

    result = set()

    for line in lines[1:]:
        text = line.strip()

        if not text or text.startswith("#"):
            continue

        code = normalize_stock_code(text)

        if code is not None:
            result.add(code)

    return result


def save_daily_highlights(path, session_day, stocks):
    """保存手动标签，并写入其所属的美东监控日。"""

    try:
        lines = [f"# SESSION_DAY={session_day.isoformat()}"]
        lines.extend(sorted(stocks))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"保存手动高亮列表失败：{error}")


def load_daily_pm_lows(path, session_day):
    """
    读取当前监控日手动覆盖的盘前低点。

    文件首行记录监控日；隔天自动失效，避免沿用昨日手工价。
    每行格式：US.NVDA=123.45
    """

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    except OSError as error:
        print(f"读取手动盘前低点失败：{error}")
        return {}

    expected_header = f"# SESSION_DAY={session_day.isoformat()}"

    if not lines or lines[0].strip() != expected_header:
        return {}

    result = {}

    for line in lines[1:]:
        text = line.strip()

        if not text or text.startswith("#"):
            continue

        if "=" not in text:
            continue

        raw_code, raw_value = text.split("=", 1)
        code = normalize_stock_code(raw_code)

        if code is None:
            continue

        try:
            value = float(raw_value.strip())
        except (TypeError, ValueError):
            continue

        if pd.notna(value) and value > 0:
            result[code] = value

    return result


def save_daily_pm_lows(path, session_day, lows):
    """保存手动覆盖的盘前低点，并写入其所属的美东监控日。"""

    try:
        lines = [f"# SESSION_DAY={session_day.isoformat()}"]

        for code in sorted(lows):
            value = lows[code]
            lines.append(f"{code}={float(value):.6f}")

        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"保存手动盘前低点失败：{error}")


def short_code(code):
    return code.removeprefix("US.")


# ============================================================
# 时间处理
# ============================================================


def eastern_now():
    return datetime.now(US_EAST)


def naive_eastern(now=None):
    """富途 time_key 为无时区美东时间，因此比较时去掉 tzinfo。"""

    if now is None:
        now = eastern_now()

    return now.replace(tzinfo=None)


def get_session_day(now):
    """美东 04:00 前仍显示上一监控日的数据。"""

    if now.time() < PRE_START:
        return (now - timedelta(days=1)).date()

    return now.date()


def floor_to_5_minutes(value):
    return value.replace(
        minute=(value.minute // 5) * 5,
        second=0,
        microsecond=0,
    )


# ============================================================
# 富途 K 线请求及清洗
# ============================================================


def prepare_kline_data(data):
    """清洗富途历史 K 线。"""

    if data is None or data.empty:
        return pd.DataFrame()

    work = data.copy()

    work["_datetime"] = pd.to_datetime(
        work["time_key"],
        errors="coerce",
    )

    numeric_columns = [
        "open",
        "close",
        "high",
        "low",
        "volume",
        "turnover",
    ]

    for column in numeric_columns:
        if column in work.columns:
            work[column] = pd.to_numeric(
                work[column],
                errors="coerce",
            )

    work = work.dropna(subset=["_datetime"])
    work = work.sort_values("_datetime")
    work = work.reset_index(drop=True)

    return work


def request_kline_range(
    ctx,
    code,
    start_day,
    end_day,
    ktype,
    extended_time,
    session,
    max_count=1000,
):
    """请求指定日期范围的历史 K 线，并兼容旧版 SDK。"""

    arguments = {
        "code": code,
        "start": start_day.strftime("%Y-%m-%d"),
        "end": end_day.strftime("%Y-%m-%d"),
        "ktype": ktype,
        "autype": PRICE_AUTYPE,
        "max_count": max_count,
        "extended_time": extended_time,
    }

    # 日 K 等不需要分时段参数的请求，直接省略 session。
    if session is None:
        return ctx.request_history_kline(**arguments)

    try:
        return ctx.request_history_kline(
            **arguments,
            session=session,
        )

    except TypeError as error:
        print(f"{code} 当前 SDK 不支持 session 参数，使用兼容模式：{error}")
        return ctx.request_history_kline(**arguments)


def request_day_kline(
    ctx,
    code,
    trading_day,
    ktype,
    extended_time,
    session,
):
    return request_kline_range(
        ctx=ctx,
        code=code,
        start_day=trading_day,
        end_day=trading_day,
        ktype=ktype,
        extended_time=extended_time,
        session=session,
        max_count=1000,
    )


# ============================================================
# 昨日收盘价
# ============================================================


def get_previous_trading_close(ctx, code, trading_day):
    """
    读取 trading_day 之前最近一个交易日的不复权日 K，
    同时返回昨日收盘价、昨日最高价和交易日。

    因此周一会自动得到上周五，节后会自动跳过休市日。
    """

    start_day = trading_day - timedelta(days=PREVIOUS_CLOSE_LOOKBACK_DAYS)
    end_day = trading_day - timedelta(days=1)

    try:
        ret, data, _ = request_kline_range(
            ctx=ctx,
            code=code,
            start_day=start_day,
            end_day=end_day,
            ktype=KLType.K_DAY,
            extended_time=False,
            session=None,
            max_count=100,
        )

    except Exception as error:
        print(f"{code} 获取昨日行情异常：{error}")
        return None, None, None

    if ret != RET_OK:
        print(f"{code} 获取昨日行情失败：{data}")
        return None, None, None

    work = prepare_kline_data(data)

    if (
        work.empty
        or "close" not in work.columns
        or "high" not in work.columns
    ):
        print(f"{code} 没有可用的历史日 K 收盘价或最高价")
        return None, None, None

    work = work.dropna(subset=["close", "high"])
    work = work[work["_datetime"].dt.date < trading_day]

    if work.empty:
        print(f"{code} 未找到 {trading_day} 之前的交易日行情")
        return None, None, None

    row = work.iloc[-1]
    previous_day = row["_datetime"].date()
    previous_close = float(row["close"])
    previous_high = float(row["high"])

    print(
        f"{code} 昨日行情：交易日={previous_day} "
        f"close={previous_close} high={previous_high} "
        f"来源=不复权历史日K/RTH"
    )

    return previous_close, previous_high, previous_day


# ============================================================
# 盘前高低点
# ============================================================


def format_share_volume(value):
    """把股数成交量格式化为万 / 亿，便于窄表阅读。"""

    try:
        volume = float(value)
    except (TypeError, ValueError):
        return "-"

    if not pd.notna(volume) or volume < 0:
        return "-"

    if volume >= 100_000_000:
        return f"{volume / 100_000_000:.2f}亿"

    if volume >= 10_000:
        return f"{volume / 10_000:.1f}万"

    return str(int(round(volume)))


def format_turnover_rate(rate):
    """
    盘前换手率展示值：真实百分比再 ×100，便于扫读。

    入参 rate 已是百分比（如 0.85 表示 0.85%）；界面显示 85。
    """

    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return "-"

    if not pd.notna(rate) or rate < 0:
        return "-"

    score = rate * 100.0

    if score == 0:
        return "0"

    if score < 0.1:
        return "<0.1"

    if score >= 100:
        return f"{score:.0f}"

    if score >= 10:
        return f"{score:.0f}"

    return f"{score:.1f}"


def format_pm_turnover_display(rate, volume=None):
    """
    盘前换手率展示：放大后的换手指数 + 盘前量。

    示例：85·35万（真实换手 0.85%）、1230·1.2亿（真实换手 12.3%）
    """

    rate_text = format_turnover_rate(rate)

    if rate_text == "-":
        return "-"

    if volume is None:
        return rate_text

    volume_text = format_share_volume(volume)

    if volume_text == "-":
        return rate_text

    return f"{rate_text}·{volume_text}"


def blend_hex_color(color_a, color_b, ratio):
    """在两个 #RRGGBB 颜色之间线性插值；ratio=0 取 A，1 取 B。"""

    ratio = max(0.0, min(1.0, float(ratio)))

    def parse(color):
        value = color.lstrip("#")
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))

    red_a, green_a, blue_a = parse(color_a)
    red_b, green_b, blue_b = parse(color_b)

    red = int(round(red_a + (red_b - red_a) * ratio))
    green = int(round(green_a + (green_b - green_a) * ratio))
    blue = int(round(blue_a + (blue_b - blue_a) * ratio))

    return f"#{red:02X}{green:02X}{blue:02X}"


def turnover_rate_color(rate, red, yellow, green):
    """
    按盘前换手率映射颜色：越低越红，越高越绿。

    rate 为真实百分比；约 0%→红，0.3%→黄，≥1.0%→绿。
    """

    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return None

    if not pd.notna(rate) or rate < 0:
        return None

    if rate <= 0.3:
        return blend_hex_color(red, yellow, rate / 0.3)

    if rate >= 1.0:
        return green

    return blend_hex_color(yellow, green, (rate - 0.3) / 0.7)


def extract_float_shares_from_snapshot(row, columns):
    """从行情快照提取流通股本；依次尝试多个字段与市值反推。"""

    for field in ("outstanding_shares", "issued_shares"):
        if field not in columns:
            continue

        try:
            shares = float(row[field])
        except (TypeError, ValueError):
            continue

        if pd.notna(shares) and shares > 0:
            return shares

    last_price = row.get("last_price") if hasattr(row, "get") else None

    for field in ("circular_market_val", "total_market_val"):
        if field not in columns:
            continue

        try:
            market_val = float(row[field])
            price = float(last_price)
        except (TypeError, ValueError):
            continue

        if pd.notna(market_val) and pd.notna(price) and market_val > 0 and price > 0:
            return market_val / price

    return None


def get_pm_range(ctx, code, trading_day):
    """获取美东 04:00-09:25 的盘前高点、盘前低点和盘前成交量。"""

    try:
        ret, data, _ = request_day_kline(
            ctx=ctx,
            code=code,
            trading_day=trading_day,
            ktype=KLType.K_1M,
            extended_time=True,
            session=Session.ETH,
        )

    except Exception as error:
        print(f"{code} 获取盘前数据异常：{error}")
        return None, None, None

    if ret != RET_OK:
        print(f"{code} 盘前数据请求失败：{data}")
        return None, None, None

    work = prepare_kline_data(data)

    if work.empty:
        print(f"{code} 没有有效盘前数据")
        return None, None, None

    if "high" not in work.columns or "low" not in work.columns:
        print(f"{code} 盘前数据缺少 high 或 low")
        return None, None, None

    work = work.dropna(subset=["high", "low"])
    times = work["_datetime"].dt.time

    # 只统计到 09:25，并把富途返回的 time_key=09:25 这一根纳入。
    pm = work[
        (times >= PRE_START)
        & (times <= PRE_END)
    ]

    if pm.empty:
        print(f"{code} 筛选后没有 04:00-09:25 盘前 K")
        return None, None, None

    pm_high = float(pm["high"].max())
    pm_low = float(pm["low"].min())
    last_row = pm.iloc[-1]
    pm_volume = None

    if "volume" in pm.columns:
        volume_sum = float(pm["volume"].fillna(0).sum())

        if pd.notna(volume_sum) and volume_sum >= 0:
            pm_volume = volume_sum

    print(
        f"{code} 盘前最后一根：time={last_row['time_key']} "
        f"high={float(last_row['high'])} low={float(last_row['low'])}"
    )
    print(
        f"{code} 盘前统计：high={pm_high} low={pm_low} "
        f"volume={pm_volume} 数量={len(pm)}"
    )

    return pm_high, pm_low, pm_volume


# ============================================================
# 主程序
# ============================================================


class App:

    # 清爽浅色交易终端配色。
    APP_BG = "#EEF3F8"
    PANEL_BG = "#FFFFFF"
    TABLE_BG = "#FFFFFF"
    NORMAL_BG = "#FFFFFF"
    HEADER_BG = "#E7EEF6"
    BORDER_BG = "#C7D2DE"
    INPUT_BG = "#F8FAFC"

    TEXT_PRIMARY = "#17212B"
    TEXT_SECONDARY = "#46576A"
    TEXT_MUTED = "#718096"

    ACCENT_BLUE = "#2878E6"
    BUTTON_ACTIVE_BG = "#1F67C8"
    # 手动重点标签保留绿色语义，但改用浅绿色底，避免浅色主题下过于刺眼。
    ATTENTION_BG = "#DDF7EC"
    ATTENTION_FG = "#087553"
    # 手动修改过的盘前低点：浅蓝底提示覆盖了自动统计值。
    MANUAL_LOW_BG = "#D6E8FB"
    MANUAL_LOW_FG = "#1A5F9E"
    # 09:30-09:35 触及盘前低点：橙色底提示。
    TOUCH_LOW_BG = "#FFE0B8"
    TOUCH_LOW_FG = "#B45F00"
    SIGNAL_GREEN = "#00A874"
    SIGNAL_ORANGE = "#F28C00"
    SIGNAL_YELLOW = "#D6A400"
    SIGNAL_RED = "#E43D4F"
    SIGNAL_OFF = "#B5C0CB"
    ERROR_FG = "#D92D20"

    # 个股信号在“5M收”单元格中做低幅度、慢速描边呼吸。
    # 背景变化很小，主要通过边框和文字颜色变化提示，避免刺眼闪烁。
    SIGNAL_BREATH_INTERVAL_MS = 60
    SIGNAL_BREATH_PERIOD_SECONDS = 2.0

    # 高饱和度呼吸：最低状态也是明显的深绿/深红。
    CLOSE_GREEN_BG_LOW = "#087A58"
    CLOSE_GREEN_BG_HIGH = "#21C98B"
    CLOSE_GREEN_FG_LOW = "#FFFFFF"
    CLOSE_GREEN_FG_HIGH = "#FFFFFF"
    CLOSE_GREEN_BORDER_LOW = "#055E45"
    CLOSE_GREEN_BORDER_HIGH = "#49E3AD"

    def __init__(self, root):
        self.root = root
        self.root.title("盘前 S 线监控 · 浅色主题")
        self.root.configure(bg=self.APP_BG)

        screen_height = self.root.winfo_screenheight()
        window_height = min(max(screen_height - 60, 720), 1040)

        default_geometry = f"390x{window_height}+0+25"
        self.root.minsize(350, 620)
        self.root.maxsize(430, screen_height)
        self.restore_window_geometry(default_geometry)
        self.root.attributes("-topmost", True)

        self.closed = False
        self.signal_breath_phase = 0.0
        self.signal_breath_job = None

        self.ctx = OpenQuoteContext(
            host=FUTU_HOST,
            port=FUTU_PORT,
        )

        # 本地缓存 = 上次从牛牛 S 组同步的结果；缺失则为空，等用户点「同步 S」。
        self.stocks = load_stock_file(STOCKS_FILE, fallback=None)
        self.large_cap_stocks = load_stock_file(
            LARGE_CAP_STOCKS_FILE,
            fallback=None,
        )

        now = eastern_now()
        self.session_day = get_session_day(now)

        # 手动绿色标签只在当前美东监控日内保留。
        # 同一天重启程序仍可恢复；到下一天美东 04:00 自动清空。
        self.manual_highlighted_codes = load_daily_highlights(
            MANUAL_HIGHLIGHTS_FILE,
            self.session_day,
        )

        # 把旧版无日期文件或昨日文件立即改写成当前监控日格式。
        save_daily_highlights(
            MANUAL_HIGHLIGHTS_FILE,
            self.session_day,
            self.manual_highlighted_codes,
        )

        # 手动覆盖的盘前低点：当日有效，蓝底提示；隔日清空。
        self.manual_pm_lows = load_daily_pm_lows(
            MANUAL_PM_LOWS_FILE,
            self.session_day,
        )
        save_daily_pm_lows(
            MANUAL_PM_LOWS_FILE,
            self.session_day,
            self.manual_pm_lows,
        )

        self.stock_rows = {}
        self.s_vol_rows = {}
        self.large_cap_rows = {}
        self.current_page = "s"
        # S 组下栏 / 大盘股表排序：strength=相对强度，turnover=盘前换手率；desc=True 为从高到低。
        self.s_vol_sort_key = "strength"
        self.s_vol_sort_desc = True
        self.large_cap_sort_key = "strength"
        self.large_cap_sort_desc = True

        # 盘前数据。
        self.pm_high = {}
        self.pm_low = {}
        self.pm_volume = {}
        self.locked_high = {}
        self.locked_low = {}
        self.locked_volume = {}
        # 流通股本（股），用于盘前换手率 = 盘前量 / 流通股 × 100%。
        self.float_shares = {}

        # 启动时先灌入当日手动盘低，避免刷新前界面空白。
        for code, value in self.manual_pm_lows.items():
            self.pm_low[code] = value
            self.locked_low[code] = value

        # 前一交易日收盘和最高价。
        self.previous_close = {}
        self.previous_high = {}
        self.previous_close_day = {}

        # 最新完整 5 分钟 K 收盘价，同时用于界面显示和突破判断。
        self.latest_close = {}

        # 信号状态（仅盘前高突破）。
        self.breakout_state = {}

        # 点绿股票在 09:30-09:35 触及盘前低点的状态。
        # opening_low_touch_state：窗口内橙色底；touched_pm_low_codes：当日触及记录（过 09:35 仍保留）。
        self.opening_low_touch_state = {}
        self.touched_pm_low_codes = load_daily_highlights(
            TOUCHED_PM_LOWS_FILE,
            self.session_day,
        )
        save_daily_highlights(
            TOUCHED_PM_LOWS_FILE,
            self.session_day,
            self.touched_pm_low_codes,
        )
        self.last_open_touch_batch_at = None

        # 正在编辑盘前低点的控件（同一时间只允许编辑一格）。
        self._editing_pm_low = None

        # 「同步 S」/「同步大盘股」进行中时禁止重复点击。
        self.sync_in_progress = False
        self.large_cap_sync_in_progress = False
        # S 组单票加入/删除写回牛牛进行中。
        self.s_mutate_in_progress = False
        # 大盘股分批渲染取消令牌；排序表延迟同步任务。
        self._large_cap_render_token = 0
        self._large_cap_rendering = False
        self._large_cap_sync_pending = False
        self._sort_sync_job = None
        # 把程序排序写回牛牛自选组（防抖 + 进行中排队）。
        self._order_push_job = None
        self._order_push_in_progress = False
        self._order_push_queued = False
        # 自选组校验短缓存，避免每次删票都打 get_user_security_group。
        self._group_verify_cache = {}

        # 窗口移动/缩放的延迟保存任务。
        self.geometry_save_job = None

        # K 线读取状态。
        self.last_completed_end = {}
        self.last_kline_request_at = {}
        # 已成功订阅实时 5 分钟 K 的股票。
        self.subscribed_5m = set()

        # 全美股市场广度。富途 get_rise_fall_distribution 一次返回整个市场，
        # 不需要自己遍历数千只股票。
        self.market_breadth_last_request_at = None
        self.market_breadth_last_boundary = None
        self.market_breadth_up = None
        self.market_breadth_down = None
        self.market_breadth_flat = None

        # 顶部只显示一个共用 5M 边界时间（QQQ 与广度同一时钟）。
        self.ui_5m_boundary = None
        self.ui_qqq_pct_text = "-"
        self.ui_breadth_metrics_text = "待08:00"
        self.ui_breadth_state = "off"

        self.build_ui()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind(
            "<Configure>",
            self.schedule_window_geometry_save,
            add="+",
        )
        self.signal_breath_job = self.root.after(
            self.SIGNAL_BREATH_INTERVAL_MS,
            self.animate_close_signals,
        )
        self.root.after(300, self.initialize)

    # ========================================================
    # 股票集合
    # ========================================================

    def get_s_stocks(self):
        """需要进行 S 线判断的股票（当前 S 组缓存）。"""

        return list(self.stocks)

    def get_large_cap_stocks(self):
        """大盘股页当前缓存。"""

        return list(self.large_cap_stocks)

    def get_large_cap_only_stocks(self):
        """仅在大盘股、不在 S 组：只需换手率与相对强度。"""

        s_set = set(self.stocks)
        return [code for code in self.large_cap_stocks if code not in s_set]

    def get_kline_stocks(self):
        """需要实时 5M 订阅与完整 K：S 组 + 大盘股 + QQQ（相对强度同口径）。"""

        return list(dict.fromkeys(
            self.get_s_stocks()
            + self.get_large_cap_stocks()
            + [BENCHMARK_CODE]
        ))

    def needs_5m_kline(self, code):
        """S 组、大盘股或 QQQ：昨收日 K + ETH 完整 5M，相对强度同一算法。"""

        return (
            code == BENCHMARK_CODE
            or code in self.stocks
            or code in self.large_cap_stocks
        )

    def get_monitored_stocks(self):
        """S 组与大盘股页的并集，用于盘前量等共用数据。"""

        return list(dict.fromkeys(
            self.get_s_stocks() + self.get_large_cap_stocks()
        ))

    def get_all_stocks(self):
        """所有需要向富途请求数据的股票（含 QQQ 基准，不进票池表格）。"""

        return list(dict.fromkeys(
            self.get_monitored_stocks() + [BENCHMARK_CODE]
        ))

    def code_is_used(self, code):
        return code in self.stocks or code in self.large_cap_stocks

    def needs_market_data(self, code):
        """票池股票或 QQQ 基准都需要订阅/拉取行情。"""

        return self.code_is_used(code) or code == BENCHMARK_CODE

    # ========================================================
    # 行控件与显示值
    # ========================================================

    def iter_s_rows(self, code):
        stock_row = self.stock_rows.get(code)

        if stock_row is not None:
            yield stock_row

        s_vol_row = self.s_vol_rows.get(code)

        if s_vol_row is not None:
            yield s_vol_row

        large_cap_row = self.large_cap_rows.get(code)

        if large_cap_row is not None:
            yield large_cap_row

    def get_relative_strength(self, code):
        """个股相对昨收涨幅 − QQQ；缺数据返回 None。"""

        stock_pct = self.get_change_vs_prev_close_pct(code)
        qqq_pct = self.get_change_vs_prev_close_pct(BENCHMARK_CODE)

        if stock_pct is None or qqq_pct is None:
            return None

        return stock_pct - qqq_pct

    def get_pm_volume_value(self, code):
        """盘前成交量数值；缺数据返回 None。"""

        value = self.locked_volume.get(code)

        if value is None:
            value = self.pm_volume.get(code)

        try:
            value = float(value)
        except (TypeError, ValueError):
            return None

        if not pd.notna(value) or value < 0:
            return None

        return value

    def get_float_shares_value(self, code):
        """流通股本（股）；缺数据或无效返回 None。"""

        value = self.float_shares.get(code)

        try:
            value = float(value)
        except (TypeError, ValueError):
            return None

        if not pd.notna(value) or value <= 0:
            return None

        return value

    def get_pm_turnover_rate(self, code):
        """盘前换手率（%）：盘前量 / 流通股 × 100；缺数据返回 None。"""

        volume = self.get_pm_volume_value(code)
        shares = self.get_float_shares_value(code)

        if volume is None or shares is None:
            return None

        return volume / shares * 100.0

    def sort_codes_by_metric(self, codes, metric, descending=True):
        """
        按数值指标排序；缺数据的票排在末尾，并保持同步时的相对顺序。
        metric: "strength" 或 "turnover"。
        """

        scored = []
        unscored = []

        for index, code in enumerate(codes):
            if metric == "turnover":
                value = self.get_pm_turnover_rate(code)
            else:
                value = self.get_relative_strength(code)

            if value is None:
                unscored.append((index, code))
            else:
                scored.append((value, index, code))

        if descending:
            scored.sort(key=lambda item: (-item[0], item[1]))
        else:
            scored.sort(key=lambda item: (item[0], item[1]))

        return (
            [code for _, _, code in scored]
            + [code for _, code in unscored]
        )

    def sort_codes_by_relative_strength(self, codes):
        """按相对强度从高到低排序。"""

        return self.sort_codes_by_metric(codes, "strength", descending=True)

    def get_stocks_by_relative_strength(self):
        """兼容旧调用：S 组展示顺序现以下栏表头为准。"""

        return self.get_s_vol_ordered()

    def sync_stock_page(self):
        """下栏排序变化导致顺序变化时才重绘 S 线上栏，避免无意义闪烁。"""

        if not hasattr(self, "stock_table"):
            return

        desired = self.get_s_vol_ordered()
        current = list(self.stock_rows.keys())

        if desired != current:
            self.render_stock_rows()

    def get_large_cap_ordered(self):
        """大盘股页当前排序结果。"""

        return self.sort_codes_by_metric(
            self.get_large_cap_stocks(),
            self.large_cap_sort_key,
            descending=self.large_cap_sort_desc,
        )

    def get_s_vol_ordered(self):
        """S 组上下栏统一排序：以下栏表头（换手率/相对强度）为准。"""

        return self.sort_codes_by_metric(
            self.get_s_stocks(),
            self.s_vol_sort_key,
            descending=self.s_vol_sort_desc,
        )

    def set_large_cap_sort(self, key):
        """点击大盘股表头：同列切换升降序，换列默认从高到低。不写回牛牛。"""

        if key not in {"turnover", "strength"}:
            return

        if self.large_cap_sort_key == key:
            self.large_cap_sort_desc = not self.large_cap_sort_desc
        else:
            self.large_cap_sort_key = key
            self.large_cap_sort_desc = True

        self.render_large_cap_rows()
        self.persist_sort_order("large_cap")

    def set_s_vol_sort(self, key):
        """点击 S 组下栏表头：上下栏同步排序，并写回牛牛 S 组。"""

        if key not in {"turnover", "strength"}:
            return

        if self.s_vol_sort_key == key:
            self.s_vol_sort_desc = not self.s_vol_sort_desc
        else:
            self.s_vol_sort_key = key
            self.s_vol_sort_desc = True

        self.render_s_vol_rows()
        self.render_stock_rows()
        self.persist_sort_order("s")
        self.schedule_push_sort_to_futu()

    def sync_large_cap_page(self):
        """排序依据变化导致顺序变化时才重绘大盘股表。"""

        if not hasattr(self, "large_cap_table"):
            return

        if self._large_cap_rendering:
            self._large_cap_sync_pending = True
            return

        desired = self.get_large_cap_ordered()
        current = list(self.large_cap_rows.keys())

        if desired != current:
            self.render_large_cap_rows()

    def sync_s_vol_page(self):
        """排序依据变化导致顺序变化时才重绘 S 组盘前换手率表。"""

        if not hasattr(self, "s_vol_table"):
            return

        desired = self.get_s_vol_ordered()
        current = list(self.s_vol_rows.keys())

        if desired != current:
            self.render_s_vol_rows()

    def set_s_cell(self, code, key, text):
        for row in self.iter_s_rows(code):
            widget = row.get(key)

            if widget is not None:
                widget.config(text=text)


    @staticmethod
    def format_price(value):
        return "-" if value is None else f"{value:.2f}"

    def display_pm_high(self, code):
        value = self.locked_high.get(code)

        if value is None:
            value = self.pm_high.get(code)

        return self.format_price(value)

    def display_pm_volume(self, code):
        """兼容旧调用：现展示盘前换手率。"""

        return self.display_pm_turnover(code)

    def display_pm_turnover(self, code):
        text, _color = self.display_pm_turnover_cell(code)
        return text

    def display_pm_turnover_cell(self, code):
        """
        盘前换手率单元格：真实%×100 显示 + 盘前量；颜色差→红、好→绿。
        """

        rate = self.get_pm_turnover_rate(code)
        volume = self.get_pm_volume_value(code)

        if rate is None:
            if volume is not None:
                return f"—·{format_share_volume(volume)}", self.TEXT_MUTED

            return "-", self.TEXT_MUTED

        text = format_pm_turnover_display(rate, volume)
        color = turnover_rate_color(
            rate,
            self.SIGNAL_RED,
            self.SIGNAL_YELLOW,
            self.SIGNAL_GREEN,
        ) or self.TEXT_MUTED

        return text, color

    def refresh_pm_turnover_cell(self, code):
        text, color = self.display_pm_turnover_cell(code)

        for row in self.iter_s_rows(code):
            widget = row.get("volume")

            if widget is not None:
                widget.config(text=text, fg=color)

    def refresh_pm_turnover_cells(self, codes=None):
        if codes is None:
            codes = self.get_monitored_stocks()

        for code in dict.fromkeys(codes):
            self.refresh_pm_turnover_cell(code)

    def pm_volume_is_locked(self, code):
        if code not in self.locked_volume:
            return False

        return self.get_pm_volume_value(code) is not None

    def needs_turnover_metrics(self, code):
        return (
            self.get_float_shares_value(code) is None
            or self.get_pm_volume_value(code) is None
        )

    def ensure_turnover_metrics(self, codes=None, sync_tables=True):
        """
        补齐换手率所需数据：流通股本 + 盘前成交量，并刷新对应单元格。

        大盘股页很多票只在这里出现，切换页面或同步后需要主动补拉。
        """

        if codes is None:
            codes = self.get_monitored_stocks()

        pending = [
            code for code in dict.fromkeys(codes)
            if code in self.get_monitored_stocks() and self.needs_turnover_metrics(code)
        ]

        if not pending:
            self.refresh_pm_turnover_cells(codes)
            return

        self.load_float_shares(codes=pending)

        still_missing_volume = [
            code for code in pending
            if self.get_pm_volume_value(code) is None
        ]

        if still_missing_volume:
            now = eastern_now()

            if now.time() < PRE_LOCK_TIME:
                self.refresh_pm(
                    self.session_day,
                    codes=still_missing_volume,
                    sync_tables=False,
                )
            else:
                self.load_and_lock_pm(
                    self.session_day,
                    codes=still_missing_volume,
                    sync_tables=False,
                )

        self.refresh_pm_turnover_cells(codes)

        if sync_tables:
            self.sync_s_vol_page()
            self.sync_large_cap_page()

    def load_large_cap_snapshot_metrics(self, codes=None, force=False):
        """一批快照补齐大盘股流通股（相对强度改走与 S 组相同的昨收/5M）。"""

        if codes is None:
            codes = self.get_large_cap_stocks()

        targets = [
            code for code in dict.fromkeys(codes)
            if code in self.large_cap_stocks
        ]

        if not targets:
            return

        shares_updated = []

        for batch in self.chunk_list(targets, FUTU_SNAPSHOT_BATCH_SIZE):
            try:
                ret, data = self.ctx.get_market_snapshot(list(batch))
            except Exception as error:
                print(f"大盘股快照异常：{error}")
                continue

            if ret != RET_OK:
                print(f"大盘股快照失败：{data}")
                continue

            if (
                data is None
                or getattr(data, "empty", True)
                or "code" not in getattr(data, "columns", [])
            ):
                continue

            columns = data.columns

            for _, row in data.iterrows():
                code = str(row["code"])

                if not force and self.get_float_shares_value(code) is not None:
                    continue

                shares = extract_float_shares_from_snapshot(row, columns)

                if shares is not None:
                    self.float_shares[code] = shares
                    shares_updated.append(code)

        if shares_updated:
            print(f"大盘股流通股已更新 {len(set(shares_updated))} 只")

    def ensure_large_cap_page_metrics(self, codes=None, sync_tables=True):
        """大盘股页：盘前换手率（快照流通股+盘前量）+ 相对强度（与 S 组同 5M 口径）。"""

        if codes is None:
            codes = self.get_large_cap_stocks()
        else:
            codes = [
                code for code in dict.fromkeys(codes)
                if code in self.large_cap_stocks
            ]

        if not codes:
            return

        self.load_large_cap_snapshot_metrics(codes, force=True)
        self.ensure_large_cap_strength_data(codes)

        missing_volume = [
            code for code in codes
            if self.get_pm_volume_value(code) is None
        ]

        if missing_volume:
            now = eastern_now()

            if now.time() < PRE_LOCK_TIME:
                self.refresh_pm(
                    self.session_day,
                    codes=missing_volume,
                    sync_tables=False,
                )
            else:
                self.load_and_lock_pm(
                    self.session_day,
                    codes=missing_volume,
                    sync_tables=False,
                )

        for code in codes:
            self.refresh_pm_turnover_cell(code)
            self.update_vs_qqq(code, sync_tables=False)

        if sync_tables:
            self.sync_large_cap_page()
            overlap = [code for code in codes if code in self.stocks]

            if overlap:
                self.sync_s_vol_page()

    def ensure_large_cap_strength_data(self, codes=None):
        """大盘股相对强度：与 S 组同一链路（昨收日 K + ETH 完整 5M）。"""

        if codes is None:
            codes = self.get_large_cap_stocks()
        else:
            codes = [
                code for code in dict.fromkeys(codes)
                if code in self.large_cap_stocks
            ]

        if not codes:
            return

        targets = list(dict.fromkeys(codes + [BENCHMARK_CODE]))
        self.ensure_5m_subscription(targets)
        self.load_previous_closes(codes=targets)

        now = eastern_now()

        if now.time() >= FIRST_5M_END:
            self.load_latest_completed_bars(force=False, codes=targets)

    def display_pm_low(self, code):
        value = self.get_premarket_low(code)
        return self.format_price(value)

    def get_premarket_low(self, code):
        """优先使用锁定值 / 手动覆盖值，其次用盘前统计值。"""

        low = self.locked_low.get(code)

        if low is None:
            low = self.pm_low.get(code)

        return low

    def display_previous_close(self, code):
        return self.format_price(self.previous_close.get(code))

    def display_latest_close(self, code):
        return self.format_price(self.latest_close.get(code))

    def get_change_vs_prev_close_pct(self, code):
        """
        相对昨收的涨幅百分比。

        现价取最新完整 5M 收盘价，仅作同步采样点；
        涨幅口径是 (现价 - 昨收) / 昨收，不是单根 5 分钟 K 的涨跌幅。
        """

        previous = self.previous_close.get(code)
        latest = self.latest_close.get(code)

        try:
            previous = float(previous)
            latest = float(latest)
        except (TypeError, ValueError):
            return None

        if (
            not pd.notna(previous)
            or not pd.notna(latest)
            or previous <= 0
            or latest <= 0
        ):
            return None

        return (latest / previous - 1.0) * 100.0

    def display_vs_qqq(self, code):
        """
        个股相对昨收涨幅 − QQQ 相对昨收涨幅。

        正数表示同期强于 QQQ，负数表示弱于 QQQ。
        """

        stock_pct = self.get_change_vs_prev_close_pct(code)
        qqq_pct = self.get_change_vs_prev_close_pct(BENCHMARK_CODE)

        if stock_pct is None or qqq_pct is None:
            return "-", self.TEXT_MUTED

        diff = stock_pct - qqq_pct

        if diff > 0:
            color = self.SIGNAL_GREEN
        elif diff < 0:
            color = self.SIGNAL_RED
        else:
            color = self.TEXT_SECONDARY

        return f"{diff:+.2f}%", color

    def update_vs_qqq(self, code, sync_tables=True):
        text, color = self.display_vs_qqq(code)

        for row in self.iter_s_rows(code):
            widget = row.get("vs_qqq")

            if widget is not None:
                widget.config(text=text, fg=color)

        if sync_tables:
            self.sync_stock_page()
            self.sync_s_vol_page()
            self.sync_large_cap_page()

    def refresh_all_vs_qqq(self):
        for code in self.get_monitored_stocks():
            self.update_vs_qqq(code, sync_tables=False)

        self.sync_stock_page()
        self.sync_s_vol_page()
        self.sync_large_cap_page()


    # ========================================================
    # 界面总布局
    # ========================================================

    def build_ui(self):
        header = tk.Frame(self.root, bg=self.APP_BG)
        header.pack(fill=tk.X, padx=6, pady=(5, 3))

        title_row = tk.Frame(header, bg=self.APP_BG)
        title_row.pack(fill=tk.X)

        tk.Label(
            title_row,
            text="盘前 S 线",
            bg=self.APP_BG,
            fg=self.TEXT_PRIMARY,
            font=("微软雅黑", 11, "bold"),
        ).pack(side=tk.LEFT)

        self.kline_status_label = tk.Label(
            title_row,
            text="5M --:-- · QQQ -",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=("微软雅黑", 8),
        )
        self.kline_status_label.pack(side=tk.RIGHT)

        breadth_row = tk.Frame(header, bg=self.APP_BG)
        breadth_row.pack(fill=tk.X, pady=(2, 0))

        self.market_breadth_frame = tk.Frame(
            breadth_row,
            bg=self.APP_BG,
        )
        self.market_breadth_frame.pack(side=tk.LEFT)

        self.market_breadth_canvas = tk.Canvas(
            self.market_breadth_frame,
            width=14,
            height=14,
            bg=self.APP_BG,
            highlightthickness=0,
            bd=0,
        )
        self.market_breadth_canvas.pack(side=tk.LEFT, padx=(0, 3))

        self.market_breadth_circle = self.market_breadth_canvas.create_oval(
            3,
            3,
            11,
            11,
            fill=self.SIGNAL_OFF,
            outline=self.SIGNAL_OFF,
        )

        self.market_breadth_label = tk.Label(
            self.market_breadth_frame,
            text="广度：待08:00",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=("微软雅黑", 8, "bold"),
        )
        self.market_breadth_label.pack(side=tk.LEFT)

        tk.Frame(
            self.root,
            height=1,
            bg=self.ACCENT_BLUE,
        ).pack(fill=tk.X, padx=7, pady=(0, 5))

        sync_bar = tk.Frame(self.root, bg=self.APP_BG)
        sync_bar.pack(fill=tk.X, padx=8, pady=(0, 5))

        self.sync_button = tk.Button(
            sync_bar,
            text="同步 S",
            bg=self.ACCENT_BLUE,
            fg="#FFFFFF",
            activebackground=self.BUTTON_ACTIVE_BG,
            activeforeground="#FFFFFF",
            disabledforeground="#E9EEF5",
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=3,
            font=("微软雅黑", 9, "bold"),
            command=self.sync_s_group_from_futu,
        )
        self.sync_button.pack(side=tk.LEFT)

        self.reorder_button = tk.Button(
            sync_bar,
            text="写回排序",
            bg=self.HEADER_BG,
            fg=self.TEXT_PRIMARY,
            activebackground=self.BORDER_BG,
            activeforeground=self.TEXT_PRIMARY,
            disabledforeground=self.TEXT_MUTED,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=3,
            font=("微软雅黑", 9, "bold"),
            command=lambda: self.push_current_sort_to_futu(force=False),
        )
        self.reorder_button.pack(side=tk.LEFT, padx=(6, 0))

        self.clear_large_cap_button = tk.Button(
            sync_bar,
            text="清空",
            bg=self.SIGNAL_RED,
            fg="#FFFFFF",
            activebackground="#C62828",
            activeforeground="#FFFFFF",
            disabledforeground="#F5D0D0",
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=3,
            font=("微软雅黑", 9, "bold"),
            command=self.clear_large_cap_group,
        )

        self.sync_status_label = tk.Label(
            sync_bar,
            text=f"从牛牛组 {FUTU_WATCH_GROUP_NAME} 拉取；点表头「删」一键清空",
            anchor="w",
            justify=tk.LEFT,
            wraplength=260,
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=("微软雅黑", 9),
        )
        self.sync_status_label.pack(
            side=tk.LEFT,
            fill=tk.X,
            expand=True,
            padx=(8, 0),
        )

        page_bar = tk.Frame(self.root, bg=self.APP_BG)
        page_bar.pack(fill=tk.X, padx=8, pady=(0, 5))

        self.page_s_button = tk.Button(
            page_bar,
            text="S组",
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=3,
            font=("微软雅黑", 9, "bold"),
            command=lambda: self.show_page("s"),
        )
        self.page_s_button.pack(side=tk.LEFT)

        self.page_large_cap_button = tk.Button(
            page_bar,
            text="大盘股",
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            padx=8,
            pady=3,
            font=("微软雅黑", 9, "bold"),
            command=lambda: self.show_page("large_cap"),
        )
        self.page_large_cap_button.pack(side=tk.LEFT, padx=(6, 0))

        self.page_hint_label = tk.Label(
            page_bar,
            text="",
            anchor="w",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=("微软雅黑", 8),
        )
        self.page_hint_label.pack(
            side=tk.LEFT,
            fill=tk.X,
            expand=True,
            padx=(8, 0),
        )

        main = tk.Frame(self.root, bg=self.APP_BG)
        main.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=1)

        # ---------------- S 组：上栏 S 线，下栏盘前换手率（固定 1:1） ----------------
        self.all_page = tk.Frame(main, bg=self.APP_BG)
        self.all_page.grid(row=0, column=0, sticky="nsew")
        self.all_page.grid_rowconfigure(0, weight=1, uniform="s_split")
        self.all_page.grid_rowconfigure(1, weight=1, uniform="s_split")
        self.all_page.grid_columnconfigure(0, weight=1)

        stock_group = self.create_panel(
            self.all_page,
            "S线 · 盘高/盘低/5M收 · 顺序跟随下栏",
        )
        stock_group.grid(row=0, column=0, sticky="nsew", pady=(0, 2))
        (
            self.stock_canvas,
            self.stock_table,
            self.stock_window,
        ) = self.create_scroll_table(stock_group, height=220)

        s_vol_group = self.create_panel(
            self.all_page,
            "盘前换手率/相对强度 · 点表头排序（上下栏同步）",
        )
        s_vol_group.grid(row=1, column=0, sticky="nsew", pady=(2, 0))
        (
            self.s_vol_canvas,
            self.s_vol_table,
            self.s_vol_window_item,
        ) = self.create_scroll_table(s_vol_group, height=220)

        self.render_stock_rows()
        self.render_s_vol_rows()

        # ---------------- 大盘股页 ----------------
        self.large_cap_page = tk.Frame(main, bg=self.APP_BG)
        self.large_cap_page.grid(row=0, column=0, sticky="nsew")

        large_cap_group = self.create_panel(
            self.large_cap_page,
            "大盘股 · 点表头排序 · 点加入写入 S",
        )
        large_cap_group.pack(fill=tk.BOTH, expand=True)

        (
            self.large_cap_canvas,
            self.large_cap_table,
            self.large_cap_window_item,
        ) = self.create_scroll_table(large_cap_group, height=420)

        self.render_large_cap_rows()
        self.show_page("s")
        self.update_all_code_highlights()
        self.paint_header_status()

        # Windows / macOS 鼠标滚轮以及 Linux 滚轮事件。
        # 只有鼠标所在的表格区域会滚动。
        self.root.bind_all("<MouseWheel>", self.on_table_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self.on_table_mousewheel, add="+")
        self.root.bind_all("<Button-5>", self.on_table_mousewheel, add="+")

    def style_page_button(self, button, active):
        if active:
            button.config(
                bg=self.ACCENT_BLUE,
                fg="#FFFFFF",
                activebackground=self.BUTTON_ACTIVE_BG,
                activeforeground="#FFFFFF",
            )
        else:
            button.config(
                bg=self.HEADER_BG,
                fg=self.TEXT_SECONDARY,
                activebackground=self.BORDER_BG,
                activeforeground=self.TEXT_PRIMARY,
            )

    def show_page(self, page):
        """切换 S 组与大盘股页面。"""

        if page not in {"s", "large_cap"}:
            return

        self.current_page = page

        if page == "s":
            self.all_page.tkraise()
            self.page_hint_label.config(
                text=f"{FUTU_WATCH_GROUP_NAME}组 · {len(self.stocks)} 只"
            )
            if hasattr(self, "sync_button"):
                self.sync_button.config(
                    text="同步 S",
                    command=self.sync_s_group_from_futu,
                )
            self.set_sync_status(
                f"从牛牛组 {FUTU_WATCH_GROUP_NAME} 拉取；下栏排序驱动上栏，并可写回牛牛"
            )
            if hasattr(self, "reorder_button"):
                self.reorder_button.pack(
                    side=tk.LEFT,
                    padx=(6, 0),
                    after=self.sync_button,
                )
            if hasattr(self, "clear_large_cap_button"):
                self.clear_large_cap_button.pack_forget()
        else:
            self.large_cap_page.tkraise()
            self.page_hint_label.config(
                text=f"{FUTU_SCREENER_GROUP_NAME} · {len(self.large_cap_stocks)} 只"
            )
            if hasattr(self, "sync_button"):
                self.sync_button.config(
                    text="同步大盘股",
                    command=self.sync_large_cap_from_futu,
                )
            if hasattr(self, "reorder_button"):
                self.reorder_button.pack_forget()
            if hasattr(self, "clear_large_cap_button"):
                self.clear_large_cap_button.pack(
                    side=tk.LEFT,
                    padx=(6, 0),
                    after=self.sync_button,
                )
            self.set_sync_status(
                "同步拉取；点「加入」写入 S；点「清空」移出组内股票（不写回排序）"
            )
            self.ensure_large_cap_page_metrics(
                self.get_large_cap_stocks(),
                sync_tables=False,
            )

        self.style_page_button(self.page_s_button, page == "s")
        self.style_page_button(self.page_large_cap_button, page == "large_cap")

    def create_panel(self, parent, title):
        return tk.LabelFrame(
            parent,
            text=title,
            bg=self.PANEL_BG,
            fg=self.TEXT_PRIMARY,
            font=("微软雅黑", 10, "bold"),
            bd=1,
            relief=tk.SOLID,
            highlightthickness=0,
            padx=5,
            pady=5,
        )


    def create_scroll_table(self, parent, height):
        """
        创建无可见右侧滚动条的表格。

        区域高度由外层可拖动分割线控制；当股票行超过当前区域时，
        把鼠标放在该表格内并滚动滚轮即可上下浏览。
        """

        body = tk.Frame(parent, bg=self.PANEL_BG)
        body.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(
            body,
            bg=self.TABLE_BG,
            highlightthickness=0,
            bd=0,
            height=height,
        )
        canvas.pack(fill=tk.BOTH, expand=True)

        table = tk.Frame(canvas, bg=self.TABLE_BG)
        window = canvas.create_window(
            (0, 0),
            window=table,
            anchor="nw",
        )

        # 给事件目标向上查找时留下所属 Canvas 标记。
        body._scroll_canvas = canvas
        canvas._scroll_canvas = canvas
        table._scroll_canvas = canvas

        table.bind(
            "<Configure>",
            lambda _event, current_canvas=canvas: current_canvas.configure(
                scrollregion=current_canvas.bbox("all")
            ),
        )
        canvas.bind(
            "<Configure>",
            lambda event, current_canvas=canvas, current_window=window: (
                current_canvas.itemconfigure(current_window, width=event.width)
            ),
        )

        return canvas, table, window

    def find_scroll_canvas(self, widget):
        """从鼠标所在控件向父级查找其所属表格 Canvas。"""

        current = widget

        while current is not None:
            canvas = getattr(current, "_scroll_canvas", None)

            if canvas is not None:
                return canvas

            current = getattr(current, "master", None)

        return None

    def on_table_mousewheel(self, event):
        """只滚动鼠标当前所在的票池表格，不显示右侧竖向滚动条。"""

        canvas = self.find_scroll_canvas(event.widget)

        if canvas is None:
            return None

        region = canvas.bbox("all")

        if not region or region[3] <= canvas.winfo_height():
            return None

        if getattr(event, "num", None) == 4:
            units = -3
        elif getattr(event, "num", None) == 5:
            units = 3
        else:
            delta = getattr(event, "delta", 0)

            if delta == 0:
                return None

            # Windows 常见为 ±120，macOS 可能返回较小连续值。
            units = -int(delta / 120) * 3

            if units == 0:
                units = -1 if delta > 0 else 1

        canvas.yview_scroll(units, "units")
        return "break"

    def restore_window_geometry(self, default_geometry):
        """恢复位置和高度，但旧版保存的宽度统一压缩到390像素。"""

        geometry = default_geometry

        try:
            saved = WINDOW_GEOMETRY_FILE.read_text(
                encoding="utf-8"
            ).strip()

            match = re.fullmatch(
                r"(\d+)x(\d+)([+-]\d+)([+-]\d+)",
                saved,
            )

            if match:
                _saved_width, saved_height, x_pos, y_pos = match.groups()
                height = max(
                    620,
                    min(
                        int(saved_height),
                        self.root.winfo_screenheight(),
                    ),
                )
                geometry = f"390x{height}{x_pos}{y_pos}"

        except (FileNotFoundError, OSError, ValueError):
            pass

        self.root.geometry(geometry)

    def schedule_window_geometry_save(self, event=None):
        """窗口移动或缩放后延迟保存，避免拖动过程中频繁写文件。"""

        if self.closed:
            return

        if event is not None and event.widget is not self.root:
            return

        if self.geometry_save_job is not None:
            try:
                self.root.after_cancel(self.geometry_save_job)
            except tk.TclError:
                pass

        self.geometry_save_job = self.root.after(
            500,
            self.save_window_geometry,
        )

    def save_window_geometry(self):
        """保存当前窗口宽高和屏幕位置。"""

        self.geometry_save_job = None

        try:
            self.root.update_idletasks()
            WINDOW_GEOMETRY_FILE.write_text(
                self.root.geometry(),
                encoding="utf-8",
            )
        except (tk.TclError, OSError) as error:
            print(f"保存窗口位置和大小失败：{error}")

    # ========================================================
    # S 线表格
    # ========================================================

    def _configure_table_columns(self, parent, weights, minimums, uniform):
        for column, (weight, minimum) in enumerate(zip(weights, minimums)):
            parent.grid_columnconfigure(
                column,
                weight=weight,
                minsize=minimum,
                uniform=uniform,
            )

    def _make_cell_label(self, parent, text, color, row_number, column):
        label = tk.Label(
            parent,
            text=text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=1,
            highlightbackground=self.BORDER_BG,
            pady=3,
            padx=1,
            bg=self.NORMAL_BG,
            fg=color,
            font=("Consolas", 10),
        )
        label.grid(row=row_number, column=column, sticky="nsew")
        return label

    def _make_action_label(self, parent, text, row_number, column, enabled, bg, fg):
        label = tk.Label(
            parent,
            text=text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=1,
            highlightbackground=self.BORDER_BG,
            pady=3,
            padx=1,
            bg=bg,
            fg=fg,
            font=("微软雅黑", 9, "bold"),
            cursor=("hand2" if enabled else "arrow"),
        )
        label.grid(row=row_number, column=column, sticky="nsew")
        return label

    def build_s_header(self, parent):
        headers = ["股票", "盘高", "盘低", "5M收", "较QQQ", "删"]
        weights = [16, 15, 15, 16, 18, 8]
        minimums = [48, 50, 50, 54, 60, 32]

        for column, header in enumerate(headers):
            is_clear_all = header == "删"
            label = tk.Label(
                parent,
                text=header,
                bg=self.HEADER_BG,
                fg=self.SIGNAL_RED if is_clear_all else self.TEXT_SECONDARY,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                pady=3,
                font=("微软雅黑", 9, "bold"),
                cursor="hand2" if is_clear_all else "arrow",
            )
            label.grid(row=0, column=column, sticky="nsew")

            if is_clear_all:
                label.bind(
                    "<Button-1>",
                    lambda _event: self.clear_s_group(),
                )

        self._configure_table_columns(parent, weights, minimums, "s_table")

    def build_large_cap_header(self, parent):
        headers = [
            ("股票", None),
            ("盘前换手率", "turnover"),
            ("相对强度", "strength"),
            ("加入", None),
        ]
        weights = [18, 22, 22, 12]
        minimums = [52, 92, 68, 40]
        arrow = "↓" if self.large_cap_sort_desc else "↑"

        for column, (title, sort_key) in enumerate(headers):
            active = sort_key is not None and sort_key == self.large_cap_sort_key
            text = f"{title}{arrow}" if active else title
            label = tk.Label(
                parent,
                text=text,
                bg=self.HEADER_BG,
                fg=self.ACCENT_BLUE if active else self.TEXT_SECONDARY,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                pady=3,
                font=("微软雅黑", 9, "bold"),
                cursor=("hand2" if sort_key is not None else "arrow"),
            )
            label.grid(row=0, column=column, sticky="nsew")

            if sort_key is not None:
                label.bind(
                    "<Button-1>",
                    lambda _event, key=sort_key: self.set_large_cap_sort(key),
                )

        self._configure_table_columns(parent, weights, minimums, "large_cap_table")

    def build_s_vol_header(self, parent):
        headers = [
            ("股票", None),
            ("盘前换手率", "turnover"),
            ("相对强度", "strength"),
            ("删", None),
        ]
        weights = [18, 22, 22, 12]
        minimums = [52, 92, 68, 40]
        arrow = "↓" if self.s_vol_sort_desc else "↑"

        for column, (title, sort_key) in enumerate(headers):
            is_clear_all = title == "删"
            active = sort_key is not None and sort_key == self.s_vol_sort_key
            text = f"{title}{arrow}" if active else title
            label = tk.Label(
                parent,
                text=text,
                bg=self.HEADER_BG,
                fg=(
                    self.SIGNAL_RED if is_clear_all
                    else (self.ACCENT_BLUE if active else self.TEXT_SECONDARY)
                ),
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                pady=3,
                font=("微软雅黑", 9, "bold"),
                cursor=(
                    "hand2"
                    if sort_key is not None or is_clear_all
                    else "arrow"
                ),
            )
            label.grid(row=0, column=column, sticky="nsew")

            if sort_key is not None:
                label.bind(
                    "<Button-1>",
                    lambda _event, key=sort_key: self.set_s_vol_sort(key),
                )

            if is_clear_all:
                label.bind(
                    "<Button-1>",
                    lambda _event: self.clear_s_group(),
                )

        self._configure_table_columns(parent, weights, minimums, "s_vol_table")

    def create_s_row(self, parent, row_number, code):
        row = {}
        vs_text, vs_color = self.display_vs_qqq(code)

        values = [
            ("code", short_code(code), self.TEXT_PRIMARY),
            ("high", self.display_pm_high(code), self.TEXT_PRIMARY),
            ("low", self.display_pm_low(code), self.TEXT_PRIMARY),
            ("close", self.display_latest_close(code), self.TEXT_PRIMARY),
            ("vs_qqq", vs_text, vs_color),
        ]

        for column, (key, value, color) in enumerate(values):
            label = self._make_cell_label(parent, value, color, row_number, column)
            row[key] = label

            if key == "code":
                label.config(cursor="hand2")
                label.bind(
                    "<Button-1>",
                    lambda _event, stock=code: self.toggle_manual_highlight(stock),
                )
                self.bind_code_hover(label, code)

            if key == "low":
                label.config(cursor="hand2")
                label.bind(
                    "<Double-Button-1>",
                    lambda _event, stock=code, widget=label: (
                        self.begin_edit_pm_low(stock, widget)
                    ),
                )

        action = self._make_action_label(
            parent,
            "删",
            row_number,
            5,
            enabled=True,
            bg=self.SIGNAL_RED,
            fg="#FFFFFF",
        )
        row["action"] = action
        action.bind(
            "<Button-1>",
            lambda _event, stock=code: self.remove_stock_from_s_group(stock),
        )

        return row

    def create_large_cap_row(self, parent, row_number, code):
        row = {}
        vs_text, vs_color = self.display_vs_qqq(code)
        turnover_text, turnover_color = self.display_pm_turnover_cell(code)

        values = [
            ("code", short_code(code), self.TEXT_PRIMARY),
            ("volume", turnover_text, turnover_color),
            ("vs_qqq", vs_text, vs_color),
        ]

        for column, (key, value, color) in enumerate(values):
            label = self._make_cell_label(parent, value, color, row_number, column)
            row[key] = label

            if key == "code":
                label.config(font=("微软雅黑", 10))

        already = code in self.stocks
        action = self._make_action_label(
            parent,
            "已入S" if already else "加入",
            row_number,
            3,
            enabled=not already,
            bg=self.HEADER_BG if already else self.ACCENT_BLUE,
            fg=self.TEXT_MUTED if already else "#FFFFFF",
        )
        row["action"] = action

        if not already:
            action.bind(
                "<Button-1>",
                lambda _event, stock=code: self.add_stock_to_s_group(stock),
            )

        return row

    def create_s_vol_row(self, parent, row_number, code):
        """S 组盘前换手率行：与大盘股同列，操作列为删。"""

        row = {}
        vs_text, vs_color = self.display_vs_qqq(code)
        turnover_text, turnover_color = self.display_pm_turnover_cell(code)

        values = [
            ("code", short_code(code), self.TEXT_PRIMARY),
            ("volume", turnover_text, turnover_color),
            ("vs_qqq", vs_text, vs_color),
        ]

        for column, (key, value, color) in enumerate(values):
            label = self._make_cell_label(parent, value, color, row_number, column)
            row[key] = label

            if key == "code":
                label.config(cursor="hand2", font=("微软雅黑", 10))
                label.bind(
                    "<Button-1>",
                    lambda _event, stock=code: self.toggle_manual_highlight(stock),
                )
                self.bind_code_hover(label, code)

        action = self._make_action_label(
            parent,
            "删",
            row_number,
            3,
            enabled=True,
            bg=self.SIGNAL_RED,
            fg="#FFFFFF",
        )
        row["action"] = action
        action.bind(
            "<Button-1>",
            lambda _event, stock=code: self.remove_stock_from_s_group(stock),
        )

        return row

    def update_large_cap_membership_action(self, code):
        """只更新大盘股行的「加入/已入S」，避免整表重建。"""

        row = self.large_cap_rows.get(code)

        if row is None:
            return

        action = row.get("action")

        if action is None:
            return

        already = code in self.stocks
        action.unbind("<Button-1>")

        if already:
            action.config(
                text="已入S",
                bg=self.HEADER_BG,
                fg=self.TEXT_MUTED,
                cursor="arrow",
            )
        else:
            action.config(
                text="加入",
                bg=self.ACCENT_BLUE,
                fg="#FFFFFF",
                cursor="hand2",
            )
            action.bind(
                "<Button-1>",
                lambda _event, stock=code: self.add_stock_to_s_group(stock),
            )

    def update_large_cap_membership_actions(self, codes):
        for code in codes:
            self.update_large_cap_membership_action(code)

    def refresh_s_pool_tables(self, membership_codes=None):
        """S 票池变更后同时刷新上下两栏；大盘股只改受影响行的加入按钮。"""

        self.render_stock_rows(refresh_highlights=False)
        self.render_s_vol_rows(refresh_highlights=False)

        if membership_codes:
            self.update_large_cap_membership_actions(membership_codes)

        self.refresh_page_hint()

    def render_stock_rows(self, refresh_highlights=True):
        """重建 S 线表格行（顺序与下栏一致，以下栏表头为准）。"""

        if not hasattr(self, "stock_table"):
            return

        self.cancel_edit_pm_low()

        for child in self.stock_table.winfo_children():
            child.destroy()

        self.stock_rows.clear()
        self.build_s_header(self.stock_table)

        if not self.stocks:
            tk.Label(
                self.stock_table,
                text="票池为空 · 请点「同步 S」从牛牛拉取",
                bg=self.TABLE_BG,
                fg=self.TEXT_MUTED,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                font=("微软雅黑", 9),
            ).grid(row=1, column=0, columnspan=6, sticky="nsew")
            if refresh_highlights:
                self.update_all_code_highlights()
            return

        ordered = self.get_s_vol_ordered()

        for row_number, code in enumerate(ordered, start=1):
            self.stock_rows[code] = self.create_s_row(
                parent=self.stock_table,
                row_number=row_number,
                code=code,
            )
            self.apply_close_signal_style(code)

        if refresh_highlights:
            self.update_all_code_highlights()

    def render_large_cap_rows(self, refresh_highlights=True):
        """重建大盘股表格行（按当前表头排序）；股票多时分批创建，避免卡死。"""

        if not hasattr(self, "large_cap_table"):
            return

        self._large_cap_render_token += 1
        token = self._large_cap_render_token
        self._large_cap_rendering = True
        self._large_cap_sync_pending = False

        for child in self.large_cap_table.winfo_children():
            child.destroy()

        self.large_cap_rows.clear()
        self.build_large_cap_header(self.large_cap_table)

        if not self.large_cap_stocks:
            tk.Label(
                self.large_cap_table,
                text="票池为空 · 请点「同步大盘股」",
                bg=self.TABLE_BG,
                fg=self.TEXT_MUTED,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                font=("微软雅黑", 9),
            ).grid(row=1, column=0, columnspan=4, sticky="nsew")
            self._large_cap_rendering = False
            if refresh_highlights:
                self.update_all_code_highlights()
            return

        ordered = self.get_large_cap_ordered()
        self._render_large_cap_batch(
            ordered,
            start=0,
            token=token,
            refresh_highlights=refresh_highlights,
        )

    def _render_large_cap_batch(
        self,
        ordered,
        start,
        token,
        refresh_highlights,
        batch_size=30,
    ):
        if self.closed or token != self._large_cap_render_token:
            return

        end = min(start + batch_size, len(ordered))

        for row_number, code in enumerate(
            ordered[start:end],
            start=start + 1,
        ):
            self.large_cap_rows[code] = self.create_large_cap_row(
                parent=self.large_cap_table,
                row_number=row_number,
                code=code,
            )

        if end < len(ordered):
            self.root.after(
                1,
                lambda: self._render_large_cap_batch(
                    ordered,
                    end,
                    token,
                    refresh_highlights,
                    batch_size,
                ),
            )
            return

        self._large_cap_rendering = False

        if refresh_highlights:
            for code in ordered:
                self.update_code_highlight(code)
                self.apply_pm_low_style(code)

        self.refresh_pm_turnover_cells(ordered)

        if self._large_cap_sync_pending:
            self._large_cap_sync_pending = False
            self.sync_large_cap_page()

    def render_s_vol_rows(self, refresh_highlights=True):
        """重建 S 组盘前换手率表格行（与大盘股同布局）。"""

        if not hasattr(self, "s_vol_table"):
            return

        for child in self.s_vol_table.winfo_children():
            child.destroy()

        self.s_vol_rows.clear()
        self.build_s_vol_header(self.s_vol_table)

        if not self.stocks:
            tk.Label(
                self.s_vol_table,
                text="票池为空 · 请点「同步 S」从牛牛拉取",
                bg=self.TABLE_BG,
                fg=self.TEXT_MUTED,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                font=("微软雅黑", 9),
            ).grid(row=1, column=0, columnspan=4, sticky="nsew")
            if refresh_highlights:
                self.update_all_code_highlights()
            return

        ordered = self.get_s_vol_ordered()

        for row_number, code in enumerate(ordered, start=1):
            self.s_vol_rows[code] = self.create_s_vol_row(
                parent=self.s_vol_table,
                row_number=row_number,
                code=code,
            )

        if refresh_highlights:
            self.update_all_code_highlights()

    # ========================================================
    # 股票代码高亮
    # ========================================================

    def save_manual_highlights(self):
        save_daily_highlights(
            MANUAL_HIGHLIGHTS_FILE,
            self.session_day,
            self.manual_highlighted_codes,
        )

    def save_touched_pm_lows(self):
        save_daily_highlights(
            TOUCHED_PM_LOWS_FILE,
            self.session_day,
            self.touched_pm_low_codes,
        )

    def save_manual_pm_lows(self):
        save_daily_pm_lows(
            MANUAL_PM_LOWS_FILE,
            self.session_day,
            self.manual_pm_lows,
        )

    def toggle_manual_highlight(self, code):
        """点击代码，切换手动“重点关注”标签。"""

        if code in self.manual_highlighted_codes:
            self.manual_highlighted_codes.remove(code)
            # 取消点绿后，不再参与开盘触及检测；橙色底熄灭。
            # 当日触及记录仍保留，重新点绿后仍可再检开盘触及。
            if self.opening_low_touch_state.get(code, False):
                self.opening_low_touch_state[code] = False
                self.apply_pm_low_style(code)
        else:
            self.manual_highlighted_codes.add(code)

        self.save_manual_highlights()
        self.update_code_highlight(code)

    def update_code_highlight(self, code):
        # 仅保留手动重点标签。
        # 已移除“盘前低点 > 昨日收盘价”自动变绿，避免误标。
        manual = code in self.manual_highlighted_codes
        background = self.ATTENTION_BG if manual else self.NORMAL_BG

        for row in self.iter_s_rows(code):
            widget = row.get("code")

            if widget is None:
                continue

            widget.config(
                bg=background,
                fg=(self.ATTENTION_FG if manual else self.TEXT_PRIMARY),
                font=(
                    "微软雅黑",
                    10,
                    "bold" if manual else "normal",
                ),
            )

    def apply_pm_low_style(self, code):
        """盘低单元格：触及橙 > 手动蓝 > 默认白。"""

        touched = self.opening_low_touch_state.get(code, False)
        manual = code in self.manual_pm_lows

        if touched:
            background = self.TOUCH_LOW_BG
            foreground = self.TOUCH_LOW_FG
        elif manual:
            background = self.MANUAL_LOW_BG
            foreground = self.MANUAL_LOW_FG
        else:
            background = self.NORMAL_BG
            foreground = self.TEXT_PRIMARY

        for row in self.iter_s_rows(code):
            widget = row.get("low")

            if widget is None:
                continue

            try:
                if not widget.winfo_exists():
                    continue
            except tk.TclError:
                continue

            widget.config(bg=background, fg=foreground)

    def refresh_pm_low_cell(self, code):
        """刷新盘低显示文字与底色。"""

        text = self.display_pm_low(code)

        for row in self.iter_s_rows(code):
            widget = row.get("low")

            if widget is None:
                continue

            try:
                if widget.winfo_exists():
                    widget.config(text=text)
            except tk.TclError:
                continue

        self.apply_pm_low_style(code)

    def begin_edit_pm_low(self, code, label):
        """双击盘低单元格，原地编辑价格。"""

        if self.closed:
            return

        if self._editing_pm_low is not None:
            self.commit_edit_pm_low()

            if self._editing_pm_low is not None:
                return

        try:
            if not label.winfo_exists():
                return
        except tk.TclError:
            return

        grid_info = label.grid_info()

        if not grid_info:
            return

        current = self.get_premarket_low(code)
        initial = "" if current is None else f"{float(current):.2f}"

        parent = label.master
        entry = tk.Entry(
            parent,
            bg=self.INPUT_BG,
            fg=self.TEXT_PRIMARY,
            insertbackground=self.TEXT_PRIMARY,
            selectbackground=self.ACCENT_BLUE,
            selectforeground="#FFFFFF",
            relief=tk.FLAT,
            bd=0,
            highlightthickness=1,
            highlightbackground=self.ACCENT_BLUE,
            highlightcolor=self.ACCENT_BLUE,
            justify=tk.CENTER,
            font=("Consolas", 10),
        )
        entry.insert(0, initial)
        entry.grid(
            row=int(grid_info["row"]),
            column=int(grid_info["column"]),
            sticky="nsew",
            padx=0,
            pady=0,
        )
        label.grid_remove()
        entry.focus_set()
        entry.selection_range(0, tk.END)

        self._editing_pm_low = (code, label, entry)

        entry.bind("<Return>", lambda _event: self.commit_edit_pm_low())
        entry.bind("<Escape>", lambda _event: self.cancel_edit_pm_low())
        entry.bind("<FocusOut>", lambda _event: self.commit_edit_pm_low())

    def _finish_pm_low_editor(self, label, entry):
        """销毁盘低编辑框并恢复标签。"""

        try:
            entry.destroy()
        except tk.TclError:
            pass

        try:
            if label.winfo_exists():
                label.grid()
        except tk.TclError:
            pass

    def clear_manual_pm_low(self, code):
        """
        清除手动盘前低点覆盖，回填真实盘前统计值。

        优先重新拉取 04:00-09:25 盘前低；拉取失败则先去掉手动值，
        界面暂显示 "-"，等待后续 refresh_pm / lock 补齐。
        """

        old_low = self.get_premarket_low(code)
        had_manual = code in self.manual_pm_lows
        self.manual_pm_lows.pop(code, None)

        if had_manual:
            self.save_manual_pm_lows()

        high, low, volume = get_pm_range(self.ctx, code, self.session_day)

        if high is not None and low is not None:
            self.pm_high[code] = high
            self.set_s_cell(code, "high", f"{high:.2f}")
            self.pm_low[code] = low
            self.pm_volume[code] = volume
            self.refresh_pm_turnover_cell(code)

            now = eastern_now()

            # 已过锁定时刻，或盘前高已锁定：同步写入真实盘低锁定值。
            if now.time() >= PRE_LOCK_TIME or code in self.locked_high:
                self.locked_high[code] = high
                self.locked_low[code] = low
                self.locked_volume[code] = volume
            else:
                # 盘前未锁定：去掉因手动写入的 locked_low，避免误判已锁定。
                self.locked_low.pop(code, None)

            self.refresh_pm_low_cell(code)
            self.revalidate_touch_after_pm_low_change(
                code,
                old_low,
                low,
            )
            print(f"{code} 已清除手动盘前低点，回填真实值：{low:.6f}")
            return True

        self.pm_low.pop(code, None)
        self.locked_low.pop(code, None)
        self.refresh_pm_low_cell(code)
        self.revalidate_touch_after_pm_low_change(code, old_low, None)
        print(f"{code} 已清除手动盘前低点，真实值拉取失败，等待下次刷新")
        return False

    def commit_edit_pm_low(self):
        """确认手动盘前低点；清空则回填真实盘前低；非法输入则取消。"""

        if self._editing_pm_low is None:
            return

        code, label, entry = self._editing_pm_low
        # 先清空，避免 destroy 触发 FocusOut 造成重入。
        self._editing_pm_low = None
        raw = entry.get().strip()

        # 删除数值确认后：取消手动覆盖，自动回填真实盘前低点。
        if not raw:
            self._finish_pm_low_editor(label, entry)
            self.clear_manual_pm_low(code)
            return

        try:
            value = float(raw)
        except (TypeError, ValueError):
            self._finish_pm_low_editor(label, entry)
            return

        if not pd.notna(value) or value <= 0:
            self._finish_pm_low_editor(label, entry)
            return

        value = float(value)
        old_low = self.get_premarket_low(code)
        self.pm_low[code] = value
        self.locked_low[code] = value
        self.manual_pm_lows[code] = value
        self.save_manual_pm_lows()

        self._finish_pm_low_editor(label, entry)
        self.refresh_pm_low_cell(code)
        self.revalidate_touch_after_pm_low_change(code, old_low, value)
        print(f"{code} 手动盘前低点已改为：{value:.6f}")

    def cancel_edit_pm_low(self):
        """取消盘前低点编辑，恢复原标签。"""

        if self._editing_pm_low is None:
            return

        _code, label, entry = self._editing_pm_low
        self._editing_pm_low = None
        self._finish_pm_low_editor(label, entry)

    def bind_code_hover(self, label, code):
        def on_enter(_event):
            if code not in self.manual_highlighted_codes:
                label.config(bg="#EEF4FA")

        def on_leave(_event):
            self.update_code_highlight(code)

        label.bind("<Enter>", on_enter)
        label.bind("<Leave>", on_leave)

    def update_all_code_highlights(self):
        for code in self.get_monitored_stocks():
            self.update_code_highlight(code)
            self.apply_pm_low_style(code)

    # ========================================================
    # 票池变更后的数据补齐与清理
    # ========================================================

    def cleanup_unused_code(self, code):
        """仅当代码已不属于票池时，清理缓存并尝试退订。"""

        self.cleanup_unused_codes([code])

    def cleanup_unused_codes(self, codes):
        """批量清理已不在票池的代码；退订合并为一次请求。"""

        unused = [
            code for code in dict.fromkeys(codes)
            if not self.code_is_used(code)
        ]

        if not unused:
            return

        to_unsub = [
            code for code in unused
            if code != BENCHMARK_CODE and code in self.subscribed_5m
        ]

        if to_unsub:
            self.unsubscribe_5m(to_unsub)

        mappings = [
            self.pm_high,
            self.pm_low,
            self.pm_volume,
            self.locked_high,
            self.locked_low,
            self.locked_volume,
            self.float_shares,
            self.previous_close,
            self.previous_high,
            self.previous_close_day,
            self.latest_close,
            self.breakout_state,
            self.last_completed_end,
            self.last_kline_request_at,
            self.opening_low_touch_state,
        ]

        touched_changed = False
        highlight_changed = False
        pm_low_changed = False

        for code in unused:
            for mapping in mappings:
                mapping.pop(code, None)

            self.subscribed_5m.discard(code)

            if code in self.touched_pm_low_codes:
                self.touched_pm_low_codes.discard(code)
                touched_changed = True

            if code in self.manual_highlighted_codes:
                self.manual_highlighted_codes.remove(code)
                highlight_changed = True

            if code in self.manual_pm_lows:
                self.manual_pm_lows.pop(code, None)
                pm_low_changed = True

        if touched_changed:
            self.save_touched_pm_lows()

        if highlight_changed:
            self.save_manual_highlights()

        if pm_low_changed:
            self.save_manual_pm_lows()

    def schedule_cleanup_unused_codes(self, codes):
        """先让界面刷新，再异步清理缓存/退订。"""

        pending = list(dict.fromkeys(codes))

        if not pending:
            return

        self.root.after(0, lambda: self.cleanup_unused_codes(pending))

    def schedule_sorted_table_sync(self, delay_ms=180):
        """合并多次盘前换手率/强度更新触发的排序重绘。"""

        if self._sort_sync_job is not None:
            try:
                self.root.after_cancel(self._sort_sync_job)
            except tk.TclError:
                pass

        self._sort_sync_job = self.root.after(
            delay_ms,
            self._run_sorted_table_sync,
        )

    def _run_sorted_table_sync(self):
        self._sort_sync_job = None

        if self.closed:
            return

        self.sync_s_vol_page()
        self.sync_stock_page()
        self.sync_large_cap_page()

        # 仅 S 组写回牛牛；大盘股只保持本地顺序。
        if self.persist_sort_order("s"):
            self.schedule_push_sort_to_futu()

        self.persist_sort_order("large_cap")

    def initialize_added_stock(self, code):
        """新增股票后，立即按当前美东时段补齐数据。"""

        if self.closed or not self.code_is_used(code):
            return

        # 纯大盘股：换手率 + 与 S 组同口径的相对强度（昨收/5M），不做 S 线。
        if code not in self.stocks:
            if code in self.large_cap_stocks:
                self.ensure_large_cap_page_metrics([code], sync_tables=True)

            return

        self.load_float_shares(codes=[code])
        self.load_previous_closes(codes=[code])

        now = eastern_now()

        if now.time() < PRE_START:
            self.load_and_lock_pm(
                self.session_day,
                codes=[code],
                sync_tables=False,
            )

        elif now.time() < PRE_LOCK_TIME:
            self.refresh_pm(
                self.session_day,
                codes=[code],
                sync_tables=False,
            )

        else:
            self.load_and_lock_pm(
                self.session_day,
                codes=[code],
                sync_tables=False,
            )

        # 新增 S 组股票才订阅实时 5 分钟 K。
        self.ensure_5m_subscription([code])

        # 美东 04:05 起可取得第一根 04:00-04:05 完整 5 分钟 K。
        if now.time() >= FIRST_5M_END:
            self.load_latest_completed_bars(force=True, codes=[code])
            self.update_vs_qqq(code, sync_tables=False)

        if code in self.large_cap_stocks:
            self.ensure_large_cap_page_metrics([code], sync_tables=False)

        self.schedule_sorted_table_sync()

    def release_s_kline_if_unused(self, codes):
        """离开 S 组后，若也不在大盘股则退订 5M（相对强度仍需要则保留）。"""

        to_unsub = [
            code for code in dict.fromkeys(codes)
            if (
                code != BENCHMARK_CODE
                and not self.needs_5m_kline(code)
                and code in self.subscribed_5m
            )
        ]

        if to_unsub:
            self.unsubscribe_5m(to_unsub)

    def load_float_shares(self, codes=None, force=False):
        """
        批量读取流通股本 outstanding_shares，供盘前换手率计算。
        force=False 时跳过已有缓存的代码。
        """

        if codes is None:
            codes = self.get_monitored_stocks()

        pending = []

        for code in dict.fromkeys(codes):
            if code == BENCHMARK_CODE:
                continue

            if not force and self.get_float_shares_value(code) is not None:
                continue

            pending.append(code)

        if not pending:
            return

        updated = []

        for batch in self.chunk_list(pending, FUTU_SNAPSHOT_BATCH_SIZE):
            try:
                ret, data = self.ctx.get_market_snapshot(list(batch))
            except Exception as error:
                print(f"流通股快照异常：{error}")
                continue

            if ret != RET_OK:
                print(f"流通股快照失败：{data}")
                continue

            if (
                data is None
                or getattr(data, "empty", True)
                or "code" not in getattr(data, "columns", [])
            ):
                continue

            for _, row in data.iterrows():
                code = str(row["code"])
                shares = extract_float_shares_from_snapshot(row, data.columns)

                if shares is None:
                    continue

                self.float_shares[code] = shares
                updated.append(code)

        failed = [code for code in pending if code not in updated]

        for code in updated:
            self.refresh_pm_turnover_cell(code)

        if updated:
            self.schedule_sorted_table_sync()
            print(f"流通股已更新 {len(updated)} 只")

        if failed:
            print(f"流通股缺失 {len(failed)} 只：{failed[:8]}{'…' if len(failed) > 8 else ''}")

    # ========================================================
    # 富途牛牛 S 组 ↔ 本地票池
    # ========================================================

    def extract_security_codes(self, data):
        """从 get_user_security 返回值提取组内代码，保留牛牛当前顺序。"""

        if (
            not isinstance(data, pd.DataFrame)
            or data.empty
            or "code" not in data.columns
        ):
            return []

        return [
            str(code)
            for code in data["code"].tolist()
            if pd.notna(code)
        ]

    def read_group_codes(self, group_name, ctx=None):
        """读取自定义组当前股票列表（含顺序）。"""

        quote_ctx = self.ctx if ctx is None else ctx
        ret, data = quote_ctx.get_user_security(group_name)

        if ret != RET_OK:
            return False, data

        return True, self.extract_security_codes(data)

    def normalize_pulled_codes(self, raw_codes):
        """把组内代码规范为 US.XXX，去重并记录无法识别的项。"""

        new_stocks = []
        seen = set()
        skipped = []

        for raw in raw_codes:
            code = normalize_stock_code(str(raw))

            if code is None:
                skipped.append(str(raw))
                continue

            if code in seen:
                continue

            seen.add(code)
            new_stocks.append(code)

        return new_stocks, skipped

    def set_sync_status(self, text, error=False):
        """刷新同步按钮旁的状态文字。"""

        if not hasattr(self, "sync_status_label"):
            return

        self.sync_status_label.config(
            text=text,
            fg=self.ERROR_FG if error else self.TEXT_SECONDARY,
        )

    @staticmethod
    def is_custom_group_type(value):
        """兼容 SDK 返回字符串或枚举对象的自定义分组类型。"""

        return "CUSTOM" in str(value).upper()

    def verify_named_group(self, group_name, missing_hint=None, ctx=None):
        """
        确认牛牛存在名为 group_name 的组。
        优先唯一自定义组；若没有自定义组但有唯一同名组，也允许读取。
        """

        quote_ctx = self.ctx if ctx is None else ctx
        cached = self._group_verify_cache.get(group_name)

        if cached is not None:
            cached_at = cached
            if (datetime.now() - cached_at).total_seconds() < 60:
                return True, None

        ret, groups = quote_ctx.get_user_security_group()

        if ret != RET_OK:
            return False, f"读取牛牛自选组失败：{groups}"

        if (
            groups is None
            or not isinstance(groups, pd.DataFrame)
            or "group_name" not in groups.columns
            or "group_type" not in groups.columns
        ):
            return False, "牛牛返回的自选组数据格式异常"

        same_name = groups[
            groups["group_name"].astype(str) == group_name
        ]
        custom_matches = same_name[
            same_name["group_type"].map(self.is_custom_group_type)
        ]

        if len(custom_matches) > 1:
            return False, f"检测到多个同名自定义组“{group_name}”，请只保留一个"

        if not custom_matches.empty:
            self._group_verify_cache[group_name] = datetime.now()
            return True, None

        if same_name.empty:
            hint = missing_hint or (
                f"请先在牛牛手动创建自定义组“{group_name}”"
            )
            return False, hint

        if len(same_name) > 1:
            return False, f"检测到多个同名组“{group_name}”，请只保留一个"

        self._group_verify_cache[group_name] = datetime.now()
        return True, None

    def run_futu_background(self, work, on_done):
        """
        在独立 OpenQuoteContext 上执行自选组读写，避免卡住 UI 线程。
        work(ctx) -> result；on_done(result) 在主线程执行。
        """

        def worker():
            ctx = None
            try:
                ctx = OpenQuoteContext(host=FUTU_HOST, port=FUTU_PORT)
                result = work(ctx)
            except Exception as error:
                result = ("__error__", str(error))
            finally:
                if ctx is not None:
                    try:
                        ctx.close()
                    except Exception:
                        pass

            if self.closed:
                return

            self.root.after(0, lambda: on_done(result))

        threading.Thread(target=worker, daemon=True).start()

    def verify_watch_group(self):
        """确认牛牛存在唯一自定义组 S。"""

        return self.verify_named_group(FUTU_WATCH_GROUP_NAME)

    def add_codes_to_futu_group(self, group_name, codes):
        """把股票加入牛牛指定自选组（不改其它组）。"""

        ret, message = self.ctx.modify_user_security(
            group_name,
            ModifyUserSecurityOp.ADD,
            list(codes),
        )
        return ret == RET_OK, message

    def remove_codes_from_futu_group(self, group_name, codes):
        """
        仅从牛牛指定自选组移出股票（MOVE_OUT）。

        不要用 DEL：DEL 会从全部自选组删除该票。
        """

        ret, message = self.ctx.modify_user_security(
            group_name,
            ModifyUserSecurityOp.MOVE_OUT,
            list(codes),
        )
        return ret == RET_OK, message

    @staticmethod
    def chunk_list(items, size):
        for index in range(0, len(items), size):
            yield items[index:index + size]

    def remove_codes_from_futu_group_batched(self, group_name, codes):
        """分批从牛牛自选组移出，避免单次提交过多代码。"""

        for batch in self.chunk_list(list(codes), FUTU_GROUP_BATCH_SIZE):
            ok, message = self.remove_codes_from_futu_group(group_name, batch)

            if not ok:
                return False, message

        return True, None

    def rebuild_futu_group_order(self, group_name, ordered_codes, ctx):
        """
        按程序顺序重建牛牛自定义组排序。

        OpenAPI 无直接排序接口。实测 ADD 会插到组顶部，
        因此先 MOVE_OUT 全部，再按目标顺序的反序批量 ADD。
        """

        ordered = list(dict.fromkeys(ordered_codes))
        ok, raw_codes = self.read_group_codes(group_name, ctx=ctx)

        if not ok:
            return False, f"读取组失败：{raw_codes}"

        current, _skipped = self.normalize_pulled_codes(raw_codes)

        if current == ordered:
            return True, "unchanged"

        if current:
            for batch in self.chunk_list(current, FUTU_GROUP_BATCH_SIZE):
                ret, message = ctx.modify_user_security(
                    group_name,
                    ModifyUserSecurityOp.MOVE_OUT,
                    list(batch),
                )

                if ret != RET_OK:
                    return False, f"移出失败：{message}"

        if ordered:
            # 分批 ADD 时，后一批会继续插到顶部；
            # 对 reversed(ordered) 按批次顺序 ADD，最终顶到底 = ordered。
            for batch in self.chunk_list(
                list(reversed(ordered)),
                FUTU_GROUP_BATCH_SIZE,
            ):
                ret, message = ctx.modify_user_security(
                    group_name,
                    ModifyUserSecurityOp.ADD,
                    list(batch),
                )

                if ret != RET_OK:
                    return False, f"加回失败：{message}"

        ok, raw_after = self.read_group_codes(group_name, ctx=ctx)

        if not ok:
            return False, f"写回后校验失败：{raw_after}"

        final, _skipped = self.normalize_pulled_codes(raw_after)

        if final != ordered:
            return (
                False,
                "写回后顺序不一致；请关闭牛牛自选页「智能排序」后再试",
            )

        return True, None

    def persist_sort_order(self, which):
        """把当前表头排序写回本地列表；有变化返回 True。"""

        if which == "s":
            ordered = self.get_s_vol_ordered()

            if ordered == list(self.stocks):
                return False

            self.stocks = ordered
            save_stock_file(STOCKS_FILE, self.stocks, "S组票池")
            return True

        if which == "large_cap":
            ordered = self.get_large_cap_ordered()

            if ordered == list(self.large_cap_stocks):
                return False

            self.large_cap_stocks = ordered
            save_stock_file(
                LARGE_CAP_STOCKS_FILE,
                self.large_cap_stocks,
                "大盘股票池",
            )
            return True

        return False

    def schedule_push_sort_to_futu(self, delay_ms=None):
        """防抖后把当前页（或两侧）程序排序写回牛牛。"""

        if delay_ms is None:
            delay_ms = FUTU_ORDER_PUSH_DELAY_MS

        if self._order_push_job is not None:
            try:
                self.root.after_cancel(self._order_push_job)
            except tk.TclError:
                pass

        self._order_push_job = self.root.after(
            delay_ms,
            self.push_current_sort_to_futu,
        )

    def push_current_sort_to_futu(self, *, force=False):
        """以程序当前 S 组下栏排序为准，重建牛牛 S 组顺序。大盘股不写回。"""

        self._order_push_job = None

        if self.closed:
            return

        if (
            self._order_push_in_progress
            or self.sync_in_progress
            or self.large_cap_sync_in_progress
            or self.s_mutate_in_progress
        ):
            self._order_push_queued = True
            return

        # 大盘股页不写回；仅 S 组写回牛牛。
        if self.current_page == "large_cap" and not force:
            self.set_sync_status("大盘股不写回牛牛排序；请切到 S 组后再写回")
            return

        self.persist_sort_order("s")
        targets = [
            (FUTU_WATCH_GROUP_NAME, list(self.stocks), "S"),
        ]

        self._order_push_in_progress = True
        self.set_sync_status("正在写回牛牛排序：S…")

        if hasattr(self, "reorder_button"):
            self.reorder_button.config(state=tk.DISABLED, cursor="arrow")

        snapshot = [
            (group, list(codes), label)
            for group, codes, label in targets
        ]

        def work(ctx):
            results = []

            for group_name, codes, label in snapshot:
                ok, error = self.verify_named_group(group_name, ctx=ctx)

                if not ok:
                    results.append((label, False, error))
                    continue

                ok, message = self.rebuild_futu_group_order(
                    group_name,
                    codes,
                    ctx,
                )
                results.append((label, ok, message))

            return results

        def done(result):
            self._order_push_in_progress = False

            if hasattr(self, "reorder_button"):
                self.reorder_button.config(state=tk.NORMAL, cursor="hand2")

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"写回排序异常：{result[1]}", error=True)
            else:
                failed = [
                    f"{label}（{message}）"
                    for label, ok, message in result
                    if not ok
                ]
                unchanged = [
                    label
                    for label, ok, message in result
                    if ok and message == "unchanged"
                ]
                updated = [
                    label
                    for label, ok, message in result
                    if ok and message != "unchanged"
                ]

                if failed:
                    self.set_sync_status(
                        "写回排序失败：" + "；".join(failed),
                        error=True,
                    )
                elif updated:
                    self.set_sync_status(
                        "已写回牛牛排序：" + "、".join(updated)
                    )
                else:
                    self.set_sync_status(
                        "牛牛顺序已一致：" + "、".join(unchanged or ["无变化"])
                    )

                print(f"写回牛牛排序结果：{result}")

            if self._order_push_queued:
                self._order_push_queued = False
                self.schedule_push_sort_to_futu(delay_ms=800)

        self.run_futu_background(work, done)

    def refresh_page_hint(self):
        if not hasattr(self, "page_hint_label"):
            return

        if self.current_page == "large_cap":
            self.page_hint_label.config(
                text=f"{FUTU_SCREENER_GROUP_NAME} · {len(self.large_cap_stocks)} 只"
            )
        else:
            self.page_hint_label.config(
                text=f"{FUTU_WATCH_GROUP_NAME}组 · {len(self.stocks)} 只"
            )

    def restore_sync_button(self):
        if not hasattr(self, "sync_button"):
            return

        if self.current_page == "large_cap":
            self.sync_button.config(
                state=tk.NORMAL,
                text="同步大盘股",
                cursor="hand2",
                command=self.sync_large_cap_from_futu,
            )
            if hasattr(self, "clear_large_cap_button"):
                self.clear_large_cap_button.config(
                    state=tk.NORMAL,
                    cursor="hand2",
                )
        else:
            self.sync_button.config(
                state=tk.NORMAL,
                text="同步 S",
                cursor="hand2",
                command=self.sync_s_group_from_futu,
            )
            if hasattr(self, "clear_large_cap_button"):
                self.clear_large_cap_button.config(
                    state=tk.DISABLED,
                    cursor="arrow",
                )

        if hasattr(self, "reorder_button"):
            self.reorder_button.config(state=tk.NORMAL, cursor="hand2")

    def set_large_cap_action_buttons(self, *, enabled, busy_text=None):
        """大盘股页同步 / 清空按钮的统一启用状态。"""

        if hasattr(self, "sync_button"):
            if enabled:
                self.restore_sync_button()
            else:
                self.sync_button.config(
                    state=tk.DISABLED,
                    text=busy_text or "处理中…",
                    cursor="arrow",
                )

        if hasattr(self, "clear_large_cap_button"):
            self.clear_large_cap_button.config(
                state=(tk.NORMAL if enabled else tk.DISABLED),
                cursor=("hand2" if enabled else "arrow"),
            )

        if hasattr(self, "reorder_button"):
            self.reorder_button.config(
                state=(tk.NORMAL if enabled else tk.DISABLED),
                cursor=("hand2" if enabled else "arrow"),
            )

    def add_stock_to_s_group(self, code):
        """从大盘股页加入 S 组，并立刻写回牛牛 S 组。"""

        if (
            self.closed
            or self.sync_in_progress
            or self.large_cap_sync_in_progress
            or self.s_mutate_in_progress
        ):
            return

        if code in self.stocks:
            self.set_sync_status(f"{short_code(code)} 已在 S 组")
            return

        self.s_mutate_in_progress = True
        self.set_sync_status(f"正在加入 {short_code(code)}…")

        def work(ctx):
            ok, error = self.verify_named_group(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return False, error

            ret, message = ctx.modify_user_security(
                FUTU_WATCH_GROUP_NAME,
                ModifyUserSecurityOp.ADD,
                [code],
            )
            return ret == RET_OK, message

        def done(result):
            self.s_mutate_in_progress = False

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"加入 S 异常：{result[1]}", error=True)
                return

            ok, message = result

            if not ok:
                self.set_sync_status(
                    f"写回牛牛 S 失败：{message}",
                    error=True,
                )
                return

            if code in self.stocks:
                self.set_sync_status(f"{short_code(code)} 已在 S 组")
                return

            self.stocks.append(code)
            save_stock_file(STOCKS_FILE, self.stocks, "S组票池")
            self.refresh_s_pool_tables(membership_codes=[code])
            self.root.after(0, lambda: self.initialize_added_stock(code))
            self.set_sync_status(f"{short_code(code)} 已加入 S 并写回牛牛")
            print(f"加入 S 并写回牛牛：{code}")

        self.run_futu_background(work, done)

    def remove_stock_from_s_group(self, code):
        """从 S 组删除股票，并立刻从牛牛 S 组移除。"""

        if (
            self.closed
            or self.sync_in_progress
            or self.large_cap_sync_in_progress
            or self.s_mutate_in_progress
        ):
            return

        if code not in self.stocks:
            self.set_sync_status(f"{short_code(code)} 不在 S 组")
            return

        self.s_mutate_in_progress = True
        self.set_sync_status(f"正在删除 {short_code(code)}…")

        def work(ctx):
            ok, error = self.verify_named_group(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return False, error

            ret, message = ctx.modify_user_security(
                FUTU_WATCH_GROUP_NAME,
                ModifyUserSecurityOp.MOVE_OUT,
                [code],
            )
            return ret == RET_OK, message

        def done(result):
            self.s_mutate_in_progress = False

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"删除异常：{result[1]}", error=True)
                return

            ok, message = result

            if not ok:
                self.set_sync_status(
                    f"从牛牛 S 删除失败：{message}",
                    error=True,
                )
                return

            if code not in self.stocks:
                self.set_sync_status(f"{short_code(code)} 不在 S 组")
                return

            self.stocks = [item for item in self.stocks if item != code]
            save_stock_file(STOCKS_FILE, self.stocks, "S组票池")
            self.refresh_s_pool_tables(membership_codes=[code])
            self.release_s_kline_if_unused([code])

            if code in self.large_cap_stocks:
                self.ensure_large_cap_page_metrics([code], sync_tables=True)
            else:
                self.schedule_cleanup_unused_codes([code])

            self.set_sync_status(f"{short_code(code)} 已从 S 删除并写回牛牛")
            print(f"从 S 删除并写回牛牛：{code}")

            if self._order_push_queued:
                self._order_push_queued = False
                self.schedule_push_sort_to_futu(delay_ms=500)

        self.run_futu_background(work, done)

    def clear_s_group(self):
        """点表头「删」：清空牛牛 S 组并同步清空本地列表。"""

        if (
            self.closed
            or self.sync_in_progress
            or self.large_cap_sync_in_progress
            or self.s_mutate_in_progress
        ):
            return

        self.sync_in_progress = True

        if hasattr(self, "sync_button"):
            self.sync_button.config(
                state=tk.DISABLED,
                text="清空中…",
                cursor="arrow",
            )

        self.set_sync_status(f"正在清空牛牛组 {FUTU_WATCH_GROUP_NAME}…")

        local_codes = list(self.stocks)

        def work(ctx):
            ok, error = self.verify_named_group(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return ("fail", error, None, None)

            ok, raw_codes = self.read_group_codes(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return ("fail", f"读取组内股票失败：{raw_codes}", None, None)

            futu_codes, skipped = self.normalize_pulled_codes(raw_codes)

            if futu_codes:
                for batch in self.chunk_list(futu_codes, FUTU_GROUP_BATCH_SIZE):
                    ret, message = ctx.modify_user_security(
                        FUTU_WATCH_GROUP_NAME,
                        ModifyUserSecurityOp.MOVE_OUT,
                        list(batch),
                    )

                    if ret != RET_OK:
                        return (
                            "fail",
                            f"清空牛牛 S 失败：{message}",
                            None,
                            None,
                        )

            return ("ok", futu_codes, skipped, local_codes)

        def done(result):
            self.sync_in_progress = False
            self.restore_sync_button()

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"清空 S 组异常：{result[1]}", error=True)
                return

            status = result[0]

            if status == "fail":
                self.set_sync_status(result[1], error=True)
                return

            _, futu_codes, skipped, local_snapshot = result
            cleanup_codes = list(dict.fromkeys(futu_codes + local_snapshot))

            if not cleanup_codes:
                self.set_sync_status(f"牛牛组 {FUTU_WATCH_GROUP_NAME} 已为空")
                return

            self.cancel_edit_pm_low()
            self.stocks = []
            save_stock_file(STOCKS_FILE, self.stocks, "S组票池")
            self.refresh_s_pool_tables(membership_codes=local_snapshot)
            self.schedule_cleanup_unused_codes(cleanup_codes)

            detail = f"已清空 S 组 {len(futu_codes)} 只"

            if skipped:
                detail += f"；跳过无效 {len(skipped)}"

            self.set_sync_status(detail)
            print(
                f"清空 S 组完成：futu={len(futu_codes)} "
                f"local={len(local_snapshot)} skipped={skipped}"
            )

        self.run_futu_background(work, done)

    def sync_s_group_from_futu(self):
        """从牛牛自定义组 S 拉取票池到本地（不写回富途）。"""

        if self.closed or self.sync_in_progress:
            return

        self.sync_in_progress = True

        if hasattr(self, "sync_button"):
            self.sync_button.config(
                state=tk.DISABLED,
                text="同步中…",
                cursor="arrow",
            )

        self.set_sync_status(f"正在从牛牛组 {FUTU_WATCH_GROUP_NAME} 拉取…")

        old_stocks = list(self.stocks)

        def work(ctx):
            ok, error = self.verify_named_group(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return ("fail", error, None)

            ok, raw_codes = self.read_group_codes(FUTU_WATCH_GROUP_NAME, ctx=ctx)

            if not ok:
                return ("fail", f"读取组内股票失败：{raw_codes}", None)

            new_stocks, skipped = self.normalize_pulled_codes(raw_codes)
            return ("ok", new_stocks, skipped)

        def done(result):
            self.sync_in_progress = False
            self.restore_sync_button()

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"同步 S 异常：{result[1]}", error=True)
                return

            status = result[0]

            if status == "fail":
                self.set_sync_status(result[1], error=True)
                return

            _, new_stocks, skipped = result
            old_set = set(old_stocks)
            new_set = set(new_stocks)
            added = [code for code in new_stocks if code not in old_set]
            removed = [code for code in old_stocks if code not in new_set]

            self.stocks = new_stocks
            save_stock_file(STOCKS_FILE, self.stocks, "S组票池")
            # 程序排序为主：本地按当前表头重排，再写回牛牛顺序。
            self.persist_sort_order("s")
            self.refresh_s_pool_tables(membership_codes=added + removed)
            self.release_s_kline_if_unused(removed)
            self.schedule_cleanup_unused_codes(removed)

            for index, code in enumerate(added):
                self.root.after(
                    100 + index * 80,
                    lambda stock=code: self.initialize_added_stock(stock),
                )

            detail = (
                f"已拉取 {len(self.stocks)} 只"
                f"（新增 {len(added)}，移除 {len(removed)}）"
            )

            if skipped:
                detail += f"；跳过无效 {len(skipped)}"

            self.set_sync_status(detail, error=bool(skipped and not self.stocks))
            print(
                f"同步 S 完成：total={len(self.stocks)} "
                f"added={added} removed={removed} skipped={skipped}"
            )
            self.schedule_push_sort_to_futu(delay_ms=600)

        self.run_futu_background(work, done)

    def sync_large_cap_from_futu(self):
        """从牛牛自定义组「大盘股」拉取到当前页面。"""

        if self.closed or self.large_cap_sync_in_progress:
            return

        self.large_cap_sync_in_progress = True
        self.set_large_cap_action_buttons(enabled=False, busy_text="同步中…")
        self.set_sync_status(
            f"正在从牛牛组 {FUTU_SCREENER_GROUP_NAME} 拉取…"
        )

        old_stocks = list(self.large_cap_stocks)
        missing_hint = (
            f"未找到组“{FUTU_SCREENER_GROUP_NAME}”。"
            "选股器策略无法按名字直接运行；"
            "请把策略「大盘股」结果加入同名自定义组后再同步。"
        )

        def work(ctx):
            ok, error = self.verify_named_group(
                FUTU_SCREENER_GROUP_NAME,
                missing_hint=missing_hint,
                ctx=ctx,
            )

            if not ok:
                return ("fail", error, None)

            ok, raw_codes = self.read_group_codes(
                FUTU_SCREENER_GROUP_NAME,
                ctx=ctx,
            )

            if not ok:
                return ("fail", f"读取组内股票失败：{raw_codes}", None)

            new_stocks, skipped = self.normalize_pulled_codes(raw_codes)
            return ("ok", new_stocks, skipped)

        def done(result):
            self.large_cap_sync_in_progress = False
            self.set_large_cap_action_buttons(enabled=True)

            if self.closed:
                return

            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(
                    f"同步大盘股异常：{result[1]}",
                    error=True,
                )
                return

            status = result[0]

            if status == "fail":
                self.set_sync_status(result[1], error=True)
                return

            _, new_stocks, skipped = result
            old_set = set(old_stocks)
            new_set = set(new_stocks)
            added = [code for code in new_stocks if code not in old_set]
            removed = [code for code in old_stocks if code not in new_set]

            self.large_cap_stocks = new_stocks
            save_stock_file(
                LARGE_CAP_STOCKS_FILE,
                self.large_cap_stocks,
                "大盘股票池",
            )
            # 程序排序为主：本地按当前表头重排，再写回牛牛顺序。
            self.persist_sort_order("large_cap")
            self.render_large_cap_rows(refresh_highlights=False)
            self.refresh_page_hint()
            self.schedule_cleanup_unused_codes(removed)

            self.ensure_large_cap_page_metrics(
                self.get_large_cap_stocks(),
                sync_tables=True,
            )

            detail = (
                f"已拉取 {len(self.large_cap_stocks)} 只"
                f"（新增 {len(added)}，移除 {len(removed)}）"
            )

            if skipped:
                detail += f"；跳过无效 {len(skipped)}"

            self.set_sync_status(
                detail,
                error=bool(skipped and not self.large_cap_stocks),
            )
            print(
                f"同步大盘股完成：total={len(self.large_cap_stocks)} "
                f"added={added} removed={removed} skipped={skipped}"
            )

        self.run_futu_background(work, done)

    def clear_large_cap_group(self):
        """一键清空牛牛「大盘股」自选组，并同步清空本地列表。"""

        if self.closed or self.sync_in_progress or self.large_cap_sync_in_progress:
            return

        ok, error = self.verify_named_group(
            FUTU_SCREENER_GROUP_NAME,
            missing_hint=(
                f"未找到组“{FUTU_SCREENER_GROUP_NAME}”。"
                "请先在牛牛创建同名自定义组。"
            ),
        )

        if not ok:
            self.set_sync_status(error, error=True)
            return

        ok, raw_codes = self.read_group_codes(FUTU_SCREENER_GROUP_NAME)

        if not ok:
            self.set_sync_status(
                f"读取组内股票失败：{raw_codes}",
                error=True,
            )
            return

        futu_codes, skipped = self.normalize_pulled_codes(raw_codes)
        local_codes = list(self.large_cap_stocks)
        cleanup_codes = list(dict.fromkeys(futu_codes + local_codes))

        if not cleanup_codes:
            self.set_sync_status(f"牛牛组「{FUTU_SCREENER_GROUP_NAME}」已为空")
            return

        self.large_cap_sync_in_progress = True
        self.set_large_cap_action_buttons(enabled=False, busy_text="清空中…")
        self.set_sync_status(
            f"正在清空牛牛组「{FUTU_SCREENER_GROUP_NAME}」…"
        )
        self.root.update_idletasks()

        try:
            if futu_codes:
                ok, message = self.remove_codes_from_futu_group_batched(
                    FUTU_SCREENER_GROUP_NAME,
                    futu_codes,
                )

                if not ok:
                    self.set_sync_status(
                        f"清空牛牛组失败：{message}",
                        error=True,
                    )
                    return

            self.large_cap_stocks = []
            save_stock_file(
                LARGE_CAP_STOCKS_FILE,
                self.large_cap_stocks,
                "大盘股票池",
            )
            self.render_large_cap_rows()
            self.refresh_page_hint()
            self.schedule_cleanup_unused_codes(cleanup_codes)

            detail = f"已清空 {len(futu_codes)} 只"

            if skipped:
                detail += f"；跳过无效 {len(skipped)}"

            self.set_sync_status(detail)
            print(
                f"清空大盘股完成：futu={len(futu_codes)} "
                f"local={len(local_codes)} skipped={skipped}"
            )

        except Exception as error:
            self.set_sync_status(
                f"清空大盘股异常：{error}",
                error=True,
            )
            print(f"清空大盘股异常：{error}")

        finally:
            self.large_cap_sync_in_progress = False
            self.set_large_cap_action_buttons(enabled=True)

    # ========================================================
    # 初始化与定时器
    # ========================================================

    def initialize(self):
        if self.closed:
            return

        # 实时 K 线：S 组 + 大盘股 + QQQ（相对强度同口径）。
        self.ensure_5m_subscription(self.get_kline_stocks())
        self.log_api_quota_status()
        self.load_initial_state()
        self.refresh_pm_turnover_cells()
        self.root.after(PM_REFRESH_MS, self.pm_timer)
        self.root.after(KLINE_CHECK_MS, self.kline_timer)
        self.root.after(1_000, self.market_breadth_timer)

    def load_initial_state(self):
        now = eastern_now()

        # S 组 + 大盘股：昨收 + 5M（相对强度同算法）；S 组另补盘前高低。
        self.load_float_shares(codes=self.get_monitored_stocks())
        self.load_previous_closes(codes=self.get_kline_stocks())

        s_codes = self.get_s_stocks()

        if s_codes:
            if now.time() < PRE_START:
                self.load_and_lock_pm(self.session_day, codes=s_codes)
            elif now.time() < PRE_LOCK_TIME:
                self.refresh_pm(self.session_day, codes=s_codes)
            else:
                self.load_and_lock_pm(self.session_day, codes=s_codes)

        # QQQ / S / 大盘股完整 5M。
        if now.time() >= FIRST_5M_END:
            self.load_latest_completed_bars(
                force=True,
                codes=self.get_kline_stocks(),
            )
            self.refresh_all_vs_qqq()

        # 大盘股：补流通股 + 盘前量（换手率）；相对强度已由上方 5M 灌入。
        self.ensure_large_cap_page_metrics(
            self.get_large_cap_stocks(),
            sync_tables=True,
        )

    def check_new_session(self):
        now = eastern_now()

        if now.time() < PRE_START:
            return False

        if self.session_day == now.date():
            return False

        print(
            f"美东 04:00 进入新监控日：{self.session_day} -> {now.date()}"
        )

        self.session_day = now.date()
        self.market_breadth_last_boundary = None
        self.market_breadth_last_request_at = None
        self.ui_5m_boundary = None
        self.ui_qqq_pct_text = "-"
        self.ui_breadth_metrics_text = "待08:00"
        self.ui_breadth_state = "off"
        self.paint_header_status()
        self.set_market_breadth_display("待08:00", state="off")

        # 手动重点标签与盘前数据使用同一监控日周期，
        # 到美东 04:00 切换新监控日时统一清空。
        self.manual_highlighted_codes.clear()
        self.save_manual_highlights()
        self.manual_pm_lows.clear()
        self.save_manual_pm_lows()
        self.touched_pm_low_codes.clear()
        self.save_touched_pm_lows()
        self.cancel_edit_pm_low()

        for mapping in [
            self.pm_high,
            self.pm_low,
            self.pm_volume,
            self.locked_high,
            self.locked_low,
            self.locked_volume,
            self.float_shares,
            self.previous_close,
            self.previous_high,
            self.previous_close_day,
            self.latest_close,
            self.breakout_state,
            self.last_completed_end,
            self.last_kline_request_at,
            self.opening_low_touch_state,
        ]:
            mapping.clear()

        self.last_open_touch_batch_at = None

        for code in self.get_monitored_stocks():
            self.set_s_cell(code, "high", "-")
            self.set_s_cell(code, "low", "-")
            self.set_s_cell(code, "close", "-")
            self.set_s_cell(code, "volume", "-")
            self.update_vs_qqq(code)
            self.set_breakout_signal(code, False)
            self.update_code_highlight(code)
            self.apply_pm_low_style(code)


        # 清除所有区域中由昨日手动点击留下的绿色代码背景。
        # 新监控日清除昨日手动重点标签，代码背景恢复默认。
        self.update_all_code_highlights()
        self.render_stock_rows()
        self.render_s_vol_rows()
        self.render_large_cap_rows()

        # 新监控日：S/大盘股同走昨收/5M；大盘股另补换手率。
        self.load_float_shares(codes=self.get_monitored_stocks())
        self.load_previous_closes(codes=self.get_kline_stocks())
        self.ensure_large_cap_page_metrics(
            self.get_large_cap_stocks(),
            sync_tables=True,
        )

        return True

    def pm_timer(self):
        if self.closed:
            return

        try:
            self.check_new_session()
            now = eastern_now()

            if PRE_START <= now.time() < PRE_LOCK_TIME:
                self.refresh_pm(self.session_day)

            elif now.time() >= PRE_LOCK_TIME:
                self.load_and_lock_pm(self.session_day)

        except Exception as error:
            print(f"盘前定时器异常：{error}")

        finally:
            if not self.closed:
                self.root.after(PM_REFRESH_MS, self.pm_timer)


    def kline_timer(self):
        if self.closed:
            return

        try:
            self.check_new_session()
            self.load_latest_completed_bars(force=False)
            self.check_five_minute_market_breadth()
            self.update_opening_low_touch_signals()

        except Exception as error:
            print(f"5 分钟 K 定时器异常：{error}")

        finally:
            if not self.closed:
                self.root.after(KLINE_CHECK_MS, self.kline_timer)

    # ========================================================
    # API 额度与市场广度
    # ========================================================

    def log_api_quota_status(self):
        """启动时只查询一次额度，便于确认实际占用，不参与循环轮询。"""

        try:
            ret, data = self.ctx.query_subscription()

            if ret == RET_OK and isinstance(data, dict):
                print(
                    "富途订阅额度："
                    f"本连接已用={data.get('own_used', '-')}，"
                    f"OpenD总已用={data.get('total_used', '-')}，"
                    f"剩余={data.get('remain', '-')}"
                )
            elif ret != RET_OK:
                print(f"查询订阅额度失败：{data}")

        except Exception as error:
            print(f"查询订阅额度异常：{error}")

        try:
            ret, data = self.ctx.get_history_kl_quota(get_detail=False)

            if ret == RET_OK:
                print(f"富途历史K线额度：{data}")
            else:
                print(f"查询历史K线额度失败：{data}")

        except Exception as error:
            print(f"查询历史K线额度异常：{error}")

    @staticmethod
    def parse_market_breadth(data):
        """
        把富途涨跌分布区间汇总为上涨、下跌、平盘家数。

        富途对正无穷区间可能返回 left=7/right=0，负无穷区间可能
        返回 left=0/right=-7，因此不能只按固定字段方向判断。
        """

        if not isinstance(data, dict):
            return None

        ranges = data.get("range_list")

        if not isinstance(ranges, list):
            return None

        up = 0
        down = 0
        flat = 0

        for item in ranges:
            if not isinstance(item, dict):
                continue

            try:
                count = int(item.get("stock_count", 0) or 0)
                left = float(item.get("left_border", 0) or 0)
                right = float(item.get("right_border", 0) or 0)
            except (TypeError, ValueError):
                continue

            range_type = str(item.get("type", "")).upper()
            low = min(left, right)
            high = max(left, right)

            if range_type == "NEGATIVE_INFINITY":
                down += count
            elif range_type == "POSITIVE_INFINITY":
                up += count
            elif low == 0 and high == 0:
                flat += count
            elif high <= 0 and low < 0:
                down += count
            elif low >= 0 and high > 0:
                up += count
            else:
                # 理论上分布区间不会跨越 0；若未来接口格式变化，
                # 使用区间中点做保守兼容，避免程序崩溃。
                midpoint = (left + right) / 2

                if midpoint > 0:
                    up += count
                elif midpoint < 0:
                    down += count
                else:
                    flat += count

        if up + down + flat <= 0:
            return None

        return up, down, flat

    def set_market_breadth_display(self, text, state="off"):
        """更新市场广度圆灯和文字（不重复显示时间，时间只在右上角一处）。"""

        lamp_colors = {
            "bullish": self.SIGNAL_GREEN,
            "neutral": self.SIGNAL_YELLOW,
            "bearish": self.SIGNAL_RED,
            "off": self.SIGNAL_OFF,
            "error": self.SIGNAL_OFF,
        }
        text_colors = {
            "bullish": self.SIGNAL_GREEN,
            "neutral": self.TEXT_SECONDARY,
            "bearish": self.SIGNAL_RED,
            "off": self.TEXT_MUTED,
            "error": self.ERROR_FG,
        }

        self.ui_breadth_state = state
        self.ui_breadth_metrics_text = text
        lamp_color = lamp_colors.get(state, self.SIGNAL_OFF)
        text_color = text_colors.get(state, self.TEXT_MUTED)

        self.market_breadth_canvas.itemconfig(
            self.market_breadth_circle,
            fill=lamp_color,
            outline=lamp_color,
        )
        self.market_breadth_label.config(
            text=f"广度：{text}",
            fg=text_color,
        )

    def paint_header_status(self):
        """右上角只画一个共用 5M 边界时间 + QQQ 涨跌。"""

        if self.closed or not hasattr(self, "kline_status_label"):
            return

        if self.ui_5m_boundary is None:
            self.kline_status_label.config(
                text=f"5M --:-- · QQQ {self.ui_qqq_pct_text}",
                fg=self.TEXT_MUTED,
            )
            return

        self.kline_status_label.config(
            text=(
                f"5M {self.ui_5m_boundary:%H:%M} · "
                f"QQQ {self.ui_qqq_pct_text}"
            ),
            fg=self.ACCENT_BLUE,
        )

    def note_shared_5m_boundary(self, boundary, update_qqq=False):
        """QQQ / 广度确认同一根 5M 后，只更新这一处时间。"""

        if boundary is None:
            return

        if (
            self.ui_5m_boundary is None
            or boundary >= self.ui_5m_boundary
        ):
            self.ui_5m_boundary = boundary

        if update_qqq:
            qqq_pct = self.get_change_vs_prev_close_pct(BENCHMARK_CODE)
            self.ui_qqq_pct_text = (
                f"{qqq_pct:+.2f}%"
                if qqq_pct is not None
                else "-"
            )

        self.paint_header_status()

    def check_five_minute_market_breadth(self):
        """
        与完整 5 分钟 K 边界对齐刷新市场广度。

        使用与个股 5M 相同的 get_expected_completed_end（含确认延迟），
        每个新边界只请求一次富途涨跌分布。
        """

        now = eastern_now()

        if self.session_day != now.date():
            return

        if now.time() < MARKET_BREADTH_START:
            self.set_market_breadth_display(
                "待08:00",
                state="off",
            )
            return

        if now.time() > MARKET_BREADTH_END:
            return

        expected_end = self.get_expected_completed_end(now)
        first_boundary = datetime.combine(
            self.session_day,
            MARKET_BREADTH_FIRST_BOUNDARY,
        )
        session_close = datetime.combine(
            self.session_day,
            CLOSE_TIME,
        )

        if (
            expected_end is None
            or expected_end < first_boundary
            or expected_end > session_close
        ):
            return

        if (
            self.market_breadth_last_boundary is not None
            and expected_end <= self.market_breadth_last_boundary
        ):
            return

        self.market_breadth_last_boundary = expected_end
        self.refresh_market_breadth(
            force=True,
            boundary=expected_end,
        )

    def refresh_market_breadth(self, force=False, boundary=None):
        """拉取全美股市场广度；force=True 时跳过旧的时钟节流。"""

        now = eastern_now()

        if self.session_day != now.date():
            return

        if now.time() < MARKET_BREADTH_START:
            self.set_market_breadth_display(
                "待08:00",
                state="off",
            )
            return

        if now.time() > MARKET_BREADTH_END:
            return

        # 非强制路径只负责 08:00 前的提示；真正刷新走 5M 边界。
        if not force:
            return

        now_naive = naive_eastern(now)
        self.market_breadth_last_request_at = now_naive
        api = getattr(self.ctx, "get_rise_fall_distribution", None)

        if api is None:
            self.set_market_breadth_display(
                "需升级",
                state="error",
            )
            return

        try:
            ret, data = api(market=Market.US)
        except Exception as error:
            print(f"获取美股市场广度异常：{error}")
            self.set_market_breadth_display(
                "异常",
                state="error",
            )
            return

        if ret != RET_OK:
            print(f"获取美股市场广度失败：{data}")
            self.set_market_breadth_display(
                "失败",
                state="error",
            )
            return

        parsed = self.parse_market_breadth(data)

        if parsed is None:
            print(f"美股市场广度数据格式异常：{data}")
            self.set_market_breadth_display(
                "数据异常",
                state="error",
            )
            return

        up, down, flat = parsed
        self.market_breadth_up = up
        self.market_breadth_down = down
        self.market_breadth_flat = flat

        directional = up + down
        up_share = up / directional if directional > 0 else 0.5
        ratio_text = "∞" if down == 0 else f"{up / down:.2f}"

        if up_share >= MARKET_BREADTH_STRONG_SHARE:
            status = "偏多"
            breadth_state = "bullish"
        elif up_share <= MARKET_BREADTH_WEAK_SHARE:
            status = "偏空"
            breadth_state = "bearish"
        else:
            status = "中性"
            breadth_state = "neutral"

        boundary_text = (
            f"{boundary:%H:%M}"
            if boundary is not None
            else "--:--"
        )
        self.note_shared_5m_boundary(boundary, update_qqq=False)
        self.set_market_breadth_display(
            f"{up_share:.0%} · A/D {ratio_text} · {status}",
            state=breadth_state,
        )

        print(
            f"美股市场广度：边界={boundary_text} "
            f"上涨={up} 下跌={down} 平盘={flat} "
            f"上涨占比={up_share:.2%} A/D={ratio_text} 状态={status}"
        )

    def market_breadth_timer(self):
        """仅处理 08:00 前显示；正式刷新由 kline_timer 按 5M 边界触发。"""

        if self.closed:
            return

        try:
            now = eastern_now()
            if (
                self.session_day == now.date()
                and now.time() < MARKET_BREADTH_START
            ):
                self.set_market_breadth_display(
                    "待08:00",
                    state="off",
                )
        except Exception as error:
            print(f"市场广度定时器异常：{error}")
        finally:
            if not self.closed:
                self.root.after(
                    MARKET_BREADTH_TIMER_MS,
                    self.market_breadth_timer,
                )

    # ========================================================
    # 昨日收盘价加载
    # ========================================================

    def store_previous_data(
        self,
        code,
        close,
        high,
        previous_day=None,
        source="",
    ):
        """保存并刷新某只股票的昨日收盘价和昨日最高价。"""

        try:
            close = float(close)
            high = float(high)
        except (TypeError, ValueError):
            return False

        if (
            not pd.notna(close)
            or not pd.notna(high)
            or close <= 0
            or high <= 0
        ):
            return False

        self.previous_close[code] = close
        self.previous_high[code] = high

        if previous_day is not None:
            self.previous_close_day[code] = previous_day

        if code == BENCHMARK_CODE:
            self.refresh_all_vs_qqq()
        elif code in self.get_monitored_stocks():
            self.update_code_highlight(code)
            self.update_vs_qqq(code)
            latest = self.latest_close.get(code)

            if latest is not None:
                self.check_breakout(code, latest)

        if source:
            print(
                f"{code} 昨日行情：close={close} high={high} 来源={source}"
            )

        return True

    def load_previous_closes(self, codes=None, force=False):
        """
        加载上一交易日的不复权常规盘收盘价和最高价。

        昨收用于界面参考，以及个股/QQQ 相对昨收涨幅对比；
        不参与 S 线或突破信号判断。
        """

        if codes is None:
            codes = self.get_kline_stocks()
        else:
            codes = list(dict.fromkeys(list(codes) + [BENCHMARK_CODE]))

        monitored = set(self.get_monitored_stocks())

        for code in codes:
            if not self.needs_5m_kline(code):
                continue

            if (
                not force
                and code in self.previous_close
                and code in self.previous_high
            ):
                continue

            close, high, previous_day = get_previous_trading_close(
                self.ctx,
                code,
                self.session_day,
            )

            if close is None or high is None:
                self.previous_close.pop(code, None)
                self.previous_high.pop(code, None)
                self.previous_close_day.pop(code, None)

                if code in monitored:
                    self.update_vs_qqq(code)
                elif code == BENCHMARK_CODE:
                    self.refresh_all_vs_qqq()

                print(f"{code} 昨日行情读取失败，保留为空，避免错误信号")
                continue

            self.store_previous_data(
                code=code,
                close=close,
                high=high,
                previous_day=previous_day,
                source=f"不复权历史日K/RTH，交易日={previous_day}",
            )

    # ========================================================
    # 盘前刷新与锁定
    # ========================================================

    def refresh_pm(self, trading_day, codes=None, sync_tables=True):
        if codes is None:
            codes = self.get_monitored_stocks()

        for code in codes:
            if code not in self.get_monitored_stocks():
                continue

            high, low, volume = get_pm_range(
                self.ctx,
                code,
                trading_day,
            )

            if high is None or low is None:
                continue

            self.pm_high[code] = high
            self.set_s_cell(code, "high", f"{high:.2f}")

            if volume is not None:
                self.pm_volume[code] = volume
                self.refresh_pm_turnover_cell(code)

            # 手动覆盖的盘低不随自动刷新改写。
            if code not in self.manual_pm_lows:
                self.pm_low[code] = low
                self.refresh_pm_low_cell(code)

            self.update_code_highlight(code)

        if sync_tables:
            self.sync_s_vol_page()
            self.sync_large_cap_page()

    def load_and_lock_pm(self, trading_day, codes=None, sync_tables=True):
        if codes is None:
            codes = self.get_monitored_stocks()

        for code in codes:
            if code not in self.get_monitored_stocks():
                continue

            if (
                code in self.locked_high
                and code in self.locked_low
                and self.pm_volume_is_locked(code)
            ):
                continue

            high, low, volume = get_pm_range(
                self.ctx,
                code,
                trading_day,
            )

            if high is None or low is None:
                print(f"{code} 盘前锁定失败，下次继续重试")
                continue

            self.pm_high[code] = high
            self.locked_high[code] = high
            self.set_s_cell(code, "high", f"{high:.2f}")

            self.pm_volume[code] = volume
            self.locked_volume[code] = volume
            self.refresh_pm_turnover_cell(code)

            if code in self.manual_pm_lows:
                manual_low = float(self.manual_pm_lows[code])
                self.pm_low[code] = manual_low
                self.locked_low[code] = manual_low
                print(
                    f"{code} 09:25盘前高已锁定：high={high}；"
                    f"盘低保留手动值={manual_low}；"
                    f"volume={format_share_volume(volume)}"
                )
            else:
                self.pm_low[code] = low
                self.locked_low[code] = low
                print(
                    f"{code} 09:25盘前数据已锁定："
                    f"high={high} low={low} volume={format_share_volume(volume)}"
                )

            self.refresh_pm_low_cell(code)
            self.update_code_highlight(code)
            latest = self.latest_close.get(code)

            if latest is not None:
                self.check_breakout(code, latest)

        if sync_tables:
            self.sync_s_vol_page()
            self.sync_large_cap_page()


    # ========================================================
    # 开盘 09:30-09:35 触及盘前低点（仅点绿股票）
    # ========================================================

    def invalidate_touched_pm_low(self, code, reason=""):
        """
        清除某票当日“已触及盘前低”记录，并移出过滤票池下半区。

        手动改盘前低后，旧阈值下的触及证明失效，必须走这里重审。
        """

        was_touched = code in self.touched_pm_low_codes

        if was_touched:
            self.touched_pm_low_codes.discard(code)
            self.save_touched_pm_lows()

        if self.opening_low_touch_state.get(code, False):
            self.opening_low_touch_state[code] = False

        self.apply_pm_low_style(code)
        self.sync_stock_page()

        if was_touched:
            suffix = f"：{reason}" if reason else ""
            print(f"{code} 已清除触及盘前低记录{suffix}")

        return was_touched

    def revalidate_touch_after_pm_low_change(
        self,
        code,
        old_low,
        new_low,
    ):
        """
        盘前低点被手动修改或回填后，按新阈值重审触及状态。

        规则：
        1. 阈值变了，或阈值未变但已记为触及：先清掉旧触及；
        2. 若仍在 09:30-09:35，立刻用常规盘实时价按新阈值再检一次。
        """

        try:
            old_value = (
                float(old_low)
                if old_low is not None and pd.notna(old_low)
                else None
            )
        except (TypeError, ValueError):
            old_value = None

        try:
            new_value = (
                float(new_low)
                if new_low is not None and pd.notna(new_low)
                else None
            )
        except (TypeError, ValueError):
            new_value = None

        if (
            old_value is not None
            and new_value is not None
            and abs(old_value - new_value) < 1e-9
            and code not in self.touched_pm_low_codes
        ):
            # 阈值没变、也从未记为触及：无需重审。
            # 若已误记触及，即使数值相同也要作废并按现价重检，
            # 方便手动改盘低后清掉错误入池。
            return

        self.invalidate_touched_pm_low(
            code,
            reason=(
                f"盘低 {old_value} -> {new_value}"
                if old_value is not None or new_value is not None
                else "盘低变更"
            ),
        )

        now = eastern_now()

        if (
            self.session_day == now.date()
            and OPEN_TIME <= now.time() < OPEN_TOUCH_END
            and new_value is not None
            and new_value > 0
            and code in self.manual_highlighted_codes
        ):
            # 允许立刻再检，不受上一秒批量节流挡住。
            self.last_open_touch_batch_at = None
            self.update_opening_low_touch_signals()

    def set_opening_low_touch(self, code, on):
        self.opening_low_touch_state[code] = bool(on)

        if on and code not in self.touched_pm_low_codes:
            self.touched_pm_low_codes.add(code)
            self.save_touched_pm_lows()

        self.apply_pm_low_style(code)

    def clear_opening_touch_signals(self):
        """09:30-09:35 之外，橙色底统一熄灭；当日触及名单仍保留。"""

        changed = False

        for code in list(self.opening_low_touch_state):
            if self.opening_low_touch_state.get(code, False):
                self.opening_low_touch_state[code] = False
                self.apply_pm_low_style(code)
                changed = True

        if changed:
            self.sync_stock_page()

    @staticmethod
    def snapshot_field_price(row, *names):
        """从快照行读取第一个有效正数价格字段。"""

        index = getattr(row, "index", [])

        for name in names:
            if name not in index and name not in row:
                continue

            try:
                price = float(row[name])
            except (TypeError, ValueError, KeyError):
                continue

            if pd.notna(price) and price > 0:
                return price

        return None

    @staticmethod
    def snapshot_rth_touch_price(row, session_day):
        """
        从快照取出可用于“开盘触及盘前低”判定的常规盘价格。

        必须已有有效 open_price。09:30 刚开盘时 last_price 经常仍等于
        盘前 pre_price；若对 open/last 直接取 min，会把盘前低点误判成
        开盘触及，从而把未回踩的票推进过滤票池下半区。
        """

        open_price = App.snapshot_field_price(row, "open_price")

        if open_price is None:
            return None

        update_time = row.get("update_time")

        if update_time is not None and not (
            isinstance(update_time, float) and pd.isna(update_time)
        ):
            try:
                updated_at = pd.to_datetime(update_time)

                if getattr(updated_at, "tzinfo", None) is not None:
                    updated_at = (
                        updated_at.tz_convert(US_EAST).replace(tzinfo=None)
                    )

                if (
                    updated_at.date() != session_day
                    or updated_at.time() < OPEN_TIME
                ):
                    return None
            except (TypeError, ValueError, OverflowError):
                # 时间解析失败时仍允许用 open + 可信 last 兜底。
                pass

        last_price = App.snapshot_field_price(
            row,
            "last_price",
            "price",
            "cur_price",
        )

        if last_price is None:
            # 尚无最新价时，只用开盘价判断是否低开触及。
            return open_price

        pre_price = App.snapshot_field_price(row, "pre_price")

        # last 仍等于盘前价：说明常规盘成交价还没切过来，不能拿来取 min。
        if (
            pre_price is not None
            and abs(last_price - pre_price) < 1e-6
        ):
            return open_price

        # 开盘价与常规盘最新价都计入：低开或开盘后回踩都算触及。
        return min(open_price, last_price)

    def update_opening_low_touch_signals(self):
        """
        美东 09:30-09:35 内，对已点绿的股票用常规盘实时价检测触及盘前低。

        一次 get_market_snapshot 批量读取；必须已有开盘价，且报价时间
        不早于 09:30，避免盘前残留价误触发。触及后橙色提示保持到
        09:35，之后熄灭。
        """

        now = eastern_now()

        if (
            self.session_day != now.date()
            or not (OPEN_TIME <= now.time() < OPEN_TOUCH_END)
        ):
            self.clear_opening_touch_signals()
            return

        now_naive = naive_eastern(now)

        if (
            self.last_open_touch_batch_at is not None
            and (now_naive - self.last_open_touch_batch_at).total_seconds()
            < OPEN_TOUCH_CHECK_SECONDS
        ):
            return

        pending = []
        pm_lows = {}

        for code in list(self.manual_highlighted_codes):
            if not self.code_is_used(code):
                continue

            # 已经触发的保持亮到 09:35，无需继续请求。
            if self.opening_low_touch_state.get(code, False):
                continue

            premarket_low = self.get_premarket_low(code)

            try:
                premarket_low = float(premarket_low)
            except (TypeError, ValueError):
                continue

            if not pd.notna(premarket_low) or premarket_low <= 0:
                continue

            pending.append(code)
            pm_lows[code] = premarket_low

        if not pending:
            return

        self.last_open_touch_batch_at = now_naive

        try:
            ret, data = self.ctx.get_market_snapshot(pending)
        except Exception as error:
            print(f"开盘触及检测快照异常：{error}")
            return

        if ret != RET_OK:
            print(f"开盘触及检测快照失败：{data}")
            return

        if (
            data is None
            or getattr(data, "empty", True)
            or "code" not in getattr(data, "columns", [])
        ):
            return

        for _, row in data.iterrows():
            code = row.get("code")

            if code not in pm_lows:
                continue

            price = self.snapshot_rth_touch_price(row, self.session_day)

            if price is None:
                continue

            premarket_low = pm_lows[code]

            if price <= premarket_low:
                open_price = self.snapshot_field_price(row, "open_price")
                last_price = self.snapshot_field_price(
                    row,
                    "last_price",
                    "price",
                    "cur_price",
                )
                pre_price = self.snapshot_field_price(row, "pre_price")
                self.set_opening_low_touch(code, True)
                print(
                    f"{code} 开盘触及：09:30-09:35常规盘价="
                    f"{price:.6f}，盘前低点={premarket_low:.6f}，"
                    f"open={open_price} last={last_price} "
                    f"pre={pre_price}，结果=已触及"
                )


    # ========================================================
    # 实时 5 分钟 K 订阅
    # ========================================================

    def unsubscribe_5m(self, codes):
        """退订不再监控的股票的实时 5 分钟 K。"""

        pending = [
            code for code in dict.fromkeys(codes)
            if code in self.subscribed_5m and code != BENCHMARK_CODE
        ]

        if not pending:
            return

        try:
            ret, message = self.ctx.unsubscribe(
                pending,
                [SubType.K_5M],
            )
        except Exception as error:
            print(f"实时5分钟K退订异常：{error}")
            return

        if ret != RET_OK:
            print(f"实时5分钟K退订失败：{message}")
            return

        self.subscribed_5m.difference_update(pending)
        print("实时5分钟K退订成功：" + ", ".join(pending))

    def ensure_5m_subscription(self, codes):
        """确保股票已订阅盘中以及盘前盘后的实时 5 分钟 K。"""

        pending = [
            code for code in dict.fromkeys(codes)
            if self.needs_5m_kline(code) and code not in self.subscribed_5m
        ]

        if not pending:
            return True

        try:
            ret, message = self.ctx.subscribe(
                pending,
                [SubType.K_5M],
                subscribe_push=False,
                session=Session.ETH,
            )
        except TypeError as error:
            # 旧版 SDK 没有 session 参数时尝试普通订阅；
            # 若无法取得盘前 K，后面的历史 K 回退仍可继续工作。
            print(f"实时K订阅不支持 session 参数，使用兼容模式：{error}")
            try:
                ret, message = self.ctx.subscribe(
                    pending,
                    [SubType.K_5M],
                    subscribe_push=False,
                )
            except Exception as inner_error:
                print(f"实时5分钟K订阅异常：{inner_error}")
                return False
        except Exception as error:
            print(f"实时5分钟K订阅异常：{error}")
            return False

        if ret != RET_OK:
            print(f"实时5分钟K订阅失败：{message}")
            return False

        self.subscribed_5m.update(pending)
        print("实时5分钟K订阅成功：" + ", ".join(pending))
        return True

    def get_5m_fetch_num(self, expected_end, now=None):
        """
        根据当前时间动态决定 get_cur_kline 需要返回多少根 5M K。

        常规盘内最少取 20 根；16:00 后随着盘后 K 增多，自动扩大返回
        数量，确保 16:00 目标 K 仍包含在结果中。只改变单次返回行数，
        不增加 API 调用次数。富途该接口最多支持 1000 根。
        """

        if now is None:
            now = eastern_now()

        elapsed_seconds = max(
            0.0,
            (
                naive_eastern(now)
                - expected_end
            ).total_seconds(),
        )
        elapsed_bars = math.ceil(
            elapsed_seconds / (5 * 60)
        )

        # 目标 K 本身 + 盘后已形成 K + 12 根缓冲。
        return min(
            1000,
            max(20, elapsed_bars + 13),
        )

    def get_5m_row_by_end_time(self, code, work, end_time, purpose):
        """
        按富途 5 分钟 K 的结束时间精确取行。

        例如：
        - 09:30-09:35 对应 time_key=09:35；
        - 15:55-16:00 对应 time_key=16:00。

        找不到目标时不拿更旧的 K 顶替，由定时器稍后重试。
        """

        if work is None or work.empty:
            return None

        target = pd.Timestamp(end_time)
        matched = work[
            work["_datetime"] == target
        ]

        if matched.empty:
            latest_keys = [
                value.strftime("%H:%M:%S")
                for value in work["_datetime"].tail(8)
            ]
            earliest_key = (
                work.iloc[0]["_datetime"].strftime("%H:%M:%S")
            )
            print(
                f"{code} {purpose}目标K不在当前返回范围："
                f"目标time_key={end_time:%H:%M:%S}，"
                f"最早={earliest_key}，"
                f"最近={latest_keys}；稍后扩大范围重试"
            )
            return None

        return matched.iloc[-1]

    # ========================================================
    # 最新应完成的 5 分钟 K
    # ========================================================

    def get_expected_completed_end(self, now):
        """
        返回已经确认完成的最近一个 5 分钟边界。

        在边界后等待 KLINE_CONFIRM_DELAY_SECONDS 秒，避免 OpenD 尚未把
        上一根 K 的最终 close 写入时，就把边界瞬间的临时值锁死。

        例如确认延迟为 3 秒：
        - 09:34:59：最近完成边界仍为 09:30；
        - 09:35:00-09:35:02：仍等待 09:30-09:35 最终值；
        - 09:35:03：确认边界为 09:35。
        """

        now_naive = naive_eastern(now)
        confirmed_now = now_naive - timedelta(
            seconds=KLINE_CONFIRM_DELAY_SECONDS
        )
        first_end = datetime.combine(self.session_day, FIRST_5M_END)
        session_close = datetime.combine(self.session_day, CLOSE_TIME)

        if self.session_day < now.date():
            return session_close

        if confirmed_now < first_end:
            return None

        boundary = floor_to_5_minutes(confirmed_now)

        if boundary > session_close:
            boundary = session_close

        if boundary < first_end:
            return None

        return boundary

    # ========================================================
    # 加载最新完整 5 分钟 K
    # ========================================================

    def load_latest_completed_bars(self, force=False, codes=None):
        now = eastern_now()

        if (
            self.session_day == now.date()
            and now.time() < FIRST_5M_END
        ):
            return

        expected_end = self.get_expected_completed_end(now)

        if expected_end is None:
            return

        now_naive = naive_eastern(now)

        if codes is None:
            codes = self.get_kline_stocks()

        due_codes = []

        for code in codes:
            if not self.needs_5m_kline(code):
                continue

            last_end = self.last_completed_end.get(code)

            if (
                not force
                and last_end is not None
                and last_end >= expected_end
            ):
                continue

            last_request = self.last_kline_request_at.get(code)

            if (
                not force
                and last_request is not None
                and (now_naive - last_request).total_seconds()
                < KLINE_RETRY_SECONDS
            ):
                continue

            due_codes.append(code)

        if not due_codes:
            return

        for code in due_codes:
            self.last_kline_request_at[code] = now_naive
            self.read_latest_completed_bar(
                code=code,
                expected_end=expected_end,
                force=force,
            )

    def read_latest_completed_bar(
        self,
        code,
        expected_end,
        force=False,
    ):
        """
        读取最新完整 5 分钟 K 的收盘价。

        按富途 5 分钟 K 的结束时间，用 expected_end 精确取得对应完整 K。
        盘后会动态扩大返回根数；目标行尚未返回时保持原显示并重试，
        绝不拿更旧的 K 线收盘价代替。
        """

        self.ensure_5m_subscription([code])

        fetch_num = self.get_5m_fetch_num(
            expected_end=expected_end,
        )

        try:
            ret, data = self.ctx.get_cur_kline(
                code=code,
                num=fetch_num,
                ktype=SubType.K_5M,
                autype=PRICE_AUTYPE,
            )
        except Exception as error:
            print(f"{code} 读取实时5分钟K异常：{error}")
            return

        if ret != RET_OK:
            print(f"{code} 实时5分钟K读取失败：{data}")
            return

        work = prepare_kline_data(data)
        required_columns = {"close", "time_key"}

        if work.empty or not required_columns.issubset(work.columns):
            missing = sorted(required_columns - set(work.columns))
            print(f"{code} 实时5分钟K缺少字段：{missing}")
            return

        work = work[work["_datetime"].dt.date == self.session_day].copy()
        work["close"] = pd.to_numeric(work["close"], errors="coerce")
        work = work.dropna(subset=["close"])
        work = work.sort_values("_datetime").reset_index(drop=True)

        if work.empty:
            print(f"{code} 当天没有实时5分钟K")
            return

        target_row = self.get_5m_row_by_end_time(
            code=code,
            work=work,
            end_time=expected_end,
            purpose="最新完整5M",
        )

        if target_row is None:
            return

        try:
            close = float(target_row["close"])
        except (TypeError, ValueError):
            return

        if not pd.notna(close) or close <= 0:
            return

        bar_end = expected_end
        last_end = self.last_completed_end.get(code)

        if (
            not force
            and last_end is not None
            and bar_end <= last_end
        ):
            return

        self.last_completed_end[code] = bar_end
        self.latest_close[code] = close

        if code == BENCHMARK_CODE:
            self.refresh_all_vs_qqq()
            self.note_shared_5m_boundary(bar_end, update_qqq=True)
        elif code in self.stocks:
            self.set_s_cell(code, "close", f"{close:.2f}")
            self.check_breakout(code, close)
            self.update_vs_qqq(code)
            self.note_shared_5m_boundary(bar_end, update_qqq=False)
        elif code in self.large_cap_stocks:
            # 大盘股不做 S 线，但相对强度与 S 组同一根完整 5M。
            self.update_vs_qqq(code)

        tail_rows = work.tail(5)
        tail_parts = []

        for _, item in tail_rows.iterrows():
            part = f"key={str(item['time_key'])[11:19]}"

            if pd.notna(item.get("close")):
                part += f",close={float(item['close']):.6f}"

            tail_parts.append(part)

        print(
            f"{code} 最新完整5M：结束/time_key={bar_end:%H:%M} "
            f"close={close:.6f} 返回根数={fetch_num} "
            f"来源=time_key精确匹配"
        )
        print(
            f"{code} API最近5根5M原始值："
            + " | ".join(tail_parts)
        )

    # ========================================================
    # 信号判断
    # ========================================================

    def get_s_value(self, code):
        """S 线固定等于盘前高点，不再与昨日收盘价比较。"""

        high = self.locked_high.get(code)

        if high is None:
            high = self.pm_high.get(code)

        return high


    def check_breakout(self, code, close):
        # 突破信号仅针对 S 组；纯大盘股不做 S 线判断。
        if code not in self.stocks:
            return

        s_value = self.get_s_value(code)

        if s_value is None:
            self.set_breakout_signal(code, False)
            print(f"{code} 缺少盘前高点，无法计算 S")
            return

        # 用户要求“在 S 之上”，采用严格大于，不包含等于。
        passed = close > s_value
        self.set_breakout_signal(code, passed)

        print(
            f"{code} 盘前高突破判断：close={close} 盘前高={s_value} "
            f"结果={'突破' if passed else '未突破'}"
        )


    # ========================================================
    # 5M收盘价柔和描边呼吸信号
    # ========================================================

    @staticmethod
    def blend_hex_color(start_color, end_color, amount):
        """在两种十六进制颜色之间平滑插值。"""

        amount = max(0.0, min(float(amount), 1.0))

        def parse(color):
            color = color.lstrip("#")
            return tuple(
                int(color[index:index + 2], 16)
                for index in (0, 2, 4)
            )

        start_rgb = parse(start_color)
        end_rgb = parse(end_color)
        result = tuple(
            round(start + (end - start) * amount)
            for start, end in zip(start_rgb, end_rgb)
        )

        return "#{:02X}{:02X}{:02X}".format(*result)

    def get_close_signal_state(self, code):
        """突破信号生效时返回 green，否则返回 None。"""

        if self.breakout_state.get(code, False):
            return "green"

        return None

    def apply_close_signal_style(self, code, intensity=None):
        """
        应用柔和呼吸样式。

        背景始终保持高饱和度绿色，在深色与亮色之间平滑变化；
        数字始终使用白色粗体，确保一眼可见。
        """

        state = self.get_close_signal_state(code)

        if intensity is None:
            # 信号刚触发时直接显示在中等亮度，避免等待动画下一帧。
            intensity = 0.55

        for row in self.iter_s_rows(code):
            label = row.get("close")

            if label is None:
                continue

            if state == "green":
                label.config(
                    bg=self.blend_hex_color(
                        self.CLOSE_GREEN_BG_LOW,
                        self.CLOSE_GREEN_BG_HIGH,
                        intensity,
                    ),
                    fg=self.blend_hex_color(
                        self.CLOSE_GREEN_FG_LOW,
                        self.CLOSE_GREEN_FG_HIGH,
                        intensity,
                    ),
                    highlightbackground=self.blend_hex_color(
                        self.CLOSE_GREEN_BORDER_LOW,
                        self.CLOSE_GREEN_BORDER_HIGH,
                        intensity,
                    ),
                    font=("Consolas", 10, "bold"),
                )

            else:
                label.config(
                    bg=self.NORMAL_BG,
                    fg=self.TEXT_PRIMARY,
                    highlightbackground=self.BORDER_BG,
                    font=("Consolas", 10, "normal"),
                )

    def animate_close_signals(self):
        """
        单一 Tkinter 定时器驱动全部有效信号。

        动画只修改 UI，不读取行情、不访问 OpenD，也不会增加任何
        富途 API 调用次数。
        """

        self.signal_breath_job = None

        if self.closed:
            return

        step_seconds = self.SIGNAL_BREATH_INTERVAL_MS / 1000.0
        phase_step = (
            2.0
            * math.pi
            * step_seconds
            / self.SIGNAL_BREATH_PERIOD_SECONDS
        )
        self.signal_breath_phase = (
            self.signal_breath_phase + phase_step
        ) % (2.0 * math.pi)

        # 余弦缓动：在两端自然减速，不会出现突然明暗跳变。
        wave = (
            1.0 - math.cos(self.signal_breath_phase)
        ) / 2.0

        # 在高饱和度深色和亮色之间完整呼吸。
        intensity = 0.05 + wave * 0.95

        for code in self.get_monitored_stocks():
            if self.get_close_signal_state(code) is not None:
                self.apply_close_signal_style(
                    code,
                    intensity=intensity,
                )

        self.signal_breath_job = self.root.after(
            self.SIGNAL_BREATH_INTERVAL_MS,
            self.animate_close_signals,
        )

    def set_breakout_signal(self, code, on):
        self.breakout_state[code] = bool(on)
        self.apply_close_signal_style(code)
        self.sync_stock_page()

    # ========================================================
    # 关闭
    # ========================================================

    def on_close(self):
        if self.closed:
            return

        if self.signal_breath_job is not None:
            try:
                self.root.after_cancel(self.signal_breath_job)
            except tk.TclError:
                pass
            self.signal_breath_job = None

        if self.geometry_save_job is not None:
            try:
                self.root.after_cancel(self.geometry_save_job)
            except tk.TclError:
                pass
            self.geometry_save_job = None

        self.save_window_geometry()
        self.closed = True

        try:
            self.ctx.close()
            print("富途连接已关闭")

        except Exception as error:
            print(f"关闭富途连接异常：{error}")

        self.root.destroy()


# ============================================================
# 启动
# ============================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()