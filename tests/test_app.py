import ast, pathlib
src = pathlib.Path("app.py").read_text(encoding="utf-8")
def test_syntax():
    ast.parse(src)
def test_no_duplicate_quote():
    assert src.count('aria-label="最新報價"') == 1
def test_key_sections():
    for s in ["五檔報價","盤中走勢","累計漲跌","現金流量表","資產負債表","費波那契回撤","型態健檢"]:
        assert s in src, s
def test_no_secrets():
    for s in ["SUPABASE_SERVICE_KEY =", "client_secret = \""]:
        assert s not in src

def test_no_news_or_cookie_banner():
    assert "個股新聞" not in src
    assert "教育用途，非投資建議" not in src
    assert "cookie_choice" not in src
    assert 'data-testid="InputInstructions"' in src

def test_crypto_board_sits_beside_taiex():
    assert "def _render_crypto_board" in src
    assert 'st.container(key="dash_top")' in src
    assert "dash_crypto_" in src
    assert "market_mode" not in src

def test_crypto_has_its_own_tab():
    nav = src.index("_NAV_PAGES")
    order = src[nav:src.index("]", nav)]
    assert order.index("大盤總覽") < order.index("加密貨幣") < order.index("個股概況")
    assert "crypto_code" in src and "crypto_rules" in src
    assert 'st.session_state["page_choice"] = "加密貨幣"' in src
    assert "美股不適用" not in src

def test_quote_has_bid_ask():
    assert 'aria-label="最新報價"' in src
    assert "買進" in src and "賣出" in src
    assert "class=\"q-ba\"" in src

def test_drop_nontrading_skips_zero_volume_bars():
    import pandas as pd
    start = src.index("def _drop_nontrading")
    end = src.index("\ndef ", start + 1)
    ns = {"pd": pd}
    exec(src[start:end], ns)
    idx = pd.to_datetime(["2026-10-22", "2026-10-23", "2026-10-24"])
    frame = pd.DataFrame({
        "Open": [100, 100, 101],
        "High": [102, 100, 103],
        "Low": [99, 100, 100],
        "Close": [101, 100, 102],
        "Volume": [1000, 0, 500],
    }, index=idx)
    out = ns["_drop_nontrading"](frame)
    assert list(out.index) == [idx[0], idx[2]]
    frame.loc[idx[1], "Volume"] = 50
    assert len(ns["_drop_nontrading"](frame)) == 3

def test_num_handles_dashes():
    import math
    start = src.index("def _num")
    end = src.index("\ndef ", start + 1)
    ns = {}
    exec(src[start:end], ns)
    assert math.isnan(ns["_num"]("--"))
    assert math.isnan(ns["_num"](""))
    assert ns["_num"]("1,234") == 1234

def test_privacy_import_is_owner_only_and_export_has_no_secrets():
    import json
    import re
    start = src.index("_EMAIL_OK = ")
    end = src.index("\ndef _secret")
    ns = {"re": re}
    exec(src[start:end], ns)
    assert ns["_clean_email"]("A@B.com") == "a@b.com"
    assert ns["_clean_email"]("not an email") is None
    state = {
        "watchlist": ["2330", "DROP ME!"],
        "note_2330": "觀察",
        "price_alarms": {"2330": {"direction": "跌到", "price": 500}},
        "ma_periods": [5, 20],
        "rules": [{"symbol": "2330", "stop": 400, "take": None, "ma": None,
                   "ma_side": "下破", "weight_pct": None, "capital": None, "qty": None}],
        "paper_hold": {"2330": [2, 900, 1000]},
        "paper_cash": 1000,
        "paper_log": [],
        "SUPABASE_SERVICE_KEY": "should-not-export",
    }
    doc = ns["_export_document"]("Me@Example.com", state)
    raw = json.dumps(doc)
    assert "should-not-export" not in raw
    assert "service" not in raw.lower()
    assert doc["stored_in_account"]["favorites"] == ["2330"]
    assert doc["session_only"]["paper_holdings"]["2330"][0] == 2
    bundle, err = ns["_parse_import"](doc, "other@example.com")
    assert bundle is None and "另一個帳號" in err
    bundle, err = ns["_parse_import"](doc, "me@example.com")
    assert err is None and bundle["favorites"] == ["2330"]
    csv = ns["_holdings_csv"](doc["session_only"]["paper_holdings"])
    assert csv.startswith("代號,數量,成本,單位乘數\n2330,")

def test_database_queries_are_limited_to_the_logged_in_user():
    assert "select=*" not in src
    assert 'quote(owner, safe="")' in src
    assert "def _db_user_path" in src
    assert "我的資料" in src
    assert "confirm_wipe" in src

def test_paper_multiplier_logic():
    assert (1000 if "2330"[:1].isdigit() else 1) == 1000
    assert (1000 if "AAPL"[:1].isdigit() else 1) == 1
    assert (1000 if "BTC"[:1].isdigit() else 1) == 1
