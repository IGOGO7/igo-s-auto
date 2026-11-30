"""选股 L 盯盘 —— 独立小工具（2026-11-09）。

从主程序 `s_rank.py` 里分离出来的**精简版**（2026-11-25 起三页）：
  · 三个页签：「L组」（牛牛 L 组名单，第一界面） / 「选股」（条件选股结果） / 「ETF」（牛牛 ETF 组只读镜像，
    5 列：代码+中文含义 / 涨跌幅 / 盘前成交量 / 相对强度 / 催化剂）；
  · 按钮按页归位：
      选股页：「条件选股」+「加入L」
      L 组页：「富途→软件」+「软件→富途」+「清空」+「剔不达标」
      ETF 页：「富途→软件」（只读拉牛牛 ETF 组，不写回）
    「富途→软件」拉牛牛 L 组覆盖本地；「软件→富途」按本地全量覆盖牛牛（无确认，单击即执行）。
    「剔不达标」（2026-11-26）：市值≥$20B + 20日均量≥500万股不达标的票名字格标红，
    点按钮二次确认后从牛牛 L 组真正移出（不可逆）；数据不足的票（如 ETF）不动。
  · 表格末列的行内按钮**不建**（纯只读）—— 行内「L」/「删」要连牛牛写名单，
    跟主程序同时开会互相覆盖本地名单文件。批量加票请用选股页「加入L」。

它跟主程序读同一批数据文件（`s_rank_L_stocks.txt` / `s_rank_screen.txt` 等），
所以在主程序里改过的东西这边立刻能看到。

用法：
    源码运行： .venv\\Scripts\\python.exe s_rank_lite.py
    打包运行： build_lite.bat  →  dist\\选股L盯盘.exe
"""
import os
import sys

# 打包成 exe 后要保证能找到同目录的数据文件（BASE_DIR 依赖 __file__）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import s_rank as sr  # noqa: E402


class LiteApp(sr.App):
    """lite 版主窗口：L组 / 选股 / ETF 三页（L组第一），按钮按页归位（含双向同步）。

    关键点：`lite_mode` 必须在 `super().__init__()` **之前**设好 ——
    `App.__init__` 第一行就把它读进 `self.lite_mode`，build_ui 全靠它决定显示什么。
    """

    def __init__(self, root):
        self.lite_mode = True
        super().__init__(root)


def main():
    import tkinter as tk

    root = tk.Tk()
    LiteApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
