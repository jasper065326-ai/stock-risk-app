"""J 量化回測引擎（QuantConnect 風格）

設計原則
- 逐根 K 線事件驅動：收盤產生訊號，下一根開盤成交，不偷看未來。
- 台股成本：手續費（可打折、最低手續費）、賣出證交稅、滑價、整張/零股。
- 美股成本：每筆固定佣金＋滑價。
- 只做多（台股散戶實際可行的方式），部位 0%~100%。
- 停損停利以盤中最高/最低價判斷；跳空時用開盤價成交（較保守）。
- 內建策略與自訂 Python 策略走同一套撮合，結果可互相比較。

本模組不依賴 Streamlit，可單獨測試。
"""

from __future__ import annotations

import ast
import builtins as _builtins
import math
from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np
import pandas as pd

TRADING_DAYS = 252


# =========================
# 成本模型
# =========================

@dataclass
class CostModel:
    market: str = "TW"          # "TW" 台股 / "US" 美股
    fee_rate: float = 0.001425  # 台股手續費率
    fee_discount: float = 1.0   # 手續費折數，6 折填 0.6
    min_fee: float = 20.0       # 台股每筆最低手續費
    tax_rate: float = 0.003     # 台股賣出證交稅（股票 0.3%、ETF 0.1%）
    slippage: float = 0.001     # 滑價（成交價不利方向 0.1%）
    us_commission: float = 0.0  # 美股每筆佣金（美元）
    lot_size: int = 1           # 1 = 零股；1000 = 只買整張

    def commission(self, amount: float) -> float:
        if amount <= 0:
            return 0.0
        if self.market == "US":
            return float(self.us_commission)
        # 台股手續費無條件捨去到元，但不低於最低手續費
        return float(max(math.floor(amount * self.fee_rate * self.fee_discount), self.min_fee))

    def sell_tax(self, amount: float) -> float:
        if self.market == "US" or amount <= 0:
            return 0.0
        return float(math.floor(amount * self.tax_rate))

    def buy_fill(self, price: float) -> float:
        return price * (1 + self.slippage)

    def sell_fill(self, price: float) -> float:
        return price * (1 - self.slippage)


def default_costs(market: str, is_etf: bool = False) -> CostModel:
    if market == "US":
        return CostModel(market="US", us_commission=0.0, slippage=0.0005, tax_rate=0.0, min_fee=0.0)
    return CostModel(market="TW", tax_rate=0.001 if is_etf else 0.003)


# =========================
# 技術指標（全部只用當根以前的資料）
# =========================

def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(int(n)).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=int(n), adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    dif = ema(s, fast) - ema(s, slow)
    dea = dif.ewm(span=int(signal), adjust=False).mean()
    return dif, dea, dif - dea


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0):
    mid = sma(s, n)
    sd = s.rolling(int(n)).std(ddof=0)
    return mid + k * sd, mid, mid - k * sd


def kd(df: pd.DataFrame, n: int = 9):
    low_n = df["Low"].rolling(int(n)).min()
    high_n = df["High"].rolling(int(n)).max()
    rsv = ((df["Close"] - low_n) / (high_n - low_n).replace(0, np.nan) * 100).fillna(50)
    k_vals, d_vals = [], []
    k_prev = d_prev = 50.0
    for i, v in enumerate(rsv.values):
        if i < n - 1:
            k_vals.append(np.nan)
            d_vals.append(np.nan)
            continue
        k_prev = k_prev * 2 / 3 + v / 3
        d_prev = d_prev * 2 / 3 + k_prev / 3
        k_vals.append(k_prev)
        d_vals.append(d_prev)
    return pd.Series(k_vals, index=df.index), pd.Series(d_vals, index=df.index)


# =========================
# 內建策略：回傳「每根收盤後的目標部位」0~1
# =========================

def _state_machine(entry: pd.Series, exit_: pd.Series) -> pd.Series:
    """進場訊號為真時持有，出場訊號為真時空手，其餘維持前一狀態。"""
    out = np.zeros(len(entry))
    holding = 0.0
    e = entry.fillna(False).values
    x = exit_.fillna(False).values
    for i in range(len(out)):
        if holding == 0 and e[i]:
            holding = 1.0
        elif holding == 1 and x[i]:
            holding = 0.0
        out[i] = holding
    return pd.Series(out, index=entry.index)


def strat_buy_hold(df):
    return pd.Series(1.0, index=df.index)


def strat_sma_cross(df, fast=20, slow=60):
    c = df["Close"]
    f, s = sma(c, fast), sma(c, slow)
    return ((f > s) & s.notna()).astype(float)


def strat_ema_cross(df, fast=12, slow=26):
    c = df["Close"]
    f, s = ema(c, fast), ema(c, slow)
    warm = pd.Series(np.arange(len(c)) >= slow, index=c.index)
    return ((f > s) & warm).astype(float)


def strat_macd(df, fast=12, slow=26, signal=9):
    dif, dea, _ = macd(df["Close"], fast, slow, signal)
    warm = pd.Series(np.arange(len(dif)) >= slow + signal, index=dif.index)
    return ((dif > dea) & warm).astype(float)


def strat_rsi(df, period=14, low=30, high=70):
    r = rsi(df["Close"], period)
    return _state_machine(r < low, r > high)


