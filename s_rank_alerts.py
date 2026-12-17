# -*- coding: utf-8 -*-
"""价格提醒的纯计算模块（不依赖 Tk / 不依赖富途，可单独跑测试）。

来源：IGO 给的通达信公式（跑在**北京时间轴**上）：

    PMIN:=IF(PERIOD=0,1,IF(PERIOD=1,5,IF(PERIOD=2,15,IF(PERIOD=3,30,IF(PERIOD=4,60,0)))));
    USABLE:=PMIN>0 AND PMIN<=5;
    T0:=HOUR*60+MINUTE;
    TM:=IF(T0>=960,T0-960,T0+480);
    TB:=TM-PMIN+1;
    IS_PRE:=USABLE AND TB>=1 AND TB<=325;
    IS_REG:=USABLE AND TB>=326 AND TB<=720;
    PM_START:=IS_PRE AND REF(IS_PRE,1)=0;
    REG_START:=IS_REG AND REF(IS_REG,1)=1;
    REG_FINISH:=IS_REG=0 AND REF(IS_REG,1)=1;
    PM_BARS:=BARSLAST(PM_START)+1;
    REG_BARS:=BARSLAST(REG_START)+1;
    PM_HIGH:=IF(COUNT(IS_PRE,PM_BARS)>0,HHV(IF(IS_PRE,HIGH,-1000000),PM_BARS),DRAWNULL);
    PM_LOW :=IF(COUNT(IS_PRE,PM_BARS)>0,LLV(IF(IS_PRE,LOW, 1000000),PM_BARS),DRAWNULL);
    REG_HIGH:=IF(COUNT(IS_REG,REG_BARS)>0,HHV(IF(IS_REG,HIGH,-1000000),REG_BARS),DRAWNULL);
    REG_LOW :=IF(COUNT(IS_REG,REG_BARS)>0,LLV(IF(IS_REG,LOW, 1000000),REG_BARS),DRAWNULL);
    OFF:=BARSLAST(REG_FINISH)+1;
    LAST_REG_HIGH:=REF(REG_HIGH,OFF);
    LAST_REG_LOW :=REF(REG_LOW,OFF);
    LAST_REG_CLOSE:=REF(CLOSE,OFF);

语义（本模块实现的含义）：

* **盘前段** = 北京时间轴 [16:01, 21:25]（TB 1..325，325 根 1 分钟 K）
* **正常时段** = 北京时间轴 [21:26, 次日 04:00]（TB 326..720，395 根）
  夏令时（ET+12）换算过去正好是美东 04:01~09:25 盘前 / 09:26~16:00 正常盘，
  与富途 K_1M 实测的首根 04:01 完全吻合。
* **PM_HIGH / PM_LOW** = **当日盘前段**（含进行中）的最高 / 最低价
  —— 这就是「盘前高点」，用作默认提醒价。
* **LAST_REG_HIGH / LOW / CLOSE** = **上一个完整正常时段**的高 / 低 / 收
  —— 即「昨高 / 昨低 / 昨收」。

**时区口径（重要）**：公式把 16:00 写死在**北京时间轴**上，
只在**夏令时**（北京 = ET+12）恰好等于美股真实时段。
冬令时（北京 = ET+13）同一个公式会把真实盘前的最后 1 小时错划进「正常时段」，
盘前高点就取错了。
因此本模块**改成按 ET 自己锚定**（起点 04:00 ET，段长仍是 325 / 395 根），
**夏令时与公式逐根等价，冬令时也保持「盘前高点 = 真实盘前高点」的语义**。

**昨高/昨低/昨收的取数**：公式里的 LAST_REG_* 是「上一根完整正常时段」的统计量。
本模块**优先用日 K**（K_DAY 的上一根已收盘日线）—— 那是权威口径；
日 K 缺失时才退回 1 分钟 K 的段内统计（1M 单次最多 1000 根，
跨不上「昨日盘前 + 昨日全天」，回退值可能偏低）。
"""

import numpy as np
import pandas as pd

# 公式里的 PMIN（PERIOD=0 → 1 分钟）
PMIN = 1
# 盘前段 / 正常时段在 TB 轴上的区间（TB = TM - PMIN + 1）
PRE_TB_MIN, PRE_TB_MAX = 1, 325
REG_TB_MIN, REG_TB_MAX = 326, 720
# 交易日的锚点：ET 04:00（美股盘前开盘）
ET_SESSION_ANCHOR_MINUTES = 4 * 60

