import ast, pathlib
src = pathlib.Path("app.py").read_text(encoding="utf-8")
def test_syntax():
    ast.parse(src)

def test_login_switch_removed_and_secrets_are_checked():
    assert "_login_ready = False and" not in src
    assert 'st.sidebar.info("登入尚未設定完成")' in src
    assert 'st.login("google")' in src
    start = src.index("def _nonempty_text")
    end = src.index("\ndef _db_request")
    ns = {}
    exec(src[start:end], ns)
    ready = ns["_secrets_ready"]
    good = {
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_SERVICE_KEY": "dummy",
        "auth": {
            "redirect_uri": "http://localhost:8501/oauth2callback",
            "cookie_secret": "dummy-secret",
            "google": {
                "client_id": "dummy.apps.googleusercontent.com",
                "client_secret": "dummy",
                "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
            },
        },
    }
    assert ready(good) is True
    assert ready({}) is False
    broken = {**good, "auth": {"redirect_uri": "", "cookie_secret": "x", "google": good["auth"]["google"]}}
    assert ready(broken) is False
    bad_type = {**good, "SUPABASE_SERVICE_KEY": 123}
    assert ready(bad_type) is False
    class Boom(dict):
        def get(self, *args, **kwargs):
            raise RuntimeError("nope")
    assert ready(Boom()) is False
def test_no_duplicate_quote():
    # 個股報價卡只出現一次（ETF 有自己的報價卡）
    assert src.count('aria-label="最後資料報價"') == 1
    # ETF 於 12/14 之後改版成「ETF專區」（分類列表＋熱力圖＋X光），不再有獨立 ETF 報價卡

def test_key_sections():
    for s in ["五檔報價","盤中走勢","累計漲跌","現金流量表","資產負債表","費波那契回撤","型態健檢"]:
        assert s in src, s
def test_no_secrets():
    for s in ["SUPABASE_SERVICE_KEY =", "client_secret = \""]:
        assert s not in src

def test_news_titles_only_and_cookie_notice():
    # 新聞只放標題與連結，不轉載內文；Cookie 提示說明只用必要 Cookie
    assert "不轉載內文" in src
    assert "news.google.com/rss" in src
    assert "教育用途，非投資建議" not in src
    assert "只使用維持網站運作的必要 Cookie" in src

def test_crypto_board_uses_okx():
    assert "okx.com/api/v5/market/ticker" in src
    assert 'key="crypto_sel"' in src
    assert 'key=f"crypto_k_{_coin}"' in src
    assert "本站不真下單" in src

def test_crypto_has_its_own_tab():
    nav = src.index("_NAV_GROUPS = {")
    order = src[nav:src.index("}", nav)]
    assert order.index("大盤總覽") < order.index("加密貨幣") < order.index("個股概況")
    # 大分頁最多 7 個
    ns = {}
    exec(order + "}", ns)
    assert len(ns["_NAV_GROUPS"]) <= 7
    pages = [p for ps in ns["_NAV_GROUPS"].values() for p in ps]
    assert len(pages) == len(set(pages)) == 14
    assert 'if page == "加密貨幣":' in src
    assert "market_mode" not in src

def test_quote_has_bid_ask():
    assert "五檔報價（點選展開）" in src
    assert '_five["bid"]' in src and '_five["ask"]' in src
    assert "買進" in src and "賣出" in src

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

def test_paper_multiplier_logic():
    assert (1000 if "2330"[:1].isdigit() else 1) == 1000
    assert (1000 if "AAPL"[:1].isdigit() else 1) == 1
    assert (1000 if "BTC"[:1].isdigit() else 1) == 1