def strat_bollinger(df, period=20, k=2.0):
    up, mid, lo = bollinger(df["Close"], period, k)
    c = df["Close"]
    return _state_machine(c < lo, c > mid)


def strat_donchian(df, entry=20, exit=10):
    # 突破「前 N 日」高點進場、跌破「前 M 日」低點出場（不含當日，避免偷看）
    hi = df["High"].rolling(int(entry)).max().shift(1)
    lo = df["Low"].rolling(int(exit)).min().shift(1)
    c = df["Close"]
    return _state_machine(c > hi, c < lo)


def strat_kd(df, n=9, low=20, high=80):
    k, d = kd(df, n)
    golden = (k > d) & (k.shift(1) <= d.shift(1)) & (k < low + 30)
    death = ((k < d) & (k.shift(1) >= d.shift(1)) & (k > high - 30)) | (k > high + 10)
    return _state_machine(golden, death)


# 參數規格：(key, 標籤, 預設, 最小, 最大, 步進)
STRATEGIES = {
    "均線交叉": dict(
        func=strat_sma_cross,
        params=[("fast", "短均線（日）", 20, 2, 120, 1), ("slow", "長均線（日）", 60, 5, 250, 1)],
        valid=lambda p: p["fast"] < p["slow"],
        desc="短均線在長均線之上持有，跌破就出場。經典趨勢策略。",
    ),
    "EMA 交叉": dict(
        func=strat_ema_cross,
        params=[("fast", "短 EMA（日）", 12, 2, 120, 1), ("slow", "長 EMA（日）", 26, 5, 250, 1)],
        valid=lambda p: p["fast"] < p["slow"],
        desc="指數移動平均交叉，對近期價格較敏感，訊號比均線早。",
    ),
    "MACD 交叉": dict(
        func=strat_macd,
        params=[("fast", "快線", 12, 2, 50, 1), ("slow", "慢線", 26, 5, 100, 1),
                ("signal", "訊號線", 9, 2, 30, 1)],
        valid=lambda p: p["fast"] < p["slow"],
        desc="DIF 在 DEA（訊號線）之上持有，死亡交叉出場。",
    ),
    "RSI 超賣反彈": dict(
        func=strat_rsi,
        params=[("period", "RSI 週期", 14, 2, 50, 1), ("low", "超賣買進（低於）", 30, 5, 50, 1),
                ("high", "超買賣出（高於）", 70, 50, 95, 1)],
        valid=lambda p: p["low"] < p["high"],
        desc="RSI 跌到超賣區買進，回到超買區賣出。均值回歸策略。",
    ),
    "布林通道回歸": dict(
        func=strat_bollinger,
        params=[("period", "通道週期", 20, 5, 100, 1), ("k", "標準差倍數", 2.0, 1.0, 3.5, 0.1)],
        valid=lambda p: True,
        desc="收盤跌破下軌買進，回到中軌賣出。",
    ),
    "唐奇安突破（海龜）": dict(
        func=strat_donchian,
        params=[("entry", "突破 N 日高點", 20, 5, 120, 1), ("exit", "跌破 M 日低點", 10, 3, 60, 1)],
        valid=lambda p: p["exit"] <= p["entry"],
        desc="創 N 日新高進場、破 M 日新低出場。海龜交易法則。",
    ),
    "KD 黃金交叉": dict(
        func=strat_kd,
        params=[("n", "KD 週期", 9, 3, 30, 1), ("low", "低檔區", 20, 5, 40, 1),
                ("high", "高檔區", 80, 60, 95, 1)],
        valid=lambda p: p["low"] < p["high"],
        desc="K 在低檔向上穿過 D 買進，高檔死亡交叉或過熱賣出。",
    ),
    "買進持有": dict(
        func=strat_buy_hold, params=[], valid=lambda p: True,
        desc="第一天買進一直抱著，當作比較基準。",
    ),
}


def builtin_targets(df: pd.DataFrame, name: str, params: dict) -> pd.Series:
    spec = STRATEGIES[name]
    return spec["func"](df, **params).reindex(df.index).fillna(0.0).clip(0, 1)


# =========================
# 自訂策略 API（仿 QuantConnect）
# =========================