TIME_KEY_COLUMN = "time_key"

# 提醒判定窗口 = **正常盘**：TB 326~720（09:26~16:00 ET）。
# 为什么必须卡这个窗口（2026-10-27）：盘前高低点算的是「盘前到 09:25 的极值」，
# 价格在盘前每创一次新高/新低，这个数就跟着跳，于是又「触及」自己 ——
# 基准每 5 分钟刷一次就会自触发一次误报。所以两条判定线在盘前都不可用，
# 只有 09:26 高低点冻结之后才是固定的触发线。盘后（TB>720）同理不判。
ALERT_REG_START_TB = 326
ALERT_REG_END_TB = 720


def _session_minutes(time_values):
    """把富途的**美东**时间转成交易分钟轴 TB（= 距 04:00 ET 的分钟数）。

    夏令时与 IGO 给的通达信公式逐根等价；冬令时不会把真实盘前错划进正常盘。
    """
    index = pd.DatetimeIndex(pd.to_datetime(time_values, errors="coerce"))
    if len(index) == 0:
        return pd.Series(dtype="float64")
    minutes = index.hour * 60 + index.minute
    delta = (minutes - ET_SESSION_ANCHOR_MINUTES) % 1440
    return pd.Series(delta.to_numpy(dtype="float64"), index=range(len(minutes)))


def _frame_dates(time_values):
    """富途 time_key（美东）对应的日历日期。"""
    index = pd.DatetimeIndex(pd.to_datetime(time_values, errors="coerce"))
    return pd.Series(index.date, index=range(len(index)))


def compute_premarket_levels(data, session_date=None):
    """算出**当日盘前段**的最高 / 最低价（默认提醒价就是 PM_HIGH）。

    参数
    ----
    data : DataFrame 或 None
        1 分钟 K 线，需含 `time_key`（美东时间字符串）、`high`、`low`。
    session_date : date 或 None
        只取这一天的盘前段；None = 取数据里**最后一个**盘前段。

    返回 dict：pm_high / pm_low / has_pre / bars
    """
    empty = {"pm_high": None, "pm_low": None, "has_pre": False, "bars": 0}
    if data is None or getattr(data, "empty", True):
        return empty
    if TIME_KEY_COLUMN not in data.columns:
        return empty

    frame = data.copy()
    for column in ("high", "low"):
        if column not in frame.columns:
            return empty
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["high", "low"])
    if frame.empty:
        return empty

    if "_datetime" in frame.columns and pd.api.types.is_datetime64_any_dtype(frame["_datetime"]):
        dt_index = pd.DatetimeIndex(frame["_datetime"])
    else:
        dt_index = pd.DatetimeIndex(pd.to_datetime(frame[TIME_KEY_COLUMN], errors="coerce"))
    valid = ~dt_index.isna()
    if not valid.any():
        return empty
    frame = frame.loc[valid].reset_index(drop=True)
    dt_index = dt_index[valid]

    minutes = (dt_index.hour * 60 + dt_index.minute - ET_SESSION_ANCHOR_MINUTES) % 1440
    tb = minutes.to_numpy(dtype="float64") - PMIN + 1
    is_pre = (tb >= PRE_TB_MIN) & (tb <= PRE_TB_MAX)

    if session_date is not None:
        keep = dt_index.date == session_date
        # 限定到当日：盘前段必须整段都在当日，否则统计会串到前一天
        is_pre = is_pre & keep
        if not is_pre.any():
            return empty

    high = frame["high"].to_numpy(dtype="float64")
    low = frame["low"].to_numpy(dtype="float64")

    starts = is_pre & ~np.concatenate(([False], is_pre[:-1]))
    # 段 ID 只在盘前行上递增：**非盘前行必须排除**，
    # 否则后面的正常盘会被算进上一段盘前（PM_HIGH 直接变成全天最高）。
    seg_id = np.where(is_pre, np.cumsum(starts), -1)

    # 只取**最后一个**盘前段（当日盘前，而非几天前的）
    last_seg = seg_id[is_pre].max() if is_pre.any() else None
    if last_seg is None:
        return empty
    mask = is_pre & (seg_id == last_seg)
    if not mask.any():
        return empty
    return {
        "pm_high": _to_float(high[mask].max()),
        "pm_low": _to_float(low[mask].min()),
        "has_pre": True,
        "bars": int(mask.sum()),
    }


