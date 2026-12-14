"""對 app.py 純函式做「行為」測試：直接呼叫函式、驗證輸出數值。
app.py 是 Streamlit 腳本，import 會觸發 UI，所以用 ast 只取出指定的頂層函式來執行。"""
import ast
import json
import math
import pathlib
import time

import pandas as pd
import pytest

APP = pathlib.Path(__file__).resolve().parent.parent / "app.py"
_TREE = ast.parse(APP.read_text(encoding="utf-8"))


def load(*names):
    """依函式名稱取出 app.py 頂層函式；缺函式會明確失敗，而不是悄悄略過。"""
    wanted = {n.name: n for n in _TREE.body if isinstance(n, ast.FunctionDef)}
    missing = [n for n in names if n not in wanted]
    assert not missing, f"app.py 找不到函式: {missing}"
    mod = ast.Module(body=[wanted[n] for n in names], type_ignores=[])
    ns = {"pd": pd, "math": math, "json": json, "time": time}
    exec(compile(mod, str(APP), "exec"), ns)
    return ns


def ohlcv(closes, volume=1000, spread=1.0):
    idx = pd.date_range("2026-01-01", periods=len(closes), freq="D")
    return pd.DataFrame({
        "Open": closes, "High": [c + spread for c in closes],
        "Low": [c - spread for c in closes], "Close": closes,
        "Volume": [volume] * len(closes),
    }, index=idx)


# ---------- _num ----------
@pytest.mark.parametrize("raw,expected", [
    ("1,234", 1234.0), (" 12.5 ", 12.5), (7, 7.0), ("-3.2", -3.2),
])
def test_num_parses_numbers(raw, expected):
    assert load("_num")["_num"](raw) == expected


@pytest.mark.parametrize("raw", [None, "", "-", "--", "---", "abc", "N/A"])
def test_num_returns_nan_for_missing(raw):
    assert math.isnan(load("_num")["_num"](raw))


# ---------- _drop_nontrading ----------
def test_drop_nontrading_handles_none_and_empty():
    f = load("_drop_nontrading")["_drop_nontrading"]
    assert f(None) is None
    assert len(f(pd.DataFrame())) == 0


def test_drop_nontrading_removes_zero_volume_and_nan_price():
    f = load("_drop_nontrading")["_drop_nontrading"]
    df = ohlcv([10, 11, 12, 13])
    df.loc[df.index[1], "Volume"] = 0
    df.loc[df.index[2], "Close"] = float("nan")
    out = f(df)
    assert list(out.index) == [df.index[0], df.index[3]]


def test_drop_nontrading_keeps_limit_up_flat_bar_with_volume():
    f = load("_drop_nontrading")["_drop_nontrading"]
    df = ohlcv([100], volume=5000, spread=0)
    assert len(f(df)) == 1


def test_drop_nontrading_dedups_index_keeping_last_and_does_not_mutate():
    f = load("_drop_nontrading")["_drop_nontrading"]
    df = ohlcv([10, 11])
    df.index = [df.index[0], df.index[0]]
    before = df.copy()
    out = f(df)
    assert len(out) == 1 and out["Close"].iloc[0] == 11
    pd.testing.assert_frame_equal(df, before)


# ---------- 官方月資料解析 ----------
def test_parse_official_rows_converts_roc_date_and_skips_bad_rows():
    ns = load("_num", "_parse_official_rows")
    data = [
        ["115/12/01", "1,000", "0", "100", "105", "99", "104"],
        ["115/12/02", "0", "0", "--", "--", "--", "--"],   # 無成交
        ["bad-date", "1", "0", "1", "1", "1", "1"],         # 日期壞掉
        ["115/12/03", "1"],                                   # 欄位不足
        None,
    ]
    rows = ns["_parse_official_rows"](data)
    assert len(rows) == 1
    r = rows[0]
    assert r["日期"] == pd.Timestamp(2026, 12, 1)
    assert (r["Open"], r["High"], r["Low"], r["Close"], r["Volume"]) == (100, 105, 99, 104, 1000)


def test_parse_official_rows_applies_volume_scale_and_handles_none():
    ns = load("_num", "_parse_official_rows")
    rows = ns["_parse_official_rows"]([["115/01/05", "2", "0", "10", "11", "9", "10"]], volume_scale=1000)
    assert rows[0]["Volume"] == 2000
    assert ns["_parse_official_rows"](None) == []