class Strategy:
    """自訂策略的基底類別。

    覆寫 initialize() 設定參數、覆寫 on_data(bar) 每根 K 線收盤後決定部位。
    下單：set_holdings(0~1) 調整到資金比例、liquidate() 全部賣出。
    下單會在「下一根開盤」成交。
    """

    def __init__(self, engine: "_Engine"):
        self._e = engine

    # ---- 給使用者覆寫 ----
    def initialize(self):
        pass

    def on_data(self, bar):
        pass

    # ---- 下單 ----
    def set_holdings(self, fraction):
        self._e.target = float(min(max(fraction, 0.0), 1.0))

    def liquidate(self):
        self._e.target = 0.0

    # ---- 狀態 ----
    @property
    def invested(self):
        return self._e.shares > 0

    @property
    def shares(self):
        return self._e.shares

    @property
    def cash(self):
        return self._e.cash

    @property
    def equity(self):
        return self._e.equity

    @property
    def avg_price(self):
        return self._e.avg_cost if self._e.shares > 0 else None

    @property
    def bar_index(self):
        return self._e.i

    @property
    def time(self):
        return self._e.index[self._e.i]

    # ---- 資料與指標（只回傳到目前這根為止） ----
    def history(self, n=None, field_name="Close"):
        i = self._e.i
        col = self._e.arrays.get(field_name)
        if col is None:
            raise ValueError("欄位只能是 Open / High / Low / Close / Volume")
        start = 0 if n is None else max(0, i + 1 - int(n))
        return col[start:i + 1].copy()

    def _cached(self, key, maker):
        cache = self._e.ind_cache
        if key not in cache:
            cache[key] = maker()
        return cache[key]

    def _at(self, series, ago=0):
        j = self._e.i - int(ago)
        if j < 0:
            return float("nan")
        v = series.iloc[j] if hasattr(series, "iloc") else series[j]
        return float(v)

    def sma(self, n, ago=0):
        s = self._cached(("sma", n), lambda: sma(self._e.df["Close"], n))
        return self._at(s, ago)

    def ema(self, n, ago=0):
        s = self._cached(("ema", n), lambda: ema(self._e.df["Close"], n))
        return self._at(s, ago)

    def rsi(self, n=14, ago=0):
        s = self._cached(("rsi", n), lambda: rsi(self._e.df["Close"], n))
        return self._at(s, ago)

    def macd(self, fast=12, slow=26, signal=9, ago=0):
        dif, dea, hist = self._cached(("macd", fast, slow, signal),
                                      lambda: macd(self._e.df["Close"], fast, slow, signal))
        return self._at(dif, ago), self._at(dea, ago), self._at(hist, ago)

    def bollinger(self, n=20, k=2.0, ago=0):
        up, mid, lo = self._cached(("bb", n, k), lambda: bollinger(self._e.df["Close"], n, k))
        return self._at(up, ago), self._at(mid, ago), self._at(lo, ago)

    def kd(self, n=9, ago=0):
        k, d = self._cached(("kd", n), lambda: kd(self._e.df, n))
        return self._at(k, ago), self._at(d, ago)

    def highest(self, n, ago=0, field_name="High"):
        s = self._cached(("hi", n, field_name), lambda: self._e.df[field_name].rolling(int(n)).max())
        return self._at(s, ago)

    def lowest(self, n, ago=0, field_name="Low"):
        s = self._cached(("lo", n, field_name), lambda: self._e.df[field_name].rolling(int(n)).min())
        return self._at(s, ago)

    def avg_volume(self, n=20, ago=0):
        s = self._cached(("vol", n), lambda: sma(self._e.df["Volume"], n))
        return self._at(s, ago)

    # ---- 紀錄 ----
    def debug(self, *msg):
        if len(self._e.logs) < 500:
            self._e.logs.append(f"{self.time:%Y-%m-%d}  " + " ".join(str(m) for m in msg))

    def plot(self, name, value):
        name = str(name)[:30]
        if name not in self._e.plots and len(self._e.plots) >= 5:
            return
        self._e.plots.setdefault(name, {})[self.time] = float(value)


# =========================
# 撮合引擎
# =========================

