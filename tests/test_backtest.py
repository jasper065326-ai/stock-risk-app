import math
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import backtest_engine as bt  # noqa: E402


def make_df(closes, start="2024-01-02"):
    closes = np.asarray(closes, dtype=float)
    idx = pd.bdate_range(start, periods=len(closes), tz="Asia/Taipei")
    opens = np.r_[closes[0], closes[:-1]]
    return pd.DataFrame({
        "Open": opens, "High": np.maximum(opens, closes) * 1.01,
        "Low": np.minimum(opens, closes) * 0.99, "Close": closes,
        "Volume": np.full(len(closes), 1_000_000.0),
    }, index=idx)


def random_walk(n=800, seed=1):
    rng = np.random.default_rng(seed)
    return make_df(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n))))


ZERO = bt.CostModel(market="US", us_commission=0.0, slippage=0.0, tax_rate=0.0, min_fee=0.0)


def test_signal_fills_next_open_no_lookahead():
    df = make_df([10, 11, 12, 13, 14, 15])
    tgt = pd.Series([0, 1, 1, 1, 0, 0], index=df.index, dtype=float)
    res = bt.run_targets(df, tgt, capital=1000, costs=ZERO)
    orders = res["orders"]
    # 第 2 根收盤決定買 → 第 3 根開盤（=11）成交；第 5 根收盤決定賣 → 第 6 根開盤（=14）成交
    assert orders.iloc[0]["日期"] == df.index[2] and orders.iloc[0]["價格"] == 11
    assert orders.iloc[1]["日期"] == df.index[5] and orders.iloc[1]["價格"] == 14
    shares = 1000 // 11
    assert res["equity"].iloc[-1] == pytest.approx(1000 - shares * 11 + shares * 14)


