import math
import pathlib
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import market_data as md  # noqa: E402

# 以下樣本取自 2026-12-18 證交所／櫃買中心 openapi 實際回傳格式
ESB = [{"Average": "51.26", "CompanyName": "乾杯", "LatestPrice": "51", "PreviousAveragePrice": "49.05",
        "SecuritiesCompanyCode": "1269", "TransactionVolume": "28043"},
       {"Average": "", "CompanyName": "沒成交", "LatestPrice": "", "PreviousAveragePrice": "20",
        "SecuritiesCompanyCode": "9999", "TransactionVolume": "0"}]
OTC = [{"Change": "+0.12", "Close": "9.34", "CompanyName": "主動統一前沿科技", "SecuritiesCompanyCode": "00411A",
        "TradingShares": "5291384", "TransactionAmount": "49543510"},
       {"Change": "-3.50", "Close": "96.50", "CompanyName": "環球晶", "SecuritiesCompanyCode": "6488",
        "TradingShares": "1,000,000", "TransactionAmount": "96,500,000"},
       {"Change": "0.00", "Close": "---", "CompanyName": "無交易", "SecuritiesCompanyCode": "6000",
        "TradingShares": "0", "TransactionAmount": "0"},
       {"Change": "+1", "Close": "10", "CompanyName": "某權證", "SecuritiesCompanyCode": "70123P",
        "TradingShares": "1", "TransactionAmount": "1"}]
TWSE = [{"Code": "2330", "Name": "台積電", "ClosingPrice": "2125.00", "Change": "35.0000",
         "TradeVolume": "54350348", "TradeValue": "115000000000"},
        {"Code": "2603", "Name": "長榮", "ClosingPrice": "190.00", "Change": "-10.0000",
         "TradeVolume": "1000", "TradeValue": "190000"}]


def test_num_handles_official_formats():
    assert md.num("1,234") == 1234 and md.num("+0.12") == 0.12 and md.num("-3.5") == -3.5
    assert all(math.isnan(md.num(x)) for x in ["--", "---", "", None])


def test_parse_esb_uses_previous_average():
    rows = md.parse_esb(ESB)
    assert len(rows) == 1  # 沒成交的那筆略過
    r = rows[0]
    assert r["市場"] == "興櫃" and r["漲跌"] == 51 - 49.05
    assert abs(r["漲跌幅"] - (51 / 49.05 - 1) * 100) < 1e-9
    assert r["成交值"] == 51.26 * 28043


def test_parse_otc_filters_and_signs():
    rows = {r["代號"]: r for r in md.parse_otc(OTC)}
    assert set(rows) == {"00411A", "6488"}  # 無交易、權證排除
    assert rows["00411A"]["類型"] == "ETF" and rows["6488"]["類型"] == "股票"
    assert rows["6488"]["漲跌"] == -3.5 and rows["6488"]["成交值"] == 96_500_000


def test_parse_listed():
    rows = {r["代號"]: r for r in md.parse_listed(TWSE)}
    assert abs(rows["2330"]["漲跌幅"] - 35 / 2090 * 100) < 1e-9
    assert rows["2603"]["漲跌"] == -10


def test_summary_and_industry_heat():
    df = pd.DataFrame(md.parse_listed(TWSE) + md.parse_otc(OTC) + md.parse_esb(ESB))
    df["產業"] = ["半導體", "航運", "ETF", "半導體", "食品"]
    sm = md.summary(df).set_index("市場")
    assert sm.loc["上市", "上漲"] == 1 and sm.loc["上市", "下跌"] == 1
    assert sm.loc["興櫃", "漲停"] == 0  # 興櫃沒有漲跌停
    ih = md.industry_heat(df, min_count=1)
    assert "ETF" not in ih.index and ih.loc["半導體", "家數"] == 2


def test_treemap_builds():
    df = pd.DataFrame(md.parse_listed(TWSE) + md.parse_otc(OTC))
    df["產業"] = ["半導體", "航運", "ETF", "半導體"]
    fig = md.treemap(df)
    assert len(fig.data[0].labels) == len(df) + df["產業"].nunique() + 1  # 含「全部」根節點
    assert md.chg_color(0) == "#9e9e9e" and md.chg_color(10) == md.chg_color(6)


def test_us_universe_is_clean():
    codes = [c for c, *_ in md.US_UNIVERSE]
    assert len(codes) == len(set(codes)) >= 90
    assert all(sec for *_, sec in md.US_UNIVERSE)


def test_us_summary():
    us = pd.DataFrame({"漲跌": [1.0, -2.0, 0.0], "成交值": [1e9, 2e9, 3e9]})
    s = md.us_summary(us)
    assert (s["上漲"], s["下跌"], s["平盤"], s["家數"]) == (1, 1, 1, 3) and s["成交值億"] == 60
    assert md.us_summary(pd.DataFrame()) is None


def test_treemap_by_market_has_three_levels():
    df = pd.DataFrame(md.parse_listed(TWSE) + md.parse_otc(OTC) + md.parse_esb(ESB))
    df["產業"] = ["半導體", "航運", "ETF", "半導體", "食品"]
    fig = md.treemap(df, by_market=True)
    ids = list(fig.data[0].ids)
    assert "上市" in ids and "上櫃" in ids and "興櫃" in ids
    assert "上櫃/半導體/6488" in ids and "興櫃/食品/1269" in ids
    vals = dict(zip(ids, fig.data[0].values))
    assert vals["上櫃"] == 0
    # 面積比例：上市 50%、上櫃 30%、興櫃 20%
    area = {m: sum(v for i, v in vals.items() if i.startswith(m + "/") and i.count("/") == 2) for m in ("上市", "上櫃", "興櫃")}
    tot = sum(area.values())
    assert abs(area["上市"] / tot - 0.5) < 1e-6 and abs(area["興櫃"] / tot - 0.2) < 1e-6


def test_swr_returns_stale_then_refreshes_in_background():
    import time
    calls = []

    @md.swr(0.05)
    def f(x):
        if calls:
            time.sleep(0.15)  # 模擬慢的網路請求
        calls.append(x)
        return len(calls)

    assert f(1) == 1                 # 第一次：同步計算
    time.sleep(0.08)
    assert f(1) == 1                 # 過期：先回舊值，背景更新
    for _ in range(100):
        if len(calls) == 2:
            break
        time.sleep(0.02)
    time.sleep(0.02)
    assert f(1) == 2                 # 背景更新完成後拿到新值


def test_swr_keeps_old_when_new_is_worse():
    import time
    seq = iter([(pd.DataFrame({"a": [1]}), {"上市": 1, "上櫃": 1, "興櫃": 1}),
                (pd.DataFrame({"a": [1]}), {"上市": 1, "上櫃": None, "興櫃": 1})])

    @md.swr(0.01, keep_if=md._market_worse)
    def g():
        return next(seq)

    first = g()
    time.sleep(0.03)
    g()
    time.sleep(0.1)
    assert g()[1]["上櫃"] == 1        # 新的少了上櫃 → 保留舊資料
    assert first[1]["上櫃"] == 1


def test_swr_first_load_is_single_flight():
    # 背景暖機和第一個使用者同時要同一份資料時，只抓一次
    import threading
    import time
    calls = []

    @md.swr(60)
    def slow(x):
        calls.append(x)
        time.sleep(0.2)
        return len(calls)

    out = []
    threads = [threading.Thread(target=lambda: out.append(slow(1))) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == [1]
    assert out == [1] * 5