def test_policy_and_disclaimer_on_every_page():
    start = src.index('# 說明與政策：每一頁都顯示')
    block = src[start:]
    # 政策寫成函式，頁尾在頂層呼叫（不在任何 page 條件內）；提早 st.stop() 的頁面也要先呼叫
    norm = src.replace("\r\n", "\n")
    assert "\ndef _policy_footer():" in norm
    assert norm.rstrip().endswith("_policy_footer()")
    assert norm.count("_policy_footer()\n    st.stop()") == 4  # 熱力圖、量化終端（首頁）、量化回測、查無資料
    assert 'with st.expander("說明與政策' in block
    for s in ["不構成投資建議", "隱私權政策", "Cookie 政策", "OKX", "Google News",
              "境外", "GitHub Issues", "保存到你刪除"]:
        assert s in block, s
    assert "待填寫" not in src

def test_pdpa_article8_notice_items():
    for s_ in ["蒐集者名稱", "蒐集目的", "個人資料類別", "利用期間、地區、對象及方式",
               "你的權利與行使方式", "不提供的影響", "下載我的資料", "刪除我的全部資料"]:
        assert s_ in src, s_

def test_security_input_check_and_escape():
    assert "_CODE_RE = re.compile" in src
    assert "max_chars=12" in src
    assert "查詢太頻繁" in src
    assert "_html.escape(str(display_name))" in src
    import re as _re
    rx = _re.compile(r"^[A-Z0-9.^-]{1,12}$")
    for ok in ["2330", "0050", "AAPL", "BTC-USD", "^TWII", "2330.TW"]:
        assert rx.match(ok), ok
    for bad in ["<SCRIPT>", "A B", "2330\"", "X" * 13, ""]:
        assert not rx.match(bad), bad

def test_secrets_not_tracked():
    import pathlib as _p
    assert ".streamlit/secrets.toml" in _p.Path(".gitignore").read_text(encoding="utf-8")

def _extract(name, extra_ns=None):
    tree = ast.parse(src)
    fn = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == name)
    ns = dict(extra_ns or {})
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "<test>", "exec"), ns)
    return ns[name]

def test_cumulative_rows_base_is_n_days_ago():
    import pandas as pd
    # 2025-12-31 收盤 100，2026 年第一天 110，最後一天 121
    idx = pd.bdate_range("2025-12-01", periods=30)
    closes = [100.0] * 23 + [110.0] * 6 + [121.0]
    hist = pd.DataFrame({"Open": closes, "High": closes, "Low": closes,
                         "Close": closes, "Volume": 1}, index=idx)
    # 讓今年第一天是 idx[23]
    assert idx[23].year == 2026 and idx[22].year == 2025
    rows = {r["區間"]: r for r in _extract("_cumulative_rows")(hist)}
    # 週 = 5 個交易日前（110）-> +10%，不是區間第一天
    assert rows["週"]["漲跌幅%"] == 10.0
    # 今年基準 = 去年最後收盤 100 -> +21%，不是今年第一天 110
    assert rows["今年"]["漲跌幅%"] == 21.0
    # 資料只有 30 筆，季(63)以上不列
    assert "季" not in rows and "1年" not in rows

def test_official_rows_parse_ex_dividend_change():
    import math as _math
    import pandas as pd
    parse = _extract("_parse_official_rows",
                     {"pd": pd, "math": _math, "_num": _extract("_num", {"math": _math})})
    rows = parse([
        ["115/09/15", "1,000", "0", "2,405.00", "2,405.00", "2,380.00", "2,385.00", "+5.00", "1", ""],
        ["115/09/16", "1,000", "0", "2,375.00", "2,395.00", "2,375.00", "2,380.00", "X0.00", "1", ""],
    ])
    assert rows[0]["Change"] == 5.0
    # 除息日 X0.00 = 對參考價 0，不是收盤差 -5
    assert rows[1]["Change"] == 0.0

def test_ma_alignment_definition_includes_ma5():
    # 基本財報亮點/風險與技術分析頁同一定義（現價+MA5+MA20+MA60）
    assert "current > ma5 > ma20 > ma60" in src
    assert "current < ma5 < ma20 < ma60" in src
    assert "latest_price > last[\"MA5\"] > last[\"MA20\"] > last[\"MA60\"]" in src