def compute_previous_daily(daily, session_date=None):
    """用**日 K**取「上一个已收盘交易日」的高 / 低 / 收（昨高 / 昨低 / 昨收）。

    参数
    ----
    daily : DataFrame 或 None
        日 K 线，需含 `time_key`、`high`、`low`、`close`。
    session_date : date 或 None
        这一天的日线是**盘中未走完**的，必须排除；None = 取最后一根。

    返回 dict：last_reg_high / last_reg_low / last_reg_close / date
    """
    empty = {
        "last_reg_high": None,
        "last_reg_low": None,
        "last_reg_close": None,
        "date": None,
    }
    if daily is None or getattr(daily, "empty", True):
        return empty
    if TIME_KEY_COLUMN not in daily.columns:
        return empty

    frame = daily.copy()
    for column in ("high", "low", "close"):
        if column not in frame.columns:
            return empty
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["high", "low", "close"])
    if frame.empty:
        return empty
    frame = frame.sort_values(TIME_KEY_COLUMN).reset_index(drop=True)

    if session_date is not None:
        dates = _frame_dates(frame[TIME_KEY_COLUMN])
        frame = frame[(dates != session_date).to_numpy()].reset_index(drop=True)
        if frame.empty:
            return empty

    last = frame.iloc[-1]
    return {
        "last_reg_high": _to_float(last["high"]),
        "last_reg_low": _to_float(last["low"]),
        "last_reg_close": _to_float(last["close"]),
        "date": str(last[TIME_KEY_COLUMN])[:10],
    }


def compute_session_metrics(data, daily=None, session_date=None):
    """一次性算出提醒功能要用的全部基准值。

    返回 dict：
        pm_high / pm_low               当日盘前高 / 盘前低
        last_reg_high / low / close    昨高 / 昨低 / 昨收
        has_pre / has_reg
        bars
    """
    result = {
        "pm_high": None,
        "pm_low": None,
        "reg_high": None,
        "reg_low": None,
        "last_reg_high": None,
        "last_reg_low": None,
        "last_reg_close": None,
        "has_pre": False,
        "has_reg": False,
        "bars": 0,
    }
    pre = compute_premarket_levels(data, session_date=session_date)
    result["pm_high"] = pre["pm_high"]
    result["pm_low"] = pre["pm_low"]
    result["has_pre"] = pre["has_pre"]

    # 昨高/昨低/昨收：日 K 优先，缺失才退回 1M 段内统计
    previous = compute_previous_daily(daily, session_date=session_date)
    result["last_reg_high"] = previous["last_reg_high"]
    result["last_reg_low"] = previous["last_reg_low"]
    result["last_reg_close"] = previous["last_reg_close"]
    if result["last_reg_close"] is None:
        fallback = _last_completed_regular_segment(data, session_date=session_date)
        result["last_reg_high"] = fallback["last_reg_high"]
        result["last_reg_low"] = fallback["last_reg_low"]
        result["last_reg_close"] = fallback["last_reg_close"]
    result["bars"] = pre["bars"]
    return result