class _Engine:
    def __init__(self, df, capital, costs, alloc, stop_loss, take_profit):
        self.df = df
        self.index = df.index
        self.arrays = {c: df[c].to_numpy(dtype=float) for c in ["Open", "High", "Low", "Close", "Volume"]}
        self.capital = float(capital)
        self.costs = costs
        self.alloc = float(alloc)
        self.stop_loss = stop_loss or 0.0
        self.take_profit = take_profit or 0.0
        self.cash = float(capital)
        self.shares = 0
        self.avg_cost = 0.0
        self.equity = float(capital)
        self.target = 0.0
        self.i = 0
        self.ind_cache = {}
        self.logs = []
        self.plots = {}
        self.orders = []
        self.trades = []
        self._open_trade = None
        self.total_fees = 0.0
        self.total_tax = 0.0
        self.blocked_until_flat = False  # 停損/停利後，等訊號歸零才可再進場
        self.last_exec = 0.0             # 上一次已執行的目標部位

    # ---- 成交 ----
    def _buy(self, qty, raw_price, reason):
        if qty <= 0:
            return
        px = self.costs.buy_fill(raw_price)
        amount = px * qty
        fee = self.costs.commission(amount)
        self.cash -= amount + fee
        self.total_fees += fee
        new_shares = self.shares + qty
        self.avg_cost = (self.avg_cost * self.shares + amount + fee) / new_shares
        self.shares = new_shares
        t = self.index[self.i]
        self.orders.append(dict(日期=t, 動作="買進", 價格=px, 股數=qty, 金額=amount, 手續費=fee, 證交稅=0.0, 原因=reason))
        if self._open_trade is None:
            self._open_trade = dict(entry_i=self.i, entry_time=t, cost=0.0, proceeds=0.0,
                                    max_shares=0, entry_px_sum=0.0, entry_qty=0)
        tr = self._open_trade
        tr["cost"] += amount + fee
        tr["entry_px_sum"] += px * qty
        tr["entry_qty"] += qty
        tr["max_shares"] = max(tr["max_shares"], self.shares)

    def _sell(self, qty, raw_price, reason):
        qty = min(qty, self.shares)
        if qty <= 0:
            return
        px = self.costs.sell_fill(raw_price)
        amount = px * qty
        fee = self.costs.commission(amount)
        tax = self.costs.sell_tax(amount)
        self.cash += amount - fee - tax
        self.total_fees += fee
        self.total_tax += tax
        self.shares -= qty
        t = self.index[self.i]
        self.orders.append(dict(日期=t, 動作="賣出", 價格=px, 股數=qty, 金額=amount, 手續費=fee, 證交稅=tax, 原因=reason))
        tr = self._open_trade
        if tr is not None:
            tr["proceeds"] += amount - fee - tax
            tr.setdefault("exit_px_sum", 0.0)
            tr.setdefault("exit_qty", 0)
            tr["exit_px_sum"] += px * qty
            tr["exit_qty"] += qty
            if self.shares == 0:
                self._close_trade(reason)
        if self.shares == 0:
            self.avg_cost = 0.0

    def _close_trade(self, reason, open_at_end=False):
        tr = self._open_trade
        if tr is None:
            return
        pnl = tr["proceeds"] - tr["cost"]
        if open_at_end:
            # 期末未平倉：以收盤市值估算（未扣賣出成本）
            pnl += self.shares * self.arrays["Close"][self.i]
        self.trades.append({
            "進場日": tr["entry_time"],
            "出場日": self.index[self.i],
            "進場均價": tr["entry_px_sum"] / max(tr["entry_qty"], 1),
            "出場均價": (tr.get("exit_px_sum", 0.0) / tr["exit_qty"]) if tr.get("exit_qty") else self.arrays["Close"][self.i],
            "股數": tr["max_shares"],
            "淨損益": pnl,
            "報酬率%": pnl / tr["cost"] * 100 if tr["cost"] else 0.0,
            "持有天數": int(self.i - tr["entry_i"]),
            "出場原因": "期末未平倉" if open_at_end else reason,
        })
        self._open_trade = None

    def _rebalance(self, target, price, reason):
        lot = max(int(self.costs.lot_size), 1)
        equity_now = self.cash + self.shares * price
        want_value = equity_now * target * self.alloc
        if target <= 0:
            if self.shares > 0:
                self._sell(self.shares, price, reason)
            return
        fill = self.costs.buy_fill(price)
        if self.costs.market == "US":
            per_share = fill
            want_value -= self.costs.us_commission
        else:
            per_share = fill * (1 + self.costs.fee_rate * self.costs.fee_discount)
        want_shares = int(max(want_value, 0) / per_share // lot * lot)
        diff = want_shares - self.shares
        # 小於 1 張/1 股或變動不到 2% 不動，避免來回洗手續費
        if diff > 0:
            if self.shares > 0 and diff * fill < equity_now * 0.02:
                return
            # 確保現金足夠（含手續費）
            while diff > 0:
                amt = fill * diff
                if amt + self.costs.commission(amt) <= self.cash + 1e-9:
                    break
                diff -= lot
            self._buy(diff, price, reason)
        elif diff < 0:
            if self.shares + diff > 0 and -diff * price < equity_now * 0.02:
                return
            self._sell(-diff, price, reason)

    # ---- 主迴圈 ----
    def run(self, decide):
        """decide(i) 在第 i 根收盤後被呼叫，回傳新目標部位（或 None 表示不變）。"""
        o, h, l, c = (self.arrays[k] for k in ("Open", "High", "Low", "Close"))
        n = len(c)
        equity_curve = np.empty(n)
        position = np.empty(n)
        pending = None
        for i in range(n):
            self.i = i
            # 1) 開盤：執行昨天收盤決定的訂單
            # 只在目標部位改變時下單（不每天再平衡，避免多餘手續費）
            if pending is not None and pending != self.last_exec:
                if not (pending > 0 and self.blocked_until_flat):
                    self._rebalance(pending, o[i], "訊號")
                    self.last_exec = pending
            # 2) 盤中：停損停利（同一根都觸發時，保守假設先停損）
            if self.shares > 0 and (self.stop_loss > 0 or self.take_profit > 0):
                sl_px = self.avg_cost * (1 - self.stop_loss) if self.stop_loss > 0 else None
                tp_px = self.avg_cost * (1 + self.take_profit) if self.take_profit > 0 else None
                if sl_px is not None and l[i] <= sl_px:
                    self._sell(self.shares, min(o[i], sl_px), "停損")
                    self.blocked_until_flat, self.last_exec = True, 0.0
                elif tp_px is not None and h[i] >= tp_px:
                    self._sell(self.shares, max(o[i], tp_px), "停利")
                    self.blocked_until_flat, self.last_exec = True, 0.0
            # 3) 收盤：結算權益、問策略下一步
            self.equity = self.cash + self.shares * c[i]
            equity_curve[i] = self.equity
            position[i] = self.shares * c[i] / self.equity if self.equity > 0 else 0.0
            new_target = decide(i)
            if new_target is not None:
                self.target = float(new_target)
            if self.target <= 0:
                self.blocked_until_flat = False
            pending = self.target
        if self._open_trade is not None:
            self._close_trade("", open_at_end=True)
        return pd.Series(equity_curve, index=self.index), pd.Series(position, index=self.index)


def _result(engine, equity, position, df, extra=None):
    trades = pd.DataFrame(engine.trades)
    orders = pd.DataFrame(engine.orders)
    res = dict(
        equity=equity,
        position=position,
        trades=trades,
        orders=orders,
        total_fees=engine.total_fees,
        total_tax=engine.total_tax,
        logs=engine.logs,
        plots={k: pd.Series(v) for k, v in engine.plots.items()},
        final_shares=engine.shares,
        capital=engine.capital,
    )
    if extra:
        res.update(extra)
    return res


def run_targets(df, targets, capital=1_000_000, costs=None, alloc=1.0, stop_loss=0.0, take_profit=0.0):
    """用預先算好的目標部位序列回測（內建策略走這條）。"""
    df = _clean(df)
    costs = costs or CostModel()
    t = targets.reindex(df.index).fillna(0.0).to_numpy(dtype=float)
    eng = _Engine(df, capital, costs, alloc, stop_loss, take_profit)
    equity, pos = eng.run(lambda i: t[i])
    return _result(eng, equity, pos, df)


def run_builtin(df, name, params, **kw):
    df = _clean(df)
    return run_targets(df, builtin_targets(df, name, params), **kw)


def _clean(df):
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).copy()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[(df["Close"] > 0) & (df["Open"] > 0)]
    df["Volume"] = df["Volume"].fillna(0)
    return df