def test_rows_to_history_sorted_deduped_and_taipei_tz():
    ns = load("_rows_to_history")
    mk = lambda d, c: {"日期": pd.Timestamp(d), "Open": c, "High": c, "Low": c, "Close": c, "Volume": 1}
    out = ns["_rows_to_history"]([mk("2026-01-03", 3), mk("2026-01-01", 1), mk("2026-01-01", 99)])
    assert list(out["Close"]) == [1, 3]
    assert str(out.index.tz) == "Asia/Taipei"
    assert ns["_rows_to_history"]([]).empty


def test_month_list_counts_down_and_wraps_year():
    out = load("_month_list")["_month_list"](14)
    assert len(out) == 14 and len(set(out)) == 14
    for (y1, m1), (y2, m2) in zip(out, out[1:]):
        assert (y1 * 12 + m1) - (y2 * 12 + m2) == 1
    assert all(1 <= m <= 12 for _, m in out)


# ---------- 指標 ----------
def test_kd_flat_market_stays_at_50():
    k, d = load("_kd_series")["_kd_series"](ohlcv([10] * 30, spread=0))
    assert k.iloc[-1] == pytest.approx(50) and d.iloc[-1] == pytest.approx(50)


def test_kd_rises_in_uptrend_and_stays_in_0_100():
    k, d = load("_kd_series")["_kd_series"](ohlcv(list(range(10, 60))))
    assert k.iloc[-1] > 80 and k.iloc[-1] <= 100
    assert k.between(0, 100).all() and d.between(0, 100).all()
    assert k.iloc[-1] > d.iloc[-1]  # 上升時 K 領先 D


def test_kd_falls_in_downtrend():
    k, _ = load("_kd_series")["_kd_series"](ohlcv(list(range(60, 10, -1))))
    assert k.iloc[-1] < 20


def test_rsi_all_up_is_100_all_down_is_near_0_flat_is_50():
    f = load("_rsi_series")["_rsi_series"]
    assert f(pd.Series(range(1, 40), dtype=float)).iloc[-1] == 100.0
    assert f(pd.Series(range(40, 1, -1), dtype=float)).iloc[-1] < 1
    assert f(pd.Series([5.0] * 30)).iloc[-1] == 50.0


def test_rsi_alternating_prices_is_near_50():
    s = pd.Series([10.0, 11.0] * 30)
    assert 40 < load("_rsi_series")["_rsi_series"](s).iloc[-1] < 60


# ---------- 支撐 / 壓力 ----------
def test_support_resistance_flat_price_returns_empty():
    f = load("_support_resistance_levels")["_support_resistance_levels"]
    assert f(ohlcv([10] * 30, spread=0), 10) == ([], [])


def test_support_below_and_resistance_above_current_price():
    f = load("_support_resistance_levels")["_support_resistance_levels"]
    closes = [100 + (i % 20) for i in range(60)]
    df = ohlcv(closes)
    support, resistance = f(df, 110)
    assert support and resistance
    assert all(s < 110 for s in support)
    assert all(r > 110 for r in resistance)
    assert len(support) <= 2 and len(resistance) <= 2
    assert support == sorted(support, reverse=True)
    assert resistance == sorted(resistance, reverse=True)


# ---------- 登入金鑰檢查 ----------
GOOD = {
    "SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SERVICE_KEY": "k",
    "auth": {"redirect_uri": "http://localhost:8501/oauth2callback", "cookie_secret": "s",
             "google": {"client_id": "id", "client_secret": "sec", "server_metadata_url": "https://x"}},
}


def _ready():
    return load("_nonempty_text", "_secrets_ready")["_secrets_ready"]


def test_secrets_ready_accepts_complete_config():
    assert _ready()(GOOD) is True


@pytest.mark.parametrize("bad", [
    {}, {**GOOD, "SUPABASE_SERVICE_KEY": 123}, {**GOOD, "SUPABASE_URL": "  "},
    {**GOOD, "auth": {**GOOD["auth"], "redirect_uri": ""}},
    {**GOOD, "auth": {**GOOD["auth"], "google": {"client_id": "id"}}},
    {**GOOD, "auth": "oops"},
])
def test_secrets_ready_rejects_incomplete_config(bad):
    assert _ready()(bad) is False


def test_secrets_ready_survives_exceptions():
    class Boom(dict):
        def get(self, *a, **k):
            raise RuntimeError("nope")
    assert _ready()(Boom()) is False


# ---------- 安全：只保留必要的原始碼檢查 ----------
def test_no_hardcoded_secrets_in_source():
    src = APP.read_text(encoding="utf-8")
    for s in ["SUPABASE_SERVICE_KEY =", 'client_secret = "']:
        assert s not in src


def test_secrets_file_is_gitignored():
    gi = (APP.parent / ".gitignore").read_text(encoding="utf-8")
    assert ".streamlit/secrets.toml" in gi