def _last_completed_regular_segment(data, session_date=None):
    """从 1 分钟 K 找「上一个已结束的正常时段」的高 / 低 / 收（退路口径）。"""
    empty = {"last_reg_high": None, "last_reg_low": None, "last_reg_close": None}
    if data is None or getattr(data, "empty", True):
        return empty
    if TIME_KEY_COLUMN not in data.columns:
        return empty
    frame = data.copy()
    for column in ("high", "low", "close"):
        if column not in frame.columns:
            return empty
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["high", "low", "close"])
    if frame.empty:
        return empty
    frame = frame.sort_values(TIME_KEY_COLUMN).reset_index(drop=True)

    minutes = _session_minutes(frame[TIME_KEY_COLUMN])
    valid = minutes.notna().to_numpy()
    if not valid.any():
        return empty
    frame = frame.loc[valid].reset_index(drop=True)
    minutes = minutes[valid].reset_index(drop=True)

    tb = minutes.to_numpy() - PMIN + 1
    is_reg = (tb >= REG_TB_MIN) & (tb <= REG_TB_MAX)
    if not is_reg.any():
        return empty
    if session_date is not None:
        dates = _frame_dates(frame[TIME_KEY_COLUMN])
        is_reg = is_reg & (dates != session_date).to_numpy()
        if not is_reg.any():
            return empty

    high = frame["high"].to_numpy(dtype="float64")
    low = frame["low"].to_numpy(dtype="float64")
    close = frame["close"].to_numpy(dtype="float64")

    starts = is_reg & ~np.concatenate(([False], is_reg[:-1]))
    seg_id = np.where(is_reg, np.cumsum(starts), -1)
    seg_stats = {}
    for segment in np.unique(seg_id[is_reg]):
        mask = is_reg & (seg_id == segment)
        positions = np.flatnonzero(mask)
        seg_stats[segment] = {
            "high": float(np.nanmax(high[mask])),
            "low": float(np.nanmin(low[mask])),
            "close": float(close[positions[-1]]),
            "end_pos": int(positions[-1]),
        }
    total = len(frame)
    ended = [s for s in seg_stats.values() if s["end_pos"] < total - 1]
    if not ended:
        return empty
    last = ended[-1]
    return {
        "last_reg_high": _to_float(last["high"]),
        "last_reg_low": _to_float(last["low"]),
        "last_reg_close": _to_float(last["close"]),
    }


def _tb_of(time_key):
    """time_key（美东）→ TB（距 04:00 ET 的分钟数）；解析不了 → None。"""
    stamp = pd.to_datetime(str(time_key or ""), errors="coerce")
    if pd.isna(stamp):
        return None
    minutes = int(stamp.hour) * 60 + int(stamp.minute)
    return int((minutes - ET_SESSION_ANCHOR_MINUTES) % 1440)


def filter_regular_bars(bars, session_date=None):
    """只保留**正常盘**的 1 分钟 K（TB 326~720），盘前/盘后一律剔除。

    参数 bars 形如 [(time_key, high, low, close), ...]。
    剔除盘前不是「保守」而是「必须」：盘前高低点会跟着价格自己跳（见窗口常量注释）。

    session_date 给了就**再按日历日过滤**（只留当天的 K）：停牌或行情延迟时，
    最新几根可能还停在昨天，不过滤就会拿昨天的 K 判今天的突破。
    """
    kept = []
    want = str(session_date) if session_date else None
    for bar in bars or ():
        if not bar:
            continue
        key = str(bar[0] or "")
        if want and not key.startswith(want):
            continue
        tb = _tb_of(key)
        if tb is None:
            continue
        if ALERT_REG_START_TB <= tb <= ALERT_REG_END_TB:
            kept.append(bar)
    return kept


def _group5_key(time_key):
    """1 分钟 K → 所属 5 分钟周期的 key（按钟面 5 分钟整除）。

    09:26~09:29 归 `09:25` 组、09:30~09:34 归 `09:30` 组 —— 与富途 5M K 的周期边界一致，
    所以组内最后一根的收盘价就是那根 5 分钟 K 的收盘价（差的只是那一分钟的数据）。
    """
    stamp = pd.to_datetime(str(time_key or ""), errors="coerce")
    if pd.isna(stamp):
        return None
    return (
        f"{int(stamp.year):04d}-{int(stamp.month):02d}-{int(stamp.day):02d} "
        f"{int(stamp.hour):02d}:{int(stamp.minute) // 5 * 5:02d}"
    )


def _is_period_end(time_key):
    """这根 1 分钟 K 是不是所属 5 分钟周期的最后一分钟（走完它这个周期就收完了）。"""
    stamp = pd.to_datetime(str(time_key or ""), errors="coerce")
    if pd.isna(stamp):
        return False
    return int(stamp.minute) % 5 == 4


def five_minute_groups(bars):
    """1 分钟 K → 按 5 分钟周期分组 → [[(time_key, close), ...], ...]（时间升序）。

    为什么要**自己拼**而不是订阅 `K_5M`：订阅额度是全局 100，全池 48 只再各订一个 5M
    就是 96 个，加上 5 分钟 K 线任务直接爆额度（2026-10-27 那次提醒价全 `-` 就是这么来的）。
    自己拼零额度，而且拼出来的收盘价与富途 5M K 完全相同。
    """
    groups, keys = [], []
    for bar in bars or ():
        if not bar:
            continue
        key5 = _group5_key(bar[0])
        close = _to_float(bar[3])
        if key5 is None or close is None:
            continue
        if keys and keys[-1] == key5:
            groups[-1].append((bar[0], close))
        else:
            keys.append(key5)
            groups.append([(bar[0], close)])
    return groups