# =========================
# 自訂程式碼沙盒
# =========================

class StrategyCodeError(Exception):
    pass


_BANNED_NAMES = {
    "exec", "eval", "compile", "open", "input", "breakpoint", "help", "globals", "locals",
    "vars", "dir", "getattr", "setattr", "delattr", "hasattr", "memoryview", "type", "object",
    "super", "classmethod", "staticmethod", "property", "exit", "quit", "copyright", "credits",
    "license", "print",
}
_BANNED_ATTR_PREFIX = ("to_", "read_", "from_", "_")
_BANNED_ATTRS = {
    "eval", "query", "load", "loads", "save", "savez", "savetxt", "loadtxt", "fromfile",
    "tofile", "dump", "dumps", "pipe", "io", "lib", "ctypeslib", "testing",
    "os", "sys", "f2py", "memmap", "frombuffer", "genfromtxt", "DataSource", "open", "api",
    "options", "set_option", "attrs", "flags", "ctypes", "base", "data", "__dict__",
    "gi_frame", "f_globals", "f_back", "tb_frame", "cr_frame", "format", "format_map",
}

# 自訂策略只拿得到這些 numpy 函式（不給整個 numpy / pandas，避免讀寫檔案）
_NP_OK = (
    "abs", "all", "any", "arange", "argmax", "argmin", "array", "clip", "corrcoef", "cumprod",
    "cumsum", "diff", "exp", "floor", "ceil", "isnan", "isfinite", "linspace", "log", "log1p",
    "max", "maximum", "mean", "median", "min", "minimum", "nan", "nanmax", "nanmean", "nanmin",
    "nanstd", "percentile", "polyfit", "prod", "quantile", "round", "sign", "sort", "sqrt",
    "std", "sum", "var", "where", "zeros", "ones", "inf", "pi",
)
_SAFE_BUILTINS = {k: getattr(_builtins, k) for k in (
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "len", "list", "max",
    "min", "range", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip",
    "isinstance", "map", "filter", "ValueError", "ZeroDivisionError", "Exception",
)}


def validate_code(code: str):
    """拒絕 import、底線開頭名稱、檔案/系統相關屬性。回傳 AST。"""
    if len(code) > 20_000:
        raise StrategyCodeError("程式碼太長（上限 20,000 字元）")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise StrategyCodeError(f"語法錯誤：第 {e.lineno} 行 {e.msg}")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise StrategyCodeError(f"第 {node.lineno} 行：不能 import，已內建 math、np 與指標函式")
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await, ast.Yield, ast.YieldFrom)):
            raise StrategyCodeError(f"第 {node.lineno} 行：不支援這個語法")
        if isinstance(node, ast.Name) and node.id == "print":
            raise StrategyCodeError(f"第 {node.lineno} 行：請改用 self.debug(...) 印出訊息")
        if isinstance(node, ast.Name) and (node.id.startswith("_") or node.id in _BANNED_NAMES):
            raise StrategyCodeError(f"第 {node.lineno} 行：不能使用 {node.id}")
        if isinstance(node, ast.Attribute):
            a = node.attr
            if a.startswith(_BANNED_ATTR_PREFIX) or a in _BANNED_ATTRS:
                raise StrategyCodeError(f"第 {node.lineno} 行：不能使用 .{a}")
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name.startswith("_"):
            raise StrategyCodeError(f"第 {node.lineno} 行：名稱不能用底線開頭")
        if isinstance(node, ast.arg) and node.arg.startswith("_"):
            raise StrategyCodeError(f"第 {node.lineno} 行：參數名稱不能用底線開頭")
        if isinstance(node, ast.keyword) and node.arg and node.arg.startswith("_"):
            raise StrategyCodeError(f"第 {node.lineno} 行：參數名稱不能用底線開頭")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "__" in node.value:
            raise StrategyCodeError(f"第 {node.lineno} 行：字串不能含雙底線")
    return tree