def test_five_condition_sensitivity_uses_full_conditions():
    sens = src[src.index("參數敏感度（爆量倍數）"):]
    sens = sens[:sens.index("專業數據報表")]
    assert "_hist.shift(1)>_hist.shift(2)" in sens
    assert "_c>_c.shift(1)" in sens
    assert "爆量1.5倍" not in src  # 說明文字跟著滑桿走，不寫死


def _cloud_ns(request_impl, session=None, query_fav=""):
    class _State(dict):
        def get(self, key, default=None):
            return super().get(key, default)
        def setdefault(self, key, default=None):
            return super().setdefault(key, default)
    class _Query(dict):
        def get(self, key, default=None):
            return super().get(key, default)
    class _St:
        session_state = _State(session or {})
        query_params = _Query({"fav": query_fav} if query_fav else {})
    ns = {"st": _St(), "_db_request": request_impl}
    start = src.index("def _db_load")
    end = src.index("\ndef _current_user_email")
    exec(src[start:end], ns)
    return ns


def test_privacy_contact_uses_github_issues_not_placeholder():
    assert "聯絡方式待填寫" not in src
    assert "https://github.com/jasper065326-ai/stock-risk-app/issues" in src
    assert "GitHub Issues" in src
    privacy = src[src.index("**隱私權政策**"):src.index("**服務條款與退款政策**")]
    assert "jasper065326@" not in privacy
    assert "@gmail.com" not in privacy


def test_failed_cloud_read_is_not_treated_as_empty_account():
    calls = []
    def boom(method, path, payload=None):
        calls.append((method, path, payload))
        return None
    ns = _cloud_ns(boom, session={"watchlist": [], "price_alarms": {}})
    ok, row = ns["_db_load"]("user@example.com")
    assert ok is False and row is None
    ready = ns["_load_cloud_user_data"]("user@example.com")
    assert ready is False
    assert ns["st"].session_state.get("cloud_loaded_for") is None
    assert ns["_db_save"]("user@example.com") is False
    assert [c[0] for c in calls] == ["GET", "GET"]
    assert "資料暫時無法讀取，為避免覆蓋已儲存的內容，暫停儲存" in src
    save_block = src[src.index("# 雲端同步"):]
    assert "_cloud_ready" in save_block
    assert "if _db_save(_user_email):" in save_block


def test_successful_empty_cloud_read_allows_first_save():
    calls = []
    def fake(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET":
            return []
        return [{"email": payload["email"]}]
    ns = _cloud_ns(fake, session={"watchlist": ["2330"], "price_alarms": {}})
    ready = ns["_load_cloud_user_data"]("user@example.com")
    assert ready is True
    assert ns["st"].session_state["cloud_loaded_for"] == "user@example.com"
    assert ns["_db_save"]("user@example.com") is True
    assert calls[0][0] == "GET"
    assert calls[-1][0] == "POST"
    assert calls[-1][2]["favorites"] == ["2330"]


def test_successful_cloud_read_merges_saved_favorites_before_save():
    calls = []
    saved = {
        "email": "user@example.com",
        "favorites": ["2317"],
        "notes": {"2317": "keep"},
        "alarms": {"2317": {"direction": "漲到", "price": 100}},
    }
    def fake(method, path, payload=None):
        calls.append((method, path, payload))
        if method == "GET":
            return [saved]
        return [payload]
    ns = _cloud_ns(fake, session={"watchlist": ["2330"], "price_alarms": {}})
    assert ns["_load_cloud_user_data"]("user@example.com") is True
    assert ns["st"].session_state["watchlist"] == ["2330", "2317"]
    assert ns["st"].session_state["note_2317"] == "keep"
    assert ns["st"].session_state["price_alarms"]["2317"]["price"] == 100
    assert ns["_db_save"]("user@example.com") is True
    assert calls[-1][2]["favorites"] == ["2330", "2317"]
    assert calls[-1][2]["notes"] == {"2317": "keep"}