def test_buy_hold_zero_cost_matches_price_path():
    df = random_walk(300)
    res = bt.run_builtin(df, "買進持有", {}, capital=1_000_000, costs=ZERO)
    shares = int(1_000_000 // df["Open"].iloc[1])
    cash = 1_000_000 - shares * df["Open"].iloc[1]
    assert res["equity"].iloc[-1] == pytest.approx(cash + shares * df["Close"].iloc[-1])
    assert len(res["trades"]) == 1 and res["trades"].iloc[0]["出場原因"] == "期末未平倉"


def test_taiwan_costs_min_fee_and_tax():
    c = bt.CostModel(market="TW", fee_discount=0.6, slippage=0.0)
    assert c.commission(10_000) == 20          # 10000*0.1425%*0.6=8.55 → 最低 20
    assert c.commission(1_000_000) == 855      # 無條件捨去
    assert c.sell_tax(1_000_000) == 3000
    assert bt.default_costs("TW", is_etf=True).tax_rate == 0.001


def test_round_trip_cost_is_charged():
    df = make_df([100] * 10)
    tgt = pd.Series([1, 1, 1, 0, 0, 0, 0, 0, 0, 0], index=df.index, dtype=float)
    costs = bt.CostModel(market="TW", slippage=0.0, lot_size=1000)
    res = bt.run_targets(df, tgt, capital=1_000_000, costs=costs)
    # 整張：可買 9 張（含手續費放不下 10 張）
    assert res["orders"].iloc[0]["股數"] == 9000
    fee = math.floor(900_000 * 0.001425)
    tax = math.floor(900_000 * 0.003)
    assert res["equity"].iloc[-1] == pytest.approx(1_000_000 - 2 * fee - tax)
    assert res["total_fees"] == 2 * fee and res["total_tax"] == tax


def test_stop_loss_uses_gap_open_and_blocks_reentry():
    closes = [100, 100, 100, 100, 80, 80, 80, 80]
    df = make_df(closes)
    df.loc[df.index[4], "Open"] = 85   # 跳空開低，低於 95 停損價
    tgt = pd.Series(1.0, index=df.index)
    res = bt.run_targets(df, tgt, capital=10_000, costs=ZERO, stop_loss=0.05)
    sell = res["orders"][res["orders"]["動作"] == "賣出"].iloc[0]
    assert sell["原因"] == "停損" and sell["價格"] == 85
    # 訊號一直是 1，停損後不會隔天又買回來
    assert (res["orders"]["動作"] == "買進").sum() == 1


def test_take_profit():
    df = make_df([100, 100, 100, 104, 112, 112])
    res = bt.run_targets(df, pd.Series(1.0, index=df.index), capital=10_000, costs=ZERO, take_profit=0.10)
    sell = res["orders"][res["orders"]["動作"] == "賣出"].iloc[0]
    assert sell["原因"] == "停利" and sell["價格"] == pytest.approx(110)


def test_custom_code_matches_builtin_sma_cross():
    df = random_walk(700, seed=7)
    code = '''class 我的策略(Strategy):
    def on_data(self, bar):
        f, s = self.sma(10), self.sma(30)
        if math.isnan(s):
            return
        if f > s:
            self.set_holdings(1.0)
        else:
            self.liquidate()
'''
    costs = bt.CostModel(market="TW")
    a = bt.run_custom(df, code, capital=500_000, costs=costs)
    b = bt.run_builtin(df, "均線交叉", {"fast": 10, "slow": 30}, capital=500_000, costs=costs)
    assert a["equity"].iloc[-1] == pytest.approx(b["equity"].iloc[-1])
    assert len(a["trades"]) == len(b["trades"]) > 3


@pytest.mark.parametrize("name", list(bt.TEMPLATES))
def test_templates_run(name):
    res = bt.run_custom(random_walk(500, seed=3), bt.TEMPLATES[name], capital=1_000_000)
    m = bt.compute_metrics(res)
    assert math.isfinite(m["期末資產"])


@pytest.mark.parametrize("name", list(bt.STRATEGIES))
def test_builtins_run(name):
    spec = bt.STRATEGIES[name]
    params = {k: d for k, _, d, *_ in spec["params"]}
    res = bt.run_builtin(random_walk(600, seed=5), name, params, capital=1_000_000)
    assert len(res["equity"]) == 600


@pytest.mark.parametrize("bad", [
    "import os",
    "class A(Strategy):\n    def on_data(self, bar):\n        open('x')",
    "x = ().__class__",
    "x = np.load",
    "x = pd",
    "x = self._e",
    "x = '{0.__class__}'",
    "x = 'a'.format(1)",
    "x = eval('1')",
    "x = getattr(1, 'real')",
    "x = np.lib",
])
def test_sandbox_rejects(bad):
    with pytest.raises(bt.StrategyCodeError):
        bt._load_strategy_class(bad)


def test_runtime_error_reports_date():
    code = "class A(Strategy):\n    def on_data(self, bar):\n        x = 1 / 0\n"
    with pytest.raises(bt.StrategyCodeError, match="ZeroDivisionError"):
        bt.run_custom(random_walk(50), code)


def test_infinite_loop_is_killed():
    code = "class A(Strategy):\n    def on_data(self, bar):\n        while True:\n            pass\n"
    with pytest.raises(bt.StrategyCodeError, match="強制停止"):
        bt.run_custom_isolated(random_walk(50), code, timeout=3)


def test_isolated_matches_inprocess():
    df = random_walk(300)
    code = bt.TEMPLATES["MACD＋季線濾網"]
    a = bt.run_custom_isolated(df, code, timeout=30, capital=1_000_000)
    b = bt.run_custom(df, code, capital=1_000_000)
    assert a["equity"].iloc[-1] == pytest.approx(b["equity"].iloc[-1])


def test_metrics_known_drawdown_and_return():
    idx = pd.bdate_range("2024-01-01", periods=5)
    eq = pd.Series([100, 120, 90, 108, 130], index=idx, dtype=float)
    res = dict(equity=eq, capital=100, trades=pd.DataFrame(), position=pd.Series(1.0, index=idx),
               total_fees=0, total_tax=0)
    m = bt.compute_metrics(res)
    assert m["總報酬"] == pytest.approx(0.30)
    assert m["最大回撤"] == pytest.approx(90 / 120 - 1)


def test_beta_of_strategy_vs_itself_is_one():
    df = random_walk(400)
    res = bt.run_builtin(df, "買進持有", {}, capital=1_000_000, costs=ZERO)
    m = bt.compute_metrics(res, benchmark=df["Close"])
    assert m["Beta"] == pytest.approx(1.0, abs=0.02)


def test_monthly_returns_compound_to_total():
    df = random_walk(500)
    res = bt.run_builtin(df, "買進持有", {}, capital=1_000_000, costs=ZERO)
    table = bt.monthly_returns(res["equity"])
    total = np.prod(1 + table["全年"].values / 100) - 1
    assert total == pytest.approx(res["equity"].iloc[-1] / 1_000_000 - 1)


def test_optimize_respects_constraint_and_split():
    df = random_walk(600)
    out, split = bt.optimize(df, "均線交叉", {"fast": 10, "slow": 30},
                             {"fast": [5, 10, 20], "slow": [10, 30]}, capital=1_000_000)
    assert len(out) == 4   # 短均線必須小於長均線：(5,10)(5,30)(10,30)(20,30)
    assert (out["fast"] < out["slow"]).all()
    assert split == df.index[int(600 * 0.7)]
    assert "測試_夏普值" in out


def test_rsi_bounds():
    r = bt.rsi(random_walk(300)["Close"], 14).dropna()
    assert ((r >= 0) & (r <= 100)).all()