def _load_strategy_class(code: str):
    tree = validate_code(code)
    ns = {
        "__builtins__": {**_SAFE_BUILTINS, "__build_class__": _builtins.__build_class__},
        "__name__": "user_strategy",
        "Strategy": Strategy,
        "math": math,
        "np": SimpleNamespace(**{k: getattr(np, k) for k in _NP_OK}),
        "nan": float("nan"),
    }
    try:
        exec(compile(tree, "<策略>", "exec"), ns)  # noqa: S102 - 已通過 AST 白名單檢查
    except Exception as e:  # noqa: BLE001
        raise StrategyCodeError(f"載入策略時發生錯誤：{type(e).__name__}: {e}")
    classes = [v for v in ns.values()
               if isinstance(v, type) and issubclass(v, Strategy) and v is not Strategy]
    if not classes:
        raise StrategyCodeError("找不到策略：請定義 class 我的策略(Strategy)")
    return classes[-1]


def run_custom(df, code, capital=1_000_000, costs=None, alloc=1.0, stop_loss=0.0, take_profit=0.0,
               max_seconds=20.0):
    """執行自訂策略。錯誤會轉成 StrategyCodeError 並標出日期。"""
    import time as _time
    df = _clean(df)
    costs = costs or CostModel()
    cls = _load_strategy_class(code)
    eng = _Engine(df, capital, costs, alloc, stop_loss, take_profit)
    algo = cls(eng)
    try:
        algo.initialize()
    except Exception as e:  # noqa: BLE001
        raise StrategyCodeError(f"initialize() 發生錯誤：{type(e).__name__}: {e}")
    o, h, l, c, v = (eng.arrays[k] for k in ("Open", "High", "Low", "Close", "Volume"))
    deadline = _time.monotonic() + max_seconds

    def decide(i):
        if i % 50 == 0 and _time.monotonic() > deadline:
            raise StrategyCodeError(f"執行超過 {max_seconds:.0f} 秒，請簡化策略（迴圈太多？）")
        bar = SimpleNamespace(time=eng.index[i], open=o[i], high=h[i], low=l[i], close=c[i], volume=v[i])
        try:
            algo.on_data(bar)
        except StrategyCodeError:
            raise
        except Exception as e:  # noqa: BLE001
            raise StrategyCodeError(f"{eng.index[i]:%Y-%m-%d} on_data() 發生錯誤：{type(e).__name__}: {e}")
        return None

    equity, pos = eng.run(decide)
    return _result(eng, equity, pos, df)


def _custom_worker(args, queue):
    try:
        queue.put(("ok", run_custom(*args[0], **args[1])))
    except StrategyCodeError as e:
        queue.put(("err", str(e)))
    except Exception as e:  # noqa: BLE001
        queue.put(("err", f"{type(e).__name__}: {e}"))


def run_custom_isolated(df, code, timeout=30.0, **kw):
    """在獨立行程執行自訂策略：卡住會被強制結束，不會拖垮整個網站。
    無法開子行程時（部分環境）退回同行程執行，仍有時間上限。"""
    import multiprocessing as mp
    import queue as _q
    import sys as _sys
    validate_code(code)  # 先在主行程擋掉明顯不合法的程式碼
    ctx = None
    if _sys.platform.startswith("linux"):
        # forkserver：從乾淨的伺服器行程分出子行程，不複製 Streamlit 的執行緒
        try:
            ctx = mp.get_context("forkserver")
        except ValueError:
            ctx = None
    if ctx is None:
        return run_custom(df, code, **kw)
    queue = ctx.Queue()
    proc = ctx.Process(target=_custom_worker, args=(((df, code), kw), queue), daemon=True)
    try:
        proc.start()
    except Exception:  # noqa: BLE001
        return run_custom(df, code, **kw)
    try:
        status, payload = queue.get(timeout=timeout)
    except _q.Empty:
        proc.kill()
        proc.join(1)
        raise StrategyCodeError(f"執行超過 {timeout:.0f} 秒已強制停止，請檢查是否有無窮迴圈")
    proc.join(2)
    if proc.is_alive():
        proc.kill()
    if status == "err":
        raise StrategyCodeError(payload)
    return payload


# =========================
# 績效指標
# =========================

