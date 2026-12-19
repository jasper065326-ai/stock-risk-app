import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import quant_terminal as qt  # noqa: E402


def fake_prices(extra_us=False):
    out = {}
    idx = pd.bdate_range(end="2026-12-18", periods=400)
    mkt = np.random.default_rng(0).normal(0.0004, 0.011, len(idx))
    for i, (c, *_) in enumerate(qt.UNIVERSE + [(qt.BENCH, "", "")]):
        rng = np.random.default_rng(i + 1)
        cl = 100 * np.exp(np.cumsum(mkt * rng.uniform(.6, 1.4) + rng.normal(0, 0.012, len(idx))))
        out[c] = pd.DataFrame({"Open": cl, "High": cl * 1.01, "Low": cl * .99, "Close": cl,
                               "Volume": rng.integers(1e6, 9e6, len(idx)).astype(float)}, index=idx)
    if extra_us:
        us_idx = pd.bdate_range(end="2026-12-17", periods=380)  # 不同交易日曆
        cl = 50 * np.exp(np.cumsum(np.random.default_rng(99).normal(0.001, 0.02, len(us_idx))))
        out["NVDA"] = pd.DataFrame({"Open": cl, "High": cl, "Low": cl, "Close": cl, "Volume": 1e7}, index=us_idx)
    return out


def test_scores_are_percentiles_and_weights_sum_to_one():
    assert abs(sum(qt.WEIGHTS.values()) - 1) < 1e-9
    panel = qt.factor_panel(fake_prices())
    last = panel["總分"].iloc[-1]
    assert last.between(0, 100).all()
    assert qt.BENCH not in panel["總分"].columns  # 0050 只當基準


def test_status_rules():
    assert qt.status_of(80, True) == "進場候選"
    assert qt.status_of(80, False) == "觀察"   # 分數高但沒站上月線
    assert qt.status_of(60, True) == "觀察"
    assert qt.status_of(40, True) == "略過"
    assert qt.status_of(float("nan"), True) == "資料不足"


def test_monte_carlo_bands_are_ordered():
    mc = qt.monte_carlo(np.r_[np.full(30, 5.0), np.full(70, -2.0)])
    q = mc["q"]
    assert (np.diff(q, axis=0) >= -1e-12).all()
    assert q.shape[1] == 51 and np.allclose(q[:, 0], 1)
    assert qt.monte_carlo([1, 2]) is None  # 交易太少不模擬


def test_build_html_with_searched_us_stock():
    prices = fake_prices(extra_us=True)
    html, info = qt.build_html(prices, "均線交叉", {"fast": 20, "slow": 60}, "NVDA",
                               paper={"start_date": "2026-12-18"}, extra_names={"NVDA": "輝達"})
    snap = info["snap"]
    assert len(snap) == len(qt.UNIVERSE) + 1 and snap.set_index("代號").loc["NVDA", "搜尋"]
    for s in ["J QUANT TERMINAL", "掃描環", "分數階梯", "出場模擬", "市場寬度", "交易紀錄帶", "輝達", "搜尋 1"]:
        assert s in html, s
    # 組合績效只算固定 20 檔：加不加搜尋股，結果一樣
    _, info2 = qt.build_html(fake_prices(), "均線交叉", {"fast": 20, "slow": 60}, "2330")
    assert info["metrics"]["總報酬"] == info2["metrics"]["總報酬"]


def test_market_open():
    tz = "Asia/Taipei"
    assert qt.market_open(pd.Timestamp("2026-12-18 10:00", tz=tz))
    assert not qt.market_open(pd.Timestamp("2026-12-19 10:00", tz=tz))  # 週六
    assert not qt.market_open(pd.Timestamp("2026-12-18 14:00", tz=tz))


def _table():
    return pd.DataFrame([
        ("2603", "長榮", "上市"), ("2618", "長榮航", "上市"), ("2607", "榮運", "上市"),
        ("2330", "台積電", "上市"), ("TSM", "台積電ADR", "美股"), ("00878", "國泰永續高股息", "上市"),
        ("2882", "國泰金", "上市"), ("NVDA", "輝達", "美股"), ("6488", "環球晶", "上櫃"),
    ], columns=["代號", "名稱", "市場"])


def test_find_by_chinese_name_exact_first():
    hits = qt.find_stocks("長榮", _table())
    assert list(hits["代號"])[:2] == ["2603", "2618"]  # 完全相同的「長榮」排第一


def test_find_partial_and_code():
    assert list(qt.find_stocks("台積", _table())["代號"]) == ["2330", "TSM"]
    assert list(qt.find_stocks("國泰", _table())["代號"]) == ["2882", "00878"]
    assert list(qt.find_stocks("6488", _table())["名稱"]) == ["環球晶"]
    assert list(qt.find_stocks("nvda", _table())["名稱"]) == ["輝達"]
    assert qt.find_stocks("不存在", _table()).empty


def test_find_treats_regex_chars_literally():
    assert qt.find_stocks("(", _table()).empty


def test_build_html_switching_reuses_heavy_parts(monkeypatch):
    # 切分數階梯市場/焦點只換顯示，不重算因子與組合回測（速度修復，數字不變）
    prices = {c: df.assign(Open=df["Open"] * 1.37, High=df["High"] * 1.37,
                           Low=df["Low"] * 1.37, Close=df["Close"] * 1.37)
              for c, df in fake_prices().items()}
    counts = {"factor": 0, "portfolio": 0}
    real_factor, real_portfolio = qt.factor_panel, qt.portfolio_backtest

    def counting_factor(*a, **k):
        counts["factor"] += 1
        return real_factor(*a, **k)

    def counting_portfolio(*a, **k):
        counts["portfolio"] += 1
        return real_portfolio(*a, **k)

    monkeypatch.setattr(qt, "factor_panel", counting_factor)
    monkeypatch.setattr(qt, "portfolio_backtest", counting_portfolio)
    html1, _ = qt.build_html(prices, "均線交叉", {"fast": 20, "slow": 60}, "2330")
    html2, _ = qt.build_html(prices, "均線交叉", {"fast": 20, "slow": 60}, "2317",
                             ladder_market="上櫃")
    assert counts == {"factor": 1, "portfolio": 1}
    assert "分數階梯" in html1 and "分數階梯" in html2
