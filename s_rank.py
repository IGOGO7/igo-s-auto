# -*- coding: utf-8 -*-
"""
L 组 换手率 · 相对强度（igo-s-auto：个股概念表 + 自建主题）

页头两个页签（2026-10-26 起按 IGO 要求只保留 L 组）：
  - L 组：今天主要做多的目标。富途牛牛自定义组「L」（FUTU_LONG_GROUP_NAME），
    本地名单 s_rank_L_stocks.txt / s_rank_L_groups.txt / s_rank_L_featured_pins.txt。
    同步 / 写回排序 / 应用概念表 / 删 / 清空 / 精选 全部按本组走。
  - 选股：条件选股预览，行内「L」或顶部「加入L」把票加进 L 组。
  概念表（s_rank_stock_concepts.txt）对名单组生效。

价格口径（2026-10-15 起「显示价 / 排序价」分离，勿再合回去）：
  - **显示价** `self.latest_close`：只来自**快照**（盘前 pre_price / 盘中 last_price），
    走 `pm_timer`（PM_REFRESH_MS，当前 30 秒）。表格「相对强度」列、分栏表头、页头 QQQ 涨幅
    都读它 → 实时。
  - **排序价** `self.sort_close`：只来自**5 分钟 K 线收盘**（同一根内恒定），
    用于**行序 / 精选评选 / 板块先后** → 稳定不抖。
    函数：`get_sort_price` / `get_sort_change_pct` / `get_sort_relative_strength` / `get_group_sort_change`。
  - 两者偏离 > `SORT_PRICE_FALLBACK_GAP`（8%）时判为 5M 失真或卡死，排序回退用显示价。
    阈值**不能调小**：两者天然相差最多 5 分钟涨幅，过小会让「排序不抖」失效。
  - 2026-10-15 之前 latest_close 被 `code not in last_completed_end` 门禁挡住，
    现价会锁死在 5 分钟前的 K 线上、5M 一卡就永久冻结 —— **别再加回去**。
  - 昨收基准：盘前由 `pre_price/(1+pre_change_rate)` 反推（`prev_close_price` 盘前是 T-2），
    开盘后用 `prev_close_price`，但经 `_resolve_previous_close` 校验：
    偏离现有值 > `PREV_CLOSE_SANITY_TOLERANCE`（1.5%）判为 T-2 口径，**沿用旧值**并提示一次。

名单权威：富途牛牛的自定义组「L」。
  - 「同步 L」从牛牛拉取并覆盖本地名单；本地多出的票一律丢弃。
  - 🔒 **2026-11-05 起：软件对牛牛 L 组「只读不写」**（用户口径「方案 1」）。
    牛牛 L 组 = 你**盘前手工建**的名单，软件绝不擅自改它：
    · 不再自动 ADD「精选自动票」（原来只加不减，会把你建的名单越塞越满）；
    · 不再自动 MOVE_OUT 剔红档（原来会擅自删你的成员）；
    · 「同步 L」纯粹是读，「写回排序」只调名次、不增删成员。
    原因：自动写回是「L 组被污染」和「隐藏的票又回来」的根源。
  - 启动**不**自动拉牛牛（2026-11-18 用户要求，`AUTO_PULL_ON_STARTUP=False`）；
    牛牛名单只在手动点 L 组页「富途→软件」时才覆盖本地。
  - 「写回排序」只改顺序，不增删成员；顺序按「精选」栏优先，其余按各分栏顺序跟上。
  - 选股页行内「L」/ 顶部「加入L」：ADD 进牛牛 **L 组**（只加不删）。
    「加入L」= 把选股列表里所有绿档票一次性加进去，纯手动、点了才动
    （**绿档自动补票 2026-10-27 已按用户要求整体下线**）。
  - 组内「删」/「清空」：写回当前组的牛牛组（MOVE_OUT）。**都没有二次确认**（用户要求单击即执行）。

概念表（s_rank_stock_concepts.txt）是本地分类的唯一规则：
  - 同步 / 「应用概念表」→ 按概念表自动归类（对 L 组生效）；
    命中更新对应概念栏，未命中进「未分类」。
  - 纯本地自定义概念分类，不使用富途自带概念。

本地分栏优先级：
  0. 「精选」——固定置顶，各板块各出一只（**「未分类」也算一个板块**）：
     · 入选：各板块**涨幅最高**（相对强度最大）的一只，须 ≥ +FEATURED_MIN_RS（1%）；
       栏内顺序**跟随当前排序键**（默认换手率 → 量能最强在前；点表头切相对强度 → 涨幅最高在前）。
     手动「加入精选」的票与 QQQ 不受此限；QQQ 固定排在本栏末尾；
     精选票在原板块仍会重复显示；写回排序时本栏排在最先。
  1. 自建主题（THEME.*）——叙事锁定；概念表也不覆盖。
  2. 自定义概念（USER.*）——来自概念表，同名进同一栏。
  3. 「未分类」——无概念 / 手动移出 / 概念表未命中（非锁定，以后补进概念表仍可分走）。

默认排序（名单页）：**盘前换手率降序**（相对成交量最强的排最前，2026-10-24 起）；
点表头「盘前换手率 / 相对强度」可切换，再点一次反向。选股页默认仍按相对强度。

Ctrl 多选右键：移到主题/概念、新建主题并移入、移到未分类。
点「应用概念表」可在不重启时重读文件（按概念表整体重排）。

健壮性护栏（2026-10-25 全代码审查后加固，改动前先读这段）：
  - **周末短路**：`is_weekend()` 只让 pm/kline 定时器停跑后台请求，
    界面继续显示周五最后的数据（不重置、不清空）—— 这是预期行为。
  - **后台看门狗**：`run_futu_background` 登记任务，`watchdog_timer` 每 30s 对账；
    超过 `BG_JOB_TIMEOUT_SECONDS`（300s）未归 → 判 OpenD 卡死，
    `reset_busy_flags()` 强制放行 busy 标志（线程杀不掉，但 UI 不能废）。
  - **读失败不写回**：`load_stock_file` / `load_group_file` 读不到返回 None，
    `_load_stock_list` / `_load_group_map` 记进 `_read_failed_files`，
    `_save_stock_list` / `_save_group_map_file` 拒绝写这些文件 —— 空表覆盖真名单是事故源。
  - **会话日隔离**：kline done 与快照 done 都带 session_day，跨 04:00 的旧数据整体丢弃。
  - **昨收来源**：只认快照链路（`snapshot_strength_levels` 盘前反推 + `_resolve_previous_close`
    的 T-2 保护）。🚨 **5M K 昨收对账已于 2026-11-18 默认关闭**（`KLINE_PREV_CLOSE_CROSSCHECK=False`）：
    当日首根 5M 的 `last_close` 实测定案是**盘前价而非昨收**（extended_time/Session.ETH 下），
    拿它对账把正确昨收改错（NVDA 155→163、NBIS 106→118 等，7 只里 5 只中招）→ 涨幅/相对强度
    整列失真。2026-11-16「首根 last_close=昨收」的旧结论已被今天实盘推翻，保留开关供回退。

运行：
    .venv\\Scripts\\python.exe s_rank.py

和 igo.py / 原版 igo-s 不要同时写回排序。
"""

import math
import os
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytz
from futu import (
    AuType,
    Market,
    ModifyUserSecurityOp,
    OpenQuoteContext,
    RET_OK,
    Session,
    SimpleFilter,
    SortDir,
    StockField,
    SubType,
)

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

# 🚨 打包后的 exe 可能被放到**子目录**（比如 PyInstaller 的 dist\）或被拷到别处
# → 同目录没有数据文件 → 池子显示「为空」。
# 兜底：从 exe 所在目录**往上找 3 层**，哪层有 `s_rank_L_stocks.txt` 就用哪层当 BASE_DIR。
# 找不到就用原处（让它空着，也别乱指向别的目录）。
def _resolve_data_dir(start: Path) -> Path:
    """找数据文件所在目录：优先当前目录，往上最多找 3 层。"""
    current = start
    for _ in range(4):
        if (current / "s_rank_L_stocks.txt").exists():
            return current
        if current.parent == current:
            break
        current = current.parent
    return start


if getattr(sys, "frozen", False):
    BASE_DIR = _resolve_data_dir(BASE_DIR)

# 价格提醒的纯计算模块（盘前高低 / 穿越判定 / 提醒价配置读写）。
# 单独成文件是为了能脱离 Tk 与富途单独跑测试。
# 打包成 exe 后同目录没有 .py 文件，所以把源码目录一起塞进 sys.path。
_MODULE_DIR = BASE_DIR
if str(_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(_MODULE_DIR))
try:
    from s_rank_alerts import (
        compute_session_metrics,
        detect_cross,
        detect_stand,
        evaluate_alert_bars,
        filter_regular_bars,
        format_alert_config,
        parse_alert_config,
        parse_alert_config_pair,
        parse_alert_config_with_day,
        stand_state,
    )
except ImportError:  # pragma: no cover - 打包环境缺模块时的兜底
    compute_session_metrics = None
    detect_stand = None
    evaluate_alert_bars = None
    detect_cross = None
    filter_regular_bars = None
    stand_state = None
    format_alert_config = None
    parse_alert_config = None
    parse_alert_config_pair = None
    parse_alert_config_with_day = None

# 每日邮件催化剂（纯逻辑模块）：软失败兜底，模块缺失时催化剂列显示「—」，
# 不影响盯盘主流程。
try:
    from s_rank_catalyst import CATALYSTS_FILE as _CATALYSTS_FILE_FALLBACK
    from s_rank_catalyst import load_catalysts, session_day as catalyst_session_day
except ImportError:  # pragma: no cover
    load_catalysts = None
    catalyst_session_day = None


FUTU_HOST = "127.0.0.1"
FUTU_PORT = 11111
# 名单组：只有 L 组（今天主要做多的目标，2026-10-26 起 S 组下线）。
# 名字必须与牛牛里手动建的组一致；本地存名单/分组/精选三份文件。
FUTU_LONG_GROUP_NAME = "L"
FUTU_GROUP_BATCH_SIZE = 30
FUTU_ORDER_PUSH_DELAY_MS = 2_500
FUTU_SNAPSHOT_BATCH_SIZE = 200
FUTU_FILTER_PAGE_SIZE = 200

# 条件选股：股价≥$30、市值≥100亿、盘前成交额≥2000万，相对成交量非红（换手率界面<1），交易所 NYSE/Nasdaq
SCREEN_MIN_PRICE = 30.0
SCREEN_MIN_MARKET_VAL = 10_000_000_000
SCREEN_MIN_PRE_TURNOVER = 20_000_000
# 服务端板块筛选（避免先拉全市场再本地剔交易所）
SCREEN_PLATE_CODES = ("US.NYSE", "US.NASDAQ")

# L 组「达标筛查」口径（2026-11-26 用户要求）：市值 ≥ $20B 且 近 20 交易日
# 日均成交量 ≥ 500 万股 → 达标；不达标的名字格高亮 + 一键从牛牛 L 组移除。
# 市值取快照 total_market_val（总市值，与条件选股 MARKET_VAL 同口径）；
# 20 日均量走 request_history_kline 日 K（零订阅额度，限频 60 次/30s）。
LQUAL_MIN_MARKET_VAL = 20_000_000_000   # $20B
LQUAL_MIN_AVG_VOLUME = 5_000_000        # 500 万股
LQUAL_AVG_DAYS = 20                      # 近 N 个交易日
LQUAL_KLINE_MAX = 100                    # 必须 > 90 天回看窗口内的交易日数（约 62 根）：
                                         # futu 从 start 往后返回，max_count=30 只拿到 90 天前的前 30 根（旧窗口）
                                         # → 给 100 覆盖全窗口，再由 average_daily_volume 取 tail(20) 才是真正近 20 日
LQUAL_CACHE_FILE_NAME = "s_rank_L_qual_cache.txt"

US_EAST = pytz.timezone("US/Eastern")
PRE_START = datetime.strptime("04:00:00", "%H:%M:%S").time()
# 09:26 起盘前换手率冻结（locked_volume 定档），也是盘前 / 正常盘的分界线
PRE_LOCK_TIME = datetime.strptime("09:26:00", "%H:%M:%S").time()
FIRST_5M_END = datetime.strptime("04:05:00", "%H:%M:%S").time()
REGULAR_OPEN = datetime.strptime("09:30:00", "%H:%M:%S").time()
CLOSE_TIME = datetime.strptime("16:00:00", "%H:%M:%S").time()

BENCHMARK_CODE = "US.QQQ"
PRICE_AUTYPE = AuType.NONE
KLINE_CONFIRM_DELAY_SECONDS = 3
KLINE_RETRY_SECONDS = 5
# 快照刷新间隔：显示价（现价 / 昨收 / 盘前量）**全部**来自快照，间隔越短界面越新。
# 2026-10-15 由 5 分钟缩到 30 秒（修 Bug：换手率与现价都是 5 分钟粒度，明显滞后）。
PM_REFRESH_MS = 30_000
# 昨收口径校验容差：盘前反推值 vs 盘中 prev_close_price 偏离超过它 → 判为 T-2，沿用旧值
PREV_CLOSE_SANITY_TOLERANCE = 0.015
# 5M K 首根 last_close 对账开关（2026-11-18 关闭）。
# 🚨 2026-11-18 实测定案：**当日首根 5M K（ETH 04:00）的 last_close 是盘前价，不是昨收**。
# 拿它给昨收做二次校验会把正确的快照昨收改错：实测 NVDA 155.46→162.95（偏离4.82%）、
# NBIS 106.04→117.99（11.28%）、MU 712.42→745.80（4.69%）、CRWV 49.89→54.39（9.02%）、
# AVGO 341.60→351.50（2.90%），7 只里 5 只被误纠错 → 涨幅/相对强度整列失真。
# 2026-11-16 那次「首根 last_close=昨收」的结论在 extended_time(Session.ETH) 下不成立。
# 昨收正确来源 = 快照链路（snapshot_strength_levels 盘前反推 + _resolve_previous_close T-2 保护），
# 今天实测快照 prev_close 与 pre_price/(1+pre_change_rate) 反推值完全自洽。
# 保留开关供回退，默认关闭。
KLINE_PREV_CLOSE_CROSSCHECK = False
# 排序价与显示价偏离超过它（多半 5M 卡住/失真）→ 排序回退用实时价。
# 不能设太小：显示价与排序价天然相差最多 5 分钟涨幅，活跃股 1~3%、极端小盘 5% 都正常；
# 阈值过小会让「排序不抖」直接失效（回退成实时价 = 每 30 秒抖一次）。
SORT_PRICE_FALLBACK_GAP = 0.08
# 5 分钟 K 线检查节拍（只驱动排序价/显示价刷新，不再有自动剔红轮询）
KLINE_CHECK_MS = 3_000
# ---- 价格提醒（两条独立的判定线，2026-10-27 按用户口径重构）----
# 用户指定「方案 B」：独立订阅 K_1M + 短周期轮询（不复用 30 秒快照，精度更高）。
# 基准拉取（1M×1000 + 日K，47 只实测 4.2s）只用来算「盘前高低 / 昨高昨低昨收」，
# 轻量轮询（1M×4，47 只实测 0.13s）每 ALERT_POLL_MS 秒一次。
ALERT_PRICES_FILE = BASE_DIR / "s_rank_alert_prices.txt"
ALERT_POLL_MS = 10_000
ALERT_BASE_REFRESH_MS = 300_000
# 轮询每次取几根 1 分钟 K。
# 必须 ≥ 8：上破熄灭要用「5 分钟 K 收盘」，得先凑出一个**完整**的 5 分钟周期
# （5 根）+ 当前周期里已收盘的几根，4 根不够分组就永远判不出熄灭。
ALERT_POLL_BARS = 8
# 下破闪灯持续时长（毫秒）：闪完回到常态。
# 2026-10-27 用户要求「下破线至少闪一分钟」—— 下破是风险信号，6 秒太容易错过（去倒杯水就没了）。
# 60 秒 = ALERT_FLASH_INTERVAL_MS 的一个完整周期跑 150 次，扫一眼必然看得到。
# 注意：同一段行情里下一根 K 再次触及时会**续期**（从那一刻重新数 60 秒），
# 所以持续破位会一直闪，不会闪完 60 秒就沉默。
ALERT_FLASH_MS = 60_000
ALERT_FLASH_INTERVAL_MS = 400
# 触及闪灯 = 价格格 两色交替（600ms 一跳）。
#   down（盘前低 / 昨低）= **橙** ↔ 浅橙：破位是风险信号，橙色最不抢眼但最不易误读。
#   up  （触及盘前高）  = **绿** ↔ 浅绿（用户 2026-11-04 指定「触及盘前高应是绿色闪」）：
#        向上突破是机会信号，绿色语义与「名字常亮」一致；两件事同色但落点/形态不同
#        （名字=常亮实底，价格格=闪烁），不会混。
# 绿闪取**草绿 #45C463**（偏黄的中绿），刻意不取换手率绿档那种青绿 #2EE59A，
# 同框时不会把「刚触及盘前高」看成「换手率绿档」；深色文字在两种绿上都读得清。
ALERT_FLASH_BG = "#FF9A3C"
ALERT_FLASH_BG_ALT = "#FFC48A"
ALERT_FLASH_UP_BG = "#45C463"
ALERT_FLASH_UP_BG_ALT = "#B9F0C6"
# 上破常亮 = **股票名**格 深墨绿底 + 白字（2026-11-04 用户要求从价格格挪到名字上）。
# 名字是最先扫到的一格：扫一眼「哪些名字是绿的」= 现在哪些票还在盘前高之上。
# 明度刻意压得比换手率绿档（#2EE59A 亮青绿）暗一档，两者同框也不会混。
ALERT_STAND_BG = "#0E7A4A"
ALERT_STAND_FG = "#FFFFFF"
# 名字格右上角的「板块票数」角标（扁平化后唯一的板块线索，完整板块名走悬停）。
# 用子 Label + place 叠在名字格右上角：place 不参与几何协商，不会撑宽名字列，
# 也不会跟着名字长短跑位。颜色要跟着名字格底色变（白/选中蓝/常亮墨绿三种底），
# 所以 `_config_cell` 里会连带刷角标的 bg/fg。
BADGE_FONT = ("微软雅黑", 9, "bold")
BADGE_FG = "#5F6B78"          # 浅底（白 / 选中蓝）上的深灰：7 号 + 浅灰看久了眼累
BADGE_FG_ON_DARK = "#B7E4CB"  # 深墨绿常亮底上的浅绿

# ---------------- 统一字体体系（2026-11-19 用户「整体字体更美观」）----------------
# 之前字号 8/9/10/11 散落 20 多处、微软雅黑与 Consolas 混用无章法，视觉割裂。
# 现在收敛成一套：中文文本统一微软雅黑，数字/代码/百分比统一 Consolas 等宽（对齐整齐）；
# 三级字号 —— 强调 11 / 正文 10 / 辅助 9，取消突兀的 8 号。
_FONT_CN = "微软雅黑"
_FONT_NUM = "Consolas"
FONT_EMPH = (_FONT_CN, 11, "bold")        # 强调：页签、涨跌比数值
FONT_HEAD = (_FONT_CN, 10, "bold")        # 表头
FONT_BODY = (_FONT_CN, 10)                # 正文中文字（名字格、状态）
FONT_BODY_BOLD = (_FONT_CN, 10, "bold")   # 正文中文加粗
FONT_AUX = (_FONT_CN, 9)                  # 辅助说明文字（状态栏、空表提示、计数）
FONT_AUX_BOLD = (_FONT_CN, 9, "bold")     # 辅助加粗（按钮、角标、段标题、action）
FONT_NUM = (_FONT_NUM, 10)                # 正文数字（单元格默认）
FONT_NUM_BOLD = (_FONT_NUM, 10, "bold")   # 正文数字加粗（价格格、板块 vs）
FONT_NUM_AUX = (_FONT_NUM, 9)             # 辅助数字（5M/QQQ 状态栏）
FONT_NUM_EMPH = (_FONT_NUM, 11, "bold")   # 强调数字（涨跌比数值）
BADGE_FONT = FONT_AUX_BOLD                # 角标并入统一体系（保留原名兼容引用）
# 三条线**固定语义**，不再按「手动价 vs 盘前高点」去猜来源：
#   up   —— 盘前高（上破线，默认 = 当日盘前高点，可手动覆盖）。**两套提示同时在线**：
#           ① 状态（常亮）：「股票名」格 深墨绿底白字 = 此刻价格仍在这条线上方
#              点亮 = 1 分钟 K **收盘价**站上（影线刺穿不算，防插针假突破）
#              熄灭 = 5 分钟 K 收盘跌回（亮得快、灭得慢，防止贴线来回磨时灯反复跳）
#           ② 事件（闪灯）：「盘前高」格 **绿↔浅绿** 闪 60 秒 = 这一根 K **触及**了这条线
#              与盘前低的触及机制完全一样（影线碰到就算），去重键 (code, "pm_high")
#   down —— 下破线，**两条**：当日盘前低点（可手动覆盖）+ 昨日正常盘低点（只读）。
#           判「触及」：最低价碰到就报，要快。提示 = **闪灯** 60 秒（落「盘前低」格）
# 落点为何这样分：名字格放「状态」、价格格放「事件」—— 同一格挤两件事会互相擦掉
# （2026-10-27 踩过）。上破两套提示落在不同格，所以能同时显示：名字绿 + 高格闪。
# 判定只在 09:26~16:00 做：盘前高低点在盘前跟着价格自己跳（价格一创新高 pm_high 就跟着抬），
# 拿盘前 K 判必然自触发误报 —— 这是数学决定的，不是可以调的偏好。
ALERT_MODE_UP = "up"
ALERT_MODE_DOWN = "down"
# 下破的两条线各给一个 tag，用于**分别**去重：
# 去重键是 (code, tag) 而不是 code —— 否则一根 1 分钟 K 里同时跌破盘前低和昨低时，
# 第二条会被「这根 K 已经报过」挡掉，等于漏报一次真正的破位。
ALERT_LINE_PM_LOW = "pm_low"
ALERT_LINE_Y_LOW = "y_low"
# 上破「触及」单独一个 tag：它和常亮是两个独立机制（触及=事件闪灯，站上=状态常亮），
# 去重记录不能和别的线共用键。
ALERT_LINE_PM_HIGH = "pm_high"
# 后台任务看门狗：单个 futu-job 超过这个秒数没回来 → 判 OpenD 卡死，
# 强制复位 busy 类标志（否则按钮全灰、busy() 永远 True，程序等于废掉）。
# 不能设太小：条件选股要拉全市场 + 写回 ADD 有重试 sleep，正常也要几十秒。
BG_JOB_TIMEOUT_SECONDS = 300
WATCHDOG_CHECK_MS = 30_000

# 市场广度 = 全美股「上涨家数 ÷ 下跌家数」的比值（>1 涨多、<1 跌多）。
# 富途 get_rise_fall_distribution 一次返回整个市场，不占订阅额度，也不占历史 K 线额度。
# 每 5 分钟刷新一次（与完整 5M K 边界对齐；首根可对齐的完整 5M 为 08:00-08:05，
# 故 08:05 起才有第一份数据）。
MARKET_BREADTH_START = datetime.strptime("08:00:00", "%H:%M:%S").time()
MARKET_BREADTH_FIRST_BOUNDARY = datetime.strptime("08:05:00", "%H:%M:%S").time()
KLINE_BATCH_PER_TICK = 8
# 【已退役 / 仅保留兼容】旧版分批渲染每批插一次 after(1)，Tk 会在两批之间
# 刷新一次画面，用户看到的「半张表 / 闪一下」就是那个间隙。2026-11-04 改成
# 行级差异复用 + 同步一次画完后，渲染不再分帧，这个值不再被读取。
RENDER_ROW_BATCH = 40
# 龙头名字格「同一组连点」的抑制窗口（秒）。展开会重建整表，双击的第二次按下
# 因此落在**新控件**上，Tk 不会再把它判成 <Double-Button-1> 而是又发一次
# <Button-1>，结果变成「展开又收起」。只在这个窗口内吞掉重复的第二次 toggle，
# 角标 / 右键菜单走 toggle_sector 直连，不受影响。
LEADER_CLICK_GUARD_SECONDS = 0.30
# 窗口宽度下限：保持合并前的原始宽度 390（用户 2026-11-03 明确要求「保持原来的长宽」）。
# 6 列在 390 逻辑宽下放得下 —— 早先改成 620/820 是 125% DPI 下截图截窄造成的误判，
# 真因是列 minimums 定得太大，不是窗口不够宽（见 _configure_columns）。
# 2026-11-04 用户选「放宽到 440」：390 下 6 列自然宽已吃掉 360px，
# 名字列只剩 64px，角标想再大一档就顶到代码上。宽度是字号的硬天花板。
MIN_WINDOW_WIDTH = 440
# 后台任务失败重试（写回 ADD 会「先整组移出、再逐批加回」，加回失败就等于名单残缺，
# 所以必须重试；仍失败要把结果如实报给 UI，不能只在控制台 print）。
ADD_RETRY_TIMES = 2          # 单个批次最多重试次数（合计 3 次机会）
ADD_RETRY_DELAY_SECONDS = 0.8
# 后台失败上报页头/状态栏后，同一条错误的最小提示间隔（避免每秒刷屏）
BG_ERROR_NOTICE_SECONDS = 120
# 关窗时等待后台线程收尾的最长秒数：写回中途被硬杀会把牛牛组留在「已移出、未加回」空态
CLOSE_WAIT_SECONDS = 8.0
# 市场广度请求失败后的重试间隔（成功才把边界记为已刷新）
BREADTH_RETRY_SECONDS = 30
# rebuild_group_order 的返回哨兵：牛牛组为空、本地有票（多半上次写回被中断）
EMPTY_GROUP_SENTINEL = "__empty_group__"

SCREEN_STOCKS_FILE = BASE_DIR / "s_rank_screen.txt"
GROUP_TITLES_FILE = BASE_DIR / "s_rank_group_titles.txt"
STOCK_CONCEPTS_FILE = BASE_DIR / "s_rank_stock_concepts.txt"
# 每日邮件催化剂缓存（2026-11-19）：WorkBuddy 定时任务写，软件只读。
# 只在选股页显示；带 session_day，换日自动作废，读失败当空显示、不参与任何写回。
CATALYSTS_FILE = BASE_DIR / "s_rank_catalysts.json"
WINDOW_GEOMETRY_FILE = BASE_DIR / "s_rank_geometry.txt"
# 后台任务失败（OpenD 掉线、写回中断…）不再只 print —— 追加到这里，便于事后复盘
ERROR_LOG_FILE = BASE_DIR / "s_rank_errors.log"
# 当日剔除名单（2026-11-04）：带 session_day 头，美东 04:00 换日整份作废
DAY_EXCLUDED_FILE = BASE_DIR / "s_rank_day_excluded.txt"

# ---- 名单组：只有 L 组（今天主要做多的目标）----
# 牛牛里要有一个名叫「L」的自定义组；本地存名单/分组/精选三份。
# 2026-10-26 起按用户要求只保留 L 组，S 组（s_rank_S_*.txt）已下线。
# 原 S 组用的 s_rank_stocks.txt / s_rank_groups.txt / s_rank_featured_pins.txt
# 已于 2026-10-21 归档为 .bak（程序不读不写），需要时手动改回扩展名即可参考。
L_STOCKS_FILE = BASE_DIR / "s_rank_L_stocks.txt"
L_GROUPS_FILE = BASE_DIR / "s_rank_L_groups.txt"
L_FEATURED_PINS_FILE = BASE_DIR / "s_rank_L_featured_pins.txt"
# 2026-11-25：新增 ETF 页（只读镜像富途牛牛「ETF」自定义组）。
# **不写回牛牛**；本地只存一份名单镜像。
# 2026-11-25 晚按用户口径改成 5 列：股票（代码+中文含义）/ 涨跌幅 / 盘前换手率 /
# 相对强度 / 催化剂 —— 去掉盘前高低两列（ETF 用不上价格提醒），涨跌幅是主角。
ETF_STOCKS_FILE = BASE_DIR / "s_rank_ETF_stocks.txt"
ETF_GROUPS_FILE = BASE_DIR / "s_rank_ETF_groups.txt"
ETF_FEATURED_PINS_FILE = BASE_DIR / "s_rank_ETF_featured_pins.txt"
# ETF 中文含义：内置表兜底 + 同名 txt 可覆盖（每行 `US.SPY=标普500ETF`，# 开头注释）。
# 只读文件，程序绝不写回；换标签直接改这个文件即可，不必改代码。
ETF_LABELS_FILE = BASE_DIR / "s_rank_ETF_labels.txt"
ETF_LABELS = {
    "US.IGV": "软件ETF",
    "US.ARKK": "创新ETF",
    "US.XBI": "生物科技ETF",
    "US.SMH": "半导体ETF",
    "US.XLU": "公用事业ETF",
    "US.XLRE": "房地产ETF",
    "US.XLB": "原材料ETF",
    "US.XLP": "必需消费ETF",
    "US.XLI": "工业ETF",
    "US.XLE": "能源ETF",
    "US.XLV": "医疗ETF",
    "US.XLF": "金融ETF",
    "US.XLY": "可选消费ETF",
    "US.XLC": "通信ETF",
    "US.XLK": "科技ETF",
    "US.VIXY": "VIX期货ETF",
    "US.IWM": "罗素2000ETF",
    "US.QQQ": "纳指100ETF",
    "US.SPY": "标普500ETF",
}


def load_etf_labels(path=ETF_LABELS_FILE):
    """内置 ETF 中文含义 + 可选本地覆盖（只读；读失败一律回退内置表）。"""
    labels = dict(ETF_LABELS)
    lines = read_text_lines(path)
    if lines is None:
        return labels
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        for sep in ("=", "："):
            if sep in text:
                code, label = text.split(sep, 1)
                code, label = code.strip(), label.strip()
                if code and label:
                    labels[code] = label
                break
    return labels
# 「隐藏」名单（2026-11-05）：按 Del 把精选票**彻底藏掉**（不再显示、
# 不再拉行情、不再占富途订阅额度、不写回牛牛）。
# 🚨 **当天有效**：用户口径「隐藏只要保持一天」—— 盘前 L 组每天重建，
# 昨天的隐藏不该污染今天。文件头带 session_day，跨美东 04:00 自动作废。
# 这与「当日剔除」（会 MOVE_OUT 牛牛）不同：本名单**不碰牛牛**。
L_FEATURED_EXCLUDED_FILE = BASE_DIR / "s_rank_L_featured_excluded.txt"
# 隐藏名单文件的日期头（与当日剔除同一套机制，但各用各的文件）
L_FEATURED_EXCLUDED_HEADER = "# session_day="

VIEW_L = "l"
VIEW_SCREEN = "screen"
# 2026-11-25 按用户要求新增第三页「ETF」= 富途牛牛 ETF 自定义组的**只读镜像**。
# 三页共用同一张表，按 `view_mode` 切换 `build_row_items()` 的数据源；
# `POOL_VIEWS` 仍只含选股 / L 两页 → ETF 页不参与选中/右键/隐藏/剔除等写操作。
# 写回牛牛（push_current_sort / schedule_push_sort）仍**只认 VIEW_L**。
VIEW_ETF = "etf"
VIEW_MODES = (VIEW_L, VIEW_SCREEN, VIEW_ETF)
POOL_VIEWS = (VIEW_L, VIEW_SCREEN)
# 组键 ↔ 牛牛组名 ↔ 视图 的对应（组键直接用牛牛组名，省一层映射）
GROUP_L = "L"
GROUP_ETF = "ETF"
# GROUP_KEYS 是「可编辑组」（概念/精选/红档规则只跑这些），仍只有 L。
# ETF 只进 TRACKED_GROUP_KEYS：参与快照/5M 订阅与显示，不参与任何写回规则。
GROUP_KEYS = (GROUP_L,)
TRACKED_GROUP_KEYS = (GROUP_L, GROUP_ETF)
VIEW_FOR_GROUP = {GROUP_L: VIEW_L, GROUP_ETF: VIEW_ETF}
GROUP_FOR_VIEW = {VIEW_L: GROUP_L, VIEW_ETF: GROUP_ETF}
# 页签上显示的组名 → 状态栏里的一句话定位（L 是做多目标）
GROUP_STATUS_HINT = {
    GROUP_L: "今天主要做多",
    GROUP_ETF: "牛牛 ETF 组镜像（只读）",
}

# ---- 相对成交量红档的判定口径 ----
# 注意：**没有任何定时器会自动删票**（自动剔红随 S 组一起下线，2026-10-21 代码已清理）。
# 这两个阈值现在只服务于选股器剔红档与表格染色：
RED_BAND_MAX = 0.01       # 换手率 < 0.01%（界面显示数字 < 1）即红档
GREEN_BAND_MIN = 0.03     # 换手率 ≥ 0.03%（界面显示数字 ≥ 3）即绿档；两者之间为黄档

# 说明：绿档只是「颜色档位」，不驱动任何自动行为。
# 选股页的「自动补绿档进 L」功能已于 2026-10-27 按用户要求整体下线：
# 绿档票只会被手动「加入L」/ 行内「L」放进 L 组，程序不再自行加票。

# 概念表未命中 / 手动移出的兜底栏（非 ★主题锁定，补进概念表后仍可被分走）
UNCLASSIFIED_TITLE = "未分类"
# 「精选」栏（固定置顶）内容，依次为：
#   1) 各板块涨幅最高的一只（**未分类也算一个板块**），须 ≥ +FEATURED_MIN_RS，栏内降序；
#   2) 手动加入的票（右键「加入精选」，存 L_FEATURED_PINS_FILE）
#   3) QQQ 固定收在末尾
# 精选票在原板块仍会照常显示（表格重复显示，写回时取首次出现位置）。
FEATURED_TITLE = "精选"
FEATURED_GROUP_ID = "__FEATURED__"
# 「未分类」那一桶的段 ID（不是真实分组：`is_group_id()` 为 False，
# 所以标题条不可双击改名、没有右键菜单）。`sector_buckets()` 固定把它放最后。
UNCLASSIFIED_GROUP_ID = "__UNCLASSIFIED__"
# 表尾「其余 N 只」兜底段的段 ID（同样不是真分组，点标题条展开/收起）。
REST_GROUP_ID = "__REST__"
# 入选「精选」的相对强度门槛（%，对称）：相对强度 = 涨幅 − QQQ 涨幅。
# L 组须 ≥ +该值。手动「加入精选」的票与 QQQ 不受此限。
FEATURED_MIN_RS = 1.0

# 「强制进精选」的票（2026-11-04 用户口径）：SPCX + 美股七姐妹。
# 它们**不受「各板块最强」限制** —— 只要相对强度 ≥ FEATURED_MIN_RS 就进标准票，
# 也就不必等自己当上板块最强才被发现。同时**不占板块名额**：所属板块仍会照常
# 选出自己的最强票（重复时按代码去重），所以加了这条不会让别的板块少一只。
FORCE_FEATURED_CODES = (
    "US.SPCX",
    "US.AAPL", "US.MSFT", "US.GOOGL", "US.AMZN", "US.NVDA", "US.META", "US.TSLA",
)

# ---------- 精选 ⇄ L 组 同步（2026-11-03 口径；2026-11-18 去掉启动自动拉取） ----------
# ① 牛牛 L 组是**名单权威**：只有手动点 L 组页「富途→软件」时才把牛牛成员覆盖到本地。
#    启动不再自动拉（AUTO_PULL_ON_STARTUP=False）—— 名单变动全由用户手动触发。
# ② 拉取完成后自动跑一轮规则（都写回牛牛，否则下次拉取会把改动加/删回来）：
#    · 剔红：红档换手率（界面数字 < 1）→ 本地 L 与牛牛一起移出；
#    · 补精选：符合精选口径（各板块涨幅最强 且 相对强度 ≥ FEATURED_MIN_RS）
#      → 自动 ADD 进 L 组；本身是红档的精选票不进（否则下一轮又被剔，来回震荡）。
#    · L 组**只加不减**：不在精选里的票照旧保留，只有红档会被剔。
# ③ 红档「剔出 L 组」（写牛牛）与「不显示」（只影响界面）**同一时刻生效**（2026-11-04 用户口径）：
#    两件事必须同时发生，否则 09:00~09:29 会出现「票已从 L 移除、表格里还看得见」的中间态，
#    用户无法判断它到底在不在 L 里。
#    开盘前为什么不剔：04:00 刚开盘 pre_volume≈0，任何票都像红档（2026-10-06 整组被删）。
RED_STRIP_START_TIME = datetime.strptime("09:30:00", "%H:%M:%S").time()
# ④ 「红档不显示」的生效时间（用户 2026-11-03：「开盘后」）：开盘前一律全显示，
#    否则 04:00~09:29 盘前量还小，红档一片，整张表会被隐藏成空表。
RED_HIDE_START_TIME = datetime.strptime("09:30:00", "%H:%M:%S").time()
# 2026-11-18 用户口径：去掉启动时自动拉牛牛名单（「L 组还有在自动选股」）。
# L 组启动只读本地 s_rank_L_stocks.txt；要不要同步牛牛由用户手动点 L 组页
# 「富途→软件」决定。开关保留仅为可回退，默认关闭。
AUTO_PULL_ON_STARTUP = False
AUTO_PULL_DELAY_MS = 6_000
GROUP_TITLE_MAX_LEN = 20
# 自建主题 ID：THEME.1 / THEME.2 …（叙事锁定，最高优先级）
CUSTOM_THEME_PREFIX = "THEME."
MAX_CUSTOM_THEMES = 8
# 自定义个股概念：来自 s_rank_stock_concepts.txt，ID 形如 USER.存储
USER_CONCEPT_PREFIX = "USER."


# ---------- 文件读写：原子写 + 编码容错 ----------
# 旧写法 path.write_text() 直接覆盖：写一半崩溃/断电 → 名单被截断；
# 概念表被截断会连带把全部分类清空（见 apply_stock_concepts_from_file）。
# 旧写法 path.read_text(encoding="utf-8") 只捕 OSError：文件被编辑器存成 GBK/带 BOM
# 会抛 UnicodeDecodeError（并非 OSError）→ 程序启动即崩。
TEXT_ENCODINGS = ("utf-8-sig", "gb18030")


def read_text_lines(path):
    """读文本 → 行列表。

    - 文件不存在 → []
    - 读到了（含编码回退）→ 行列表
    - 权限/IO 等硬失败 → None（调用方据此区分「空文件」与「读不到」）

    编码顺序：UTF-16 BOM → UTF-8（含 BOM）→ GB18030。
    UTF-16 必须**先看 BOM 再解码**：用 utf-8/gb18030 硬解 UTF-16 文件，
    ASCII 部分会变成一串带 \x00 的乱码还不报错（2026-10-25 审查 中危⑥）。
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as error:
        print(f"读取 {path.name} 失败：{error}")
        return None
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16").splitlines()
        except UnicodeDecodeError as error:
            print(f"读取 {path.name} 失败（UTF-16）：{error}")
            return None
    for encoding in TEXT_ENCODINGS:
        try:
            return raw.decode(encoding).splitlines()
        except UnicodeDecodeError:
            continue
        except OSError as error:
            print(f"读取 {path.name} 失败：{error}")
            return None
    # 两种编码都解不开：按替换字符强读，尽量不让程序启动即崩
    return raw.decode("utf-8", errors="replace").splitlines()


def atomic_write_text(path, content):
    """先写同目录临时文件再 os.replace：中途崩溃也不会留下半截文件。

    额外 flush + fsync：os.replace 只保证目录项原子，不保证数据落盘。
    断电/蓝屏时可能文件名已换过去、内容还在页面缓存里 → 空文件（2026-10-25 审查 中危⑫）。
    """
    tmp_path = path.with_name(f".{path.name}.tmp")
    handle = None
    try:
        with tmp_path.open("w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        return True
    except OSError as error:
        print(f"写入 {path.name} 失败：{error}")
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def normalize_stock_code(value):
    """规范化股票代码；None / NaN / 空 / 非标量一律返回 None。

    旧写法直接 `str(value)`：None → "NONE" → "US.NONE"、NaN → "US.NAN"，
    这些幽灵代码会混进名单被送去订阅，日志刷「未知股票」（2026-10-25 审查 轻微③）。
    """
    if value is None or isinstance(value, (list, tuple, set, dict)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    code = str(value).strip().upper()
    if not code:
        return None
    if not code.startswith("US."):
        code = f"US.{code}"
    if not re.fullmatch(r"US\.[A-Z0-9][A-Z0-9.\-]*", code):
        return None
    return code


def load_stock_file(path):
    """读名单文件 → 代码列表。

    - 文件不存在 / 空文件 → []
    - 读不到（权限/IO）→ **None**：调用方必须当成「读取失败」保留原状，
      绝不能当空表继续跑 —— 下一步任何落盘都会把真实名单覆盖成空
      （2026-10-25 审查 中危⑤，与 load_stock_concepts 同一教训）。
    """
    lines = read_text_lines(path)
    if lines is None:
        return None
    if not lines:
        return []

    result = []
    seen = set()
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        code = normalize_stock_code(text)
        if code is None or code in seen:
            continue
        seen.add(code)
        result.append(code)
    return result


# ---- 当日剔除名单（2026-11-04 用户口径：删掉的票「当天」不再出现）----
# 与手动提醒价同一套做法：文件头记生效的 session_day，跨美东 04:00 整份作废。
# 只作用在**显示层**，不动 pool_codes() / L 名单 / 选股池 —— 换日清空即可自动恢复，
# 也不会因写回把名单里的票弄丢（见「写回只调顺序，绝不删成员」）。
DAY_EXCLUDED_HEADER = "# session_day="


def parse_day_excluded(lines, session_day):
    """解析当日剔除名单 → (codes, 生效日 | None)。

    - `lines is None`（读失败）→ (None, None)：调用方必须拒绝写回；
    - 没有日期头 / 日期不是今天 → ([], None)：整份作废，不把昨天的剔除带到今天。
    """
    if lines is None:
        return None, None
    day = None
    codes = []
    for raw in lines:
        text = raw.strip() if isinstance(raw, str) else ""
        if not text:
            continue
        if text.startswith("#"):
            if text.startswith(DAY_EXCLUDED_HEADER):
                day = text[len(DAY_EXCLUDED_HEADER):].strip() or None
            continue
        code = normalize_stock_code(text)
        if code and code not in codes:
            codes.append(code)
    if day is None or str(session_day) != day:
        return [], None
    return codes, day


def probe_opend_port(host="127.0.0.1", port=11111, timeout=0.8):
    """探一下富途 OpenD 的 API 端口在不在监听 → True/False。

    为什么需要它（2026-11-10）：
    富途 SDK 连不上时会**无限重试**，程序直接卡死、也不给任何提示 ——
    第一次用的人（没装/没开 OpenD）只会以为软件坏了。
    这里用 socket 快速探一下（默认 0.8 秒），不通就让界面明确说「OpenD 没开」。

    探不通**不代表**一定不可用（OpenD 可能正在启动），所以只是提示，不是拦截。
    """
    import socket

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return False
    try:
        sock.settimeout(timeout)
        sock.connect((host, int(port)))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def format_day_excluded(codes, session_day):
    """生成当日剔除文件内容（首行永远是今天的 session_day）。"""
    lines = [f"{DAY_EXCLUDED_HEADER}{session_day}"]
    seen = set()
    for code in codes or ():
        normalized = normalize_stock_code(code)
        if normalized and normalized not in seen:
            seen.add(normalized)
            lines.append(normalized)
    return "\n".join(lines) + "\n"


def save_stock_file(path, stocks):
    content = "\n".join(stocks)
    if content:
        content += "\n"
    atomic_write_text(path, content)


def load_alert_prices(path):
    """读用户手动设过的提醒价 → {code: price}。

    读不到 / 解析不了 → 空字典（不猜、不报错打扰用户）。
    """
    if parse_alert_config is None:
        return {}
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return {}
    return parse_alert_config(text)


def load_alert_prices_with_day(path):
    """读提醒价 + 生效日 → ({code: price}, session_day|None)。

    旧版文件没有 `# session_day=` 头 → day = None（日期未知，当作过期处理）。
    """
    if parse_alert_config_with_day is None:
        return {}, None
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return {}, None
    try:
        return parse_alert_config_with_day(text)
    except Exception:
        return {}, None


def load_alert_config(path):
    """读**两条线** + 生效日 → ({(code: 上破价)}, {code: 下破价}, session_day|None)。

    读不到 / 解析不了 → 三个空值（不猜、不报错打扰用户）。
    """
    if parse_alert_config_pair is None:
        return {}, {}, None
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return {}, {}, None
    try:
        return parse_alert_config_pair(text)
    except Exception:
        return {}, {}, None


def save_alert_prices(path, mapping, session_day=None, down_map=None):
    """把用户手动设过的两条线写盘（带上生效日）。"""
    if format_alert_config is None:
        return False
    try:
        atomic_write_text(
            path,
            format_alert_config(mapping, session_day=session_day, down_map=down_map),
        )
        return True
    except OSError as error:
        print(f"保存提醒价失败：{error}")
        return False


def sanitize_group_title(value):
    title = " ".join(str(value).replace("=", " ").split())
    if len(title) > GROUP_TITLE_MAX_LEN:
        title = title[:GROUP_TITLE_MAX_LEN].rstrip()
    return title



def normalize_group_id(value):
    """规范化分组 ID。
    - USER.*：前缀统一为 USER.，概念名保留原大小写（避免 Crypto→CRYPTO）
    - THEME.*：前缀统一为 THEME.，后缀大写
    """
    text = str(value or "").strip()
    if not text or "." not in text:
        return None
    prefix, suffix = text.split(".", 1)
    prefix_upper = prefix.upper() + "."
    if prefix_upper == USER_CONCEPT_PREFIX:
        name = sanitize_group_title(suffix)
        if not name:
            return None
        return f"{USER_CONCEPT_PREFIX}{name}"
    if prefix_upper == CUSTOM_THEME_PREFIX:
        # 也要过 sanitize：旧写法只 strip().upper()，"=" 等分隔符会漏进后缀，
        # 写进概念表那行就变成 `US.X=THEME.A=B`，下次 split 直接坏格式
        # （2026-10-25 审查 轻微④）。
        theme_suffix = sanitize_group_title(suffix).upper()
        if not theme_suffix:
            return None
        return f"{CUSTOM_THEME_PREFIX}{theme_suffix}"
    return None


def is_custom_group_id(value):
    text = str(value or "").strip().upper()
    return bool(text.startswith(CUSTOM_THEME_PREFIX))


def is_user_group_id(value):
    text = str(value or "").strip().upper()
    return bool(text.startswith(USER_CONCEPT_PREFIX))


def is_group_id(value):
    return normalize_group_id(value) is not None


def user_group_id_from_title(title):
    """概念显示名 → USER.* 分组 ID（同名进同一栏）。"""
    cleaned = sanitize_group_title(title)
    if not cleaned:
        return None
    return f"{USER_CONCEPT_PREFIX}{cleaned}"


def allocate_custom_theme_id(existing_ids):
    used = {str(item).strip().upper() for item in (existing_ids or [])}
    for index in range(1, MAX_CUSTOM_THEMES * 4 + 2):
        candidate = f"{CUSTOM_THEME_PREFIX}{index}"
        if candidate not in used:
            return candidate
    return None


def load_stock_concepts(path):
    """解析 s_rank_stock_concepts.txt → {code: 概念名}。

    读不到（被 Excel/同步盘独占、编码异常）或「有内容但一条都解析不出来」时返回 **None**，
    调用方必须保留内存里上一次的可用概念表 —— 否则会拿空表把全部 USER 分类 pop 掉并落盘。
    文件不存在 / 本来就是空表 → 返回 {}（这是合法的空表）。
    """
    result = {}
    lines = read_text_lines(path)
    if lines is None:
        return None

    meaningful = 0
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        meaningful += 1
        if "=" not in line:
            continue
        raw_code, raw_title = line.split("=", 1)
        code = normalize_stock_code(raw_code)
        title = sanitize_group_title(raw_title)
        if code is None or not title:
            continue
        result[code] = title
    if meaningful and not result:
        print(f"{path.name} 有 {meaningful} 行条目但一条都解析不出来，按读取失败处理")
        return None
    return result


def update_stock_concepts_in_file(path, updates):
    """更新 s_rank_stock_concepts.txt 中的股票概念，保持文件原有结构与注释。

    同一 code 在文件里出现多行时，**每一行都要更新/删除**：旧写法匹配到第一行
    就 pop 掉，剩余行留着旧概念，load_stock_concepts 后写获胜 → 分类漂移
    （2026-10-25 审查 中危⑦）。
    """
    lines = read_text_lines(path)
    if lines is None:
        # 读不到就绝不覆盖：原件可能是被锁住，写回会丢别人的编辑
        return False

    new_lines = []

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            new_lines.append(raw)
            continue
        raw_code, _ = line.split("=", 1)
        code = normalize_stock_code(raw_code)
        if code in updates:
            new_title = updates[code]
            if new_title:
                new_lines.append(f"{code}={new_title}")
            # 若 new_title 为 None / 空，则删除该行（所有匹配行都删）
        else:
            new_lines.append(raw)

    # 文件里原本没有的 code 追加到末尾
    present = set()
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        raw_code, _ = stripped.split("=", 1)
        code = normalize_stock_code(raw_code)
        if code is not None:
            present.add(code)
    added_entries = [
        f"{code}={title}"
        for code, title in updates.items()
        if title and code not in present
    ]
    if added_entries:
        if new_lines and new_lines[-1].strip():
            new_lines.append("")
        new_lines.extend(added_entries)

    content = "\n".join(new_lines)
    if content and not content.endswith("\n"):
        content += "\n"
    return atomic_write_text(path, content)


def load_group_titles(path):
    """分组显示名：USER.* / THEME.* -> 名称。"""
    titles = {}
    lines = read_text_lines(path)
    if not lines:
        return titles

    for line in lines:
        text_line = line.strip()
        if not text_line or text_line.startswith("#") or "=" not in text_line:
            continue
        raw_id, raw_title = text_line.split("=", 1)
        title = sanitize_group_title(raw_title)
        if not title:
            continue
        # USER 栏用显示名生成规范 ID，顺带把旧的 USER.CRYPTO 纠成 USER.Crypto
        if is_user_group_id(raw_id):
            group_id = user_group_id_from_title(title)
        else:
            group_id = normalize_group_id(raw_id)
        if group_id:
            titles[group_id] = title
    return titles


def save_group_titles(path, titles):
    lines = [
        f"{group_id}={title}"
        for group_id, title in sorted(titles.items())
        if is_group_id(group_id) and title
    ]
    content = "\n".join(lines)
    if content:
        content += "\n"
    atomic_write_text(path, content)


def futu_add_batches(ordered, mode, batch_size=FUTU_GROUP_BATCH_SIZE):
    """
    生成写回时的 ADD 批次。

    block：牛牛把整批按原序插到组顶，所以从最后一批往前加。
    item：牛牛把批内每只依次顶到最前，所以先把目标顺序反转再按批加。
    """

    if mode == "block":
        return list(reversed(list(chunk_list(ordered, batch_size))))
    return list(chunk_list(list(reversed(ordered)), batch_size))


def simulate_futu_add(ordered, request_mode, server_mode, batch_size=FUTU_GROUP_BATCH_SIZE):
    """按两种插入方式推演加回后的顺序，用来判断该换另一种写回。"""

    result = []
    for batch in futu_add_batches(ordered, request_mode, batch_size):
        if server_mode == "block":
            result = list(batch) + result
        else:
            for code in batch:
                result.insert(0, code)
    return result



def load_group_file(path):
    """本地分组：code -> 自定义概念 USER.* 或自建 THEME.*，不写回富途。

    读不到（权限/IO）→ None：调用方必须当「读取失败」处理，绝不能当空表落盘
    （会把真实分组覆盖成空，2026-10-25 审查 中危⑤，与 load_stock_file 同一教训）。
    """
    lines = read_text_lines(path)
    if lines is None:
        return None
    if not lines:
        return {}

    result = {}
    for line in lines:
        text_line = line.strip()
        if not text_line or text_line.startswith("#"):
            continue
        if "=" in text_line:
            raw_code, raw_group = text_line.split("=", 1)
        elif "\t" in text_line:
            raw_code, raw_group = text_line.split("\t", 1)
        else:
            parts = text_line.split()
            if len(parts) != 2:
                continue
            raw_code, raw_group = parts
        code = normalize_stock_code(raw_code)
        group = normalize_group_id(raw_group)
        if code is None or group is None:
            continue
        result[code] = group
    return result


def save_group_file(path, groups):
    lines = [
        f"{code}={group}"
        for code, group in sorted(groups.items(), key=lambda item: (item[1], item[0]))
        if is_group_id(group)
    ]
    content = "\n".join(lines)
    if content:
        content += "\n"
    atomic_write_text(path, content)


def short_code(code):
    return code.removeprefix("US.")


def eastern_now():
    return datetime.now(US_EAST)


def is_weekend(now=None):
    """周六 / 周日（美东口径）：不开市。

    周末拉行情只会拿到上周五的收盘数据，纯烧订阅额度、刷错误日志，
    还可能在跨 04:00 会话翻转时反复空转。三个定时器入口都靠它短路。
    （法定假日仍会跑，那部分没有内置假日表 —— 见 README「已知取舍」。）
    """
    if now is None:
        now = eastern_now()
    return now.weekday() >= 5


def naive_eastern(now=None):
    if now is None:
        now = eastern_now()
    return now.replace(tzinfo=None)


def get_session_day(now):
    if now.time() < PRE_START:
        return (now - timedelta(days=1)).date()
    return now.date()


def floor_to_5_minutes(value):
    return value.replace(
        minute=(value.minute // 5) * 5,
        second=0,
        microsecond=0,
    )


def chunk_list(items, size):
    items = list(items)
    for index in range(0, len(items), size):
        yield items[index:index + size]


def prepare_kline_data(data):
    if data is None or getattr(data, "empty", True):
        return pd.DataFrame()

    work = data.copy()
    work["_datetime"] = pd.to_datetime(work["time_key"], errors="coerce")
    for column in ("open", "close", "high", "low", "volume", "turnover", "last_close"):
        if column in work.columns:
            work[column] = pd.to_numeric(work[column], errors="coerce")
    work = work.dropna(subset=["_datetime"])
    work = work.sort_values("_datetime").reset_index(drop=True)
    return work


def format_share_volume(value):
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


def average_daily_volume(frame, days=LQUAL_AVG_DAYS):
    """从日 K DataFrame 算「近 N 个交易日平均成交量」（股）。

    只取有效 volume，取最后 `days` 根求均值。数据不足也按实际根数平均
    （例如刚上市只有 8 根 → 8 根均值），完全没数据时返回 None。
    """
    if frame is None or getattr(frame, "empty", True):
        return None
    if "volume" not in getattr(frame, "columns", ()):
        return None
    volumes = pd.to_numeric(frame["volume"], errors="coerce").dropna()
    volumes = volumes[volumes >= 0]
    if volumes.empty:
        return None
    tail = volumes.tail(days)
    if tail.empty:
        return None
    value = float(tail.mean())
    return value if pd.notna(value) else None


def l_qualification(market_val, avg_volume,
                    min_market_val=LQUAL_MIN_MARKET_VAL,
                    min_avg_volume=LQUAL_MIN_AVG_VOLUME):
    """判定单只票是否达标：市值 ≥ $20B 且 近20日均量 ≥ 500万股。

    返回 (qualified, reason)：
      - 缺任一数据 → (None, "no_data")，界面不高亮、剔除也不碰它（避免误删）
      - 都达标     → (True, "pass")
      - 任一不达标 → (False, "market" / "volume" / "both")
    """
    if market_val is None or avg_volume is None:
        return None, "no_data"
    try:
        market_val = float(market_val)
        avg_volume = float(avg_volume)
    except (TypeError, ValueError):
        return None, "no_data"
    if not pd.notna(market_val) or not pd.notna(avg_volume):
        return None, "no_data"
    market_ok = market_val >= min_market_val
    volume_ok = avg_volume >= min_avg_volume
    if market_ok and volume_ok:
        return True, "pass"
    if not market_ok and not volume_ok:
        return False, "both"
    return False, "market" if not market_ok else "volume"


def format_turnover_rate(rate):
    """真实百分比再 ×100。0.85% 显示为 85。"""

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
    if score >= 10:
        return f"{score:.0f}"
    return f"{score:.1f}"


def format_pm_turnover_display(rate, volume=None):
    rate_text = format_turnover_rate(rate)
    if rate_text == "-":
        return "-"
    if volume is None:
        return rate_text
    volume_text = format_share_volume(volume)
    if volume_text == "-":
        return rate_text
    return f"{rate_text}/{volume_text}"


def turnover_rate_colors(rate):
    """
    盘前换手率分档色，返回 (前景, 底色)。rate 为真实百分比。

    按界面数字（rate×100）分档：
    <1 红，1～<3 黄，≥3 绿。
    """

    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return None
    if not pd.notna(rate) or rate < 0:
        return None
    # 界面显示 = rate × 100
    if rate < RED_BAND_MAX:
        return "#5C0011", "#FF6B7A"
    if rate < GREEN_BAND_MIN:
        return "#5C4300", "#FFE033"
    return "#044D2C", "#2EE59A"


def turnover_band(rate):
    """盘前换手率档位：'red' / 'yellow' / 'green'；无有效数据返回 None。

    按界面数字（rate×100）分档：<1 红，1～<3 黄，≥3 绿。
    直接比阈值，不靠颜色 hex 反推（2026-10-25 审查 轻微①：改配色就会静默改判定）。
    """
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return None
    if not pd.notna(rate) or rate < 0:
        return None
    if rate < RED_BAND_MAX:
        return "red"
    if rate < GREEN_BAND_MIN:
        return "yellow"
    return "green"


def seed_pm_turnover_rate(info):
    if not info:
        return None
    try:
        volume = float(info.get("pre_volume"))
        shares = float(info.get("float_shares"))
    except (TypeError, ValueError):
        return None
    if not pd.notna(volume) or not pd.notna(shares) or shares <= 0 or volume < 0:
        return None
    return volume / shares * 100.0


def seed_pm_turnover_is_red(info):
    """与选股器/界面相对成交量红档一致：显示数字 < 1。缺数据不当红。"""
    return turnover_band(seed_pm_turnover_rate(info)) == "red"


def pm_red_verdict(info, display_rate=None):
    """单只票的「红档」判定，返回 (是否确定红档, 原因, 换手率%, 界面显示值)。

    只有「数据确凿的红档」才允许自动从牛牛删除，四条全过才算：
      1) 股本 > 0 且盘前量 > 0 —— 否则单位/字段没回来时会被算成 0，看着像红档
         （2026-10-06 整组被删就是这个坑：绝不能拿「数据没就绪」当红档）
      2) 盘前量 / 股本 落在红档（界面显示 < 1）
      3) 盘前成交额 / 流通市值 能算出来时，也必须落在红档（两个口径互证）
      4) 表格已算出显示值时必须也是红档（以你眼睛看到的为准）
    """
    info = info or {}
    rate = seed_pm_turnover_rate(info)
    if rate is None:
        return False, "无数据", None, display_rate

    volume = info.get("pre_volume")
    if volume is None or volume <= 0:
        return False, "盘前量为 0（数据未就绪）", rate, display_rate

    if not seed_pm_turnover_is_red(info):
        return False, "非红档", rate, display_rate

    turnover = info.get("pre_turnover")
    market_val = info.get("circular_market_val") or info.get("total_market_val")
    if turnover is not None and market_val:
        # 成交额 / 流通市值 换算成百分比，与换手率同刻度再比
        if turnover / market_val * 100.0 >= RED_BAND_MAX:
            return False, "成交额口径非红", rate, display_rate

    if display_rate is not None and display_rate >= RED_BAND_MAX:
        return False, "表格显示值非红", rate, display_rate

    return True, "红档", rate, display_rate


def relative_volume_red_codes(codes, seeds):
    """相对成交量红档筛选 —— 选股页剔红与判红批注共用的唯一规则。

    codes: 待判定的股票列表（保持原顺序）
    seeds: {code: metric seed}，选股用候选快照，名单组用 fetch_snapshot_seeds

    返回 (confirmed, uncertain)：
      confirmed —— 数据确凿的红档（可自动删除 / 可剔出选股结果）
      uncertain —— [(code, 原因, 换手率)]，一律**不当红**处理
    """
    confirmed = []
    uncertain = []
    if not codes:
        return confirmed, uncertain
    seeds = seeds or {}
    for code in codes:
        ok, reason, rate, _display = pm_red_verdict(seeds.get(code))
        if ok:
            confirmed.append(code)
        else:
            uncertain.append((code, reason, rate))
    return confirmed, uncertain


def extract_float_shares_from_snapshot(row, columns):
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


def snapshot_positive_number(row, columns, field):
    if field not in columns:
        return None
    try:
        value = float(row[field])
    except (TypeError, ValueError):
        return None
    if not pd.notna(value) or value <= 0:
        return None
    return value


def snapshot_non_negative_number(row, columns, field):
    if field not in columns:
        return None
    try:
        value = float(row[field])
    except (TypeError, ValueError):
        return None
    if not pd.notna(value) or value < 0:
        return None
    return value


def snapshot_finite_number(row, columns, field):
    """允许 0 / 负数（如 pre_change_rate）。"""
    if field not in columns:
        return None
    try:
        value = float(row[field])
    except (TypeError, ValueError):
        return None
    if not pd.notna(value):
        return None
    return value


def snapshot_strength_levels(row, columns, now=None):
    """
    相对强度用的 (昨收, 现价)。

    盘前富途快照常见坑：
      - last_price 冻在昨收（RTH close）
      - prev_close_price 仍是 T-2，不是昨收
      - 真正盘前现价在 pre_price；pre_change_rate 相对昨收
    因此盘前：现价=pre_price，昨收由 pre_change_rate 反推（或退回 last_price）。
    开盘后：现价=last_price，昨收=prev_close_price。
    """
    if now is None:
        now = eastern_now()
    pre_price = snapshot_positive_number(row, columns, "pre_price")
    last_price = snapshot_positive_number(row, columns, "last_price")
    prev_close = snapshot_positive_number(row, columns, "prev_close_price")
    pre_change_rate = snapshot_finite_number(row, columns, "pre_change_rate")

    if now.time() < REGULAR_OPEN:
        latest = pre_price
        previous = None
        if pre_price is not None and pre_change_rate is not None:
            denom = 1.0 + pre_change_rate / 100.0
            if abs(denom) > 1e-8:
                inferred = pre_price / denom
                if inferred > 0:
                    previous = inferred
        # last_price 盘前通常就是昨收；不要用 prev_close_price（常为 T-2）
        if previous is None and pre_price is not None and last_price is not None:
            previous = last_price
        if previous is None:
            previous = prev_close
        return previous, latest

    return prev_close, (last_price or pre_price)


def parse_snapshot_seed(row, columns, now=None):
    """从一张快照抽出换手率/相对强度所需字段。"""
    code = normalize_stock_code(row["code"] if "code" in columns else "")
    if code is None:
        return None, None
    previous_close, latest_price = snapshot_strength_levels(row, columns, now=now)
    return code, {
        "float_shares": extract_float_shares_from_snapshot(row, columns),
        "previous_close": previous_close,
        "pre_volume": snapshot_non_negative_number(row, columns, "pre_volume"),
        "latest_price": latest_price,
        # 下面两个字段只给「红档互证」用（盘前成交额 vs 流通市值）
        "pre_turnover": snapshot_non_negative_number(row, columns, "pre_turnover"),
        "circular_market_val": snapshot_non_negative_number(
            row, columns, "circular_market_val"
        ),
        "total_market_val": snapshot_non_negative_number(
            row, columns, "total_market_val"
        ),
    }


def kline_session_prev_close(work_data):
    """从**已过滤到当日、按时间升序**的 5M K 里取所谓「昨收基准」。

    ⚠️ 2026-11-18 起**默认停用**（`KLINE_PREV_CLOSE_CROSSCHECK=False`）。
    此函数仅保留供回退，勿在新代码里当昨收来源用。

    沿革：
      · 2026-11-16 曾误判「当日首根 last_close = 昨收」，据此替换掉「当前根
        last_close = 上一根 5M 收盘」的旧写法（TTWO 偏离 1.69% 触发误纠错）。
      · 2026-11-18 实盘推翻：extended_time(Session.ETH) 下，**当日首根
        (04:05)的 last_close 也是盘前价，不是昨收** —— NVDA 162.95 vs 快照昨收
        155.46（偏离 4.82%）、NBIS 117.99 vs 106.04（11.28%）。拿它对账把
        正确昨收改成盘前价，7 只里 5 只被误纠错、相对强度整列失真。
    昨收正确来源 = 快照（盘前反推值，与快照 prev_close 自洽），见 snapshot_strength_levels。
    """
    if work_data is None or getattr(work_data, "empty", True):
        return None
    if "last_close" not in work_data.columns:
        return None
    try:
        value = float(work_data.iloc[0]["last_close"])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    if not pd.notna(value) or value <= 0:
        return None
    return value


def format_code_list(codes, limit=6):
    labels = [short_code(code) for code in codes[:limit]]
    text = "、".join(labels)
    extra = len(codes) - limit
    if extra > 0:
        text += f" 等{len(codes)}只"
    return text


def build_screen_filters():
    """OpenAPI 条件选股：股价/市值；盘前成交额和相对成交量红档需快照二次过滤。"""
    price = SimpleFilter()
    price.stock_field = StockField.CUR_PRICE
    price.filter_min = SCREEN_MIN_PRICE
    price.filter_max = 1e9
    price.is_no_filter = False

    market_val = SimpleFilter()
    market_val.stock_field = StockField.MARKET_VAL
    market_val.filter_min = SCREEN_MIN_MARKET_VAL
    market_val.filter_max = 1e18
    market_val.is_no_filter = False
    market_val.sort = SortDir.DESCEND

    return [price, market_val]


def _filter_plate_candidates(ctx, plate_code, filters):
    """单板块分页条件选股，返回 [(code, market_val), ...]。"""
    rows = []
    begin = 0
    while True:
        ret, data = ctx.get_stock_filter(
            market=Market.US,
            filter_list=filters,
            plate_code=plate_code,
            begin=begin,
            num=FUTU_FILTER_PAGE_SIZE,
        )
        if ret != RET_OK:
            return False, str(data), []
        last_page, _all_count, stock_list = data
        for item in stock_list:
            code = normalize_stock_code(item.stock_code)
            if code is None:
                continue
            try:
                market_val = float(item.market_val)
            except (TypeError, ValueError, AttributeError):
                market_val = 0.0
            if not pd.notna(market_val):
                market_val = 0.0
            rows.append((code, market_val))
        if last_page or not stock_list:
            break
        begin += len(stock_list)
    return True, None, rows


def fetch_snapshot_seeds(ctx, codes, now=None):
    """批量快照 → {code: seed_info}，供后台线程使用。"""
    seed = {}
    pending = [code for code in dict.fromkeys(codes) if code]
    if not pending:
        return seed
    if now is None:
        now = eastern_now()
    for batch in chunk_list(pending, FUTU_SNAPSHOT_BATCH_SIZE):
        try:
            ret, snap = ctx.get_market_snapshot(list(batch))
        except Exception as error:
            print(f"行情快照异常：{error}")
            continue
        if ret != RET_OK or snap is None or getattr(snap, "empty", True):
            continue
        if "code" not in snap.columns:
            continue
        columns = snap.columns
        for _, row in snap.iterrows():
            code, info = parse_snapshot_seed(row, columns, now=now)
            if code is None or info is None:
                continue
            seed[code] = info
    return seed


def parse_market_breadth(data):
    """把富途涨跌分布区间汇总为 上涨 / 下跌 / 平盘 家数。

    富途对正无穷区间可能返回 left=7/right=0，负无穷区间可能返回
    left=0/right=-7，因此不能只按固定字段方向判断。
    返回 (up, down, flat)；数据格式不可用时返回 None。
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
            # 理论上分布区间不会跨越 0；若接口格式变化，用区间中点保守兼容。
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


def _filter_plate_isolated(plate_code, filters):
    """独立连接拉单板块候选，便于 NYSE/Nasdaq 并行。"""
    ctx = OpenQuoteContext(host=FUTU_HOST, port=FUTU_PORT)
    try:
        return plate_code, _filter_plate_candidates(ctx, plate_code, filters)
    finally:
        try:
            ctx.close()
        except Exception:
            pass


def fetch_screen_codes(ctx):
    """
    先筛选、再读取：
      1) 板块(NYSE/Nasdaq) + 股价/市值（服务端，不拉全市场；板块并行）
      2) 仅对候选拉快照，过滤盘前成交额，并丢掉相对成交量红档
    返回 (ok, kept_codes|error, stats, seed)
    seed: {code: metric seed dict}
    """
    filters = build_screen_filters()
    scored = []
    seen = set()
    # 两板块并行筛选，缩短条件选股等待
    with ThreadPoolExecutor(max_workers=len(SCREEN_PLATE_CODES)) as pool:
        plate_results = list(
            pool.map(lambda plate: _filter_plate_isolated(plate, filters), SCREEN_PLATE_CODES)
        )
    for plate, (ok, error, rows) in plate_results:
        if not ok:
            return False, f"{plate} 选股失败：{error}", {}, {}
        for code, market_val in rows:
            if code in seen:
                continue
            seen.add(code)
            scored.append((market_val, code))

    scored.sort(key=lambda item: (-item[0], item[1]))
    candidates = [code for _, code in scored]
    empty_stats = {
        "raw": 0,
        "candidates": 0,
        "pre_drop": 0,
        "kept": 0,
    }
    if not candidates:
        return True, [], empty_stats, {}

    kept = []
    seed = {}
    pre_drop = 0
    red_drop = 0
    now = eastern_now()
    for batch in chunk_list(candidates, FUTU_SNAPSHOT_BATCH_SIZE):
        try:
            ret, snap = ctx.get_market_snapshot(list(batch))
        except Exception as error:
            return False, f"读取盘前成交额异常：{error}", {}, {}
        if ret != RET_OK or snap is None or getattr(snap, "empty", True):
            return False, f"读取盘前成交额失败：{snap}", {}, {}
        if "code" not in snap.columns or "pre_turnover" not in snap.columns:
            return False, "快照缺少盘前成交额字段 pre_turnover", {}, {}

        work = snap.copy()
        work["_code"] = work["code"].map(normalize_stock_code)
        work = work[work["_code"].notna()].drop_duplicates(subset=["_code"], keep="first")
        seen_batch = set(work["_code"].tolist())
        pre_turnover = pd.to_numeric(work["pre_turnover"], errors="coerce")
        pass_mask = pre_turnover.notna() & (pre_turnover >= SCREEN_MIN_PRE_TURNOVER)
        pre_drop += int((~pass_mask).sum())
        pre_drop += sum(1 for code in batch if code not in seen_batch)

        columns = work.columns
        batch_info = {}
        for _, row in work.loc[pass_mask].iterrows():
            code = row["_code"]
            _code, info = parse_snapshot_seed(row, columns, now=now)
            # info 可能为 None（缺字段）：此时不当红，仍保留在选股结果里
            batch_info[code] = info

        # 相对成交量红档＝与名单剔红同一个函数，口径完全一致
        batch_red_list, _batch_uncertain = relative_volume_red_codes(
            list(batch_info), batch_info
        )
        batch_red = set(batch_red_list)
        red_drop += len(batch_red)
        for code, info in batch_info.items():
            if code in batch_red:
                continue
            kept.append(code)
            if info is not None:
                seed[code] = info

    kept_set = set(kept)
    kept = [code for code in candidates if code in kept_set]
    stats = {
        "raw": len(candidates),
        "candidates": len(candidates),
        "pre_drop": pre_drop,
        "red_drop": red_drop,
        "kept": len(kept),
    }
    return True, kept, stats, seed


class App:
    # ---------------- 视觉令牌（2026-11-04 现代化改版）----------------
    # 原来整套是「蓝调灰底 + 每格 1px 硬边框」，读起来像 2000 年代的 Excel。
    # 现在换成：中性灰底 + 纯白卡片 + 几乎看不见的细线 + 单一强调色，
    # 层级靠**留白和字重**拉，不靠框线。改配色只动这一块，别散在渲染代码里。
    APP_BG = "#F4F6F9"            # 应用底：中性冷灰（去掉了原来的蓝调 #EEF3F8）
    PANEL_BG = "#FFFFFF"
    TABLE_BG = "#FFFFFF"
    NORMAL_BG = "#FFFFFF"
    HEADER_BG = "#F3F5F8"         # 表头浅灰带
    BORDER_BG = "#EDF0F4"         # 行内细线：只用来分隔，不抢视线
    HEADER_BORDER = "#DCE2EA"     # 表头描边深一档，让表头成为独立的一条带
    TEXT_PRIMARY = "#1B2431"
    TEXT_SECONDARY = "#4C5966"
    TEXT_MUTED = "#8B96A4"
    ACCENT_BLUE = "#2F6BFF"
    BUTTON_ACTIVE_BG = "#2459D8"
    BUTTON_IDLE_BG = "#F2F4F7"    # 次级按钮常态
    BUTTON_IDLE_HOVER = "#E6EAF0"  # 次级按钮悬停
    SIGNAL_GREEN = "#00A874"
    SIGNAL_YELLOW = "#D6A400"
    SIGNAL_RED = "#E43D4F"
    ERROR_FG = "#D92D20"
    SELECTED_BG = "#DBE8FF"       # 选中：柔蓝（原来 #C9DCF5 偏灰）
    QUAL_FAIL_BG = "#FDECEC"      # L 组达标筛查不达标：浅红底（选中蓝/站上墨绿优先）
    # 段标题条（「全部」视图的概念分组）：淡淡的蓝灰带 + 近黑粗体，
    # 靠字重和底色区分出一段，不再用老式的深蓝白字（那套在浅色 UI 里太抢）。
    SECTION_BG = "#E7EDF6"
    SECTION_FG = "#2A3A4C"
    # 「精选」栏表头：深底白字，跟普通分栏一眼区分
    FEATURED_HEADER_BG = "#1F4E79"
    FEATURED_HEADER_FG = "#FFFFFF"
    FEATURED_UP = "#7BE3B8"
    FEATURED_DOWN = "#FFA8B4"
    # 「精选变化」提示条：浅底圆角卡片风 + 三段分色（时间灰 / 加票绿 / 减票红）
    ALERT_BG = "#FFF7E0"
    ALERT_BORDER = "#E8C86A"
    ALERT_TIME_FG = "#8A6D1F"
    ALERT_ADD_FG = "#0B8A47"
    ALERT_DEL_FG = "#C62828"
    ALERT_NEUTRAL_FG = "#8A6D1F"

    def __init__(self, root):
        self.root = root
        # 🚨 **lite 模式**（2026-11-09）：把「选股 · L」拆成一个独立小程序的开关。
        #   · 工具栏只留「条件选股 / 加入L / 富途→软件 / 软件→富途」；
        #   · 末列行内按钮不建（纯只读表）。
        # 子类 `s_rank_lite.LiteApp` 在 super().__init__ **之前**设 `self.lite_mode = True`；
        # 主程序不设 → 默认 False → 行为完全不变（回归测试锁住这一点）。
        self.lite_mode = bool(getattr(self, "lite_mode", False))
        self.root.title(
            "选股 L · 盯盘" if self.lite_mode else "选股 + L 组 · 换手率/相对强度"
        )
        self.root.configure(bg=self.APP_BG)

        screen_height = self.root.winfo_screenheight()
        window_height = min(max(screen_height - 80, 640), 960)
        # 2026-11-03 用户要求「保持原来的长宽」：宽度回到合并前的 390，
        # 横向放不下时会压缩列宽（列 minimums 已经按真实内容定小），不再靠加宽窗口解决。
        self.root.minsize(MIN_WINDOW_WIDTH, 520)
        self.root.maxsize(min(1000, self.root.winfo_screenwidth()), screen_height)
        self.restore_window_geometry(f"{MIN_WINDOW_WIDTH}x{window_height}+420+25")
        self.root.attributes("-topmost", True)

        self.closed = False
        # 🚨 **OpenD 预检**（2026-11-10）：富途 SDK 连不上时会**无限重试** → 程序卡死、
        # 新手完全不知道发生了什么（以为软件坏了）。先用 socket 探一下 11111 端口，
        # 通了再连；不通就记下来，界面明确提示「OpenD 没开」。
        self.opend_available = probe_opend_port(FUTU_HOST, FUTU_PORT)
        self.ctx = OpenQuoteContext(host=FUTU_HOST, port=FUTU_PORT)
        # ---- 名单组：L 组（做多目标）----
        # 组键直接用牛牛组名（"L" / "S"）；self.group_key = 当前正在查看/编辑的组。
        # stocks / stock_groups / featured_pins / futu_synced 都是 property，
        # 自动读写「当前组」的那份数据 —— 渲染与操作逻辑无需关心组别。
        self.group_key = GROUP_L
        # 启动时读失败的文件：在修复前**一律不写回**，否则空表会覆盖真实名单
        # （2026-10-25 审查 中危⑤）。修复方式：关掉占用文件的程序后重启。
        self._read_failed_files = set()
        self._groups = {
            GROUP_L: {
                "stocks": self._load_stock_list(L_STOCKS_FILE),
                "groups": self._load_group_map(L_GROUPS_FILE),
                "pins": self._load_stock_list(L_FEATURED_PINS_FILE),
                "synced": False,
                "stocks_file": L_STOCKS_FILE,
                "groups_file": L_GROUPS_FILE,
                "pins_file": L_FEATURED_PINS_FILE,
            },
            # ETF 页：本地只读镜像，启动时只读本地文件（与 L 一样不自动拉牛牛）。
            GROUP_ETF: {
                "stocks": self._load_stock_list(ETF_STOCKS_FILE),
                "groups": self._load_group_map(ETF_GROUPS_FILE),
                "pins": self._load_stock_list(ETF_FEATURED_PINS_FILE),
                "synced": False,
                "stocks_file": ETF_STOCKS_FILE,
                "groups_file": ETF_GROUPS_FILE,
                "pins_file": ETF_FEATURED_PINS_FILE,
            },
        }
        # ETF 中文含义（内置表 + 可选 txt 覆盖，只读）
        self._etf_labels = load_etf_labels(ETF_LABELS_FILE)
        self.screen_stocks = self._load_stock_list(SCREEN_STOCKS_FILE)
        self.group_titles = load_group_titles(GROUP_TITLES_FILE)
        # 概念表可能读不到（被编辑器/同步盘独占、编码异常）：此时 concepts_available=False，
        # apply_stock_concepts_from_file 会直接跳过，绝不拿空表把全部分类清空。
        _loaded_concepts = load_stock_concepts(STOCK_CONCEPTS_FILE)
        self.concepts_available = _loaded_concepts is not None
        self.stock_concepts = _loaded_concepts or {}
        self._futu_add_mode = "block"
        # 收敛精选/分组，并按概念表分类
        for _key in GROUP_KEYS:
            self.group_key = _key
            self.prune_featured_pins()
            self.prune_stock_groups()
            self.apply_stock_concepts_from_file(persist=True, quiet=True)
        self.group_key = GROUP_L
        self.selected_codes = set()
        self.view_mode = VIEW_L
        self.session_day = get_session_day(eastern_now())
        # 当日剔除名单：带 session_day 头，跨美东 04:00 自动作废（load 里处理）
        self.day_excluded = self.load_day_excluded_for_session()
        # 「隐藏」名单：带 session_day 头，**当天有效**（用户口径「隐藏只要保持一天」）。
        # 盘前 L 组每天重建，昨天的隐藏不该污染今天 → 跨美东 04:00 自动作废。
        self.featured_excluded = self.load_featured_excluded_for_session()

        # 每日邮件催化剂（2026-11-19）：只读缓存，按美东交易日隔离。
        # 读失败 / 换日 = 空字典 → 选股页催化剂列全显示「—」，绝不影响其它功能。
        self.catalysts = {}
        if load_catalysts is not None:
            try:
                self.catalysts = load_catalysts(CATALYSTS_FILE, self.session_day) or {}
            except Exception:
                self.catalysts = {}

        # 默认按**相对强度**降序（2026-11-04 用户口径：先看"比大盘强多少"，
        # 再看量能。点表头仍可随时切到换手率，再点反向）。
        self.sort_key = "strength"
        self.sort_desc = True
        # 选股页仍默认按相对强度（选股结果关心强弱，不关心量能排序）
        self.screen_sort_key = "strength"
        self.screen_sort_desc = True
        # ETF 页独立排序，改它不影响 L 组页的默认顺序（也不写回牛牛）
        # ETF 页以涨跌幅为主：默认按涨跌幅降序（2026-11-25 用户口径）
        self.etf_sort_key = "change"
        self.etf_sort_desc = True
        # 视图只有一个「精选」（2026-11-04 用户口径：「全部」按钮下线，
        # 改成**点龙头的板块角标就地展开该板块还没看到的票**，按需下钻）。
        # 展开状态存这里，行情刷新重建表格时不会自己弹回：
        #   expanded_sectors = 展开了哪些板块（group_id，含「未分类」）
        #   show_rest        = 表尾「其余 N 只」是否展开
        self.expanded_sectors = set()
        self.show_rest = False
        self.rows = {}
        self.section_vs_cells = {}

        self.pm_volume = {}
        self.locked_volume = {}
        self.float_shares = {}
        self.previous_close = {}
        self.latest_close = {}
        # L 组达标筛查（2026-11-26）：市值取快照 total_market_val，20 日均量走日 K。
        # market_val 随 30s 快照刷新；avg_volume / reasons 由后台任务算一次并缓存到换日。
        # reasons[code] = (qualified: bool|None, reason: str)，None=数据不足不高亮不剔除。
        self.l_qual_market_val = {}
        self.l_qual_avg_volume = {}
        self.l_qual_reasons = {}
        self.l_qual_running = False
        # 排序价：只由 5 分钟 K 线收盘价驱动（同一根内恒定 → 排序/精选不抖动）。
        # 与 latest_close（显示价，跟快照实时）分开，见 get_sort_price。
        self.sort_close = {}
        self.last_completed_end = {}
        self.last_kline_request_at = {}
        # 昨收口径冲突已告警过的票（只提示一次，不刷屏）
        self._prev_close_conflict = set()
        self.subscribed_5m = set()
        self.ui_5m_boundary = None

        # ---- 价格提醒（两条独立判定线，2026-10-27 按用户口径重构）----
        # 上破线 `alert_user_prices`     ：默认当日盘前高点 → 1 分钟**收盘**站上 → **股票名高亮**（状态）
        #                                 同一根 K **触及**该线 → 「盘前高」格**闪灯**（事件）
        # 下破线 `alert_user_down_prices`：默认当日盘前低点 → 最低价**触及**就**闪灯**（事件）
        # 两条线都可手动覆盖、各自落盘、互不影响。
        # **手动价只在当天有效**：文件里记了生效日，不是今天 → 全部丢弃，回到自动基准。
        (
            self.alert_user_prices,
            self.alert_user_down_prices,
        ) = self._load_alert_prices_for_session()
        # 每票的提醒基准：pm_high / pm_low / last_reg_high / last_reg_low / last_reg_close
        self.alert_metrics = {}
        # 下破去重：每票记「上次判定依据的那根 K」+ 是否已报过（换根才允许再报）
        self.alert_last_bar = {}
        # 上破常亮状态：{code: True/False}，只认已收盘的 1 分钟 K。
        # 存状态而不是「触发过没有」—— 程序中途启动、手动改线之后都能立刻算对。
        self.alert_stand = {}
        # 已经触发过闪灯的票（下破用）
        self.alert_fired = set()
        # 正在闪灯的票 → (到期时间 monotonic, 交替计数, 类型)
        # 下破（盘前低 / 昨低）落「盘前低」格；上破「触及」落「盘前高」格。
        # **两个独立字典**而不是一个复合键：两件事可能同时发生（站上前最后一根 K 既是触及
        # 又已站上），分开放才不会互相覆盖，tick 也各走各的到期。
        self.alert_flashing = {}
        self.alert_flashing_up = {}
        self._alert_job_running = False
        self._alert_base_at = 0.0
        # 闪灯心跳的 after 句柄（保证只有一条链在跑）
        self._alert_flash_job = None

        # 市场广度（全美股涨跌家数）
        self.market_breadth_up = None
        self.market_breadth_down = None
        self.market_breadth_flat = None
        self.market_breadth_last_boundary = None
        self._breadth_job_running = False
        # 上次广度请求的时间（失败要限频重试，成功才把边界记为已刷新）
        self._breadth_attempt_at = 0.0
        # 后台失败提示限频表：context -> 上次提示的 monotonic 时间
        self._bg_error_notice = {}

        self.sync_in_progress = False
        self.mutate_in_progress = False
        self._group_verify_cache = {}
        self._sort_sync_job = None
        self._order_push_job = None
        self._order_push_in_progress = False
        self._order_push_queued = False
        # 规则引擎（已停用，保留仅为兼容旧调用点）：定时器句柄 + 执行中标志
        self._pool_rules_job = None
        self._pool_rules_running = False
        # 本轮「红档不显示」的票（每次 render_rows 重算；见 recompute_red_hidden）
        self._red_hidden = set()
        self._auto_pull_job = None
        self._screen_init_token = 0
        self._render_token = 0
        # 表格差异渲染缓存（2026-11-04 闪屏优化）：
        #   _row_entries  = 上一轮画出来的行，每项记 key / 顶层控件 / row dict。
        #   再渲染时同 key 的行**直接复用控件**，只改 grid 行号与文本，
        #   不再「整表 destroy → 全部重建」（那是点击展开闪一下的真因）。
        self._row_entries = []
        self._header_built = False
        self._header_cells = []
        self._empty_hint = None
        # 催化剂悬浮气泡（无边框 Toplevel）：全文放这里，主界面/状态栏布局不动 → 不闪。
        self._catalyst_tip = None
        self._kline_job_running = False
        self._pm_job_running = False
        # 快照任务在跑时排队的票（批量加票时合并补拉，避免只有第一只有行情）
        self._pm_pending_codes = set()
        # 后台线程登记表 + 关窗流程状态（关窗要等写回类线程收尾，不做硬杀）
        self._bg_threads = []
        # 在跑的后台任务对账表：token -> {started_at, label}（看门狗用）
        self._bg_jobs = {}
        self._bg_job_seq = 0
        self._close_started = False
        self._close_deadline = 0.0
        self.geometry_save_job = None
        self._group_menu = None
        # 「精选」栏变化提示：记录上一次已知的精选栏状态（用于页头提示）
        self._featured_snapshot = None
        # 🔔 新龙头提示：记录上一轮的龙头集合（code → (板块ID, 板块名)）
        self._leader_snapshot = None

        self.build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Configure>", self.schedule_window_geometry_save, add="+")
        self.root.bind_all("<MouseWheel>", self.on_table_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self.on_table_mousewheel, add="+")
        self.root.bind_all("<Button-5>", self.on_table_mousewheel, add="+")
        # Del = 把选中的精选票移到「其余」。用 bind_all 才能从表格 Label 上收到按键；
        # on_delete_key 里会放行输入框 / 弹窗，改价时不会吞掉删除字符。
        self.root.bind_all("<Delete>", self.on_delete_key, add="+")
        self.root.bind("<Escape>", self.clear_selection)
        self.root.after(300, self.initialize)

    # ---------- 双组数据访问 ----------
    # 组键 = 牛牛组名（"S" / "L"）。下面 4 个 property 永远指向「当前组」的数据，
    # 切组只需改 self.group_key —— 所有既有渲染/操作逻辑自动作用于当前组。
    @property
    def stocks(self):
        return self._groups[self.group_key]["stocks"]

    @stocks.setter
    def stocks(self, value):
        self._groups[self.group_key]["stocks"] = list(value)

    @property
    def stock_groups(self):
        return self._groups[self.group_key]["groups"]

    @stock_groups.setter
    def stock_groups(self, value):
        self._groups[self.group_key]["groups"] = dict(value)

    @property
    def featured_pins(self):
        return self._groups[self.group_key]["pins"]

    @featured_pins.setter
    def featured_pins(self, value):
        self._groups[self.group_key]["pins"] = list(value)

    @property
    def futu_synced(self):
        return self._groups[self.group_key]["synced"]

    @futu_synced.setter
    def futu_synced(self, value):
        self._groups[self.group_key]["synced"] = bool(value)

    @property
    def group_name(self):
        """当前组的牛牛组名（用于所有牛牛组读写）。"""
        return self.group_key

    def group_stocks(self, key):
        return self._groups[key]["stocks"]

    # ---- 名单文件读写：读失败绝不静默变空表（2026-10-25 审查 中危⑤）----
    def load_day_excluded_for_session(self):
        """启动读当日剔除名单；读失败 → 空集合 + 标记拒绝写回（防覆盖真名单）。"""
        lines = read_text_lines(DAY_EXCLUDED_FILE)
        if lines is None:
            self._read_failed_files.add(DAY_EXCLUDED_FILE)
            print(
                f"{DAY_EXCLUDED_FILE.name} 读取失败：已按空表启动，修复前不会写回该文件"
            )
            return set()
        codes, day = parse_day_excluded(lines, self.session_day)
        if day is None:
            # 旧日期 / 无头残留：整份作废，当场落一份今天的空表（只有读成功才写）
            if lines:
                atomic_write_text(
                    DAY_EXCLUDED_FILE, format_day_excluded([], self.session_day)
                )
            return set()
        return set(codes)

    def persist_day_excluded(self, codes=None):
        """写当日剔除名单；读失败时拒绝写回（与名单文件同一护栏）。"""
        if DAY_EXCLUDED_FILE in self._read_failed_files:
            print("当日剔除名单读取失败，修复前不会写回")
            return False
        values = set(self.day_excluded) if codes is None else set(codes)
        return atomic_write_text(
            DAY_EXCLUDED_FILE, format_day_excluded(values, self.session_day)
        )

    def persist_featured_excluded(self):
        """落盘「隐藏」名单（带 session_day 头，当天有效）；读失败过就拒写（防覆盖）。"""
        values = sorted(getattr(self, "featured_excluded", ()) or ())
        return self._save_stock_list(
            L_FEATURED_EXCLUDED_FILE,
            format_day_excluded(values, self.session_day),
            raw=True,
        )

    def load_featured_excluded_for_session(self):
        """启动读「隐藏」名单；**只认今天的**（跨美东 04:00 自动作废）。

        - 读失败 → 空集合 + 标记拒绝写回（防覆盖真名单）；
        - 日期不是今天 / 没有日期头 → 整份作废，落一份今天的空表。
        """
        lines = read_text_lines(L_FEATURED_EXCLUDED_FILE)
        if lines is None:
            self._read_failed_files.add(L_FEATURED_EXCLUDED_FILE)
            print(
                f"{L_FEATURED_EXCLUDED_FILE.name} 读取失败：已按空表启动，"
                "修复前不会写回该文件"
            )
            return set()
        codes, day = parse_day_excluded(lines, self.session_day)
        if day is None:
            if lines:
                atomic_write_text(
                    L_FEATURED_EXCLUDED_FILE,
                    format_day_excluded([], self.session_day),
                )
            return set()
        return set(codes)

    def _load_stock_list(self, path):
        """读名单；读失败时记进 _read_failed_files 并按空表启动。"""
        value = load_stock_file(path)
        if value is None:
            self._read_failed_files.add(path)
            print(
                f"{path.name} 读取失败：已按空表启动，修复前不会写回该文件"
                "（请关掉占用它的程序，如 Excel/同步盘，然后重启）"
            )
            return []
        return value

    def _load_group_map(self, path):
        """读本地分组；读失败时记进 _read_failed_files 并按空表启动。"""
        value = load_group_file(path)
        if value is None:
            self._read_failed_files.add(path)
            print(
                f"{path.name} 读取失败：已按空表启动，修复前不会写回该文件"
                "（请关掉占用它的程序，如 Excel/同步盘，然后重启）"
            )
            return {}
        return value

    def _save_stock_list(self, path, stocks, raw=False):
        """写名单文件；该文件启动时读失败过 → 拒绝写回（防空表覆盖真名单）。

        `raw=True` 时 `stocks` 直接是文件内容（用于带日期头的名单）。
        """
        if path in self._read_failed_files:
            self.set_sync_status(
                f"{path.name} 启动时读取失败，已停止写回以防覆盖真实名单；"
                "请重启程序恢复",
                error=True,
            )
            return False
        if raw:
            return atomic_write_text(path, stocks)
        return save_stock_file(path, stocks)

    def _save_group_map_file(self, path, groups):
        """写本地分组文件；该文件启动时读失败过 → 拒绝写回。"""
        if path in self._read_failed_files:
            self.set_sync_status(
                f"{path.name} 启动时读取失败，已停止写回以防覆盖真实分组；"
                "请重启程序恢复",
                error=True,
            )
            return False
        return save_group_file(path, groups)

    def group_view(self, key=None):
        return VIEW_FOR_GROUP[key or self.group_key]

    def save_group_stocks(self, key=None):
        key = key or self.group_key
        return self._save_stock_list(
            self._groups[key]["stocks_file"], self._groups[key]["stocks"]
        )

    def save_group_pins(self, key=None):
        key = key or self.group_key
        return self._save_stock_list(
            self._groups[key]["pins_file"], self._groups[key]["pins"]
        )

    def save_group_map(self, key=None):
        key = key or self.group_key
        return self._save_group_map_file(
            self._groups[key]["groups_file"], self._groups[key]["groups"]
        )

    def is_pool_view(self):
        """名单页（L 组）。"""
        return self.view_mode in POOL_VIEWS

    def apply_concepts_for_group(self, key):
        """把概念表套用到指定组（切组/加票时保证分类一致）；返回变更只数。"""
        if key not in self._groups:
            return 0
        previous = self.group_key
        self.group_key = key
        try:
            # 每次重读文件：改完概念表，切个组就能立刻生效
            self.reload_concepts_from_file(quiet=True)
            self.prune_featured_pins()
            self.prune_stock_groups()
            return self.apply_stock_concepts_from_file(persist=True, quiet=True)
        finally:
            self.group_key = previous

    def reload_concepts_from_file(self, quiet=True):
        """重读概念表；读失败保留内存里上一次可用的表，返回 False。

        这是「概念表被占用时把全部 USER 分类清空」那个坑的根因修复：
        旧代码把读失败当空表（{}），随后 apply 一路 pop 掉所有 USER 分组并落盘。
        """
        loaded = load_stock_concepts(STOCK_CONCEPTS_FILE)
        if loaded is None:
            self.concepts_available = False
            if not quiet and hasattr(self, "set_sync_status"):
                self.set_sync_status(
                    "概念表读取失败（可能被编辑器/同步盘占用），已保留上次分类",
                    error=True,
                )
            return False
        self.stock_concepts = loaded
        self.concepts_available = True
        return True

    def _make_action_button(self, parent, text, command, *, primary=False, fg=None):
        """现代扁平按钮：无边框、10x5 留白、鼠标移入换底色。

        tk.Button 自带的 `activebackground` 只在**按下**时生效，悬停没反馈，
        所以另外绑 Enter/Leave。次级按钮用浅灰底，主操作才用强调色实底 ——
        一屏七个按钮如果都上色，等于没有重点。
        """
        idle_bg = self.ACCENT_BLUE if primary else self.BUTTON_IDLE_BG
        hover_bg = self.BUTTON_ACTIVE_BG if primary else self.BUTTON_IDLE_HOVER
        text_fg = fg or ("#FFFFFF" if primary else self.TEXT_SECONDARY)
        button = tk.Button(
            parent,
            text=text,
            bg=idle_bg,
            fg=text_fg,
            activebackground=hover_bg,
            activeforeground=text_fg,
            disabledforeground="#B6BFC9",
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            padx=10,
            pady=5,
            font=FONT_AUX_BOLD,
            command=command,
        )

        def _enter(_event):
            if str(button.cget("state")) != str(tk.DISABLED):
                button.config(bg=hover_bg)

        def _leave(_event):
            button.config(bg=idle_bg)

        button.bind("<Enter>", _enter)
        button.bind("<Leave>", _leave)
        return button

    def build_ui(self):
        header = tk.Frame(self.root, bg=self.APP_BG)
        header.pack(fill=tk.X, padx=8, pady=(6, 2))

        # 2026-11-17：按用户口径把「选股」和「L组」拆成两个页签（观察列表已下线）。
        # 2026-11-18：按用户要求 **L组放第一界面** —— pack 顺序即显示顺序。
        # `view_title_label` 保留为 L 组页签的引用（历史测试/代码都认它）。
        tabs = tk.Frame(header, bg=self.APP_BG)
        tabs.pack(side=tk.LEFT)
        # 第一页签：L组（默认页，见 __init__ 的 view_mode = VIEW_L）
        self.view_title_label = tk.Label(
            tabs,
            text="L组",
            bg=self.ACCENT_BLUE,
            fg="#FFFFFF",
            padx=10,
            pady=4,
            font=FONT_EMPH,
            cursor="hand2",
        )
        self.view_title_label.pack(side=tk.LEFT)
        self.view_title_label.bind("<Button-1>", lambda _e: self.set_view_mode(VIEW_L))
        # 第二页签：选股（条件选股结果）
        self.screen_tab_label = tk.Label(
            tabs,
            text="选股",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            padx=10,
            pady=4,
            font=FONT_EMPH,
            cursor="hand2",
        )
        self.screen_tab_label.pack(side=tk.LEFT)
        self.screen_tab_label.bind(
            "<Button-1>", lambda _e: self.set_view_mode(VIEW_SCREEN)
        )
        # 第三页签：ETF（2026-11-25）。牛牛「ETF」自定义组的只读镜像，
        # 表格列与 L 组页完全一致（6 列），但不提供软件→富途写回。
        self.etf_tab_label = tk.Label(
            tabs,
            text="ETF",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            padx=10,
            pady=4,
            font=FONT_EMPH,
            cursor="hand2",
        )
        self.etf_tab_label.pack(side=tk.LEFT)
        self.etf_tab_label.bind(
            "<Button-1>", lambda _e: self.set_view_mode(VIEW_ETF)
        )

        self.kline_status_label = tk.Label(
            header,
            text="5M --:-- · QQQ -",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=FONT_NUM_AUX,
        )
        self.kline_status_label.pack(side=tk.RIGHT)

        # 市场广度：全美股「上涨家数 ÷ 下跌家数」，放在 5M/QQQ 左侧同一行，不额外占高度。
        # 2026-11-19 拆成「小灰标签 + 等宽数值」两个 Label（同一 Frame），不再靠粗体撑：
        # 数值用等宽字体 + 涨跌色突出，引号文本仍由 `breadth_label` 承载（paint_breadth 只刷它）。
        breadth_frame = tk.Frame(header, bg=self.APP_BG)
        breadth_frame.pack(side=tk.RIGHT, padx=(0, 8))
        self._breadth_caption = tk.Label(
            breadth_frame,
            text="涨跌比",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=FONT_AUX,
        )
        self._breadth_caption.pack(side=tk.LEFT)
        self.breadth_label = tk.Label(
            breadth_frame,
            text="-",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=FONT_NUM_EMPH,
        )
        self.breadth_label.pack(side=tk.LEFT, padx=(3, 0))

        # 「精选」变化提示：常驻小标（有变化时才 pack 出来），位于页头与分隔线之间；点一下可清除
        # 用一个 Frame 承载多个彩色 Label，实现「时间/加票/减票」三段分色
        self.featured_alert_frame = tk.Frame(
            self.root, bg=self.ALERT_BG, bd=1, relief=tk.SOLID,
            highlightthickness=1, highlightbackground=self.ALERT_BORDER,
        )
        self._alert_parts = []  # 复用的分色 Label 池
        self.featured_alert_label = None  # 兼容旧引用（对外仍视作已实现）

        def _dismiss_alert(_event=None):
            self.hide_featured_alert()

        self.featured_alert_frame.bind("<Button-1>", _dismiss_alert)

        # 分隔线：原来是一条满宽的强调蓝，太重；改成几乎看不见的浅灰
        self.header_sep = tk.Frame(self.root, height=1, bg=self.HEADER_BORDER)
        self.header_sep.pack(fill=tk.X, padx=8, pady=(4, 6))

        sync_bar = tk.Frame(self.root, bg=self.APP_BG)
        sync_bar.pack(fill=tk.X, padx=8, pady=(0, 4))
        self.sync_bar = sync_bar
        # 合并单页后按钮变多，分两行装（390px 默认窗宽单行会溢出）：
        #   第一行：条件选股 / 加入L / + 加票   （选股类，用得最多）
        #   第二行：同步 L / 写回排序 / 应用概念表（L 组维护类）
        # 两个子帧都**常驻 pack**，refresh_action_bar 只改 state/text，不再 forget/pack
        # （Windows 上反复 forget/pack 单按钮会偶发整栏空白）。
        self.action_buttons_frame = tk.Frame(sync_bar, bg=self.APP_BG)
        # 用 TOP 而不是 LEFT：按钮组独占上半行，页头计数才能另起一行靠右排，
        # 否则两者在同一个 pack 行里互相挤（窄窗下计数会被压成「5 · 板块18」）。
        self.action_buttons_frame.pack(side=tk.TOP, fill=tk.X, anchor="w")
        self.screen_actions_frame = tk.Frame(self.action_buttons_frame, bg=self.APP_BG)
        self.screen_actions_frame.pack(side=tk.TOP, anchor="w")
        self.s_actions_frame = tk.Frame(self.action_buttons_frame, bg=self.APP_BG)
        self.s_actions_frame.pack(side=tk.TOP, anchor="w", pady=(2, 0))
        # 2026-11-25：ETF 页独立按钮栏 —— 只有「富途→软件」（只读拉牛牛），
        # 不提供「软件→富途」/「清空」，避免只读页误改牛牛或本地名单。
        self.etf_actions_frame = tk.Frame(self.action_buttons_frame, bg=self.APP_BG)
        self.etf_actions_frame.pack(side=tk.TOP, anchor="w", pady=(2, 0))

        # 按钮统一走 `_make_action_button`：扁平无边框 + 10x5 留白 + 悬停变色。
        # 2026-11-17：L 组页两个方向明确的同步按钮（用户口径「两个一致」）：
        #   「富途→软件」= 拉牛牛 L 组覆盖本地（只读牛牛）
        #   「软件→富途」= 按本地 L 组全量覆盖牛牛（会移出牛牛多余的票，无确认单击即执行）
        # `sync_button` 这个变量名保留给历史测试引用。
        self.sync_button = self._make_action_button(
            self.s_actions_frame, "富途→软件", self.sync_active_group, primary=True
        )
        self.push_futu_button = self._make_action_button(
            self.s_actions_frame, "软件→富途", self.push_local_to_futu
        )
        # 2026-11-19：L 组页末列表头「清空」换成催化剂后，清空改放顶部按钮。
        # 语义刻意与旧表头「清空」不同：**只清本地 L 名单，绝不碰富途牛牛** ——
        # 牛牛里还留着的票，点「富途→软件」会原样拉回来。
        self.clear_local_button = self._make_action_button(
            self.s_actions_frame, "清空", self.clear_local_l_only,
            fg=self.SIGNAL_RED,
        )
        # 2026-11-26：L 组「剔不达标」——名字格标红的票一键从牛牛 L 组移除。
        # 不可逆（真删牛牛），点击有二次确认；只动牛牛 + 本地 L 名单，不碰选股池。
        self.lqual_button = self._make_action_button(
            self.s_actions_frame, "剔不达标", self.remove_unqualified_from_l,
            fg=self.SIGNAL_RED,
        )
        # ETF 页：只拉牛牛镜像（后台只读），不写回、不清空。
        self.etf_sync_button = self._make_action_button(
            self.etf_actions_frame, "富途→软件", self.sync_etf_group, primary=True
        )
        self.screen_button = self._make_action_button(
            self.screen_actions_frame, "条件选股", self.run_stock_screen
        )
        # 选股页批量加入：「加入L」= 把盘前换手率**绿档**（界面数字 ≥ 3）的票全部加入牛牛 L 组。
        # 2026-10-21：原「加L / 加S」两个按钮 + 强弱于 QQQ 的分流已下线，只留「加入L」。
        self.add_l_button = self._make_action_button(
            self.screen_actions_frame, "加入L", self.add_green_turnover_to_l,
            fg=self.SIGNAL_GREEN,
        )
        # 手动补票：选股器选不出想要的票时，自己输代码直接进 L 组（2026-11-03 合并单页时新增）。
        self.add_stock_button = self._make_action_button(
            self.screen_actions_frame, "+ 加票", self.prompt_add_stocks
        )
        #
        # 2026-11-17：按钮按页归位 —— 选股页只放选股类，L 组页只放名单/同步类。
        # 2026-11-18：L 组页只留两个同步按钮（L入精选/写回排序/应用概念表 已删）。
        # 整块 frame 由 `_switch_pool_action_frame()` 切换，这里只负责把按钮 pack 进
        # 各自的 frame。
        if self.lite_mode:
            self.screen_button.pack(side=tk.LEFT)
            self.add_l_button.pack(side=tk.LEFT, padx=(6, 0))
            self.sync_button.pack(side=tk.LEFT)
            self.push_futu_button.pack(side=tk.LEFT, padx=(6, 0))
            self.clear_local_button.pack(side=tk.LEFT, padx=(6, 0))
            self.lqual_button.pack(side=tk.LEFT, padx=(6, 0))
        else:
            self.screen_button.pack(side=tk.LEFT)
            self.add_l_button.pack(side=tk.LEFT, padx=(6, 0))
            if hasattr(self, "add_stock_button"):
                self.add_stock_button.pack(side=tk.LEFT, padx=(6, 0))
            self.sync_button.pack(side=tk.LEFT)
            self.push_futu_button.pack(side=tk.LEFT, padx=(6, 0))
            self.clear_local_button.pack(side=tk.LEFT, padx=(6, 0))
            self.lqual_button.pack(side=tk.LEFT, padx=(6, 0))
        self.etf_sync_button.pack(side=tk.LEFT)
        self._switch_pool_action_frame(getattr(self, "view_mode", VIEW_L))
        self._action_bar_mode = VIEW_L

        self.count_label = tk.Label(
            sync_bar,
            text="",
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=FONT_AUX,
            anchor="e",
        )
        # 不 expand：否则长摘要会把左侧「写回排序」挤出窄窗口
        self.count_label.pack(side=tk.TOP, fill=tk.X, pady=(4, 0))
        # 页头右键 = 恢复今日剔除：表格被剔空、没有名字格可点时仍有撤销入口
        self.count_label.bind("<Button-3>", self.show_day_excluded_menu)

        self.sync_status_label = tk.Label(
            self.root,
            text="L组页：右键移出/加入 L、当日剔除 · ETF页：富途→软件只读镜像 · 顶部「清空」只清本地（不同步富途） · 悬浮催化剂看全文",
            anchor="w",
            justify=tk.LEFT,
            wraplength=410,
            bg=self.APP_BG,
            fg=self.TEXT_MUTED,
            font=FONT_AUX,
        )
        self.sync_status_label.pack(fill=tk.X, padx=8, pady=(0, 4))
        self.refresh_action_bar()

        panel = tk.LabelFrame(
            self.root,
            text="盘前换手率 / 相对强度 · 点表头排序",
            bg=self.PANEL_BG,
            fg=self.TEXT_MUTED,
            # 说明性文字用常规字重 + 灰字：粗体会跟表头抢层级，而且更宽（窄窗会顶到边框）
            font=FONT_AUX,
            # 原来是 bd=1 + SOLID 的硬黑框；换成几乎看不见的浅描边卡片
            bd=0,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=self.HEADER_BORDER,
            padx=6,
            pady=6,
        )
        panel.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.table_panel = panel

        body = tk.Frame(panel, bg=self.PANEL_BG)
        body.pack(fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(body, bg=self.TABLE_BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.table = tk.Frame(self.canvas, bg=self.TABLE_BG)
        self.table_window = self.canvas.create_window((0, 0), window=self.table, anchor="nw")
        body._scroll_canvas = self.canvas
        self.canvas._scroll_canvas = self.canvas
        self.table._scroll_canvas = self.canvas
        self.table.bind(
            "<Configure>",
            lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(self.table_window, width=event.width),
        )
        self.render_rows()
        self.refresh_count()
        self.refresh_action_bar()

    def paint_view_tabs(self):
        """刷新三个页签高亮（当前页 = 蓝底白字，其余 = 灰底灰字）。"""
        if self.closed or not hasattr(self, "view_title_label"):
            return
        mode = getattr(self, "view_mode", VIEW_L)
        try:
            for label, active in (
                (self.view_title_label, mode == VIEW_L),
                (getattr(self, "screen_tab_label", None), mode == VIEW_SCREEN),
                (getattr(self, "etf_tab_label", None), mode == VIEW_ETF),
            ):
                if label is not None:
                    label.config(
                        bg=self.ACCENT_BLUE if active else self.APP_BG,
                        fg="#FFFFFF" if active else self.TEXT_MUTED,
                    )
        except tk.TclError:
            pass

    def _switch_pool_action_frame(self, mode):
        """整块切换「选股」/「L组」/「ETF」三页的按钮栏。

        🚨 只 forget/pack **整个 frame**，绝不逐按钮操作 —— Windows 上反复
        forget/pack 单个按钮会偶发整栏空白（项目踩过，见按钮栏创建处注释）。
        """
        screen_frame = getattr(self, "screen_actions_frame", None)
        l_frame = getattr(self, "s_actions_frame", None)
        etf_frame = getattr(self, "etf_actions_frame", None)
        if screen_frame is None or l_frame is None or etf_frame is None:
            return
        try:
            screen_frame.pack_forget()
            l_frame.pack_forget()
            etf_frame.pack_forget()
            if mode == VIEW_SCREEN:
                screen_frame.pack(side=tk.TOP, anchor="w")
            elif mode == VIEW_ETF:
                etf_frame.pack(side=tk.TOP, anchor="w", pady=(2, 0))
            else:
                l_frame.pack(side=tk.TOP, anchor="w", pady=(2, 0))
        except tk.TclError:
            pass

    def set_view_mode(self, mode):
        """切换视图：L组 / 选股 / ETF（2026-11-25 新增第三页）。

        三页共用同一张表（`build_row_items()` 按 `view_mode` 取数据源），
        切页整块换按钮栏、强制重建表头（列数 6↔5）。L组在第一界面（默认页）。
        ETF 页只读：不参与选中/右键/写回。
        """
        if mode not in (VIEW_L, VIEW_SCREEN, VIEW_ETF):
            return
        self._hide_catalyst_tooltip()   # 切页先收起气泡，避免残留在旧页位置
        changed = mode != getattr(self, "view_mode", None)
        self.view_mode = mode
        # 两页列数不同（L组 6 列 / 选股 5 列）→ 表头与所有行必须整表重建，
        # 不能走差异复用（否则列号串位）。强制 render_rows 走首次渲染分支。
        if changed:
            self._header_built = False
            self._row_entries = []
        self.selected_codes.clear()
        self.paint_view_tabs()
        try:
            self.canvas.pack(fill=tk.BOTH, expand=True)
            self.action_buttons_frame.pack(side=tk.TOP, fill=tk.X, anchor="w")
        except tk.TclError:
            pass
        self._switch_pool_action_frame(mode)
        self.refresh_action_bar()
        self.render_rows()
        if mode == VIEW_SCREEN:
            self.set_sync_status(
                f"当前：选股结果 {len(self.candidate_codes())} 只 · "
                "「条件选股」重跑 · 「加入L」批量加进牛牛 L 组"
            )
            self.ensure_screen_metrics()
        else:
            self.set_sync_status(self.summary_status_text())

    def summary_status_text(self):
        """当前页状态栏总览（L 组 / ETF）。

        2026-11-18：L 组页只显示牛牛 L 组名单（不再混选股器的票），这里只报
        L 组只数与两个同步按钮 —— 不再提「候选/池子/加入L」那些选股页概念。
        2026-11-25：ETF 页只报本地镜像只数与「富途→软件」刷新入口。
        """
        if getattr(self, "view_mode", VIEW_L) == VIEW_ETF:
            in_etf = self.group_stocks(GROUP_ETF)
            return (
                f"当前：牛牛 ETF 组 {len(in_etf)} 只 · "
                "「富途→软件」刷新本地镜像（只读，不写回牛牛）"
            )
        in_l = self.group_stocks(GROUP_L)
        return (
            f"当前：牛牛 L 组 {len(in_l)} 只 · "
            "「富途→软件」拉名单 · 「软件→富途」写回（两边一致）"
        )

    def all_group_codes(self):
        """名单组代码（L + ETF，去重，含基准则原样保留）。

        🚨 2026-11-25：**只扩大跟踪/订阅范围**，不改变三层口径 ——
        `GROUP_KEYS` 仍只有 L（概念/精选/规则只跑 L），ETF 票进池子只为
        拿快照、算换手率和相对强度，绝不被当成选股候选或写回牛牛。
        """
        codes = []
        groups = getattr(self, "_groups", None) or {}
        for key in TRACKED_GROUP_KEYS:
            # 老测试夹具可能只造了 L 一组：ETF 缺席时按空表处理，别 KeyError
            state = groups.get(key) or {}
            codes.extend(state.get("stocks") or [])
        return list(dict.fromkeys(codes))

    def active_codes(self):
        """当前要拉快照/算指标的票 = 整个显示池（L 组 ∪ 选股池）。"""
        return self.pool_codes()

    def pool_codes(self):
        """显示池 = L 组 ∪ 选股池（去重，L 组顺序在前）。

        **合并单页后表格就渲染这个池子**：L 组的票即使不在选股结果里也照样显示，
        选股池里还没进 L 的票标成候选（第 6 列显示「L」）。
        """
        return list(dict.fromkeys(self.all_group_codes() + list(self.screen_stocks)))

    def display_codes(self):
        """表格/分栏用的成员池 = 显示池 − 红档票 − 当日剔除 − **隐藏**。

        红档（盘前换手率界面数字 < 1）**不在软件里显示**，也不进精选/分栏/计数。
        数据池仍是 `pool_codes()`（订阅、快照、指标照旧覆盖红档票），
        只在这一层做显示过滤 —— 否则红档票会连行情都不再拉，判红条件反而消失。

        「当日剔除」同样只滤这一层（2026-11-04）：删掉的票今天从主表/精选/
        龙头展开/其余/计数全部消失，但 `pool_codes()` / L 名单 / 选股池一律不动 ——
        换日清空名单即可自动恢复，写回也不会把名单成员弄丢。

        🚨 **隐藏（Del）比这彻底**（2026-11-05 用户口径「直接隐藏就好了」）：
        除了不显示，还要**不再拉行情 / 不占富途订阅额度 / 不算提醒基准 /
        不写回牛牛**。所以它过滤的是**数据层 `pool_codes()`**（订阅范围由它决定），
        而不只是显示层 —— 这与红档、当日剔除刻意不同（那两者必须留在数据层，
        否则红档条件失去依据、被剔的票也回不来）。

        隐藏名单**当天有效**（跨美东 04:00 自动作废）：盘前 L 组每天重建，
        昨天的隐藏不该污染今天。
        """
        pool = self.pool_codes()
        hidden = getattr(self, "_red_hidden", None)
        excluded = getattr(self, "day_excluded", None)
        # 隐藏票：从数据层就剔除 → 不显示、不订阅、不占额度、不写回
        feature_hidden = getattr(self, "featured_excluded", None)
        if feature_hidden:
            pool = [code for code in pool if code not in feature_hidden]
        if not hidden and not excluded:
            return pool
        return [
            code for code in pool
            if (not hidden or code not in hidden)
            and (not excluded or code not in excluded)
        ]

    def candidate_codes(self):
        """「符合选股器条件」的候选票 —— 精选评选 / 板块下钻的**唯一范围**。

        严格三层（2026-11-04 用户口径）：
          ① 候选 = 条件选股结果（`screen_stocks`）∩ 显示池（红档仍不显示）；
          ② 精选 = 候选里按「各板块最强 + RS ≥ +1%」进一步筛，
             再叠加 L 组全票（强制）、手动 pin；
          ③ 牛牛 L 组的票**只**享有「强制进精选」这一项权利：即使它不在选股结果里，
             也不参与板块最强竞选、不占龙头展开、不进表尾「其余 N 只」。

        `pool_codes()` / `display_codes()` **不变**：L 独有票仍要拉行情、算指标、
        在精选主表里显示，只是没有「候选」资格。别拿 `display_codes()` 当候选集 ——
        那会把 L 组里上一次选股遗留的票混进「板块最强」，挤掉真正符合条件的票。
        写回/订阅/红档判定也必须继续走数据层 `pool_codes()`，不能用本方法。
        """
        pool_set = set(self.display_codes())
        return [code for code in self.screen_stocks if code in pool_set]

    def recompute_red_hidden(self):
        """重算「红档不显示」集合（每次重建表格前跑一次）。

        三条护栏，任何一条命中就**一只都不隐藏**：
          1) 美东 09:30（开盘）前盘前量未成熟 —— 04:00~09:29 几乎所有票都像红档，
             真按红档隐藏会把整张表清空；
          2) 算出来要隐藏的票 = 池子里全部票（≥2 只）—— 明显是行情/字段异常；
          3) 数据不确凿（`pm_red_verdict` 四项互证只过不了其中一项）。
        """
        self._red_hidden = set()
        pool = self.pool_codes()
        if not pool:
            return
        allowed, _why = self.red_hide_allowed()
        if not allowed:
            return
        hidden = set()
        for code in pool:
            if code == BENCHMARK_CODE:
                continue
            confirmed, _reason, _rate, _display = pm_red_verdict(
                self.pool_rule_seed(code), self.get_pm_turnover_rate(code)
            )
            if confirmed:
                hidden.add(code)
        if len(hidden) >= 2 and len(hidden) == len([c for c in pool if c != BENCHMARK_CODE]):
            # 全员判红 → 行情没就绪，宁可全显示也不清表
            return
        self._red_hidden = hidden

    def red_hidden_count(self):
        return len(getattr(self, "_red_hidden", None) or ())

    def prune_stock_groups(self):
        """清理不在池子里的票的分类记录。

        判定集合必须是**数据池 `pool_codes()`**（不是 `display_codes()`）：
        显示层会临时滤掉红档票，拿它当判定集合会在每次隐藏时把票的概念记录
        整条删掉（2026-11-03 候选票概念被清空就是这一类坑）。
        """
        stock_set = set(self.pool_codes())
        stale = [code for code in self.stock_groups if code not in stock_set]
        for code in stale:
            self.stock_groups.pop(code, None)
        if stale:
            self.save_group_map()

    def in_group_pool(self, code):
        """是否在 L 组内（不含选股池候选）。"""
        return any(code in self._groups[key]["stocks"] for key in GROUP_KEYS)

    def in_pool(self, code):
        """是否在**可编辑显示池**内（L 组或选股池任一）。

        🚨 ETF 刻意**不在**这里：ETF 是只读镜像，不能被选中/隐藏/写回/规则判定。
        """
        if code in self.screen_stocks:
            return True
        return self.in_group_pool(code)

    def in_tracked_pool(self, code):
        """是否在**行情跟踪范围**内（L 组 + ETF 镜像 + 选股池）。

        2026-11-25 修「ETF 涨跌幅全 -」：快照/5M 结果原来用 `in_pool()` 过滤，
        ETF 票被整批丢掉（只有 QQQ 因为在 L 组里有数字）。行情链一律用本方法，
        `in_pool()` / `in_group_pool()` 保持只认可编辑组，规则与写回口径不变。
        """
        return code in self.screen_stocks or code in self.all_group_codes()

    def persist_stock_groups(self):
        self.prune_stock_groups()
        self.save_group_map()

    def group_title(self, group_id):
        if group_id is None:
            return UNCLASSIFIED_TITLE
        return self.group_titles.get(group_id) or group_id

    def section_header_title(self, group_id):
        title = self.group_title(group_id)
        if is_custom_group_id(group_id):
            return f"★ {title}"
        return title

    def known_custom_theme_ids(self):
        ids = {
            group_id for group_id in self.group_titles
            if is_custom_group_id(group_id)
        }
        ids.update(
            group for group in self.stock_groups.values()
            if is_custom_group_id(group)
        )
        return sorted(ids, key=lambda gid: (self.group_title(gid), gid))

    def known_user_concept_ids(self):
        """自定义概念栏（来自概念表），按显示名排序；可空栏保留。"""
        ids = {
            group_id for group_id in self.group_titles
            if is_user_group_id(group_id)
        }
        ids.update(
            group for group in self.stock_groups.values()
            if is_user_group_id(group)
        )
        return sorted(ids, key=lambda gid: (self.group_title(gid), gid))

    def remember_user_concept_title(self, group_id, title):
        if not is_user_group_id(group_id):
            return
        cleaned = sanitize_group_title(title) or group_id
        if self.group_titles.get(group_id) == cleaned:
            return
        self.group_titles[group_id] = cleaned
        save_group_titles(GROUP_TITLES_FILE, self.group_titles)

    def apply_stock_concepts_from_file(self, persist=True, quiet=False):
        """概念表是分类的唯一规则。
        - 命中 → 分配 / 更新到 USER.*
        - 未命中 → 若当前不是 THEME.* 则移出（回到未分类）
        - THEME.* 锁定不被覆盖
        返回变更只数（含新增 / 改名 / 移出）。
        """
        if not getattr(self, "concepts_available", True):
            # 概念表读不到时，内存里的表未必是空表；无论如何都不能拿它重排/落盘
            if not quiet and hasattr(self, "set_sync_status"):
                self.set_sync_status(
                    "概念表不可用（读取失败），本次未改动任何分类", error=True
                )
            return 0
        changed = 0
        titles_changed = False
        # 纠正历史大小写：USER.CRYPTO → USER.Crypto（与标题/概念表一致）
        title_by_fold = {}
        for group_id, title in self.group_titles.items():
            if is_user_group_id(group_id) and title:
                title_by_fold[title.casefold()] = group_id
        for code, group_id in list(self.stock_groups.items()):
            if not is_user_group_id(group_id):
                continue
            name = group_id.split(".", 1)[1]
            canonical = title_by_fold.get(name.casefold())
            if canonical and canonical != group_id:
                self.stock_groups[code] = canonical
                changed += 1
        for code, title in self.stock_concepts.items():
            if code not in self.display_codes():
                continue
            current = self.stock_groups.get(code)
            if is_custom_group_id(current):
                continue
            group_id = user_group_id_from_title(title)
            if group_id is None:
                continue
            if self.group_titles.get(group_id) != title:
                self.group_titles[group_id] = title
                titles_changed = True
            if current != group_id:
                self.stock_groups[code] = group_id
                changed += 1
        # 未在概念表里的票：移出（THEME.* 保留）
        for code in list(self.stock_groups.keys()):
            if code not in self.display_codes():
                continue
            if code in self.stock_concepts:
                continue
            current = self.stock_groups.get(code)
            if current is None:
                continue
            if is_custom_group_id(current):
                continue
            self.stock_groups.pop(code, None)
            changed += 1
        # 清掉概念表里已不存在的旧 USER.* 标题（如遗留 USER.算力 / USER.CRYPTO）
        active_user_ids = set()
        for title in self.stock_concepts.values():
            group_id = user_group_id_from_title(title)
            if group_id:
                active_user_ids.add(group_id)
        for group_id in self.stock_groups.values():
            if is_user_group_id(group_id):
                active_user_ids.add(group_id)
        for group_id in list(self.group_titles):
            if is_user_group_id(group_id) and group_id not in active_user_ids:
                self.group_titles.pop(group_id, None)
                titles_changed = True
        if titles_changed:
            save_group_titles(GROUP_TITLES_FILE, self.group_titles)
        if changed and persist:
            self.persist_stock_groups()
        if not quiet and hasattr(self, "set_sync_status"):
            if changed:
                self.set_sync_status(
                    f"已按概念表重排 {changed} 只（自建主题锁定未动）"
                )
            else:
                self.set_sync_status(
                    f"概念表已加载 {len(self.stock_concepts)} 条，无需变更"
                )
        return changed

    def reload_stock_concepts(self):
        """「应用概念表」：按概念表重排**名单组**（L），再刷新当前页。"""
        if self.closed or self.busy():
            return
        if not self.reload_concepts_from_file(quiet=False):
            return  # 读失败：保留原分类，不重排（否则会把分类清空并落盘）
        total = 0
        for key in GROUP_KEYS:
            total += self.apply_concepts_for_group(key)
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已按概念表重排两组共 {total} 只（自建主题锁定未动）"
        )

    def assign_from_stock_concept(self, code, group_key=None):
        """若概念表有该票，写入指定组的 USER 概念栏并返回 True（默认当前组）。"""
        group_key = group_key or self.group_key
        title = self.stock_concepts.get(code)
        if not title:
            return False
        group_id = user_group_id_from_title(title)
        if group_id is None:
            return False
        self.remember_user_concept_title(group_id, title)
        self._groups[group_key]["groups"][code] = group_id
        self.save_group_map(group_key)
        return True

    def s_section_members(self):
        """各板块成员（自建主题 + 自定义概念），不含「精选」与「未分类」。

        成员池 = **显示池**（L 组 ∪ 选股池）：候选票只要挂过概念，也会出现在对应分栏里。
        这里返回的是「全部分栏成员」，消费方（`featured_auto_codes` / `sector_buckets`）
        会各自再过一次 `candidate_codes()` —— 严格三层后 L 独有票不参与评选/下钻。
        """
        pool = self.display_codes()
        sections = []
        # 1. 自建主题 (仅取有票的主题)
        for group_id in self.known_custom_theme_ids():
            codes = [
                code for code in pool
                if self.stock_groups.get(code) == group_id
            ]
            if codes:
                sections.append((group_id, self.section_header_title(group_id), codes, True))
        # 2. 自定义概念 (仅取有票的概念)
        for group_id in self.known_user_concept_ids():
            codes = [
                code for code in pool
                if self.stock_groups.get(code) == group_id
            ]
            if codes:
                sections.append((group_id, self.section_header_title(group_id), codes, False))
        return sections

    def unclassified_codes(self):
        """表格「未分类」栏的成员 = 没挂任何主题/概念的票（QQQ 除外）。

        单一来源：`iter_s_sections()` 的末栏与 `featured_auto_codes()` 的评选
        都从这里取，避免两处判定口径分叉。
        """
        return [
            code for code in self.display_codes()
            if code not in self.stock_groups and code != BENCHMARK_CODE
        ]

    def sector_of(self, code):
        """这只票所属板块的**显示名**（概念表里的名字）；未分类返回 None。

        `stock_groups` 存的是 group_id（形如 `USER.AI芯片`），显示要转标题。
        """
        group_id = self.stock_groups.get(code)
        if not group_id:
            return None
        return self.group_title(group_id)

    def sector_counts(self, pool=None):
        """**候选池**里每个板块的票数 → {板块名: 数量}（一次性算好，供角标用）。

        扁平化后分栏没了，板块信息只剩这个小角标，所以数字要跟「能下钻看到的票」
        一致：只数候选票，L 组强制带进来的非候选票不占板块名额。

        `pool` 可选：本轮渲染已经取过候选池就传进来复用（性能）。
        """
        counts = {}
        for code in (self.candidate_codes() if pool is None else pool):
            title = self.sector_of(code)
            if title:
                counts[title] = counts.get(title, 0) + 1
        return counts

    def show_sector_hint(self, code):
        """鼠标划过股票名 → 状态栏显示所属板块与该板块在池内的票数。"""
        if getattr(self, "view_mode", VIEW_L) == VIEW_ETF:
            label = self.etf_label_for(code)
            detail = f" · {label}" if label else ""
            self.set_sync_status(f"{short_code(code)}{detail} · ETF 组只读镜像")
            return
        title = self.sector_of(code)
        if not title:
            self.set_sync_status(f"{short_code(code)} · 未分类（右键可指定板块）")
            return
        # 复用上一次渲染算好的板块信息：鼠标扫过表格时每次都重算整条精选链
        # 会让「划过一行」这种高频动作也带上一串排序/分桶（性能）。
        # 渲染轮次会刷新这两份缓存；没渲染过时退回现算。
        counts = getattr(self, "_render_sector_counts", None)
        count = (
            counts.get(title, 0) if counts is not None
            else self.sector_counts().get(title, 0)
        )
        hint = f"{short_code(code)} · {title}（候选 {count} 只）"
        leader_info = None
        try:
            leaders = getattr(self, "_render_leaders", None)
            if leaders is None:
                leaders = self.sector_leaders()
            leader_info = leaders.get(code)
        except Exception:
            leader_info = None
        if leader_info is not None:
            hidden = len(leader_info[2])
            expanded = self.is_sector_expanded(leader_info[0])
            hint += f" · 单击名字{'收起' if expanded else f'展开这 {hidden} 只'}"
        self.set_sync_status(hint)

    def featured_pin_codes(self):
        """手动加入「精选」的票（只保留当前仍在组内的），按相对强度降序（最强在前）。

        无相对强度（快照未就绪）的排在有数据之后，不硬凑数值。
        """
        codes = [code for code in self.featured_pins if code in self.display_codes()]

        def sort_key(code):
            value = self.get_entry_relative_strength(code)
            if value is None:
                return (1, 0.0)
            return (0, -value)

        codes.sort(key=sort_key)
        return codes

    def featured_auto_codes(self):
        """精选**自动票**：各板块涨幅最高的一只 + 强制名单（不含手动 pin / QQQ）。

        入选口径：相对强度（涨幅 − QQQ 涨幅），门槛 ≥ +FEATURED_MIN_RS。

        **两类来源**（2026-11-04 用户口径）：
          1. 各板块最强一只 —— 含「未分类」这一栏（选股出来的票大多没挂概念，
             旧写法整批排除，FISV（RS 11.84）那种强票永远进不了精选）；
          2. `FORCE_FEATURED_CODES`（SPCX + 七姐妹）—— 不受「板块最强」限制，
             自身 RS 达标就进；**不占板块名额**，所属板块仍照常选最强票。

        **评选范围只认 `candidate_codes()`**（2026-11-04 晚「严格三层」口径）：
        候选 = 条件选股结果 ∩ 显示池。L 组里不在选股结果里的票（AEHR/MRNA/TEM 之类）
        由 `featured_codes()` 无条件叠加进精选，但**不许在这里抢板块最强名额**，
        否则「精选 = 选股器结果的进一步筛选」就不成立了。

        返回顺序按相对强度降序，供「精选」栏与「精选自动补进 L 组」共用 ——
        别再各写一份评选逻辑。
        """
        candidate_set = set(self.candidate_codes())
        # 🚨 **排除必须发生在「评选板块最强」之前**（2026-11-05 用户口径：
        # 「删除应该只删除龙头股，该板块龙二应该是会替补上来」）。
        # 旧写法是「先按 RS 选出最强的一只 → 再把被隐藏的剔掉」→ 隐藏龙头后
        # 整个板块空掉，龙二根本没机会参选（实测：板块 RS9/RS5/RS2，隐藏 RS9
        # → 精选里一只都不剩）。
        # 正确做法：被隐藏的票**不参与竞选** → 次强票自然当选。
        excluded = set(getattr(self, "featured_excluded", ()) or ())
        excluded.update(getattr(self, "day_excluded", ()) or ())
        picked = []
        sections = self.s_section_members()
        for section_index, (_group_id, _title, codes, _is_theme) in enumerate(sections):
            best = None  # (value, index, code)
            for index, code in enumerate(codes):
                if code not in candidate_set:
                    continue
                if code in excluded:
                    continue
                value = self.get_entry_relative_strength(code)
                # 缺数据不参与；不足门槛的票不进精选
                if value is None:
                    continue
                # 只收涨幅够（相对强度 ≥ +门槛）的，取组内最强的一只
                if value < FEATURED_MIN_RS:
                    continue
                if best is None or value > best[0]:
                    best = (value, index, code)
            if best is not None:
                picked.append((best[0], section_index, best[2]))

        # 「未分类」当作最后一个板块：同样只取最强一只，门槛不变
        best = None
        for index, code in enumerate(self.unclassified_codes()):
            if code not in candidate_set:
                continue
            if code in excluded:
                continue
            value = self.get_entry_relative_strength(code)
            if value is None or value < FEATURED_MIN_RS:
                continue
            if best is None or value > best[0]:
                best = (value, index, code)
        if best is not None:
            picked.append((best[0], len(sections), best[2]))

        # 强制名单：跳过板块规则，但**仍须符合选股器条件**（只是不必当板块最强）。
        # 不在候选里、只靠 L 组带进来的七姐妹，由 featured_codes() 直接叠加，不走这里。
        for code in FORCE_FEATURED_CODES:
            if code not in candidate_set:
                continue
            if code in excluded:
                continue
            value = self.get_entry_relative_strength(code)
            if value is None or value < FEATURED_MIN_RS:
                continue
            picked.append((value, len(sections) + 1, code))

        picked.sort(key=lambda item: (-item[0], item[1]))
        # 同一只票可能既是板块最强又在强制名单里 → 去重，保留 RS 最高的那次出现
        chosen = list(dict.fromkeys(code for _, _, code in picked))
        # 兜底再滤一次（评选时已跳过，这里防的是上面没覆盖到的路径）
        if not excluded:
            return chosen
        return [code for code in chosen if code not in excluded]

    def featured_codes(self):
        """「精选」= 从选股器候选里筛出来的票 ∪ L 组全票 ∪ 手动 pin。

        严格三层（2026-11-04 晚用户口径）：
          · 候选层：`candidate_codes()` = 条件选股结果 ∩ 显示池；
          · 精选层：`featured_auto_codes()` 只在这层里按板块最强 + RS ≥ +1% 筛；
          · 强制层：牛牛 L 组**全票无条件**叠进来（不看 RS、不看是否过选股器），
            这是「L 组可以强制加入精选」的唯一通道。

        - 内容：自动票 + L 组全部成员 + 手动「加入精选」的票，去重后按当前排序键排序。
        - 于是「精选」既是你的关注池汇总，也是「待补进 L 的新票」入口：
          标准票在下一轮同步被 ADD 进 L 后不会消失（它同时是 L 成员）。
        - 红档票不显示（`display_codes()` 已滤掉），也就不会进精选。
        - QQQ 作为大盘基准，固定排在**本栏末尾**。
        """
        pool = list(self.display_codes())
        pool_set = set(pool)
        merged = []
        # 1) 符合精选标准的票（各板块涨幅最强的那只）
        merged.extend(self.featured_auto_codes())
        # 2) L 组全部成员 —— 「我 L 组的票要显示在精选里」
        merged.extend(
            code for code in self.group_stocks(GROUP_L)
            if code in pool_set and code != BENCHMARK_CODE
        )
        # 3) 手动「加入精选」的票（可能还没进 L 的候选）
        merged.extend(self.featured_pin_codes())
        # 最后一道闸门：按 Del 移到「其余」的票，不管靠哪条通道（自动票 / L 叠加 /
        # 手动 pin）都不许回精选。放在合并**之后**才挡得住「L 组全票无条件叠加」。
        excluded = set(getattr(self, "featured_excluded", ()) or ())
        merged = [
            code for code in dict.fromkeys(merged)
            if code in pool_set and code != BENCHMARK_CODE and code not in excluded
        ]
        # 空组（本地名单为空）不产出「只有 QQQ」的幽灵精选栏：
        # 旧写法无条件 + [QQQ]，导致空组同步/写回把 stocks 落盘成 [US.QQQ]。
        if not merged and not pool_set:
            return []
        ordered = self.sort_codes(merged, self.sort_key, self.sort_desc)
        # QQQ 只在**池子里本来就有它**时才拼到栏尾（避免经写回把基准票落进名单）
        if BENCHMARK_CODE not in pool_set:
            return ordered
        return list(dict.fromkeys(ordered + [BENCHMARK_CODE]))

    def visible_codes(self, featured=None):
        """精选视图的主表成员（已按当前排序键排好）。

        = L 组全部 + 各板块最强（RS ≥ 门槛）+ 强制名单 + 手动 pin（`featured_codes`）。
        红档票在 `display_codes()` 那层就滤掉了，这里不会再出现。
        「还没看到的票」不在这里 —— 它们靠展开龙头板块 / 表尾「其余 N 只」下钻。

        `featured` 可选：调用方这一轮已经算过 `featured_codes()` 时传进来复用，
        避免同一次渲染里重复算四遍精选（2026-11-04 性能）。
        """
        codes = list(self.featured_codes()) if featured is None else list(featured)
        return self.sort_codes(codes, self.sort_key, self.sort_desc)

    def sector_buckets(self):
        """**候选池**按板块分桶 → [(group_id, 标题, [codes])]，未分类固定最后。

        单一来源：展开下钻、表尾「其余 N 只」、`sector_leaders()` 都从这里取，
        别再各写一份「怎么分板块」。

        成员只取 `candidate_codes()`：L 组里不符合选股器条件的票不在任何桶里，
        因此既当不了龙头、也不会被摊进「其余 N 只」（2026-11-04 严格三层口径）。
        它们仍由 `featured_codes()` 单独叠进精选主表。
        """
        pool = list(self.candidate_codes())
        if not pool:
            return []
        pool_set = set(pool)
        buckets = []
        for group_id, title, codes, _is_theme in self.s_section_members():
            members = [code for code in codes if code in pool_set]
            if members:
                buckets.append((group_id, title, members))
        # 兜底：没被上面收走的票（没挂概念 / 分组 ID 已失效）全进「未分类」。
        # 用「已覆盖集合求差」而不是 `unclassified_codes()`，后者只认 stock_groups，
        # 会漏掉「有分组 ID 但不在 known_*_ids 里」这种半残状态。
        covered = {code for _gid, _title, codes in buckets for code in codes}
        leftover = [code for code in pool if code not in covered]
        if leftover:
            buckets.append((UNCLASSIFIED_GROUP_ID, UNCLASSIFIED_TITLE, leftover))
        return buckets

    def sector_leaders(self, shown=None, buckets=None):
        """可展开的龙头 → {龙头代码: (group_id, 标题, [同板块还没看到的候选票])}。

        用户口径（2026-11-04 晚）：**点龙头名字 = 摊出这个板块里其他符合选股器
        条件的个股**。所以这里只回答「点哪只能展开、展开后给什么」，不参与精选评选：
        - 成员只认候选池（严格三层：L 独有票不进桶、不当龙头）；
        - 展开内容 = 板块成员里**不在精选主表**的候选票 —— 已在主表的不再摊一遍
          （一只票只出现一次，2026-11-04 硬约束）；
        - 龙头优先取板块里 RS 最高的一只，**不设 `FEATURED_MIN_RS` 门槛** ——
          那是「进精选」的门槛，不是「能不能下钻」的门槛。盘前全不达标时也要能点开，
          否则整张表没有一只可点的龙头（2026-11-04 晚实测踩到）；
          若它自己不在精选主表（点不到），就退到主表里该板块 RS 最高的成员。
        - 板块里没有「还没看到」的票，或主表里根本没有该板块成员 → 不给龙头资格，
          那些票由表尾「其余 N 只」兜住。

        `shown` / `buckets` 可选：同一轮渲染里已算过就传进来复用（性能）。
        """
        shown = set(self.visible_codes()) if shown is None else set(shown)
        buckets = self.sector_buckets() if buckets is None else buckets

        def strength(code):
            # 龙头是**准入判定**（谁配当这个板块的代表）→ 用实时价，
            # 别用 5 分钟收盘价：盘中刚冲上来的票要立刻能当龙头，不能等 5 分钟。
            value = self.get_entry_relative_strength(code)
            return value if value is not None else float("-inf")

        leaders = {}
        excluded = set(getattr(self, "featured_excluded", ()) or ())
        excluded.update(getattr(self, "day_excluded", ()) or ())
        for group_id, title, codes in buckets:
            if not codes:
                continue
            # 被隐藏 / 当日剔除的票不该出现在任何地方（一只票只出现一次），
            # 也不该参与「板块最强」竞选 —— 否则隐藏龙头后，
            # 该板块的次强票要等下一轮才顶上来（实测：板块 RS9/RS5，隐藏 RS9 → 板块空掉）。
            alive = [code for code in codes if code not in excluded]
            if not alive:
                continue
            # 展开内容 = 板块成员里**不在精选主表**的候选票 —— 已在主表的不再摊一遍
            hidden = [code for code in alive if code not in shown]
            if not hidden:
                continue
            best = max(alive, key=strength)
            if best in shown:
                leader = best
            else:
                in_table = [code for code in alive if code in shown]
                if not in_table:
                    continue
                leader = max(in_table, key=strength)
            leaders[leader] = (group_id, title, hidden)
        return leaders

    def hidden_codes(self, shown=None, leaders=None):
        """**候选池**里既不在精选主表、也不能靠展开某个龙头看到的票。

        这些票没有任何入口 → 兜到表尾「其余 N 只」那一段（默认收起）。
        典型来源：整个板块在精选主表里没有代表（选不出可点的龙头），
        或板块里只有孤零零一只候选票且没进精选。注意「RS 没到 +1%」**不再**
        是没有龙头的原因 —— 下钻不设这个门槛（见 `sector_leaders`）。

        只扫候选池：L 组强制带进来、但不符合选股器条件的票不属于「其余」，
        它们要么已经在精选主表里，要么是被红档隐藏了（本来就不该冒出来）。

        2026-11-05：**隐藏（Del）的票不在这里** —— 隐藏 = 彻底消失（不显示、
        不占订阅额度），它已被 `display_codes()` 剔除，压根不在候选池里。
        旧写法会把隐藏票并进「其余」段，与「彻底隐藏」口径矛盾，已删。

        `shown` / `leaders` 可选：同一轮渲染里已算过就传进来复用（性能）。
        """
        shown = set(self.visible_codes()) if shown is None else set(shown)
        reachable = set(shown)
        if leaders is None:
            leaders = self.sector_leaders(shown=shown)
        for _gid, _title, hidden in leaders.values():
            reachable.update(hidden)
        return [
            code for code in self.candidate_codes()
            if code not in reachable
        ]

    def is_sector_expanded(self, group_id):
        return group_id in getattr(self, "expanded_sectors", set())

    def toggle_sector(self, group_id, _event=None):
        """点龙头的板块角标 → 就地展开/收起该板块还没看到的票。"""
        if not group_id:
            return "break" if _event is not None else None
        if self.is_sector_expanded(group_id):
            self.expanded_sectors.discard(group_id)
        else:
            self.expanded_sectors.add(group_id)
        self.render_rows()
        return "break" if _event is not None else None

    def toggle_rest(self, _event=None):
        """点表尾「其余 N 只」标题条 → 展开/收起没人认领的票。"""
        self.show_rest = not self.show_rest
        self.render_rows()
        return "break" if _event is not None else None

    def iter_s_sections(self):
        """表格分段（消费方：`render_rows` / `get_ordered` / 表头刷新）。

        **始终一段**：精选扁平表。展开的板块子行与表尾「其余 N 只」都在
        `render_rows()` 里按需插行，不在这里分段 —— 分段一变，`get_ordered()`
        拼出来的写回顺序就会跟着视图状态变（2026-11-04 踩过）。
        """
        codes = self.visible_codes()
        if codes:
            yield FEATURED_GROUP_ID, FEATURED_TITLE, codes

    def clear_selection(self, _event=None):
        if not self.selected_codes:
            return "break" if _event is not None else None
        self.selected_codes.clear()
        self.paint_selection()
        return "break" if _event is not None else None

    def paint_selection(self):
        if not self.is_pool_view():
            return
        for code, rows in self.rows.items():
            # 常亮（价格站上盘前高）优先于选中：名字格变绿是行情信号，不能被点一下盖掉。
            if self.alert_stand.get(code):
                bg, fg = ALERT_STAND_BG, ALERT_STAND_FG
            else:
                bg = self.SELECTED_BG if code in self.selected_codes else self.NORMAL_BG
                fg = self.TEXT_PRIMARY
            for row in rows:
                widget = row.get("code")
                if widget is None:
                    continue
                # 展开出来的板块子行保持浅一档的字色，否则选中一次就分不出从属关系了
                row_fg = self.TEXT_SECONDARY if row.get("child") else fg
                self._config_cell(widget, bg=bg, fg=row_fg)

    def on_code_click(self, event, code):
        if not self.is_pool_view() or code not in self.display_codes():
            return
        ctrl = bool(event.state & 0x0004)
        if ctrl:
            if code in self.selected_codes:
                self.selected_codes.discard(code)
            else:
                self.selected_codes.add(code)
        else:
            self.selected_codes = {code}
        self.paint_selection()
        count = len(self.selected_codes)
        if count:
            self.set_sync_status(
                f"已选 {count} 只 · 右键改主题/概念、移到{UNCLASSIFIED_TITLE}或加入精选"
            )

    def on_leader_click(self, event, code, group_id):
        """单击龙头名字 = **就地展开 / 收起它的板块**（2026-11-04 用户口径：只要单击）。

        单击原本是「选中」（`on_code_click`），右键批量改概念 / 加精选都靠它 ——
        所以这里不抢选中，只在选中之外附带一次展开。两个刻意的设计：
        - **Ctrl 多选时不展开**：展开会重建整表，打断连续多选，也容易误触；
        - **不再绑双击**：Tk 把双击的第二次按下派成 `<Double-Button-1>`，
          名字格没有这个绑定 → 双击的净效果就等于一次单击，不会「展开又收起」。
          但展开会重建整表，第二次按下其实落在**新控件**上，Tk 会重新判成普通
          `<Button-1>` → 下面用 `LEADER_CLICK_GUARD_SECONDS` 吞掉这一下。
        """
        self.on_code_click(event, code)
        if event.state & 0x0004:  # Ctrl = 多选，只选中、不动展开状态
            return "break"
        now = time.monotonic()
        last_group, last_at = getattr(self, "_last_leader_click", (None, 0.0))
        self._last_leader_click = (group_id, now)
        if last_group == group_id and now - last_at < LEADER_CLICK_GUARD_SECONDS:
            return "break"  # 同一次双击的第二下：只选中，别再翻一次展开状态
        self.toggle_sector(group_id)
        return "break"

    def on_code_right_click(self, event, code):
        if not self.is_pool_view() or code not in self.display_codes():
            return
        if code not in self.selected_codes:
            self.selected_codes = {code}
            self.paint_selection()
        self.show_group_menu(event)

    def show_group_menu(self, event):
        if not self.is_pool_view() or not self.selected_codes:
            return
        menu = tk.Menu(self.root, tearoff=0)
        selected = sorted(self.selected_codes)
        themes = self.known_custom_theme_ids()
        user_concepts = self.known_user_concept_ids()

        # 龙头：右键也该能展开/收起它的板块（角标只有十来像素，不好点）
        if len(selected) == 1:
            try:
                leader_info = self.sector_leaders().get(selected[0])
            except Exception:
                leader_info = None
            if leader_info is not None:
                group_id, sector_title, hidden = leader_info
                expanded = self.is_sector_expanded(group_id)
                menu.add_command(
                    label=f"{'收起' if expanded else '展开'}「{sector_title}」另 {len(hidden)} 只",
                    command=lambda gid=group_id: self.toggle_sector(gid),
                )
                menu.add_separator()

        menu.add_command(
            label=f"设置/新建概念并归类（{len(selected)}）…",
            command=self.create_or_set_concept_and_assign,
        )
        menu.add_separator()

        if user_concepts:
            for group in user_concepts:
                title = self.group_title(group)
                menu.add_command(
                    label=f"移到概念「{title}」（{len(selected)}）",
                    command=lambda value=group: self.assign_selected_to_group(value),
                )
            menu.add_separator()
        if themes:
            for group in themes:
                title = self.group_title(group)
                menu.add_command(
                    label=f"移到主题「{title}」·锁定（{len(selected)}）",
                    command=lambda value=group: self.assign_selected_to_group(value),
                )
            menu.add_separator()

        can_create = len(themes) < MAX_CUSTOM_THEMES
        menu.add_command(
            label=f"新建主题并移入（{len(selected)}）…",
            command=self.create_custom_theme_and_assign,
            state=tk.NORMAL if can_create else tk.DISABLED,
        )
        menu.add_command(
            label=f"移到{UNCLASSIFIED_TITLE}",
            command=lambda: self.assign_selected_to_group(None),
        )
        menu.add_separator()

        # 2026-11-19：L 组页末列由「清空 / 删 / L」换成催化剂后，行内「删 / L」
        # 按钮取消 —— 个股进出 L 组的能力改走右键，不能丢（Ctrl 多选可批量）。
        l_set = set(self.group_stocks(GROUP_L))
        l_in = [code for code in selected if code in l_set]
        l_out = [code for code in selected if code not in l_set]
        if l_in:
            menu.add_command(
                label=f"移出 L 组（删 · {len(l_in)}）· 牛牛一起移出",
                command=self.remove_selected_from_l,
            )
        if l_out:
            menu.add_command(
                label=f"加入 L 组（{len(l_out)}）· 牛牛一起加入",
                command=self.add_selected_to_l,
            )
        if l_in or l_out:
            menu.add_separator()

        pinned = [code for code in selected if code in self.visible_codes()]
        if pinned and len(pinned) == len(selected):
            menu.add_command(
                label=f"隐藏（{len(selected)}）· Del",
                command=self.remove_selected_from_featured,
            )
        else:
            menu.add_command(
                label=f"加入精选（{len(selected)}）",
                command=self.add_selected_to_featured,
            )
        menu.add_separator()
        menu.add_command(
            label=f"当日剔除（{len(selected)}）· 今天不再显示",
            command=self.exclude_selected_today,
        )
        if getattr(self, "day_excluded", None):
            menu.add_command(
                label=f"恢复今日剔除（{len(self.day_excluded)}）",
                command=self.restore_today,
            )
        if getattr(self, "featured_excluded", None):
            menu.add_command(
                label=f"恢复今日隐藏（{len(self.featured_excluded)}）",
                command=self.restore_hidden_today,
            )
        menu.add_command(label="清除选中", command=self.clear_selection)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def create_or_set_concept_and_assign(self):
        if not self.is_pool_view() or not self.selected_codes:
            return
        targets = [code for code in self.selected_codes if code in self.display_codes()]
        if not targets:
            self.set_sync_status("没有可设置概念的选中标的")
            return
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        initial = ""
        if len(targets) == 1:
            current_grp = self.stock_groups.get(targets[0])
            if current_grp and is_user_group_id(current_grp):
                initial = self.group_title(current_grp)
            elif targets[0] in self.stock_concepts:
                initial = self.stock_concepts.get(targets[0], "")
        try:
            result = simpledialog.askstring(
                "设置个股概念",
                f"为选中的 {len(targets)} 只股票设置概念名称：\n（将自动保存到 s_rank_stock_concepts.txt）",
                initialvalue=initial,
                parent=self.root,
            )
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if result is None:
            return
        title = sanitize_group_title(result)
        if not title:
            self.set_sync_status("概念名不能为空", error=True)
            return
        group_id = user_group_id_from_title(title)
        if group_id is None:
            self.set_sync_status("无效的概念名", error=True)
            return
        self.remember_user_concept_title(group_id, title)
        self.assign_selected_to_group(group_id)

    def assign_selected_to_group(self, group):
        if not self.is_pool_view():
            return
        targets = [code for code in self.selected_codes if code in self.display_codes()]
        if not targets:
            self.set_sync_status("没有可分组的选中标的")
            return
        if group is None:
            for code in targets:
                self.stock_groups.pop(code, None)
                self.stock_concepts.pop(code, None)
            update_stock_concepts_in_file(
                STOCK_CONCEPTS_FILE, {code: None for code in targets}
            )
            detail = f"已把 {len(targets)} 只移到{UNCLASSIFIED_TITLE}（已从概念表同步移除）"
        else:
            if not is_group_id(group):
                self.set_sync_status("无效分组", error=True)
                return
            title = self.group_title(group)
            for code in targets:
                self.stock_groups[code] = group
            if is_user_group_id(group):
                for code in targets:
                    self.stock_concepts[code] = title
                update_stock_concepts_in_file(
                    STOCK_CONCEPTS_FILE, {code: title for code in targets}
                )
                detail = f"已把 {len(targets)} 只归入概念「{title}」（已同步写入概念表）"
            elif is_custom_group_id(group):
                detail = f"已把 {len(targets)} 只锁定到主题「{title}」"
            else:
                detail = f"已把 {len(targets)} 只分组到「{title}」"
        self.persist_stock_groups()
        self.selected_codes.clear()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(detail)

    # ---------- 精选 ⇄ 其余：按钮 / Del 人工分拣（2026-11-05） ----------

    def _featured_excluded_set(self):
        """取「隐藏」名单；用 App.__new__ 手工造的测试实例也能安全写。"""
        value = getattr(self, "featured_excluded", None)
        if value is None:
            value = set()
            self.featured_excluded = value
        return value

    def move_selected_to_rest(self, _event=None):
        """Del：**彻底隐藏**选中的精选票（今天不再盯它）。

        用户口径（2026-11-05）：「直接隐藏就好了，隐藏只要保持一天」。
        彻底 = 四件事一起做：
          ① 不再显示（从显示池剔除 → 主表/精选/龙头/其余/计数全都没有它）；
          ② 不再拉行情、**不再占富途正股订阅额度**（那只有 100 个名额，白占会挤掉别的票）；
          ③ 不写回牛牛（它仍在牛牛 L 组里，只是不参与名次重排）；
          ④ **当天有效** —— 换日（美东 04:00）名单自动作废，恢复显示。

        精选每轮由「板块最强 + L 组全票 + 手动 pin」重算，光从主表挪走下一轮
        就会被自动拉回 —— 所以必须写进 `featured_excluded`（四层统一闸门）。
        """
        if not self.is_pool_view():
            return "break" if _event is not None else None
        # 🚨 2026-11-05 用户口径「展开后的票也可以 del 隐藏」：
        # 旧写法用 `visible_codes()`（= **只有主表**）过滤 → 子行（龙头下钻里
        # 摊出来的票）按 Del 没反应，提示「先单击选中要隐藏的票」但怎么点都不行。
        # 正确范围 = **当前表格里看得见的任何一行**：
        #   · 主表（精选扁平）
        #   · 展开的龙头子行（`└ ` 开头那些）
        #   · 表尾「其余 N 只」段里的票
        # `self.rows` 装的正是所有已渲染的行 → 直接用它当"可见集合"。
        # 用 getattr 兜底：手工造的测试夹具（App.__new__）没有 rows。
        rows = getattr(self, "rows", None)
        shown = set(rows.keys()) if rows else set()
        # 兜底：万一 rows 还没建好（极早期），退回主表
        if not shown:
            shown = set(self.visible_codes())
        targets = [
            code for code in self.selected_codes
            if code in shown and code != BENCHMARK_CODE
        ]
        if not targets:
            self.set_sync_status("先单击选中要隐藏的票，再按 Del（Ctrl 可多选）")
            return "break" if _event is not None else None
        excluded = self._featured_excluded_set()
        excluded.update(targets)
        # 手动 pin 也清掉，避免「加入精选」的旧记录把票拉回来
        pins = [code for code in self.featured_pins if code not in excluded]
        if pins != self.featured_pins:
            self.featured_pins = pins
            self.persist_featured_pins()
        self.persist_featured_excluded()
        self.selected_codes.clear()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已隐藏 {len(targets)} 只：{format_code_list(targets)}"
            " · 今天不再显示、不再占订阅额度、不写回牛牛"
            " · 明天自动恢复（美东 04:00）· 恢复：右键「加入精选」或点「L 入精选」"
        )
        return "break" if _event is not None else None

    def on_delete_key(self, event):
        """Del 键入口：输入框 / 弹窗里按 Del 不拦截（改价时不能吞掉删字符）。
        表格里选中票按 Del = 隐藏（选股/L组视图一致）。
        """
        if getattr(self, "closed", False):
            return None
        try:
            focus = self.root.focus_get()
            # 没有焦点也是正常的（刚开程序、只点过表格 Label）：此时显然不在
            # 输入框里，Del 应该照常生效。旧写法在这里 return None，会让 Del 失灵。
            if focus is not None:
                cls = str(focus.winfo_class()).lower()
                if any(token in cls for token in ("entry", "text", "spin", "combo")):
                    return None
                if focus.winfo_toplevel() is not self.root:
                    return None
        except (tk.TclError, AttributeError):
            return None
        return self.move_selected_to_rest(event)

    def add_l_to_featured(self):
        """按钮「L 入精选」：撤销 L 组成员的「隐藏」记录，把它们拉回精选。

        以**本地 L 名单**为准，不连牛牛、不写牛牛；要拿牛牛最新名单先点「同步 L」。
        L 票本来就无条件进精选，所以这个按钮的实质是「把被 Del 隐藏的 L 票要回来」，
        并补一条手动 pin 作为「我确认它进精选」的显式记录。

        🚨 用**数据层** `pool_codes()` 过滤（不是 `display_codes()`）：隐藏的票
        已从显示池剔除，用显示池就永远恢复不了 —— 这个按钮正是唯一的恢复入口。
        """
        if not self.is_pool_view():
            return
        pool_set = set(self.pool_codes())
        targets = [
            code for code in self.group_stocks(GROUP_L)
            if code in pool_set and code != BENCHMARK_CODE
        ]
        excluded = self._featured_excluded_set()
        recovered = [code for code in targets if code in excluded]
        for code in recovered:
            excluded.discard(code)
        pins = list(self.featured_pins)
        added = [code for code in targets if code not in pins]
        pins.extend(added)
        if pins != self.featured_pins:
            self.featured_pins = pins
            self.persist_featured_pins()
        if recovered:
            self.persist_featured_excluded()
        if not recovered and not added:
            self.set_sync_status(
                f"L 组 {len(targets)} 只已在精选，无需变更 · 未改动牛牛 L 组"
            )
            return
        self.selected_codes.clear()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已把 L 组 {len(targets)} 只加入精选"
            f"（恢复隐藏 {len(recovered)} 只）· 未改动牛牛 L 组"
        )

    # ---------- 「精选」栏手动加入（右键菜单入口） ----------

    def persist_featured_pins(self):
        self.save_group_pins()

    def prune_featured_pins(self):
        """把手动加入精选的名单收敛到当前组内（票被删后不留残留）。"""
        kept = [code for code in self.featured_pins if code in self.display_codes()]
        if kept == self.featured_pins:
            return False
        self.featured_pins = kept
        self.persist_featured_pins()
        return True

    def add_selected_to_featured(self):
        """把选中的票加入「精选」栏（排在自动票之后、QQQ 之前）。"""
        if not self.is_pool_view():
            return
        # 隐藏的票已从 `display_codes()` 剔除（彻底隐藏）→ 恢复时必须用**数据层**
        # `pool_codes()` 过滤，否则被隐藏的票根本不在候选里、永远恢复不了。
        pool_set = set(self.pool_codes())
        targets = [
            code for code in self.selected_codes
            if code in pool_set and code != BENCHMARK_CODE
        ]
        if not targets:
            self.set_sync_status("没有可加入精选的选中标的")
            return
        # 被隐藏的票要能回来：光加 pin 不够，必须同时撤掉「隐藏」记录，
        # 否则 featured_codes() 最后一道闸门仍然会把它挡在精选外面。
        excluded = self._featured_excluded_set()
        recovered = [code for code in targets if code in excluded]
        added = [code for code in targets if code not in self.featured_pins]
        if not added and not recovered:
            self.set_sync_status("选中标的已在精选栏")
            return
        if recovered:
            for code in recovered:
                excluded.discard(code)
            self.persist_featured_excluded()
        if added:
            self.featured_pins.extend(added)
            self.persist_featured_pins()
        self.render_rows()
        self.refresh_action_bar()
        self.schedule_push_sort()
        if recovered:
            moved = list(dict.fromkeys(recovered + added))
            self.set_sync_status(
                f"已从「其余」移回精选 {len(moved)} 只：{format_code_list(moved)}"
            )
        else:
            self.set_sync_status(
                f"已加入精选 {len(added)} 只：{format_code_list(added)}（精选栏内、QQQ 之前）"
            )

    def remove_selected_from_featured(self):
        """右键「隐藏」= 与 Del 完全同一个动作（彻底隐藏，当天有效）。

        旧实现只清手动 pin，对靠 L 组叠加 / 板块最强自动进精选的票完全无效
        （清完下一轮又被算回来）。现在统一委托给 `move_selected_to_rest()`，
        任何精选票都能隐藏，且不再顺带写回牛牛排序。
        """
        return self.move_selected_to_rest()

    def create_custom_theme_and_assign(self):
        if not self.is_pool_view() or not self.selected_codes:
            return
        if len(self.known_custom_theme_ids()) >= MAX_CUSTOM_THEMES:
            self.set_sync_status(f"自建主题最多 {MAX_CUSTOM_THEMES} 个", error=True)
            return
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        try:
            result = simpledialog.askstring(
                "新建主题",
                "主题名（进栏即锁定，自动分类不再覆盖）",
                parent=self.root,
            )
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if result is None:
            return
        title = sanitize_group_title(result)
        if not title:
            self.set_sync_status("主题名不能为空", error=True)
            return
        existing = set(self.known_custom_theme_ids()) | {
            gid for gid in self.group_titles if is_custom_group_id(gid)
        }
        group_id = allocate_custom_theme_id(existing)
        if group_id is None:
            self.set_sync_status("无法分配主题 ID", error=True)
            return
        self.group_titles[group_id] = title
        save_group_titles(GROUP_TITLES_FILE, self.group_titles)
        self.assign_selected_to_group(group_id)

    def show_group_title_menu(self, event, group_id):
        if not is_group_id(group_id):
            return
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(
            label="改显示名",
            command=lambda: self.rename_group(group_id),
        )
        if is_custom_group_id(group_id):
            menu.add_command(
                label=f"删除主题（票回{UNCLASSIFIED_TITLE}）",
                command=lambda: self.delete_custom_theme(group_id),
            )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def delete_custom_theme(self, group_id):
        if self.closed or not is_custom_group_id(group_id):
            return
        title = self.group_title(group_id)
        moved = 0
        for code, group in list(self.stock_groups.items()):
            if group == group_id:
                self.stock_groups.pop(code, None)
                moved += 1
        self.group_titles.pop(group_id, None)
        save_group_titles(GROUP_TITLES_FILE, self.group_titles)
        self.persist_stock_groups()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已删除主题「{title}」" + (f"，{moved} 只回到{UNCLASSIFIED_TITLE}" if moved else "")
        )

    def rename_group(self, group_id, reset=False):
        if self.closed or not is_group_id(group_id):
            return
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        prompt = (
            "输入主题名（锁定栏）"
            if is_custom_group_id(group_id)
            else "输入概念名称（将同步更新概念表）"
        )
        dialog_title = "主题名" if is_custom_group_id(group_id) else "概念名称"
        try:
            result = simpledialog.askstring(
                dialog_title,
                prompt,
                initialvalue=self.group_title(group_id),
                parent=self.root,
            )
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if result is None:
            return
        title = sanitize_group_title(result)
        if not title:
            # 空名/纯符号：拒绝。旧写法回退成 group_id（如 "USER.算力"），
            # 再经 user_group_id_from_title 生成 "USER.USER.算力" 叠帽名，
            # 概念表里也会多出一行同名错名（2026-10-25 审查 中危④）。
            self.set_sync_status("名称不能为空，已保持原样")
            return
        if title == self.group_title(group_id):
            return
        if is_user_group_id(group_id):
            new_group_id = user_group_id_from_title(title)
            if new_group_id and new_group_id != group_id:
                affected = [code for code, gid in self.stock_groups.items() if gid == group_id]
                for code in affected:
                    self.stock_groups[code] = new_group_id
                    self.stock_concepts[code] = title
                update_stock_concepts_in_file(STOCK_CONCEPTS_FILE, {code: title for code in affected})
                self.group_titles.pop(group_id, None)
                self.group_titles[new_group_id] = title
                self.persist_stock_groups()
            else:
                self.group_titles[group_id] = title
        else:
            self.group_titles[group_id] = title
        save_group_titles(GROUP_TITLES_FILE, self.group_titles)
        self.render_rows()
        self.refresh_action_bar()
        kind = "主题" if is_custom_group_id(group_id) else "概念栏"
        self.set_sync_status(f"{kind}已改名为「{title}」（已同步概念表）")

    def refresh_action_bar(self):
        """按 busy 状态刷新按钮的文案与可用性。

        按钮**按视图分开**了 —— 选股页 / L组页各用各自的 frame
        （由 `_switch_pool_action_frame()` 整块切换）。这里只管 state/text。
        """
        if not hasattr(self, "push_futu_button"):
            return
        busy = self.busy()
        try:
            for button, text in (
                (getattr(self, "sync_button", None), "富途→软件"),
                (getattr(self, "push_futu_button", None), "软件→富途"),
                (getattr(self, "clear_local_button", None), "清空"),
                (getattr(self, "lqual_button", None), "剔不达标"),
                (getattr(self, "etf_sync_button", None), "富途→软件"),
                (getattr(self, "screen_button", None), "条件选股"),
                (getattr(self, "add_l_button", None), "加入L"),
                (getattr(self, "add_stock_button", None), "+ 加票"),
            ):
                if button is None:
                    continue
                button.config(
                    state=tk.DISABLED if busy else tk.NORMAL,
                    text=text,
                    cursor="arrow" if busy else "hand2",
                )
            if hasattr(self, "table_panel"):
                self.table_panel.config(
                    # 不写「点表头排序」：表头上的 ↓ 本身就是提示，而且窄窗下
                    # 三段文案会顶到面板右边框被裁掉
                    text=(
                        "选股结果 · 条件选股 + 加入L "
                        if getattr(self, "view_mode", VIEW_L) == VIEW_SCREEN
                        else (
                            "ETF组（牛牛 ETF 组镜像）· 只读，点「富途→软件」刷新"
                            if getattr(self, "view_mode", VIEW_L) == VIEW_ETF
                            else "L组（精选 + 板块下钻）· 富途与软件双向同步"
                        )
                    )
                )
        except tk.TclError as error:
            print(f"刷新操作栏失败：{error}")

    def restore_window_geometry(self, default_geometry):
        geometry = default_geometry
        try:
            lines = read_text_lines(WINDOW_GEOMETRY_FILE) or []
            saved = lines[0].strip() if lines else ""
            match = re.fullmatch(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", saved)
            if match:
                saved_width, saved_height, x_pos, y_pos = match.groups()
                screen_w = self.root.winfo_screenwidth()
                screen_h = self.root.winfo_screenheight()
                # 宽度按保存值走，只兜到 MIN_WINDOW_WIDTH（2026-11-03 用户要「原来的长宽」，
                # 官方原值就是 390；旧写法会把 390 抬到 620/820，看着像被强行拉宽）。
                width = max(MIN_WINDOW_WIDTH, int(saved_width))
                width = min(width, screen_w)
                height = max(520, min(int(saved_height), screen_h))
                x = int(x_pos)
                y = int(y_pos)
                # 多屏环境变化后，旧坐标可能落在所有屏幕之外 → 窗口「看不见但活着」。
                # 把标题栏拉回主屏可见区域（2026-10-25 审查 轻微⑤）。
                x = max(0, min(x, screen_w - 80))
                y = max(0, min(y, screen_h - 80))
                geometry = f"{width}x{height}{x:+d}{y:+d}"
        except (ValueError, IndexError):
            pass
        self.root.geometry(geometry)

    def schedule_window_geometry_save(self, event=None):
        if self.closed or (event is not None and event.widget is not self.root):
            return
        if self.geometry_save_job is not None:
            try:
                self.root.after_cancel(self.geometry_save_job)
            except tk.TclError:
                pass
        self.geometry_save_job = self.root.after(500, self.save_window_geometry)

    def save_window_geometry(self):
        self.geometry_save_job = None
        if self.closed:
            return
        try:
            self.root.update_idletasks()
            atomic_write_text(WINDOW_GEOMETRY_FILE, self.root.geometry())
        except tk.TclError as error:
            print(f"保存窗口位置失败：{error}")

    def find_scroll_canvas(self, widget):
        current = widget
        while current is not None:
            canvas = getattr(current, "_scroll_canvas", None)
            if canvas is not None:
                return canvas
            current = getattr(current, "master", None)
        return None

    def on_table_mousewheel(self, event):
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
            units = -int(delta / 120) * 3
            if units == 0:
                units = -1 if delta > 0 else 1
        canvas.yview_scroll(units, "units")
        # 分批渲染未结束时用户主动滚轮：记一笔，渲染收尾就不再把表格拽回旧位置
        # （2026-10-25 审查 轻微⑥：重建期间的滚动被最后的 moveto 冲掉，像滚不动）
        if getattr(self, "_render_in_progress", False):
            self._render_user_scrolled = True
        return "break"

    def set_sync_status(self, text, error=False):
        if self.closed or not hasattr(self, "sync_status_label"):
            return
        try:
            self.sync_status_label.config(
                text=text,
                fg=self.ERROR_FG if error else self.TEXT_SECONDARY,
            )
        except tk.TclError:
            pass

    def report_background_error(self, context, message, to_status=True):
        """后台任务失败 → 控制台 + s_rank_errors.log + 状态栏（同一错误限频提示）。

        旧实现只在控制台 print：OpenD 掉线后剔红/5M/广度会静默失效，
        界面看起来一切正常，用户根本不知道数据已经停了。
        """
        text = str(message)
        line = f"[{eastern_now():%Y-%m-%d %H:%M:%S} ET] {context}：{text}"
        print(line)
        # 写文件也走同一套限频：旧实现只限状态栏，节假日/周末广度失败时
        # 每 30s 一条，一天能刷出上万行，真正有用的报错被淹掉。
        now = time.monotonic()
        last = self._bg_error_notice.get(context)
        fresh = last is not None and now - last < BG_ERROR_NOTICE_SECONDS
        if not fresh:
            try:
                with ERROR_LOG_FILE.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except OSError:
                pass
        if not to_status or self.closed:
            return
        if fresh:
            return
        self._bg_error_notice[context] = now
        self.set_sync_status(f"{context}：{text}", error=True)

    # ---------- 「精选」栏变化提示（页头常驻小标，点一下清除） ----------
    def show_featured_alert(self, added, removed, leader_parts=None):
        """页头显示精选栏变化：进/出票，或仅顺序调整。

        `leader_parts`（可选）：**新龙头**提示片段，放在最前面（更重要）。
        两个提示共用同一条提示条 → 必须合并渲染，否则后写的会盖掉先写的。
        """
        if self.closed or not hasattr(self, "featured_alert_frame"):
            return
        # 时间统一用美东时间（ET），带秒更精确
        et = eastern_now().strftime("%H:%M:%S")
        parts = []
        # 🔔 新龙头优先（用户最想知道的）
        if leader_parts:
            parts.extend(leader_parts)
        if added or removed:
            parts.append((f"精选变化 {et}", self.ALERT_TIME_FG))
            if added:
                text = "+" + " +".join(short_code(code) for code in added[:4])
                if len(added) > 4:
                    text += f" 等{len(added)}只"
                parts.append((text, self.ALERT_ADD_FG))
            if removed:
                text = "−" + " −".join(short_code(code) for code in removed[:4])
                if len(removed) > 4:
                    text += f" 等{len(removed)}只"
                parts.append((text, self.ALERT_DEL_FG))
        elif not parts:
            # 仅顺序调整
            parts.append((f"精选变化 {et}", self.ALERT_TIME_FG))
            parts.append(("顺序调整", self.ALERT_NEUTRAL_FG))
        try:
            self._render_alert_parts(parts)
            self.featured_alert_frame.pack(
                fill=tk.X, padx=8, pady=(0, 2), before=self.header_sep
            )
        except tk.TclError:
            pass

    def _render_alert_parts(self, parts):
        """在提示条 Frame 内渲染分段彩色文字（按需建 Label，多余的就地隐藏）。"""
        while len(self._alert_parts) < len(parts):
            lbl = tk.Label(
                self.featured_alert_frame,
                text="",
                bg=self.ALERT_BG,
                font=FONT_AUX_BOLD,
                cursor="hand2",
            )
            lbl.pack(side=tk.LEFT, padx=(0, 8))
            lbl.bind("<Button-1>", lambda _e: self.hide_featured_alert())
            self._alert_parts.append(lbl)
        for i, lbl in enumerate(self._alert_parts):
            if i < len(parts):
                text, color = parts[i]
                lbl.config(text=text, fg=color)
                if not lbl.winfo_ismapped():
                    lbl.pack(side=tk.LEFT, padx=(0, 8))
            else:
                lbl.pack_forget()

    def hide_featured_alert(self):
        if self.closed or not hasattr(self, "featured_alert_frame"):
            return
        try:
            self.featured_alert_frame.pack_forget()
        except tk.TclError:
            pass

    def check_featured_change(self, leader_parts=None):
        """行情驱动重排前调用：精选栏有变化则页头提示（仅名单页）。

        `leader_parts`（可选）：新龙头提示片段，与精选变化**合并**到同一条提示条。
        """
        if self.closed or not self.is_pool_view():
            return
        try:
            current = tuple(self.featured_codes())
        except Exception:
            return
        previous = self._featured_snapshot
        # 首次 / 尚无有效数据（只有基准）→ 只记录基线，不提示（避免开盘把整栏当"新变化"）
        if previous is None or all(code == BENCHMARK_CODE for code in previous):
            self._featured_snapshot = current
            if leader_parts:
                self.show_featured_alert([], [], leader_parts)
            return
        if current == previous:
            if leader_parts:
                self.show_featured_alert([], [], leader_parts)
            return
        added = [code for code in current if code not in previous]
        removed = [code for code in previous if code not in current]
        self._featured_snapshot = current
        if not added and not removed and not leader_parts:
            # 只是栏内顺序变了（默认按换手率排序后这很常见）：不算「精选变化」，不打扰
            return
        self.show_featured_alert(added, removed, leader_parts)

    def check_leader_change(self, leaders=None):
        """🔔 **新龙头进场提示**（2026-11-05 用户口径「有新的龙头进来了会有提示吗」）。

        精选每轮重算：某只票盘中冲过 RS +1% 门槛 → 变成它板块的最强票 →
        就成了**新龙头**（能点开、能看到该板块其他候选股）。这个变化此前
        **没有任何提示**，用户只能自己扫表发现。

        这里对比上一轮的龙头集合，**只在集合真的变大时报**（有票新当上龙头），
        并且只说具体代码 + 板块名 —— 避免每 30 秒刷屏。

        返回提示片段（交给 `check_featured_change` 合并渲染），
        `leaders` 可选：同一轮渲染已经算过就传进来复用（性能）。
        """
        if self.closed or not self.is_pool_view():
            return None
        try:
            if leaders is None:
                leaders = self.sector_leaders()
            current = {
                code: (info[0], info[1]) for code, info in leaders.items()
            }
        except Exception:
            return None
        previous = getattr(self, "_leader_snapshot", None)
        self._leader_snapshot = current
        if previous is None:
            # 首次：只记基线，不提示（否则开程序就报一串）
            return None
        # 只报「新当上龙头」的（集合变大）；轮换（旧的掉了、新的顶上）也算变化
        new_leaders = [code for code in current if code not in previous]
        if not new_leaders:
            return None

        # 按 RS 从强到弱排，强的先报
        def strength_of(code):
            try:
                value = self.get_entry_relative_strength(code)
            except Exception:
                value = None
            return value if value is not None else float("-inf")

        new_leaders.sort(key=strength_of, reverse=True)
        details = []
        for code in new_leaders[:4]:
            _gid, title = current[code]
            details.append(f"{short_code(code)}（{title}）")
        text = " + ".join(details)
        if len(new_leaders) > 4:
            text += f" 等{len(new_leaders)}只"
        et = eastern_now().strftime("%H:%M:%S")
        return [
            (f"新龙头 {et}", self.ALERT_TIME_FG),
            (text, self.ALERT_ADD_FG),
        ]



    def refresh_count(self, shown_count=None, rest_count=None, pool=None, candidate=None):
        """页头计数（扁平化后：先报**当前视图实际行数**，再报池子总数）。

        旧写法第一个数字是池子总量（如 63），但精选视图只画 24 行 —— 用户数行数
        对不上会以为丢票。现在写成「精选24/63」：前半是正在看的，后半是池子总量。

        严格三层后额外报「候选N」：分母 63 是软件跟踪的全部票（含 L 组强制带进来的
        非候选票），候选 60 才是真正符合选股器条件的票。三个数字各司其职，别合并。

        `shown_count` / `rest_count` / `pool` / `candidate` 可选：渲染轮次里已算过就复用，
        否则各自再算一遍精选/龙头/其余（性能）。
        """
        if self.closed or not hasattr(self, "count_label"):
            return
        try:
            pool = list(self.display_codes()) if pool is None else list(pool)
            candidate = (
                list(self.candidate_codes()) if candidate is None else list(candidate)
            )
            candidate_set = set(candidate)
            total = len(pool)
            # 页头计数必须跟当前页的数据源一致（2026-11-25 修）：
            # 定时刷新的 `refresh_count()` 不带 shown_count，旧写法一律用
            # visible_codes()（含红档/隐藏过滤）→ L/ETF 页「一比一显示」的
            # 数字会被过滤后的票数顶掉（ETF1/2）。L/ETF 走各自零过滤名单。
            mode_now = getattr(self, "view_mode", VIEW_L)
            if shown_count is not None:
                shown = shown_count
            elif mode_now == VIEW_ETF:
                shown = len(self.etf_group_display_codes())
            elif mode_now == VIEW_L:
                shown = len(self.l_group_display_codes())
            else:
                shown = len(self.visible_codes())
            l_set = set(self.group_stocks(GROUP_L))
            in_l = sum(1 for code in pool if code in l_set)
            # 板块数 = 候选池内实际用到的分类数（L 独有票不占板块名额）
            sectors = len({
                gid for code, gid in self.stock_groups.items()
                if code in candidate_set and is_user_group_id(gid)
            })
            # QQQ 归「精选」不属未分类，统计时排除，保持与表格显示一致
            ungrouped = sum(
                1 for code in candidate
                if code not in self.stock_groups and code != BENCHMARK_CODE
            )
            mode = getattr(self, "view_mode", VIEW_L)
            l_group_view = mode == VIEW_L
            if mode == VIEW_ETF:
                # 2026-11-25：ETF 页只读镜像，页头只报 ETF 行数（不混候选/L 概念）
                parts = [f"ETF{shown}/{len(self.group_stocks(GROUP_ETF))}"]
            elif l_group_view:
                # 2026-11-18：L 组页 = 纯牛牛 L 组名单扁平表，不再有「精选/候选/
                # 板块」概念，页头只报 L 组行数（shown=表格可见，total=L 组名单总数）
                parts = [f"L组{shown}/{total}"]
            else:
                parts = [f"选股{shown}/{total}", f"候选{len(candidate)}", f"L{in_l}"]
            # 2026-11-19：L 组页一比一显示牛牛名单、零过滤 → 这些「隐藏 N」提示
            # 只在选股页有意义（L / ETF 页票都在表里，报隐藏只会误导）。
            if mode == VIEW_SCREEN:
                hidden = self.red_hidden_count()
                if hidden:
                    parts.append(f"红档隐藏{hidden}")
                excluded = len(getattr(self, "day_excluded", ()) or ())
                if excluded:
                    parts.append(f"今日剔除{excluded}（右键恢复）")
                hidden_count = len(getattr(self, "featured_excluded", ()) or ())
                if hidden_count:
                    parts.append(f"隐藏{hidden_count}（右键恢复）")
                if sectors:
                    parts.append(f"板块{sectors}")
                if ungrouped:
                    parts.append(f"无板块{ungrouped}")
                # 「其余 N」= 表尾可展开兜底段（L 组页已无此段）
                try:
                    rest = len(self.hidden_codes()) if rest_count is None else rest_count
                except Exception:
                    rest = 0
                if rest:
                    parts.append(f"其余{rest}")
            self.count_label.config(text=" · ".join(parts))
        except tk.TclError:
            pass

    def paint_header_status(self):
        if self.closed or not hasattr(self, "kline_status_label"):
            return
        qqq_pct = self.get_change_vs_prev_close_pct(BENCHMARK_CODE)
        qqq_text = f"{qqq_pct:+.2f}%" if qqq_pct is not None else "-"
        if self.ui_5m_boundary is None:
            text = f"5M --:-- · QQQ {qqq_text}"
            color = self.TEXT_MUTED
        else:
            text = f"5M {self.ui_5m_boundary:%H:%M} · QQQ {qqq_text}"
            color = self.ACCENT_BLUE
        try:
            self.kline_status_label.config(text=text, fg=color)
        except tk.TclError:
            pass

    def note_5m_boundary(self, boundary):
        if boundary is None:
            return
        if self.ui_5m_boundary is None or boundary >= self.ui_5m_boundary:
            self.ui_5m_boundary = boundary
        self.paint_header_status()

    def paint_breadth(self, up=None, down=None, pending_text=None):
        """刷新市场广度：全美股「上涨家数 ÷ 下跌家数」的比值。

        颜色沿用本程序惯例：涨多=绿（比值>1）、跌多=红（比值<1）、持平=黄。
        """
        if self.closed or not hasattr(self, "breadth_label"):
            return
        if pending_text is not None:
            text, color = pending_text, self.TEXT_MUTED
        elif up is None or down is None:
            text, color = "-", self.TEXT_MUTED
        else:
            if down > 0:
                text = f"{up / down:.2f}"
            elif up > 0:
                text = "∞"
            else:
                text = "-"
            if up > down:
                color = self.SIGNAL_GREEN
            elif down > up:
                color = self.SIGNAL_RED
            else:
                color = self.SIGNAL_YELLOW
        # caption「涨跌比」已独立成标签，这里只显示数值；兼容旧的 pending_text="涨跌比 -"
        text = str(text).replace("涨跌比", "").strip() or "-"
        try:
            self.breadth_label.config(text=text, fg=color)
        except tk.TclError:
            pass

    def check_market_breadth(self):
        """与完整 5M K 边界对齐刷新市场广度；每个新边界只请求一次。"""
        try:
            now = eastern_now()

            if self.session_day != now.date():
                return

            if now.time() < MARKET_BREADTH_START:
                self.paint_breadth(pending_text="涨跌比 -")
                return

            if now.time() > CLOSE_TIME:
                return

            expected_end = self.get_expected_completed_end(now)

            if expected_end is None:
                return

            first_boundary = datetime.combine(
                self.session_day,
                MARKET_BREADTH_FIRST_BOUNDARY,
            )
            session_close = datetime.combine(self.session_day, CLOSE_TIME)

            if expected_end < first_boundary or expected_end > session_close:
                return

            if (
                self.market_breadth_last_boundary is not None
                and expected_end <= self.market_breadth_last_boundary
            ):
                return

            # 失败时**不**把边界记为已刷新（旧写法请求前就置位 → 该 5 分钟窗口永久缺数据）。
            # 但也不能每 3 秒狂打接口，故用 BREADTH_RETRY_SECONDS 限频重试。
            if time.monotonic() - self._breadth_attempt_at < BREADTH_RETRY_SECONDS:
                return
            self._breadth_attempt_at = time.monotonic()
            self.refresh_market_breadth_async(expected_end)

        except Exception as error:
            print(f"市场广度检查异常：{error}")

    def refresh_market_breadth_async(self, boundary=None):
        """后台拉取全美股涨跌家数（不占订阅额度、不占历史 K 线额度）。

        boundary：本次对应的 5M 边界；**只有请求成功**才把它记为已刷新。
        """
        if self.closed or self._breadth_job_running:
            return

        self._breadth_job_running = True

        def work(ctx):
            api = getattr(ctx, "get_rise_fall_distribution", None)

            if api is None:
                return ("__unsupported__", None)

            try:
                ret, data = api(market=Market.US)
            except Exception as error:
                return ("__error__", str(error))

            if ret != RET_OK:
                return ("__error__", str(data))

            return ("ok", parse_market_breadth(data))

        def done(result):
            self._breadth_job_running = False

            if self.closed:
                return

            if not isinstance(result, tuple) or len(result) != 2:
                return

            status, payload = result

            if status == "__unsupported__":
                print("当前 SDK 不支持 get_rise_fall_distribution，市场广度不可用")
                return

            if status != "ok":
                self.report_background_error("市场广度", payload or "获取失败")
                return

            if payload is None:
                self.report_background_error("市场广度", "数据格式异常")
                return

            up, down, flat = payload
            self.market_breadth_up = up
            self.market_breadth_down = down
            self.market_breadth_flat = flat
            if boundary is not None:
                # 成功才记边界；失败留白等下一轮限频重试
                self.market_breadth_last_boundary = boundary
            self.paint_breadth(up, down)

        self.run_futu_background(work, done, label="市场广度")

    def current_sort_state(self):
        """当前页的排序键/方向（三页各自独立，互不串位、互不写回）。"""
        mode = getattr(self, "view_mode", VIEW_L)
        if mode == VIEW_SCREEN:
            return self.screen_sort_key, self.screen_sort_desc
        if mode == VIEW_ETF:
            return self.etf_sort_key, self.etf_sort_desc
        return self.sort_key, self.sort_desc

    # ---------------- 按页列布局（2026-11-19 两页都有催化剂，11-25 加 ETF）----------------
    # 两页共用一张表，但列数不同：
    #   L 组页（6 列）: 股票 / 盘前高 / 盘前低 / 换手率 / 相对强度 / 催化剂
    #   选股页（5 列）: 股票 / 催化剂 / 换手率 / 相对强度 / 末列
    # 2026-11-19 用户口径：L 组页末列表头「清空」→「催化剂」，每行显示中文短标签
    # （悬浮看全文）；原来的整组清空改到顶部按钮（只清本地、不碰富途），
    # 行内「删 / L」移到右键菜单 —— 移出个股的能力不能丢。
    # 选股页保留末列「清空」+行内「删 / L」（用户只要求改 L 组页）。
    #   2026-11-25 晚 ETF 页改 5 列：股票（代码+中文含义）/ 涨跌幅 / 盘前换手率 /
    #   相对强度 / 催化剂 —— 不显示盘前高低（ETF 不做价格提醒），涨跌幅是主角。
    # 所有列号 / 表头 / 宽度都从这里取，切页时 set_view_mode 强制重建表头。
    def column_spec(self):
        """当前页的列规格：表头、权重、最小宽、末列号、催化剂在哪一列。"""
        mode = getattr(self, "view_mode", VIEW_L)
        if mode == VIEW_ETF:
            # 2026-11-25 晚：用户「ETF 最关心涨跌幅、去掉盘前高低、股票栏拉长写含义」。
            # 5 列合计 404px（窗口可用 ~408），股票列 150px 放代码+中文标签。
            return {
                "headers": [
                    ("股票", None), ("涨跌幅", "change"),
                    # 2026-11-26 用户口径：ETF 不算换手率，只要盘前成交量（排序键 volume）
                    ("盘前成交量", "volume"), ("相对强度", "strength"),
                    ("催化剂", None),
                ],
                # 2026-11-26：「盘前成交量」5 字需 ~82px，从涨跌幅/相对强度/催化剂
                # 各匀几 px 过来；5 列合计仍 404px，不撑出横向滚动条。
                "weights": [150, 60, 82, 60, 52],
                "minimums": [150, 60, 82, 60, 52],
                "last_col": 4,
                "catalyst": False,
                "catalyst_col": 4,
                "change_col": 1,
                "etf": True,
            }
        if mode == VIEW_SCREEN:
            return {
                "headers": [
                    # 催化剂列可点排序（2026-11-20 用户要求）：把"有催化剂"的票顶到前列，
                    # 组内仍按相对强度降序；只在选股页可点，L 组页保持 None 不绑点击。
                    ("股票", None), ("催化剂", "catalyst"), ("盘前换手率", "turnover"),
                    ("相对强度", "strength"), ("清空", None),
                ],
                "weights": [46, 74, 82, 58, 32],
                "minimums": [80, 68, 86, 84, 38],
                "last_col": 4,
                "catalyst": True,
                "catalyst_col": 1,
            }
        return {
            "headers": [
                ("股票", None), ("盘前高", None), ("盘前低", None),
                ("盘前换手率", "turnover"), ("相对强度", "strength"), ("催化剂", None),
            ],
            # 末列催化剂需要 ~68px 放 4~5 字中文标签；与之对冲，把其余列 minsize
            # 各让出一点，6 列合计 406px ≤ 408px 可用宽，L 组页不出现横向滚动条。
            "weights": [46, 50, 50, 78, 58, 74],
            "minimums": [72, 50, 50, 82, 84, 68],
            "last_col": 5,
            "catalyst": False,
            "catalyst_col": 5,
        }

    def catalyst_for(self, code):
        """催化剂格 → (文本, 颜色)。命中=中文短标签（2026-11-19 去掉 ★ 星标），未命中=—（灰）。"""
        info = (getattr(self, "catalysts", None) or {}).get(code)
        if not info:
            return "—", self.TEXT_MUTED
        label = (info.get("label") or "").strip()
        return label, self.SIGNAL_YELLOW

    def show_catalyst_hint(self, code, event=None):
        """悬浮催化剂格 → 弹出无边框气泡显示中文全文。

        🚨 2026-11-19 修「鼠标划过催化剂界面闪」：旧实现把 100 字全文塞进
        状态栏（wraplength=410、无固定高度）→ 状态栏从 1 行撑到 4~5 行 →
        底部变高挤压表格 → 鼠标相对位置变化触发 Leave/Enter 反复横跳 = 闪。
        现在全文放独立 Toplevel（主界面布局完全不动），状态栏只写一行短标题。
        """
        self._hide_catalyst_tooltip()
        info = (getattr(self, "catalysts", None) or {}).get(code)
        if not info:
            self.set_sync_status(f"{short_code(code)} · 今日邮件未点名")
            return
        text = (info.get("text") or info.get("en") or "").strip()
        bits = [f"{short_code(code)} · 催化剂"]
        if info.get("move"):
            bits.append(str(info["move"]))
        if info.get("theme"):
            bits.append(str(info["theme"]))
        # 状态栏永远只有一行（短），不撑高、不挤压 → 不闪
        self.set_sync_status("  ".join(bits))
        if not text or self.closed:
            return
        try:
            tip = tk.Toplevel(self.root)
            tip.withdraw()
            tip.overrideredirect(True)          # 无标题栏无边框
            tip.attributes("-topmost", True)
            frame = tk.Frame(
                tip, bg=self.TEXT_PRIMARY, bd=0, padx=1, pady=1
            )
            frame.pack()
            body = tk.Label(
                frame,
                text=text,
                bg="#FFFFFF",
                fg=self.TEXT_PRIMARY,
                font=FONT_AUX,
                justify=tk.LEFT,
                anchor="w",
                wraplength=340,
                padx=9,
                pady=7,
            )
            body.pack()
            tip.update_idletasks()
            tw, th = tip.winfo_width(), tip.winfo_height()
            # 定位在鼠标右下方；靠近屏幕边缘时翻到左上，保证气泡可见且不盖住鼠标所在行
            if event is not None and getattr(event, "x_root", 0):
                mx, my = event.x_root, event.y_root
            else:
                mx, my = self.root.winfo_pointerx(), self.root.winfo_pointery()
            x, y = mx + 16, my + 18
            sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
            if x + tw > sw - 8:
                x = mx - tw - 16
            if y + th > sh - 8:
                y = my - th - 14
            tip.wm_geometry(f"+{max(0, x)}+{max(0, y)}")
            tip.deiconify()
            self._catalyst_tip = tip
        except (tk.TclError, Exception):
            # 气泡失败不影响盯盘主流程；状态栏短标题已经显示
            self._catalyst_tip = None

    def _hide_catalyst_tooltip(self):
        """销毁催化剂气泡（鼠标移开 / 切页 / 关窗时调用）。"""
        tip = getattr(self, "_catalyst_tip", None)
        if tip is not None:
            try:
                if tip.winfo_exists():
                    tip.destroy()
            except (tk.TclError, Exception):
                pass
            self._catalyst_tip = None

    def _configure_columns(self):
        # 6 列：股票 / 盘前高 / 盘前低 / 盘前换手率 / 相对强度 / 末列行内按钮（L 或 删）
        # 两个价格列都叫「盘前高 / 盘前低」而不是「上破价 / 下破价」（用户 2026-10-27 指定）：
        # 你一眼要知道的是「线在哪」，不是「它怎么判」—— 判法放在双击提示和右键菜单里说明。
        # 权重按**内容真实所需宽度**定（近似像素比）。
        # 2026-11-03 踩坑①：6 列挂同一个 uniform 组时，Tk 会按 weight 比例严格切总宽，
        # 结果末列被挤出窗口。去掉 uniform 后：每列先取 max(内容宽, minsize)，
        # 剩余空间再按 weight 分，不会再出现"总宽超过容器"的溢出。
        # 2026-11-03 踩坑②：minsize 一度定成 44+58+58+88+58+40=346，加上边距就顶到 390 上限，
        # 于是把窗口下限一路抬到 620/820。真实内容宽度只有 ~280，
        # 这里按「够放内容」定小值，窗口就能保持原始 390 宽。
        # 实测（2026-11-04，390 宽）：每列实际宽度由**表头/内容文字**撑出来，
        # weight 只在有剩余空间时才分，而表自然宽已经吃掉几乎全部宽度 ——
        # 所以想给某一列留空间，只能用 minsize 兜住（或改表头文案）。
        # 名字列定 62：9 号字下 5 字符代码吃 2~46px，右上角角标占 48~60px，
        # 两不相撞（角标见 `attach_sector_badge`）。
        spec = self.column_spec()
        # 先把可能用过的列全部清零，再从规格设置 —— 切页 6↔5 列时，
        # 旧的第 6 列（column 5）若不清零会残留宽度/权重，把末列挤出窗口。
        for column in range(6):
            self.table.grid_columnconfigure(column, weight=0, minsize=0)
        for column, (weight, minimum) in enumerate(
            zip(spec["weights"], spec["minimums"])
        ):
            self.table.grid_columnconfigure(
                column,
                weight=weight,
                minsize=minimum,
            )

    def build_header(self):
        # 末列表头叫「清空」而不是「删」：行内已经有红底「删」（移出一只），
        # 两者挨着，表头再叫「删」很容易把"清空整组"点成"删一只"（无二次确认，点了就执行）。
        headers = self.column_spec()["headers"]
        sort_key, sort_desc = self.current_sort_state()
        arrow = "↓" if sort_desc else "↑"
        labels = []
        for column, (title, key) in enumerate(headers):
            is_clear = title == "清空"
            active = key is not None and key == sort_key
            text = f"{title}{arrow}" if active else title
            label = tk.Label(
                self.table,
                text=text,
                bg=self.HEADER_BG,
                fg=(
                    self.SIGNAL_RED if is_clear
                    else (self.ACCENT_BLUE if active else self.TEXT_SECONDARY)
                ),
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.HEADER_BORDER,
                pady=6,
                font=FONT_HEAD,
                cursor="hand2" if (key is not None or is_clear) else "arrow",
            )
            label.grid(row=0, column=column, sticky="nsew")
            label._scroll_canvas = self.canvas
            labels.append(label)
            if key is not None:
                label.bind("<Button-1>", lambda _event, sort=key: self.set_sort(sort))
            if is_clear:
                # 左键 = 清 L 组（不动选股池）；右键 = 清空选股池（不动 L 组）
                label.bind("<Button-1>", lambda _event: self.clear_active_pool())
                label.bind("<Button-3>", lambda _event: self.clear_screen_pool())
        self._header_cells = labels
        self._configure_columns()

    def refresh_header(self):
        """表头复用：只改排序箭头文字/颜色，不销毁重建。

        以前每次 `render_rows()` 连表头 6 个 Label 一起拆，顶部那一下最显眼；
        现在表头只在首次渲染时建一次（`build_header`），后续走这里就地改文字。
        """
        headers = self.column_spec()["headers"]
        cells = getattr(self, "_header_cells", None)
        if not cells or len(cells) != len(headers):
            # 列数变了（切页 6↔5）：表头必须重建，不能就地 zip 串位
            return
        active_key, active_desc = self.current_sort_state()
        arrow = "↓" if active_desc else "↑"
        for label, (title, key) in zip(cells, headers):
            is_clear = title == "清空"
            active = key is not None and key == active_key
            text = f"{title}{arrow}" if active else title
            fg = (
                self.SIGNAL_RED if is_clear
                else (self.ACCENT_BLUE if active else self.TEXT_SECONDARY)
            )
            try:
                if label.winfo_exists():
                    label.config(text=text, fg=fg)
            except tk.TclError:
                pass

    def _paint_row_state(self, row, code, is_child=False):
        """给一行（新建或复用）按此刻状态上色：名字格 + 两个价格格。

        不遍历 `self.rows`：差异渲染时这一行可能还没登记到字典里，
        旧的 `_apply_stand_bg/_apply_flash_bg` 会什么都没刷到。
        颜色口径与那两个函数保持一致（常亮墨绿 / 选中蓝 / 绿橙闪灯）。
        """
        alert_row = row.get("catalyst") is None
        if self.alert_stand.get(code) and alert_row:
            bg, fg = ALERT_STAND_BG, ALERT_STAND_FG
        elif code in self.selected_codes:
            bg, fg = self.SELECTED_BG, (self.TEXT_SECONDARY if is_child else self.TEXT_PRIMARY)
        elif (
            getattr(self, "view_mode", VIEW_L) == VIEW_L
            and self.l_qual_status(code)[0] is False
        ):
            # L 组达标筛查不达标（2026-11-26）：名字格浅红底 + 红字。
            # 只在 L 组页、且价格提醒未站上、且未选中时生效 —— 不抢那两种语义。
            bg, fg = self.QUAL_FAIL_BG, self.ERROR_FG
        else:
            bg = self.NORMAL_BG
            fg = self.TEXT_SECONDARY if is_child else self.TEXT_PRIMARY
        self._config_cell(row.get("code"), bg=bg, fg=fg)
        for cell_key, side in (("price", ALERT_MODE_UP), ("price_down", ALERT_MODE_DOWN)):
            entry = self._flash_store(side).get(code)
            if entry is None:
                cell_bg = self.NORMAL_BG
            elif side == ALERT_MODE_UP:
                cell_bg = ALERT_FLASH_UP_BG if entry[1] % 2 == 0 else ALERT_FLASH_UP_BG_ALT
            else:
                cell_bg = ALERT_FLASH_BG if entry[1] % 2 == 0 else ALERT_FLASH_BG_ALT
            self._config_cell(row.get(cell_key), bg=cell_bg)

    def _clear_empty_hint(self):
        """池子从空变非空时收掉那条提示（控件复用，不整表重建）。"""
        hint = getattr(self, "_empty_hint", None)
        if hint is None:
            return
        try:
            if hint.winfo_exists():
                hint.destroy()
        except tk.TclError:
            pass
        self._empty_hint = None

    @staticmethod
    def _destroy_row_entry(entry):
        """销毁一整行控件（含角标这类子控件：父格 destroy 会一起带走）。"""
        for widget in entry.get("widgets", ()):
            try:
                if widget.winfo_exists():
                    widget.destroy()
            except tk.TclError:
                pass

    def make_cell(self, text, color, row_number, column, font=FONT_NUM, bg=None):
        label = tk.Label(
            self.table,
            text=text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=1,
            highlightbackground=self.BORDER_BG,
            # 纵向 5px 让行有呼吸感（原来 3，一行只有 28px，密得像电子表格）
            pady=5,
            padx=2,
            bg=self.NORMAL_BG if bg is None else bg,
            fg=color,
            font=font,
        )
        label.grid(row=row_number, column=column, sticky="nsew")
        label._scroll_canvas = self.canvas
        return label

    def attach_sector_badge(self, cell, count, bg=None, expandable=False,
                            expanded=False, on_click=None):
        """把「该板块在池内的票数」贴到名字格**右上角**（2026-11-04 用户要求）。

        做法：角标是名字格的子 Label，用 place(anchor="ne") 钉在右上角。
        - place 不参与几何协商 → 不会撑宽名字列，也不随代码长短跑位；
        - 挂在父格上 → 父格 destroy 时一起消失，行重建不用额外回收；
        - 底色跟父格走（`_config_cell` 里连带刷），否则选中/常亮时角标会留一块白斑。

        `expandable=True` 时这个角标同时是**按钮**（2026-11-04 用户口径：按需下钻，
        不再靠「全部」按钮把 63 只一次铺开）：
        - 收起 → 蓝色粗体票数（蓝色 = 能点），点击摊出这个板块还没看到的票；
        - 展开 → 变成 `▾`（点它收回）。
        不写成「4 ▸」是宽度逼出来的：名字列 76px 里 4 字符代码已占 51px，
        再加一个箭头会顶到字上（实测重叠 6px）。

        没有板块（不该发生，池内票都挂了概念）就不画，返回 None。
        """
        if not count or cell is None:
            return None
        if expandable:
            text = "▾" if expanded else str(count)
            fg = BADGE_FG_ON_DARK if bg == ALERT_STAND_BG else self.ACCENT_BLUE
        else:
            text = str(count)
            fg = BADGE_FG_ON_DARK if bg == ALERT_STAND_BG else BADGE_FG
        badge = tk.Label(
            cell,
            text=text,
            font=BADGE_FONT,
            bg=self.NORMAL_BG if bg is None else bg,
            fg=fg,
            bd=0,
            padx=0,
            pady=0,
            highlightthickness=0,
            takefocus=0,
            cursor="hand2" if expandable else "",
        )
        badge.place(relx=1.0, rely=0.0, x=-2, y=1, anchor="ne")
        badge._scroll_canvas = self.canvas
        if expandable and on_click is not None:
            badge.bind("<Button-1>", on_click)
            badge.bind("<Button-3>", on_click)
        else:
            # 角标只有几个像素，但点到它也不该没反应 → 与名字格共用同一套点击
            badge.bind(
                "<Button-1>",
                lambda event, widget=cell: self._forward_click(widget, event),
            )
            badge.bind(
                "<Button-3>",
                lambda event, widget=cell: self._forward_click(widget, event),
            )
        cell._badge = badge
        cell._badge_expandable = bool(expandable)
        return badge

    @staticmethod
    def _forward_click(widget, event):
        """把角标上的点击转发给名字格（事件对象里 x/y 是角标坐标，直接透传给父格的绑定）。"""
        try:
            widget.event_generate("<Button-%d>" % event.num, x=1, y=1)
        except tk.TclError:
            pass
        return "break"

    def current_scroll_ratio(self):
        """当前表格的滚动比例（0~1）；拿不到时返回 0.0。

        重建表格会 destroy 所有行，滚动条必然跳回顶部；重排又是随行情每 30 秒
        自动发生的，所以每次重建都要把这个比例存下来再恢复。
        """
        canvas = getattr(self, "canvas", None)
        if canvas is None:
            return 0.0
        try:
            return float(canvas.yview()[0])
        except (tk.TclError, TypeError, ValueError, IndexError):
            return 0.0

    def restore_scroll_ratio(self, token, ratio):
        """把表格滚回重建前的位置（滚动比例制，行数变化时也不会跑到最上面）。"""
        if ratio <= 0 or token != self._render_token or self.closed:
            return
        canvas = getattr(self, "canvas", None)
        if canvas is None:
            return
        try:
            # 先让 Tk 把新行布局出来，scrollregion 才是更新后的高度，否则 moveto 会被夹住
            self.root.update_idletasks()
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.yview_moveto(ratio)
        except (tk.TclError, AttributeError):
            pass

    def build_row_items(self):
        """算出「这一刻表格应该长什么样」—— 纯计算，不碰任何 Tk 控件。

        返回 items / leaders / sector_counts / featured / signature 等。
        `render_rows()` 按 items 画控件；`sync_table_order()` 只比 signature，
        两者共用同一份口径，避免每轮行情都把几百个控件销毁重建（2026-11-04 性能）。

        signature 只记**结构**（成员、顺序、展开状态、角标信息、龙头可展开数），
        不记数值：换手率 / RS / 提醒价由 refresh_*_cell 就地更新，无需重建。

        2026-11-17 拆页：选股页走 `_build_screen_row_items()`（扁平候选结果）。
        2026-11-18 用户口径「L 组只要牛牛 L 组的股票」：L 组页也改成扁平表，
        数据源只取 L 组名单（`_build_l_group_row_items()`），**不再**走下面这套
        精选 + 板块下钻 + 其余 —— 那套会把选股器评出来的票当「精选」混进 L 组页。
        """
        if getattr(self, "view_mode", VIEW_L) == VIEW_SCREEN:
            return self._build_screen_row_items()
        if getattr(self, "view_mode", VIEW_L) == VIEW_ETF:
            return self._build_etf_row_items()
        return self._build_l_group_row_items()

    def _legacy_build_featured_row_items(self):
        """【已停用，保留供参考】老的「精选 + 板块下钻 + 其余」组装逻辑。

        2026-11-18 L 组页改成纯 L 组名单扁平表后不再调用。保留方法体只为历史
        对照，勿恢复调用 —— 它会把选股器候选票当精选显示进 L 组页。
        """
        pool = list(self.display_codes())
        candidate = list(self.candidate_codes())
        try:
            featured = list(self.featured_codes())
        except Exception:
            featured = []
        main_codes = self.visible_codes(featured=featured)
        shown = set(main_codes)
        try:
            sector_counts = self.sector_counts(pool=candidate)
            buckets = self.sector_buckets()
            leaders = self.sector_leaders(shown=shown, buckets=buckets)
        except Exception:
            sector_counts, leaders = {}, {}
        expanded = getattr(self, "expanded_sectors", set())
        items = []
        # 主表 = 精选（扁平一条线）。两种「下钻行」按需插在它后面（2026-11-04 用户口径）：
        #   ① 展开了的龙头板块 → 该板块「还没看到」的票，紧跟龙头行，前面画 └；
        #   ② 表尾「其余 N 只」→ 既不在精选、也不能靠展开看到的票（默认收起）。
        for code in main_codes:
            items.append(("stock", code, None))
            info = leaders.get(code)
            if info is None or info[0] not in expanded:
                continue
            for child in self.sort_codes(info[2], self.sort_key, self.sort_desc):
                items.append(("stock", child, "child"))
        # 表尾兜底段：标题条本身也是一行（点它展开/收起），默认收起
        try:
            rest_all = self.hidden_codes(shown=shown, leaders=leaders)
        except Exception:
            rest_all = []
        if rest_all:
            # 标题只写「其余」，只数在右端小字上 —— 别写成「其余 3 只」+「3 只」重复
            items.append(("header", REST_GROUP_ID, ("其余", rest_all)))
            if getattr(self, "show_rest", False):
                for code in self.sort_codes(rest_all, self.sort_key, self.sort_desc):
                    items.append(("stock", code, None))
        signature = (
            tuple(
                (kind, payload, ("其余", tuple(extra[1])) if kind == "header" else extra)
                for kind, payload, extra in items
            ),
            # 角标数字 / 蓝角标 / 悬停提示都依赖这两份，变了也要重画
            tuple(sorted(sector_counts.items())),
            tuple(sorted(
                (code, info[0], len(info[2])) for code, info in leaders.items()
            )),
        )
        return {
            "items": items,
            "leaders": leaders,
            "sector_counts": sector_counts,
            "featured": featured,
            "signature": signature,
            "shown_count": len(main_codes),
            "rest_count": len(rest_all),
            "pool": pool,
            # 候选池单独带出去给页头复用：一次渲染只算一遍（性能）
            "candidate": candidate,
        }

    def _build_screen_row_items(self):
        """选股页（2026-11-17）：条件选股结果的**扁平列表**。

        数据源 = `candidate_codes()`（选股池 ∩ 显示层，已剔隐藏/红档/当日剔除），
        不画精选 / 板块下钻 / 龙头 / 其余 —— 那些是 L 组页的形态。
        排序用独立的 `screen_sort_key`，改它不会动 L 组页的排序与写回。
        """
        sort_key = getattr(self, "screen_sort_key", "strength")
        sort_desc = getattr(self, "screen_sort_desc", True)
        codes = self.sort_codes(list(self.candidate_codes()), sort_key, sort_desc)
        return {
            "items": [("stock", code, None) for code in codes],
            "leaders": {},
            "sector_counts": {},
            "featured": [],
            # 前缀 "screen" 保证切页时签名必变 → 触发一次重画
            "signature": ("screen", tuple(codes), sort_key, sort_desc),
            "shown_count": len(codes),
            "rest_count": 0,
            "pool": codes,
            "candidate": codes,
        }

    def l_group_display_codes(self):
        """L 组页表格成员 = **牛牛 L 组名单原样，一比一、零过滤**（2026-11-19）。

        用户口径「L 组的宗旨就是显示我的富途牛牛的 L 组」：牛牛 L 组里有什么，
        这张表就原样显示什么 —— 不叠红档 / Del 隐藏 / 当日剔除任何一层显示过滤。
        那些过滤只服务于选股页与数据层（订阅额度、写回、红档判定），L 组页一律不管。

        🚨 2026-11-19 删除三层过滤的语义依据：
          · 红档隐藏（`_red_hidden`）：票**仍在牛牛 L 组**（不碰牛牛），之前被软件
            藏起来 —— 违背「一比一」，去掉。
          · Del 隐藏（`featured_excluded`）：同样**不碰牛牛**、仍在 L 组，去掉。
          · 当日剔除（`day_excluded`）：已被 MOVE_OUT 牛牛（本来就不在牛牛 L 组），
            但本地名单保留供换日恢复；L 组页照原样显示本地名单，写回时仍会被排除。

        `group_stocks(GROUP_L)` 是本地镜像的牛牛 L 组名单（「富途→软件」同步写入），
        绝不含选股器候选票。刻意不走 `display_codes()`（L∪选股池）、
        也不走 `featured_codes()`（会把选股票当精选混进来）。
        """
        return list(self.group_stocks(GROUP_L))

    def _build_l_group_row_items(self):
        """L 组页（2026-11-18）：纯 L 组名单的**扁平表**。

        只画 `l_group_display_codes()`；不画精选 / 板块下钻 / 龙头 / 其余 ——
        用户口径「L 组就是富途牛牛 L 组，只要它的股票」，选股器评出来的票
        不许出现在这张表。排序沿用 L 组的 `sort_key/sort_desc`（表头排序仍生效，
        且只有 L 组页的排序会触发牛牛写回，见 `set_sort`/`schedule_push_sort`）。
        """
        sort_key = getattr(self, "sort_key", "strength")
        sort_desc = getattr(self, "sort_desc", True)
        codes = self.sort_codes(self.l_group_display_codes(), sort_key, sort_desc)
        return {
            "items": [("stock", code, None) for code in codes],
            "leaders": {},
            "sector_counts": {},
            "featured": [],
            # 前缀 "lgroup" 保证切页时签名必变 → 触发一次重画
            "signature": ("lgroup", tuple(codes), sort_key, sort_desc),
            "shown_count": len(codes),
            "rest_count": 0,
            "pool": codes,
            "candidate": [],
        }

    def etf_group_display_codes(self):
        """ETF 页成员 = 富途牛牛「ETF」组的本地镜像，**零过滤**（2026-11-25）。

        和 L 组同一口径：牛牛组里有什么就显示什么；不走 `display_codes()` /
        `candidate_codes()`，也不叠红档 / 隐藏 / 当日剔除。区别只是 ETF 页
        没有写回按钮，这些状态本来也不会改 ETF 名单。
        """
        return list(self.group_stocks(GROUP_ETF))

    def _build_etf_row_items(self):
        """ETF 页：纯牛牛 ETF 组名单扁平表，列布局与 L 组页一致（6 列）。"""
        sort_key, sort_desc = self.current_sort_state()
        codes = self.sort_codes(self.etf_group_display_codes(), sort_key, sort_desc)
        return {
            "items": [("stock", code, None) for code in codes],
            "leaders": {},
            "sector_counts": {},
            "featured": [],
            # 前缀 "etf" 保证切页时签名必变 → 触发一次重画
            "signature": ("etf", tuple(codes), sort_key, sort_desc),
            "shown_count": len(codes),
            "rest_count": 0,
            "pool": codes,
            "candidate": [],
        }

    def render_rows(self):
        """按 `build_row_items()` 的结构**差异更新**表格（2026-11-04 闪屏优化）。

        旧写法每次都把整张表 destroy 再全量重建：点一下龙头展开就要拆掉
        140+ 个 Tk 控件、再新建 140+ 个（探针实测 65ms，池子 63 只时 100~300ms），
        画面先空一帧再重画，看起来就是「闪一下、像卡了」。

        现在改成行级复用：
          * 表头 6 个 Label 只在首次建，后续只改排序箭头文字；
          * 每行按稳定 key（股票代码 / 段 ID + 是否子行）匹配上一轮控件，
            命中的只 `grid_configure(row=...)` + 就地刷文本/颜色，绝不销毁；
          * 只有真正新增的行（展开出来的子行、新进精选的票）才新建控件，
            消失的行才 destroy；
          * 全程**同步一次画完**，不再 `after(1)` 分帧 —— 分帧之间会插入一次
            画面刷新，用户看到的「半张表」就是那一下。
        """
        if not hasattr(self, "table"):
            return
        self._render_token += 1
        token = self._render_token
        # 记下滚动位置：行数变化（展开/收起）后由 restore_scroll_ratio 还原
        scroll_ratio = self.current_scroll_ratio()
        self._render_in_progress = True
        self._render_user_scrolled = False
        # 本轮「红档不显示」先算出来，后面分栏/精选/计数全都读这份缓存
        try:
            self.recompute_red_hidden()
        except Exception:
            self._red_hidden = set()
        ctx = self.build_row_items()
        items = ctx["items"]
        leaders = ctx["leaders"]
        sector_counts = ctx["sector_counts"]
        signature = ctx["signature"]
        # 悬停提示复用本轮算好的板块信息（鼠标划过不再重算整条精选链）
        self._render_sector_counts = sector_counts
        self._render_leaders = leaders
        # 静默记录本次渲染的精选栏状态作为基线（行情变化由 check_featured_change 比对提示）
        try:
            self._featured_snapshot = tuple(ctx["featured"])
        except Exception:
            pass

        # 首次渲染：连表头一起建；之后表头复用，只刷新排序箭头
        if not getattr(self, "_header_built", False):
            for child in self.table.winfo_children():
                child.destroy()
            self._row_entries = []
            self.build_header()
            self._header_built = True
        else:
            self.refresh_header()
        self._clear_empty_hint()
        self.rows = {}
        self.section_vs_cells = {}

        # 两页都是扁平表（2026-11-18）：选股页=候选结果，L 组页=纯 L 组名单。
        if not ctx["pool"]:
            for entry in getattr(self, "_row_entries", []):
                self._destroy_row_entry(entry)
            self._row_entries = []
            excluded_empty = getattr(self, "day_excluded", None)
            mode = getattr(self, "view_mode", VIEW_L)
            if mode == VIEW_SCREEN:
                empty_text = "选股结果为空 · 点「条件选股」筛选"
            elif mode == VIEW_ETF:
                empty_text = (
                    "ETF 组镜像为空 · 点顶部「富途→软件」从牛牛拉名单"
                )
            else:
                empty_text = (
                    "今天的票都已剔除 · 右键页头或此处可恢复"
                    if excluded_empty
                    else "L 组为空 · 点「富途→软件」从牛牛拉名单"
                )
            empty = tk.Label(
                self.table,
                text=empty_text,
                bg=self.TABLE_BG,
                fg=self.TEXT_MUTED,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                font=FONT_AUX,
            )
            empty.grid(row=1, column=0,
                       columnspan=self.column_spec()["last_col"] + 1, sticky="nsew")
            empty._scroll_canvas = self.canvas
            empty.bind("<Button-3>", self.show_day_excluded_menu)
            self._empty_hint = empty
            self._render_in_progress = False
            self._render_signature = signature
            self.refresh_count(
                shown_count=ctx["shown_count"],
                rest_count=ctx["rest_count"],
                pool=ctx["pool"], candidate=ctx["candidate"],
            )
            return

        def append_section_header(row_number, group_id, title, codes):
            count = len(codes)
            show_vs = group_id is not None
            is_rest = group_id == REST_GROUP_ID
            header_bg, header_fg = self.section_header_colors(group_id)
            # 段标题条只写板块名；票数做成**右端小字**（跟名字列角标同一套做法），
            # 这样名字是视觉主体，「· N」不再掺在标题里抢宽度。
            # 「其余」段前面带 ▸/▾，点标题条就能展开/收起（整条都是点击区）。
            marker = ""
            if is_rest:
                marker = "▾ " if getattr(self, "show_rest", False) else "▸ "
            left = tk.Label(
                self.table,
                text=f"  {marker}{title}",
                anchor="w",
                bg=header_bg,
                fg=header_fg,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=self.BORDER_BG,
                pady=4,
                padx=4,
                font=FONT_AUX_BOLD,
            )
            left.grid(
                row=row_number,
                column=0,
                columnspan=4 if show_vs else 6,
                sticky="nsew",
            )
            left._scroll_canvas = self.canvas
            count_badge = tk.Label(
                left,
                text=f"{count} 只",
                bg=header_bg,
                fg=self.TEXT_MUTED,
                font=FONT_AUX,
                bd=0,
                padx=0,
                pady=0,
                highlightthickness=0,
                takefocus=0,
            )
            count_badge.place(relx=1.0, rely=0.5, x=-6, anchor="e")
            count_badge._scroll_canvas = self.canvas
            left._count_badge = count_badge
            # 真实分组 → 双击改名 / 右键菜单；「其余」段 → 单击整条展开收起
            if is_rest:
                left.configure(cursor="hand2")
                left.bind("<Button-1>", self.toggle_rest)
            elif is_group_id(group_id):
                left.configure(cursor="hand2")
                left.bind(
                    "<Double-Button-1>",
                    lambda _event, gid=group_id: self.rename_group(gid),
                )
                left.bind(
                    "<Button-3>",
                    lambda event, gid=group_id: self.show_group_title_menu(event, gid),
                )
            cell_info = {"left": left, "title": title, "count": count_badge}
            widgets = [left]
            if show_vs:
                vs_text, vs_color = self.section_vs_display(group_id, codes)
                vs = tk.Label(
                    self.table,
                    text=vs_text,
                    anchor="center",
                    bg=header_bg,
                    fg=vs_color,
                    relief=tk.FLAT,
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=self.BORDER_BG,
                    pady=4,
                    padx=1,
                    font=FONT_NUM_BOLD,
                )
                vs.grid(row=row_number, column=4, sticky="nsew")
                vs._scroll_canvas = self.canvas
                spacer = tk.Label(
                    self.table,
                    text="",
                    bg=header_bg,
                    relief=tk.FLAT,
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=self.BORDER_BG,
                )
                spacer.grid(row=row_number, column=5, sticky="nsew")
                spacer._scroll_canvas = self.canvas
                cell_info["vs"] = vs
                cell_info["spacer"] = spacer
                widgets.extend((vs, spacer))
            self.section_vs_cells[group_id] = cell_info
            return {
                "key": ("header", group_id, title),
                "widgets": widgets,
                "row": None,
                "cell_info": cell_info,
                "group_id": group_id,
                "code": None,
            }

        def append_row(row_number, code, is_child=False):
            turnover_text, turnover_color, turnover_bg = self.display_turnover_cell(code)
            vs_text, vs_color = self.display_vs_qqq(code)
            change_text, change_color = self.display_change_pct(code)
            name_bg = (
                self.SELECTED_BG if code in self.selected_codes else self.NORMAL_BG
            )
            # 右上角的小角标 = 该板块在池内的票数。可展开的龙头（`sector_leaders`）
            # 还要带 ▾/▴ 当按钮：点它就地把这个板块「还没看到」的票摊出来。
            sector = self.sector_of(code)
            count = sector_counts.get(sector, 0) if sector else 0
            leader_info = leaders.get(code)
            # 子行（展开出来的板块成员）不挂角标：它们的板块就是上面那个龙头，
            # 再挂一遍数字纯属重复；名字前加 └ 表示从属关系。
            if is_child:
                count = 0
            name_text = self.row_name_text(code, is_child)
            code_cell = self.make_cell(
                name_text,
                self.TEXT_SECONDARY if is_child else self.TEXT_PRIMARY,
                row_number,
                0,
                font=FONT_BODY,
            )
            try:
                # 左对齐 + 左边留 3px：代码顶格贴着单元格竖线太挤
                code_cell.config(bg=name_bg, cursor="hand2", anchor="w", padx=3)
            except tk.TclError:
                pass
            if leader_info is not None:
                group_id, _sector_title, _hidden = leader_info
                self.attach_sector_badge(
                    code_cell,
                    count,
                    name_bg,
                    expandable=True,
                    expanded=self.is_sector_expanded(group_id),
                    on_click=lambda _event, gid=group_id: self.toggle_sector(gid),
                )
            else:
                self.attach_sector_badge(code_cell, count, name_bg)
            # 单击 = 选中（可 Ctrl 多选）；点是龙头则**一次单击就展开/收起板块**
            # （2026-11-04 用户口径：不再要求双击）。右键 = 概念/主题菜单。
            if leader_info is not None:
                code_cell.bind(
                    "<Button-1>",
                    lambda event, stock=code, gid=leader_info[0]:
                        self.on_leader_click(event, stock, gid),
                )
            else:
                code_cell.bind(
                    "<Button-1>",
                    lambda event, stock=code: self.on_code_click(event, stock),
                )
            code_cell.bind(
                "<Button-3>",
                lambda event, stock=code: self.on_code_right_click(event, stock),
            )
            # 名字格刻意不绑 <Double-Button-1>：Tk 把双击的第二次按下派成 Double
            # 事件，不会再走 <Button-1> → 双击也只展开一次，不会「展开又收起」。
            # 价格两列的双击改价各归各，不受这里影响。
            # 悬停看完整板块名（名字列只有 ~60px，放不下板块名，只能挂在状态栏）
            code_cell.bind(
                "<Enter>",
                lambda _event, stock=code: self.show_sector_hint(stock),
            )
            up_text, up_color = self.alert_up_display(code)
            down_text, down_color = self.alert_down_display(code)
            spec = self.column_spec()
            cat_text, cat_color = self.catalyst_for(code)
            if spec["catalyst"]:
                # 选股页（5 列）：col1 催化剂，col2 换手率，col3 相对强度，col4 末列
                # 价格两列在这页不存在（提醒也不要了）：保留 dict 键为 None，
                # 让 refresh_alert_cell/_paint_row_state 的 .get 安全跳过。
                catalyst_cell = self.make_cell(cat_text, cat_color, row_number, 1)
                catalyst_cell.bind(
                    "<Enter>",
                    lambda event, stock=code: self.show_catalyst_hint(stock, event),
                )
                catalyst_cell.bind("<Leave>", lambda _event: self._hide_catalyst_tooltip())
                row = {
                    "code": code_cell,
                    "child": is_child,
                    "catalyst": catalyst_cell,
                    "price": None,
                    "price_down": None,
                    "volume": self.make_cell(
                        turnover_text, turnover_color, row_number, 2, bg=turnover_bg
                    ),
                    "vs_qqq": self.make_cell(vs_text, vs_color, row_number, 3),
                }
            elif spec.get("etf"):
                # ETF 页（5 列）：股票(代码+中文含义) / 涨跌幅 / 盘前换手率 /
                # 相对强度 / 催化剂。没有盘前高低两列（ETF 不做价格提醒），
                # row["catalyst"] 指向催化剂格 → `_paint_row_state` 不会给它上站上色。
                change_cell = self.make_cell(
                    change_text, change_color, row_number,
                    spec["change_col"], font=FONT_NUM_BOLD,
                )
                etf_catalyst = self.make_cell(
                    cat_text, cat_color, row_number, spec["catalyst_col"]
                )
                etf_catalyst.bind(
                    "<Enter>",
                    lambda event, stock=code: self.show_catalyst_hint(stock, event),
                )
                etf_catalyst.bind(
                    "<Leave>", lambda _event: self._hide_catalyst_tooltip()
                )
                row = {
                    "code": code_cell,
                    "child": is_child,
                    "catalyst": etf_catalyst,
                    "price": None,
                    "price_down": None,
                    "change": change_cell,
                    "volume": self.make_cell(
                        turnover_text, turnover_color, row_number, 2, bg=turnover_bg
                    ),
                    "vs_qqq": self.make_cell(vs_text, vs_color, row_number, 3),
                }
            else:
                # L 组页（6 列）：价格两列 + 双击改价都在；末列由「删/L」换成催化剂。
                # 🚨 row["catalyst"] 刻意保持 None：`_apply_stand_bg` / `_paint_row_state`
                # 用 `row.get("catalyst") is None` 判断「这页有价格提醒、要给名字格上站上色」。
                # L 页催化剂格另存 row["catalyst_last"]，别占用那个语义位。
                catalyst_last = self.make_cell(
                    cat_text, cat_color, row_number, spec["catalyst_col"]
                )
                catalyst_last.bind(
                    "<Enter>",
                    lambda event, stock=code: self.show_catalyst_hint(stock, event),
                )
                catalyst_last.bind(
                    "<Leave>", lambda _event: self._hide_catalyst_tooltip()
                )
                row = {
                    "code": code_cell,
                    "child": is_child,
                    "catalyst": None,
                    "catalyst_last": catalyst_last,
                    "price": self.make_cell(
                        up_text, up_color, row_number, 1, font=FONT_NUM_BOLD
                    ),
                    "price_down": self.make_cell(
                        down_text, down_color, row_number, 2, font=FONT_NUM_BOLD
                    ),
                    "volume": self.make_cell(
                        turnover_text, turnover_color, row_number, 3, bg=turnover_bg
                    ),
                    "vs_qqq": self.make_cell(vs_text, vs_color, row_number, 4),
                }
                # 两个价格格各管一条线，双击 / 右键都按列分流（不要用一个 handler 猜）
                for cell_key, side in (
                    ("price", ALERT_MODE_UP),
                    ("price_down", ALERT_MODE_DOWN),
                ):
                    cell = row[cell_key]
                    cell.bind(
                        "<Double-Button-1>",
                        lambda _event, stock=code, s=side: self.edit_alert_price(stock, s),
                    )
                    cell.bind(
                        "<Button-3>",
                        lambda event, stock=code, s=side: self.show_alert_price_menu(
                            event, stock, s
                        ),
                    )
                    try:
                        cell.config(cursor="hand2")
                    except tk.TclError:
                        pass
            # 行内「L / 删」按钮**只在选股页末列**（2026-11-19）：
            #   L 组页末列已换成催化剂，移出 / 加入个股的能力移到右键菜单
            #   （见 show_group_menu 的「移出 L 组」/「加入 L 组」）。
            # 选股页语义：不在 L → 绿底「L」ADD；已在 L → 红底「删」MOVE_OUT。
            joined = code in self.group_stocks(GROUP_L)
            action = None  # L 组页末列是催化剂，没有行内动作按钮
            if not spec["catalyst"]:
                pass
            elif self.lite_mode:
                # 🚨 lite 模式（2026-11-09）：末列行内按钮**不建**（纯只读表）。
                # 行内「L」/「删」都要连牛牛写名单 —— 独立小工具跟主程序同时开时
                # 会互相覆盖本地名单，所以这一版只做「看名单 + 条件选股 + L 入精选」。
                action = self.make_cell("", self.TEXT_MUTED, row_number, spec["last_col"])
            elif joined:
                action = tk.Label(
                    self.table,
                    text="删",
                    relief=tk.FLAT,
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=self.BORDER_BG,
                    pady=5,
                    padx=2,
                    bg=self.SIGNAL_RED,
                    fg="#FFFFFF",
                    font=FONT_AUX_BOLD,
                    cursor="hand2",
                )
                action.grid(row=row_number, column=spec["last_col"], sticky="nsew")
                action._scroll_canvas = self.canvas
                action.bind(
                    "<Button-1>",
                    lambda _event, stock=code: self.remove_stock(stock),
                )
            else:
                action = tk.Label(
                    self.table,
                    text="L",
                    relief=tk.FLAT,
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=self.BORDER_BG,
                    pady=5,
                    padx=2,
                    bg=self.SIGNAL_GREEN,
                    fg="#FFFFFF",
                    font=FONT_AUX_BOLD,
                    cursor="hand2",
                )
                action.grid(row=row_number, column=spec["last_col"], sticky="nsew")
                action._scroll_canvas = self.canvas
                action.bind(
                    "<Button-1>",
                    lambda _event, stock=code:
                    self.add_stock_to_group(stock, GROUP_L),
                )
            row["action"] = action
            # 首屏就按当前状态上色（常亮/闪灯可能在这次 render 之前就已成立）。
            # 差异渲染里这一行还没登记到 self.rows，所以直接对本行上色，
            # 不再走遍历 self.rows 的 _apply_stand_bg / _apply_flash_bg。
            self._paint_row_state(row, code, is_child)
            return {
                "key": ("stock", code, bool(is_child)),
                "widgets": [w for key, w in row.items() if key != "child" and w is not None],
                "row": row,
                "cell_info": None,
                "group_id": None,
                "code": code,
                "badge_state": badge_state_for(code, is_child),
                "joined": joined,
            }

        def badge_state_for(code, is_child):
            """角标的四要素（数字 / 能不能点 / 是否展开 / 板块 ID）——变了才重建。"""
            sector = self.sector_of(code)
            count = 0 if is_child else (sector_counts.get(sector, 0) if sector else 0)
            info = None if is_child else leaders.get(code)
            gid = info[0] if info else None
            return (count, info is not None,
                    bool(info and self.is_sector_expanded(gid)), gid)

        def item_key(item):
            """行的稳定身份：同一只票只要还是「主表/子行」就复用同一批控件。"""
            kind, payload, extra = item
            if kind == "header":
                return ("header", payload, extra[0])
            return ("stock", payload, extra == "child")

        def reuse_entry(entry, row_number, item):
            """复用一整行：只改 grid 行号 + 就地刷文本/底色，绝不销毁重建。"""
            for widget in entry["widgets"]:
                try:
                    if widget.winfo_exists():
                        widget.grid_configure(row=row_number)
                except tk.TclError:
                    pass
            kind, payload, extra = item
            if kind == "header":
                title, codes = extra
                cell_info = entry["cell_info"]
                is_rest = payload == REST_GROUP_ID
                marker = (
                    ("▾ " if getattr(self, "show_rest", False) else "▸ ")
                    if is_rest else ""
                )
                header_bg, header_fg = self.section_header_colors(payload)
                self._config_cell(cell_info["left"],
                                  text=f"  {marker}{title}", bg=header_bg, fg=header_fg)
                count_badge = cell_info.get("count")
                if count_badge is not None:
                    try:
                        count_badge.config(text=f"{len(codes)} 只", bg=header_bg,
                                           fg=self.TEXT_MUTED)
                    except tk.TclError:
                        pass
                vs = cell_info.get("vs")
                if vs is not None:
                    vs_text, vs_color = self.section_vs_display(payload, codes)
                    self._config_cell(vs, text=vs_text, fg=vs_color, bg=header_bg)
                spacer = cell_info.get("spacer")
                if spacer is not None:
                    self._config_cell(spacer, bg=header_bg)
                return

            code, is_child = payload, (extra == "child")
            row = entry["row"]
            # 数值就地刷：这些格子本来就由 refresh_*_cell 维护，复用时再对一次账
            turnover_text, turnover_color, turnover_bg = self.display_turnover_cell(code)
            vs_text, vs_color = self.display_vs_qqq(code)
            change_text, change_color = self.display_change_pct(code)
            up_text, up_color = self.alert_up_display(code)
            down_text, down_color = self.alert_down_display(code)
            self._config_cell(row["volume"], text=turnover_text,
                              fg=turnover_color, bg=turnover_bg)
            self._config_cell(row["vs_qqq"], text=vs_text, fg=vs_color)
            if row.get("change") is not None:
                self._config_cell(row["change"], text=change_text, fg=change_color)
            self._config_cell(row["price"], text=up_text, fg=up_color)
            self._config_cell(row["price_down"], text=down_text, fg=down_color)
            if row.get("catalyst") is not None:
                cat_text, cat_color = self.catalyst_for(code)
                self._config_cell(row["catalyst"], text=cat_text, fg=cat_color)
            if row.get("catalyst_last") is not None:
                cat_text, cat_color = self.catalyst_for(code)
                self._config_cell(row["catalyst_last"], text=cat_text, fg=cat_color)
            self._config_cell(row["code"], text=self.row_name_text(code, is_child))
            # 角标 + 名字格点击：只有龙头身份/展开状态变了才重建小 Label、换绑定
            state = badge_state_for(code, is_child)
            if entry.get("badge_state") != state:
                count, expandable, expanded, gid = state
                old_badge = getattr(row["code"], "_badge", None)
                if old_badge is not None:
                    try:
                        old_badge.destroy()
                    except tk.TclError:
                        pass
                    row["code"]._badge = None
                name_bg = self.SELECTED_BG if code in self.selected_codes else self.NORMAL_BG
                if self.alert_stand.get(code):
                    name_bg = ALERT_STAND_BG
                if expandable:
                    self.attach_sector_badge(
                        row["code"], count, name_bg, expandable=True, expanded=expanded,
                        on_click=lambda _event, g=gid: self.toggle_sector(g),
                    )
                    row["code"].bind(
                        "<Button-1>",
                        lambda event, stock=code, g=gid:
                            self.on_leader_click(event, stock, g),
                    )
                else:
                    self.attach_sector_badge(row["code"], count, name_bg)
                    row["code"].bind(
                        "<Button-1>",
                        lambda event, stock=code: self.on_code_click(event, stock),
                    )
                entry["badge_state"] = state
            # 第 6 列「L / 删」：只有成员身份变了才改字与点击命令
            # （L 组页这列已是催化剂，action=None，_config_cell 会安全跳过）
            joined = code in self.group_stocks(GROUP_L)
            action = row.get("action")
            if action is not None and entry.get("joined") != joined:
                if joined:
                    self._config_cell(action, text="删", bg=self.SIGNAL_RED, fg="#FFFFFF")
                    action.bind("<Button-1>",
                                lambda _event, stock=code: self.remove_stock(stock))
                else:
                    self._config_cell(action, text="L", bg=self.SIGNAL_GREEN, fg="#FFFFFF")
                    action.bind("<Button-1>",
                                lambda _event, stock=code:
                                    self.add_stock_to_group(stock, GROUP_L))
            entry["joined"] = joined
            self._paint_row_state(row, code, is_child)

        # ---- 差异更新：旧行按 key 分桶，同 key 复用、多出来的立即销毁 ----
        old_entries = list(getattr(self, "_row_entries", []))
        wanted = {}
        for item in items:
            key = item_key(item)
            wanted[key] = wanted.get(key, 0) + 1
        buckets = {}
        for entry in old_entries:
            key = entry["key"]
            if wanted.get(key, 0) > 0:
                wanted[key] -= 1
                buckets.setdefault(key, []).append(entry)
            else:
                # 立刻收掉，别让它占着 grid 行和新行叠在一帧里
                self._destroy_row_entry(entry)

        new_entries = []
        for index, item in enumerate(items):
            kind, payload, extra = item
            row_number = index + 1
            key = item_key(item)
            pool = buckets.get(key)
            try:
                if pool:
                    entry = pool.pop(0)
                    reuse_entry(entry, row_number, item)
                elif kind == "header":
                    title, codes = extra
                    entry = append_section_header(row_number, payload, title, codes)
                else:
                    entry = append_row(row_number, payload, extra == "child")
            except Exception as error:
                # 单行出错不影响其余行，也不让整表停在「渲染到一半」的状态
                self.report_background_error("表格渲染", error, to_status=False)
                continue
            new_entries.append(entry)
            if entry["row"] is not None:
                self.rows.setdefault(entry["code"], []).append(entry["row"])
            if entry["cell_info"] is not None:
                self.section_vs_cells[entry["group_id"]] = entry["cell_info"]
        for pending in buckets.values():
            for entry in pending:
                self._destroy_row_entry(entry)
        self._row_entries = new_entries
        # 同步画完才登记签名；中间没有 after(1) 分帧，也就不会有「半张表」那一闪
        self._render_signature = signature
        self._render_in_progress = False
        try:
            self.refresh_count(
                shown_count=ctx["shown_count"],
                rest_count=ctx["rest_count"],
                pool=ctx["pool"], candidate=ctx["candidate"],
            )
            if not self._render_user_scrolled:
                self.restore_scroll_ratio(token, scroll_ratio)
            # 行数变了要更新 scrollregion；放 idle 里做，不当场强制一次画面刷新
            self.root.after_idle(self._refresh_scrollregion)
        except tk.TclError:
            pass

    def _refresh_scrollregion(self):
        """差异渲染后重算可滚动范围（只改 canvas 参数，不碰任何行控件）。"""
        canvas = getattr(self, "canvas", None)
        if canvas is None or self.closed:
            return
        try:
            canvas.configure(scrollregion=canvas.bbox("all"))
        except (tk.TclError, TypeError):
            pass

    def set_sort(self, key):
        """点表头排序。选股页用独立的 screen_sort_*，且**绝不触发牛牛写回**。

        `catalyst`（2026-11-20）：只区分"有/无催化剂"两组，组内仍按相对强度降序。
        """
        if key not in {"turnover", "strength", "catalyst", "change", "volume"}:
            return
        mode = getattr(self, "view_mode", VIEW_L)
        screen_view = mode == VIEW_SCREEN
        # catalyst 只在选股页可排序：L 组页若被点到会写回牛牛顺序，必须挡住
        if key == "catalyst" and not screen_view:
            return
        # 涨跌幅 / 盘前成交量只在 ETF 页可排序（只有该页表头有这两列）
        if key in ("change", "volume") and mode != VIEW_ETF:
            return
        if mode == VIEW_ETF:
            # ETF 页只读：排序只影响本地显示，绝不 persist 到 L 名单或写回牛牛
            current_key, current_desc = self.etf_sort_key, self.etf_sort_desc
            new_desc = (not current_desc) if current_key == key else True
            self.etf_sort_key, self.etf_sort_desc = key, new_desc
            self.render_rows()
            return
        current_key = self.screen_sort_key if screen_view else self.sort_key
        current_desc = self.screen_sort_desc if screen_view else self.sort_desc
        new_desc = (not current_desc) if current_key == key else True
        if screen_view:
            self.screen_sort_key, self.screen_sort_desc = key, new_desc
        else:
            self.sort_key, self.sort_desc = key, new_desc
        self.render_rows()
        if screen_view:
            return
        self.persist_sort_order()
        self.schedule_push_sort()

    def get_ordered(self):
        """落盘/写回用的顺序：**与当前在看哪个视图无关**（2026-11-04 晚）。

        「全部」视图改成按概念分组后，若继续拿 `iter_s_sections()` 拼顺序，
        同一份名单会因为「用户当时停在精选还是全部」而写出两种顺序 ——
        后台刷新又会自动落盘，等于切换视图就悄悄改了牛牛里的排序。
        这里固定成一条线：精选（按排序键，RS 降序）优先，其余显示池票跟上。
        最后仍然去重取首次出现位置。
        """
        ordered = [
            code for code in self.featured_codes()
            if code != BENCHMARK_CODE
        ]
        ordered.extend(
            code for code in self.display_codes()
            if code != BENCHMARK_CODE
        )
        if BENCHMARK_CODE in self.display_codes():
            ordered.append(BENCHMARK_CODE)
        return list(dict.fromkeys(ordered))

    def sort_codes(self, codes, metric, descending):
        if metric == "catalyst":
            # 2026-11-20：先按相对强度降序排出组内次序，再稳定分组 →
            # 有催化剂的一组整体在前、组内仍是强到弱；无催化剂的排后面同序。
            ordered = self.sort_codes(codes, "strength", True)
            has, rest = [], []
            for code in ordered:
                info = (getattr(self, "catalysts", None) or {}).get(code) or {}
                (has if str(info.get("label") or "").strip() else rest).append(code)
            return (has + rest) if descending else (rest + has)
        # 2026-11-26：ETF 页是只读镜像页，排序一律跟**显示格同口径**（实时价），
        # 做到「所见即所得」。旧写法涨跌幅按 5M 排序价排、数字却是实时价：
        # 顺序滞后 5 分钟、且系统性偏离显示值（实测 VIXY 显示 +7.27 却按 +8.23 排，
        # XLP +0.90 排在 XLE +0.91 前）→ 用户报「涨跌幅对不上」。
        # L 组 / 选股页的相对强度行序仍用 5M 排序价保持不抖（见下方 else 分支）。
        etf_view = getattr(self, "view_mode", VIEW_L) == VIEW_ETF
        scored = []
        unscored = []
        for index, code in enumerate(codes):
            if metric == "turnover":
                value = self.get_pm_turnover_rate(code)
            elif metric == "change":
                # ETF 涨跌幅排序 = 显示口径（实时价），两者永不打架
                value = self.get_change_vs_prev_close_pct(code)
            elif metric == "volume":
                # ETF 页「盘前成交量」列排序：按盘前成交量（股数），不算换手率
                value = self.get_pm_volume_value(code)
            elif metric == "strength" and etf_view:
                # ETF 相对强度格显示用实时价 → 排序也走实时，与显示一致
                value = self.get_relative_strength(code)
            else:
                # 排序用排序价（5M 收盘），不用实时价 → 行序不会每 30 秒抖一次
                value = self.get_sort_relative_strength(code)
            if value is None:
                unscored.append((index, code))
            else:
                scored.append((value, index, code))
        if descending:
            scored.sort(key=lambda item: (-item[0], item[1]))
        else:
            scored.sort(key=lambda item: (item[0], item[1]))
        return [code for _, _, code in scored] + [code for _, code in unscored]

    def persist_sort_order(self):
        """把当前分栏顺序写回本地 L 名单。

        **只写 L 组成员**：合并单页后 `get_ordered()` 里混着候选票（只在选股池、
        没进 L），照单全收会把候选票当成 L 成员落盘（甚至写回牛牛）。

        **写回只调顺序，绝不增删成员**（2026-11-04 修）：`get_ordered()` 走的是
        显示层，红档票被隐藏后不在其中 —— 旧写法直接拿它覆盖名单，会把红档的 L 票
        静默删掉（后台每次刷新都调本方法，等于开盘后自动删票）。
        没出现在 ordered 里的成员按原名单顺序接在末尾。

        🚨 **但隐藏（Del）的票例外**（2026-11-05）：隐藏是「彻底不盯了」，
        它不该再出现在写回名单里 —— 否则「补回末尾」这条兜底规则会把它
        重新写进牛牛 L 组，等于藏了个寂寞。隐藏票今天不进写回；
        明天名单作废后自动恢复（它本来就还在 L 组里）。
        """
        ordered = self.get_ordered()
        members = list(self.group_stocks(self.group_key))
        feature_hidden = set(getattr(self, "featured_excluded", ()) or ())
        member_set = set(members)
        # 只重排**没被隐藏**的成员
        reordered = [
            code for code in ordered
            if code in member_set and code not in feature_hidden
        ]
        seen = set(reordered)
        reordered.extend(
            code for code in members
            if code not in seen and code not in feature_hidden
        )
        # 隐藏票：留在本地 L 名单里、**原名次不变**（明天名单作废就自动恢复），
        # 但不参与名次重排 —— 否则一次自动排序推送就改变了它的牛牛名次。
        # 做法：以原名单 members 为骨架，非隐藏成员按新顺序填入，隐藏成员留在原位。
        if feature_hidden:
            result = []
            queue = list(reordered)
            queue_set = set(queue)
            for code in members:
                if code in feature_hidden:
                    result.append(code)          # 原位保留
                elif code in queue_set:
                    result.append(queue.pop(0))  # 按新顺序填入
            result.extend(queue)                  # 兜底：不在原名单里的成员
            reordered = result
        if not reordered:
            return False
        return self.persist_pool_order(self.group_key, reordered)

    def persist_pool_order(self, key, ordered=None):
        """把指定名单组的分栏顺序写盘（**与正在看哪一页无关**）。

        停在选股页时 `_run_sorted_sync` 不再整表重建，但 L 组的换手率排序
        仍在后台变。旧实现在选股页直接 return，顺序一直不落盘，
        下次重启回到旧顺序（2026-10-25 审查 中危⑨）。
        """
        stocks = self._groups[key]["stocks"]
        if ordered is None:
            prev_key, prev_view = self.group_key, self.view_mode
            self.group_key, self.view_mode = key, VIEW_FOR_GROUP[key]
            try:
                ordered = self.get_ordered()
            finally:
                self.group_key, self.view_mode = prev_key, prev_view
        # 按分栏顺序保存：各概念/主题栏 → 未分类（栏内已排序）
        if ordered == list(stocks):
            return False
        if not stocks and not ordered:
            # 空组不落盘：防止把「精选栏里的 QQQ」当成票池内容写进文件
            return False
        if not ordered:
            return False
        self._groups[key]["stocks"] = ordered
        return self._save_stock_list(self._groups[key]["stocks_file"], ordered)

    def sync_table_order(self):
        """只有「表格结构」真的变了才重建（2026-11-04 性能）。

        旧判据 `get_ordered() != list(self.rows.keys())` 在扁平精选视图下**永远成立**：
        `get_ordered()` 是精选 + 其余全部 63 只，`rows` 只装当前可见的 27 行 →
        每 30 秒快照回来就把几百个 Tk 控件全销毁重建一遍（实测一次 300~360ms，
        界面明显顿一下），K 线回来还会再来一次。
        数值本身已由 `refresh_turnover_cell` / `refresh_vs_cell` / `refresh_alert_cell`
        就地刷新，所以结构没变时只需刷页头计数。
        """
        if not hasattr(self, "table") or getattr(self, "_render_in_progress", False):
            return
        try:
            # 红档是「要不要显示」的闸门，每轮先重算；否则隐藏状态会停在上次渲染
            self.recompute_red_hidden()
            ctx = self.build_row_items()
        except Exception:
            # 签名算不出来就退回保守做法：重建一次，绝不让界面停在旧表
            self.render_rows()
            return
        # 🔔 新龙头提示：这一轮已经算好 leaders，直接复用（零额外开销）。
        # 挂在同步链路上 → 30 秒快照回来就会检查，不再只等 5 分钟 K 线。
        # 龙头提示比「精选变化」更重要 → 它后写，覆盖同一条提示条。
        leader_parts = self.check_leader_change(ctx.get("leaders"))
        if leader_parts:
            self.show_featured_alert([], [], leader_parts)
        if ctx["signature"] == getattr(self, "_render_signature", None):
            self.refresh_count(
                shown_count=ctx["shown_count"],
                rest_count=ctx["rest_count"],
                pool=ctx["pool"], candidate=ctx["candidate"],
            )
            return
        self.render_rows()

    def schedule_sorted_sync(self, delay_ms=180):
        if self._sort_sync_job is not None:
            try:
                self.root.after_cancel(self._sort_sync_job)
            except tk.TclError:
                pass
        self._sort_sync_job = self.root.after(delay_ms, self._run_sorted_sync)

    def _run_sorted_sync(self):
        self._sort_sync_job = None
        if self.closed:
            return
        # 精选栏变化提示：与上一次渲染的精选栏比对（须在 sync_table_order 之前）
        self.check_featured_change()
        self.sync_table_order()
        # 只更新本地顺序。自动 MOVE_OUT+ADD 写回会清掉牛牛自定义图标；
        # 需要同步顺序时由用户点「写回排序」或表头排序。
        self.persist_sort_order()

    def get_change_vs_prev_close_pct(self, code):
        try:
            # 用 getattr 兜底：属性缺失时返回 None（缺数据 = 不参与判定），
            # 别抛 AttributeError —— 手工造的测试夹具与启动早期都可能是这种状态。
            previous_map = getattr(self, "previous_close", None) or {}
            latest_map = getattr(self, "latest_close", None) or {}
            previous = float(previous_map.get(code))
            latest = float(latest_map.get(code))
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

    def get_relative_strength(self, code):
        stock_pct = self.get_change_vs_prev_close_pct(code)
        qqq_pct = self.get_change_vs_prev_close_pct(BENCHMARK_CODE)
        if stock_pct is None or qqq_pct is None:
            return None
        return stock_pct - qqq_pct

    # ---------- 排序价（5M K 收盘）与显示价（快照现价）分离，2026-10-15 ----------
    def get_sort_price(self, code):
        """排序用价：优先 5 分钟 K 收盘（同一根内恒定 → 排序不抖），否则回退显示价。

        两者偏离过大（多半 5M 卡住/失真）时也回退显示价，避免排序长期停在错误位置。
        """
        sort_value = self.sort_close.get(code)
        latest = self.latest_close.get(code)
        if sort_value is None:
            return latest
        if latest is not None:
            try:
                sort_value = float(sort_value)
                latest = float(latest)
            except (TypeError, ValueError):
                return latest
            if (
                sort_value > 0
                and abs(latest - sort_value) / sort_value > SORT_PRICE_FALLBACK_GAP
            ):
                return latest
        return sort_value

    def get_sort_change_pct(self, code):
        """按**排序价**算涨跌幅（%）。"""
        try:
            previous = float(self.previous_close.get(code))
            latest = float(self.get_sort_price(code))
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

    def get_sort_relative_strength(self, code):
        """按**排序价**算相对强度（**行序专用**，5 分钟粒度、不会抖）。

        🚨 只用于「谁排在第几行」。**不要**拿它做「该不该进精选 / 谁是龙头」
        这类**准入判定** —— 那是 5 分钟前的旧数据，会让盘中刚冲过门槛的票
        最多滞后 5 分钟才被认成龙头（2026-11-05 用户报「精选不更新」）。
        准入判定一律用 `get_entry_relative_strength()`（实时价）。
        """
        stock_pct = self.get_sort_change_pct(code)
        qqq_pct = self.get_sort_change_pct(BENCHMARK_CODE)
        if stock_pct is None or qqq_pct is None:
            return None
        return stock_pct - qqq_pct

    def get_entry_relative_strength(self, code):
        """**准入判定用**的相对强度（实时价，30 秒快照粒度）。

        给「进精选 / 谁是板块龙头」用 —— 这是一次**要不要**的判断，必须用当下
        的价格；用 5 分钟收盘价（`get_sort_relative_strength`）会出现
        「界面显示 +1.5% 已达标，但它还进不了精选」这种滞后。

        行序仍然用 `get_sort_relative_strength`（5 分钟粒度，不抖）——
        两套并存是刻意的：**谁排前面**要稳，**谁有资格**要快。
        """
        return self.get_relative_strength(code)

    def get_group_sort_change(self, codes):
        """板块内按**排序价**的等权平均涨跌幅（%）；用于**分栏先后**，避免栏序抖动。"""
        values = []
        for code in codes:
            value = self.get_sort_change_pct(code)
            if value is not None:
                values.append(value)
        if not values:
            return None
        return sum(values) / len(values)

    def get_group_avg_change(self, codes):
        """组内等权平均涨跌幅（%）；无有效样本时返回 None。"""
        values = []
        for code in codes:
            val = self.get_change_vs_prev_close_pct(code)
            if val is not None:
                values.append(val)
        if not values:
            return None
        return sum(values) / len(values)

    def get_group_avg_turnover(self, codes):
        """组内等权平均换手率（%）；无有效样本时返回 None。"""
        values = []
        for code in codes:
            val = self.get_pm_turnover_rate(code)
            if val is not None:
                values.append(val)
        if not values:
            return None
        return sum(values) / len(values)

    def get_group_relative_strength(self, codes):
        """组内等权平均相对强度；无有效样本时返回 None。"""
        values = []
        for code in codes:
            value = self.get_relative_strength(code)
            if value is not None:
                values.append(value)
        if not values:
            return None
        return sum(values) / len(values)

    def display_vs_qqq(self, code):
        diff = self.get_relative_strength(code)
        if diff is None:
            return "-", self.TEXT_MUTED
        if diff > 0:
            color = self.SIGNAL_GREEN
        elif diff < 0:
            color = self.SIGNAL_RED
        else:
            color = self.TEXT_SECONDARY
        return f"{diff:+.2f}%", color

    # ---------------- ETF 页：涨跌幅 + 中文含义（2026-11-25 晚）----------------
    def etf_label_for(self, code):
        """ETF 股票格里的中文短标签；无条目时回退空串（不显示"未知"）。"""
        return (getattr(self, "_etf_labels", None) or {}).get(code, "")

    def row_name_text(self, code, is_child=False):
        """股票格文本：ETF 页 = 代码 + 中文含义（股票列拉长后一屏看全）；其余页照旧。"""
        name = ("└ " + short_code(code)) if is_child else short_code(code)
        if getattr(self, "view_mode", VIEW_L) == VIEW_ETF and not is_child:
            label = self.etf_label_for(code)
            if label:
                return f"{name} · {label}"
        return name

    def display_change_pct(self, code):
        """涨跌幅格 → (文本, 颜色)。口径与页头 QQQ 完全一致：实时价/昨收-1。"""
        pct = self.get_change_vs_prev_close_pct(code)
        if pct is None:
            return "-", self.TEXT_MUTED
        color = self.SIGNAL_GREEN if pct > 0 else (self.SIGNAL_RED if pct < 0 else self.TEXT_SECONDARY)
        return f"{pct:+.2f}%", color

    def display_group_vs(self, codes):
        diff = self.get_group_relative_strength(codes)
        if diff is None:
            return "-", self.SECTION_FG
        if diff > 0:
            color = self.SIGNAL_GREEN
        elif diff < 0:
            color = self.SIGNAL_RED
        else:
            color = self.SECTION_FG
        return f"{diff:+.2f}%", color

    def section_header_colors(self, group_id):
        """分栏表头底色/字色；「精选」栏用深底白字区分。"""
        if group_id == FEATURED_GROUP_ID:
            return self.FEATURED_HEADER_BG, self.FEATURED_HEADER_FG
        return self.SECTION_BG, self.SECTION_FG

    def section_vs_display(self, group_id, codes):
        """分栏表头相对强度文本/颜色（精选栏深底，绿/红换成亮色保证可读）。"""
        text, color = self.display_group_vs(codes)
        if group_id == FEATURED_GROUP_ID:
            if color == self.SIGNAL_GREEN:
                color = self.FEATURED_UP
            elif color == self.SIGNAL_RED:
                color = self.FEATURED_DOWN
            else:
                color = self.FEATURED_HEADER_FG
        return text, color

    def refresh_section_headers(self):
        if not self.is_pool_view() or not self.section_vs_cells:
            self.refresh_count()
            return
        for group_id, title, codes in self.iter_s_sections():
            info = self.section_vs_cells.get(group_id)
            if info is None:
                continue
            left = info.get("left")
            header_title = info.get("title") or title
            # 票数在段标题条的**子 Label**上（不是标题文字的一部分），两处都要刷
            self._config_cell(left, text=f"  {header_title}")
            self._config_cell(info.get("count"), text=f"{len(codes)} 只")
            vs = info.get("vs")
            if vs is not None and group_id is not None:
                vs_text, vs_color = self.section_vs_display(group_id, codes)
                self._config_cell(vs, text=vs_text, fg=vs_color)
        self.refresh_count()

    def get_pm_volume_value(self, code):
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
        try:
            value = float(self.float_shares.get(code))
        except (TypeError, ValueError):
            return None
        if not pd.notna(value) or value <= 0:
            return None
        return value

    def get_pm_turnover_rate(self, code):
        volume = self.get_pm_volume_value(code)
        shares = self.get_float_shares_value(code)
        if volume is None or shares is None:
            return None
        return volume / shares * 100.0

    def display_turnover_cell(self, code):
        # 2026-11-26 用户口径：ETF 页这一列只要「盘前成交量」，不算换手率、
        # 不上红黄绿分档色（成交量没有换手率那套 <1/1~3/≥3 的分档语义）。
        # 放在这里按 view 分流，让新建行 / 复用行 / 30s 快照刷新三个调用点
        # 自动全走同一口径，不必各改一遍。
        if getattr(self, "view_mode", VIEW_L) == VIEW_ETF:
            volume = self.get_pm_volume_value(code)
            if volume is None:
                return "-", self.TEXT_MUTED, self.NORMAL_BG
            return format_share_volume(volume), self.TEXT_PRIMARY, self.NORMAL_BG
        rate = self.get_pm_turnover_rate(code)
        volume = self.get_pm_volume_value(code)
        if rate is None:
            if volume is not None:
                return f"—/{format_share_volume(volume)}", self.TEXT_MUTED, self.NORMAL_BG
            return "-", self.TEXT_MUTED, self.NORMAL_BG
        text = format_pm_turnover_display(rate, volume)
        colors = turnover_rate_colors(rate)
        if colors is None:
            return text, self.TEXT_MUTED, self.NORMAL_BG
        fg, bg = colors
        return text, fg, bg

    def _config_cell(self, widget, **kwargs):
        if widget is None:
            return
        try:
            if widget.winfo_exists():
                widget.config(**kwargs)
                # 名字格右上角的板块角标是子 Label，父格换底色时它不会自动跟，
                # 不刷就会在选中蓝/常亮墨绿上留一块白斑（`attach_sector_badge`）。
                badge = getattr(widget, "_badge", None)
                if badge is not None and badge.winfo_exists() and "bg" in kwargs:
                    bg = kwargs["bg"]
                    on_dark = bg == ALERT_STAND_BG
                    # 可展开的角标是蓝色的（蓝色 = 能点），换底色时别把这点刷没
                    if getattr(widget, "_badge_expandable", False) and not on_dark:
                        badge_fg = self.ACCENT_BLUE
                    else:
                        badge_fg = BADGE_FG_ON_DARK if on_dark else BADGE_FG
                    badge.config(bg=bg, fg=badge_fg)
        except tk.TclError:
            pass

    def refresh_turnover_cell(self, code):
        rows = self.rows.get(code)
        if not rows:
            return
        text, color, bg = self.display_turnover_cell(code)
        for row in rows:
            self._config_cell(row.get("volume"), text=text, fg=color, bg=bg)

    def refresh_vs_cell(self, code):
        rows = self.rows.get(code)
        if not rows:
            return
        text, color = self.display_vs_qqq(code)
        for row in rows:
            self._config_cell(row.get("vs_qqq"), text=text, fg=color)

    def refresh_change_cell(self, code):
        """ETF 页涨跌幅格就地刷新（30 秒快照回来后调用）。"""
        rows = self.rows.get(code)
        if not rows:
            return
        text, color = self.display_change_pct(code)
        for row in rows:
            if row.get("change") is not None:
                self._config_cell(row["change"], text=text, fg=color)

    def refresh_all_vs(self):
        for code in self.pool_codes():
            self.refresh_vs_cell(code)
            self.refresh_change_cell(code)
        self.refresh_section_headers()
        self.paint_header_status()
        self.schedule_sorted_sync()

    # ---------------- 价格提醒（三条判定线）----------------
    # 方案 B（用户指定）：独立订阅 K_1M + 短周期轮询，不复用 30 秒快照。
    # 基准任务（每 5 分钟）算「当日盘前高低 / 昨高昨低昨收」；
    # 轻量轮询（每 10 秒）取最后 ALERT_POLL_BARS 根 1 分钟 K，三条线各判各的：
    #   盘前高（上破）：1 分钟收盘站上 → **股票名**格高亮；5 分钟收盘跌回 → 熄灯
    #                   同一根 K 触及该线 → 「盘前高」格 绿闪 60 秒（机制同盘前低，颜色不同）
    #   盘前低（下破）：当根 low ≤ 线 → 「盘前低」格 橙闪 60 秒（可手动改价）
    #   昨低  （下破）：同上，用昨日正常盘低点（只读）
    # 判定只在 09:26~16:00 做（盘子里的 K），盘前高低点在盘前会自触发（见 alerts 常量注释）。

    def _load_alert_prices_for_session(self):
        """读两条线的手动覆盖价，但**只认今天的** → (上破线, 下破线)。

        手动价是「当天的临时覆盖」：文件里记了生效日（`# session_day=YYYY-MM-DD`），
        不是今天 → 两条线全部丢弃，回到自动基准（盘前高 / 盘前低）。
        旧版文件没有生效日 → 也当作过期（旧的手动价不该永久压着自动基准）。
        """
        up, down, day = load_alert_config(ALERT_PRICES_FILE)
        if not up and not down:
            return {}, {}
        today = str(self.session_day)
        if day == today:
            return up, down
        # 过期：清掉文件里的手动价，避免下次启动又读到
        try:
            save_alert_prices(ALERT_PRICES_FILE, {}, session_day=today)
        except Exception:
            pass
        print(f"提醒价：手动价已过期（{day or '无日期'} != {today}），两条线恢复自动基准")
        return {}, {}

    def effective_alert_price(self, code):
        """上破线（生效值）：手动覆盖优先，否则当日盘前高点；都没有 → None。"""
        price = self.alert_user_prices.get(code)
        if price is not None:
            return price
        metrics = self.alert_metrics.get(code) or {}
        return metrics.get("pm_high")

    def effective_down_price(self, code):
        """下破线（生效值）：手动覆盖优先，否则当日盘前低点；都没有 → None。"""
        price = self.alert_user_down_prices.get(code)
        if price is not None:
            return price
        metrics = self.alert_metrics.get(code) or {}
        return metrics.get("pm_low")

    def down_alert_lines(self, code):
        """这只票要盯的下破线 → [(tag, 名称, 价), ...]。

        两条：
          * 盘前低 —— 当日盘前低点，可手动覆盖
          * 昨低   —— 昨日正常盘的低点，只读（每天自动变，存下来第二天就过期）
        基准第一次算完之前只有盘前低这条在工作；两条价相同时只留一条（避免同格闪两次）。
        """
        metrics = self.alert_metrics.get(code) or {}
        lines = []
        pm_low = self.effective_down_price(code)
        if pm_low is not None:
            lines.append((ALERT_LINE_PM_LOW, "盘前低", pm_low))
        y_low = metrics.get("last_reg_low")
        if y_low is not None:
            if pm_low is None or abs(float(y_low) - float(pm_low)) > 1e-9:
                lines.append((ALERT_LINE_Y_LOW, "昨低", y_low))
        return lines

    def alert_up_display(self, code):
        """「盘前高」单元格 → (文本, 颜色)。手动改过的用蓝色区分自动值。"""
        price = self.effective_alert_price(code)
        if price is None:
            return "-", self.TEXT_MUTED
        text = f"{price:.2f}"
        color = self.ACCENT_BLUE if code in self.alert_user_prices else self.TEXT_PRIMARY
        return text, color

    def alert_down_display(self, code):
        """「盘前低」单元格 → (文本, 颜色)。手动改过的用蓝色区分自动值。

        昨低不是这一格显示的（它是第二道下破线，只读、自动跟随），
        要看得去右键菜单 —— 一格塞两个数会让行高翻倍，47 只票太长。
        """
        price = self.effective_down_price(code)
        if price is None:
            return "-", self.TEXT_MUTED
        text = f"{price:.2f}"
        color = (
            self.ACCENT_BLUE if code in self.alert_user_down_prices else self.TEXT_PRIMARY
        )
        return text, color

    def _apply_flash_bg(self, code, side=ALERT_MODE_DOWN):
        """触及闪灯底色：两色交替，到期回到常态。

        颜色按方向分（2026-11-04 起不一样）：
          * down（盘前低 / 昨低）→ **橙 ↔ 浅橙**
          * up  （触及盘前高）  → **绿 ↔ 浅绿**（用户指定：向上突破用绿色闪）

        落点也按方向分（各占一格，互不擦除）：
          * down → 「盘前低」格
          * up   → 「盘前高」格
        上破的**常亮**落在股票名格（`_apply_stand_bg`），所以这两格可以同时亮。
        """
        store = self._flash_store(side)
        entry = store.get(code)
        if entry is None:
            bg = self.NORMAL_BG
        else:
            counter = entry[1]
            if side == ALERT_MODE_UP:
                bg = ALERT_FLASH_UP_BG if counter % 2 == 0 else ALERT_FLASH_UP_BG_ALT
            else:
                bg = ALERT_FLASH_BG if counter % 2 == 0 else ALERT_FLASH_BG_ALT
        cell_key = "price" if side == ALERT_MODE_UP else "price_down"
        for row in self.rows.get(code, []):
            self._config_cell(row.get(cell_key), bg=bg)

    def _apply_stand_bg(self, code):
        """上破常亮：「股票名」格 深墨绿底 + 白字。

        2026-11-04 用户要求挪到**名字**上（原先是「盘前高」价格格）：
        名字是扫读第一落点，绿名字 = 此刻价格还在盘前高之上；价格格腾出来给
        「触及」闪灯（`_apply_flash_bg(..., ALERT_MODE_UP)`），状态与事件各占一格。
        关灯后恢复选中色 / 常态色（不能一律刷成 NORMAL_BG，会丢掉多选高亮）。
        """
        standing = bool(self.alert_stand.get(code))
        for row in self.rows.get(code, []):
            # 选股页（有 catalyst 格）不显示价格提醒状态：站上盘前高也不染名字格
            alert_row = row.get("catalyst") is None
            if standing and alert_row:
                bg, fg = ALERT_STAND_BG, ALERT_STAND_FG
            else:
                selected = code in self.selected_codes
                bg = self.SELECTED_BG if selected else self.NORMAL_BG
                # 展开出来的板块子行用浅一档字色（从属关系要看得出来）
                fg = self.TEXT_SECONDARY if row.get("child") else self.TEXT_PRIMARY
            self._config_cell(row.get("code"), bg=bg, fg=fg)

    def refresh_alert_cell(self, code):
        rows = self.rows.get(code)
        if not rows:
            return
        up_text, up_color = self.alert_up_display(code)
        down_text, down_color = self.alert_down_display(code)
        for row in rows:
            self._config_cell(row.get("price"), text=up_text, fg=up_color)
            self._config_cell(row.get("price_down"), text=down_text, fg=down_color)
        # 上色放在改文字之后：闪灯只动底色，常亮接管名字格的 bg+fg
        self._apply_stand_bg(code)
        self._apply_flash_bg(code, ALERT_MODE_DOWN)
        self._apply_flash_bg(code, ALERT_MODE_UP)

    def refresh_all_alert_cells(self):
        for code in self.pool_codes():
            self.refresh_alert_cell(code)

    def edit_alert_price(self, code, side=ALERT_MODE_UP):
        """改某条线的手动价（持久化）。留空 = 该线恢复默认。

        `side` 决定改哪条线，**语义固定**（不再按填的数去猜上破还是下破）：
          up   → 盘前高（默认当日盘前高点）：1 分钟**收盘站上**→ 名称高亮，5 分钟收盘跌回才熄；
                 价格**触及**该线 → 「盘前高」格闪灯 60 秒
          down → 盘前低（默认当日盘前低点）：最低价**触及**就闪灯 60 秒
        两条线各自独立落盘，互不影响。
        """
        if self.closed:
            return
        metrics = self.alert_metrics.get(code) or {}
        if side == ALERT_MODE_DOWN:
            seed = self.alert_user_down_prices.get(code) or metrics.get("pm_low")
            title = "盘前低（下破提醒）"
            prompt = (
                f"{short_code(code)} 盘前低（美元）\n"
                "最低价触及就闪灯 60 秒（影线碰到也算）\n"
                "留空 = 恢复默认「当日盘前低点」"
            )
        else:
            seed = self.alert_user_prices.get(code) or metrics.get("pm_high")
            title = "盘前高（突破提醒）"
            prompt = (
                f"{short_code(code)} 盘前高（美元）\n"
                "1 分钟收盘站上 → 股票名高亮；5 分钟收盘跌回 → 熄灭\n"
                "价格触及这条线 → 「盘前高」格闪灯 60 秒\n"
                "留空 = 恢复默认「当日盘前高点」"
            )
        initial = f"{seed:.2f}" if seed else ""
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        try:
            result = simpledialog.askstring(
                title,
                prompt,
                initialvalue=initial,
                parent=self.root,
            )
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if result is None:
            return
        text = str(result).strip()
        if not text:
            self.clear_alert_price(code, side)
            return
        try:
            price = float(text)
        except ValueError:
            self.set_sync_status("提醒价必须是数字", error=True)
            return
        self.apply_alert_price(code, price, side)

    def _save_alert_pair(self):
        """两条线一起落盘（共用一个文件 + 同一个生效日）。"""
        return save_alert_prices(
            ALERT_PRICES_FILE,
            self.alert_user_prices,
            session_day=str(self.session_day),
            down_map=self.alert_user_down_prices,
        )

    def _reset_down_dedup(self, code):
        """清掉这只票**两条下破线**的去重记录（改线 / 恢复默认后要重新判）。"""
        for tag in (ALERT_LINE_PM_LOW, ALERT_LINE_Y_LOW):
            self.alert_last_bar.pop((code, tag), None)

    def _reset_up_dedup(self, code):
        """清掉盘前高那条线（常亮状态 + 触及去重 + 正在闪的灯）。

        改线后必须清：旧线的「已触及」记录会让新线在**同一根 K** 上不再报；
        停留在旧线位置的闪灯也应该立刻停（它现在指的已经不是这条线了）。
        """
        self.alert_stand.pop(code, None)
        self.alert_last_bar.pop((code, ALERT_LINE_PM_HIGH), None)
        self._flash_store(ALERT_MODE_UP).pop(code, None)
        self._apply_flash_bg(code, ALERT_MODE_UP)

    def apply_alert_price(self, code, price, side=ALERT_MODE_UP):
        """把某条线的手动价落地（校验 → 存 → 清该线的旧状态 → 重绘）。"""
        if self.closed:
            return
        try:
            price = float(price)
        except (TypeError, ValueError):
            return
        if not 0 < price < 100_000:
            self.set_sync_status("提醒价超出合理范围", error=True)
            return
        if side == ALERT_MODE_DOWN:
            self.alert_user_down_prices[code] = price
            # 下破是事件：去重键挂在「那一根 K」上，改线要清掉重判
            self._reset_down_dedup(code)
        else:
            self.alert_user_prices[code] = price
            # 上破是状态 + 事件：清掉旧线的常亮/去重/闪灯，下一次轮询（10 秒内）按新线重算
            self._reset_up_dedup(code)
        if not self._save_alert_pair():
            self.set_sync_status("提醒价已改，但写盘失败（下次启动会丢）", error=True)
        self.alert_fired.discard(code)
        self.refresh_alert_cell(code)
        if side == ALERT_MODE_DOWN:
            self.set_sync_status(f"{short_code(code)} 盘前低设为 {price:.2f}（触及闪灯 60 秒）")
        else:
            self.set_sync_status(
                f"{short_code(code)} 盘前高设为 {price:.2f}"
                "（站上→名称高亮；触及→闪灯 60 秒；10 秒内重判）"
            )

    def clear_alert_price(self, code, side=ALERT_MODE_UP):
        """清除某条线的手动价 → 回到默认（上破=当日盘前高，下破=当日盘前低）。"""
        if side == ALERT_MODE_DOWN:
            store, label, default_name = (
                self.alert_user_down_prices, "盘前低", "当日盘前低点"
            )
        else:
            store, label, default_name = self.alert_user_prices, "盘前高", "当日盘前高点"
        if code not in store:
            self.set_sync_status(f"{short_code(code)} {label}本来就是默认{default_name}")
            return
        store.pop(code, None)
        if side == ALERT_MODE_DOWN:
            self._reset_down_dedup(code)
        else:
            self._reset_up_dedup(code)
        self.alert_fired.discard(code)
        self._save_alert_pair()
        self.refresh_alert_cell(code)
        self.set_sync_status(f"{short_code(code)} {label}已恢复默认（{default_name}）")

    def show_alert_price_menu(self, event, code, side=None):
        """右键价格格：两条线各改各的、各自恢复默认，底部列出当前基准。

        `side` 只用来决定菜单顺序（从「盘前低」列点开就把下破那组排前面），
        不影响能做什么 —— 两列点开都是完整的菜单，少一次挪鼠标。
        """
        if self.closed:
            return
        metrics = self.alert_metrics.get(code) or {}
        up_price = self.effective_alert_price(code)
        down_price = self.effective_down_price(code)
        y_low = metrics.get("last_reg_low")
        menu = tk.Menu(self.root, tearoff=0)

        # 从哪一列点的右键，就把那一列的菜单项排前面（减少误点改错线）
        up_first = side != ALERT_MODE_DOWN
        up_items = [
            (
                "改盘前高…（站上→名称高亮 · 触及→闪灯 · "
                + ("手动" if code in self.alert_user_prices else "自动")
                + (f" {up_price:.2f}）" if up_price else "）"),
                lambda: self.edit_alert_price(code, ALERT_MODE_UP),
            ),
            (
                "盘前高恢复默认（当日盘前高点）",
                lambda: self.clear_alert_price(code, ALERT_MODE_UP),
            ),
        ]
        down_items = [
            (
                "改盘前低…（触及闪灯 60 秒 · "
                + ("手动" if code in self.alert_user_down_prices else "自动")
                + (f" {down_price:.2f}）" if down_price else "）"),
                lambda: self.edit_alert_price(code, ALERT_MODE_DOWN),
            ),
            (
                "盘前低恢复默认（当日盘前低点）",
                lambda: self.clear_alert_price(code, ALERT_MODE_DOWN),
            ),
        ]
        groups = [up_items, down_items] if up_first else [down_items, up_items]
        for index, items in enumerate(groups):
            if index:
                menu.add_separator()
            for label, command in items:
                menu.add_command(label=label, command=command)

        info = []
        if metrics.get("pm_high"):
            info.append(f"盘前高 {metrics['pm_high']:.2f}")
        if metrics.get("pm_low"):
            info.append(f"盘前低 {metrics['pm_low']:.2f}")
        if metrics.get("last_reg_high"):
            info.append(f"昨高 {metrics['last_reg_high']:.2f}")
        if y_low:
            info.append(f"昨低 {y_low:.2f}（也盯，触及同样闪灯）")
        if metrics.get("last_reg_close"):
            info.append(f"昨收 {metrics['last_reg_close']:.2f}")
        if info:
            menu.add_separator()
            menu.add_command(label=" · ".join(info), state="disabled")
        menu.add_command(
            label=(
                "状态：名称高亮中（已站上盘前高）" if self.alert_stand.get(code)
                else "状态：未站上盘前高"
            ),
            state="disabled",
        )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def trigger_alert_flash(self, code, kind=ALERT_MODE_DOWN, text=None):
        """某条线被**触及** → 对应价格格两色交替闪 60 秒（事件）。

        两个方向同一套机制、不同落点、**不同颜色**：
          * down（跌破盘前低 / 昨低）→「盘前低」格 橙 ↔ 浅橙
          * up  （触及盘前高）      →「盘前高」格 绿 ↔ 浅绿（用户 2026-11-04 指定）
        上破的「现在还在线上方」是另一个机制（`_apply_stand_bg` 点亮名字格），
        两者可以同时成立：名字绿 + 高格闪 = 刚触及且已站上。

        `text` 可由调用方指定（一条 K 同时跌破盘前低和昨低时合并成一句）。
        """
        if self.closed:
            return
        self.alert_fired.add(code)
        store = self._flash_store(kind)
        store[code] = (
            time.monotonic() + ALERT_FLASH_MS / 1000.0,
            0,
            kind,
        )
        self._apply_flash_bg(code, kind)
        if text is None:
            if kind == ALERT_MODE_UP:
                price = self.effective_alert_price(code)
                text = (
                    f"{short_code(code)} 触及盘前高 {price:.2f}"
                    if price is not None
                    else f"{short_code(code)} 触及盘前高"
                )
            else:
                price = self.effective_down_price(code)
                text = (
                    f"{short_code(code)} 触及盘前低 {price:.2f}"
                    if price is not None
                    else f"{short_code(code)} 触及下破线"
                )
        self.set_sync_status(text)
        self._ensure_flash_timer()

    def _ensure_flash_timer(self):
        """确保闪灯心跳在跑（多只票同时触发也只起一条链）。"""
        if self.closed or self._alert_flash_job is not None:
            return
        try:
            self._alert_flash_job = self.root.after(
                ALERT_FLASH_INTERVAL_MS, self.alert_flash_tick
            )
        except tk.TclError:
            self._alert_flash_job = None

    def _flash_store(self, side):
        """取某个方向正在闪灯的字典（上/下破各一个）。

        用 getattr 兜底而不是直接取属性：闪灯心跳是 UI 定时链路，
        缺一个属性就把整条 after 链炸掉，代价太大（宁可当场补一个空字典）。
        """
        name = "alert_flashing_up" if side == ALERT_MODE_UP else "alert_flashing"
        store = getattr(self, name, None)
        if store is None:
            store = {}
            setattr(self, name, store)
        return store

    def _flash_stores(self):
        """两个方向的闪灯字典 → ((store, side), ...)：下破落「盘前低」格，上破落「盘前高」格。"""
        return (
            (self._flash_store(ALERT_MODE_DOWN), ALERT_MODE_DOWN),
            (self._flash_store(ALERT_MODE_UP), ALERT_MODE_UP),
        )

    def alert_flash_tick(self):
        """闪灯心跳：交替底色，到期恢复常态（两个方向各走各的到期）。"""
        self._alert_flash_job = None
        if self.closed:
            return
        now = time.monotonic()
        alive = False
        for store, side in self._flash_stores():
            for code in list(store):
                expiry, counter, direction = store[code]
                if now >= expiry:
                    store.pop(code, None)
                else:
                    store[code] = (expiry, counter + 1, direction)
                    alive = True
                self._apply_flash_bg(code, side)
        if alive:
            self._ensure_flash_timer()

    def alert_base_codes(self):
        """要算提醒基准的代码 = 全池（L 组 + 选股页）+ 手动设过价的票，去重。

        基准任务是「盘前高低 / 昨高昨低昨收」的唯一来源 —— 提醒价列在两个页签都要显示，
        只算 L 组会让选股页的票一直显示 `-`（2026-10-27 实测：47 只里 23 只如此）。
        手动设过任意一条线的票也一并算上（哪怕它已经不在池子里）。

        🚨 **隐藏的票要排除**（2026-11-05）：隐藏 = 彻底不盯了，不该再为它
        拉 K 线算基准（那会白占富途订阅额度）。但「手动设过价」的票优先保留 ——
        你特意设了线，说明你还盯着它。
        """
        feature_hidden = set(getattr(self, "featured_excluded", ()) or ())
        codes = [
            code for code in self.pool_codes()
            if code not in feature_hidden
        ]
        extras = list(getattr(self, "alert_user_prices", ()) or ()) + list(
            getattr(self, "alert_user_down_prices", ()) or ()
        )
        for code in extras:
            if code not in codes:
                codes.append(code)
        return codes

    def alert_poll_codes(self):
        """需要盯 1 分钟 K 的代码：池子里任一条线有生效值就盯（盘前高 / 盘前低 / 昨低）。
        全部来自 `alert_base_codes()`，复用已订阅的 K_1M，不额外占富途额度。
        """
        codes = []
        for code in self.alert_base_codes():
            if (
                self.effective_alert_price(code) is not None
                or self.effective_down_price(code) is not None
                or (self.alert_metrics.get(code) or {}).get("last_reg_low") is not None
            ):
                codes.append(code)
        return codes

    def schedule_alert_base_refresh(self):
        """基准任务：拉 1 分钟 K（算当日盘前高低）+ 日 K（算昨高昨低昨收）。

        覆盖范围 = **全池**（L 组 + 选股页），不只是 L 组：
        旧写法只取 `all_group_codes()`，选股页里那些不在 L 组的票（实测 47 只里 23 只）
        提醒价列永远是 `-` —— 因为基准压根没算过它们。
        实测成本（OpenD 已缓存）：24 只 0.58s → 47 只 1.13s，跑在后台线程，可忽略。
        """
        if self.closed or self._alert_job_running:
            return
        codes = self.alert_base_codes()
        if not codes or compute_session_metrics is None:
            return
        self._alert_job_running = True
        session_day = self.session_day

        def work(ctx):
            # ⚠️ 富途正股订阅额度是**全局共享**的（总额度 100、期权 20）：
            #   · 每只股票 × 每种 K 线类型 = 1 个额度（订阅才耗额度，拉取不耗）
            #   · 额度是全局的，多个连接一起抢；本连接 close() 只回收自己那份
            # 旧写法「47 只 × (K_1M + K_DAY)」= 94 额度，加上 5 分钟 K 线任务直接超限
            # → subscribe 返回非 RET_OK → 整轮基准作废 → 提醒价全显示 `-`
            # （2026-10-27 实测事故，错误日志：「订阅额度不足（已用正股额度：32/100）」）
            #
            # 现在：**只订阅 K_1M**（47 额度，与轮询任务互斥、加上 5M 任务峰值 < 60）；
            #       日 K 走 `request_history_kline` —— 零额度，限频 60 次/30s（47 次安全）。
            # 注意 1M **不能**改用 request_history_kline（实测会被截断到 40 根，算不出盘前段）。
            subscribed = set()
            problems = []

            def _subscribe(target):
                try:
                    return ctx.subscribe(
                        target,
                        [SubType.K_1M],
                        subscribe_push=False,
                        extended_time=True,
                        session=Session.ETH,
                    )
                except TypeError:
                    try:
                        return ctx.subscribe(
                            target,
                            [SubType.K_1M],
                            subscribe_push=False,
                            session=Session.ETH,
                        )
                    except TypeError:
                        return ctx.subscribe(target, [SubType.K_1M], subscribe_push=False)

            ret, message = _subscribe(codes)
            if ret == RET_OK:
                subscribed.update(codes)
            else:
                # 整块失败不废全池：分块重试（20 只一块），失败块记下来跳过
                for start in range(0, len(codes), 20):
                    chunk = codes[start:start + 20]
                    r2, m2 = _subscribe(chunk)
                    if r2 == RET_OK:
                        subscribed.update(chunk)
                    else:
                        problems.append(f"{chunk[0]}…{chunk[-1]}：{m2}")

            # 日 K（昨高/昨低/昨收）：零额度接口，限频 60 次/30s
            daily_map = {}
            now_et = eastern_now()
            start_str = (now_et - timedelta(days=14)).strftime("%Y-%m-%d")
            end_str = now_et.strftime("%Y-%m-%d %H:%M:%S")
            has_rhk = hasattr(ctx, "request_history_kline")
            if has_rhk:
                for code in codes:
                    try:
                        res = ctx.request_history_kline(
                            code=code,
                            start=start_str,
                            end=end_str,
                            ktype=SubType.K_DAY,
                            max_count=10,
                            extended_time=True,
                            session=Session.ETH,
                        )
                    except Exception as error:
                        print(f"{code} 日K 拉取异常：{error}")
                        continue
                    if not res or res[0] != RET_OK:
                        # 限频失败不致命：昨高昨低昨收会自动退回 1M 段内统计
                        continue
                    try:
                        frame = prepare_kline_data(res[1])
                    except Exception as error:
                        print(f"{code} 日K 解析异常：{error}")
                        continue
                    if frame is not None and not frame.empty:
                        daily_map[code] = frame

            results = {}
            for code in codes:
                if code not in subscribed:
                    continue
                try:
                    ret1, d1 = ctx.get_cur_kline(
                        code=code, num=1000, ktype=SubType.K_1M, autype=PRICE_AUTYPE
                    )
                except Exception as error:
                    print(f"{code} 提醒基准拉取异常：{error}")
                    continue
                if ret1 != RET_OK:
                    continue
                m1 = prepare_kline_data(d1)
                if m1 is None or m1.empty:
                    continue
                m2 = daily_map.get(code)
                try:
                    results[code] = compute_session_metrics(m1, m2, session_date=session_day)
                except Exception as error:
                    print(f"{code} 提醒基准计算异常：{error}")
            if problems:
                print(f"提醒基准：部分订阅失败（{len(problems)} 块）：{problems[0]}")
            if not subscribed:
                # 一只都订不到 → 明确报错（多半是订阅额度被抢光），别静默出个空基准
                return ("__error__", f"1分钟K 订阅失败（额度不足？）：{message}")
            return results

        def done(result):
            self._alert_job_running = False
            self._alert_base_at = time.monotonic()
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.report_background_error("提醒基准", result[1])
                return
            if not isinstance(result, dict):
                return
            if self.session_day != session_day:
                # 跨 04:00 会话翻转：昨天的基准值整体丢弃
                return
            self.alert_metrics.update(result)
            self.refresh_all_alert_cells()

        self.run_futu_background(work, done, label="提醒基准")

    def schedule_alert_poll(self):
        """轮询任务：只看最后两根 1 分钟 K，判断是否穿过提醒价。"""
        if self.closed or self._alert_job_running or detect_cross is None:
            return
        codes = self.alert_poll_codes()
        if not codes:
            return
        self._alert_job_running = True
        session_day = self.session_day

        def work(ctx):
            def _subscribe(target):
                try:
                    return ctx.subscribe(
                        target,
                        [SubType.K_1M],
                        subscribe_push=False,
                        extended_time=True,
                        session=Session.ETH,
                    )
                except TypeError:
                    try:
                        return ctx.subscribe(
                            target,
                            [SubType.K_1M],
                            subscribe_push=False,
                            session=Session.ETH,
                        )
                    except TypeError:
                        return ctx.subscribe(target, [SubType.K_1M], subscribe_push=False)

            # 额度是全局共享的（正股总额度 100）：整块失败不废全池，分块重试
            subscribed = set()
            ret, message = _subscribe(codes)
            if ret == RET_OK:
                subscribed.update(codes)
            else:
                for start in range(0, len(codes), 20):
                    chunk = codes[start:start + 20]
                    r2, _m2 = _subscribe(chunk)
                    if r2 == RET_OK:
                        subscribed.update(chunk)
            results = []
            for code in codes:
                if code not in subscribed:
                    continue
                try:
                    ret, data = ctx.get_cur_kline(
                        code=code, num=ALERT_POLL_BARS, ktype=SubType.K_1M,
                        autype=PRICE_AUTYPE,
                    )
                except Exception as error:
                    print(f"{code} 提醒轮询异常：{error}")
                    continue
                if ret != RET_OK:
                    continue
                frame = prepare_kline_data(data)
                if frame.empty or "high" not in frame.columns:
                    continue
                frame = frame.dropna(subset=["high", "low"]).sort_values("_datetime")
                if len(frame) < 2:
                    continue
                bars = []
                for _, row in frame.tail(ALERT_POLL_BARS).iterrows():
                    close_value = pd.to_numeric(row.get("close"), errors="coerce")
                    bars.append(
                        (
                            str(row.get("time_key", "")),
                            float(row["high"]),
                            float(row["low"]),
                            None if pd.isna(close_value) else float(close_value),
                        )
                    )
                results.append((code, bars))
            return results

        def done(result):
            self._alert_job_running = False
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.report_background_error("提醒轮询", result[1])
                return
            if not isinstance(result, list):
                return
            if self.session_day != session_day:
                return
            for item in result:
                code, bars = item[0], item[1]
                if not bars:
                    continue
                # 只认**正常盘**（09:26~16:00）且**当天**的 K：
                # 盘前高低点在盘前跟着价格自己跳，拿盘前 K 判必然自触发误报；
                # 停牌/行情延迟时最新几根可能还停在昨天，不按日期隔离会拿昨天的 K 判今天。
                if filter_regular_bars is not None:
                    bars = filter_regular_bars(bars, session_day)
                if len(bars) < 2:
                    continue

                # ---- 盘前高：状态（1 分钟收盘点亮名字 / 5 分钟收盘熄灭）----
                up_price = self.effective_alert_price(code)
                if up_price is not None and stand_state is not None:
                    state = stand_state(bars, up_price)
                    if state is not None and state != self.alert_stand.get(code):
                        self.alert_stand[code] = state
                        self._apply_stand_bg(code)
                        # 只在**点亮**时说一句：熄灭时名字底色自己变回去，看得见；
                        # 而且贴着线来回磨时（实测 AAPL 一天翻转 18 次）
                        # 每次翻转都写状态栏会把订单推送之类的重要信息挤掉。
                        if state:
                            self.set_sync_status(
                                f"{short_code(code)} 站上盘前高 {up_price:.2f}（名称高亮）"
                            )

                # ---- 盘前高：触及 = 事件（与「触及盘前低」完全同一套闪灯机制）----
                # 上一根已经碰过就不重复报（`detect_cross` 内建），这里再按「哪一根 K」
                # 去重一次：价格贴着线来回磨时，同一根的多次轮询只闪一次。
                if up_price is not None and evaluate_alert_bars is not None:
                    triggered, judge_key = evaluate_alert_bars(bars, up_price, "touch")
                    if triggered and judge_key is not None:
                        key = (code, ALERT_LINE_PM_HIGH)
                        state = self.alert_last_bar.get(key)
                        if state is None or state["key"] != judge_key:
                            state = {"key": judge_key, "fired": False}
                            self.alert_last_bar[key] = state
                        if not state["fired"]:
                            state["fired"] = True
                            self.trigger_alert_flash(
                                code,
                                ALERT_MODE_UP,
                                text=f"{short_code(code)} 触及盘前高 {up_price:.2f}",
                            )

                # ---- 下破：两条线各判各的，触及闪灯 = 事件 ----
                if evaluate_alert_bars is None:
                    continue
                lines = self.down_alert_lines(code)
                hits = []
                for tag, name, price in lines:
                    triggered, judge_key = evaluate_alert_bars(bars, price, "touch")
                    if not triggered or judge_key is None:
                        continue
                    # 去重键是 (票, 哪条线)：两条线在同一根 K 里同时跌破时要各报各的，
                    # 只用 code 当键会让第二条被「这根已经报过」挡掉（漏报）
                    key = (code, tag)
                    state = self.alert_last_bar.get(key)
                    if state is None or state["key"] != judge_key:
                        self.alert_last_bar[key] = {"key": judge_key, "fired": False}
                    elif state["fired"]:
                        continue
                    self.alert_last_bar[key]["fired"] = True
                    hits.append(f"{name} {price:.2f}")
                if hits:
                    self.trigger_alert_flash(
                        code,
                        ALERT_MODE_DOWN,
                        text=f"{short_code(code)} 跌破 {' / '.join(hits)}",
                    )

        self.run_futu_background(work, done, label="提醒轮询")

    def alert_timer(self):
        """提醒定时器：每 10 秒轮询一次；基准每 5 分钟重算一次。"""
        if self.closed:
            return
        try:
            if is_weekend():
                return
            now = time.monotonic()
            if now - self._alert_base_at >= ALERT_BASE_REFRESH_MS / 1000.0:
                self.schedule_alert_base_refresh()
            else:
                self.schedule_alert_poll()
        except Exception as error:
            print(f"提醒定时器异常：{error}")
        finally:
            if not self.closed:
                self.root.after(ALERT_POLL_MS, self.alert_timer)

    def kline_codes(self):
        """5M 服务名单组（L）+ QQQ；选股预览只用快照，避免大名单卡死 UI。

        QQQ 固定放**队首**：基准一慢，全表相对强度都跟着慢。原先它排在名单末尾，
        而名单顺序 = 本地写回排序（精选栏优先），精选票会一直把它往后挤。

        🚨 **隐藏的票排除**（2026-11-05）：隐藏 = 彻底不盯了，不该继续占
        富途正股订阅额度（全局只有 100 个名额，白占会挤掉真正要盯的票）。
        """
        feature_hidden = set(getattr(self, "featured_excluded", ()) or ())
        codes = [
            code for code in self.all_group_codes()
            if code not in feature_hidden
        ]
        return list(dict.fromkeys([BENCHMARK_CODE] + codes))

    def busy(self):
        # 自动剔红轮询已移除（2026-10-21），这里不再需要防并发。
        return (
            self.sync_in_progress
            or self.mutate_in_progress
            or self._order_push_in_progress
        )

    def set_action_buttons(self, enabled, busy_text=None):
        """统一的忙碌态切换（合并单页后所有按钮都在同一组里，不再分视图）。"""
        if not hasattr(self, "sync_button"):
            return
        label = busy_text or "处理中…"
        try:
            busy_buttons = [
                (self.sync_button, label if busy_text else "富途→软件"),
            ]
            if hasattr(self, "push_futu_button"):
                busy_buttons.append(
                    (self.push_futu_button, label if busy_text else "软件→富途")
                )
            if hasattr(self, "clear_local_button"):
                busy_buttons.append(
                    (self.clear_local_button, label if busy_text else "清空")
                )
            if hasattr(self, "lqual_button"):
                busy_buttons.append(
                    (self.lqual_button, label if busy_text else "剔不达标")
                )
            if hasattr(self, "etf_sync_button"):
                busy_buttons.append(
                    (self.etf_sync_button, label if busy_text else "富途→软件")
                )
            if hasattr(self, "screen_button"):
                busy_buttons.append((self.screen_button, label if busy_text else "条件选股"))
            if hasattr(self, "add_l_button"):
                busy_buttons.append((self.add_l_button, "加入L"))
            if hasattr(self, "add_stock_button"):
                busy_buttons.append((self.add_stock_button, "+ 加票"))
            for button, text in busy_buttons:
                button.config(
                    state=tk.NORMAL if enabled else tk.DISABLED,
                    text=text,
                    cursor="hand2" if enabled else "arrow",
                )
            self.refresh_action_bar()
        except tk.TclError:
            pass

    def run_futu_background(self, work, on_done, label="后台任务"):
        """后台线程跑富途调用，完成后回 UI 线程调 on_done。

        任务登记进 _bg_jobs 供看门狗对账：OpenD 卡住时 worker 永远不返回，
        done 永不回调，busy 类标志会永久卡在 True（按钮全灰、任何操作被拦）。
        """
        self._bg_job_seq += 1
        token = self._bg_job_seq
        self._bg_jobs[token] = {
            "started_at": time.monotonic(),
            "label": label,
        }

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
            # 对账销账（看门狗只认没销账的任务）。dict.pop 原子，可与 UI 线程并发。
            self._bg_jobs.pop(token, None)
            if self.closed:
                return
            try:
                self.root.after(0, lambda: on_done(result))
            except tk.TclError:
                pass

        # 线程登记：关窗时要等它们收尾，否则写回做到「已移出、未加回」就被硬杀，
        # 牛牛组会停在空态（而且日志里什么都看不到）。
        self._bg_threads = [item for item in self._bg_threads if item.is_alive()]
        thread = threading.Thread(target=worker, daemon=True, name="futu-job")
        self._bg_threads.append(thread)
        thread.start()
        return thread

    def reset_busy_flags(self, reason=""):
        """强制复位全部 busy 类标志（看门狗专用）。

        线程杀不掉，但标志必须放下来：否则 busy() 永远 True，
        同步/写回/删票/加入全被拦，界面只剩一团灰按钮（2026-10-25 审查 中危②）。
        """
        self.sync_in_progress = False
        self.mutate_in_progress = False
        self._order_push_in_progress = False
        self._kline_job_running = False
        self._pm_job_running = False
        self._breadth_job_running = False
        self._order_push_queued = False
        self._alert_job_running = False
        if not self.closed:
            try:
                self.set_action_buttons(True)
            except tk.TclError:
                pass

    def watchdog_timer(self):
        """看门狗：后台任务超时未归 → 判 OpenD 卡死，复位标志保 UI 可用。"""
        if self.closed:
            return
        try:
            self.check_bg_jobs()
        except Exception as error:
            print(f"看门狗异常：{error}")
        finally:
            if not self.closed:
                self.root.after(WATCHDOG_CHECK_MS, self.watchdog_timer)

    def check_bg_jobs(self):
        now = time.monotonic()
        # 拷贝再遍历：worker 线程结束时会并发 pop，直接遍历会 RuntimeError
        for token, job in list(self._bg_jobs.items()):
            elapsed = now - job["started_at"]
            if elapsed < BG_JOB_TIMEOUT_SECONDS:
                continue
            label = job.get("label") or "后台任务"
            self._bg_jobs.pop(token, None)
            print(
                f"看门狗：{label} 已 {int(elapsed)} 秒未返回，疑似 OpenD 无响应；"
                "已复位界面标志（线程本身无法强杀，稍后它若回来会自行收尾）"
            )
            self.report_background_error(
                label,
                f"超过 {int(elapsed)} 秒未返回，疑似 OpenD 无响应；"
                "界面已恢复可操作，如数据可疑请手动点「同步 L」核对",
            )
            self.reset_busy_flags(reason=label)

    @staticmethod
    def is_custom_group_type(value):
        return "CUSTOM" in str(value).upper()

    def _pull_group(self, ctx, group_key, local_codes=None):
        """拉取牛牛指定组的成员（**只读**：不 ADD、不 MOVE_OUT）。

        自动剔红已于 2026-10-21 移除（代码清理），删票只能靠人工点行尾「删」
        或表头「删」；这里只负责把牛牛当前成员拉回来。

        牛牛读到空名单而本地有票时直接报错跳过 —— 2026-10-06 曾因拿到空/未就绪数据
        把整组清空，这条护栏必须保留。
        """
        local_codes = list(local_codes or [])
        group_name = group_key
        ok, error = self.verify_named_group(group_name, ctx)
        if not ok:
            return False, error, None
        ok, raw_codes = self.read_group_codes(ctx, group_name=group_name)
        if not ok:
            return False, f"读取组内股票失败：{raw_codes}", None
        futu_stocks, skipped = self.normalize_pulled_codes(raw_codes)
        if not futu_stocks and local_codes:
            return (
                False,
                f"牛牛 {group_name} 读到空名单，已跳过以免误清空"
                f"（本地保留 {len(local_codes)} 只）；"
                "如确认牛牛被清空，请点「写回排序」按本地重建",
                None,
            )
        seed = fetch_snapshot_seeds(ctx, futu_stocks) if futu_stocks else {}
        return True, None, {
            "kept": list(futu_stocks),
            "skipped": skipped,
            "seed": seed,
        }

    def apply_group_pull(self, payload, group_key, run_rules=True, switch_view=True):
        """把「同步」拉到的一次结果落到指定组，并（默认）切到该组页重排显示。

        牛牛是名单权威：本地名单直接以牛牛为准（本地多出的票会被丢弃）。
        这里不再有任何「按红档自动删票」分支（2026-10-21 已移除并清理）。

        `run_rules` 参数**已失效**（2026-11-05）：拉取后不再自动跑「剔红+补精选」
        规则（那会写回牛牛）。保留参数只为兼容旧调用点。

        🚨 `switch_view=False`（2026-11-25 ETF 页）：只更新目标组名单，
        **不切 group_key / view_mode、不跑 L 组的精选与顺序落盘** —— ETF 是只读镜像，
        绝不能因为拉一次 ETF 就把 L 组状态带走。
        """
        state = self._groups[group_key]
        new_stocks = list(payload.get("kept") or [])
        skipped = list(payload.get("skipped") or [])
        seed = payload.get("seed") if isinstance(payload.get("seed"), dict) else {}
        old_stocks = list(state["stocks"])
        old_set = set(old_stocks)
        new_set = set(new_stocks)
        added = [code for code in new_stocks if code not in old_set]
        removed = [code for code in old_stocks if code not in new_set]

        for code, info in seed.items():
            if code in new_set or code == BENCHMARK_CODE:
                self.apply_metric_seed(code, info)

        state["stocks"] = new_stocks
        state["synced"] = True
        self.save_group_stocks(group_key)
        # 同步后把手动精选收敛到实际名单（票已不在组内则自动移出精选）
        self.prune_featured_pins()

        self.selected_codes.clear()
        if switch_view:
            self.group_key = group_key
            self.view_mode = self.group_view(group_key)
            self.paint_view_tabs()
            self.refresh_action_bar()
            self.prune_stock_groups()
            self.reload_concepts_from_file(quiet=True)
            self.apply_stock_concepts_from_file(persist=True, quiet=True)
            order_changed = self.persist_sort_order()
        else:
            order_changed = False
        self.render_rows()
        if switch_view and not added:
            self.schedule_sorted_sync()

        self.cleanup_unused(removed)
        for index, code in enumerate(added):
            self.root.after(100 + index * 80, lambda stock=code: self.initialize_added(stock))

        detail = (
            f"已拉取 {group_key} 组 {len(new_stocks)} 只"
            f"（新增 {len(added)}，移除 {len(removed)}）"
        )
        if skipped:
            detail += f"；跳过无效 {len(skipped)}"
        if order_changed:
            detail += "；本地已重排，需写回请点「写回排序」"
        self.set_sync_status(detail, error=bool(skipped and not new_stocks))
        # 🔒 **不再自动跑规则**（2026-11-05 用户口径「软件不碰牛牛名单」）：
        # 拉取后自动剔红 + 自动补精选会改写你的牛牛 L 组，也会盖掉上面这条
        # 「已拉取 N 只」的提示。牛牛 L 组现在只由你盘前手工维护。
        # 想看「有几只红档 / 几只自动票没进 L 组」，可手动点「同步 L」后看状态栏。

    # ---------- 规则引擎（已停用：软件对牛牛 L 组只读不写，2026-11-05） ----------

    def pool_rule_seed(self, code):
        """从内存拼出 `pm_red_verdict` 需要的 seed（缺项就不放，别默认成 0）。"""
        seed = {}
        volume = self.get_pm_volume_value(code)
        if volume is not None:
            seed["pre_volume"] = volume
        shares = self.get_float_shares_value(code)
        if shares is not None:
            seed["float_shares"] = shares
        return seed

    def red_strip_allowed(self):
        """红档**剔出 L** 的时间闸门：与「红档不显示」同时刻（09:30 开盘后）。

        2026-11-04 用户口径：剔出和隐藏必须同时发生。分成 09:00 / 09:30 两道闸门时，
        09:00~09:29 会出现「票已经从 L 移除、但表格里还看得见」的中间态。
        开盘前不判：04:00 盘前量≈0，任何票都像红档（2026-10-06 整组被删就是这个坑）。
        """
        now = eastern_now()
        if is_weekend(now):
            return False, "周末不执行"
        if now.time() < RED_STRIP_START_TIME:
            return False, f"美东 {RED_STRIP_START_TIME:%H:%M} 开盘前不剔红"
        return True, None

    def red_hide_allowed(self):
        """「红档不显示」的时间闸门：**开盘后**才隐藏（用户 2026-11-03 选定）。

        与剔红分开两道闸门：剔红 09:00 起（盘前量够判了就能删），
        隐藏 09:30 起（开盘前盘前量小、红档一片，提前隐藏会把整表清空）。
        """
        now = eastern_now()
        if is_weekend(now):
            return False, "周末不执行"
        if now.time() < RED_HIDE_START_TIME:
            return False, f"美东 {RED_HIDE_START_TIME:%H:%M} 开盘前不隐藏红档"
        return True, None

    def plan_pool_rules(self):
        """本轮要「移出」与「加入」的票（主线程算：概念分栏与价格都在内存里）。

        返回 {"remove": [...], "add": [...], "red_skip": 原因或 None}

        `add` 只来自 `featured_auto_codes()` —— 严格三层后它只认选股器候选，
        所以「精选自动补进 L」不会把 L 组自己遗留的非候选票再灌一遍；
        `remove`（红档剔除）仍针对 L 组全票，与候选资格无关。
        """
        l_codes = list(self.group_stocks(GROUP_L))
        l_set = set(l_codes)
        allowed, red_skip = self.red_strip_allowed()
        remove = []
        if allowed and l_codes:
            for code in l_codes:
                confirmed, _why, _rate, _display = pm_red_verdict(
                    self.pool_rule_seed(code), self.get_pm_turnover_rate(code)
                )
                if confirmed:
                    remove.append(code)
            # 全员判红 → 几乎一定是行情没就绪/字段异常，宁可不动
            if remove and len(remove) == len(l_codes) and len(l_codes) >= 2:
                red_skip = f"全部 {len(l_codes)} 只都判成红档，疑似数据异常"
                remove = []

        remove_set = set(remove)
        add = []
        for code in self.featured_auto_codes():
            if code in l_set or code in remove_set or code == BENCHMARK_CODE:
                continue
            # 精选票本身是红档就不进：否则下一轮又被剔出去，来回震荡
            confirmed, _why, _rate, _display = pm_red_verdict(
                self.pool_rule_seed(code), self.get_pm_turnover_rate(code)
            )
            if confirmed:
                continue
            add.append(code)
        return {"remove": remove, "add": add, "red_skip": red_skip}

    def schedule_pool_rules(self, group_key=GROUP_L, delay_ms=None):
        if self.closed or group_key != GROUP_L:
            return
        if delay_ms is None:
            delay_ms = 800
        if self._pool_rules_job is not None:
            try:
                self.root.after_cancel(self._pool_rules_job)
            except tk.TclError:
                pass
            self._pool_rules_job = None
        self._pool_rules_job = self.root.after(delay_ms, self.run_pool_rules)

    def run_pool_rules(self):
        """🔒 **已停用**（2026-11-05 用户口径「方案 1：软件不碰牛牛名单」）。

        原来这里做两件事：**剔红档**（MOVE_OUT 牛牛）+ **补精选**（ADD 牛牛）。
        现在两条都**不再执行** —— 牛牛 L 组彻底变成「你盘前手工建的名单」，
        软件对它**只读不写**。

        为什么必须停（这是「L 组被污染、隐藏的票又回来」的根源）：
          · 补精选 ADD 是「只加不减」的 → L 组越攒越多，你盘前建的名单会被
            软件塞进一堆自动票，第二天你看到的就不是自己建的那个组了；
          · 自动 MOVE_OUT 剔红 = 软件擅自改你的名单；
          · 两者都让「隐藏一只票」不可靠：被自动 ADD 进来的票，
            你在软件里藏掉它，它还占着牛牛名次。

        保留 `plan_pool_rules()` 作为**纯计算**（状态栏还能告诉你
        「有几只红档、几只自动票没进 L 组」），但**不执行任何写回**。
        用户要写回牛牛，只能显式点「写回排序」（只调名次，不增删成员）。

        本方法保留而非删除：smoke 里有静态锁，防止旧逻辑复活。
        """
        self._pool_rules_job = None
        if self.closed or self._pool_rules_running or self.busy():
            return
        group_key = GROUP_L
        group_name = group_key
        plan = self.plan_pool_rules()
        remove = list(plan["remove"])
        add = list(plan["add"])
        red_skip = plan["red_skip"]

        # 🔒 只报告、不写回牛牛（用户口径：软件不碰牛牛 L 组）
        count = len(self.group_stocks(group_key))
        parts = [f"{group_name} 组 {count} 只（软件只读，未改动牛牛）"]
        if remove:
            parts.append(f"红档 {len(remove)} 只（不自动移出，需要可手动删）")
        if add:
            parts.append(f"自动票 {len(add)} 只未进 L 组（不自动加入）")
        if red_skip:
            parts.append(f"未剔红：{red_skip}")
        self.set_sync_status(" · ".join(parts))
        return


    def verify_watch_groups_hint(self):
        """启动后一次性确认牛牛里有自定义组「L」和「S」（以前是剔红轮询的定时器入口）。

        组不存在/重名时只把结果显示到状态栏，不阻塞任何操作；
        不存在时用户点「同步 L」也会得到同一条提示。
        """
        if self.closed:
            return

        def work(ctx):
            results = []
            for key in GROUP_KEYS:
                ok, error = self.verify_named_group(key, ctx)
                results.append((key, ok, error))
            return results

        def done(result):
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.report_background_error("检查牛牛名单组", result[1], to_status=False)
                return
            for key, ok, error in result:
                if not ok:
                    self.set_sync_status(error, error=True)
                    return

        self.run_futu_background(work, done, label="检查牛牛名单组")

    # ---------------- L 组达标筛查（2026-11-26）----------------
    # 口径：市值 ≥ $20B 且 近 20 交易日日均量 ≥ 500 万股。
    # 市值随 30s 快照刷新（apply_metric_seed 落 l_qual_market_val）；
    # 20 日均量走 request_history_kline 日 K（零订阅额度、限频 60 次/30s），
    # 只在名单变化 / 手动刷新 / 启动后算一次并缓存，不随每次快照重算（省限频）。
    def l_qual_status(self, code):
        """返回 (qualified, reason)；没算过 / 数据不足 → (None, "no_data")。"""
        return self.l_qual_reasons.get(code, (None, "no_data"))

    def l_qual_fail_codes(self):
        """当前 L 组里**明确判定不达标**（qualified is False）的票，保持名单顺序。"""
        result = []
        for code in self.l_group_display_codes():
            qualified, _reason = self.l_qual_status(code)
            if qualified is False:
                result.append(code)
        return result

    def refresh_l_qualification(self, quiet=False):
        """主线程入口：后台拉日 K 算 L 组达标状态。

        - 名单为空 / 已在跑 / 程序关闭 → 跳过；
        - 结果写 l_qual_reasons[code]=(bool|None, reason)，完成后整表重画上高亮；
        - 日 K 限频失败或数据不足的票记 (None,"no_data")，绝不高亮也不剔除。
        """
        if self.closed or getattr(self, "l_qual_running", False):
            return
        codes = list(dict.fromkeys(self.l_group_display_codes()))
        if not codes:
            if not quiet:
                self.set_sync_status("L 组为空，无需筛查")
            return
        self.l_qual_running = True
        if not quiet:
            self.set_sync_status(f"正在筛查 L 组 {len(codes)} 只（市值 + 20 日均量）…")

        snapshot_mv = dict(self.l_qual_market_val)

        def work(ctx):
            avg_map = {}
            now_et = eastern_now()
            end_str = now_et.strftime("%Y-%m-%d %H:%M:%S")
            start_str = (now_et - timedelta(days=90)).strftime("%Y-%m-%d")
            has_rhk = hasattr(ctx, "request_history_kline")

            def _fetch_avg(code):
                """拉日 K 算 20 日均量；命中富途 60次/30s 限频就等一轮重试。

                2026-11-26 实测事故：exe 启动时提醒基准（全池日 K）先把限频额度
                吃满，6s 后筛查 9 只票全部 `ret=-1 频率太高` → avg 全 None →
                no_data → L 组一只都不高亮。等待 31s 后重试一轮即可拿全。
                """
                for attempt in range(2):
                    frame = None
                    if has_rhk:
                        try:
                            res = ctx.request_history_kline(
                                code=code,
                                start=start_str,
                                end=end_str,
                                ktype=SubType.K_DAY,
                                max_count=LQUAL_KLINE_MAX,
                                extended_time=True,
                                session=Session.ETH,
                            )
                            if res and res[0] == RET_OK:
                                frame = prepare_kline_data(res[1])
                            elif attempt == 0 and res and len(res) > 1 \
                                    and "频率" in str(res[1]):
                                time.sleep(31)   # 富途 60次/30s 窗口滚动过去
                                continue
                        except Exception as error:
                            if attempt == 0:
                                print(f"{code} 日K 筛查拉取异常：{error}")
                                time.sleep(1)
                                continue
                    return average_daily_volume(frame)
                return None

            for index, code in enumerate(codes):
                # 限频保护：60 次/30s，每只间隔 0.5s 稳妥（L 组一般 < 100 只）
                if index and index % 50 == 0:
                    time.sleep(30)
                elif index:
                    time.sleep(0.5)
                avg_map[code] = _fetch_avg(code)

            # 市值缺失的票补一次快照（快照限频宽松，批量 200/次）
            missing = [c for c in codes if snapshot_mv.get(c) is None]
            for batch in chunk_list(missing, FUTU_SNAPSHOT_BATCH_SIZE):
                try:
                    ret, snap = ctx.get_market_snapshot(list(batch))
                except Exception:
                    ret, snap = -1, None
                if ret != RET_OK or snap is None or getattr(snap, "empty", True):
                    continue
                if "code" not in snap.columns:
                    continue
                for _, row in snap.iterrows():
                    c = normalize_stock_code(row.get("code"))
                    if c is None:
                        continue
                    mv = snapshot_non_negative_number(row, snap.columns, "total_market_val")
                    if mv is None:
                        mv = snapshot_non_negative_number(
                            row, snap.columns, "circular_market_val"
                        )
                    if mv is not None and c not in snapshot_mv:
                        snapshot_mv[c] = mv
            return avg_map, snapshot_mv

        def done(result):
            self.l_qual_running = False
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"达标筛查异常：{result[1]}", error=True)
                return
            avg_map, mv_map = result
            self.l_qual_avg_volume.update(avg_map)
            self.l_qual_market_val.update(mv_map)
            reasons = {}
            for code in codes:
                qualified, reason = l_qualification(
                    mv_map.get(code), avg_map.get(code)
                )
                reasons[code] = (qualified, reason)
            self.l_qual_reasons = reasons
            try:
                self.render_rows()
            except Exception:
                pass
            fail = [c for c in codes if reasons.get(c, (None,))[0] is False]
            nodata = [c for c in codes if reasons.get(c, (None,))[0] is None]
            detail = f"：{len(fail)} 只不达标（名字格已标红）" if fail else "：全部达标"
            if nodata:
                detail += f"，{len(nodata)} 只数据不足未判定"
            self.set_sync_status(f"L 组达标筛查完成（市值≥$20B + 20日均量≥500万）{detail}")

        self.run_futu_background(work, done, label="L组达标筛查")

    def verify_named_group(self, group_name, ctx):
        cached = self._group_verify_cache.get(group_name)
        if cached is not None and (datetime.now() - cached).total_seconds() < 60:
            return True, None

        ret, groups = ctx.get_user_security_group()
        if ret != RET_OK:
            return False, f"读取牛牛自选组失败：{groups}"
        if (
            groups is None
            or not isinstance(groups, pd.DataFrame)
            or "group_name" not in groups.columns
            or "group_type" not in groups.columns
        ):
            return False, "牛牛返回的自选组数据格式异常"

        same_name = groups[groups["group_name"].astype(str) == group_name]
        custom_matches = same_name[same_name["group_type"].map(self.is_custom_group_type)]
        if len(custom_matches) > 1:
            return False, f"检测到多个同名自定义组“{group_name}”，请只保留一个"
        if not custom_matches.empty:
            self._group_verify_cache[group_name] = datetime.now()
            return True, None
        if same_name.empty:
            return False, f"请先在牛牛手动创建自定义组“{group_name}”"
        # 有同名组但不是自定义类型（比如牛牛内置的「美股」）：绝不能缓存成通过 ——
        # 下次 ADD 会在一个改不动的组上失败，而缓存会让人以为已经校验过
        # （2026-10-25 审查 轻微⑨）。
        return False, f"牛牛里已有同名组“{group_name}”，但它不是自定义组，请改名"

    def read_group_codes(self, ctx, group_name=None):
        group_name = group_name or self.group_name
        ret, data = ctx.get_user_security(group_name)
        if ret != RET_OK:
            return False, data
        if (
            not isinstance(data, pd.DataFrame)
            or data.empty
            or "code" not in data.columns
        ):
            return True, []
        return True, [str(code) for code in data["code"].tolist() if pd.notna(code)]

    def normalize_pulled_codes(self, raw_codes):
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

    def _move_out_codes(self, codes, ctx, group_name=None):
        group_name = group_name or self.group_name
        for batch in chunk_list(codes, FUTU_GROUP_BATCH_SIZE):
            ret, message = ctx.modify_user_security(
                group_name,
                ModifyUserSecurityOp.MOVE_OUT,
                list(batch),
            )
            if ret != RET_OK:
                return False, f"移出失败：{message}"
        return True, None

    def _add_codes_in_order(self, ordered, mode, ctx, group_name=None):
        """按写回批次 ADD；单批失败会重试，最终失败返回 (False, 错误, 未加回的票)。

        写回流程是「整组先 MOVE_OUT，再逐批 ADD」，一次 ADD 失败就等于牛牛组残缺，
        所以这里必须重试，并把剩余票交回调用方做补救（2026-10-09 审查 中危⑥）。
        """
        group_name = group_name or self.group_name
        batches = [batch for batch in futu_add_batches(ordered, mode) if batch]
        for index, batch in enumerate(batches):
            last_error = None
            for attempt in range(ADD_RETRY_TIMES + 1):
                ret, message = ctx.modify_user_security(
                    group_name,
                    ModifyUserSecurityOp.ADD,
                    list(batch),
                )
                if ret == RET_OK:
                    last_error = None
                    break
                last_error = message
                if attempt < ADD_RETRY_TIMES:
                    time.sleep(ADD_RETRY_DELAY_SECONDS * (attempt + 1))
            if last_error is not None:
                remaining = [code for rest in batches[index:] for code in rest]
                return (
                    False,
                    f"加回失败：{last_error}",
                    remaining,
                )
        return True, None, []

    def _read_normalized_group(self, ctx, group_name=None):
        time.sleep(0.4)
        ok, raw_codes = self.read_group_codes(ctx, group_name=group_name)
        if not ok:
            return None, f"写回后校验失败：{raw_codes}"
        final, _skipped = self.normalize_pulled_codes(raw_codes)
        return final, None

    def rebuild_group_order(self, ordered_codes, ctx, group_name=None, replace=False):
        """
        写回牛牛组。两种模式：

        - `replace=False`（默认，原「写回排序」）：牛牛现有成员是名单真理，
          本端**不增删**，只重排。
        - `replace=True`（2026-11-17 新增「软件→富途」）：按本地名单**全量覆盖**，
          牛牛里本地没有的票会被 MOVE_OUT；空名单直接拒绝（防误清空）。

        OpenAPI 没有直接排序接口。ADD 会插到组顶部。
        先按「整批保持原序、后一批顶到前面」写回。若读回来正好是
        「批内逐只顶到最前」的结果，再换那种方式写一次。
        两种都对不上、但名单相同，才是牛牛自己又排过序。
        """
        group_name = group_name or self.group_name
        preferred = list(dict.fromkeys(ordered_codes))
        ok, raw_codes = self.read_group_codes(ctx, group_name=group_name)
        if not ok:
            return False, f"读取组失败：{raw_codes}"

        current, _skipped = self.normalize_pulled_codes(raw_codes)
        if replace:
            ordered = list(preferred)
            if not ordered:
                return False, "本地名单为空，拒绝清空牛牛组"
        else:
            if not current and preferred:
                # 牛牛组是空的、本地却有票：多半是上次写回中途失败（MOVE_OUT 成功、ADD 没跑完）。
                # 交给上层弹窗确认「按本地重建」（否则只能手工逐只加）。
                return EMPTY_GROUP_SENTINEL, list(preferred)
            current_set = set(current)
            # 只重排牛牛已有票；本地多出的丢弃；牛牛多出的按原相对顺序垫底保留
            ordered = [code for code in preferred if code in current_set]
            ordered.extend(code for code in current if code not in set(ordered))
        if current == ordered:
            return True, "unchanged"

        mode = self._futu_add_mode if self._futu_add_mode in {"block", "item"} else "block"
        ok, message = self._move_out_codes(current, ctx, group_name)
        if not ok:
            return False, message
        ok, message, remaining = self._add_codes_in_order(ordered, mode, ctx, group_name)
        if not ok:
            restore = self._restore_after_failed_add(remaining, ctx, group_name)
            return False, f"{message}；{restore}"

        final, error = self._read_normalized_group(ctx, group_name)
        if error:
            return False, error
        if final == ordered:
            self._futu_add_mode = mode
            return True, None

        other = "item" if mode == "block" else "block"
        if final == simulate_futu_add(ordered, mode, other):
            ok, message = self._move_out_codes(final, ctx, group_name)
            if not ok:
                return False, message
            ok, message, remaining = self._add_codes_in_order(ordered, other, ctx, group_name)
            if not ok:
                restore = self._restore_after_failed_add(remaining, ctx, group_name)
                return False, f"{message}；{restore}"
            final, error = self._read_normalized_group(ctx, group_name)
            if error:
                return False, error
            if final == ordered:
                self._futu_add_mode = other
                return True, None

        if len(final) == len(ordered) and set(final) == set(ordered):
            return False, "写回后顺序不一致；请关闭牛牛自选页「智能排序」后再试"
        missing = [code for code in ordered if code not in set(final)]
        extra = [code for code in final if code not in set(ordered)]
        return False, f"写回后名单不一致（缺 {len(missing)}，多 {len(extra)}）"

    def _restore_after_failed_add(self, remaining, ctx, group_name):
        """ADD 失败后尽力把剩下的票补回牛牛，返回给用户看的一句话结果。"""
        remaining = [code for code in dict.fromkeys(remaining or []) if code]
        if not remaining:
            return "牛牛名单可能不完整，请点「同步」核对"
        ok, _error, still_missing = self._add_codes_in_order(
            remaining, "block", ctx, group_name
        )
        if ok:
            return f"已尽力补回剩余 {len(remaining)} 只（顺序可能不准，可再点一次「写回排序」）"
        return (
            f"仍有 {len(still_missing)} 只没能加回牛牛 {group_name} 组；"
            "请点「写回排序」重试（牛牛组为空时会提示按本地重建）"
        )

    def restore_group_from_local(self, codes):
        """按本地名单整组重建牛牛组（牛牛为空、本地有票时的自救入口）。"""
        if self.closed:
            return
        group_name = self.group_name
        ordered = list(dict.fromkeys(codes))
        if not ordered:
            self.set_sync_status("本地名单为空，无法重建", error=True)
            return
        if self.busy():
            return
        group_key = self.group_key
        self._order_push_in_progress = True
        self.set_action_buttons(False, "重建中…")
        self.set_sync_status(f"正在按本地名单重建牛牛 {group_name}（{len(ordered)} 只）…")

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return False, error
            ok, message, remaining = self._add_codes_in_order(
                ordered, "block", ctx, group_name
            )
            if not ok:
                return False, f"{message}（已加 {len(ordered) - len(remaining)} 只）"
            return True, None

        def done(result):
            self._order_push_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"重建牛牛 {group_name} 异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"重建失败：{message}", error=True)
                return
            if self.group_key == group_key:
                self.futu_synced = True
            self.set_sync_status(f"已按本地名单重建牛牛 {group_name}（{len(ordered)} 只）")

        self.run_futu_background(work, done, label="重建牛牛组")

    def schedule_push_sort(self, delay_ms=None):
        # 2026-11-17：只有 L 组页能触发牛牛写回；选股页改排序不得写回
        if getattr(self, "view_mode", VIEW_L) != VIEW_L:
            return
        if not self.futu_synced:
            return
        if not self.stocks:
            return
        if delay_ms is None:
            delay_ms = FUTU_ORDER_PUSH_DELAY_MS
        if self._order_push_job is not None:
            try:
                self.root.after_cancel(self._order_push_job)
            except tk.TclError:
                pass
        self._order_push_job = self.root.after(delay_ms, self.push_current_sort)

    def push_current_sort(self):
        self._order_push_job = None
        if self.closed:
            return
        if getattr(self, "view_mode", VIEW_L) != VIEW_L:
            self.set_sync_status(f"选股页不能写回牛牛。请先切回「L组」页。")
            return
        group_name = self.group_name
        if not self.futu_synced:
            self.set_sync_status(
                f"请先点「同步 {group_name}」。未同步时不会写回，避免覆盖牛牛名单。"
            )
            return
        if not self.stocks:
            self.set_sync_status("本地票池为空，不写回空列表。")
            return
        if self._order_push_in_progress or self.sync_in_progress or self.mutate_in_progress:
            self._order_push_queued = True
            return

        self.persist_sort_order()
        # 只写回当前组名单，绝不带选股预览
        snapshot = list(self.stocks)
        # 🚨 **隐藏的票不参与写回**（2026-11-05）：隐藏 = 「我今天不盯它」，
        # 不是「把它从牛牛 L 组删掉」。它仍在牛牛 L 组里（明天名单作废就恢复），
        # 只是不写回名次 —— 否则一次自动排序推送就会把它从牛牛移出去。
        feature_hidden = set(getattr(self, "featured_excluded", ()) or ())
        if feature_hidden:
            snapshot = [code for code in snapshot if code not in feature_hidden]
        if not snapshot:
            self.set_sync_status("本地票池为空，不写回空列表。")
            return
        self._order_push_in_progress = True
        self.set_action_buttons(False, "写回中…")
        self.set_sync_status(f"正在写回牛牛 {group_name} 排序…")

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return False, error
            return self.rebuild_group_order(snapshot, ctx, group_name)

        def done(result):
            self._order_push_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"写回排序异常：{result[1]}", error=True)
            else:
                ok, message = result
                if ok == EMPTY_GROUP_SENTINEL:
                    # 牛牛组空、本地有票：问用户要不要按本地重建（自救）
                    self._confirm_restore_group(list(message or []))
                elif not ok:
                    self.set_sync_status(f"写回排序失败：{message}", error=True)
                elif message == "unchanged":
                    self.set_sync_status("牛牛顺序已一致")
                else:
                    self.set_sync_status("已写回牛牛排序")
            if (
                self._order_push_queued
                and getattr(self, "view_mode", VIEW_L) == VIEW_L
            ):
                self._order_push_queued = False
                self.schedule_push_sort(delay_ms=800)

        self.run_futu_background(work, done, label="写回排序")

    def push_local_to_futu(self):
        """软件 → 富途：按本地 L 组名单**全量覆盖**牛牛 L 组（2026-11-17）。

        与「写回排序」的区别：那个只重排牛牛已有的票，这个会让两边成员**完全一致**
        —— 牛牛里本地没有的票会被移出。2026-11-18 按用户要求去掉确认弹窗，单击即执行。

        「当日剔除」的票不写回：它本来就被 MOVE_OUT 了，借全量同步加回来会让
        「今天剔掉」失效。隐藏票照常写回（隐藏 = 今天不盯，但仍在 L 组）。
        """
        if self.closed or self.busy():
            return
        if getattr(self, "view_mode", VIEW_L) != VIEW_L:
            self.set_sync_status("请切到「L组」页再做软件→富途同步。")
            return
        group_name = self.group_name
        day_excluded = set(getattr(self, "day_excluded", ()) or ())
        codes = [
            code for code in self.group_stocks(GROUP_L)
            if code not in day_excluded
        ]
        if not codes:
            self.set_sync_status("本地 L 组为空，不写回（防止清空牛牛组）。", error=True)
            return
        self._order_push_in_progress = True
        self.set_action_buttons(False, "写回中…")
        self.set_sync_status(f"正在按本地名单覆盖牛牛 {group_name}（{len(codes)} 只）…")

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return ("__error__", error)
            return self.rebuild_group_order(codes, ctx, group_name, replace=True)

        def done(result):
            self._order_push_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"软件→富途异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"软件→富途失败：{message}", error=True)
            elif message == "unchanged":
                self.set_sync_status(f"牛牛 {group_name} 已与本地一致")
            else:
                self.set_sync_status(
                    f"已写回牛牛 {group_name}（{len(codes)} 只，两边一致）"
                )

        self.run_futu_background(work, done, label="软件→富途")

    def _confirm_restore_group(self, codes):
        """牛牛组为空但本地有票时的确认弹窗（写回中断后的唯一自救路径）。"""
        group_name = self.group_name
        if not codes:
            self.set_sync_status(f"牛牛 {group_name} 组为空，本地也没有票", error=True)
            return
        # 主窗是 always-on-top，messagebox 是独立顶层窗：不临时关掉 topmost
        # 它会被主窗盖住，而它又是模态的、已持有输入 grab —— 界面看着像卡死。
        # 与新建主题/改名/删主题三处同一写法，别漏。
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        try:
            confirmed = messagebox.askyesno(
                "牛牛组为空",
                f"牛牛 {group_name} 组当前是空的，但本地有 {len(codes)} 只票。\n\n"
                "多半是上次写回排序中途中断（已移出、没加回）。\n"
                f"是否按本地名单重建牛牛 {group_name} 组？",
                icon="warning",
                parent=self.root,
            )
        except tk.TclError:
            confirmed = False
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if not confirmed:
            self.set_sync_status(
                f"未重建牛牛 {group_name}；如需核对请点「同步 {group_name}」", error=True
            )
            return
        self.restore_group_from_local(codes)

    def sync_active_group(self):
        """同步「当前组」（L 组）：从牛牛拉取并覆盖本地名单。

        拉取动作本身只读；但 `apply_group_pull()` 完成后会跑一轮规则，
        把红档 MOVE_OUT、精选自动票 ADD 当场写回牛牛 —— 整个按钮不是纯只读。
        """
        if self.closed:
            return
        if self.busy():
            return
        group_key = self.group_key
        group_name = group_key
        # 本地名单快照必须在**主线程**取：后台线程直接 list(self._groups[...])
        # 时，主线程可能正在同一列表上 append/persist（2026-10-25 审查 中危⑧）。
        local_codes = list(self.group_stocks(group_key))
        self.sync_in_progress = True
        self.set_action_buttons(False, "同步中…")
        self.set_sync_status(f"正在从牛牛组 {group_name} 拉取…")

        def work(ctx):
            return self._pull_group(ctx, group_key, local_codes=local_codes)

        def done(result):
            self.sync_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"同步 {group_name} 异常：{result[1]}", error=True)
                return
            ok, error, payload = result
            if not ok:
                self.set_sync_status(error, error=True)
                return
            self.apply_group_pull(payload, group_key)
            # L 组名单刚从牛牛覆盖 → 重算达标高亮（只读日K，不改名单）
            if group_key == GROUP_L:
                self.root.after(300, lambda: self.refresh_l_qualification(quiet=True))

        self.run_futu_background(work, done, label="同步牛牛组")

    def sync_etf_group(self):
        """ETF 页「富途→软件」：只读拉牛牛 ETF 组 → 覆盖本地 ETF 镜像。

        🚨 与 `sync_active_group()` 刻意分开：
          * 始终锁定 `GROUP_ETF`，不看 `self.group_key`（当前页可能是 ETF）；
          * `apply_group_pull(..., switch_view=False)` → 不切 group_key / view_mode，
            不跑 L 组精选/顺序落盘；
          * 没有任何 modify_user_security 调用 → 牛牛 ETF 组绝不会被改动。
        """
        if self.closed or self.busy():
            return
        group_key = GROUP_ETF
        local_codes = list(self.group_stocks(group_key))
        self.sync_in_progress = True
        self.set_action_buttons(False, "同步中…")
        self.set_sync_status(f"正在从牛牛 ETF 组拉取（只读）…")

        def work(ctx):
            return self._pull_group(ctx, group_key, local_codes=local_codes)

        def done(result):
            self.sync_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"同步 ETF 异常：{result[1]}", error=True)
                return
            ok, error, payload = result
            if not ok:
                self.set_sync_status(error, error=True)
                return
            self.apply_group_pull(payload, group_key, switch_view=False)

        self.run_futu_background(work, done, label="同步牛牛 ETF 组")

    def run_stock_screen(self):
        if self.closed or self.busy():
            return
        self.sync_in_progress = True
        self.set_action_buttons(False, "选股中…")
        self.set_sync_status(
            f"正在条件选股：股价≥${SCREEN_MIN_PRICE:.0f} / "
            f"市值≥{SCREEN_MIN_MARKET_VAL / 1e8:.0f}亿 / "
            f"相对成交量非红 / "
            f"盘前成交额≥{SCREEN_MIN_PRE_TURNOVER / 1e4:.0f}万 · NYSE/Nasdaq…"
        )
        group_key = self.group_key
        old_screen = list(self.screen_stocks)
        s_snapshot = list(self._groups[group_key]["stocks"])

        def work(ctx):
            return fetch_screen_codes(ctx)

        def done(result):
            self.sync_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"条件选股异常：{result[1]}", error=True)
                return

            # (ok, payload, stats[, seed])
            if not isinstance(result, tuple) or len(result) < 3:
                self.set_sync_status("条件选股返回异常", error=True)
                return
            ok, payload, stats = result[0], result[1], result[2]
            seed = result[3] if len(result) >= 4 and isinstance(result[3], dict) else {}
            if not ok:
                self.set_sync_status(f"条件选股失败：{payload}", error=True)
                return

            new_stocks = list(payload) if payload else []
            removed = [code for code in old_screen if code not in set(new_stocks)]

            # 选股结果只进独立选股页；取消任何待写回，绝不改 L 组 / 牛牛。
            self._order_push_queued = False
            if self._order_push_job is not None:
                try:
                    self.root.after_cancel(self._order_push_job)
                except tk.TclError:
                    pass
                self._order_push_job = None

            # 硬隔离：即使异常路径也不允许覆盖名单组（选股结果只进选股页）
            self._groups[group_key]["stocks"] = list(s_snapshot)
            self.screen_stocks = new_stocks
            self._save_stock_list(SCREEN_STOCKS_FILE, self.screen_stocks)

            for code, info in seed.items():
                if code not in new_stocks:
                    continue
                self.apply_metric_seed(code, info)

            self.refresh_action_bar()
            self.render_rows()
            self.cleanup_unused(removed)
            detail = (
                f"条件选股完成 {stats.get('kept', len(new_stocks))} 只"
                f"（板块候选 {stats.get('candidates', stats.get('raw', 0))}，"
                f"盘前成交额不足 {stats.get('pre_drop', 0)}，"
                f"相对成交量红色 {stats.get('red_drop', 0)}）"
                f"· 已并入选股池，L 组 {len(s_snapshot)} 只未动"
            )
            self.set_sync_status(detail, error=not new_stocks)
            if new_stocks:
                # 选股快照已写入 seed，只后台补缺失项（通常仅 QQQ），不再全量重拉/逐只 K 线
                self.schedule_screen_init(new_stocks)

        self.run_futu_background(work, done, label="条件选股")

    def screen_code_metrics_incomplete(self, code):
        if self.get_float_shares_value(code) is None:
            return True
        if self.get_pm_volume_value(code) is None:
            return True
        if code not in self.previous_close or code not in self.latest_close:
            return True
        return False

    def screen_metrics_incomplete(self, codes=None):
        targets = list(codes) if codes is not None else list(self.screen_stocks)
        if not targets:
            return False
        if (
            BENCHMARK_CODE not in self.previous_close
            or BENCHMARK_CODE not in self.latest_close
        ):
            return True
        return any(self.screen_code_metrics_incomplete(code) for code in targets)

    def screen_codes_needing_snapshot(self, codes):
        pending = []
        for code in dict.fromkeys(list(codes) + [BENCHMARK_CODE]):
            if code != BENCHMARK_CODE and code not in self.screen_stocks:
                continue
            if code == BENCHMARK_CODE:
                if code not in self.previous_close or code not in self.latest_close:
                    pending.append(code)
                continue
            if self.screen_code_metrics_incomplete(code):
                pending.append(code)
        return pending

    def ensure_screen_metrics(self):
        if not self.screen_stocks or self.closed:
            return
        if not self.screen_metrics_incomplete(self.screen_stocks):
            self.refresh_all_vs()
            return
        self.set_sync_status(f"正在补齐选股行情 {len(self.screen_stocks)} 只…")
        self.schedule_screen_init(list(self.screen_stocks))

    def schedule_screen_init(self, codes):
        """后台批量补齐选股快照指标；跳过逐只历史K/5M（用快照价撑相对强度）。"""
        codes = [code for code in dict.fromkeys(codes) if code in self.screen_stocks]
        if not codes:
            return

        pending = self.screen_codes_needing_snapshot(codes)
        self._screen_init_token += 1
        token = self._screen_init_token

        def finish_ui(seed=None, error=None, quiet=False):
            if self.closed or token != self._screen_init_token:
                return
            now = eastern_now()
            if seed:
                for code, info in seed.items():
                    if code != BENCHMARK_CODE and code not in self.screen_stocks:
                        continue
                    self.apply_metric_seed(code, info)
                    if (
                        code != BENCHMARK_CODE
                        and now.time() >= PRE_LOCK_TIME
                        and code not in self.locked_volume
                    ):
                        volume = self.get_pm_volume_value(code)
                        if volume is not None:
                            self.locked_volume[code] = volume
            # 合并单页后表格一直挂着，补数完直接刷（不用再判断"在不在选股页"）
            self.render_rows()
            self.schedule_sorted_sync()
            if quiet and error is None:
                return
            incomplete = self.screen_metrics_incomplete(self.screen_stocks)
            if error:
                self.set_sync_status(f"选股行情补齐异常：{error}", error=True)
            else:
                self.set_sync_status(
                    f"选股数据已加载 · {len(self.screen_stocks)} 只"
                    + ("（部分指标仍缺，点条件选股或等盘前刷新）" if incomplete else "")
                )

        if not pending:
            # 指标已齐（常见于刚选完且 seed 已写入），只订 5M，不覆盖「条件选股完成」文案
            self.root.after(0, lambda: finish_ui(quiet=True))
            return

        self.set_sync_status(
            f"后台加载选股行情 {len(pending)}/{len(codes)}…"
        )

        def work(ctx):
            return fetch_snapshot_seeds(ctx, pending)

        def done(result):
            if self.closed or token != self._screen_init_token:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                finish_ui(error=result[1])
                return
            finish_ui(seed=result if isinstance(result, dict) else {})

        self.run_futu_background(work, done, label="选股行情加载")

    def add_stock_to_group(self, code, group_key):
        """选股页：把一只股票 ADD 到牛牛指定组，并加入本地对应名单。

        行内「L」→ 加进 L 组。只 ADD、不整组重建
        （整组重建会清掉牛牛自定义图标）。
        """
        if self.closed or self.busy():
            return
        if group_key not in GROUP_KEYS:
            return
        target = self.group_stocks(group_key)
        if code in target:
            self.set_sync_status(f"{short_code(code)} 已在 {group_key} 组")
            self.render_rows()
            return

        self.mutate_in_progress = True
        self.set_sync_status(f"正在把 {short_code(code)} 加入牛牛 {group_key}…")

        def work(ctx):
            ok, error = self.verify_named_group(group_key, ctx)
            if not ok:
                return False, error
            ret, message = ctx.modify_user_security(
                group_key,
                ModifyUserSecurityOp.ADD,
                [code],
            )
            return ret == RET_OK, message

        def done(result):
            self.mutate_in_progress = False
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"加入 {group_key} 异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"加入牛牛 {group_key} 失败：{message}", error=True)
                return
            if code not in target:
                target.append(code)
                self.save_group_stocks(group_key)
            self._groups[group_key]["synced"] = True
            self.render_rows()
            self.root.after(80, lambda stock=code: self.initialize_added(stock))
            # 只 ADD，不 schedule_push_sort：整组重建会清掉牛牛自定义图标。
            self.set_sync_status(f"{short_code(code)} 已加入 {group_key} 组 / 牛牛")
            self.schedule_auto_classify_on_add(code, group_key)

        self.run_futu_background(work, done, label="行内加入L")

    def green_turnover_targets(self):
        """挑出选股列表里**盘前换手率绿档**（界面数字 ≥ 3）、且还没进 L 组的票。

        绿档 = 换手率 ≥ GREEN_BAND_MIN（0.03%）。不再看是否强于 QQQ：
        2026-10-21 起「加入L」就是「所有绿档全部进 L 组」。
        返回 targets 列表（基准 QQQ 与已在 L 组的票跳过）。
        """
        targets = []
        target_stocks = self.group_stocks(GROUP_L)
        for code in self.screen_stocks:
            if code == BENCHMARK_CODE or code in target_stocks:
                continue
            if turnover_band(self.get_pm_turnover_rate(code)) != "green":
                continue
            targets.append(code)
        return targets

    def add_green_turnover_to_l(self):
        """选股页「加入L」（手动）：把列表里所有**盘前换手率绿档**的票一次性加入牛牛 L 组。

        绿档判定用 turnover_band（与表格那栏染色同一函数）：界面数字 ≥ 3 即为绿档。
        """
        if self.closed or self.busy():
            return
        targets = self.green_turnover_targets()
        if not targets:
            self.set_sync_status(
                "没有可加入的绿档票（需：盘前换手率数字 ≥ 3，且尚未在 L 组内）"
            )
            return
        self.push_green_codes_to_l(targets)

    def push_green_codes_to_l(self, targets):
        """把一批绿档票 ADD 进牛牛 L 组 + 本地 L 名单（手动「加入L」专用）。

        与行内单只「L」一致：只 ADD、不触发整组写回（整组重建会清掉牛牛自定义图标）。
        """
        targets = [code for code in dict.fromkeys(targets) if code]
        if not targets:
            return
        group_key = GROUP_L
        group_name = group_key
        target_stocks = self.group_stocks(group_key)

        self.mutate_in_progress = True
        self.set_action_buttons(False, "加入中…")
        self.set_sync_status(
            f"正在把 {len(targets)} 只绿档票加入牛牛 {group_name}…"
        )

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return False, error, []
            # 复用写回那条 ADD 通道：自带分批 + 单批失败重试。
            # 旧写法一次失败就整体返回，剩余票静默丢弃（2026-10-25 审查 中危⑩）。
            ok, message, remaining = self._add_codes_in_order(
                targets, "block", ctx, group_name
            )
            if not ok:
                failed = set(remaining)
                added = [code for code in targets if code not in failed]
                return False, message, added
            return True, None, list(targets)

        def done(result):
            self.mutate_in_progress = False
            if self.closed:
                return
            self.set_action_buttons(True)
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"批量加入（L）异常：{result[1]}", error=True)
                return
            ok, message, added = result
            if added:
                for code in added:
                    if code not in target_stocks:
                        target_stocks.append(code)
                self.save_group_stocks(group_key)
                self._groups[group_key]["synced"] = True
                # 只给新票按概念表归类，不做全局重排（避免误清其他分类）
                self.reload_concepts_from_file(quiet=True)
                for code in added:
                    self.assign_from_stock_concept(code, group_key)
            self.render_rows()
            if not ok:
                self.set_sync_status(
                    f"加入（L）中断：已加 {len(added)} 只，{message}", error=True
                )
                return
            for index, code in enumerate(added):
                self.root.after(
                    100 + index * 80,
                    lambda stock=code: self.initialize_added(stock),
                )
            self.set_sync_status(
                f"已加入 {len(added)} 只绿档票到 {group_name} 组 / 牛牛："
                f"{format_code_list(added)}"
            )

        self.run_futu_background(work, done, label="批量加入L")

    def prompt_add_stocks(self):
        """「+ 加票」：手输代码直接补进 L 组（选股器选不出来时用）。

        合并单页后这是唯一的「补充股票」入口 —— 用户明确要求**直接进 L**，
        不做「先进候选池再升级」两步。走 `push_green_codes_to_l` 同一链路：
        只 ADD 不整组重建（整组重建会清掉牛牛自定义图标）。
        """
        if self.closed or self.busy():
            return
        text = simpledialog.askstring(
            "加入 L 组",
            "输入股票代码（可多只，用逗号 / 空格分隔）：\n例：NVDA, TSLA, 9988",
            parent=self.root,
        )
        if not text:
            return
        raw = [item for item in re.split(r"[,\s;，、；:：]+", text.strip()) if item]
        codes = []
        for item in raw:
            code = normalize_stock_code(item)
            if code is not None and code != BENCHMARK_CODE:
                codes.append(code)
        codes = list(dict.fromkeys(codes))
        if not codes:
            self.set_sync_status("没有识别到有效代码（例：NVDA / AAPL）", error=True)
            return
        existing = set(self.group_stocks(GROUP_L))
        fresh = [code for code in codes if code not in existing]
        skipped = [code for code in codes if code in existing]
        if not fresh:
            self.set_sync_status(
                f"这些票已经在 L 组里了：{format_code_list(skipped)}"
            )
            return
        note = f"（已在组内跳过 {len(skipped)} 只）" if skipped else ""
        self.set_sync_status(f"正在把 {format_code_list(fresh)} 加入 L 组{note}…")
        self.push_green_codes_to_l(fresh)

    def exclude_selected_today(self):
        """右键菜单入口：剔除当前选中的所有票（Ctrl 多选可批量）。"""
        self.exclude_today(self.selected_codes)

    def exclude_today(self, codes=None):
        """当日剔除：今天从软件所有视图消失；在 L 组的票同时从牛牛 L 组移出。

        2026-11-04 用户口径：「删除龙头股，当天就不会出现在 L 组和软件上面」。
        - **软件侧**只改显示层（`display_codes()` 过滤当日名单）：主表、精选、
          龙头展开、表尾「其余」、页头计数、板块最强评选全都一起生效，
          因为这些都从 `display_codes()` 取成员。`pool_codes()` / `group_stocks(GROUP_L)` /
          `screen_stocks` **一律不动** —— 写回仍走数据层，不会丢名单成员。
        - **牛牛侧**对其中已在 L 组的票做一次批量 MOVE_OUT（牛牛 App 里也消失）。
          本地 L 名单刻意保留：否则 L 独有票（不在选股池）连数据层都没了，隔天回不来。
          牛牛 L 组**不自动 ADD 回来**，下次「同步 L」以牛牛为权威会自然纠正本地名单。
        - 美东 04:00 `check_new_session()` 清空名单 → 软件恢复显示。
          撤销走 `restore_today()`（只清名单，不写牛牛）。
        """
        if self.closed or not self.is_pool_view():
            return
        if self.busy():
            self.set_sync_status(
                "有后台任务正在进行，本次「当日剔除」未执行，稍等 1~2 秒再点",
                error=True,
            )
            return
        raw = list(self.selected_codes if codes is None else codes)
        visible = set(self.display_codes())
        excluded = getattr(self, "day_excluded", None)
        if excluded is None:
            excluded = self.day_excluded = set()
        targets = [
            code for code in dict.fromkeys(raw)
            if code in visible and code not in excluded
        ]
        if not targets:
            self.set_sync_status("选中标的没有可剔除的票（可能已剔除或不在表里）")
            return
        excluded.update(targets)
        self.persist_day_excluded()
        self.selected_codes.clear()
        self.render_rows()
        l_set = set(self.group_stocks(GROUP_L))
        l_targets = [code for code in targets if code in l_set]
        detail = f"已当日剔除 {len(targets)} 只（{format_code_list(targets)}）· 今天不再显示"
        if not l_targets:
            self.set_sync_status(detail + "；美东 04:00 自动恢复")
            return

        self.mutate_in_progress = True
        self.set_action_buttons(False, "剔除中…")
        self.set_sync_status(
            detail + f"；正在从牛牛 {GROUP_L} 组移出 {len(l_targets)} 只…"
        )

        def work(ctx):
            ok, error = self.verify_named_group(GROUP_L, ctx)
            if not ok:
                return False, error
            return self._move_out_codes(l_targets, ctx, GROUP_L)

        def done(result):
            self.mutate_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            tail = "；美东 04:00 软件自动恢复，牛牛 L 组不自动加回"
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(
                    detail + f"；牛牛移出异常：{result[1]}" + tail, error=True
                )
                return
            ok, message = result
            if ok:
                self.set_sync_status(
                    detail + f"；已从牛牛 {GROUP_L} 组移出 {len(l_targets)} 只" + tail
                )
            else:
                self.set_sync_status(detail + f"；牛牛移出失败：{message}" + tail, error=True)

        self.run_futu_background(work, done, label="当日剔除")

    def restore_today(self):
        """撤销今天所有剔除：只清显示层名单并重绘，不写牛牛（不自动 ADD 回来）。"""
        if self.closed:
            return
        count = len(getattr(self, "day_excluded", ()) or ())
        if not count:
            self.set_sync_status("今天没有剔除过任何票")
            return
        self.day_excluded.clear()
        self.persist_day_excluded()
        self.render_rows()
        self.set_sync_status(
            f"已恢复今日剔除的 {count} 只 · 软件重新显示；"
            "牛牛 L 组需手动加回或点「同步 L」"
        )

    def restore_hidden_today(self):
        """撤销今天所有隐藏：清隐藏名单 + 重绘（票重新显示、重新占额度）。

        不写牛牛（隐藏本来就没碰牛牛）。
        """
        if self.closed:
            return
        count = len(getattr(self, "featured_excluded", ()) or ())
        if not count:
            self.set_sync_status("今天没有隐藏过任何票")
            return
        self.featured_excluded.clear()
        self.persist_featured_excluded()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已恢复今日隐藏的 {count} 只 · 重新显示并恢复订阅；未改动牛牛 L 组"
        )

    def restore_today_all(self):
        """同时恢复今日剔除 + 今日隐藏的两组名单（页头右键兜底入口）。"""
        if self.closed:
            return
        excluded_count = len(getattr(self, "day_excluded", ()) or ())
        hidden_count = len(getattr(self, "featured_excluded", ()) or ())
        if not excluded_count and not hidden_count:
            self.set_sync_status("今天没有剔除或隐藏过任何票")
            return
        if excluded_count:
            self.day_excluded.clear()
            self.persist_day_excluded()
        if hidden_count:
            self.featured_excluded.clear()
            self.persist_featured_excluded()
        self.render_rows()
        self.refresh_action_bar()
        self.set_sync_status(
            f"已恢复：剔除 {excluded_count} 只 + 隐藏 {hidden_count} 只 · "
            "牛牛 L 组需手动加回或点「同步 L」"
        )

    def show_day_excluded_menu(self, event):
        """页头右键恢复入口：表格被剔空/藏空时也能撤销（没有名字格可右键）。

        同时管两组「今天生效」的名单：
          · **当日剔除**（整天消失 + 会 MOVE_OUT 牛牛）
          · **隐藏**（彻底不盯：不显示、不占额度、不写回牛牛）
        """
        excluded = set(getattr(self, "day_excluded", ()) or ())
        hidden = set(getattr(self, "featured_excluded", ()) or ())
        if not excluded and not hidden:
            self.set_sync_status("今天没有剔除或隐藏过任何票")
            return
        menu = tk.Menu(self.root, tearoff=0)
        if excluded:
            menu.add_command(
                label=f"恢复今日剔除的全部票（{len(excluded)}）",
                command=self.restore_today,
            )
        if hidden:
            menu.add_command(
                label=f"恢复今日隐藏的全部票（{len(hidden)}）",
                command=self.restore_hidden_today,
            )
        if excluded and hidden:
            menu.add_separator()
            menu.add_command(
                label="恢复今日剔除 + 隐藏的全部票",
                command=self.restore_today_all,
            )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def remove_stock(self, code):
        if self.closed or self.busy():
            return

        if not self.is_pool_view():
            return

        if code not in self.group_stocks(GROUP_L):
            return

        group_name = self.group_name
        # 当前组删除写回牛牛（MOVE_OUT）
        self.mutate_in_progress = True
        self.set_sync_status(f"正在从牛牛 {group_name} 删除 {short_code(code)}…")

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return False, error
            ret, message = ctx.modify_user_security(
                group_name,
                ModifyUserSecurityOp.MOVE_OUT,
                [code],
            )
            return ret == RET_OK, message

        def done(result):
            self.mutate_in_progress = False
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"删除异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"从牛牛 {group_name} 删除失败：{message}", error=True)
                return
            self.stocks = [item for item in self.stocks if item != code]
            self.save_group_stocks()
            self.selected_codes.discard(code)
            self.prune_featured_pins()
            # 还在选股池里的票只是「退出 L」，不该连概念分类一起抹掉 ——
            # 否则用户从 L 摘掉一只再看表格，它掉进「未分类」里，还得重新归类。
            if code in self.screen_stocks:
                self.render_rows()
                self.set_sync_status(
                    f"{short_code(code)} 已退出 {group_name} 组 / 牛牛（仍在选股池，可再点「L」加回）"
                )
                return
            self.stock_groups.pop(code, None)
            self.persist_stock_groups()
            self.render_rows()
            self.cleanup_unused([code])
            self.set_sync_status(f"{short_code(code)} 已从 {group_name} / 牛牛删除")
            # 单只 MOVE_OUT 已足够；勿因排队写回触发整组重建（会清图标）。

        self.run_futu_background(work, done, label="删除自选")

    def remove_selected_from_l(self):
        """右键「移出 L 组」：替代 L 组页被催化剂列占掉的行内「删」按钮。

        Ctrl 多选可批量。语义与旧行内「删」一致：本地 L 名单 + 牛牛 L 组一起移出。
        """
        if self.closed or self.busy():
            self.set_sync_status(
                "有后台任务正在进行，本次移出未执行，稍等 1~2 秒再点", error=True
            )
            return
        l_set = set(self.group_stocks(GROUP_L))
        targets = [c for c in dict.fromkeys(self.selected_codes) if c in l_set]
        if not targets:
            self.set_sync_status("选中标的没有在 L 组里的票")
            return
        target_set = set(targets)
        snapshot = list(self.stocks)
        self.mutate_in_progress = True
        self.set_action_buttons(False, "移出中…")
        detail = f"正在从 L 组移出 {len(targets)} 只（{format_code_list(targets)}）"

        def work(ctx):
            ok, error = self.verify_named_group(GROUP_L, ctx)
            if not ok:
                return False, error
            return self._move_out_codes(targets, ctx, GROUP_L)

        def done(result):
            self.mutate_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"移出 L 组异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"移出 L 组失败：{message}", error=True)
                return
            self.stocks = [c for c in snapshot if c not in target_set]
            self.save_group_stocks()
            self.selected_codes.difference_update(target_set)
            self.prune_featured_pins()
            for code in targets:
                if code not in self.screen_stocks:
                    self.stock_groups.pop(code, None)
            self.persist_stock_groups()
            self.render_rows()
            self.cleanup_unused(targets)
            self.set_sync_status(f"已从 L 组 / 牛牛移出 {len(targets)} 只")

        self.run_futu_background(work, done, label="移出L组")

    def add_selected_to_l(self):
        """右键「加入 L 组」：替代选股页/旧 L 页的行内「L」按钮（Ctrl 多选可批量）。"""
        l_set = set(self.group_stocks(GROUP_L))
        targets = [
            c for c in dict.fromkeys(self.selected_codes)
            if c not in l_set and c in self.display_codes()
        ]
        if not targets:
            self.set_sync_status("选中标的没有可加入 L 组的票")
            return
        self.push_green_codes_to_l(targets)

    def clear_active_pool(self):
        """表头「删」：清空 **L 组**（牛牛 MOVE_OUT + 本地名单/分类/精选清空）。

        合并单页后表格里还混着选股池候选票，所以这里**只清 L 组，不动选股池**
        —— 候选票本来就不在 L 里，跟着被清掉会让人丢掉刚选出来的结果。
        想清选股池：右键表头「删」。
        按用户要求**不做二次确认**，单击即执行。
        """
        if self.closed:
            return
        if self.busy():
            # 旧写法静默 return：用户点了表头「删」界面毫无反应，以为已经清空，
            # 过一会儿看到牛牛里还有票 —— 就像「清空没同步到牛牛」。
            # 这里必须明确告诉用户「这次没清」。
            self.set_sync_status(
                "有后台任务正在进行（同步/加入/写回），本次「删」未执行，稍等 1~2 秒再点",
                error=True,
            )
            return
        self.clear_active_group()

    def clear_local_l_only(self):
        """顶部「清空」：**只清本地** L 名单 + 派生本地状态，绝不调用富途。

        2026-11-19 用户口径「清空只会清空软件不会同步到富途牛牛」：
        - 不 MOVE_OUT 牛牛、不写回、不改牛牛组任何成员；
        - 清本地 s_rank_L_stocks.txt + L 组精选 pin / 分类 / 选中态；
        - 选股池 `screen_stocks` 不动（那是选股页的数据）。
        牛牛里还在的票，点「富途→软件」会原样拉回来 —— 这正是「只清软件」的语义。
        读失败护栏：L 名单启动读失败时拒绝写回（防覆盖真名单）。
        """
        if self.closed:
            return
        if self.busy():
            self.set_sync_status(
                "有后台任务正在进行，本次清空未执行，稍等 1~2 秒再点", error=True
            )
            return
        if L_STOCKS_FILE in self._read_failed_files:
            self.set_sync_status(
                "L 名单文件读取失败，修复前不会写回；本次未清空", error=True
            )
            return
        removed = list(self.group_stocks(GROUP_L))
        if not removed:
            self.set_sync_status("本地 L 名单已经是空的（牛牛未改动）")
            return
        previous_group = self.group_key
        self.group_key = GROUP_L
        try:
            self.stocks = []
            self.save_group_stocks(GROUP_L)
            self.selected_codes.clear()
            self.stock_groups.clear()
            self.save_group_map(GROUP_L)
            self.featured_pins = []
            self.persist_featured_pins()
            self.render_rows()
            self.cleanup_unused(removed)
        finally:
            self.group_key = previous_group
        self.set_sync_status(
            f"已清空本地 L 名单 {len(removed)} 只（未同步富途牛牛；"
            "点「富途→软件」可重新拉回）"
        )

    def remove_unqualified_from_l(self):
        """L 组「剔不达标」：把筛查判定不达标的票从**牛牛 L 组 + 本地名单**一起移除。

        2026-11-26 用户口径：高亮标记 + 一个按钮直接删牛牛 L 组的该标的。
        - 不可逆写回（真 MOVE_OUT），因此**二次确认**，并逐只列出代码；
        - 只删「明确判定不达标」的票（qualified is False），数据不足/达标的绝不碰；
        - 只动 L 组（牛牛 + 本地镜像），不碰选股池；隐藏/当日剔除状态照旧。
        """
        if self.closed or self.busy():
            self.set_sync_status(
                "有后台任务正在进行，本次剔除未执行，稍等 1~2 秒再点", error=True
            )
            return
        if getattr(self, "view_mode", VIEW_L) != VIEW_L:
            self.set_sync_status("请切到「L组」页再做达标剔除。")
            return
        targets = self.l_qual_fail_codes()
        if not targets:
            self.set_sync_status(
                "没有明确不达标的票（未筛查或数据不足时不会剔除）"
            )
            return
        # 二次确认：不可逆操作，列代码 + 原因，提示可补回
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass
        try:
            reasons = [
                f"{short_code(c)}（{self.l_qual_status(c)[1]}）" for c in targets
            ]
            confirmed = messagebox.askyesno(
                "剔不达标（删除牛牛 L 组）",
                f"以下 {len(targets)} 只不达标（市值<$20B 或 20日均量<500万股）：\n\n"
                + "、".join(reasons[:12])
                + ("…" if len(reasons) > 12 else "")
                + "\n\n将**从富途牛牛 L 组真正移出**（不可逆，需手工重新加入）。\n"
                "确定继续吗？",
                icon="warning",
                parent=self.root,
            )
        except tk.TclError:
            confirmed = False
        finally:
            if not self.closed:
                try:
                    self.root.attributes("-topmost", True)
                except tk.TclError:
                    pass
        if not confirmed:
            self.set_sync_status("已取消剔不达标（牛牛 L 组未改动）")
            return

        # 直接改 L 组（不经 self.stocks 代理，避免 group_key 不是 L 时误删别组）
        l_stocks = self._groups[GROUP_L]["stocks"]
        snapshot = list(l_stocks)
        target_set = set(targets)
        self.mutate_in_progress = True
        self.set_action_buttons(False, "剔除中…")
        self.set_sync_status(f"正在从牛牛 L 组移除 {len(targets)} 只不达标票…")

        def work(ctx):
            ok, error = self.verify_named_group(GROUP_L, ctx)
            if not ok:
                return False, error
            return self._move_out_codes(targets, ctx, GROUP_L)

        def done(result):
            self.mutate_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"剔不达标异常：{result[1]}", error=True)
                return
            ok, message = result
            if not ok:
                self.set_sync_status(f"剔不达标失败：{message}", error=True)
                return
            self._groups[GROUP_L]["stocks"] = [
                c for c in snapshot if c not in target_set
            ]
            self.save_group_stocks(GROUP_L)
            self.selected_codes.difference_update(target_set)
            self._groups[GROUP_L]["pins"] = [
                c for c in self._groups[GROUP_L]["pins"] if c not in target_set
            ]
            self.save_group_pins(GROUP_L)
            for code in targets:
                if code not in self.screen_stocks:
                    self._groups[GROUP_L]["groups"].pop(code, None)
            self.save_group_map(GROUP_L)
            for code in targets:
                self.l_qual_reasons.pop(code, None)
                self.l_qual_avg_volume.pop(code, None)
            self.render_rows()
            self.cleanup_unused(targets)
            self.set_sync_status(f"已从牛牛 L 组移出 {len(targets)} 只不达标票")

        self.run_futu_background(work, done, label="剔不达标")

    def clear_screen_pool(self):
        if self.closed:
            return
        if self.busy():
            self.set_sync_status(
                "有后台任务正在进行（同步/加入/写回），本次清空未执行，稍等 1~2 秒再点",
                error=True,
            )
            return
        self._screen_init_token += 1
        removed = list(self.screen_stocks)
        self.screen_stocks = []
        self._save_stock_list(SCREEN_STOCKS_FILE, self.screen_stocks)
        self.render_rows()
        self.cleanup_unused(removed)
        self.set_sync_status("已清空选股预览（未改 L 组 / 牛牛）")

    def clear_active_group(self):
        if self.closed or self.busy():
            return

        group_name = self.group_name
        # 清空当前组并写回牛牛（整组 MOVE_OUT）
        self.sync_in_progress = True
        self.set_action_buttons(False, "清空中…")
        self.set_sync_status(f"正在清空牛牛组 {group_name}…")
        local_codes = list(self.stocks)

        def work(ctx):
            ok, error = self.verify_named_group(group_name, ctx)
            if not ok:
                return ("fail", error, None, None, None)
            ok, raw_codes = self.read_group_codes(ctx, group_name=group_name)
            if not ok:
                return ("fail", f"读取组内股票失败：{raw_codes}", None, None, None)
            futu_codes, skipped = self.normalize_pulled_codes(raw_codes)
            for batch in chunk_list(futu_codes, FUTU_GROUP_BATCH_SIZE):
                ret, message = ctx.modify_user_security(
                    group_name,
                    ModifyUserSecurityOp.MOVE_OUT,
                    list(batch),
                )
                if ret != RET_OK:
                    return (
                        "fail",
                        f"清空牛牛 {group_name} 失败：{message}",
                        None,
                        None,
                        None,
                    )
            # 复核：MOVE_OUT 返回 OK ≠ 组里真的空了（富途侧延迟/个别代码移不掉）。
            # 不清干净就落「本地空表」，下次「同步」又把票拉回来 —— 用户看到的就是
            # 「清空没同步到牛牛」。所以这里再读一次，残留就先补一刀 MOVE_OUT 再复查。
            ok, remain_raw = self.read_group_codes(ctx, group_name=group_name)
            remain = []
            if ok:
                remain, _ = self.normalize_pulled_codes(remain_raw)
            if remain:
                for batch in chunk_list(remain, FUTU_GROUP_BATCH_SIZE):
                    ctx.modify_user_security(
                        group_name,
                        ModifyUserSecurityOp.MOVE_OUT,
                        list(batch),
                    )
                ok, remain_raw = self.read_group_codes(ctx, group_name=group_name)
                remain = []
                if ok:
                    remain, _ = self.normalize_pulled_codes(remain_raw)
            return ("ok", futu_codes, skipped, local_codes, remain)

        def done(result):
            self.sync_in_progress = False
            self.set_action_buttons(True)
            if self.closed:
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.set_sync_status(f"清空 {group_name} 组异常：{result[1]}", error=True)
                return
            if result[0] == "fail":
                self.set_sync_status(result[1], error=True)
                return
            _, futu_codes, skipped, local_snapshot, remain = result
            cleanup_codes = list(dict.fromkeys(list(futu_codes) + list(local_snapshot)))
            self.futu_synced = True
            self.stocks = []
            self.save_group_stocks()
            self.featured_pins = []
            self.persist_featured_pins()
            self.selected_codes.clear()
            self.stock_groups.clear()
            self.save_group_map()
            self.render_rows()
            self.cleanup_unused(cleanup_codes)
            if remain:
                preview = "、".join(short_code(code) for code in remain[:6])
                more = f" 等 {len(remain)} 只" if len(remain) > 6 else ""
                self.set_sync_status(
                    f"清空 {group_name} 组未彻底：牛牛移出 {len(futu_codes)} 只，"
                    f"重新读取仍有 {preview}{more} 未移出，请回牛牛手动删除",
                    error=True,
                )
                return
            if not cleanup_codes:
                self.set_sync_status(f"牛牛组 {group_name} 已为空")
                return
            detail = f"已清空 {group_name} 组 {len(futu_codes)} 只（已同步牛牛）"
            if skipped:
                detail += f"；跳过无效 {len(skipped)}"
            # 2026-11-05：软件对牛牛 L 组**只读不写** → 清空后不会再自动补回。
            # 要加票请自己点「加入L」/「+ 加票」/ 行内「L」。
            detail += "；软件不会自动往 L 组补票，要加请点「加入L」或行内「L」"
            self.set_sync_status(detail)

        self.run_futu_background(work, done, label="清空整组")

    def cleanup_unused(self, codes):
        pending = [
            code for code in dict.fromkeys(codes)
            if code != BENCHMARK_CODE and not self.in_pool(code)
        ]
        if not pending:
            return
        for code in pending:
            self.selected_codes.discard(code)
            for key in GROUP_KEYS:
                self._groups[key]["groups"].pop(code, None)
            for mapping in (
                self.pm_volume,
                self.locked_volume,
                self.float_shares,
                self.previous_close,
                self.latest_close,
                self.sort_close,
                self.last_completed_end,
                self.last_kline_request_at,
            ):
                mapping.pop(code, None)
            self._prev_close_conflict.discard(code)
        if pending:
            for key in GROUP_KEYS:
                self.save_group_map(key)
        self.unsubscribe_5m(pending)

    def initialize(self):
        if self.closed:
            return
        # 🚨 OpenD 没开 → 立刻明确提示（2026-11-10）。
        # 否则富途 SDK 会无限重试、界面看着"卡住了"，新手只会以为软件坏了。
        if not getattr(self, "opend_available", True):
            self.set_sync_status(
                "富途 OpenD 没开 —— 先启动 OpenD 再用（否则行情是空的）",
                error=True,
            )
            try:
                messagebox.showwarning(
                    "富途 OpenD 没开",
                    "检测不到富途 OpenD（127.0.0.1:11111）。\n\n"
                    "这个程序要通过 OpenD 取行情，请先：\n"
                    "  1. 打开富途 OpenD 并登录（Windows 版装在 %appdata% 目录）\n"
                    "  2. 下载地址：https://www.futunn.com/OpenAPI\n\n"
                    "OpenD 没开时，表里的本地名单还能看，但行情/相对强度/提醒都不会更新。",
                    parent=self.root,
                )
            except tk.TclError:
                pass
        # 订阅额度查询也走后台：主线程直连 OpenD 会在 OpenD 卡住时冻住整个界面
        # （2026-10-25 审查 轻微⑧；同类改动见 load_initial_state 的注释）
        self.run_futu_background(
            self._query_subscription_quota,
            self._log_quota_result,
            label="订阅额度检查",
        )
        try:
            self.load_initial_state()
        except Exception as error:
            # 初始化出错也必须把三个定时器挂上，否则界面会「看起来正常但永远不刷新」
            self.report_background_error("初始化", error)
        finally:
            self.root.after(PM_REFRESH_MS, self.pm_timer)
            self.root.after(KLINE_CHECK_MS, self.kline_timer)
            self.root.after(WATCHDOG_CHECK_MS, self.watchdog_timer)
            self.root.after(1_500, self.verify_watch_groups_hint)
            # 2026-11-18：默认不再启动自动拉牛牛（用户要求「L组不要自动选股/拉名单」）。
            # 现在只有手动点 L 组页「富途→软件」才拉名单；下面这段仅为可回退保留。
            if AUTO_PULL_ON_STARTUP:
                self._auto_pull_job = self.root.after(
                    AUTO_PULL_DELAY_MS, self.startup_auto_pull
                )
            # 价格提醒：先算基准（盘前高点/昨高昨低昨收），之后每 10 秒轮询一次
            self.root.after(2_000, self.schedule_alert_base_refresh)
            self.root.after(ALERT_POLL_MS, self.alert_timer)
            # L 组达标筛查（2026-11-26）：启动后延迟做一次（只读日K，不改名单），
            # 让 L 组页一打开就能看到不达标高亮；名单仍来自本地、不自动拉牛牛。
            # 35s 而非 6s：提醒基准任务（2s 启动）会给全池拉日 K，实测 exe 启动时
            # 6s 筛查撞上 60次/30s 限频 → 全员 no_data → 一只都不高亮（2026-11-26 事故）。
            # 错峰 + work 内部命中限频再等 31s 重试，双保险。
            self.root.after(35_000, lambda: self.refresh_l_qualification(quiet=True))

    def startup_auto_pull(self):
        """（默认不触发）启动后自动从牛牛拉 L 组。

        2026-11-18 按用户要求关闭启动自动拉取（AUTO_PULL_ON_STARTUP=False）：
        名单变动全部手动，靠 L 组页「富途→软件」按钮。方法保留仅为可回退。
        牛牛读到空名单时 `_pull_group` 会拒绝执行，本地不会被动清空。
        """
        self._auto_pull_job = None
        if self.closed or self.busy():
            return
        self.sync_active_group()

    def load_initial_state(self):
        now = eastern_now()
        # 启动时补齐 L 组行情（一张快照包含 L + QQQ）。
        # 2026-10-20：改走后台线程 —— 旧写法在主线程直接 get_market_snapshot，
        # OpenD 慢或票多时整个界面会先冻住几秒。
        codes = self.all_group_codes()
        self.refresh_active_snapshots_async(force=True, codes=codes)
        self.render_rows()
        self.refresh_all_vs()
        if now.time() >= FIRST_5M_END or self.session_day < now.date():
            self.root.after(80, self.schedule_kline_refresh_async)


    def schedule_auto_classify_on_add(self, code, group_key=None):
        """加票后：仅按概念表分类；未命中进未分类（不调富途）。"""
        group_key = group_key or self.group_key
        if self.closed or not code:
            return
        if code in self._groups[group_key]["groups"]:
            return

        # 每次加票重读文件，改完概念表不用重启也能立刻生效
        self.reload_concepts_from_file(quiet=True)
        if self.assign_from_stock_concept(code, group_key):
            if group_key == self.group_key:
                self.render_rows()
            title = self.stock_concepts.get(code, "")
            self.set_sync_status(
                f"{short_code(code)} 已加入并按概念表分到「{title}」"
            )
            return

        self.set_sync_status(
            f"{short_code(code)} 已加入 · 概念表无条目，进{UNCLASSIFIED_TITLE}"
        )

    def initialize_added(self, code):
        if self.closed or not self.in_pool(code):
            return
        # 走后台快照：主线程不再直接 get_market_snapshot（OpenD 慢时会冻 UI）
        self.refresh_active_snapshots_async(force=True, codes=[code])
        now = eastern_now()
        self.refresh_turnover_cell(code)
        self.refresh_vs_cell(code)
        self.refresh_change_cell(code)
        self.refresh_section_headers()
        self.schedule_sorted_sync()
        if now.time() >= FIRST_5M_END or self.session_day < now.date():
            self.root.after(50, self.schedule_kline_refresh_async)

    def check_new_session(self):
        now = eastern_now()
        if now.time() < PRE_START or self.session_day == now.date():
            return False
        print(f"美东 04:00 进入新监控日：{self.session_day} -> {now.date()}")
        self.session_day = now.date()
        self.ui_5m_boundary = None
        # 新监控日：昨日广度作废，等 08:05 的第一份数据。
        self.market_breadth_last_boundary = None
        self._breadth_attempt_at = 0.0
        self.market_breadth_up = None
        self.market_breadth_down = None
        self.market_breadth_flat = None
        self.paint_breadth(pending_text="涨跌比 -")
        for mapping in (
            self.pm_volume,
            self.locked_volume,
            self.float_shares,
            self.previous_close,
            self.latest_close,
            self.sort_close,
            self.last_completed_end,
            self.last_kline_request_at,
            self.l_qual_market_val,
            self.l_qual_avg_volume,
            self.l_qual_reasons,
        ):
            mapping.clear()
        # 提醒相关：新交易日的盘前高低要重新算；手动价是「昨天的临时覆盖」→ 一并作废
        self.alert_metrics.clear()
        self.alert_last_bar.clear()
        self.alert_stand.clear()
        self.alert_fired.clear()
        # 闪灯也要掐掉：现在两条线都要闪 60 秒，跨日不清会把昨天的闪灯带到新一天。
        # 清空后 tick 链自然停（两个字典都空就不再重排 after），
        # 随后 render_rows() 重建表格，底色按常态重画。
        self.alert_flashing.clear()
        self.alert_flashing_up.clear()
        if self.alert_user_prices or self.alert_user_down_prices:
            self.alert_user_prices.clear()
            self.alert_user_down_prices.clear()
            save_alert_prices(ALERT_PRICES_FILE, {}, session_day=str(self.session_day))
            print("提醒价：进入新交易日，两条线的手动价已作废，恢复自动基准")
        self._prev_close_conflict.clear()
        # 当日剔除：换日整份作废 → 软件恢复显示。
        # 牛牛 L 组**不自动 ADD 回来**（用户口径：只移出、不隔夜补回）；
        # 本地 L 名单也刻意保留，L 独有票隔天才有入口重新显示，
        # 下次「同步 L」以牛牛为权威会自然把本地名单纠正过来。
        if getattr(self, "day_excluded", None):
            self.day_excluded.clear()
            self.persist_day_excluded()
            print("当日剔除：进入新交易日，名单已清空，股票恢复显示")
        # 🚨 **隐藏名单同样当天有效**（2026-11-05 用户口径「隐藏只要保持一天」）：
        # 盘前 L 组每天重建，昨天的隐藏不该污染今天 → 换日整份清空，恢复显示。
        # 与当日剔除的区别：隐藏**从不碰牛牛**，所以清空就是纯粹的显示层恢复。
        if getattr(self, "featured_excluded", None):
            self.featured_excluded.clear()
            self.persist_featured_excluded()
            print("隐藏：进入新交易日，名单已清空，股票恢复显示")
        # 龙头快照也跟着清：昨天的龙头不该今天报「新龙头」
        self._leader_snapshot = None
        self.render_rows()
        self.paint_header_status()
        self.refresh_active_snapshots_async(force=True)
        return True

    def refresh_active_snapshots_async(self, force=True, codes=None):
        """后台批量快照刷新（选股大名单不堵 UI）。

        codes=None → 刷新当前页全量；否则只刷新指定代码（加票后补单只行情）。
        上一轮还没跑完时，把这次的票**排队**，等那一轮结束后合并补拉 ——
        旧写法直接 return，批量加票时除第一只以外都拿不到行情（要等下一次 pm_timer）。
        """
        if self.closed:
            return
        targets = list(codes) if codes else self.active_codes()
        if not targets:
            return
        if self._pm_job_running:
            self._pm_pending_codes.update(targets)
            return
        self._pm_job_running = True
        token = self._screen_init_token
        view = self.view_mode
        # 会话日快照：04:00 后回来的旧数据直接丢弃（check_new_session 清过各 map，
        # 旧数据写回去会让昨天的 frozen 量/昨收复活，2026-10-25 审查 中危③）。
        session_day = self.session_day
        pending = list(dict.fromkeys(targets + [BENCHMARK_CODE]))

        def work(ctx):
            return fetch_snapshot_seeds(ctx, pending)

        def done(result):
            try:
                self._apply_snapshot_result(result, view, token, session_day)
            finally:
                self._pm_job_running = False
                self._drain_pending_snapshot_codes(pending)

        self.run_futu_background(work, done, label="行情快照")

    def _drain_pending_snapshot_codes(self, requested=None):
        """把刷新期间排队的票合并成下一轮快照请求。

        requested: 刚刚这一轮**已经请求过**的代码集合。排队票里已在这批中的就不必
        再补拉一轮 —— 旧写法无脑全补，同一批票被连拉两次，白耗富途订阅配额
        （2026-10-25 审查 轻微⑩）。
        """
        if self.closed or not self._pm_pending_codes:
            self._pm_pending_codes.clear()
            return
        already = set(requested or ())
        extra = [
            code
            for code in self._pm_pending_codes
            if code not in already and (code == BENCHMARK_CODE or self.in_tracked_pool(code))
        ]
        self._pm_pending_codes.clear()
        if not extra:
            return
        try:
            self.root.after(400, lambda: self.refresh_active_snapshots_async(codes=extra))
        except tk.TclError:
            pass

    def _apply_snapshot_result(self, result, view, token, session_day=None):
        """把一批快照结果落到内存与当前页（只在 UI 线程调用）。"""
        if self.closed:
            return
        if isinstance(result, tuple) and result and result[0] == "__error__":
            self.report_background_error("行情快照", result[1])
            return
        if session_day is not None and self.session_day != session_day:
            # 跨 04:00 会话翻转：旧监控日的快照全部丢弃，不写回任何 map
            # （2026-10-25 审查 中危③，与 kline done 同一处理）。
            return
        if view == VIEW_SCREEN and token != self._screen_init_token:
            return
        if not isinstance(result, dict):
            self.report_background_error("行情快照", "返回数据格式异常")
            return
        now = eastern_now()
        for code, info in result.items():
            # ETF 票也在这里落数值（2026-11-25 修）：原来用 in_pool() 只认 L，
            # 19 只 ETF 的快照被整批丢弃，ETF 页只有 QQQ 有涨跌幅。
            if code != BENCHMARK_CODE and not self.in_tracked_pool(code):
                continue
            self.apply_metric_seed(code, info)
            if (
                code != BENCHMARK_CODE
                and now.time() >= PRE_LOCK_TIME
                and code not in self.locked_volume
            ):
                volume = self.get_pm_volume_value(code)
                if volume is not None:
                    self.locked_volume[code] = volume
            # 合并单页后表格一直挂着：不管这批快照是「轮询」还是「选股补数」来的，
            # 命中的格子都就地刷（不再按 view_mode 判断，否则补数结果不会上屏）。
            # 🚨 2026-11-25：旧的 `if code != BENCHMARK_CODE` 守卫必须去掉 ——
            # QQQ 现在是 ETF 页的普通一行，基准票被跳过 → 现价在动、格子却永远
            # 停在首帧（用户实测 QQQ 卡 -4.35% 不动）。三个 refresh_* 内部都有
            # `rows = self.rows.get(code); if not rows: return`，当前页没这行时是
            # no-op，所以放开守卫对 L 组/选股页零影响。
            self.refresh_turnover_cell(code)
            self.refresh_vs_cell(code)
            self.refresh_change_cell(code)
        self.paint_header_status()
        self.refresh_section_headers()
        self.schedule_sorted_sync(delay_ms=400)

    def pm_timer(self):
        if self.closed:
            return
        try:
            self.check_new_session()
            if not self.active_codes():
                return
            if is_weekend():
                return
            # 选股 / L 组统一后台快照，不再主线程逐只打历史K
            force = PRE_START <= eastern_now().time() < PRE_LOCK_TIME
            self.refresh_active_snapshots_async(force=force)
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
            if is_weekend():
                return
            self.schedule_kline_refresh_async()
            self.check_market_breadth()
        except Exception as error:
            print(f"5 分钟 K 定时器异常：{error}")
        finally:
            if not self.closed:
                self.root.after(KLINE_CHECK_MS, self.kline_timer)

    def schedule_kline_refresh_async(self):
        """后台拉取名单组（L）完整 5M；不堵 UI。"""
        if self.closed or self._kline_job_running:
            return
        now = eastern_now()
        if self.session_day == now.date() and now.time() < FIRST_5M_END:
            return
        expected_end = self.get_expected_completed_end(now)
        if expected_end is None:
            return
        now_naive = naive_eastern(now)
        due = []
        for code in self.kline_codes():
            if code != BENCHMARK_CODE and not self.in_tracked_pool(code):
                continue
            last_end = self.last_completed_end.get(code)
            if last_end is not None and last_end >= expected_end:
                continue
            last_request = self.last_kline_request_at.get(code)
            if (
                last_request is not None
                and (now_naive - last_request).total_seconds() < KLINE_RETRY_SECONDS
            ):
                continue
            due.append(code)
        due = due[:KLINE_BATCH_PER_TICK]
        if not due:
            return

        self._kline_job_running = True
        for code in due:
            self.last_kline_request_at[code] = now_naive
        fetch_num = self.get_5m_fetch_num(expected_end, now=now)
        session_day = self.session_day

        def work(ctx):
            # 必须 ETH：Session.NONE 的实时5M 只有常规盘，盘前会拿到昨收 K
            try:
                ret, message = ctx.subscribe(
                    due,
                    [SubType.K_5M],
                    subscribe_push=False,
                    extended_time=True,
                    session=Session.ETH,
                )
            except TypeError:
                try:
                    ret, message = ctx.subscribe(
                        due,
                        [SubType.K_5M],
                        subscribe_push=False,
                        session=Session.ETH,
                    )
                except TypeError:
                    ret, message = ctx.subscribe(
                        due,
                        [SubType.K_5M],
                        subscribe_push=False,
                    )
            if ret != RET_OK:
                return ("__error__", f"订阅失败：{message}")

            results = []
            for code in due:
                try:
                    ret, data = ctx.get_cur_kline(
                        code=code,
                        num=fetch_num,
                        ktype=SubType.K_5M,
                        autype=PRICE_AUTYPE,
                    )
                except Exception as error:
                    print(f"{code} 读取实时5分钟K异常：{error}")
                    continue
                if ret != RET_OK:
                    continue
                work_data = prepare_kline_data(data)
                if work_data.empty or "close" not in work_data.columns:
                    continue
                work_data = work_data[work_data["_datetime"].dt.date == session_day].copy()
                work_data = work_data.dropna(subset=["close"]).sort_values("_datetime")
                if work_data.empty:
                    continue
                matched = work_data[work_data["_datetime"] == pd.Timestamp(expected_end)]
                if matched.empty:
                    continue
                try:
                    close = float(matched.iloc[-1]["close"])
                except (TypeError, ValueError):
                    continue
                if not pd.notna(close) or close <= 0:
                    continue
                # 昨收第二来源（2026-11-18 默认关闭，见 KLINE_PREV_CLOSE_CROSSCHECK）：
                # 当日首根 5M 的 last_close 实测是盘前价而非昨收，拿它对账会污染整列。
                # 开关关闭时直接存 None，省掉逐票计算；保留计算路径供回退。
                session_prev_close = (
                    kline_session_prev_close(work_data) if KLINE_PREV_CLOSE_CROSSCHECK else None
                )
                results.append((code, close, session_prev_close))
            return (expected_end, results)

        def done(result):
            self._kline_job_running = False
            if self.closed:
                return
            if self.session_day != session_day:
                # 跨 04:00 会话翻转：这批是旧监控日的 K 线，全部丢弃。
                # check_new_session 已清空 last_completed_end / sort_close，
                # 这里再写回去等于让昨天的数据复活（2026-10-25 审查 中危③）。
                return
            if isinstance(result, tuple) and result and result[0] == "__error__":
                self.report_background_error("5分钟K线", result[1])
                return
            if not isinstance(result, tuple) or len(result) != 2:
                return
            boundary, rows = result
            # 订阅登记：只有真的订阅过才谈得上退订。
            # 旧代码 subscribed_5m 永远是空集合，unsubscribe_5m 整体空转 ——
            # 选股池的票离开页面后还挂在富途订阅里白扣额度（2026-10-25 审查 轻微⑦）。
            self.subscribed_5m.update(due)
            for row in rows:
                code, close = row[0], row[1]
                session_prev_close = row[2] if len(row) > 2 else None
                if code != BENCHMARK_CODE and not self.in_tracked_pool(code):
                    continue
                self.last_completed_end[code] = boundary
                # 5M 只写**排序价**（同一根内恒定 → 排序/精选不抖）。
                # 显示价交给快照，否则现价会锁在 5 分钟前的收盘上（2026-10-15 修）。
                self.sort_close[code] = close
                # 昨收对账 2026-11-18 默认关闭（首根 last_close 是盘前价，会改错昨收）。
                # only when 开关打开才走对账；保留函数体供回退。
                if KLINE_PREV_CLOSE_CROSSCHECK and session_prev_close is not None:
                    self._cross_check_previous_close(code, session_prev_close)
            self.note_5m_boundary(boundary)
            if rows:
                # 排序价变了 → 分栏顺序/精选可能变，重排一次；
                # 单元格数值由快照刷新，这里不重复刷（省一次全表遍历）。
                self.refresh_section_headers()
                self.paint_header_status()
                self.schedule_sorted_sync(delay_ms=400)

        self.run_futu_background(work, done, label="5分钟K线")

    def _query_subscription_quota(self, ctx):
        """后台查询富途订阅额度（OpenD 卡住也不会冻 UI）。"""
        try:
            ret, data = ctx.query_subscription()
        except Exception as error:
            return ("__error__", str(error))
        if ret == RET_OK and isinstance(data, dict):
            return ("ok", data)
        return ("__error__", f"query_subscription 返回 {ret}")

    def _log_quota_result(self, result):
        if self.closed:
            return
        if isinstance(result, tuple) and result and result[0] == "__error__":
            self.report_background_error("订阅额度检查", result[1], to_status=False)
            return
        _kind, data = result
        try:
            print(
                "富途订阅额度："
                f"本连接已用={data.get('own_used', '-')}，"
                f"剩余={data.get('remain', '-')}"
            )
        except AttributeError:
            pass

    def log_api_quota(self):
        """保留给手动调用；启动路径已改走 _query_subscription_quota（后台）。"""
        try:
            ret, data = self.ctx.query_subscription()
            if ret == RET_OK and isinstance(data, dict):
                print(
                    "富途订阅额度："
                    f"本连接已用={data.get('own_used', '-')}，"
                    f"剩余={data.get('remain', '-')}"
                )
        except Exception as error:
            print(f"查询订阅额度异常：{error}")

    def _cross_check_previous_close(self, code, session_prev_close):
        """⚠️ 默认停用（2026-11-18，`KLINE_PREV_CLOSE_CROSSCHECK=False`）。

        曾用**当日首根 5M K 的 last_close** 给昨收做二次校验（防盘中冷启动首值
        是 T-2、之后每轮一致导致冲突检测永不触发，2026-10-25 审查 中危①）。
        2026-11-18 实盘推翻其前提：**首根 last_close 是盘前价、不是昨收**，
        拿它对账把正确昨收改错（7 只里 5 只中招）→ 涨幅/相对强度整列失真。
        保留函数体仅供回退，调用点已用开关守卫，正常情况下不会走到这里。
        """
        if session_prev_close is None or session_prev_close <= 0:
            return
        if eastern_now().time() < REGULAR_OPEN:
            return
        existing = self.previous_close.get(code)
        if existing is None:
            # 快照还没到：先采用 K 线基准，等快照来再走 _resolve_previous_close
            self.previous_close[code] = session_prev_close
            self._prev_close_conflict.discard(code)
            return
        try:
            current = float(existing)
        except (TypeError, ValueError):
            return
        if not pd.notna(current) or current <= 0:
            return
        drift = abs(session_prev_close - current) / current
        if drift <= PREV_CLOSE_SANITY_TOLERANCE:
            self._prev_close_conflict.discard(code)
            return
        if code in self._prev_close_conflict:
            return
        self._prev_close_conflict.add(code)
        self.previous_close[code] = session_prev_close
        print(
            f"{code} 昨收基准纠错（当日首根 5M 对账）：{current:.4f} → "
            f"{session_prev_close:.4f}（偏离 {drift * 100:.2f}%，快照首值为 T-2 口径）"
        )
        self.set_sync_status(
            f"{short_code(code)} 昨收基准已按当日首根 5M 纠错（原值偏离 {drift * 100:.1f}%）"
        )

    def _resolve_previous_close(self, code, incoming):
        """昨收基准归一：盘前反推值优先，盘中 prev_close 明显偏离时判为 T-2 口径并保留旧值。

        背景（2026-10-15 实测）：盘前 `prev_close_price` 不可信，比
        `pre_price / (1 + pre_change_rate/100)` 反推值高 2.8%~10.1%（T-2 口径）。
        反推值来自富途自己的 `pre_change_rate`，天然可信；开盘后程序改用
        `prev_close_price`，若此时富途仍是 T-2，全表涨幅会瞬间跳 3~10%。
        因此这里做一次合理性校验：差得离谱就**沿用已有值**并只提示一次。
        """
        if incoming is None:
            return self.previous_close.get(code)
        try:
            candidate = float(incoming)
        except (TypeError, ValueError):
            return self.previous_close.get(code)
        if not pd.notna(candidate) or candidate <= 0:
            return self.previous_close.get(code)
        existing = self.previous_close.get(code)
        if existing is None:
            return candidate
        try:
            current = float(existing)
        except (TypeError, ValueError):
            return candidate
        if not pd.notna(current) or current <= 0:
            return candidate
        drift = abs(candidate - current) / current
        if drift > PREV_CLOSE_SANITY_TOLERANCE:
            if code not in self._prev_close_conflict:
                self._prev_close_conflict.add(code)
                print(
                    f"{code} 昨收口径异常：保留 {current:.4f}，"
                    f"忽略新值 {candidate:.4f}（偏离 {drift * 100:.2f}%，疑似 T-2）"
                )
                self.set_sync_status(
                    f"{short_code(code)} 昨收口径异常（偏离 {drift * 100:.1f}%），已沿用原基准"
                )
            return current
        self._prev_close_conflict.discard(code)
        return candidate

    def apply_metric_seed(self, code, info):
        if not info:
            return
        shares = info.get("float_shares")
        if shares is not None:
            self.float_shares[code] = shares
        # L 组达标筛查：市值随快照刷新（total_market_val 优先，退回流通市值）
        total_mv = info.get("total_market_val")
        if total_mv is None:
            total_mv = info.get("circular_market_val")
        if total_mv is not None:
            self.l_qual_market_val[code] = total_mv
        self.previous_close[code] = self._resolve_previous_close(
            code, info.get("previous_close")
        )
        pre_volume = info.get("pre_volume")
        if pre_volume is not None:
            self.pm_volume[code] = pre_volume
        # 显示价：始终跟快照（盘前 pre_price / 盘中 last_price）。
        # 2026-10-15 起**不再**被 5M 门禁挡住 —— 旧写法 `code not in last_completed_end`
        # 会让现价永久锁在 5 分钟前的 K 线上，且 5M 一旦卡住就再也救不回来。
        # 排序稳定性改由 sort_close（5M 收盘价）单独承担，见 get_sort_price。
        if "latest_price" in info:
            latest_price = info.get("latest_price")
            if latest_price is not None:
                self.latest_close[code] = latest_price
            # 2026-10-25 修：旧写法在这里 `pop` 掉已有显示价。
            # 盘前无成交、夜间时段的票 pre_price 就是 None —— 一次快照缺价
            # 就会把上一轮好不容易拿到的现价抹掉，相对强度整列变成「-」，
            # 且 sort_close 的 8% 回退判断也跟着失效。None 一律沿用旧值。

    # 注：原 load_quote_snapshots（主线程同步拉快照）已于 2026-10-20 移除 ——
    # 它会让 UI 在 OpenD 慢/票多时冻住，全部改走 refresh_active_snapshots_async（后台线程）。

    def unsubscribe_5m(self, codes):
        pending = [
            code for code in dict.fromkeys(codes)
            if code in self.subscribed_5m and code != BENCHMARK_CODE
        ]
        if not pending:
            return
        try:
            ret, message = self.ctx.unsubscribe(pending, [SubType.K_5M])
        except Exception as error:
            print(f"实时5分钟K退订异常：{error}")
            return
        if ret != RET_OK:
            print(f"实时5分钟K退订失败：{message}")
            return
        self.subscribed_5m.difference_update(pending)

    def get_5m_fetch_num(self, expected_end, now=None):
        if now is None:
            now = eastern_now()
        elapsed_seconds = max(0.0, (naive_eastern(now) - expected_end).total_seconds())
        elapsed_bars = math.ceil(elapsed_seconds / (5 * 60))
        return min(1000, max(20, elapsed_bars + 13))

    def get_expected_completed_end(self, now):
        now_naive = naive_eastern(now)
        confirmed_now = now_naive - timedelta(seconds=KLINE_CONFIRM_DELAY_SECONDS)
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

    def on_close(self):
        if self._close_started:
            return
        self._close_started = True
        self._hide_catalyst_tooltip()   # 关窗先收起气泡
        for job in (
            self.geometry_save_job,
            self._sort_sync_job,
            self._order_push_job,
            self._alert_flash_job,
        ):
            if job is None:
                continue
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        self._alert_flash_job = None
        self.save_window_geometry()
        alive = [item for item in self._bg_threads if item.is_alive()]
        if alive:
            # 写回/清空这类线程必须给它机会跑完：中途被硬杀会把牛牛组留在
            # 「已 MOVE_OUT、未 ADD」的空态，且程序已退出无法自动补回。
            self.set_sync_status(
                f"正在等待 {len(alive)} 个后台任务收尾（最多 {CLOSE_WAIT_SECONDS:.0f} 秒）…"
            )
        self.closed = True
        self._close_deadline = time.monotonic() + CLOSE_WAIT_SECONDS
        self._wait_background_then_close()

    def _wait_background_then_close(self):
        alive = [item for item in self._bg_threads if item.is_alive()]
        if alive and time.monotonic() < self._close_deadline:
            try:
                self.root.after(120, self._wait_background_then_close)
                return
            except tk.TclError:
                pass
        if alive:
            print(
                f"关窗超时：仍有 {len(alive)} 个后台任务未结束，强制退出"
                "（牛牛名单可能不完整，下次启动请先「同步」核对）"
            )
        try:
            self.ctx.close()
        except Exception as error:
            print(f"关闭富途连接异常：{error}")
        try:
            self.root.destroy()
        except tk.TclError:
            pass


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