def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def compute_metrics(res, benchmark: pd.Series | None = None, rf: float = 0.015) -> dict:
    eq = res["equity"]
    cap = res["capital"]
    trades = res["trades"]
    rets = eq.pct_change().dropna()
    days = max((eq.index[-1] - eq.index[0]).days, 1)
    years = days / 365.25
    total = eq.iloc[-1] / cap - 1
    cagr = (eq.iloc[-1] / cap) ** (1 / years) - 1 if eq.iloc[-1] > 0 else -1.0
    vol = rets.std(ddof=1) * math.sqrt(TRADING_DAYS) if len(rets) > 1 else float("nan")
    excess = rets - rf / TRADING_DAYS
    sharpe = excess.mean() / rets.std(ddof=1) * math.sqrt(TRADING_DAYS) if len(rets) > 1 and rets.std() > 0 else float("nan")
    downside = np.sqrt((np.minimum(excess, 0) ** 2).mean()) * math.sqrt(TRADING_DAYS) if len(rets) else float("nan")
    sortino = excess.mean() * TRADING_DAYS / downside if downside and downside > 0 else float("nan")
    dd = drawdown(eq)
    mdd = dd.min()
    # 最長回撤期間（從前高到創新高的日曆天）
    longest, start = 0, None
    for t, val in dd.items():
        if val < 0 and start is None:
            start = t
        elif val >= 0 and start is not None:
            longest = max(longest, (t - start).days)
            start = None
    if start is not None:
        longest = max(longest, (dd.index[-1] - start).days)
    calmar = cagr / abs(mdd) if mdd < 0 else float("nan")
    exposure = float((res["position"] > 0.01).mean())

    m = {
        "期末資產": eq.iloc[-1], "總報酬": total, "年化報酬": cagr, "年化波動": vol,
        "夏普值": sharpe, "索提諾": sortino, "最大回撤": mdd, "最長回撤天數": longest,
        "卡瑪比": calmar, "持倉時間比例": exposure,
        "手續費合計": res["total_fees"], "證交稅合計": res["total_tax"],
        "交易次數": 0, "勝率": float("nan"), "平均獲利%": float("nan"), "平均虧損%": float("nan"),
        "獲利因子": float("nan"), "期望值%": float("nan"), "平均持有天數": float("nan"),
        "最大連續虧損": 0, "Alpha": float("nan"), "Beta": float("nan"),
        "基準總報酬": float("nan"), "基準年化": float("nan"), "期間年數": years,
    }
    if len(trades):
        r = trades["報酬率%"]
        wins, losses = r[r > 0], r[r <= 0]
        gp = trades.loc[trades["淨損益"] > 0, "淨損益"].sum()
        gl = -trades.loc[trades["淨損益"] <= 0, "淨損益"].sum()
        streak = best = 0
        for x in r:
            streak = streak + 1 if x <= 0 else 0
            best = max(best, streak)
        m.update({
            "交易次數": len(trades), "勝率": len(wins) / len(trades),
            "平均獲利%": wins.mean() if len(wins) else float("nan"),
            "平均虧損%": losses.mean() if len(losses) else float("nan"),
            "獲利因子": gp / gl if gl > 0 else float("inf") if gp > 0 else float("nan"),
            "期望值%": r.mean(), "平均持有天數": trades["持有天數"].mean(), "最大連續虧損": best,
        })
    if benchmark is not None and len(benchmark) > 2:
        b = benchmark.reindex(eq.index).ffill().dropna()
        if len(b) > 2:
            br = b.pct_change().dropna()
            joined = pd.concat([rets, br], axis=1, join="inner").dropna()
            if len(joined) > 20 and joined.iloc[:, 1].var() > 0:
                beta = joined.iloc[:, 0].cov(joined.iloc[:, 1]) / joined.iloc[:, 1].var()
                alpha = (joined.iloc[:, 0].mean() - rf / TRADING_DAYS
                         - beta * (joined.iloc[:, 1].mean() - rf / TRADING_DAYS)) * TRADING_DAYS
                m["Alpha"], m["Beta"] = alpha, beta
            btot = b.iloc[-1] / b.iloc[0] - 1
            byears = max((b.index[-1] - b.index[0]).days, 1) / 365.25
            m["基準總報酬"] = btot
            m["基準年化"] = (1 + btot) ** (1 / byears) - 1 if btot > -1 else -1.0
    return m


def monthly_returns(equity: pd.Series) -> pd.DataFrame:
    idx = equity.index.tz_localize(None) if getattr(equity.index, "tz", None) is not None else equity.index
    eq = pd.Series(equity.values, index=idx)
    month_end = eq.groupby([idx.year, idx.month]).last()
    prev = month_end.shift(1)
    prev.iloc[0] = eq.iloc[0]
    mr = (month_end / prev - 1) * 100
    table = mr.unstack()
    table.index.name = "年"
    table.columns = [f"{m}月" for m in table.columns]
    year_end = eq.groupby(idx.year).last()
    year_prev = year_end.shift(1)
    year_prev.iloc[0] = eq.iloc[0]
    table["全年"] = (year_end / year_prev - 1) * 100
    return table


# =========================
# 參數最佳化（訓練期挑參數、測試期驗證）
# =========================

def frange(lo, hi, step):
    vals, x = [], lo
    while x <= hi + 1e-9 and len(vals) < 200:
        vals.append(round(x, 4))
        x += step
    return vals