def stand_state(bars, price):
    """上破状态：**5 分钟收盘**定状态（2026-11-04 用户口径：对称）。

    `bars` 最后一根是**尚未收盘**的当前根（先剔除再算 —— 它的收盘价还在变）。

    规则（每次都用窗口内数据整体重算，不依赖历史，程序中途启动 / 手动改线也不会算错）：
      * 只看**已经走完**的 5 分钟周期，用它的收盘价定状态：收在线上方 = 亮，下方 = 灭；
      * 当前这个 5 分钟周期还没走完 → 不参与（不再用 1 分钟抢先点亮）。

    改口径原因：旧的「1 分钟点亮 / 5 分钟熄灭」是**不对称**的 —— 刚突破就亮，
    但跌回要等 5 分钟才灭，会出现「价格已经跌破、名字还绿着」的错觉。
    对称之后亮和灭都按同一个 5 分钟收盘，代价是刚突破后最多要等 5 分钟才变色。

    窗口里连一个完整的 5 分钟周期都没有 → 返回 None（保持原状，别乱灭）。
    """
    if not bars or len(bars) < 2:
        return None
    price = _to_float(price)
    if price is None:
        return None
    groups = five_minute_groups(bars[:-1])
    if not groups:
        return None
    if not any(_is_period_end(group[-1][0]) for group in groups):
        # 一根完整 5 分钟周期都凑不齐（刚开盘 / 数据不足）→ 不下结论
        return None
    state = False
    for group in groups:
        if _is_period_end(group[-1][0]):
            # 只认走完的 5 分钟收盘价，未走完的组直接跳过
            state = group[-1][1] > price
    return state


def detect_stand(prev_close, cur_close, price):
    """判断一根**已收盘**的 1 分钟 K 是否「站上」提醒价（突破成立）。

    返回 "up" / None。与 `detect_cross`（触及型）的分工：
      * 触及型 = 影线碰到就算 —— 给下方的支撑/止损位用，要快
      * 站稳型 = 收盘价在价上方才算 —— 给上破盘前高点用，防插针假突破

    规则：
      * 本根收盘价必须**严格大于**提醒价（等于不算站上）
      * 上一根收盘价已经在价上方 → 不算新的突破（不重复报）
    """
    if price is None:
        return None
    try:
        price = float(price)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(price) or price <= 0:
        return None

    def num(value):
        if value is None:
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if np.isfinite(value) else None

    cc = num(cur_close)
    pc = num(prev_close)
    if cc is None or cc <= price:
        return None
    if pc is not None and pc > price:
        return None
    return "up"


def detect_cross(prev_high, prev_low, cur_high, cur_low, price):
    """判断这一根 1 分钟 K 是否**触及**提醒价。

    返回 "up" / "down" / None。
    规则（只看相邻两根，避免价格早就挂在价上时反复触发）：
      * 触及 = 该根的 [low, high] 区间包含提醒价
      * 上一根已经触及 → 本根不算（同一段行情只报一次）
      * 方向：上一根整体在价下 → "up"（向上突破）；上一根整体在价上 → "down"
    """
    if price is None:
        return None
    try:
        price = float(price)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(price) or price <= 0:
        return None

    def num(value):
        if value is None:
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value if np.isfinite(value) else None

    ch, cl = num(cur_high), num(cur_low)
    ph, pl = num(prev_high), num(prev_low)
    if ch is None or cl is None:
        return None

    # 本根必须真的碰到这个价（区间包含）
    if not (cl <= price <= ch):
        return None
    # 上一根已经碰到过 → 不重复报
    if ph is not None and pl is not None and pl <= price <= ph:
        return None
    if ph is None or ph < price:
        return "up"
    if pl is not None and pl > price:
        return "down"
    return "up"