def optimize(df, name, base_params, grid: dict, objective="夏普值", train_ratio=0.7,
             max_runs=400, **kw):
    """grid = {參數: [值...]}，最多兩個參數。回傳 (結果表, 切點日期)。
    指標在全期間計算後切段，所以測試期第一天就有完整指標（不浪費暖身期）。"""
    df = _clean(df)
    keys = list(grid)
    combos = [{}]
    for k in keys:
        combos = [dict(c, **{k: v}) for c in combos for v in grid[k]]
    spec = STRATEGIES[name]
    combos = [c for c in combos if spec["valid"]({**base_params, **c})][:max_runs]
    cut = int(len(df) * train_ratio)
    split_time = df.index[cut] if 0 < cut < len(df) else None
    rows = []
    for c in combos:
        p = {**base_params, **c}
        tgt = builtin_targets(df, name, p)
        train = run_targets(df.iloc[:cut], tgt.iloc[:cut], **kw)
        test = run_targets(df.iloc[cut:], tgt.iloc[cut:], **kw) if split_time is not None else None
        mt = compute_metrics(train)
        row = {**c, "訓練_夏普值": mt["夏普值"], "訓練_年化報酬": mt["年化報酬"],
               "訓練_最大回撤": mt["最大回撤"], "訓練_交易次數": mt["交易次數"],
               "訓練_報酬回撤比": mt["卡瑪比"]}
        if test is not None:
            ms = compute_metrics(test)
            row.update({"測試_夏普值": ms["夏普值"], "測試_年化報酬": ms["年化報酬"],
                        "測試_最大回撤": ms["最大回撤"], "測試_交易次數": ms["交易次數"]})
        rows.append(row)
    out = pd.DataFrame(rows)
    obj_col = {"夏普值": "訓練_夏普值", "年化報酬": "訓練_年化報酬", "報酬回撤比": "訓練_報酬回撤比"}[objective]
    if len(out):
        out = out.sort_values(obj_col, ascending=False, na_position="last").reset_index(drop=True)
    return out, split_time


# =========================
# 自訂策略範本
# =========================

TEMPLATES = {
    "均線交叉＋量能確認": '''class 我的策略(Strategy):
    def initialize(self):
        self.fast = 20      # 短均線
        self.slow = 60      # 長均線
        self.vol_x = 1.2    # 成交量要大於 20 日均量幾倍

    def on_data(self, bar):
        f = self.sma(self.fast)
        s = self.sma(self.slow)
        if math.isnan(s):
            return  # 資料還不夠算長均線
        volume_ok = bar.volume > self.avg_volume(20) * self.vol_x
        if not self.invested and f > s and volume_ok:
            self.set_holdings(1.0)
            self.debug("買進", round(bar.close, 2))
        elif self.invested and f < s:
            self.liquidate()
            self.debug("賣出", round(bar.close, 2))
        self.plot("短均線", f)
        self.plot("長均線", s)
''',
    "RSI 分批加碼": '''class 我的策略(Strategy):
    def initialize(self):
        self.period = 14

    def on_data(self, bar):
        r = self.rsi(self.period)
        if math.isnan(r):
            return
        if r < 25:
            self.set_holdings(1.0)    # 很超賣：滿倉
        elif r < 35 and not self.invested:
            self.set_holdings(0.5)    # 超賣：先買一半
        elif r > 70:
            self.liquidate()          # 超買：全部賣出
''',
    "突破新高＋移動停利": '''class 我的策略(Strategy):
    def initialize(self):
        self.n = 55            # 突破前 55 日高點
        self.trail = 0.10      # 從持有期間最高價回落 10% 出場
        self.peak = 0

    def on_data(self, bar):
        prev_high = self.highest(self.n, ago=1)
        if math.isnan(prev_high):
            return
        if not self.invested and bar.close > prev_high:
            self.set_holdings(1.0)
            self.peak = bar.close
        elif self.invested:
            self.peak = max(self.peak, bar.close)
            if bar.close < self.peak * (1 - self.trail):
                self.liquidate()
                self.debug("移動停利出場，最高", round(self.peak, 2))
''',
    "MACD＋季線濾網": '''class 我的策略(Strategy):
    def on_data(self, bar):
        dif, dea, hist = self.macd(12, 26, 9)
        ma60 = self.sma(60)
        if math.isnan(ma60):
            return
        trend_up = bar.close > ma60
        if not self.invested and dif > dea and trend_up:
            self.set_holdings(1.0)
        elif self.invested and (dif < dea or bar.close < ma60):
            self.liquidate()
''',
}

API_DOC = """**下單**（都在下一根 K 線開盤成交）
- `self.set_holdings(0.5)`：調整到資金的 50%（0~1）
- `self.liquidate()`：全部賣出

**狀態**：`self.invested`、`self.shares`、`self.cash`、`self.equity`、`self.avg_price`、`self.time`

**當根 K 線**：`bar.open`、`bar.high`、`bar.low`、`bar.close`、`bar.volume`、`bar.time`

**指標**（`ago=1` 代表前一根）
- `self.sma(20)`、`self.ema(12)`、`self.rsi(14)`、`self.avg_volume(20)`
- `dif, dea, hist = self.macd(12, 26, 9)`
- `up, mid, lo = self.bollinger(20, 2)`
- `k, d = self.kd(9)`
- `self.highest(20)`、`self.lowest(20)`
- `self.history(60)`：最近 60 根收盤價（numpy 陣列），也可 `self.history(60, "Volume")`

**紀錄**：`self.debug("訊息")` 印到日誌、`self.plot("名稱", 數值)` 畫在 K 線圖上（最多 5 條）

可用：`math`、`np`（常用數學函式，如 `np.mean`、`np.std`、`np.polyfit`）。為了安全，不能 import、不能讀寫檔案、不能用底線開頭的名稱。"""