def evaluate_alert_bars(bars, price, mode="touch"):
    """按判定方式解释最近几根 1 分钟 K → (是否触发, 判定依据的 K 的 time_key)。

    参数
    ----
    bars : list of (time_key, high, low, close)
        按时间升序，**最后一根是尚未收盘的当前根**。
    mode : "touch" / "close"
        touch = 触及型（下破位用）：影线碰到区间就算，灵敏、要快
        close = 站稳型（上破位用）：1 分钟**收盘价**在上方才算，防插针假突破

    返回的 key 是上层做「同一根只报一次」去重的依据：
    touch 用当前根，close 用最近一根已收盘的根（当前根还没走完，不能拿来确认）。
    """
    if not bars:
        return False, None
    if mode == "close":
        # 当前根的收盘价还在变 → 只认已收盘的那根
        if len(bars) < 2:
            return False, None
        cur = bars[-2]
        prev = bars[-3] if len(bars) >= 3 else None
        direction = detect_stand(prev[3] if prev else None, cur[3], price)
        return direction is not None, cur[0]
    if len(bars) < 2:
        return False, None
    prev, cur = bars[-2], bars[-1]
    direction = detect_cross(prev[1], prev[2], cur[1], cur[2], price)
    return direction is not None, cur[0]


def _to_float(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(value) or value <= 0:
        return None
    return value


# ---------------------------------------------------------------- 提醒价持久化
# 文件格式：每行 `US.NVDA=213.90`，`#` 开头是注释。
# 只存**用户手动改过**的提醒价；没存过的票用默认盘前高点（跟着行情自动变）。
#
# **手动价只在当天有效**：文件头写一行 `# session_day=YYYY-MM-DD`，
# 程序启动 / 会话日翻转时若发现不是今天 → 手动价全部丢弃，回到自动盘前高点。
# 手动价是「今天的临时覆盖」，不该永久压着自动基准不动。


def _read_session_day(text):
    """读文件头 `# session_day=YYYY-MM-DD`；没有这行（旧版文件）→ None。"""
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line.startswith("#"):
            continue
        body = line.lstrip("#").strip()
        if not body.lower().startswith("session_day="):
            continue
        value = body.split("=", 1)[1].strip()
        return value or None
    return None


def parse_alert_config_pair(text):
    """解析 → (上破线 {code: price}, 下破线 {code: price}, session_day)。

    格式：
        US.NVDA=213.90          上破线（旧格式，语义不变）
        US.NVDA:down=195.20     下破线
    下破线没写就是「没有下破线」，回落到当日盘前低点（不是 0）。
    未知后缀（含 `:` 但不是 `:down`）整行跳过，别让它污染代码。
    """
    up, down = {}, {}
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().upper()
        price = _to_float(value.strip())
        if not key or price is None:
            continue
        if key.endswith(":DOWN"):
            code = key[: -len(":DOWN")].strip()
            if code:
                down[code] = price
        elif ":" in key:
            continue
        else:
            up[key] = price
    return up, down, _read_session_day(text)


def parse_alert_config(text):
    """解析提醒价配置文本 → {code: price}（**只含上破线**，旧调用点兼容）。"""
    up, _down, _day = parse_alert_config_pair(text)
    return up


def parse_alert_config_with_day(text):
    """解析 → ({code: 上破价}, session_day)。旧调用点兼容。"""
    up, _down, day = parse_alert_config_pair(text)
    return up, day


def format_alert_config(mapping, session_day=None, down_map=None):
    """(上破线, 下破线) → 配置文本（按代码排序，输出稳定）。

    session_day 给了就写文件头 `# session_day=YYYY-MM-DD`（手动价的生效日）。
    上破线写 `CODE=价`（与旧版格式完全一致），下破线写 `CODE:down=价`。
    """
    lines = [
        "# 价格提醒配置（手动价只在当天有效）",
        "#   代码=价        上破线：1 分钟收盘站上 → 股票格高亮；触及 → 价格格闪灯",
        "#   代码:down=价   下破线：最低价触及   → 价格格闪灯",
        "#   删掉某一行 = 该线回到默认（上破=当日盘前高，下破=当日盘前低）",
    ]
    if session_day:
        lines.append(f"# session_day={session_day}")
    down_map = down_map or {}

    def fmt(value):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return text or "0"

    for code in sorted(set(mapping or {}) | set(down_map)):
        up_price = _to_float((mapping or {}).get(code))
        down_price = _to_float(down_map.get(code))
        if up_price is not None:
            lines.append(f"{code}={fmt(up_price)}")
        if down_price is not None:
            lines.append(f"{code}:down={fmt(down_price)}")
    return "\n".join(lines) + "\n"
