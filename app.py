import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import math
import time
from plotly.subplots import make_subplots
import json
import requests
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_BRAND_LOGO = Path(__file__).resolve().parent / "assets" / "j-logo.png"

def _brand_logo_url() -> str:
    from streamlit.runtime import get_instance

    # Serve the attached file unchanged. The manager returns a root-absolute
    # path (/media/...). Streamlit image elements rejoin that path with the
    # app base, but a stylesheet does not. On Community Cloud the app lives
    # at /~/+/, so /media/... misses the file. A relative URL follows the
    # document (/ locally, /~/+/ when deployed).
    url = get_instance().media_file_mgr.add(
        str(_BRAND_LOGO),
        "image/png",
        "j-brand-logo",
        file_name="j-logo.png",
    )
    return url.lstrip("/")

st.set_page_config(
    page_title="J台股看盤",
    page_icon="📈",
    layout="wide"
)

_view_names = {"auto":"自動", "mobile":"手機版", "desktop":"電腦版"}
def _save_view():
    if st.session_state.view_mode == "auto":
        st.query_params.pop("view", None)
    else:
        st.query_params["view"] = st.session_state.view_mode

if "view_mode" not in st.session_state:
    _requested = st.query_params.get("view", "auto")
    st.session_state.view_mode = _requested if _requested in _view_names else "auto"
_phone_rule = {"auto":"(max-width: 760px)", "mobile":"all", "desktop":"not all"}[st.session_state.view_mode]
_wide_rule = {"auto":"(min-width: 761px)", "mobile":"not all", "desktop":"all"}[st.session_state.view_mode]

# Style-only HTML is not laid out, so the title spacing stays the same.
# The logo is sized in em so it tracks the heading on phone and desktop.
st.html(
    f"""
    <style>
    .block-container {{ padding: 0.1rem 0.6rem 2rem; max-width: 1200px; }}
    header[data-testid="stHeader"], [data-testid="stToolbar"],
    [data-testid="stDecoration"] {{ display: none !important; }}
    [data-testid="stVerticalBlock"] {{ gap: 0.8rem; }}
    [data-testid="stHeading"] h1 {{ font-size: 2.1rem; padding: 0.15rem 0 0.3rem; line-height: 1.25; }}
    [data-testid="stHeading"] h2 {{ font-size: 1.55rem; padding: 0.7rem 0 0.35rem; line-height: 1.3; }}
    [data-testid="stHeading"] h3 {{ font-size: 1.25rem; padding: 0.5rem 0 0.3rem; line-height: 1.3; }}
    [data-testid="stButton"] button {{ padding: 0.35rem 0.1rem; font-size: 0.95rem; white-space: nowrap; }}
    .st-key-nav_scroll [data-testid="stHorizontalBlock"] {{
      overflow-x: auto; flex-wrap: nowrap !important; scrollbar-width: none;
      -webkit-overflow-scrolling: touch; padding-bottom: 0.15rem; }}
    .st-key-nav_scroll [data-testid="stHorizontalBlock"]::-webkit-scrollbar {{ display: none; }}
    .st-key-nav_scroll [data-testid="stColumn"] {{ flex: 0 0 auto !important; width: auto !important; }}
    .st-key-nav_scroll [data-testid="stButton"] button {{
      padding: 0.45rem 1.1rem; border-radius: 999px; font-size: 1rem; }}
    [data-testid="stPills"] > div, [data-testid="stPills"] [role="group"] {{
      flex-wrap: nowrap !important; overflow-x: auto !important;
      scrollbar-width: none; display: flex !important; }}
    [data-testid="stPills"] button {{ white-space: nowrap !important;
      flex: 0 0 auto !important; padding: 0.05rem 0.45rem !important;
      font-size: 0.75rem !important; min-height: 1.4rem !important; }}
    .block-container {{ padding-top: 3.5rem !important; }}
    [data-testid="stPills"] label {{ display: none !important; }}
    [data-testid="stButtonGroup"] {{ flex-wrap: nowrap !important;
      overflow-x: auto !important; scrollbar-width: none;
      display: flex !important; }}
    [data-testid="stButtonGroup"] button {{ white-space: nowrap !important;
      flex: 0 0 auto !important; }}
    .quote-head {{ display:flex; align-items:baseline; gap:0.8rem; flex-wrap:wrap;
      border:1px solid rgba(128,128,128,.35); border-bottom:none;
      border-radius:0.6rem 0.6rem 0 0; padding:0.6rem 0.8rem 0.2rem; }}
    .quote-head .stock-name {{ font-size:1.5rem; font-weight:800; }}
    .quote-head .big-price {{ font-size:2.2rem; font-weight:800; line-height:1.1; }}
    .quote-head .chg {{ font-size:1.05rem; font-weight:700; }}
    .field-grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:0.35rem 0.6rem;
      border:1px solid rgba(128,128,128,.35); border-radius:0 0 0.6rem 0.6rem;
      padding:0.45rem 0.8rem 0.6rem; }}
    .field-grid .lab {{ font-size:0.78rem; opacity:.75; }}
    .field-grid .val {{ font-size:1rem; font-weight:600; }}
    .sr-card {{ border:1px solid rgba(128,128,128,.35); border-radius:0.6rem;
      padding:0.55rem 0.8rem; }}
    .sr-card .row {{ display:flex; justify-content:space-between; padding:0.18rem 0;
      border-bottom:1px dashed rgba(128,128,128,.25); }}
    .sr-card .row:last-child {{ border-bottom:none; }}
    .sr-card .cur {{ font-weight:800; font-size:1.1rem; }}
    .st-key-view_mode button {{ min-height: 2.6rem; }}
    .st-key-mast [data-testid="stHorizontalBlock"] {{
      flex-flow: row nowrap !important; align-items: center; gap: .4rem !important; }}
    .st-key-mast [data-testid="stColumn"] {{ min-width:0!important; flex:1 1 auto!important; }}
    .st-key-mast [data-testid="stColumn"]:last-child {{ flex:0 0 6rem!important; }}
    @media {_wide_rule} {{
      .block-container {{ max-width:1440px!important; }}
      .st-key-nav_scroll [data-testid="stHorizontalBlock"] {{
        flex-wrap:wrap!important; gap: .4rem!important; }}
      .st-key-nav_scroll [data-testid="stButton"] button {{ padding:.35rem .72rem; }}
      [data-testid="stHorizontalBlock"] {{ flex-direction:row!important; }}
      [data-testid="stColumn"] {{ min-width:0!important; }}
      @media (max-width: 760px) {{
        .field-grid {{ grid-template-columns:repeat(4,minmax(0,1fr)); padding:.45rem; }}
        .field-grid .val {{ font-size:.82rem; overflow-wrap:anywhere; }}
        .st-key-nav_scroll [data-testid="stButton"] button {{ padding:.26rem .48rem; }}
      }}
    }}
    @media {_phone_rule} {{
      .block-container {{ max-width: 520px!important; margin-inline:auto;
        padding-inline:.65rem!important; padding-top:1.25rem!important; }}
      [data-testid="stVerticalBlock"] {{ gap:.65rem; }}
      [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap!important; gap:.45rem!important; }}
      [data-testid="stColumn"] {{ min-width:0!important; flex:1 1 9rem!important; }}
      [data-testid="stForm"] [data-testid="stColumn"]:has([data-testid="stTextInput"]) {{
        flex: 3 1 12rem!important; }}
      [data-testid="stForm"] [data-testid="stColumn"]:has([data-testid="stFormSubmitButton"]) {{
        flex:1 1 4rem!important; }}
      .st-key-nav_scroll [data-testid="stButton"] button {{ padding:.45rem .9rem; }}
      [data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button {{
        min-height:2.75rem; white-space:normal; }}
      [data-testid="stRadio"] div[role="radiogroup"] {{ flex-wrap:wrap; gap:.3rem .6rem; }}
      .field-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }}
      .quote-head .big-price {{ font-size:1.9rem; }}
      .quote-head .stock-name {{ font-size:1.3rem; }}
      [data-testid="stHeading"] h1 {{ font-size:1.7rem; }}
      [data-testid="stHeading"] h2 {{ font-size:1.35rem; }}
    }}
    </style>
    """
)
with st.container(key="mast"):
    _tc, _rc = st.columns([4, 1])
    _tc.title("J台股看盤")
    if _rc.button("重新整理", width="stretch"):
        st.cache_data.clear()
        st.rerun()
st.segmented_control("顯示模式",list(_view_names),key="view_mode",required=True,
                     format_func=_view_names.get,on_change=_save_view,
                     label_visibility="collapsed",width="stretch")
_NAV_PAGES = ["大盤總覽", "熱力圖", "加密貨幣", "個股概況", "ETF專區", "技術分析", "遊戲區", "法人動態", "資券變化", "基本財報", "AI 操盤室", "資金管理", "模擬交易"]
_OLD_PAGE_MAP = {"走勢圖": "個股概況", "河流圖": "基本財報", "選股器": "AI 操盤室"}
if st.session_state.get("page_choice") in _OLD_PAGE_MAP:
    st.session_state["page_choice"] = _OLD_PAGE_MAP[st.session_state["page_choice"]]
if st.session_state.get("page_choice") not in _NAV_PAGES:
    st.session_state["page_choice"] = "個股概況"
with st.container(key="nav_scroll"):
    _nav_cols = st.columns(len(_NAV_PAGES))
    for _col, _label in zip(_nav_cols, _NAV_PAGES):
        if _col.button(
            _label,
            type="primary" if st.session_state["page_choice"] == _label else "secondary",
        ):
            st.session_state["page_choice"] = _label
            st.rerun()


# =========================
# 登入（Google）＋雲端存檔（Supabase）
# 未設定金鑰前自動停用，網站照常運作；金鑰只放 Streamlit Secrets，不進程式碼。
# 同步資料：email、最愛、筆記。設定步驟見 docs/login-setup.md
# =========================

def _secret(name):
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def _nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def _secrets_ready(secrets):
    """金鑰要齊、而且是有內容的文字，才開放登入。缺漏或型別不對就當成尚未設定。"""
    try:
        auth = secrets.get("auth")
        google = auth.get("google") if auth is not None and hasattr(auth, "get") else None
        if not isinstance(google, dict) and not hasattr(google, "get"):
            return False
        values = [
            auth.get("redirect_uri"),
            auth.get("cookie_secret"),
            google.get("client_id"),
            google.get("client_secret"),
            google.get("server_metadata_url"),
            secrets.get("SUPABASE_URL"),
            secrets.get("SUPABASE_SERVICE_KEY"),
        ]
        return all(_nonempty_text(item) for item in values)
    except Exception:
        return False


def _db_request(method, path, payload=None):
    _url = _secret("SUPABASE_URL")
    _key = _secret("SUPABASE_SERVICE_KEY")
    if not _url or not _key:
        return None
    _req = Request(
        f"{_url.rstrip('/')}/rest/v1/{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"apikey": _key, "Authorization": f"Bearer {_key}",
                 "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates,return=representation"},
        method=method)
    try:
        with urlopen(_req, timeout=10) as _r:
            _body = _r.read().decode()
            return json.loads(_body) if _body else []
    except Exception:
        return None


def _db_load(email):
    from urllib.parse import quote as _q
    _rows = _db_request("GET", f"user_data?email=eq.{_q(email)}&select=favorites,notes")
    return _rows[0] if _rows else None


def _db_save(email):
    _notes = {k[5:]: v for k, v in st.session_state.items()
              if k.startswith("note_") and v}
    _db_request("POST", "user_data", {
        "email": email,
        "favorites": st.session_state.get("watchlist", []),
        "notes": _notes,
    })


def _current_user_email():
    try:
        if st.user.is_logged_in:
            return st.user.email
    except Exception:
        pass
    return None


try:
    _login_ready = _secrets_ready(st.secrets)
except Exception:
    _login_ready = False
if not _login_ready:
    st.sidebar.info("登入尚未設定完成")
_user_email = _current_user_email()
# 登入後載入雲端資料（每個帳號只載入一次，與本機最愛合併）
if _user_email and st.session_state.get("cloud_loaded_for") != _user_email:
    _cloud = _db_load(_user_email)
    if _cloud:
        _url_fav = [c for c in st.query_params.get("fav", "").split(",")
                    if c.isalnum() and 4 <= len(c) <= 6]
        _merged = list(dict.fromkeys(
            (st.session_state.get("watchlist") or []) + _url_fav
            + (_cloud.get("favorites") or [])))
        st.session_state["watchlist"] = _merged[:30]
        for _code, _text in (_cloud.get("notes") or {}).items():
            st.session_state.setdefault(f"note_{_code}", _text)
    st.session_state["cloud_loaded_for"] = _user_email

# =========================
# 1. 股票資料查詢
# =========================

@st.cache_data(ttl=300)
def get_stock(code, period, interval):
    code = code.strip().upper()

    if "." in code:
        symbols = [code]
    else:
        symbols = [code + ".TW", code + ".TWO"]

    for symbol in symbols:
        try:
            stock = yf.Ticker(symbol)

            df = stock.history(
                period=period,
                interval=interval,
                auto_adjust=False
            )

            if not df.empty:
                # stock.info 是額外一次慢請求，且畫面顯示名稱不使用它，直接略過
                return symbol, symbol, df

        except Exception:
            continue

    return None, None, pd.DataFrame()
def _num(value):
    """櫃買/證交所無成交日價格為 '--'，另有 ''、'-'、千分位逗號；一律轉 NaN 不崩潰。"""
    if value is None:
        return float("nan")
    text = str(value).strip().replace(",", "")
    if text in ("", "-", "--", "---"):
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


def _parse_official_rows(data, volume_scale=1):
    """把證交所/櫃買中心月資料轉成 OHLCV 列；無成交（價格為 --）整列略過。"""
    rows = []
    for item in data or []:
        if not item or len(item) < 7:
            continue
        try:
            y, m, d = str(item[0]).split("/")
            date = pd.Timestamp(int(y) + 1911, int(m), int(d))
        except (ValueError, TypeError):
            continue
        open_, high, low, close = (_num(item[i]) for i in (3, 4, 5, 6))
        if any(math.isnan(v) for v in (open_, high, low, close)):
            continue  # 無成交日，不畫假 K 棒
        volume = _num(item[1])
        rows.append({
            "日期": date, "Open": open_, "High": high, "Low": low,
            "Close": close,
            "Volume": 0.0 if math.isnan(volume) else volume * volume_scale,
        })
    return rows


def _month_list(months):
    today = pd.Timestamp.today().normalize()
    year, month, out = today.year, today.month, []
    for _ in range(months):
        out.append((year, month))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return out


def _fetch_official_month(market, code, year, month):
    """回傳 (原始列數, 解析後列)。原始列數用來判斷股票屬於哪個市場，
    即使整月都無成交（價格 --）也算該市場有這檔股票。"""
    if market == "TWSE":
        url = ("https://www.twse.com.tw/exchangeReport/STOCK_DAY"
               f"?response=json&date={year}{month:02d}01&stockNo={code}")
    else:
        url = ("https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock"
               f"?code={code}&date={year}/{month:02d}/01&response=json")
    obj = None
    for attempt in range(2):  # 櫃買中心偶爾斷線，重試一次
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=10) as r:
                obj = json.loads(r.read().decode("utf-8"))
            break
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
    if obj is None:
        return 0, []
    if market == "TWSE":
        data = obj.get("data") or [] if obj.get("stat") == "OK" else []
        return len(data), _parse_official_rows(data)
    tables = obj.get("tables") or []
    data = (tables[0].get("data") or []) if tables else []
    return len(data), _parse_official_rows(data, volume_scale=1000)


def _rows_to_history(rows):
    if not rows:
        return pd.DataFrame()
    history = pd.DataFrame(rows).drop_duplicates("日期").sort_values("日期")
    history = history.set_index("日期")
    history.index = history.index.tz_localize("Asia/Taipei")
    return history


@st.cache_data(ttl=3600, show_spinner=False)
def get_daily_history(code, months=14):  # 14個月≈285交易日，足夠MA240+顯示60根
    """日K：先平行探測上市/上櫃（最近 2 個月），確定市場後只平行抓該市場。
    舊版上櫃股先白打證交所 24 次，再循序抓櫃買 24 個月（每個月數秒）。"""
    # 速度優先：Yahoo 一次請求拿 18 個月日K（官方要逐月抓 14 次且常逾時）；
    # Yahoo 抓不到才退回證交所/櫃買中心官方逐月資料。法人/資券仍用官方。
    if code.startswith("^") or code.isalpha() or code.upper() in ("BTC", "ETH", "SOL", "XRP", "DOGE", "PEPE"):  # 美股/加密貨幣
        try:
            _df = yf.Ticker(code + "-USD" if code.upper() in ("BTC", "ETH", "SOL", "XRP", "DOGE", "PEPE") else code).history(period="18mo", interval="1d",
                                            auto_adjust=False)
            _df = _df.dropna(subset=["Close"])
            if len(_df) >= 20:
                return code, _df
        except Exception:
            pass
        if code.upper() in ("BTC", "ETH", "SOL", "XRP", "DOGE", "PEPE"):
            try:
                _r = requests.get("https://www.okx.com/api/v5/market/history-candles",
                                  params={"instId": f"{code.upper()}-USDT", "bar": "1D", "limit": "300"}, timeout=10)
                _rows = _r.json().get("data", [])
                if len(_rows) >= 20:
                    _df = pd.DataFrame(_rows, columns=["ts","Open","High","Low","Close","Volume","volCcy","volCcyQuote","confirm"])
                    _df["Date"] = pd.to_datetime(pd.to_numeric(_df["ts"]), unit="ms", utc=True).dt.tz_convert("Asia/Taipei")
                    for _c in ["Open","High","Low","Close","Volume"]:
                        _df[_c] = pd.to_numeric(_df[_c], errors="coerce")
                    return code, _df.dropna(subset=["Close"]).set_index("Date").sort_index()
            except Exception:
                pass
        return None, pd.DataFrame()
    for _suffix in (".TW", ".TWO"):
        try:
            _df = yf.Ticker(code + _suffix).history(
                period="18mo", interval="1d", auto_adjust=False)
            _df = _df.dropna(subset=["Close"])
            if len(_df) >= 60:
                return code + _suffix, _df
        except Exception:
            continue
    month_list = _month_list(months)
    probe_months = month_list[:2]
    with ThreadPoolExecutor(max_workers=8) as pool:
        probes = list(pool.map(
            lambda a: _fetch_official_month(a[0], code, a[1], a[2]),
            [(mkt, y, mo) for mkt in ("TWSE", "TPEX") for (y, mo) in probe_months],
        ))
    twse_probe, tpex_probe = probes[:2], probes[2:]
    if any(n for n, _ in twse_probe):
        market, seed = "TWSE", twse_probe
    elif any(n for n, _ in tpex_probe):
        market, seed = "TPEX", tpex_probe
    else:
        return None, pd.DataFrame()
    rows = [row for _, parsed in seed for row in parsed]
    rest = month_list[2:]
    if rest:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(
                lambda ym: _fetch_official_month(market, code, ym[0], ym[1]),
                rest,
            ))
        rows += [row for _, parsed in results for row in parsed]
    suffix = ".TW" if market == "TWSE" else ".TWO"
    return code + suffix, _rows_to_history(rows)


# =========================
# 法人 / 資券官方資料（證交所、櫃買中心公開端點，免費）
# =========================

def _fetch_json(url):
    for attempt in range(2):
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=12) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
    return None


def _insti_one_day(market, code, day):
    """單日三大法人買賣超（張）。查無資料回傳 None，不造假。"""
    if market == "TWSE":
        url = ("https://www.twse.com.tw/rwd/zh/fund/T86"
               f"?date={day:%Y%m%d}&selectType=ALLBUT0999&response=json")
        obj = _fetch_json(url)
        if not obj or obj.get("stat") != "OK":
            return None
        for item in obj.get("data") or []:
            if item and str(item[0]).strip() == code:
                n = [_num(v) / 1000 for v in item[2:19]]  # 股 -> 張
                return {
                    "日期": day,
                    "外資買進": n[0] + n[3], "外資賣出": n[1] + n[4],
                    "外資買賣超": n[2] + n[5],
                    "投信買進": n[6], "投信賣出": n[7], "投信買賣超": n[8],
                    "自營商買進": n[10] + n[13], "自營商賣出": n[11] + n[14],
                    "自營商買賣超": n[9],
                    "合計買賣超": n[16],
                }
        return None
    url = ("https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade"
           f"?date={day:%Y/%m/%d}&type=Daily&sect=AL&response=json")
    obj = _fetch_json(url)
    tables = (obj or {}).get("tables") or []
    if not tables:
        return None
    for item in tables[0].get("data") or []:
        if item and str(item[0]).strip() == code and len(item) >= 24:
            n = [_num(v) / 1000 for v in item[2:24]]
            # 欄位分組：外資(不含自營)/外資自營/外資合計/投信/
            # 自營自行/自營避險/自營合計/三大法人合計
            return {
                "日期": day,
                "外資買進": n[6], "外資賣出": n[7], "外資買賣超": n[8],
                "投信買進": n[9], "投信賣出": n[10], "投信買賣超": n[11],
                "自營商買進": n[18], "自營商賣出": n[19],
                "自營商買賣超": n[20],
                "合計買賣超": n[21],
            }
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def get_insti_history(market, code, days):
    """days: tuple of 'YYYY-MM-DD'。回傳 DataFrame（可能為空）。"""
    parsed = [pd.Timestamp(d) for d in days]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(lambda d: _insti_one_day(market, code, d), parsed))
    rows = [r for r in rows if r]
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows).sort_values("日期").reset_index(drop=True)
    for _c in out.columns:
        if _c != "日期":
            out[_c] = out[_c].round(0)
    return out


def _margin_one_day(market, code, day):
    """單日融資融券（張）。查無資料回傳 None。"""
    if market == "TWSE":
        url = ("https://www.twse.com.tw/exchangeReport/MI_MARGN"
               f"?response=json&date={day:%Y%m%d}&selectType=ALL")
        obj = _fetch_json(url)
        tables = (obj or {}).get("tables") or []
        if len(tables) < 2:
            return None
        for item in tables[1].get("data") or []:
            if item and str(item[0]).strip() == code and len(item) >= 14:
                n = [_num(v) for v in item[2:14]]
                return {
                    "日期": day,
                    "融資買進": n[0], "融資賣出": n[1], "融資餘額": n[4],
                    "融資使用率": (n[4] / n[5] * 100) if n[5] else float("nan"),
                    "融券賣出": n[7], "融券買進": n[6], "融券餘額": n[10],
                    "融券使用率": (n[10] / n[11] * 100) if n[11] else float("nan"),
                }
        return None
    url = ("https://www.tpex.org.tw/www/zh-tw/margin/balance"
           f"?date={day:%Y/%m/%d}&response=json")
    obj = _fetch_json(url)
    tables = (obj or {}).get("tables") or []
    if not tables:
        return None
    for item in tables[0].get("data") or []:
        if item and str(item[0]).strip() == code and len(item) >= 18:
            return {
                "日期": day,
                "融資買進": _num(item[3]), "融資賣出": _num(item[4]),
                "融資餘額": _num(item[6]), "融資使用率": _num(item[8]),
                "融券賣出": _num(item[11]), "融券買進": _num(item[12]),
                "融券餘額": _num(item[14]), "融券使用率": _num(item[16]),
            }
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def get_margin_history(market, code, days):
    parsed = [pd.Timestamp(d) for d in days]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(lambda d: _margin_one_day(market, code, d), parsed))
    rows = [r for r in rows if r]
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("日期").reset_index(drop=True)


def _kd_series(df, period=9):
    """KD：RSV 以 1/3 平滑，K/D 起始值 50；區間為 0 時 RSV=50。"""
    low_n = df["Low"].rolling(period).min()
    high_n = df["High"].rolling(period).max()
    span = high_n - low_n
    rsv = ((df["Close"] - low_n) / span.replace(0, float("nan")) * 100)
    rsv = rsv.fillna(50.0)
    k_vals, d_vals = [], []
    k = d = 50.0
    for value in rsv:
        k = k * 2 / 3 + float(value) / 3
        d = d * 2 / 3 + k / 3
        k_vals.append(k)
        d_vals.append(d)
    return pd.Series(k_vals, index=df.index), pd.Series(d_vals, index=df.index)


def _rsi_series(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = (100 - 100 / (1 + rs)).fillna(50.0)
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    return rsi


def _support_resistance_levels(df, current, bins=20):
    """近 60 根以成交量加權的價格區間估支撐/壓力各兩檔（自有算法）。
    把價格範圍切成 bins 格，依每格成交量排序，現價上方取量大者為壓力、
    下方為支撐；不足時以近 60 根高低點補齊。"""
    recent = df.tail(60)
    lo, hi = float(recent["Low"].min()), float(recent["High"].max())
    if not (hi > lo > 0):
        return [], []
    edges = [lo + (hi - lo) * i / bins for i in range(bins + 1)]
    volume_by_bin = [0.0] * bins
    for close, volume in zip(recent["Close"], recent["Volume"]):
        idx = min(int((float(close) - lo) / (hi - lo) * bins), bins - 1)
        if idx >= 0 and pd.notna(volume):
            volume_by_bin[idx] += float(volume)
    centers = [(edges[i] + edges[i + 1]) / 2 for i in range(bins)]
    above = sorted(
        [(volume_by_bin[i], centers[i]) for i in range(bins)
         if centers[i] > current * 1.005],
        reverse=True)[:2]
    below = sorted(
        [(volume_by_bin[i], centers[i]) for i in range(bins)
         if centers[i] < current * 0.995],
        reverse=True)[:2]
    resistance = sorted([c for _, c in above], reverse=True)
    support = sorted([c for _, c in below], reverse=True)
    if len(resistance) < 2 and hi > current:
        resistance = sorted(set(resistance + [hi]), reverse=True)[:2]
    if len(support) < 2 and lo < current:
        support = sorted(set(support + [lo]), reverse=True)[:2]
    return support, resistance


def _highlight_risk(df, current, support_levels, resistance_levels,
                    insti_net_5d=None):
    """財報狗式亮點/風險：只用公開資料的規則判讀，附數字，不給買賣建議。"""
    highlights, risks = [], []
    last = df.iloc[-1]
    ma20 = float(df["Close"].rolling(20).mean().iloc[-1])
    ma60 = float(df["Close"].rolling(60).mean().iloc[-1])
    if pd.notna(ma20) and pd.notna(ma60):
        if current > ma20 > ma60:
            highlights.append(
                f"股價 {current:,.2f} 在月線 {ma20:,.2f} 與季線 {ma60:,.2f} 之上，"
                "均線多頭排列")
        elif current < ma20 < ma60:
            risks.append(
                f"股價 {current:,.2f} 在月線 {ma20:,.2f} 與季線 {ma60:,.2f} 之下，"
                "均線空頭排列")
    k_series, _ = _kd_series(df)
    k_now = float(k_series.iloc[-1])
    if k_now >= 80:
        risks.append(f"KD 的 K 值 {k_now:.0f}，處於 80 以上高檔區")
    elif k_now <= 20:
        highlights.append(f"KD 的 K 值 {k_now:.0f}，處於 20 以下低檔區")
    rsi_now = float(_rsi_series(df["Close"]).iloc[-1])
    if rsi_now >= 70:
        risks.append(f"RSI {rsi_now:.0f}，處於 70 以上過熱區")
    elif rsi_now <= 30:
        highlights.append(f"RSI {rsi_now:.0f}，處於 30 以下超賣區")
    avg_volume = float(df["Volume"].tail(21).iloc[:-1].mean())
    today_volume = float(last["Volume"])
    if avg_volume > 0 and today_volume > avg_volume * 1.5:
        ratio = today_volume / avg_volume
        if float(last["Close"]) >= float(last["Open"]):
            highlights.append(f"成交量為近 20 日均量的 {ratio:.1f} 倍且收紅")
        else:
            risks.append(f"成交量為近 20 日均量的 {ratio:.1f} 倍且收黑")
    if resistance_levels:
        nearest = min(resistance_levels)
        if current > 0 and (nearest - current) / current <= 0.03:
            risks.append(f"股價距壓力區 {nearest:,.2f} 僅 "
                         f"{(nearest - current) / current * 100:.1f}%")
    if support_levels:
        nearest = max(support_levels)
        if current > 0 and (current - nearest) / current <= 0.03:
            highlights.append(f"股價距支撐區 {nearest:,.2f} 僅 "
                              f"{(current - nearest) / current * 100:.1f}%")
    if insti_net_5d is not None and pd.notna(insti_net_5d):
        if insti_net_5d > 0:
            highlights.append(f"三大法人近 5 日合計買超 {insti_net_5d:,.0f} 張")
        elif insti_net_5d < 0:
            risks.append(f"三大法人近 5 日合計賣超 {abs(insti_net_5d):,.0f} 張")
    return highlights, risks


@st.cache_data(ttl=1800, show_spinner=False)
def _stock_news(code, name):
    """個股新聞：Google News RSS 標題+連結（不轉載內文），快取 30 分鐘。"""
    import xml.etree.ElementTree as _ET
    from urllib.parse import quote as _quote
    _q = _quote(f"{code} {name}" if code.isalpha() else f"{code} {name} 股票")
    _url = (f"https://news.google.com/rss/search?q={_q}"
            "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")
    try:
        _req = Request(_url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(_req, timeout=10) as _r:
            _root = _ET.fromstring(_r.read())
    except Exception:
        return []
    _items = []
    for _item in _root.iter("item"):
        _title = (_item.findtext("title") or "").strip()
        _link = (_item.findtext("link") or "").strip()
        _date = (_item.findtext("pubDate") or "").strip()
        _src_el = _item.find("source")
        _src = (_src_el.text or "").strip() if _src_el is not None else ""
        if _title and _link and (code in _title or name in _title):
            try:
                from email.utils import parsedate_to_datetime as _pdt
                _dt = _pdt(_date)
                _date = _dt.strftime("%Y-%m-%d %H:%M")
            except Exception:
                _dt = None
            _items.append({"title": _title, "link": _link,
                           "date": _date, "source": _src, "_dt": _dt})
    _items.sort(key=lambda x: x["_dt"] or pd.Timestamp.min.tz_localize("UTC"),
                reverse=True)
    for _it in _items:
        _it.pop("_dt", None)
    return _items[:8]


@st.cache_data(ttl=86400, show_spinner=False)
def _fundamentals(symbol):
    """基本資料+近年財報（Yahoo 公開資料，快取 1 天）。抓不到回空 dict。"""
    out = {"info": {}, "annual": pd.DataFrame(), "cashflow": pd.DataFrame(),
           "balance": pd.DataFrame()}
    try:
        _t = yf.Ticker(symbol)
        try:
            out["info"] = _t.info or {}
        except Exception:
            pass
        try:
            _inc = _t.income_stmt
            if _inc is not None and not _inc.empty:
                out["annual"] = _inc
        except Exception:
            pass
        try:
            _bs = _t.balance_sheet
            if _bs is not None and not _bs.empty:
                out["balance"] = _bs
        except Exception:
            pass
        try:
            _cf = _t.cashflow
            if _cf is not None and not _cf.empty:
                out["cashflow"] = _cf
        except Exception:
            pass
    except Exception:
        pass
    return out


@st.cache_data(ttl=900, show_spinner=False)
def _index_history(symbol):
    _candidates = [symbol]
    if symbol == "^TWOII":
        _candidates += ["^TPEx", "TWOII", "^OTC"]
    for _sym in _candidates:
        try:
            _df = yf.Ticker(_sym).history(period="6mo", interval="1d",
                                            auto_adjust=False)
            _df = _df.dropna(subset=["Close"])
            if len(_df) >= 2:
                return _df
        except Exception:
            continue
    return pd.DataFrame()


@st.cache_data(ttl=900, show_spinner=False)
def _tpex_index_history():
    """櫃買指數：櫃買中心 open data 備援（Yahoo 無此指數代號時）。"""
    for _url in ("https://www.tpex.org.tw/openapi/v1/tpex_index",
                 "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_index"):
        _obj = _fetch_json(_url)
        if not isinstance(_obj, list) or not _obj:
            continue
        _rows = []
        for _r in _obj:
            _date = _r.get("Date") or _r.get("日期")
            _close = _num(_r.get("Close") or _r.get("收盤指數")
                          or _r.get("Index") or _r.get("指數"))
            if _date and pd.notna(_close):
                _rows.append({"Date": _date,
                              "Open": _num(_r.get("Open")) if pd.notna(_num(_r.get("Open"))) else _close,
                              "High": _num(_r.get("High")) if pd.notna(_num(_r.get("High"))) else _close,
                              "Low": _num(_r.get("Low")) if pd.notna(_num(_r.get("Low"))) else _close,
                              "Close": _close})
        if len(_rows) >= 2:
            _df = pd.DataFrame(_rows)
            _df["Date"] = pd.to_datetime(_df["Date"], errors="coerce")
            return _df.dropna(subset=["Date"]).set_index("Date").sort_index()
    return pd.DataFrame()


@st.cache_data(ttl=86400, show_spinner=False)
def _industry_map():
    _obj = _fetch_json(
        "https://openapi.twse.com.tw/v1/opendata/t187ap03_L")
    _names = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織",
              "05": "電機", "06": "電器電纜", "08": "玻璃陶瓷",
              "09": "造紙", "10": "鋼鐵", "11": "橡膠", "12": "汽車",
              "14": "建材營造", "15": "航運", "16": "觀光餐旅",
              "17": "金融保險", "18": "貿易百貨", "19": "綜合",
              "20": "其他", "21": "化學", "22": "生技醫療",
              "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊",
              "26": "光電", "27": "通信網路", "28": "電子零組件",
              "29": "電子通路", "30": "資訊服務", "31": "其他電子",
              "32": "文化創意", "33": "農業科技", "34": "電子商務",
              "35": "綠能環保", "36": "數位雲端", "37": "運動休閒",
              "38": "居家生活"}
    if not isinstance(_obj, list):
        return {}
    return {str(r.get("公司代號", "")).strip():
            _names.get(str(r.get("產業別", "")).strip(), "其他")
            for r in _obj}


@st.cache_data(ttl=3600, show_spinner=False)
def _daily_ranking():
    """上市漲跌幅排行（證交所 open data STOCK_DAY_ALL）。"""
    _obj = _fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
    if not isinstance(_obj, list):
        return pd.DataFrame()
    _rows = []
    for _r in _obj:
        _close = _num(_r.get("ClosingPrice"))
        _chg = _num(_r.get("Change"))
        if pd.isna(_close) or pd.isna(_chg) or _close - _chg <= 0:
            continue
        _rows.append({"代號": str(_r.get("Code", "")).strip(),
                      "名稱": str(_r.get("Name", "")).strip(),
                      "收盤": _close, "漲跌": _chg,
                      "漲跌幅%": round(_chg / (_close - _chg) * 100, 2),
                      "成交量（張）": int((_num(_r.get("TradeVolume")) or 0) / 1000),
                      "成交值（億）": round((_num(_r.get("TradeValue")) or 0) / 1e8, 2)})
    return pd.DataFrame(_rows)


@st.cache_data(ttl=60, show_spinner=False)
def _five_levels(code, market):
    """五檔報價（證交所 MIS 公開資料，可能延遲）。回 dict 或 None。"""
    _prefix = "tse" if market == "TWSE" else "otc"
    _url = ("https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
            f"?ex_ch={_prefix}_{code}.tw&json=1&delay=0")
    _obj = _fetch_json(_url)
    try:
        _row = _obj["msgArray"][0]
    except Exception:
        return None
    def _pairs(prices, vols):
        _ps = [p for p in str(prices or "").split("_") if p != ""]
        _vs = [v for v in str(vols or "").split("_") if v != ""]
        return list(zip(_ps, _vs))
    _bid = _pairs(_row.get("b"), _row.get("g"))
    _ask = _pairs(_row.get("a"), _row.get("f"))
    if not _bid and not _ask:
        return None
    return {"bid": _bid, "ask": _ask, "time": _row.get("t", "")}


@st.cache_data(ttl=300, show_spinner=False)
def _intraday(symbol, _v=2):
    """盤中走勢（Yahoo 1分K，可能延遲）。"""
    try:
        _df = yf.Ticker(str(symbol)).history(period="1d", interval="1m",
                                        auto_adjust=False)
        for _c in ("Open", "High", "Low", "Close", "Volume"):
            if _c in _df.columns:
                _df[_c] = pd.to_numeric(_df[_c], errors="coerce")
        return _df.dropna(subset=["Close"])
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=86400, show_spinner=False)
def _long_history(symbol):
    try:
        _df = yf.Ticker(symbol).history(period="5y", interval="1d",
                                        auto_adjust=False)
        return _df.dropna(subset=["Close"])
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def _market_insti(day_str):
    """三大法人全市場合計（證交所 T86 加總，張）。"""
    _day = pd.Timestamp(day_str)
    _url = ("https://www.twse.com.tw/rwd/zh/fund/T86"
            f"?date={_day:%Y%m%d}&selectType=ALLBUT0999&response=json")
    _obj = _fetch_json(_url)
    if not _obj or _obj.get("stat") != "OK":
        return None
    _tot = {"外資": 0.0, "投信": 0.0, "自營商": 0.0, "合計": 0.0}
    for _item in _obj.get("data") or []:
        _n = [_num(v) / 1000 for v in _item[2:19]]
        if len(_n) < 17:
            continue
        _tot["外資"] += _n[2] + _n[5]
        _tot["投信"] += _n[8]
        _tot["自營商"] += _n[9]
        _tot["合計"] += _n[16]
    return {k: round(v) for k, v in _tot.items()}


@st.cache_data(ttl=86400, show_spinner=False)
def _monthly_revenue(code, market):
    """月營收（公開資訊觀測站 open data）。回 dict 或 None。"""
    _urls = []
    if market == "TWSE":
        _urls.append("https://openapi.twse.com.tw/v1/opendata/t187ap05_L")
    else:
        _urls.append("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O")
        _urls.append("https://openapi.twse.com.tw/v1/opendata/t187ap05_O")
    for _url in _urls:
        _obj = _fetch_json(_url)
        if not isinstance(_obj, list):
            continue
        for _row in _obj:
            if str(_row.get("公司代號", "")).strip() == code:
                return _row
    return None


@st.cache_data(ttl=86400, show_spinner=False)
def _tdcc_holders(code, _v=2):
    """集保戶股權分散（集保結算所官方開放資料，每週更新）。"""
    try:
        import io as _io
        _resp = requests.get(
            "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5",
            timeout=60, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        _resp.raise_for_status()
        try:
            _text = _resp.content.decode("utf-8-sig")
        except UnicodeDecodeError:
            _text = _resp.content.decode("big5", errors="ignore")
        _df = pd.read_csv(_io.StringIO(_text), dtype=str)
        _df.columns = [c.strip() for c in _df.columns]
        _sub = _df[_df.iloc[:, 1].astype(str).str.strip() == code]
        if _sub.empty:
            return None
        _levels = {}
        _date = str(_sub.iloc[0, 0]).strip()
        for _, _r in _sub.iterrows():
            try:
                _levels[int(float(_r.iloc[2]))] = (
                    float(str(_r.iloc[3]).replace(",", "")),
                    float(str(_r.iloc[5]).replace(",", "")))
            except (ValueError, IndexError):
                continue
        _big = sum(v[1] for k, v in _levels.items() if 12 <= k <= 15)
        _retail = sum(v[1] for k, v in _levels.items() if 1 <= k <= 9)
        _total = _levels.get(17, (0, 0))[0]
        return {"date": _date, "big_pct": _big, "retail_pct": _retail,
                "holders": _total}
    except Exception:
        return None


@st.cache_data(ttl=3600, show_spinner=False)
def _screener_data(day_str):
    """選股器資料（上市）：本益比/殖利率/淨值比 + 月營收年增 + 法人買賣超。
    來源：證交所 open data 與 T86，皆為官方公開資料。"""
    _val = _fetch_json(
        "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL")
    if not isinstance(_val, list) or not _val:
        return pd.DataFrame()
    _rows = {}
    for _r in _val:
        _code = str(_r.get("Code", "")).strip()
        if not _code:
            continue
        _rows[_code] = {
            "代號": _code,
            "名稱": str(_r.get("Name", "")).strip(),
            "本益比": _num(_r.get("PEratio")),
            "殖利率%": _num(_r.get("DividendYield")),
            "股價淨值比": _num(_r.get("PBratio")),
            "月營收年增%": float("nan"),
            "法人買賣超（張）": float("nan"),
        }
    _rev = _fetch_json(
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L")
    if isinstance(_rev, list):
        for _r in _rev:
            _code = str(_r.get("公司代號", "")).strip()
            if _code in _rows:
                _rows[_code]["月營收年增%"] = _num(
                    _r.get("營業收入-去年同月增減(%)"))
    _day = pd.Timestamp(day_str)
    _insti = _fetch_json(
        "https://www.twse.com.tw/rwd/zh/fund/T86"
        f"?date={_day:%Y%m%d}&selectType=ALLBUT0999&response=json")
    if _insti and _insti.get("stat") == "OK":
        for _item in _insti.get("data") or []:
            _code = str(_item[0]).strip()
            if _code in _rows and len(_item) >= 19:
                _rows[_code]["法人買賣超（張）"] = round(
                    _num(_item[18]) / 1000)
    _rev_o = _fetch_json("https://openapi.twse.com.tw/v1/opendata/t187ap05_O")
    _otc = _fetch_json(
        "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis")
    if isinstance(_otc, list):
        for _r in _otc:
            _code = str(_r.get("SecuritiesCompanyCode", "")).strip()
            if _code and _code not in _rows:
                _rows[_code] = {
                    "代號": _code,
                    "名稱": str(_r.get("CompanyName", "")).strip(),
                    "本益比": _num(_r.get("PriceEarningRatio")),
                    "殖利率%": _num(_r.get("YieldRatio") or _r.get("DividendYield")),
                    "股價淨值比": _num(_r.get("PriceBookRatio")),
                    "月營收年增%": float("nan"),
                    "法人買賣超（張）": float("nan"),
                }
    _insti_o = _fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading")
    if isinstance(_insti_o, list):
        for _r in _insti_o:
            _code = str(_r.get("SecuritiesCompanyCode", "")).strip()
            if _code in _rows:
                for _k, _v in _r.items():
                    if "Total" in _k and "Difference" in _k:
                        _rows[_code]["法人買賣超（張）"] = round(_num(_v) / 1000)
    if isinstance(_rev_o, list):
        for _r in _rev_o:
            _code = str(_r.get("公司代號", "")).strip()
            if _code in _rows:
                _rows[_code]["月營收年增%"] = _num(_r.get("營業收入-去年同月增減(%)"))
    return pd.DataFrame(list(_rows.values()))


@st.cache_data(ttl=86400, show_spinner=False)
def _eps_table(symbol):
    try:
        _t = yf.Ticker(symbol).earnings_dates
        return _t.dropna(subset=["Reported EPS"])
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def _dividend_table():
    return pd.DataFrame(requests.get("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL", timeout=15).json())

def _heatmap():
    st.subheader("台股熱力圖（成交值前 60）")
    _hm = _daily_ranking()
    if _hm.empty:
        st.info("熱力圖資料暫時無法取得，請稍後再試。")
    else:
        _hm = _hm[~_hm["代號"].str.startswith("00")].nlargest(60, "成交值（億）")
        _imap = _industry_map()
        _hm["產業"] = _hm["代號"].map(_imap).fillna("其他")
        _sec = st.selectbox("產業分類（點選）",
                            ["全部"] + sorted(_hm["產業"].unique()),
                            key="hm_sector")
        if _sec != "全部":
            _hm = _hm[_hm["產業"] == _sec]
        _sectors = sorted(_hm["產業"].unique())
        _fig_hm = go.Figure(go.Treemap(
            labels=_sectors + [f"{r['名稱']}<br>{r['代號']}<br>{r['漲跌幅%']:+.2f}%"
                    for _, r in _hm.iterrows()],
            parents=[""] * len(_sectors) + list(_hm["產業"]),
            values=[0] * len(_sectors) + list(_hm["成交值（億）"].clip(lower=0.1)),
            marker=dict(colors=[0] * len(_sectors) + list(_hm["漲跌幅%"]),
                        colorscale=[[0, "#2e7d32"], [0.5, "#616161"],
                                    [1, "#d32f2f"]],
                        cmid=0, cmin=-5, cmax=5),
            textfont=dict(size=13, color="white")))
        _fig_hm.update_layout(height=520, margin=dict(l=2, r=2, t=2, b=2))
        st.plotly_chart(_fig_hm, width="stretch",
                        config={"displayModeBar": False})
        st.caption(f"顯示 {len(_hm)} 檔。方塊大小＝成交值，紅漲綠跌（台股習慣），顏色越深漲跌越大。"
                   "來源：證交所公開資料，僅供參考。")

stock_names = {
    "2330": "台積電",
    "2317": "鴻海",
    "2454": "聯發科",
    "6140": "訊達",
    "0050": "元大台灣50",
    "00662": "富邦NASDAQ",
    "00626": "元大上證50",
    "2337": "旺宏",
    "3711": "日月光投控",
    "6488": "環球晶",
    "4174": "浩鼎",
    "6812": "梭特",
    "00878": "國泰永續高股息",
    "0056": "元大高股息",
    "00919": "群益台灣精選高息",
    "00929": "復華台灣科技優息",
    "006208": "富邦台50",
    "00881": "國泰台灣5G+",
    "00713": "元大台灣高息低波",
}


if "stock_code" not in st.session_state:
    st.session_state["stock_code"] = "2330"

def _desk_daily(frame, now, is_index=False):
    """只使用有效日K；盤中先排除今日尚未確認的日K。"""
    cols = ["Open", "High", "Low", "Close", "Volume"]
    if not isinstance(frame, pd.DataFrame) or not set(cols[:4]).issubset(frame.columns):
        return pd.DataFrame(columns=cols)
    data = frame.reindex(columns=cols).apply(pd.to_numeric, errors="coerce").replace([float("inf"), -float("inf")], float("nan")).dropna(subset=cols[:4] if is_index else cols).sort_index()
    data = data[~data.index.duplicated(keep="last")]
    data = data[(data[["Open", "High", "Low", "Close"]] > 0).all(axis=1)
                & ((data["Volume"] >= 0) | (is_index & data["Volume"].isna())) & (data["High"] >= data["Low"])
                & (data["High"] >= data[["Open", "Close"]].max(axis=1))
                & (data["Low"] <= data[["Open", "Close"]].min(axis=1))]
    dates = pd.DatetimeIndex(data.index)
    if dates.tz is not None:
        dates = dates.tz_convert(now.tz)
    data = data.copy()
    data.index = dates.tz_localize(None).normalize()
    cutoff = now.date()
    if (now.hour, now.minute) < ((16, 30) if str(now.tz) == "America/New_York" else (14, 30)):
        data = data[data.index.date < cutoff]
    else:
        data = data[data.index.date <= cutoff]
    return data


def _desk_market_daily(frame, now):
    if not isinstance(frame, pd.DataFrame) or "Close" not in frame:
        return pd.DataFrame(columns=["Close"])
    close = pd.to_numeric(frame["Close"], errors="coerce")
    close = close[close.map(math.isfinite) & (close > 0)].sort_index()
    dates = pd.DatetimeIndex(close.index)
    if dates.tz is not None:
        dates = dates.tz_convert(now.tz)
    close.index = dates.tz_localize(None).normalize()
    close = close[~close.index.duplicated(keep="last")]
    if (now.hour, now.minute) < ((16, 30) if str(now.tz) == "America/New_York" else (14, 30)):
        close = close[close.index.date < now.date()]
    else:
        close = close[close.index.date <= now.date()]
    return close.to_frame("Close")



@st.cache_data(ttl=3600, show_spinner=False)
def _desk_emerging_table(kind):
    """興櫃公司資料：證交所/櫃買中心官方開放資料，CSV備援。"""
    import io
    if kind not in ("03", "05"):
        return {}
    path = f"t187ap{kind}_R"
    urls = [
        f"https://www.tpex.org.tw/openapi/v1/mopsfin_{path}",
        f"https://openapi.twse.com.tw/v1/opendata/{path}",
        f"https://mopsfin.twse.com.tw/opendata/{path}.csv",
    ]
    for url in urls:
        try:
            response = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
            response.raise_for_status()
            if url.endswith(".csv"):
                rows = None
                for encoding in ("utf-8-sig", "cp950"):
                    try:
                        rows = pd.read_csv(io.BytesIO(response.content), encoding=encoding,
                                           dtype=str, keep_default_na=False).to_dict("records")
                        break
                    except (UnicodeError, ValueError):
                        continue
            else:
                rows = response.json()
            if not isinstance(rows, list):
                continue
            out = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                ticker = str(row.get("公司代號", "")).strip()
                if ticker:
                    out[ticker] = row
            if out:
                return out
        except Exception:
            continue
    return {}




@st.cache_data(ttl=1800, show_spinner=False)
def _desk_otc_index_history():
    """政府開放資料平台列出的櫃買指數歷史CSV，缺量保留空值。"""
    import io
    try:
        url = "https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?response=data"
        r = requests.get(url, timeout=12, headers={"User-Agent":"Mozilla/5.0"})
        r.raise_for_status()
        body = None
        for encoding in ("utf-8-sig", "cp950"):
            try:
                body = r.content.decode(encoding)
                break
            except UnicodeError:
                continue
        if not body:
            return pd.DataFrame()
        start = next(i for i,line in enumerate(body.splitlines()) if "日期" in line and ("收市" in line or "收盤" in line))
        raw = pd.read_csv(io.StringIO("\n".join(body.splitlines()[start:])), dtype=str, on_bad_lines="skip")
        raw.columns = [str(c).strip() for c in raw.columns]
        def choose(*aliases):
            for k in aliases:
                if k in raw:
                    return raw[k]
            return pd.Series(index=raw.index, dtype=str)
        def roc_date(value):
            import re
            parts = re.findall(r"\d+", str(value))
            if len(parts) != 3:
                return pd.NaT
            y,m,d = map(int,parts)
            try:
                return pd.Timestamp(year=y+1911 if y<1911 else y,month=m,day=d)
            except ValueError:
                return pd.NaT
        out = pd.DataFrame({"Date":choose("資料日期","日期").map(roc_date),
                             "Open":choose("開市","開盤","開盤指數").map(_num),
                             "High":choose("最高價","最高","最高指數").map(_num),
                             "Low":choose("最低價","最低","最低指數").map(_num),
                             "Close":choose("收市","收盤","收盤指數").map(_num)})
        return out.dropna().set_index("Date").sort_index()
    except Exception:
        return pd.DataFrame()


def _desk_otc_flow_day(code, day):
    """櫃買中心逐檔法人資料：檢核官方三大法人加總恆等式。"""
    from urllib.parse import quote
    date = pd.Timestamp(day)
    roc = f"{date.year-1911}/{date.month:02d}/{date.day:02d}"
    for requested in (roc, date.strftime("%Y/%m/%d")):
        try:
            response=requests.get("https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date="
                                  +quote(requested,safe="")+"&id=&response=json",
                                  timeout=5,headers={"User-Agent":"Mozilla/5.0"})
            response.raise_for_status()
            obj=response.json()
        except Exception:
            continue
        if not isinstance(obj,dict):
            continue
        for table in obj.get("tables") or []:
            for row in table.get("data") or []:
                if len(row)!=24 or str(row[0]).strip()!=code:
                    continue
                vals = [_num(v) for v in row[2:24]]
                if not all(math.isfinite(v) for v in (vals[2],vals[11],vals[14],vals[17],vals[20],vals[21])):
                    continue
                if vals[14]+vals[17] != vals[20] or vals[2]+vals[11]+vals[20] != vals[21]:
                    continue
                return {"日期":date,"合計買賣超":vals[21]/1000}
    return None


@st.cache_data(ttl=1800, show_spinner=False)
def _desk_otc_flows(code, days):
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows=list(pool.map(lambda d:_desk_otc_flow_day(code,d),days))
    return pd.DataFrame([r for r in rows if r is not None])



@st.cache_data(ttl=86400, show_spinner=False)
def _desk_sec_tickers():
    try:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", timeout=10,
                         headers={"User-Agent":"J Stock Research https://jasper-stock-risk.streamlit.app/"})
        r.raise_for_status()
        obj = r.json()
        return {str(v["ticker"]).upper(): (int(v["cik_str"]), str(v["title"])) for v in obj.values()}
    except Exception:
        return {}


def _desk_sec_annual_values(facts, tags, today):
    """採同一XBRL概念、同一幣別、全年期間及已公開的年報資料。"""
    candidates=[]
    for namespace in ("us-gaap","ifrs-full"):
        for tag in tags:
            node = (facts.get(namespace) or {}).get(tag) or {}
            for unit, rows in (node.get("units") or {}).items():
                if not isinstance(rows,list) or (len(unit)!=3 or not unit.isupper()):
                    continue
                by_end={}
                for row in rows:
                    if row.get("form") not in ("10-K","10-K/A","20-F","20-F/A","40-F") or row.get("fp")!="FY":
                        continue
                    try:
                        start,end,filed = (pd.Timestamp(row[k]).date() for k in ("start","end","filed"))
                        value=float(row["val"])
                    except (KeyError,ValueError,TypeError):
                        continue
                    if not (300 <= (end-start).days <= 400 and end <= filed <= today and math.isfinite(value)):
                        continue
                    if end not in by_end or filed > by_end[end][0]:
                        by_end[end]=(filed,value)
                if by_end:
                    latest=max(by_end)
                    candidates.append((latest,len(by_end),unit,tag,by_end))
    if not candidates:
        return {}, None
    candidates.sort(key=lambda x:(x[0],x[1]),reverse=True)
    _,_,unit,_,selected=candidates[0]
    return {pd.Timestamp(k):v[1] for k,v in selected.items()},unit


@st.cache_data(ttl=86400, show_spinner=False)
def _desk_sec_fundamental(ticker):
    """SEC EDGAR 公開公司事實API；受限時不虛構財報。"""
    key=ticker.replace(".","-")
    meta=_desk_sec_tickers().get(key)
    if not meta:
        return {}
    cik,name=meta
    try:
        r=requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",timeout=12,
                       headers={"User-Agent":"J Stock Research https://jasper-stock-risk.streamlit.app/"})
        r.raise_for_status()
        obj=r.json()
        today=pd.Timestamp.now(tz="America/New_York").date()
        facts=obj.get("facts") or {}
        revenue,unit=_desk_sec_annual_values(facts,["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet","Revenue"],today)
        cash,cash_unit=_desk_sec_annual_values(facts,["NetCashProvidedByUsedInOperatingActivities","CashFlowsFromUsedInOperatingActivities"],today)
        if len(revenue)<2:
            return {}
        return {"annual":pd.DataFrame([revenue], index=["Total Revenue"]),
                "cashflow":pd.DataFrame([cash],index=["Operating Cash Flow"]) if unit==cash_unit and cash else pd.DataFrame(),
                "info":{"shortName":name},"source":"SEC EDGAR","currency":unit}
    except Exception:
        return {}


def _desk_us_fundamental(fund, now):
    if not isinstance(fund, dict):
        return "資料不足", "未取得美股年度財報。"
    statement = fund.get("annual")
    if not isinstance(statement, pd.DataFrame) or "Total Revenue" not in statement.index:
        return "資料不足", "未取得美股年度營收；不以台股月營收替代。"
    revenue = pd.to_numeric(statement.loc["Total Revenue"], errors="coerce").dropna()
    revenue.index = pd.to_datetime(revenue.index, errors="coerce")
    revenue = revenue[~revenue.index.isna()].sort_index(ascending=False)
    if len(revenue) < 2 or revenue.iloc[1] <= 0 or not 0 <= (now.date()-revenue.index[0].date()).days <= 550:
        return "資料不足", "年度財報日期過舊或不足兩期，無法比較。"
    yoy = (revenue.iloc[0]/revenue.iloc[1]-1)*100
    cashflow = fund.get("cashflow")
    ocf = None
    if isinstance(cashflow, pd.DataFrame) and "Operating Cash Flow" in cashflow.index:
        vals = pd.to_numeric(cashflow.loc["Operating Cash Flow"], errors="coerce")
        vals.index = pd.to_datetime(vals.index, errors="coerce")
        if revenue.index[0] in vals.index and pd.notna(vals.loc[revenue.index[0]]):
            ocf = float(vals.loc[revenue.index[0]])
    vote = "偏多" if yoy > 0 and ocf is not None and ocf > 0 else "偏空" if yoy < 0 or (ocf is not None and ocf < 0) else "中性"
    return vote, f"年度截止 {revenue.index[0]:%Y-%m-%d}｜營收年增 {yoy:+.2f}%｜營業現金流 " + (f"{ocf:,.0f}（原幣）" if ocf is not None else "未取得同期間資料") + f"｜來源：{fund.get('source', 'Yahoo Finance')} 年報資料。"


_DESK_INDEXES = {"台股加權指數": "^TWII", "櫃買指數": "^TWOII", "標普500": "^GSPC", "道瓊工業": "^DJI", "那斯達克": "^IXIC"}


@st.cache_data(ttl=300, show_spinner=False)
def _desk_foreign_history(ticker):
    try:
        return yf.Ticker(ticker).history(period="18mo", interval="1d", auto_adjust=False)
    except Exception:
        return pd.DataFrame()


def _desk_assess(daily, market_daily, insti, revenue, now, market="TWSE", market_label="市場指數", context_only=False):
    """以可重現的規則整理證據，不使用生成式AI、不預測報酬。"""
    if len(daily) < 60:
        return None
    c = daily["Close"]
    price = float(c.iloc[-1])
    ma20 = float(c.tail(20).mean())
    ma60 = float(c.tail(60).mean())
    dif = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = dif - dif.ewm(span=9, adjust=False).mean()
    h, prev_h = float(hist.iloc[-1]), float(hist.iloc[-2])
    avgvol = float(daily["Volume"].iloc[-21:-1].mean())
    vol_ratio = float(daily["Volume"].iloc[-1]) / avgvol if math.isfinite(avgvol) and avgvol > 0 and math.isfinite(float(daily["Volume"].iloc[-1])) else None
    support = float(daily["Low"].iloc[-21:-1].min())
    resistance = float(daily["High"].iloc[-21:-1].max())
    rr = (resistance-price)/(price-support) if support < price < resistance else None
    date = daily.index[-1].date()
    stale = (now.date() - date).days > 5
    trend = "偏多" if price > ma20 > ma60 else "偏空" if price < ma20 < ma60 else "中性"
    momentum = "偏多" if h > 0 and h > prev_h else "偏空" if h < 0 and h < prev_h else "中性"
    evidence = [
        ("技術分析師", trend, f"收盤 {price:.2f}｜MA20 {ma20:.2f}｜MA60 {ma60:.2f}"),
        ("量價研究員", momentum, f"MACD柱 {h:+.3f}（前日 {prev_h:+.3f}）｜前20日均量比 " +
         (f"{vol_ratio:.2f}倍" if vol_ratio is not None else "缺資料")),
    ]
    market_vote = "資料不足"
    market_text = f"{market_label}日K不足或與個股日期未對齊。"
    if len(market_daily) >= 20 and market_daily.index[-1].date() == date:
        mc = market_daily["Close"]
        mp, mm = float(mc.iloc[-1]), float(mc.tail(20).mean())
        market_vote = "偏多" if mp > mm else "偏空" if mp < mm else "中性"
        market_text = f"{market_label} {mp:.2f}｜MA20 {mm:.2f}｜{date}"
        if context_only:
            market_vote = "市場背景（" + market_vote + "）"
    evidence.append(("大盤分析師", market_vote, market_text))
    inst_vote = "資料不足"
    inst_text = "無法確認最近5個交易日完整法人資料。"
    if isinstance(insti, pd.DataFrame) and {"日期","合計買賣超"}.issubset(insti.columns):
        flow = insti.copy()
        flow["日期"] = pd.to_datetime(flow["日期"], errors="coerce").dt.strftime("%Y-%m-%d")
        flow["合計買賣超"] = pd.to_numeric(flow["合計買賣超"], errors="coerce")
        days = daily.index[-5:].strftime("%Y-%m-%d").tolist()
        flow = flow.drop_duplicates("日期").set_index("日期").reindex(days)["合計買賣超"]
        if len(flow) == 5 and flow.notna().all():
            net = float(flow.sum())
            inst_vote = "偏多" if net > 0 else "偏空" if net < 0 else "中性"
            inst_text = f"{days[0]}～{days[-1]}，三大法人合計 {net:+,.0f} 張"
        else:
            inst_text = f"近5交易日取得 {flow.notna().sum()}/5 筆有效資料；不推定買賣超。"
    if market == "US":
        inst_vote = "不適用"
        inst_text = "美股無此台股每日三大法人欄位；未接入美股機構持股申報或資金流資料。"
    if market in ("INDEX_TW", "INDEX_US"):
        inst_vote = "不適用"
        inst_text = "指數不是單一公司，個股三大法人買賣超不適用。"
    if market == "ESB":
        inst_vote = "不適用"
        inst_text = "興櫃股票並非一般上櫃股票，目前未接入可驗證的個股三大法人明細；不可將全市場匯總當作個股買賣超。"
    evidence.append(("籌碼分析師", inst_vote, inst_text))
    rev_vote = "資料不足"
    rev_text = "未取得可確認年月（近2個月內）的月營收資料。"
    if isinstance(revenue, dict):
        rev_yoy = _num(revenue.get("營業收入-去年同月增減(%)"))
        rev_period = str(revenue.get("資料年月") or "").strip()
        digits = "".join(c for c in rev_period if c.isdigit())
        period_valid = False
        if len(digits) in (5, 6):
            yr, mo = int(digits[:-2]), int(digits[-2:])
            if len(digits) == 5:
                yr += 1911
            age = (now.year - yr) * 12 + now.month - mo
            period_valid = 1 <= mo <= 12 and 0 <= age <= 2
        if math.isfinite(rev_yoy) and period_valid:
            rev_vote = "偏多" if rev_yoy > 0 else "偏空" if rev_yoy < 0 else "中性"
            rev_text = f"公告年月 {rev_period}｜月營收年增 {rev_yoy:+.2f}%（非獲利/現金流）"
    if market == "US":
        rev_vote, rev_text = _desk_us_fundamental(revenue, now)
    elif market in ("INDEX_TW", "INDEX_US"):
        rev_vote, rev_text = "不適用", "指數沒有公司月營收；尚未接入成分股獲利及估值彙總。"
    evidence.append(("基本面研究員", rev_vote, rev_text))
    veto = []
    if market == "ESB":
        veto.append("興櫃交易制度與流動性不同，個股法人證據尚未接入；本版僅供研究觀察。")
    if market in ("INDEX_TW", "INDEX_US"):
        veto.append("指數只提供市場研判，不是個股交易計畫。")
    if market == "US":
        veto.append("美股機構持股與重大公告尚未完整查證；本版僅供研究觀察。")
    if context_only and market == "TPEX":
        veto.append("原市場指數尚未確認；替代市場僅供背景參考。")
    if stale:
        veto.append("日K距今超過5個日曆日，須查核是否休市或行情延遲。")
    if any(v == "資料不足" for _, v, _ in evidence):
        veto.append("關鍵資料未完整取得，暫不通過研究門檻。")
    if sum(v == "偏空" for _, v, _ in evidence) >= 2:
        veto.append("兩項或以上偏空證據，停止進場規劃。")
    if trend != "偏多":
        veto.append("價格與均線未形成多頭排列。")
    if rr is None or rr < 3:
        veto.append("以過去20日區間估算，風險報酬比未確認達1:3。")
    if market not in ("INDEX_TW", "INDEX_US") and (vol_ratio is None or daily["Volume"].iloc[-1] <= 0):
        veto.append("成交量無法確認。")
    return {"date": str(date), "price": price, "support": support, "resistance": resistance,
            "rr": rr, "evidence": evidence, "veto": veto,
            "decision": "暫不通過研究門檻" if veto else "通過初步研究門檻，列入觀察"}



@st.cache_resource
def _desk_workers():
    # Shared bounded executor; timed-out queued work is cancelled.
    return ThreadPoolExecutor(max_workers=12, thread_name_prefix="desk")


@st.cache_data(ttl=300, show_spinner=False)
def _desk_day_flow(market, code, day):
    try:
        if market == "TPEX":
            return _desk_otc_flow_day(code, day)
        return _insti_one_day(market, code, pd.Timestamp(day))
    except Exception:
        return None


def _desk_collect(code, name, now, seconds, progress=None):
    """Fetch independent sources concurrently, with a single response deadline.
    A timed-out provider is missing evidence, never zero or a favorable vote."""
    from concurrent.futures import wait, FIRST_COMPLETED
    import re
    started = time.monotonic()
    deadline = started + seconds
    pool = _desk_workers()
    futures = {}
    def submit(key, fn, *args):
        futures[key] = pool.submit(fn, *args)
    def get(key, default=None):
        f = futures.get(key)
        if f is None or not f.done():
            return default
        try:
            return f.result()
        except Exception:
            return default
    def settle(keys, budget=None):
        jobs = [futures[k] for k in keys if k in futures]
        left = max(0, deadline-time.monotonic())
        if budget is not None:
            left = min(left,budget)
        if jobs and left > 0:
            wait(jobs, timeout=left)
    def wait_next(keys):
        jobs=[futures[k] for k in keys if k in futures and not futures[k].done()]
        left=max(0,deadline-time.monotonic())
        if jobs and left>0:
            wait(jobs,timeout=left,return_when=FIRST_COMPLETED)
            return True
        return False
    def update(value, message):
        if progress:
            progress(value, message)
    def aligned(frame, day):
        return len(frame)>=20 and frame.index[-1].date()==day
    is_index = code in _DESK_INDEXES.values()
    is_tw = bool(re.fullmatch(r"[0-9][0-9A-Z]{3,5}",code))
    is_us = bool(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}",code)) and not is_index
    if not (is_tw or is_us or is_index):
        return None, "請輸入有效的台股、美股代號或選擇大盤。", False
    if is_tw and code.startswith("00"):
        return None, "ETF請使用ETF專區。", False
    us_market = is_us or code in ("^GSPC","^DJI","^IXIC")
    local_now = now.tz_convert("America/New_York") if us_market else now
    try:
        update(10,"正在平行取得價格及市場資料…")
        if is_index or is_us:
            submit("price", _desk_foreign_history,code)
            if code == "^TWOII":
                submit("official_index",_desk_otc_index_history)
                submit("backup_index",_tpex_index_history)
            if is_us:
                submit("us_index",_desk_foreign_history,"^GSPC")
                submit("sec",_desk_sec_fundamental,code)
                submit("yahoo_fund",_fundamentals,code)
        else:
            submit("price",get_daily_history,code)
            submit("tw_index",_index_history,"^TWII")
        settle(["price"], min(seconds, 12 if seconds <= 20 else 25))
        if is_tw:
            symbol, hist = get("price",(None,pd.DataFrame()))
        else:
            symbol, hist = code,get("price",pd.DataFrame())
        daily = _desk_daily(hist,local_now,is_index=is_index)
        if code == "^TWOII" and len(daily)<60:
            settle(["official_index","backup_index"], 4 if seconds<=20 else 12)
            for key in ("official_index","backup_index"):
                candidate = _desk_daily(get(key,pd.DataFrame()),local_now,is_index=True)
                if len(candidate)>len(daily):
                    daily=candidate
        if len(daily)<60 or (is_tw and not str(symbol).endswith((".TW",".TWO"))):
            timed = any(not f.done() for f in futures.values())
            return None, f"有效日K僅取得 {len(daily)} 根，未達60根；可補查完整資料。", timed
        update(40,"日K已取得，正在整理法人、財報及大盤…")
        day=daily.index[-1].date()
        days = tuple(daily.index[-5:].strftime("%Y-%m-%d"))
        rev,flows = None,pd.DataFrame()
        market_daily = pd.DataFrame(columns=["Close"])
        context_only = False
        if is_index:
            market = "INDEX_US" if us_market else "INDEX_TW"
            market_daily,market_label,context_only = daily,"該指數",True
            name = next(k for k,v in _DESK_INDEXES.items() if v==code)
        elif is_us:
            market,market_label = "US","標普500指數"
            while time.monotonic()<deadline:
                sec,yahoo=get("sec",{}),get("yahoo_fund",{})
                ready=any(_desk_us_fundamental(x,local_now)[0]!="資料不足" for x in (sec,yahoo))
                if futures["us_index"].done() and ready:
                    break
                if not wait_next(["us_index","sec","yahoo_fund"]):
                    break
            market_daily=_desk_market_daily(get("us_index",pd.DataFrame()),local_now)
            sec,yahoo=get("sec",{}),get("yahoo_fund",{})
            rev=sec if _desk_us_fundamental(sec,local_now)[0]!="資料不足" else yahoo
            if not rev:
                rev=sec
            name=str((rev.get("info") or {}).get("shortName") or code) if isinstance(rev,dict) else code
        else:
            market = "TWSE" if str(symbol).endswith(".TW") else "TPEX"
            submit("revenue",_monthly_revenue,code,market)
            if market=="TPEX":
                submit("esb_rev",_desk_emerging_table,"05")
                submit("esb_info",_desk_emerging_table,"03")
                submit("otc_index",_desk_foreign_history,"^TWOII")
                submit("official_index",_desk_otc_index_history)
                submit("backup_index",_tpex_index_history)
                settle(["esb_rev","esb_info","revenue"], 4 if seconds<=20 else 10)
                esb_revs,esb_infos=get("esb_rev",{}),get("esb_info",{})
                esb_rev,esb_info=esb_revs.get(code),esb_infos.get(code)
                ordinary=get("revenue")
                if esb_rev or esb_info:
                    market,rev="ESB",esb_rev
                    row=esb_rev or esb_info
                    name=str(row.get("公司簡稱") or row.get("公司名稱") or name)
                elif not esb_infos and not ordinary:
                    market="TPEX_UNKNOWN"
            if market in ("TWSE","TPEX"):
                for d in days:
                    submit("flow:"+d,_desk_day_flow,market,code,d)
            if market=="ESB":
                settle(["tw_index","esb_rev"])
            elif market=="TWSE":
                settle(["tw_index","revenue"]+["flow:"+d for d in days])
            else:
                relevant=["tw_index","revenue","esb_rev","esb_info","otc_index","official_index","backup_index"]+["flow:"+d for d in days]
                while time.monotonic()<deadline:
                    core=["revenue"]+["flow:"+d for d in days]
                    main_done=all(futures[k].done() for k in core if k in futures)
                    if market=="TPEX" and main_done and any(aligned(_desk_market_daily(get(k,pd.DataFrame()),local_now),day) for k in ("otc_index","official_index","backup_index")):
                        break
                    if not wait_next(relevant):
                        break
            # Final classification can use official results returned during the wait.
            if market=="TPEX_UNKNOWN":
                er,ei=get("esb_rev",{}).get(code),get("esb_info",{}).get(code)
                if er or ei:
                    market,rev="ESB",er
                    row=er or ei
                    name=str(row.get("公司簡稱") or row.get("公司名稱") or name)
                elif get("esb_info",{}) or get("revenue"):
                    market="TPEX"
            if market=="ESB":
                rev=get("esb_rev",{}).get(code) or rev
            elif market in ("TWSE","TPEX"):
                rev=get("revenue")
                rows=[get("flow:"+d) for d in days]
                flows=pd.DataFrame([row for row in rows if isinstance(row,dict)])
            market_label="櫃買指數" if market=="TPEX" else "加權指數"
            if market=="TPEX":
                candidates=[_desk_market_daily(get(k,pd.DataFrame()),local_now) for k in ("otc_index","official_index","backup_index")]
                market_daily=next((x for x in candidates if aligned(x,day)),pd.DataFrame(columns=["Close"]))
            if market!="TPEX" or not aligned(market_daily,day):
                market_daily=_desk_market_daily(get("tw_index",pd.DataFrame()),local_now)
                if market!="TWSE":
                    context_only=True
                    market_label="加權指數（市場背景，非該市場專屬指數）"
        update(90,"正在整理多空證據與風險決議…")
        pending=[k for k,f in futures.items() if not f.done()]
        result=_desk_assess(daily,market_daily,flows,rev,local_now,market,market_label,context_only)
        if market=="TPEX_UNKNOWN":
            result["veto"].append("興櫃／上櫃市場別尚未由官方資料辨識，不採用未確認的法人或營收。")
            result["decision"]="暫不通過研究門檻"
        result.update(code=code,name=name,market=market,created=now.strftime("%Y-%m-%d %H:%M"),
                      elapsed=round(time.monotonic()-started,1), incomplete=any(v=="資料不足" for _,v,_ in result["evidence"]) or market=="TPEX_UNKNOWN",
                      pending=len(pending),mode="完整補查" if seconds>20 else "快速會議")
        return result,None,False
    finally:
        for f in futures.values():
            if not f.done():
                f.cancel()


def _desk_render(code, name):
    st.subheader(f"投資會議｜{code}")
    st.caption("規則版 v1.2｜平行取得公開數據；先查證，再做決策。")
    st.caption("台美日K各依其市場時區；非即時監控、不自動交易。")
    prior = st.session_state.get("desk_result")
    fast_col,deep_col=st.columns(2)
    run=fast_col.button("召開投資會議",key="desk_run",width="stretch",type="primary")
    deep=deep_col.button("補查完整資料",key="desk_deep",width="stretch")
    st.caption("快速會議等待資料最多約18秒；完整補查最多約45秒。不把逾時資料當成零。")
    if run or deep:
        status=st.progress(0,text="正在啟動研究會議…")
        try:
            result,error,timed = _desk_collect(code,name,pd.Timestamp.now(tz="Asia/Taipei"),45 if deep else 18,
                                             lambda n,msg: status.progress(n,text=msg))
            if result:
                st.session_state["desk_result"]=result
                history=st.session_state.get("desk_history",[])
                st.session_state["desk_history"]=[result]+history[:19]
                st.session_state["desk_retry_code"]=code if result["incomplete"] else None
            elif error:
                st.warning(error)
                if prior and prior["code"]==code:
                    st.caption("本次未取得新結果，下方保留上次會議報告。")
                st.session_state["desk_retry_code"]=code
        except Exception:
            st.error("研究資料暫時無法完成，請稍後補查。")
            st.session_state["desk_retry_code"]=code
        finally:
            status.empty()
    r = st.session_state.get("desk_result")
    if not r or r["code"] != code:
        st.info("請輸入股票代號或選擇大盤，再召開會議。")
        return
    market_name = {"TWSE": "上市", "TPEX": "上櫃（依行情來源）", "ESB": "興櫃", "TPEX_UNKNOWN":"市場別待查", "US":"美股", "INDEX_TW":"台股大盤", "INDEX_US":"美股大盤"}.get(r.get("market"), "待確認")
    st.caption(f"{r['name']} {r['code']}｜{market_name}｜日K基準：{r['date']}｜分析時間：{r['created']} 台北時間")
    if "elapsed" in r:
        st.caption(f"{r['mode']}｜查詢耗時 {r['elapsed']:.1f} 秒")
        if r.get("incomplete"):
            st.warning("部分來源尚未回應或查無資料，已先顯示可驗證的結果；可選擇「補查完整資料」。")
    if r.get("market") == "ESB":
        st.markdown("[官方興櫃行情](https://www.tpex.org.tw/zh-tw/esb/psb/trading/index.html) · [興櫃月營收資料](https://data.gov.tw/dataset/94025)")
    st.markdown("**首席策略官｜研究決議**")
    if r["veto"]:
        st.warning("⛔ "+r["decision"])
    else:
        st.success("✅ "+r["decision"])
    cols = st.columns(2)
    cols[0].metric("日K收盤", f"{r['price']:.2f}")
    cols[1].metric("區間報酬／風險", f"{r['rr']:.2f}" if r["rr"] is not None else "不適用")
    st.markdown("### 多空證據分類")
    votes=[v for _,v,_ in r["evidence"]]
    categories=["偏多","中性","偏空","資料不足","不適用","市場背景"]
    counts=[sum(v==k for v in votes) if k!="市場背景" else sum(v.startswith("市場背景") for v in votes) for k in categories]
    icons={"偏多":"📈","中性":"☑️","偏空":"📉","資料不足":"⚠️","不適用":"➖","市場背景":"ℹ️"}
    cols=st.columns(3)
    for col,k in zip(cols,["偏多","偏空","資料不足"]):
        col.metric(icons[k]+" "+k,counts[categories.index(k)])
    fig=go.Figure(go.Bar(x=categories,y=counts,marker_color=["#ce4854","#8b939d","#288153","#d5a72c","#777777","#537da7"],text=counts,textposition="auto"))
    fig.update_layout(height=250,margin=dict(l=10,r=10,t=10,b=10),yaxis=dict(title="角色數",dtick=1))
    st.plotly_chart(fig,width="stretch",key="desk_vote_counts")
    st.caption("統計各角色的判讀，不是上漲機率或買賣評分。")
    st.dataframe(pd.DataFrame([{"研究角色":role,"判讀":icons.get(vote,icons["市場背景"])+" "+vote} for role,vote,_ in r["evidence"]]),hide_index=True,width="stretch")
    selected=st.selectbox("篩選證據",["全部"]+categories,key="desk_vote_filter")
    for role,vote,detail in r["evidence"]:
        category="市場背景" if vote.startswith("市場背景") else vote
        if selected!="全部" and selected!=category: continue
        with st.container(border=True):
            st.markdown(f"**{role}｜{icons.get(category,'ℹ️')} {vote}**")
            st.write(detail)
    if selected!="全部" and not counts[categories.index(selected)]:
        st.caption("目前沒有此類證據。")
    st.markdown("**風險管理官｜審查條件**")
    for reason in r["veto"]:
        st.write("・" + reason)
    if not r["veto"]:
        st.caption("初步規則未觸發否決；仍須核對重大消息、財報、流動性與交易成本。")
    st.markdown("**交易助理｜區間參考**")
    st.write(f"過去20日區間低點 {r['support']:.2f}｜高點 {r['resistance']:.2f}")
    st.caption("不含最新一根K線；非買賣指令。報酬／風險以區間高低點及最新收盤計算，未含手續費、稅及跳空。突破區間時不硬套目標價。")
    st.caption("來源：日K依既有Yahoo Finance／證交所／櫃買中心資料；市場指數依既有行情；法人為交易所公開資料；月營收為公開資訊觀測站。")
    if r.get("market") in ("US", "INDEX_US"):
        st.caption("美股行情來源：Yahoo Finance；年度財報使用Yahoo Finance及SEC EDGAR官方資料備援。")
        st.markdown("[SEC EDGAR 公司申報查詢](https://www.sec.gov/edgar/search/)")
    st.caption("營收不是完整財報評估；未實施回測或勝率估計，不代表可獲利。")


def _desk_records():
    st.subheader("研究紀錄")
    st.caption("本次瀏覽工作階段最多20筆；未同步雲端或儲存個資。可下載備份。")
    data = []
    for r in st.session_state.get("desk_history", []):
        data.append({"代號": r["code"], "名稱": r["name"], "日K日期": r["date"],
                     "分析時間": r["created"], "收盤": r["price"], "決議": r["decision"],
                     "報酬風險比": r["rr"], "研究證據": "；".join(f"{role} {vote}：{detail}" for role, vote, detail in r["evidence"]),
                     "否決理由": "；".join(r["veto"])})
    if not data:
        st.info("尚無研究紀錄，請先召開投資會議。")
        return
    table = pd.DataFrame(data)
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("下載研究紀錄 CSV", table.to_csv(index=False).encode("utf-8-sig"),
                       file_name="J-investment-research.csv", mime="text/csv", width="stretch")




# =========================
# J 量化研究引擎 v1.0
# =========================
_JQ_STRATEGIES = {
    "趨勢突破": "收盤突破前20日最高價且高於MA60；有成交量時須達前20日均量1.5倍。",
    "收斂轉強": "布林帶寬低於前60日帶寬中位數的80%，近5日曾收斂；收盤由下向上穿越MA20，MACD柱體連續兩日增加；有量時須至少為前20日均量。",
}

def _jq_features(d, strategy, use_volume):
    c = d["Close"]
    ma20 = c.rolling(20).mean()
    ma60 = c.rolling(60).mean()
    previous_high = d["High"].shift(1).rolling(20).max()
    avgvol = d["Volume"].shift(1).rolling(20).mean()
    ratio = d["Volume"] / avgvol.where(avgvol > 0)
    hist = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    hist = hist - hist.ewm(span=9, adjust=False).mean()
    width = 4 * c.rolling(20).std(ddof=0) / ma20
    squeeze = width < width.shift(1).rolling(60).median() * .8
    if strategy == "趨勢突破":
        checks = {"突破前20日最高價": c > previous_high, "收盤高於MA60": c > ma60}
        if use_volume:
            checks["成交量至少1.5倍"] = ratio >= 1.5
        ready = previous_high.notna() & ma60.notna()
    else:
        checks = {"近5日曾布林收斂": squeeze.rolling(5).max().fillna(0).astype(bool),
                  "收盤向上穿越MA20": (c > ma20) & (c.shift(1) <= ma20.shift(1)),
                  "MACD柱體連續改善": (hist > hist.shift(1)) & (hist.shift(1) > hist.shift(2))}
        if use_volume:
            checks["成交量至少1倍"] = ratio >= 1
        ready = width.shift(1).rolling(60).median().notna() & ma20.shift(1).notna()
    if use_volume:
        ready = ready & ratio.notna()
    signal = pd.DataFrame(checks).all(axis=1) & ready
    return signal, (c < ma20), checks, ready

def _jq_simulate(d, signal, exit_signal, start, end, cost_buy, cost_sell, max_days=20):
    # 1 unit starting equity, fractional position simulation. All signals at close;
    # orders execute only at the next observed session open. No forced final trade.
    cash, shares, entry_idx, entry_cost = 1.0, 0.0, None, None
    pending = None
    rows, trades = [], []
    benchmark_shares = 1.0 / (float(d["Open"].iloc[start]) * (1 + cost_buy))
    for i in range(start, end):
        op, close = float(d["Open"].iloc[i]), float(d["Close"].iloc[i])
        dt = d.index[i].strftime("%Y-%m-%d")
        if pending == "buy" and shares == 0:
            entry_cost = cash
            shares, cash = cash / (op * (1 + cost_buy)), 0.0
            entry_idx, entry_price, entry_date = i, op, dt
        elif pending in ("均線退出", "持有期限") and shares > 0:
            cash = shares * op * (1 - cost_sell)
            trades.append({"進場日期": entry_date, "出場日期": dt, "進場價": entry_price,
                           "出場價": op, "持有交易日": i-entry_idx, "淨報酬%": (cash/entry_cost-1)*100,
                           "出場原因": pending})
            shares, entry_idx, entry_cost = 0.0, None, None
        pending = None
        # Equity marked nightly using hypothetical liquidation value, including sell costs.
        equity = cash + shares * close * (1 - cost_sell)
        rows.append({"日期": d.index[i], "策略": equity, "買入持有": benchmark_shares*close*(1-cost_sell)})
        if shares > 0:
            if bool(exit_signal.iloc[i]):
                pending = "均線退出"
            elif i-entry_idx+1 >= max_days:
                pending = "持有期限"
        elif bool(signal.iloc[i]):
            pending = "buy"
    equity = pd.DataFrame(rows).set_index("日期")
    curve = equity["策略"]
    peak = curve.cummax().clip(lower=1.0)
    dd = curve/peak-1
    rets = [t["淨報酬%"] for t in trades]
    return {"equity":equity, "trades":pd.DataFrame(trades),
            "return": (float(curve.iloc[-1])-1)*100, "benchmark":(float(equity["買入持有"].iloc[-1])-1)*100,
            "drawdown":float(dd.min())*100, "count":len(rets),
            "win":100*sum(x>0 for x in rets)/len(rets) if rets else None,
            "expectancy":sum(rets)/len(rets) if rets else None,
            "open":shares>0, "signals":int(signal.iloc[start:end].sum())}

@st.cache_data(ttl=1800, show_spinner=False)
def _jq_yahoo(ticker, history="3y"):
    try:
        return yf.Ticker(ticker).history(period=history, interval="1d", auto_adjust=True, timeout=8)
    except Exception:
        return pd.DataFrame()


# =========================
# J 量化研究 V2–V6
# =========================
_JQ_VERSION = "JQ-6.0-r1"
_JQ_STRATEGIES.update({
    "多因子共識": "趨勢25、動能20、突破20、波動15、成交量20；加權分數≥75且趨勢、動能成立。",
    "雙策略組合": "趨勢突破或收斂轉強任一成立即列入觀察；兩套規則均須具備足夠資料。",
    "市場自適應": "所屬市場多頭：趨勢突破或多因子共識；盤整：收斂轉強；空頭／市場資料不足：不新建部位。空頭觸發退場。",
})
_JQ_WEIGHTS = {"趨勢":25,"動能":20,"突破":20,"波動":15,"成交量":20}
_JQ_FACTOR_RULES = {"趨勢":"收盤＞MA20＞MA60","動能":"20日報酬＞0且MACD柱改善","突破":"收盤＞前20日最高價",
                    "波動":"ATR14／收盤≤6%（研究假設）","成交量":"當日量≥前20日均量1.2倍"}
_JQ_INDEXES = set(_DESK_INDEXES.values())
_JQ_FORWARD_DAYS = 60

def _jq_normalize(code):
    import re
    code=str(code).strip().upper()
    if code in _JQ_INDEXES:
        return code
    if re.fullmatch(r"[0-9][0-9A-Z]{3,5}(?:\.TW|\.TWO)?",code) or re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}",code):
        return code
    return None

def _jq_tickers(code):
    if code[0].isdigit() and "." not in code:
        return [code+".TW",code+".TWO"]
    return [code]

def _jq_market(ticker):
    if ticker.endswith(".TWO") or ticker=="^TWOII":
        return "^TWOII"
    if ticker.endswith(".TW") or ticker=="^TWII":
        return "^TWII"
    return ticker if ticker in _JQ_INDEXES else "^GSPC"

def _jq_now(ticker):
    return pd.Timestamp.now(tz="Asia/Taipei" if _jq_market(ticker) in ("^TWII","^TWOII") else "America/New_York")

def _jq_fetch_many(codes, seconds=18, history="3y"):
    """One bounded pool/deadline, no nested waits. Retain per-symbol errors."""
    from concurrent.futures import wait
    codes=list(dict.fromkeys(codes))
    tickers=set()
    for code in codes:
        for ticker in _jq_tickers(code):
            tickers.add(ticker)
            tickers.add(_jq_market(ticker))
    # Prioritize requested symbols, then market proxies.
    order=list(dict.fromkeys([t for c in codes for t in _jq_tickers(c)]+sorted(tickers)))
    pool=_desk_workers()
    jobs={t:pool.submit(_jq_yahoo,t,history) for t in order}
    if "^TWOII" in tickers:
        jobs["official_tpex"]=pool.submit(_qe_otc_history,history)
        jobs["official_tpex_legacy"]=pool.submit(_desk_otc_index_history)
    frames={}
    try:
        wait(list(jobs.values()),timeout=seconds)
        for t,f in jobs.items():
            if not f.done():
                continue
            try:
                sym="^TWOII" if t.startswith("official_tpex") else t
                raw_frame=f.result()
                d=_desk_daily(raw_frame,_jq_now(sym),is_index=sym in _JQ_INDEXES)
                d=d[~d.index.duplicated(keep="last")]
                if d.empty:
                    continue
                source=("櫃買中心官方逐月指數日K" if t=="official_tpex" else "櫃買中心官方指數日K" if t=="official_tpex_legacy" else
                        "Yahoo Finance 指數日K" if sym in _JQ_INDEXES else "Yahoo Finance 還原權息日K")
                previous=frames.get(sym)
                # Prefer breadth over a one-day freshness difference for index history.
                if not previous or ((len(d),d.index[-1])>(len(previous[0]),previous[0].index[-1]) if sym in _JQ_INDEXES and abs((d.index[-1]-previous[0].index[-1]).days)<=7 else (d.index[-1],len(d))>(previous[0].index[-1],len(previous[0]))):
                    frames[sym]=(d,source,len(raw_frame),max(0,len(raw_frame)-len(d)))
            except Exception:
                pass
    finally:
        for f in jobs.values():
            if not f.done():
                f.cancel()
    results={}
    for c in codes:
        options=[(t,frames[t]) for t in _jq_tickers(c) if t in frames]
        if not options:
            results[c]={"error":"無有效日K／來源逾時；可能不支援該興櫃或代號。"}
            continue
        # Prefer the most recent valid series; if tied prefer the longer history.
        t,(d,source,raw_count,excluded_count)=max(options,key=lambda z:(z[1][0].index[-1],len(z[1][0])))
        b=_jq_market(t)
        bm=frames.get(b)
        results[c]={"ticker":t,"d":d,"source":source,"benchmark":b,
                    "market":bm[0] if bm else pd.DataFrame(),"market_source":bm[1] if bm else "未取得","raw_rows":raw_count,"excluded_rows":excluded_count}
    return results

def _jq_factors(d,use_volume):
    c=d["Close"]
    ma20=c.rolling(20).mean()
    ma60=c.rolling(60).mean()
    ret=c.pct_change(20,fill_method=None)
    macd=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
    hist=macd-macd.ewm(span=9,adjust=False).mean()
    previous_high=d["High"].shift(1).rolling(20).max()
    true_range=pd.concat([d["High"]-d["Low"],(d["High"]-c.shift(1)).abs(),(d["Low"]-c.shift(1)).abs()],axis=1).max(axis=1)
    atr=true_range.rolling(14).mean()/c
    volume=d["Volume"]/d["Volume"].shift(1).rolling(20).mean().replace(0,float("nan"))
    values={"趨勢":(c>ma20)&(ma20>ma60),"動能":(ret>0)&(hist>hist.shift(1)),
            "突破":c>previous_high,"波動":atr<=.06}
    ready=ma60.notna()&ret.notna()&previous_high.notna()&atr.notna()
    if use_volume:
        values["成交量"]=volume>=1.2
        ready=ready&volume.notna()&(d["Volume"]>0)
    total=sum(_JQ_WEIGHTS[k] for k in values)
    score=sum(v.astype(float)*_JQ_WEIGHTS[k] for k,v in values.items())/total*100
    return score.where(ready),values,ready,{"20日報酬%":ret*100,"ATR%":atr*100,"均量倍數":volume}

def _jq_regimes(d,market):
    # Only use same calendar session. No forward/back fill and no alternate market substitution.
    if market.empty or "Close" not in market:
        return pd.Series("資料不足",index=d.index)
    c=market["Close"]
    m20=c.rolling(20).mean()
    m60=c.rolling(60).mean()
    regime=pd.Series("盤整",index=c.index)
    regime[(c>m60)&(m20>=m60)]="多頭"
    regime[(c<m60)&(m20<m60)]="空頭"
    regime[m60.isna()]="資料不足"
    return regime.reindex(d.index).fillna("資料不足")


# =========================
# Market regularity research: causal stage machine + event study.
# =========================
_JQ_STAGE = "分階段預警"
_JQ_STAGE_VERSION = "JQ-6.1-r1"
_JQ_STAGE_LABELS = {0:"等待蓄勢",1:"蓄勢",2:"動能轉強",3:"提前預警",4:"突破確認"}
_JQ_HORIZONS = (5,10,20)
_JQ_STRATEGIES[_JQ_STAGE] = "依序辨識蓄勢、動能轉強、站回MA20、放量突破；突破確認後次日開盤模擬成交。每階段有期限，不能同日跳關。"

def _jq_stage_conditions(d,use_volume):
    c=d["Close"]
    ma=c.rolling(20).mean()
    width=4*c.rolling(20).std(ddof=0)/ma
    norm=width.shift(1).rolling(60).median()
    vol=d["Volume"]
    avg=vol.shift(1).rolling(20).mean()
    ratio=vol/avg.where(avg>0)
    macd=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
    hist=macd-macd.ewm(span=9,adjust=False).mean()
    level=d["High"].shift(1).rolling(20).max()
    ready=(norm.notna()&ma.shift(1).notna()&level.notna()&ratio.notna()&
           (vol.rolling(20).min()>0)&(vol.shift(1).rolling(20).min()>0))
    if not use_volume:
        ready=pd.Series(False,index=d.index)
    dry=(width<=norm*.8)&(ratio<=.7)
    recovery=(vol.rolling(3).mean()>vol.shift(3).rolling(3).mean())&(vol>vol.shift(1))&(ratio>=.8)
    momentum=(hist<0)&(hist>hist.shift(1))&(hist.shift(1)>hist.shift(2))&(hist.shift(2)>hist.shift(3))&recovery
    reclaim=(c>ma)&(c.shift(1)<=ma.shift(1))
    breakout=(c>level)&(ratio>=1.5)
    return {"ready":ready,"dry":dry&ready,"momentum":momentum&ready,"reclaim":reclaim&ready,
            "breakout":breakout&ready,"level":level,"exit":c<ma}

def _jq_stage_machine(conditions):
    ready=conditions["ready"]
    idx=ready.index
    phase=pd.Series(0,index=idx,dtype=int)
    warning=pd.Series(False,index=idx)
    confirm=pd.Series(False,index=idx)
    # Each event is one cycle. State is computed strictly from observations up to today.
    events=[]
    current=None
    state=0
    for i in range(len(idx)):
        if not bool(ready.iloc[i]):
            current=None
            state=0
            continue
        if current is not None:
            prev=current["s"+str(state)]
            if i-prev>(20 if state==3 else 10):
                current=None
                state=0
        if state==0:
            if bool(conditions["dry"].iloc[i]):
                current={"s1":i,"s2":None,"s3":None,"s4":None,"level":None}
                events.append(current)
                state=1
        elif state==1:
            if bool(conditions["momentum"].iloc[i]):
                current["s2"]=i
                state=2
        elif state==2:
            if bool(conditions["reclaim"].iloc[i]):
                current["s3"]=i
                warning.iloc[i]=True
                state=3
        elif state==3:
            if bool(conditions["breakout"].iloc[i]):
                current["s4"]=i
                current["level"]=float(conditions["level"].iloc[i])
                confirm.iloc[i]=True
                phase.iloc[i]=4
                current=None
                state=0
                continue
        phase.iloc[i]=state
    return {"phase":phase,"warning":warning,"confirm":confirm,"events":events,**conditions}

def _jq_stages(d,use_volume):
    return _jq_stage_machine(_jq_stage_conditions(d,use_volume))

def _jq_nonoverlap(indices,spacing=20):
    chosen=[]
    for i in indices:
        if not chosen or i-chosen[-1]>spacing:
            chosen.append(i)
    return chosen

def _jq_wilson(k,n):
    if not n:
        return None,None
    p=k/n
    z=1.95996398454
    den=1+z*z/n
    center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0,center-half)*100,min(1,center+half)*100

def _jq_stage_outcomes(d,stage,regimes,start,end,buy,sell,anchors,h):
    """No outcome may cross a partition boundary; missing data are excluded, not losses."""
    result=[]
    ready=stage["ready"]
    for i in anchors:
        if i<start or i+h>=end or not bool(ready.iloc[i:i+h+1].all()):
            continue
        op=float(d["Open"].iloc[i+1])
        close=float(d["Close"].iloc[i+h])
        if not (op>0 and close>0):
            continue
        hit=stage["breakout"].iloc[i+1:i+h+1]
        leads=[j+1 for j,v in enumerate(hit.tolist()) if v]
        result.append({"事件日":d.index[i].strftime("%Y-%m-%d"),"觀察期":h,
                       "首次突破天數":leads[0] if leads else None,"有突破":bool(leads),
                       "期末日":d.index[i+h].strftime("%Y-%m-%d"),
                       "市場環境":str(regimes.iloc[i]),
                       "期末淨報酬%":(close*(1-sell/100)/(op*(1+buy/100))-1)*100})
    return result

def _jq_stage_stats(events,baseline,h,regime=None):
    e=[x for x in events if regime is None or x["市場環境"]==regime]
    b=[x for x in baseline if regime is None or x["市場環境"]==regime]
    n,k=len(e),sum(x["有突破"] for x in e)
    bn,bk=len(b),sum(x["有突破"] for x in b)
    lo,hi=_jq_wilson(k,n)
    rate=k/n*100 if n else None
    base=bk/bn*100 if bn else None
    profits=[x["期末淨報酬%"] for x in e]
    lead=[x["首次突破天數"] for x in e if x["有突破"]]
    val=lambda x:round(float(x),2) if x is not None else None
    return {"觀察期":h,"有效預警數":n,"突破數":k,"突破率%":val(rate),
            "95%區間下限%":val(lo),"95%區間上限%":val(hi),"基準樣本":bn,"基準突破數":bk,"基準突破率%":val(base),
            "相差百分點":val(rate-base) if rate is not None and base is not None else None,
            "成功案例中位提前日":val(pd.Series(lead,dtype=float).median()) if lead else None,
            "平均淨報酬%":val(sum(profits)/n) if n else None,"中位淨報酬%":val(pd.Series(profits,dtype=float).median()) if profits else None,
            "正報酬率%":val(100*sum(p>0 for p in profits)/n) if n else None}

def _jq_stage_partition(d,stage,regimes,start,end,buy,sell):
    warnings=[i for i in range(start,end) if bool(stage["warning"].iloc[i])]
    selected=_jq_nonoverlap(warnings,20)
    # Unconditional baseline: choose every 21st eligible day, using no future outcome
    # to select anchors; compare only mature, valid windows of the identical horizon.
    baseline=_jq_nonoverlap([i for i in range(start,end) if bool(stage["ready"].iloc[i])],20)
    rows,details,baselines=[],[],[]
    for h in _JQ_HORIZONS:
        e=_jq_stage_outcomes(d,stage,regimes,start,end,buy,sell,selected,h)
        b=_jq_stage_outcomes(d,stage,regimes,start,end,buy,sell,baseline,h)
        rows.append(_jq_stage_stats(e,b,h))
        details.extend(e)
        baselines.extend(b)
    # Minimize overlap for the separate false-breakout study (5 follow-up sessions).
    confirmed=[x for x in stage["events"] if x["s4"] is not None and start<=x["s4"]<end]
    lookup={x["s4"]:x for x in confirmed}
    failures=[]
    for i in _jq_nonoverlap(sorted(lookup),5):
        if i+5>=end or not bool(stage["ready"].iloc[i:i+6].all()):
            continue
        event=lookup[i]; level=event["level"]
        fail=bool((d["Close"].iloc[i+1:i+6]<level).any())
        failures.append({"突破日":d.index[i].strftime("%Y-%m-%d"),"突破參考價":level,"5日內跌回突破價下方":fail})
    stage_counts=[sum(x["s"+str(j)] is not None and start<=x["s"+str(j)]<end for x in stage["events"]) for j in (1,2,3,4)]
    by_regime=[{"市場環境":r,**_jq_stage_stats([x for x in details if x["觀察期"]==20],
                      [x for x in baselines if x["觀察期"]==20],20,r)} for r in ("多頭","盤整","空頭","資料不足")]
    return {"start":start,"end":end,"stats":rows,"details":details,"baseline":baselines,"false":failures,
            "counts":stage_counts,"warnings":len(warnings),"selected":len(selected),
            "coverage":float(stage["ready"].iloc[start:end].mean()),"regimes":by_regime}

def _jq_regularity(item,buy,sell):
    d=item["d"]
    stage=_jq_stages(d,True)
    regimes=_jq_regimes(d,item["market"])
    start=80
    cut=start+int((len(d)-start)*.6)
    first=_jq_stage_partition(d,stage,regimes,start,cut,buy,sell)
    second=_jq_stage_partition(d,stage,regimes,cut,len(d),buy,sell)
    # Fixed rule forward windows, no re-fitting, disjoint validation windows.
    # Every window censors future outcomes crossing into the next.
    windows=[]
    for a in range(cut,len(d),63):
        b=min(len(d),a+63)
        p=_jq_stage_partition(d,stage,regimes,a,b,buy,sell)
        p["partial"]=(b-a)<63
        windows.append(p)
    return {"item":item,"stage":stage,"regimes":regimes,"first":first,"second":second,"windows":windows}

def _jq_regular_status(p):
    row=p["stats"][-1]
    n,bn=row["有效預警數"],row["基準樣本"]
    if p["coverage"]<.85:
        return "資料不足"
    if n<20 or bn<20:
        return "證據不足（樣本少）"
    if row["相差百分點"] is None or row["相差百分點"]<=0 or row["平均淨報酬%"] is None or row["平均淨報酬%"]<=0:
        return "未見正向優勢"
    return "初步正向差異（仍待前瞻驗證）"

def _jq_regular_render_result(r):
    item=r["item"]
    d=item["d"]
    _jq_source_caption(item)
    stage=r["stage"]
    if not stage["ready"].iloc[-1]:
        st.warning("最新資料不足，不能確認階段。")
    else:
        st.metric("最新階段",_JQ_STAGE_LABELS[int(stage["phase"].iloc[-1])])
    for label,p in [("研究期",r["first"]),("時間切分驗證期",r["second"])]:
        st.markdown(f"**{label}｜{d.index[p['start']]:%Y-%m-%d} 至 {d.index[p['end']-1]:%Y-%m-%d}**")
        counts=p["counts"]
        st.caption(f"階段事件：蓄勢 {counts[0]} 次、動能轉強 {counts[1]} 次、預警 {counts[2]} 次、確認 {counts[3]} 次。跨期啟動的階段可能分屬不同區間；非轉換率。")
        st.caption(f"預警 {p['warnings']} 次，20日間隔去重後 {p['selected']} 次；條件可計算覆蓋 {p['coverage']:.1%}。")
        st.dataframe(pd.DataFrame(p["stats"]),hide_index=True,width="stretch")
        valid=len(p["false"])
        failed=sum(x["5日內跌回突破價下方"] for x in p["false"])
        cols=st.columns(2)
        cols[0].metric("5日假突破比例",f"{failed/valid:.1%}" if valid else "無成熟樣本")
        cols[1].metric("假突破統計樣本",f"{failed}/{valid}")
        st.caption("假突破定義：放量突破確認後5個有效交易日內任一收盤低於當日突破參考價；去重間隔5日。")
        st.warning(_jq_regular_status(p))
    st.markdown("**驗證期｜逐窗檢驗（63交易日固定窗）**")
    window_rows=[]
    for p in r["windows"]:
        row=p["stats"][-1]
        window_rows.append({"起日":d.index[p["start"]].strftime("%Y-%m-%d"),
             "迄日":d.index[p["end"]-1].strftime("%Y-%m-%d"),"交易日":p["end"]-p["start"],
             "窗口":"未滿63日" if p["partial"] else "完整",**row,"判讀":_jq_regular_status(p)})
    st.dataframe(pd.DataFrame(window_rows),hide_index=True,width="stretch")
    st.caption("固定條件逐窗驗證；不重新最佳化，不把跨窗尚未成熟的結果算入，也不是獨立未來實驗。")
    st.markdown("**驗證期｜依市場環境拆分（20日）**")
    st.dataframe(pd.DataFrame(r["second"]["regimes"]),hide_index=True,width="stretch")
    details=r["first"]["details"]+r["second"]["details"]
    if details:
        e=pd.DataFrame([{"階段區間":label,**row} for label,p in [("研究",r["first"]),("驗證",r["second"])] for row in p["details"]])
        st.download_button("下載預警事件統計 CSV",e.to_csv(index=False).encode("utf-8-sig"),"J-regularity-events.csv","text/csv",key="jq_reg_events")
    if r["first"]["false"] or r["second"]["false"]:
        f=pd.DataFrame([{"階段區間":label,**row} for label,p in [("研究",r["first"]),("驗證",r["second"])] for row in p["false"]])
        st.download_button("下載假突破事件 CSV",f.to_csv(index=False).encode("utf-8-sig"),"J-regularity-false.csv","text/csv",key="jq_reg_false")
    with st.expander("最近階段事件（原始日期）"):
        table=[]
        for x in reversed(stage["events"][-20:]):
            table.append({label:d.index[x["s"+str(j)]].strftime("%Y-%m-%d") if x["s"+str(j)] is not None else "—"
                         for j,label in enumerate(["蓄勢","動能","預警","確認"],1)})
        if table:
            st.dataframe(pd.DataFrame(table),hide_index=True,width="stretch")
        else:
            st.info("尚未觀察到蓄勢事件。")

def _jq_regularity_page():
    st.subheader("規律性與驗證")
    st.caption("檢驗先蓄勢、再轉強、再預警、再突破的順序；5年還原日K（依實際可取得範圍）。不把事件頻率當成勝率。")
    with st.expander("固定分階段規則",expanded=True):
        st.write("1. 蓄勢：布林20日帶寬≤前60日中位數80%，成交量≤前20日均量70%。")
        st.write("2. 動能：10個有效交易日內，MACD負柱連續3次縮短，近3日均量高於此前3日均量，當日量增加且≥前20日均量80%。")
        st.write("3. 預警：再10個有效交易日內，收盤由下向上穿越MA20。")
        st.write("4. 確認：再20個有效交易日內，收盤突破此前20日最高價，當日量≥前20日均量1.5倍。")
        st.caption("一次只推進一階段，超過期限或量價不完整重置；沒有成交量的指數不使用此模型。全部門檻為待驗證假設。")
    raw=st.text_area("研究標的（1至10個，逗號或空白分隔）",value="2330,6140,6814,0050,AAPL,NVDA",key="jq_reg_symbols")
    buy,sell=_jq_costs("jq_reg")
    st.caption("預警事件報酬以次有效日開盤至第5/10/20日收盤估值並扣假設成本，不是實際下單或持續策略績效。")
    import re
    tokens=list(dict.fromkeys(x.upper() for x in re.split(r"[,，\s]+",raw.strip()) if x))
    valid=[_jq_normalize(x) for x in tokens]
    cfg=(tuple(tokens),buy,sell)
    if st.button("執行規律驗證",type="primary",width="stretch",key="jq_reg_run"):
        st.session_state.pop("jq_reg_result",None)
        if not valid or len(valid)>10 or any(x is None for x in valid):
            st.warning("請輸入1至10個有效代號。")
        else:
            with st.spinner("平行取得5年行情，等待上限約25秒，接著逐日檢驗規律…"):
                items=_jq_fetch_many(valid,25,history="5y")
                reports,rows={},[]
                for c,item in items.items():
                    error=_jq_quality(item)
                    if not error and item["ticker"] in _JQ_INDEXES:
                        error="指數無可靠成交量，不適用量價序列。"
                    if error:
                        rows.append({"輸入":c,"代號":item.get("ticker","—"),"判讀":error})
                        continue
                    rr=_jq_regularity(item,buy,sell)
                    reports[c]=rr
                    p=rr["second"]
                    rows.append({"輸入":c,"代號":item["ticker"],"日K截止":item["d"].index[-1].strftime("%Y-%m-%d"),
                                 "有效日K":len(item["d"]),**p["stats"][-1],"判讀":_jq_regular_status(p)})
                st.session_state["jq_reg_result"]={"config":cfg,"rows":rows,"reports":reports}
    r=st.session_state.get("jq_reg_result")
    if not r or r["config"]!=cfg:
        return
    st.markdown("**跨標的驗證期摘要｜20日**")
    st.caption(f"取得可研究行情 {len(r['reports'])}/{len(r['rows'])}。不合併不同股票的重疊或相關樣本。")
    table=pd.DataFrame(r["rows"])
    st.dataframe(table,hide_index=True,width="stretch")
    st.download_button("下載跨標的驗證摘要 CSV",table.to_csv(index=False).encode("utf-8-sig"),"J-regularity-summary.csv","text/csv",key="jq_reg_summary")
    st.caption("前80日暖機，餘下60%研究、40%時間切分驗證。每區間預警相距至少21個觀察日；基準為同區間每21個有效觀察日的固定間隔抽樣。各期間只計入成熟且完整的事件；零樣本以空值呈現。Wilson 95%區間僅描述突破率不確定性，非因果或顯著性檢定。")
    if r["reports"]:
        chosen=st.selectbox("查看個別標的",list(r["reports"]),key="jq_reg_detail")
        _jq_regular_render_result(r["reports"][chosen])
    st.warning("未控制倖存偏差、個股選擇偏差及市場相關性；至少20個預警及20個基準樣本才初步判讀，仍需未來固定條件驗證。不可用反覆調參挑選的結果宣稱有效。")


def _jq_setup(d,market,use_volume):
    score,factors,factor_ready,stats=_jq_factors(d,use_volume)
    regime=_jq_regimes(d,market)
    b,exit_signal,b_checks,b_ready=_jq_features(d,"趨勢突破",use_volume)
    s,_,s_checks,s_ready=_jq_features(d,"收斂轉強",use_volume)
    # A zero-volume observed bar cannot produce a volume strategy entry.
    if use_volume:
        b_ready=b_ready&(d["Volume"]>0)
        s_ready=s_ready&(d["Volume"]>0)
        b=b&b_ready
        s=s&s_ready
    consensus=factor_ready&(score>=75)&factors["趨勢"]&factors["動能"]
    union=(b|s)&b_ready&s_ready
    dynamic_ready=((regime=="多頭")&b_ready&factor_ready)|((regime=="盤整")&s_ready)|(regime=="空頭")
    adaptive=dynamic_ready&(((regime=="多頭")&(b|consensus))|((regime=="盤整")&s))
    stage=_jq_stages(d,use_volume)
    rules={
      _JQ_STAGE:(stage["confirm"],stage["exit"],stage["ready"],{"蓄勢／動能／預警流程已完成":stage["phase"]>=3,"放量突破確認":stage["confirm"]}),
      "趨勢突破":(b,exit_signal,b_ready,b_checks),
      "收斂轉強":(s,exit_signal,s_ready,s_checks),
      "多因子共識":(consensus,exit_signal,factor_ready,{"分數≥75":score>=75,"趨勢":factors["趨勢"],"動能":factors["動能"]}),
      "雙策略組合":(union,exit_signal,b_ready&s_ready,{"趨勢突破":b,"收斂轉強":s,"任一規則":union}),
      "市場自適應":(adaptive,exit_signal|(regime=="空頭"),dynamic_ready,
                    {"多頭策略符合":(regime=="多頭")&(b|consensus),"盤整策略符合":(regime=="盤整")&s,"市場資料可用":regime!="資料不足"}),
    }
    return {"score":score,"factors":factors,"factor_ready":factor_ready,"stats":stats,"regime":regime,"rules":rules,"stage":stage}

def _jq_quality(item):
    if "error" in item:
        return item["error"]
    d=item["d"]
    if len(d)<210:
        return f"有效日K僅{len(d)}根，至少需210根。"
    if item["ticker"] not in _JQ_INDEXES and (d["Volume"]>0).mean()<.9:
        return "有效成交量覆蓋不足90%。"
    return None

def _jq_eval(item,strategy,buy,sell):
    d=item["d"]
    setup=_jq_setup(d,item["market"],item["ticker"] not in _JQ_INDEXES)
    signal,ex,ready,checks=setup["rules"][strategy]
    start=80
    cut=start+int((len(d)-start)*.6)
    segments=[_jq_simulate(d,signal,ex,a,b,buy/100,sell/100) for a,b in [(start,cut),(cut,len(d))]]
    cover=float(ready.iloc[cut:].mean())
    return {"item":item,"strategy":strategy,"buy":buy,"sell":sell,"setup":setup,"parts":segments,"cut":cut,"cover":cover}

def _jq_gate(p,cover,forward=False,days=0):
    if cover<.85:
        return "資料不足","規則可計算覆蓋低於85%。"
    if p["drawdown"]<=-20:
        return "暫停候選","最大回撤達20%暫停研究門檻。"
    if forward and days<_JQ_FORWARD_DAYS:
        return "追蹤中",f"尚未滿{_JQ_FORWARD_DAYS}個後續有效交易日。"
    minimum=5 if forward else 10
    if p["count"]<minimum:
        return "證據不足",f"已平倉少於{minimum}筆。"
    if p["return"]<=0 or p["expectancy"] is None or p["expectancy"]<=0:
        return "暫停候選","淨報酬或每筆平均淨報酬未達正值。"
    return "初步觀察","初步門檻符合；仍未證明規律有效。"

def _jq_fmt(x):
    return "—" if x is None or pd.isna(x) else f"{x:.2f}%"

def _jq_summary(p):
    return {"策略報酬%":round(p["return"],2),"同標的持有%":round(p["benchmark"],2),
            "最大回撤%":round(p["drawdown"],2),"平倉筆數":p["count"],
            "勝率%":None if p["win"] is None else round(p["win"],2),
            "每筆平均%":None if p["expectancy"] is None else round(p["expectancy"],2)}

def _jq_show_perf(p,title,key):
    eq=p["equity"]
    st.markdown(f"**{title}｜{eq.index[0]:%Y-%m-%d} 至 {eq.index[-1]:%Y-%m-%d}**")
    for pairs in [[("策略淨報酬",_jq_fmt(p["return"])),("同標的買入持有",_jq_fmt(p["benchmark"]))],
                  [("最大回撤",_jq_fmt(p["drawdown"])),("已平倉",p["count"])],
                  [("已平倉勝率",_jq_fmt(p["win"])),("每筆平均淨報酬",_jq_fmt(p["expectancy"]))]]:
        cols=st.columns(2)
        for col,(label,val) in zip(cols,pairs):
            col.metric(label,val)
    st.caption(f"符合訊號 {p['signals']} 日｜期末{'有' if p['open'] else '無'}未平倉。")
    st.line_chart((eq-1)*100,width="stretch",y_label="累計報酬 %")
    if p["count"]:
        st.dataframe(p["trades"],hide_index=True,width="stretch")
        st.download_button(title+"交易紀錄 CSV",p["trades"].to_csv(index=False).encode("utf-8-sig"),
                           file_name=key+".csv",mime="text/csv",key=key)

def _jq_costs(prefix):
    a,b=st.columns(2)
    buy=a.number_input("買進總成本（%）",0.0,5.0,0.2,.05,key=prefix+"_buy")
    sell=b.number_input("賣出總成本（%）",0.0,5.0,0.5,.05,key=prefix+"_sell")
    return float(buy),float(sell)

def _jq_research_input(prefix):
    target=st.selectbox("研究對象",["個股／ETF"]+list(_DESK_INDEXES),key=prefix+"_target")
    if target=="個股／ETF":
        return _jq_normalize(st.text_input("股票代號",value=st.session_state.get("stock_code","2330"),key=prefix+"_code"))
    return _DESK_INDEXES[target]

def _jq_source_caption(item):
    d=item["d"]
    st.caption(f"{item['ticker']}｜{item['source']}｜{len(d)}根日K｜截至 {d.index[-1]:%Y-%m-%d}")
    market=item["market"]
    st.caption(f"市場基準 {item['benchmark']}｜{item['market_source']}"+
               (f"｜截至 {market.index[-1]:%Y-%m-%d}" if not market.empty else "｜資料不足"))
    if item["ticker"] in _JQ_INDEXES:
        st.caption("指數只作研究，不是可直接交易商品；因子不使用成交量、其餘權重等比例正規化。")

def _jq_show_factors(result):
    setup=result["setup"]
    score=setup["score"].iloc[-1]
    st.markdown("**多因子證據**")
    cols=st.columns(2)
    cols[0].metric("加權分數",f"{score:.1f}/100" if pd.notna(score) else "資料不足")
    cols[1].metric("市場環境",setup["regime"].iloc[-1])
    table=[]
    for k,v in setup["factors"].items():
        table.append({"因子":k,"權重":_JQ_WEIGHTS[k],"判斷": "符合" if bool(v.iloc[-1]) else "未符合","規則":_JQ_FACTOR_RULES[k]})
    if pd.isna(score):
        st.warning("因子資料不完整，下表單項不代表多因子分數有效。")
    st.dataframe(pd.DataFrame(table),hide_index=True,width="stretch")
    st.caption("市場多頭＝指數收盤＞MA60且MA20≥MA60；空頭＝收盤＜MA60且MA20＜MA60；其餘盤整。不同日期不硬對齊。")
    signal,_,ready,checks=setup["rules"][result["strategy"]]
    st.markdown("**最新策略條件**")
    if result["strategy"]==_JQ_STAGE and ready.iloc[-1]:
        st.write("目前階段："+_JQ_STAGE_LABELS[int(setup["stage"]["phase"].iloc[-1])])
    for name,series in checks.items():
        st.write(("✅ " if bool(series.iloc[-1]) else "⬜ ")+name)
    if not ready.iloc[-1]:
        st.warning("規則資料不足。")
    else:
        st.info("符合觀察條件，不代表可交易。" if signal.iloc[-1] else "尚未符合觀察條件。")

def _jq_single():
    code=_jq_research_input("jq6")
    strategy=st.radio("研究策略",list(_JQ_STRATEGIES),key="jq6_strategy")
    st.write(_JQ_STRATEGIES[strategy])
    with st.expander("交易邏輯與成本",expanded=False):
        st.write("收盤訊號、下一有效交易日開盤成交；單一全額多頭部位，跌破MA20或持有20日後次日退出；自適應空頭亦退出。資料不足不開新倉（固定策略依各自資料條件）。")
        st.write("前80日暖機；其後60%研究、40%時間切分驗證，各自空倉開始。成本是假設，需自行調整。")
        buy,sell=_jq_costs("jq6")
    cfg=(code,strategy,buy,sell)
    if st.button("執行量化回測",type="primary",width="stretch",key="jq6_run"):
        st.session_state.pop("jq6_result",None)
        if not code:
            st.warning("請輸入有效代號。")
        else:
            with st.spinner("平行查詢行情與市場基準，資料等待約18秒上限…"):
                item=_jq_fetch_many([code])[code]
                error=_jq_quality(item)
                if error:
                    st.warning(error)
                else:
                    r=_jq_eval(item,strategy,buy,sell)
                    r["config"]=cfg
                    st.session_state["jq6_result"]=r
    r=st.session_state.get("jq6_result")
    if not r or r.get("config")!=cfg:
        return
    _jq_source_caption(r["item"])
    _jq_show_factors(r)
    test=r["parts"][1]
    gate,why=_jq_gate(test,r["cover"])
    st.markdown("**風控審查**")
    st.warning(gate+"｜"+why)
    st.caption(f"驗證期規則可計算覆蓋 {r['cover']:.1%}；市場自適應需要所屬市場日K。")
    for i,p in enumerate(r["parts"]):
        _jq_show_perf(p,"研究期" if i==0 else "時間切分驗證期",f"jq6-part-{i}")
    st.markdown("**所有固定策略對照｜同一驗證期**")
    comparisons=[]
    for s in _JQ_STRATEGIES:
        rr=r if s==strategy else _jq_eval(r["item"],s,buy,sell)
        pp=rr["parts"][1]
        status,_=_jq_gate(pp,rr["cover"])
        comparisons.append({"策略":s,**_jq_summary(pp),"資料覆蓋%":round(rr["cover"]*100,1),"審查":status})
    st.dataframe(pd.DataFrame(comparisons),hide_index=True,width="stretch")
    st.caption("此對照不可用來反覆挑最高報酬並宣稱樣本外驗證成功；須再做獨立前瞻實驗。")

def _jq_scan():
    st.subheader("跨市場量化雷達")
    st.caption("每輪最多10個自選標的，台股、ETF、美股、指數；非全市場掃描。不同市場交易日時點與因子版本不同，不把分數當成預測獲利率。")
    default="2330,6140,6814,0050,AAPL,NVDA,MSFT,^TWII,^TWOII,^GSPC"
    raw=st.text_area("觀察名單（逗號、空白或換行分隔）",value=default,key="jq_scan_list")
    strategy=st.selectbox("掃描策略",list(_JQ_STRATEGIES),index=4,key="jq_scan_strategy")
    import re
    tokens=list(dict.fromkeys(x.upper() for x in re.split(r"[,，\s]+",raw.strip()) if x))
    invalid=[x for x in tokens if not _jq_normalize(x)]
    valid=[_jq_normalize(x) for x in tokens if _jq_normalize(x)]
    cfg=(tuple(tokens),strategy)
    if st.button("掃描觀察名單",type="primary",width="stretch",key="jq_scan_run"):
        st.session_state.pop("jq_scan_result",None)
        if invalid or not valid or len(valid)>10:
            st.warning("請輸入1至10個有效代號。"+("無效："+", ".join(invalid) if invalid else ""))
        else:
            with st.spinner("各市場平行查詢，等待上限約22秒…"):
                found=_jq_fetch_many(valid,22)
                rows=[]
                for code,item in found.items():
                    error=_jq_quality(item)
                    if error:
                        rows.append({"輸入":code,"解析代號":item.get("ticker","—"),"狀態":"資料不足","說明":error})
                        continue
                    setup=_jq_setup(item["d"],item["market"],item["ticker"] not in _JQ_INDEXES)
                    sig,_,ready,_=setup["rules"][strategy]
                    score=setup["score"].iloc[-1]
                    rows.append({"輸入":code,"解析代號":item["ticker"],"日K日期":item["d"].index[-1].strftime("%Y-%m-%d"),
                                 "因子分數":round(float(score),1) if pd.notna(score) else None,
                                 "市場":item["benchmark"],"環境":setup["regime"].iloc[-1],
                                 "狀態":"資料不足" if not ready.iloc[-1] else ("符合觀察" if sig.iloc[-1] else ("提前預警" if strategy==_JQ_STAGE and setup["stage"]["phase"].iloc[-1]==3 else "未符合")),
                                 "說明":item["source"]})
                st.session_state["jq_scan_result"]={"config":cfg,"rows":rows,"at":pd.Timestamp.now(tz="Asia/Taipei").isoformat()}
    r=st.session_state.get("jq_scan_result")
    if not r or r["config"]!=cfg:
        return
    df=pd.DataFrame(r["rows"])
    usable=sum(x["狀態"]!="資料不足" for x in r["rows"])
    hits=sum(x["狀態"]=="符合觀察" for x in r["rows"])
    warnings=sum(x["狀態"]=="提前預警" for x in r["rows"])
    st.caption(f"掃描時間 {r['at']}｜可判讀 {usable}/{len(df)}｜符合觀察 {hits}｜提前預警 {warnings}｜其餘保留缺漏結果")
    if "因子分數" in df:
        df=df.sort_values("因子分數",ascending=False,na_position="last")
    st.dataframe(df,hide_index=True,width="stretch")
    st.download_button("下載掃描結果",df.to_csv(index=False).encode("utf-8-sig"),"J-quant-scan.csv","text/csv",key="jq_scan_dl")

def _jq_make_plan(r):
    item=r["item"]
    # Register time is a market-local calendar date. Never evaluate the registration day
    # (even if its close has not happened), or any earlier bars.
    now=_jq_now(item["ticker"])
    anchor=max(now.date(),item["d"].index[-1].date())
    return {"version":_JQ_STAGE_VERSION if r["strategy"]==_JQ_STAGE else _JQ_VERSION,"ticker":item["ticker"],"strategy":r["strategy"],
            "buy":r["buy"],"sell":r["sell"],"registered":now.isoformat(),
            "anchor":anchor.isoformat(),"signal_date":item["d"].index[-1].date().isoformat()}

def _jq_valid_plan(p):
    if not isinstance(p,dict) or p.get("strategy") not in _JQ_STRATEGIES or p.get("version")!=(_JQ_STAGE_VERSION if p.get("strategy")==_JQ_STAGE else _JQ_VERSION):
        return None
    try:
        t=_jq_normalize(p["ticker"])
        if not t or (t[0].isdigit() and "." not in t):
            return None
        a=pd.Timestamp(p["anchor"])
        reg=pd.Timestamp(p["registered"])
        sd=pd.Timestamp(p["signal_date"])
        if a.tz is not None or sd.tz is not None or reg.tz is None or a!=a.normalize() or sd!=sd.normalize():
            return None
        local_reg=reg.tz_convert(_jq_now(t).tz)
        if a.date()<local_reg.date() or a.date()>_jq_now(t).date() or sd>a or reg>pd.Timestamp.now(tz="UTC"):
            return None
        buy,sell=float(p["buy"]),float(p["sell"])
        if not(math.isfinite(buy) and math.isfinite(sell) and 0<=buy<=5 and 0<=sell<=5):
            return None
        return {"version":p["version"],"ticker":t,"strategy":p["strategy"],"buy":buy,"sell":sell,
                "registered":reg.isoformat(),"anchor":a.date().isoformat(),"signal_date":sd.date().isoformat()}
    except Exception:
        return None

def _jq_forward_eval(item,plan):
    if "error" in item or item["ticker"]!=plan["ticker"]:
        return None,"資料不足或行情代號不一致。"
    d=item["d"]
    anchor=pd.Timestamp(plan["anchor"])
    # At least 80 prior observations are required and the anchor must still be covered.
    start=int(d.index.searchsorted(anchor,side="right"))
    if start<80:
        return None,"原始暖機範圍已不完整，無法可靠重建。"
    end=min(len(d),start+_JQ_FORWARD_DAYS)
    n=end-start
    if n<=0:
        return None,"等待登記日之後的新交易日。"
    setup=_jq_setup(d,item["market"],item["ticker"] not in _JQ_INDEXES)
    signal,exit_signal,ready,_=setup["rules"][plan["strategy"]]
    p=_jq_simulate(d,signal,exit_signal,start,end,plan["buy"]/100,plan["sell"]/100)
    cover=float(ready.iloc[start:end].mean())
    gate,why=_jq_gate(p,cover,True,n)
    return {"p":p,"days":n,"cover":cover,"gate":gate,"why":why,
            "asof":d.index[end-1].strftime("%Y-%m-%d")} ,None

def _jq_forward():
    st.subheader("前瞻模擬與策略審查")
    st.caption("先鎖定標的、策略、成本與登記日期，從登記日後第一根有效日K開始研究訊號，再下一日模擬成交。每份實驗固定60個後續有效交易日；不是實際投資。")
    plans=st.session_state.setdefault("jq_plans",[])
    r=st.session_state.get("jq6_result")
    if r:
        st.write(f"最近單股研究：{r['item']['ticker']}｜{r['strategy']}｜成本 {r['buy']:.2f}% / {r['sell']:.2f}%")
        if st.button("登記這項前瞻實驗",width="stretch",type="primary",key="jq_forward_register"):
            p=_jq_make_plan(r)
            signature=lambda x:(x["ticker"],x["strategy"],x["buy"],x["sell"],x["anchor"])
            if any(signature(x)==signature(p) for x in plans):
                st.info("相同條件今日已登記。")
            elif len(plans)>=20:
                st.warning("本工作階段最多20份；可先匯出並在新工作階段保存。")
            else:
                plans.append(p)
                st.session_state.pop("jq_forward_results",None)
                st.success("實驗已鎖定，等待新交易日；不回填歷史交易。")
    else:
        st.info("先在「單股策略」執行回測，再到此登記。")
    st.caption("登記保留在目前瀏覽工作階段；重新連線可能消失。請下載 JSON 備份，日後匯入。外部匯入檔的登記時間不具防竄改保證。")
    if plans:
        st.dataframe(pd.DataFrame(plans).rename(columns={"ticker":"代號","strategy":"策略","anchor":"登記截止日","registered":"登記時間","buy":"買成本%","sell":"賣成本%"}),hide_index=True,width="stretch")
        st.download_button("下載實驗登記 JSON",json.dumps(plans,ensure_ascii=False,indent=2),"J-quant-forward.json","application/json",key="jq_forward_backup")
    upload=st.file_uploader("匯入實驗登記 JSON",type=["json"],key="jq_forward_upload")
    if upload is not None and st.button("讀取並合併登記",key="jq_forward_import"):
        try:
            if upload.size>100000:
                raise ValueError()
            data=json.loads(upload.getvalue())
            if not isinstance(data,list) or len(data)>20:
                raise ValueError()
            parsed=[_jq_valid_plan(p) for p in data]
            if any(p is None for p in parsed):
                raise ValueError()
            additions=[p for p in parsed if p not in plans]
            unique=[]
            for p in additions:
                if p not in unique:
                    unique.append(p)
            if len(plans)+len(unique)>20:
                raise ValueError()
            plans.extend(unique)
            st.session_state.pop("jq_forward_results",None)
            st.success(f"匯入 {len(unique)} 份登記（未驗證檔案歷史）。")
        except Exception:
            st.warning("檔案格式、版本、日期或筆數不符；未匯入。")
    if not plans:
        return
    if st.button("更新前瞻結果",width="stretch",key="jq_forward_refresh"):
        # At most ten distinct tickers per update; other registered plans are retained.
        tickers=list(dict.fromkeys(p["ticker"] for p in plans))
        if len(tickers)>10:
            offset=int(st.session_state.get("jq_forward_offset",0)) % len(tickers)
            batch=tickers[offset:offset+10]
            st.session_state["jq_forward_offset"]=(offset+len(batch)) % len(tickers)
            st.caption(f"本輪更新 {len(batch)}/{len(tickers)} 個不同標的，下次更新其餘標的。")
        else:
            batch=tickers
        with st.spinner("查詢登記後的已確認行情…"):
            found=_jq_fetch_many(batch,22)
            results=st.session_state.setdefault("jq_forward_results",{})
            for i,p in enumerate(plans):
                if p["ticker"] in found:
                    ev,error=_jq_forward_eval(found[p["ticker"]],p)
                    results[i]=(ev,error)
    results=st.session_state.get("jq_forward_results",{})
    summary=[]
    for i,p in enumerate(plans):
        ev,error=results.get(i,(None,"待更新"))
        row={"代號":p["ticker"],"策略":p["strategy"],"登記截止":p["anchor"]}
        if ev:
            row.update({"追蹤日":ev["days"],"截止":ev["asof"],"審查":ev["gate"],"證據":ev["why"],**_jq_summary(ev["p"])})
        else:
            row.update({"審查":"等待／資料不足","證據":error})
        summary.append(row)
    st.dataframe(pd.DataFrame(summary),hide_index=True,width="stretch")
    st.download_button("下載前瞻研究結果 CSV",pd.DataFrame(summary).to_csv(index=False).encode("utf-8-sig"),"J-quant-forward-results.csv","text/csv",key="jq_forward_csv")
    st.caption("暫停候選：回撤達20%，或滿期且至少5次平倉後報酬／平均報酬非正；資料不足則不得通過。標記針對該實驗，非全市場永久淘汰。需要手動更新，沒有背景排程。")

def _jq_roles(r,plans,forward_results):
    item=r["item"]
    s=r["setup"]
    p=r["parts"][1]
    sig,_,ready,_=s["rules"][r["strategy"]]
    score=s["score"].iloc[-1]
    regime=s["regime"].iloc[-1]
    gate,why=_jq_gate(p,r["cover"])
    matched=[]
    for i,plan in enumerate(plans):
        if (plan["ticker"],plan["strategy"],plan["buy"],plan["sell"])==(item["ticker"],r["strategy"],r["buy"],r["sell"]):
            ev,_=forward_results.get(i,(None,None))
            if ev:
                matched.append(ev)
    decay_pause=st.session_state.get("qe_pause_registry",{}).get((item["ticker"],r["strategy"],r["buy"],r["sell"]))
    f_pause=any(x["gate"]=="暫停候選" for x in matched)
    f_positive=any(x["gate"]=="初步觀察" for x in matched)
    roles=[
        ("因子研究員","資料不足" if pd.isna(score) else ("支持觀察" if score>=75 else "保留"),
         "加權分數："+("不足" if pd.isna(score) else f"{score:.1f}/100")+"；依固定因子，不是上漲機率。"),
        ("總經／市場研究員","資料不足" if regime=="資料不足" else ("保留" if regime=="空頭" else "市場背景"),
         f"所屬指數 {item['benchmark']}｜{regime}；不以個股趨勢冒充市場。"),
        ("策略研究員","資料不足" if not ready.iloc[-1] else ("支持觀察" if sig.iloc[-1] else "保留"),
         f"{r['strategy']}｜"+("符合" if sig.iloc[-1] and ready.iloc[-1] else "未確認符合")+"最新訊號。"),
        ("量化驗證員",gate,f"時間切分驗證：{p['count']}筆、淨報酬 {_jq_fmt(p['return'])}、平均 {_jq_fmt(p['expectancy'])}｜{why}"),
        ("反方審查員","反對" if p["return"]<=p["benchmark"] else "保留",
         f"與同標的買入持有比較：{p['return']-p['benchmark']:+.2f}個百分點；未含容量、停牌成交限制及完整樣本外選股控制。"),
        ("前瞻研究員","暫停候選" if f_pause else ("初步觀察" if f_positive else "證據不足"),
         f"符合相同標的、策略與成本的已更新實驗 {len(matched)} 份；"+("有暫停證據。" if f_pause else ("有初步正向證據。" if f_positive else "尚未有通過前瞻門檻的結果。"))),
    ]
    reasons=[]
    if not bool(ready.iloc[-1]) or pd.isna(score) or regime=="資料不足": reasons.append("關鍵研究資料未完整。")
    if regime=="空頭": reasons.append("市場處於空頭（僅做多研究）。")
    if gate!="初步觀察": reasons.append("時間切分驗證："+why)
    if f_pause: reasons.append("已有同條件前瞻實驗觸發暫停。")
    if decay_pause: reasons.append("衰退審查暫停："+decay_pause)
    if not f_positive: reasons.append("缺少初步正向前瞻驗證。")
    if not bool(sig.iloc[-1]): reasons.append("當前未符合策略訊號。")
    decision="暫停研究候選" if f_pause or decay_pause or gate=="暫停候選" else ("保留／證據不足" if reasons else "列入研究觀察（非交易核准）")
    return roles,reasons,decision

def _jq_meeting():
    st.subheader("多角色量化研究會議")
    st.caption("規則式多角色協作：每個角色讀取不同證據，反方與風控可否決。不是獨立生成式LLM Agent，不使用外部付費模型。")
    r=st.session_state.get("jq6_result")
    if not r:
        st.info("請先執行單股回測，會議才有證據可用。")
        return
    _jq_source_caption(r["item"])
    roles,reasons,decision=_jq_roles(r,st.session_state.get("jq_plans",[]),st.session_state.get("jq_forward_results",{}))
    st.markdown("**首席研究官｜"+_qe_status_icon(decision)+"**")
    st.dataframe(pd.DataFrame([{"研究角色":a,"判讀":_qe_status_icon(b)} for a,b,c in roles]),hide_index=True,width="stretch")
    _qe_status_chart([{"審查":b} for _,b,_ in roles],"qe_meeting_status")
    for name,status,detail in roles:
        with st.container(border=True):
            st.markdown(f"**{name}｜{_qe_status_icon(status)}**")
            st.write(detail)
    st.markdown("**獨立風控官｜否決理由**")
    if reasons:
        for reason in reasons:
            st.write("・"+reason)
    else:
        st.info("僅符合初步觀察條件，仍非實際交易建議。")
    st.download_button("下載多角色研究紀錄 CSV",pd.DataFrame([{"角色":a,"判斷":b,"證據":c} for a,b,c in roles]+
                       [{"角色":"風控官","判斷":decision,"證據":"；".join(reasons)}]).to_csv(index=False).encode("utf-8-sig"),
                       "J-quant-meeting.csv","text/csv",key="jq_meeting_dl")


# =========================
# V7: audited research providers and experiments
# =========================
_QE_VERSION="JQ-7.0-r1"

def _qe_otc_parse(obj,year,month):
    """Decode only explicit date + OHLC fields, rejecting wrong-month responses."""
    import re
    candidates=[]
    def visit(x):
        if isinstance(x,dict):
            fields=x.get("fields")
            data=x.get("data")
            if isinstance(fields,list) and isinstance(data,list) and data:
                try:
                    candidates.append(pd.DataFrame(data,columns=[str(f) for f in fields]))
                except Exception:
                    pass
            for v in x.values():
                if isinstance(v,dict) or (isinstance(v,list) and v and isinstance(v[0],dict)):
                    visit(v)
        elif isinstance(x,list) and x and isinstance(x[0],dict):
            candidates.append(pd.DataFrame(x))
            for row in x:
                if isinstance(row,dict):
                    visit(row)
    if isinstance(obj,pd.DataFrame):
        candidates.append(obj)
    else:
        visit(obj)
    aliases={"Date":["日期","資料日期","Date"],"Open":["開市","開盤","開盤指數","開市指數","Open"],
        "High":["最高","最高價","最高指數","High"],"Low":["最低","最低價","最低指數","Low"],
        "Close":["收市","收盤","收盤價","收盤指數","收市指數","Close"]}
    def to_date(x):
        parts=re.findall(r"\d+",str(x))
        if len(parts)==1 and len(parts[0]) in (7,8):
            z=parts[0];parts=[z[:-4],z[-4:-2],z[-2:]]
        if len(parts)!=3:
            return pd.NaT
        try:
            y,m,d=map(int,parts)
            return pd.Timestamp(y+1911 if y<1911 else y,m,d)
        except Exception:
            return pd.NaT
    for df in candidates:
        cols={str(x).strip().replace("\ufeff","").replace(" ",""):x for x in df.columns}
        names={k:next((cols[a] for a in al if a in cols),None) for k,al in aliases.items()}
        if any(v is None for v in names.values()):
            continue
        out=pd.DataFrame({"Date":df[names["Date"]].map(to_date)})
        for name in ("Open","High","Low","Close"):
            out[name]=pd.to_numeric(df[names[name]].astype(str).str.replace(",","",regex=False),errors="coerce")
        out=out.dropna()
        if out.empty:
            continue
        out=out[(out["Date"].dt.year==year)&(out["Date"].dt.month==month)]
        if not out.empty:
            return out.set_index("Date").sort_index()
    return pd.DataFrame()

@st.cache_data(ttl=1800,show_spinner=False,max_entries=120)
def _qe_otc_month(year,month):
    import io
    try:
        r=requests.get("https://www.tpex.org.tw/www/zh-tw/indexInfo/inx",
                       params={"date":f"{year}/{month:02d}/01","response":"json"},
                       headers={"User-Agent":"Mozilla/5.0"},timeout=(3,5))
        r.raise_for_status()
        try:
            data=_qe_otc_parse(r.json(),year,month)
            if not data.empty:
                return data
        except Exception:
            pass
        for enc in ("utf-8-sig","cp950"):
            try:
                body=r.content.decode(enc)
                lines=body.splitlines()
                start=next(i for i,l in enumerate(lines) if "日期" in l and ("收市" in l or "收盤" in l))
                df=pd.read_csv(io.StringIO("\n".join(lines[start:])),on_bad_lines="skip")
                d=_qe_otc_parse(df,year,month)
                if not d.empty:
                    return d
            except Exception:
                continue
    except Exception:
        pass
    return pd.DataFrame()

@st.cache_data(ttl=900,show_spinner=False,max_entries=6)
def _qe_otc_history(history="3y"):
    """Bounded monthly backfill. Never fabricate absent OHLC or switch to ^TWII."""
    from concurrent.futures import wait
    now=pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).replace(day=1)
    months=30 if history=="5y" else 18
    dates=[now-pd.DateOffset(months=i) for i in range(months)]
    executor=ThreadPoolExecutor(max_workers=4)
    jobs=[executor.submit(_qe_otc_month,x.year,x.month) for x in dates]
    try:
        done,_=wait(jobs,timeout=17)
        frames=[]
        for f in done:
            try:
                d=f.result()
                if not d.empty:
                    frames.append(d)
            except Exception:
                pass
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames).sort_index().loc[lambda d:~d.index.duplicated(keep="last")]
    finally:
        for f in jobs:
            if not f.done():
                f.cancel()
        executor.shutdown(wait=False,cancel_futures=True)

def _qe_hash_df(d):
    import hashlib
    if d.empty:
        return None
    return hashlib.sha256(pd.util.hash_pandas_object(d,index=True).values.tobytes()).hexdigest()[:20]


def _qe_raw_check(code):
    """Recent official raw Taiwan prices for diagnosis only; no adjusted series mixing."""
    from concurrent.futures import wait
    base=code.split(".")[0]
    if not base.isdigit() and not (base and base[0].isdigit()):
        return []
    market=[("TWSE",".TW")] if code.endswith(".TW") else [("TPEX",".TWO")] if code.endswith(".TWO") else [("TWSE",".TW"),("TPEX",".TWO")]
    now=pd.Timestamp.now(tz="Asia/Taipei")
    pool=_desk_workers()
    jobs={m:pool.submit(_fetch_official_month,m,base,now.year,now.month) for m,_ in market}
    try:
        wait(list(jobs.values()),timeout=12)
        results=[]
        for m,f in jobs.items():
            if f.done():
                try:
                    n,rows=f.result()
                    raw=_desk_daily(_rows_to_history(rows),now)
                    raw=raw[(raw.index.year==now.year)&(raw.index.month==now.month)]
                    results.append({"市場":m,"原始列":n,"有效列":len(raw),"原始行情截至":raw.index[-1].strftime("%Y-%m-%d") if len(raw) else None,
                                    "說明":"官方未還原日K，只供核對" if len(raw) else "未取得有效官方行情"})
                except Exception:
                    results.append({"市場":m,"說明":"官方來源回覆無法判讀"})
            else:
                results.append({"市場":m,"說明":"官方來源逾時"})
        return results
    finally:
        for f in jobs.values():
            if not f.done(): f.cancel()

def _qe_safe_setup(item):
    d=item["d"];market=item["market"];use_vol=item["ticker"] not in _JQ_INDEXES
    setup=_jq_setup(d,market,use_vol)
    if market.empty:
        return setup
    # A long provider gap breaks the historical moving-average window.
    gap=(pd.Series(market.index,index=market.index).diff().dt.days>14).rolling(60,min_periods=1).max().astype(bool)
    broken=gap.reindex(d.index,fill_value=True)
    if broken.any():
        sig,ex,ready,checks=setup["rules"]["市場自適應"]
        basic_exit=d["Close"]<d["Close"].rolling(20).mean()
        setup["rules"]["市場自適應"]=(sig&~broken,ex.where(~broken,basic_exit),ready&~broken,checks)
        setup["regime"]=setup["regime"].where(~broken,"資料不足")
    return setup


def _qe_quality(item):
    """Quality controls are vetoes on research promotion, not automatic data repairs."""
    if "error" in item:
        return {"status":"資料不足","reasons":[item["error"]],"row":{"品質":"資料不足","原因":item["error"]}}
    d=item["d"]
    b=item["market"]
    idx=item["ticker"] in _JQ_INDEXES
    ret=d["Close"].pct_change(fill_method=None)
    jumps=int((ret.abs()>.35).sum())
    dup=int(d.index.duplicated().sum())
    gap=int((pd.Series(d.index).diff().dt.days>7).sum())
    age=(_jq_now(item["ticker"]).date()-d.index[-1].date()).days
    volume=float((d["Volume"]>0).mean()) if not idx else None
    align=float(d.index.isin(b.index).mean()) if not b.empty else 0.
    # Count known benchmark sessions absent in the asset, within covered dates only.
    missing=None
    if not b.empty:
        sessions=b.index[(b.index>=d.index[0])&(b.index<=d.index[-1])]
        missing=int((~sessions.isin(d.index)).sum())
    reasons=[]
    base=_jq_quality(item)
    if base: reasons.append(base)
    if dup: reasons.append("重複交易日")
    if jumps: reasons.append(f"{jumps}根日K絕對變動逾35%，須核對公司行動/行情")
    if gap: reasons.append(f"{gap}處日期間隔超過7日，可能停牌或缺漏")
    if age>7: reasons.append("最近日K距市場當地日期超過7天")
    if missing is not None and missing>max(5,len(d)*.05): reasons.append(f"市場日曆內{missing}日個股資料缺列")
    if b.empty: reasons.append("所屬市場基準未取得，市場環境與相對研究不可確認")
    elif align<.85: reasons.append("市場基準日期覆蓋低於85%，市場環境研究證據不足")
    if not b.empty and (pd.Series(b.index).diff().dt.days>14).any(): reasons.append("市場基準存在超過14日缺口，自適應研究遮蔽相關暖機期")
    raw=item.get("raw_rows")
    removed=item.get("excluded_rows")
    if removed is not None and raw and removed>max(3,raw*.02):
        reasons.append("來源排除列超過2%，含可能未完成/格式無效列")
    status="資料不足" if base else "☑️ 待核對" if reasons else "✅ 基本檢查通過"
    row={"代號":item["ticker"],"來源":item["source"],"日K起日":d.index[0].strftime("%Y-%m-%d"),
         "日K迄日":d.index[-1].strftime("%Y-%m-%d"),"有效日K":len(d),"來源列":raw,"排除列":removed,
         "正成交量%":None if volume is None else round(volume*100,2),"異常變動":jumps,"日期間隔>7日":gap,
         "基準":item["benchmark"],"基準來源":item["market_source"],"基準日期覆蓋%":round(align*100,2),
         "基準日缺列":missing,"品質":status,"原因":"；".join(reasons) or "未觸發基本檢查",
         "行情指紋":_qe_hash_df(d),"基準指紋":_qe_hash_df(b)}
    return {"status":status,"reasons":reasons,"row":row}

def _qe_gate(item,p,cover,quality):
    old,why=_jq_gate(p,cover)
    if quality["status"]=="資料不足":
        return "資料不足","；".join(quality["reasons"])
    if quality["reasons"] and old=="初步觀察":
        return "待核對","資料品質警示："+ "；".join(quality["reasons"])
    return old,why

def _qe_evaluate(item,strategy,buy,sell,setup=None):
    d=item["d"]
    if setup is None:
        setup=_qe_safe_setup(item)
    signal,ex,ready,_=setup["rules"][strategy]
    warm=80
    cut=warm+int((len(d)-warm)*.6)
    p=_jq_simulate(d,signal,ex,cut,len(d),buy/100,sell/100)
    cov=float(ready.iloc[cut:].mean())
    quality=_qe_quality(item)
    state,why=_qe_gate(item,p,cov,quality)
    return {"p":p,"cut":cut,"cover":cov,"gate":state,"why":why,"setup":setup,"quality":quality}

def _qe_sensitivity(item,strategy,buy,sell,setup,cut):
    d=item["d"];sig,ex,_,_=setup["rules"][strategy]
    cases=[("基準",sig,buy,sell,20)]
    for days in (15,25):
        cases.append((f"持有上限{days}日",sig,buy,sell,days))
    for m in (.5,1.5):
        cases.append((f"成本×{m:g}",sig,buy*m,sell*m,20))
    # One parameter changes at a time, training only. No auto-selection.
    if strategy=="趨勢突破":
        c=d["Close"]
        for lookback in (15,25):
            s=(c>d["High"].shift(1).rolling(lookback).max())&(c>c.rolling(60).mean())
            if item["ticker"] not in _JQ_INDEXES:
                s=s&(d["Volume"]>=d["Volume"].shift(1).rolling(20).mean()*1.5)&(d["Volume"]>0)
            cases.append((f"突破回看{lookback}日",s, buy,sell,20))
        if item["ticker"] not in _JQ_INDEXES:
            for x in (1.2,1.8):
                s=(c>d["High"].shift(1).rolling(20).max())&(c>c.rolling(60).mean())&(d["Volume"]>=d["Volume"].shift(1).rolling(20).mean()*x)&(d["Volume"]>0)
                cases.append((f"量比{x:g}倍",s,buy,sell,20))
    elif strategy=="多因子共識":
        for x in (70,80):
            s=(setup["score"]>=x)&setup["factors"]["趨勢"]&setup["factors"]["動能"]&setup["factor_ready"]
            cases.append((f"因子分數≥{x}",s,buy,sell,20))
    rows=[]
    for label,s,b,c,days in cases:
        p=_jq_simulate(d,s,ex,80,cut,b/100,c/100,max_days=days)
        rows.append({"變動項目":label,**_jq_summary(p)})
    return rows

def _qe_walk(item,strategy,buy,sell,setup):
    d=item["d"];sig,ex,ready,_=setup["rules"][strategy]
    rows=[]
    # 252 preceding research sessions -> next 63 disjoint test sessions. Fixed rules.
    for a in range(80+252,len(d),63):
        b=min(a+63,len(d))
        if b-a<20: break
        train=_jq_simulate(d,sig,ex,a-252,a,buy/100,sell/100)
        p=_jq_simulate(d,sig,ex,a,b,buy/100,sell/100)
        cov=float(ready.iloc[a:b].mean())
        status,why=_jq_gate(p,cov)
        rows.append({"研究起日":d.index[a-252].strftime("%Y-%m-%d"),"驗證起日":d.index[a].strftime("%Y-%m-%d"),
                     "驗證迄日":d.index[b-1].strftime("%Y-%m-%d"),"驗證日數":b-a,"完整窗口":b-a==63,
                     "研究期報酬%":round(train["return"],2),**_jq_summary(p),"覆蓋%":round(cov*100,2),"審查":status,"理由":why})
    return rows

def _qe_lossrun(values):
    best=run=0
    for v in values:
        run=run+1 if v<0 else 0
        best=max(best,run)
    return best

def _qe_mc(p,seed=42,n=2000,horizon=126):
    import numpy as np
    curve=p["equity"]["策略"].astype(float)
    daily=curve.pct_change(fill_method=None)
    daily.iloc[0]=curve.iloc[0]-1
    x=daily.dropna().to_numpy()
    trades=p["trades"]["淨報酬%"].tolist() if p["count"] else []
    result={"historical_lossrun":_qe_lossrun(trades),"trade_count":len(trades),"return_samples":len(x)}
    rng=np.random.default_rng(seed)
    if len(x)>=126 and len(trades)>=10 and np.isfinite(x).all() and (x>-1).all():
        block=5
        starts=rng.integers(0,len(x)-block+1,size=(n,math.ceil(horizon/block)))
        indexes=(starts[:,:,None]+np.arange(block)).reshape(n,-1)[:,:horizon]
        sim=np.cumprod(1+x[indexes],axis=1)
        peak=np.maximum.accumulate(np.concatenate([np.ones((n,1)),sim],axis=1),axis=1)[:,1:]
        draw=(sim/peak-1).min(axis=1)*100
        ends=(sim[:,-1]-1)*100
        result.update({"ends":ends,"draw":draw,"loss_pct":float((ends<0).mean()*100),
                       "dd20_pct":float((draw<=-20).mean()*100),"p5":float(np.quantile(ends,.05)),
                       "p50":float(np.quantile(ends,.5)),"p95":float(np.quantile(ends,.95)),
                       "worstdd95":float(np.quantile(draw,.05))})
    if len(trades)>=20:
        t=np.asarray(trades)
        # 3 consecutive-trade blocks retain short clusters; estimate longest streak over 30 trades.
        starts=rng.integers(0,len(t)-3+1,size=(n,10))
        tidx=(starts[:,:,None]+np.arange(3)).reshape(n,30)
        runs=[_qe_lossrun(row) for row in t[tidx]]
        result.update({"runs":runs,"streak95":float(np.quantile(runs,.95)),"streak5pct":100*sum(r>=5 for r in runs)/n})
    return result

def _qe_decay(rows):
    complete=[x for x in rows if x["完整窗口"] and x["覆蓋%"]>=85]
    if len(complete)<5:
        return "證據不足","需要至少5個完整且覆蓋充分的窗口。"
    prior,recent=complete[-5:-2],complete[-2:]
    if any(x["最大回撤%"]<=-20 for x in recent):
        return "暫停候選","近期兩窗至少一窗回撤達20%。"
    if sum(x["平倉筆數"] for x in prior)<10 or sum(x["平倉筆數"] for x in recent)<5:
        return "證據不足","前3窗至少10筆、近2窗至少5筆平倉才比較。"
    prior_ret=float(pd.Series([x["策略報酬%"] for x in prior]).median())
    recent_ret=float(pd.Series([x["策略報酬%"] for x in recent]).median())
    if recent_ret<=0 and prior_ret>0:
        return "暫停候選",f"窗口中位淨報酬由{prior_ret:.2f}%降至{recent_ret:.2f}%。"
    if recent_ret<=0:
        return "研究保留",f"近兩窗中位淨報酬{recent_ret:.2f}%非正。"
    return "持續觀察",f"近期{recent_ret:.2f}%對先前{prior_ret:.2f}%；未證明穩定。"

def _qe_id(obj):
    import hashlib
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()[:20]

def _qe_dataframe_records(rows):
    return json.loads(pd.DataFrame(rows).to_json(orient="records",force_ascii=False))

def _qe_manifest(config,quality,metrics):
    body={"engine":_QE_VERSION,"config":config,"quality":_qe_dataframe_records(quality),
          "metrics":_qe_dataframe_records(metrics),"saved":pd.Timestamp.now(tz="Asia/Taipei").isoformat()}
    return {"id":_qe_id(body),**body}

def _qe_valid_manifest(x):
    if not isinstance(x,dict) or x.get("engine")!=_QE_VERSION or not isinstance(x.get("config"),dict):
        return False
    if not isinstance(x.get("quality"),list) or not isinstance(x.get("metrics"),list) or len(x["quality"])>100 or len(x["metrics"])>600:
        return False
    try:
        return x.get("id")==_qe_id({k:v for k,v in x.items() if k!="id"})
    except Exception:
        return False

def _qe_status_icon(status):
    if status in ("初步觀察","✅ 基本檢查通過","持續觀察"):
        return "✅ "+status.replace("✅ ","")
    if status in ("暫停候選","反對","暫停研究候選"):
        return "⛔ "+status
    if status in ("資料不足","證據不足","待核對","研究保留"):
        return "⚠️ "+status
    return "☑️ "+status

def _qe_status_chart(rows,key):
    if not rows: return
    counts=pd.Series([x.get("審查","資料不足") for x in rows]).value_counts()
    fig=go.Figure(go.Bar(x=counts.index,y=counts.values,marker_color=["#d4a72c" if k in ("證據不足","待核對","研究保留","保留") else "#cf4c55" if k in ("暫停候選","反對","暫停研究候選") else "#2e926d" if k in ("初步觀察","支持觀察") else "#89949e" for k in counts.index],text=counts.values,textposition="auto"))
    fig.update_layout(height=265,margin=dict(l=10,r=10,t=15,b=10),yaxis_title="組數",xaxis_title=None)
    st.plotly_chart(fig,width="stretch",key=key)

def _qe_batch():
    st.subheader("📚 大樣本研究與資料品質")
    st.caption("固定6套策略，每批最多10檔、累積最多100檔自選樣本。5年日K（依來源可用範圍）；不是全市場或無偏抽樣。")
    raw=st.text_area("研究名單",value="2330,0050,AAPL,NVDA,2454,2317,6140,MSFT",key="qe_symbols")
    buy,sell=_jq_costs("qe_batch")
    import re
    tokens=list(dict.fromkeys(x.upper() for x in re.split(r"[,，\s]+",raw.strip()) if x))
    valid=[_jq_normalize(x) for x in tokens]
    cfg={"symbols":tokens,"buy":buy,"sell":sell,"history":"5y","rules":list(_JQ_STRATEGIES),"engine":_QE_VERSION}
    if st.button("建立／重置本次研究",type="primary",width="stretch",key="qe_batch_start"):
        if not valid or len(valid)>100 or any(x is None for x in valid):
            st.warning("請輸入1至100個有效代號。")
        else:
            st.session_state["qe_batch_data"]={"config":cfg,"quality":[],"metrics":[],"offset":0,"at":pd.Timestamp.now(tz="Asia/Taipei").isoformat()}
    r=st.session_state.get("qe_batch_data")
    if not r or r["config"]!=cfg:
        return
    offset=r["offset"]
    st.progress(offset/len(valid),text=f"已處理 {offset}/{len(valid)} 檔")
    if offset<len(valid) and st.button(f"研究下一批（{min(10,len(valid)-offset)}檔）",width="stretch",key="qe_next"):
        with st.spinner("平行取資料及固定規則研究，行情等待上限約25秒…"):
            items=_jq_fetch_many(valid[offset:offset+10],25,history="5y")
            newquality=[];newmetrics=[]
            for code,item in items.items():
                q=_qe_quality(item)
                newquality.append({"輸入":code,**q["row"]})
                if _jq_quality(item):
                    for strategy in _JQ_STRATEGIES:
                        newmetrics.append({"輸入":code,"策略":strategy,"審查":"資料不足","原因":"；".join(q["reasons"])})
                    continue
                d=item["d"];setup=_qe_safe_setup(item)
                for strategy in _JQ_STRATEGIES:
                    rr=_qe_evaluate(item,strategy,buy,sell,setup)
                    pause=st.session_state.get("qe_pause_registry",{}).get((item["ticker"],strategy,buy,sell))
                    if pause:
                        rr["gate"]="暫停候選";rr["why"]="衰退審查暫停："+pause
                    newmetrics.append({"輸入":code,"代號":item["ticker"],"策略":strategy,**_jq_summary(rr["p"]),
                        "覆蓋%":round(rr["cover"]*100,2),"審查":rr["gate"],"原因":rr["why"]})
                if item["ticker"] not in _JQ_INDEXES:
                    reg=_jq_regularity(item,buy,sell)["second"]["stats"][-1]
                    newquality[-1].update({"20日有效預警":reg["有效預警數"],"突破數":reg["突破數"],"基準突破率%":reg["基準突破率%"]})
            r["quality"].extend(newquality);r["metrics"].extend(newmetrics);r["offset"]+=len(items)
        st.rerun()
    if not r["quality"]:
        return
    a,b,c=st.columns(3)
    a.metric("處理標的",f"{r['offset']}/{len(valid)}")
    b.metric("研究組數",len(r["metrics"]))
    c.metric("初步觀察",sum(x["審查"]=="初步觀察" for x in r["metrics"]))
    _qe_status_chart(r["metrics"],"qe_batch_status")
    st.markdown("### 資料品質")
    st.dataframe(pd.DataFrame(r["quality"]),hide_index=True,width="stretch")
    st.markdown("### 策略對照")
    df=pd.DataFrame(r["metrics"])
    choice=st.selectbox("篩選策略",["全部"]+list(_JQ_STRATEGIES),key="qe_filter")
    if choice!="全部": df=df[df["策略"]==choice]
    df=df.copy()
    df["審查"]=df["審查"].map(_qe_status_icon)
    st.dataframe(df,hide_index=True,width="stretch")
    st.caption("⚠️ 資料不足與無訊號不是零風險；行情異常不自動刪除，阻止初步觀察標記。")
    st.download_button("下載完整批次結果 CSV",pd.DataFrame(r["metrics"]).to_csv(index=False).encode("utf-8-sig"),"J-research-batch.csv","text/csv",key="qe_dl_batch")
    if st.button("🔒 封存本次研究版本",key="qe_archive",width="stretch"):
        registry=st.session_state.setdefault("qe_registry",[])
        if len(registry)>=20:
            st.warning("已達20份工作階段封存，請下載備份。")
        else:
            manifest=_qe_manifest({**cfg,"已處理":r["offset"]},r["quality"],r["metrics"])
            registry.append(manifest)
            st.success("已封存："+manifest["id"])

def _qe_deep():
    st.subheader("🔬 深度驗證・敏感度・風險")
    code=_jq_research_input("qe_deep")
    strategy=st.selectbox("固定研究策略",list(_JQ_STRATEGIES),key="qe_deep_rule")
    buy,sell=_jq_costs("qe_deep")
    cfg=(code,strategy,buy,sell)
    if st.button("執行深度研究",type="primary",width="stretch",key="qe_deep_run"):
        st.session_state.pop("qe_deep_result",None)
        if not code:
            st.warning("請輸入有效代號。")
        else:
            with st.spinner("查詢5年日K及基準，執行固定規則驗證…"):
                item=_jq_fetch_many([code],25,history="5y")[code]
                q=_qe_quality(item)
                if _jq_quality(item):
                    st.warning("；".join(q["reasons"]))
                else:
                    r=_qe_evaluate(item,strategy,buy,sell)
                    walk=_qe_walk(item,strategy,buy,sell,r["setup"])
                    decay=_qe_decay(walk)
                    pauses=st.session_state.setdefault("qe_pause_registry",{})
                    pk=(item["ticker"],strategy,buy,sell)
                    if decay[0]=="暫停候選":
                        pauses[pk]=decay[1]
                    if pk in pauses:
                        r["gate"]="暫停候選"
                        r["why"]="衰退審查暫停："+pauses[pk]
                    st.session_state["qe_deep_result"]={"config":cfg,"item":item,"r":r,"walk":walk,
                       "sensitivity":_qe_sensitivity(item,strategy,buy,sell,r["setup"],r["cut"]),
                       "mc":_qe_mc(r["p"]),"decay":decay}
    if code and code[0].isdigit():
        if st.button("核對台股官方近月原始行情",key="qe_official_check"):
            with st.spinner("核對官方行情，最多等待約12秒…"):
                st.session_state["qe_raw_result"]=(code,_qe_raw_check(code))
        official=st.session_state.get("qe_raw_result")
        if official and official[0]==code:
            st.dataframe(pd.DataFrame(official[1]),hide_index=True,width="stretch")
            st.caption("未還原官方價格只供資料核對，不替代還原價回測。")
    h=st.session_state.get("qe_deep_result")
    if not h or h["config"]!=cfg: return
    r=h["r"];p=r["p"];item=h["item"]
    _jq_source_caption(item)
    st.write(_qe_status_icon(r["gate"])+"｜"+r["why"])
    st.dataframe(pd.DataFrame([r["quality"]["row"]]),hide_index=True,width="stretch")
    _jq_show_perf(p,"鎖定參考策略・時間切分驗證期","qe_deep_perf")
    st.markdown("### 參數敏感度｜僅研究期")
    sens=pd.DataFrame(h["sensitivity"])
    fig=go.Figure(go.Bar(x=sens["變動項目"],y=sens["策略報酬%"],marker_color=["#cc4850" if v>=0 else "#248454" for v in sens["策略報酬%"]]))
    fig.update_layout(height=300,margin=dict(l=10,r=10,t=15,b=15),yaxis_title="研究期淨報酬%")
    st.plotly_chart(fig,width="stretch",key="qe_sens_chart")
    st.dataframe(sens,hide_index=True,width="stretch")
    st.caption("一次只改一個參數；不依驗證期調參，不自動挑最高報酬。收斂與階段等複合策略僅研究持有上限及成本敏感度。")
    st.markdown("### 滾動式樣本外檢驗")
    walk=pd.DataFrame(h["walk"])
    if not walk.empty:
        fig=go.Figure()
        fig.add_bar(x=walk["驗證起日"],y=walk["策略報酬%"],name="固定策略")
        fig.add_scatter(x=walk["驗證起日"],y=walk["同標的持有%"],mode="lines+markers",name="同標的持有")
        fig.update_layout(height=300,margin=dict(l=10,r=10,t=15,b=15),yaxis_title="各窗淨報酬%")
        st.plotly_chart(fig,width="stretch",key="qe_walk_chart")
        st.dataframe(walk,hide_index=True,width="stretch")
    else: st.info("歷史不足252日研究＋63日驗證。")
    st.caption("每窗先252日研究，再63日不重疊驗證；固定參數、不重新最佳化；各窗從空倉開始。與60/40時間切分為不同描述，不是新的獨立前瞻。")
    status,reason=h["decay"]
    st.markdown("### 策略衰退監測")
    if status=="暫停候選":
        st.error("⛔ 暫停研究候選｜"+reason)
        st.caption("此標的與固定策略、成本條件在本工作階段列入暫停名單，後續批次研究與研究會議會否決；不會自動解除或買賣。")
    else:
        st.warning(_qe_status_icon(status)+"｜"+reason)
    st.markdown("### 蒙地卡羅風險模擬")
    m=h["mc"]
    st.caption(f"驗證期 {m['return_samples']} 日、{m['trade_count']} 筆平倉。歷史最長連虧 {m['historical_lossrun']} 筆。")
    if "ends" not in m:
        st.warning("⚠️ 至少126個日報酬及10筆平倉，才執行日報酬區塊重抽樣。樣本不足，不顯示機率。")
    else:
        cols=st.columns(2);cols[0].metric("模擬虧損比例",f"{m['loss_pct']:.1f}%");cols[1].metric("回撤達20%比例",f"{m['dd20_pct']:.1f}%")
        cols=st.columns(3)
        for col,label,val in zip(cols,["5%分位","中位數","95%分位"],[m["p5"],m["p50"],m["p95"]]):
            col.metric(label,f"{val:.2f}%")
        for key,title,arr,c in [("qe_mc_return","126日模擬累計報酬%",m["ends"],"#a98d54"),("qe_mc_dd","126日模擬最大回撤%",m["draw"],"#b86e76")]:
            fig=go.Figure(go.Histogram(x=arr,nbinsx=35,marker_color=c))
            fig.update_layout(height=280,margin=dict(l=10,r=10,t=15,b=10),xaxis_title=title,yaxis_title="情境次數")
            st.plotly_chart(fig,width="stretch",key=key)
    if "runs" in m:
        st.write(f"30筆模擬交易最長連虧95%分位 {m['streak95']:.0f} 筆；連虧至少5筆情境 {m['streak5pct']:.1f}%。")
    else:
        st.caption("連虧情境需至少20筆實際歷史平倉，未達門檻時僅顯示歷史連虧。")
    st.caption("2,000情境、固定種子42；每日5日區塊及交易3筆區塊重抽樣。以過去資料估計情境，不是未來機率；未覆蓋極端事件及市場結構改變。")

def _qe_track_update():
    plans=st.session_state.get("jq_plans",[])
    if not plans: return
    # Refresh up to 10 distinct tickers per cycle, rotate remaining tracked names.
    tickers=list(dict.fromkeys(p["ticker"] for p in plans))
    offset=int(st.session_state.get("qe_track_offset",0))%len(tickers)
    batch=tickers[offset:offset+10]
    st.session_state["qe_track_offset"]=(offset+len(batch))%len(tickers)
    found=_jq_fetch_many(batch,22)
    results=st.session_state.setdefault("jq_forward_results",{})
    for i,p in enumerate(plans):
        if p["ticker"] in found:
            item=found[p["ticker"]]
            ev,error=_jq_forward_eval(item,p)
            results[i]=(ev,error)
    st.session_state["qe_track_at"]=pd.Timestamp.now(tz="Asia/Taipei").isoformat()

@st.fragment(run_every=900)
def _qe_auto_panel():
    plans=st.session_state.get("jq_plans",[])
    if not plans:
        st.info("沒有前瞻實驗，先到「前瞻實驗」登記。")
        return
    last=st.session_state.get("qe_track_at")
    now=pd.Timestamp.now(tz="Asia/Taipei")
    if not last or (now-pd.Timestamp(last)).total_seconds()>=895:
        with st.spinner("更新前瞻追蹤…"):
            _qe_track_update()
    if st.button("立即更新前瞻追蹤",key="qe_track_now"):
        with st.spinner("查詢後續已確認日K…"):
            _qe_track_update()
    rows=[]
    res=st.session_state.get("jq_forward_results",{})
    for i,p in enumerate(plans):
        ev,err=res.get(i,(None,"待更新"))
        rows.append({"代號":p["ticker"],"策略":p["strategy"],"鎖定截止日":p["anchor"],"版本":p["version"],
                     "追蹤日":ev["days"] if ev else 0,"審查":ev["gate"] if ev else "等待／資料不足",
                     "最新資料":ev["asof"] if ev else "—","證據":ev["why"] if ev else err})
    st.caption("上次嘗試："+str(st.session_state.get("qe_track_at","尚未更新")))
    st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch")

def _qe_versions():
    st.subheader("🗂️ 研究版本與自動追蹤")
    st.caption("封存固定規則、成本、觀察名單、資料指紋、統計結果及時間。指紋可核對內容一致性，但不是數位簽章或原始行情備份。")
    registry=st.session_state.setdefault("qe_registry",[])
    if registry:
        rows=[{"版本指紋":x["id"],"引擎":x["engine"],"封存時間":x["saved"],"標的":len(x["quality"]),"研究組":len(x["metrics"])} for x in registry]
        st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch")
        st.download_button("下載研究版本 JSON",json.dumps(registry,ensure_ascii=False,indent=2,allow_nan=False),
                           "J-quant-registry.json","application/json",key="qe_reg_dl")
    else: st.info("先在大樣本研究執行並封存版本。")
    upload=st.file_uploader("匯入研究版本 JSON",type=["json"],key="qe_reg_upload")
    if upload is not None and st.button("核對並匯入",key="qe_reg_import"):
        try:
            if upload.size>2000000: raise ValueError()
            x=json.loads(upload.getvalue())
            if not isinstance(x,list) or len(x)>20 or not all(_qe_valid_manifest(y) for y in x):
                raise ValueError()
            ids={y["id"] for y in registry}
            add=[]
            for y in x:
                if y["id"] not in ids:
                    add.append(y);ids.add(y["id"])
            if len(registry)+len(add)>20: raise ValueError()
            registry.extend(add)
            st.success(f"匯入 {len(add)} 份；檔案來源與歷史不具防竄改保證。")
        except Exception: st.warning("檔案格式、指紋或筆數不符合。")
    st.markdown("### 暫停研究名單")
    pauses=st.session_state.get("qe_pause_registry",{})
    if pauses:
        st.dataframe(pd.DataFrame([{"代號":k[0],"策略":k[1],"買入成本%":k[2],"賣出成本%":k[3],"狀態":"⛔ 暫停候選","原因":v} for k,v in pauses.items()]),hide_index=True,width="stretch")
        st.caption("暫停名單僅本瀏覽器工作階段保留。無自動解除或交易；重新研究需人工審查。")
    else:
        st.caption("尚無本工作階段衰退審查暫停的策略。")
    st.markdown("### 自動追蹤")
    st.caption("開啟後本頁每15分鐘自動檢查已登記前瞻實驗（每輪最多10檔）；離開頁面或雲端休眠即停止。沒有全天背景服務；登記仍須下載備份。")
    if st.checkbox("啟用本頁自動追蹤",key="qe_tracking_enable"):
        _qe_auto_panel()
    else:
        st.info("☑️ 尚未啟用。")
    st.caption("所有研究不儲存個資或券商帳密，不自動交易。")

def _qe_market_validation():
    """Read-only, dated research archive. No network calls or automatic re-optimization."""
    from pathlib import Path
    root=Path(__file__).resolve().parent/"research"/"2026-12-18"
    st.subheader("📊 真實市場驗證｜2026-12-18")
    try:
        report=json.loads((root/"summary.json").read_text(encoding="utf-8"))
        cases=pd.read_csv(root/"cases.csv",encoding="utf-8-sig")
        quality=pd.read_csv(root/"quality.csv",encoding="utf-8-sig")
    except Exception:
        st.warning("研究封存檔尚未可用，請稍後再試。")
        return
    t=report["totals"]
    a,b,c=st.columns(3)
    a.metric("股票數",t["symbols"]);b.metric("日K筆數",f"{t['daily_rows']:,}");c.metric("策略組數",t["cases"])
    st.caption("固定規則 V7.0-r1 歷史重播｜美股44檔、上市21檔、上櫃18檔；非全市場、非前瞻交易。")
    st.warning("僅5組符合原初步觀察門檻，這5組的淨報酬均未超過各自買入持有；全部498組衰退監測證據不足。")
    _qe_status_chart([{"審查":v} for v in cases["status"]],"qe_real_status")
    choices={"全部市場":"全部","美股":"US","上市":"listed","上櫃":"otc"}
    selected=st.selectbox("市場",list(choices),key="qe_real_market")
    mk=choices[selected]
    results=cases if mk=="全部" else cases[cases.market==mk]
    rule=st.selectbox("策略",["全部"]+list(_JQ_STRATEGIES),key="qe_real_rule")
    if rule!="全部":results=results[results.strategy==rule]
    shown=results[["code","strategy","status","策略報酬%","同標的持有%","最大回撤%","平倉筆數","coverage_pct","decay"]].copy()
    shown["status"]=shown["status"].map(_qe_status_icon)
    st.dataframe(shown.rename(columns={"code":"代號","strategy":"策略","status":"審查","coverage_pct":"規則覆蓋%","decay":"衰退監測"}),hide_index=True,width="stretch")
    st.markdown("### 六策略樣本外對照（美股44檔）")
    stats=pd.DataFrame(report["strategies"])
    us=stats[stats.market=="US"]
    fig=go.Figure(go.Bar(x=us.strategy,y=us.median_return,marker_color=["#cc4850" if x>0 else "#248454" for x in us.median_return],text=us.median_return.round(2),textposition="auto"))
    fig.update_layout(height=310,yaxis_title="個別標的淨報酬中位數%",margin=dict(l=10,r=10,t=15,b=15))
    st.plotly_chart(fig,width="stretch",key="qe_real_strategy_chart")
    st.caption("共同驗證期2021-08-16至2023-06-29；非組合報酬；空倉及少交易也會影響中位數。")
    st.markdown("### 資料品質與風險")
    st.write(f"完整滾動窗口：{report['rolling_complete_windows']:,}｜可執行蒙地卡羅：{report['mc_cases']} 組")
    st.dataframe(quality[["code","market","有效日K","基準日期覆蓋%","品質","原因"]].rename(columns={"code":"代號","market":"市場"}),hide_index=True,width="stretch")
    st.markdown("### 研究限制")
    for note in report["limitations"]: st.write("・"+note)
    st.caption("官方核對：2330 歷史月行情13日OHLCV一致；AAPL與GSPC另有歷史副本對照。同源副本不代表獨立供應商。")
    st.markdown("### 下載研究紀錄")
    for filename,label in [("summary.json","研究版本及來源 JSON"),("cases.csv","498組策略結果 CSV"),("quality.csv","資料品質 CSV"),("windows.csv","滾動窗口 CSV"),("sensitivity.csv","參數敏感度 CSV"),("phase.csv","階段事件研究 CSV")]:
        file=root/filename
        if file.exists():
            st.download_button(label,file.read_bytes(),file_name="JQ-2026-12-18-"+filename,mime="application/json" if filename.endswith(".json") else "text/csv",key="qe_real_download_"+filename)


def _q8_render():
    import quant_exit as q8
    st.subheader("📈 進出場研究")
    st.caption("V8.0-r1｜六套固定進場策略 × 七種進出場紀律；收盤確認、下一有效開盤模擬，不是即時交易指令。")
    screen=st.radio("進出場研究功能",["歷史驗證紀錄","單股出場比較"],horizontal=True,key="q8_screen")
    root=Path(__file__).resolve().parent/"research"/"2026-12-18-v8"
    if screen=="歷史驗證紀錄":
        try:
            report=json.loads((root/"summary.json").read_text(encoding="utf-8"))
            stats=pd.read_csv(root/"policy_summary.csv")
            quality=pd.read_csv(root/"quality.csv",dtype={"code":str})
        except Exception:
            st.warning("V8 封存尚未可讀，請稍後再試。")
            return
        t=report["totals"]
        a,b=st.columns(2);a.metric("取得行情",f"{t['downloaded_stocks']} 檔");b.metric("有效日K",f"{t['eligible_daily_rows']:,}")
        a,b=st.columns(2);a.metric("比較組數",f"{t['comparable_cases']:,} / {t['attempted_policy_cases']:,}");b.metric("雙方至少10筆平倉",f"{t['paired_min_10_trades']:,}")
        st.warning("⚠️ 不是策略已獲利的證明。美股使用較早歷史；台股樣本短且成交量口徑待核對，興櫃暫不推論成交；非全市場、非真正前瞻。")
        market=st.selectbox("市場",["US","listed","otc"],format_func=lambda x:{"US":"美股","listed":"台股上市","otc":"台股上櫃"}[x],key="q8_market")
        st.caption("美股固定切分驗證期 2015-10-28 至 2018-06-29；台股固定切分驗證期 2026-08-24 至 2026-12-17。")
        cases=pd.read_csv(root/f"cases_{market}.csv",dtype={"code":str})
        strategies=list(_JQ_STRATEGIES)
        strategy=st.selectbox("進場策略",["全部"]+strategies,key="q8_strategy_archive")
        if strategy!="全部": cases=cases[cases.strategy==strategy]
        rows=[]
        for policy in q8.SPECS:
            g=cases[(cases.policy==policy)&(cases["資料狀態"]=="可研究")]
            h=g[g["報酬差百分點"].notna()]
            strong=h[(h["平倉筆數"]>=10)&(h["原規則平倉筆數"]>=10)]
            rows.append({"出場規則":policy,"可研究組數":len(g),"雙方≥10筆":len(strong),
                         "報酬改善組數":int((h["報酬差百分點"]>1e-9).sum()),
                         "回撤改善組數":int((h["回撤改善百分點"]>1e-9).sum()),
                         "兩者均改善":int(((h["報酬差百分點"]>1e-9)&(h["回撤改善百分點"]>1e-9)).sum()),
                         "報酬差中位數":h["報酬差百分點"].median(),"回撤改善中位數":h["回撤改善百分點"].median()})
        df=pd.DataFrame(rows)
        fig=go.Figure()
        fig.add_bar(x=df["出場規則"],y=df["報酬改善組數"],name="報酬改善")
        fig.add_bar(x=df["出場規則"],y=df["回撤改善組數"],name="回撤改善")
        fig.update_layout(barmode="group",height=340,margin=dict(l=10,r=10,t=15,b=10),yaxis_title="組數")
        st.plotly_chart(fig,width="stretch",key="q8_arch_fig")
        st.dataframe(df,hide_index=True,width="stretch")
        st.caption("改善為與同標的、同進場規則的 V7 比較；一組是標的×策略×規則，不是獨立交易。正的回撤改善表示最大回撤較小。少交易及零交易也納入可比較組數。")
        code=st.text_input("篩選股票代號（留空顯示全部）",key="q8_code_filter").strip().upper()
        if code: cases=cases[cases.code.str.upper()==code.split(".")[0]]
        st.dataframe(cases[["code","strategy","policy","資料狀態","淨報酬%","最大回撤%","平倉筆數","報酬差百分點","回撤改善百分點","比較證據"]].rename(columns={"code":"代號","strategy":"進場策略","policy":"出場規則"}),hide_index=True,width="stretch")
        st.markdown("### 資料品質與不通過項目")
        st.dataframe(quality[["code","market","有效日K","品質","原因"]].rename(columns={"code":"代號","market":"市場"}),hide_index=True,width="stretch")
        for note in report["limitations"]: st.caption("・"+note)
        st.caption("6945 轉板前的興櫃資料已排除；6814 未取得可核對日K。2330 與官方13日成交量未完全一致，故台股量價結論須再核對。")
        for filename,label in [("summary.json","版本與來源"),("policy_summary.csv","策略統計"),(f"cases_{market}.csv","所選市場完整比較"),("quality.csv","資料品質"),("market_regime.csv","市場環境統計")]:
            st.download_button(label+"下載",(root/filename).read_bytes(),file_name="JQ8-"+filename,key="q8_dl_"+filename)
        return
    code=_jq_research_input("q8")
    strategy=st.selectbox("固定進場策略",list(_JQ_STRATEGIES),key="q8_strategy")
    buy,sell=_jq_costs("q8")
    cfg=(code,strategy,buy,sell)
    if st.button("執行七種規則比較",key="q8_run",type="primary"):
        st.session_state.pop("q8_result",None)
        if not code: st.warning("請輸入代號。");return
        if code.split(".")[0]=="6814": st.warning("6814 為興櫃樣本，尚無經核對的成交模型，不套用一般次日開盤模擬。");return
        with st.spinner("讀取日K與市場基準，並行等待上限25秒…"):
            item=_jq_fetch_many([code],25,history="5y").get(code,{"error":"行情未取得"})
        if "error" in item: st.warning(item["error"]);return
        if code.split(".")[0]=="6945":
            item=dict(item);item["d"]=item["d"].loc["2026-06-05":]
            if item["d"].empty: st.warning("轉上櫃後尚無可用資料。");return
        d=item["d"];q=_qe_quality(item)
        if q["status"]=="資料不足":
            st.warning("；".join(q["reasons"]));return
        try:
            setup=_qe_safe_setup(item);sig,ex,ready,_=setup["rules"][strategy]
            start=80+int((len(d)-80)*.6)
            prepared=q8.prepare(d)
            results={k:q8.simulate(d,sig,ex,ready,setup["regime"],start,len(d),buy/100,sell/100,k,use_volume=item["ticker"] not in _JQ_INDEXES,prepared=prepared) for k in q8.SPECS}
            st.session_state["q8_result"]=(cfg,item,q,results,start)
        except (ValueError,KeyError) as err: st.warning("行情或必要規則資料不符："+str(err));return
    saved=st.session_state.get("q8_result")
    if not saved or saved[0]!=cfg: return
    _,item,q,results,start=saved
    _jq_source_caption(item)
    st.caption(f"歷史固定切分比較：{item['d'].index[start]:%Y-%m-%d} 起；基礎資料品質：{q['status']}。市場身分與還原行情尚未全面獨立核對。")
    if q["reasons"]: st.warning("；".join(q["reasons"]))
    base=results[q8.BASE];rows=[]
    for name,p in results.items():
        row={"規則":name,"狀態":"☑️ 可研究" if p["available"] else "⚠️ 資料不足","規則覆蓋%":round(p["coverage"]*100,1)}
        if p["available"]:
            row.update({"淨報酬%":p["return"],"最大回撤%":p["drawdown"],"平倉筆數":p["count"],"期末持倉":"有" if p["open"] else "無","報酬差百分點":p["return"]-base["return"] if base["available"] else None,"回撤改善百分點":p["drawdown"]-base["drawdown"] if base["available"] else None})
        rows.append(row)
    st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch")
    st.caption("停損為收盤觸發，下一有效開盤執行；跳空、漲跌停及低流動性可造成更大損失。單標的各自模擬，未計入完整市場微結構。")
    chosen=st.selectbox("查看進出場紀錄",list(q8.SPECS),key="q8_detail")
    st.caption(q8.SPECS[chosen])
    p=results[chosen]
    if not p["available"]: st.warning(p["reason"]);return
    trades=p["trades"];d=item["d"].iloc[start:]
    fig=go.Figure(go.Scatter(x=d.index,y=d.Close,name="還原收盤價"))
    if not trades.empty:
        fig.add_scatter(x=trades["進場日期"],y=trades["進場價"],mode="markers",marker=dict(symbol="triangle-up",size=10,color="#e35865"),name="模擬進場")
        fig.add_scatter(x=trades["出場日期"],y=trades["出場價"],mode="markers",marker=dict(symbol="triangle-down",size=10,color="#36a079"),name="模擬出場")
    fig.update_layout(height=360,margin=dict(l=10,r=10,t=10,b=10))
    st.plotly_chart(fig,width="stretch",key="q8_trade_fig")
    st.dataframe(trades,hide_index=True,width="stretch")
    if not trades.empty: st.download_button("交易紀錄 CSV",trades.to_csv(index=False).encode("utf-8-sig"),file_name="JQ8-trades.csv",key="q8_trades_dl")
    st.caption("三角標記為已平倉的歷史模擬成交，不是現時買賣建議。")


def _qe_render():
    st.subheader("🧪 完整量化研究引擎")
    st.caption("V7.0 / V8.0｜資料品質・大樣本・風險・進出場")
    mode=st.radio("研究模組",["批次研究","深度驗證","版本與追蹤","真實市場驗證","進出場研究"],horizontal=True,key="qe_mode",
                  format_func=lambda x:{"批次研究":"📚 批次研究","深度驗證":"🔬 深度驗證","版本與追蹤":"🗂️ 版本與追蹤","真實市場驗證":"📊 真實市場驗證","進出場研究":"📈 進出場研究"}[x])
    if mode=="批次研究": _qe_batch()
    elif mode=="深度驗證": _qe_deep()
    elif mode=="真實市場驗證": _qe_market_validation()
    elif mode=="進出場研究": _q8_render()
    else: _qe_versions()


def _jq_render():
    st.subheader("J 量化研究引擎")
    st.caption("V8.0｜量化研究・統計驗證・進出場與風險")
    page=st.radio("研究功能",["單股策略","規律驗證","跨市場雷達","前瞻實驗","研究會議","完整研究"],horizontal=True,key="jq6_page",label_visibility="collapsed",format_func=lambda x:{"單股策略":"📈 單股策略","規律驗證":"🔎 規律驗證","跨市場雷達":"🌐 跨市場雷達","前瞻實驗":"📋 前瞻實驗","研究會議":"👥 研究會議","完整研究":"🧪 完整研究"}[x])
    if page=="單股策略":
        _jq_single()
    elif page=="規律驗證":
        _jq_regularity_page()
    elif page=="跨市場雷達":
        _jq_scan()
    elif page=="前瞻實驗":
        _jq_forward()
    elif page=="完整研究":
        _qe_render()
    else:
        _jq_meeting()
    st.caption("研究限制：歷史還原價可能修訂；模擬可使用零碎部位，無實際漲跌停、停牌、容量、股息現金帳或逐筆滑價模型；資料可能未完整、無倖存偏差控制。門檻皆為研究假設，未證實獲利；不提供真實下單、自動調參或投資建議。")

if st.session_state.get("page_choice") == "AI 操盤室":
    st.header("AI 操盤室")
    _desk_mode = st.radio("操盤室功能", ["投資會議", "智能選股", "量化研究", "研究紀錄"], horizontal=True, key="desk_mode", label_visibility="collapsed", format_func=lambda x:{"投資會議":"👥 投資會議","智能選股":"🔍 智能選股","量化研究":"📊 量化研究","研究紀錄":"🗂️ 研究紀錄"}[x])
    if _desk_mode == "投資會議":
        idx_choice = st.selectbox("分析對象", ["個股（台股／美股）"] + list(_DESK_INDEXES), key="desk_index_choice")
        if idx_choice == "個股（台股／美股）":
            typed_desk = st.text_input("股票代號", value=st.session_state.get("stock_code", "2330"), key="desk_symbol", placeholder="2330 / 6814 / AAPL / NVDA")
            desk_code = typed_desk.strip().upper()
            if desk_code.endswith((".TW", ".TWO")):
                desk_code = desk_code.split(".")[0]
        else:
            desk_code = _DESK_INDEXES[idx_choice]
        st.caption("台股：上市／上櫃／興櫃；美股：AAPL、NVDA 等；大盤：可直接選擇。")
        if desk_code:
            _desk_render(desk_code, stock_names.get(desk_code, desk_code))
        else:
            st.info("請輸入代號。")
    elif _desk_mode == "量化研究":
        _jq_render()
    elif _desk_mode == "研究紀錄":
        _desk_records()
    else:
        st.header("選股器（上市為主，上櫃部分欄位缺）")
        st.caption(f"依證交所／櫃買中心公開資料篩選，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M}。僅供參考，不構成投資建議。")
        _preset = st.pills("大師選股（簡化版）",
                           ["自訂", "巴菲特", "葛拉漢", "彼得林區", "歐尼爾", "高股息", "法人跟單"],
                           default="自訂", key="screen_preset") or "自訂"
        _presets = {"巴菲特": (25, 2.0, 0, False),
                    "葛拉漢": (15, 3.0, -20, False),
                    "彼得林區": (30, 0.0, 10, True),
                    "歐尼爾": (40, 0.0, 20, True),
                    "高股息": (20, 5.0, -10, False),
                    "法人跟單": (60, 0.0, -50, True)}
        if _preset in _presets:
            _pe_max, _yield_min, _rev_min, _insti_buy = _presets[_preset]
            st.caption(f"{_preset}簡化條件：本益比≤{_pe_max}、殖利率≥{_yield_min}%、"
                       f"月營收年增≥{_rev_min}%"
                       + ("、法人買超" if _insti_buy else "")
                       + "。完整大師條件含負債比/ROE/自由現金流，需財報資料庫，"
                         "此為公開資料近似版，僅供參考。")
        else:
            _pe_max = st.slider("本益比上限", 5, 60, 20)
            _yield_min = st.slider("殖利率下限（%）", 0.0, 10.0, 3.0, step=0.5)
            _rev_min = st.slider("月營收年增下限（%）", -50, 100, 0, step=5)
            _insti_buy = st.checkbox("只要三大法人買超", value=True)
        with st.spinner("查詢選股資料…"):
            _screen = pd.DataFrame()
            for _d in reversed(pd.bdate_range(end=pd.Timestamp.now(tz="Asia/Taipei").date(), periods=5)):
                _screen = _screener_data(_d.strftime("%Y-%m-%d"))
                if not _screen.empty:
                    break
        if _screen.empty:
            st.info("選股資料暫時無法取得，請稍後再試。")
        else:
            _hit = _screen[
                (_screen["本益比"] > 0) & (_screen["本益比"] <= _pe_max)
                & (_screen["殖利率%"] >= _yield_min)
                & (_screen["月營收年增%"] >= _rev_min)]
            if _insti_buy:
                _hit = _hit[_hit["法人買賣超（張）"] > 0]
            _hit = _hit.sort_values("法人買賣超（張）", ascending=False)
            st.write(f"符合條件：{len(_hit)} 檔（顯示前 30 檔，依法人買賣超排序）")
            if _hit.empty:
                st.info("沒有符合條件的股票，放寬條件再試。")
            else:
                st.dataframe(_hit.head(30), hide_index=True, width="stretch")
                st.caption("點下方代號直接查看該股（含本益比河流圖，在基本財報頁）：")
                _top = list(_hit.head(9)["代號"])
                for _rs in range(0, len(_top), 3):
                    _cols = st.columns(3)
                    for _col, _code in zip(_cols, _top[_rs:_rs + 3]):
                        _nm = _hit.loc[_hit["代號"] == _code, "名稱"].iloc[0]
                        if _col.button(f"{_nm} {_code}", width="stretch",
                                       key=f"screen_{_code}"):
                            st.session_state["stock_code"] = _code
                            st.session_state["page_choice"] = "個股概況"
                            st.rerun()
    st.stop()

if st.session_state.get("page_choice") == "個股概況":
    _heatmap()
if st.session_state.get("page_choice") == "技術分析":
    _ta_opts = {"大盤加權指數":"^TWII","櫃買指數":"^TWOII","道瓊指數":"^DJI","那斯達克":"^IXIC","標普500":"^GSPC","台積電 2330":"2330","元大台灣50 0050":"0050","蘋果 AAPL":"AAPL","輝達 NVDA":"NVDA","比特幣 BTC":"BTC","以太幣 ETH":"ETH"}
    _ta_pick = st.selectbox("分析對象（大盤／個股／美股／ETF／加密貨幣）", list(_ta_opts), key="ta_pick")
    if st.button("分析這個", width="stretch"):
        st.session_state["stock_code"] = _ta_opts[_ta_pick]; st.rerun()
    st.caption("也可以在下面直接輸入代號：台股、ETF、美股、加密貨幣都可以分析。")
with st.form("stock_search", clear_on_submit=True, border=False):
    search_col, button_col = st.columns([4, 1])
    typed = search_col.text_input(
        "輸入股票代號",
        value="",
        placeholder=f"代號或公司名稱（目前 {st.session_state['stock_code']}）",
        label_visibility="collapsed",
        icon=":material/search:",
    )
    submitted = button_col.form_submit_button("查詢", width="stretch")

if submitted and typed.strip():
    _t=typed.strip(); _rk=_daily_ranking(); _m=_rk[_rk["名稱"].str.contains(_t,na=False)] if not _rk.empty else _rk; st.session_state["stock_code"]=str(_m.iloc[0]["代號"]) if len(_m) else _t.upper()
    st.session_state["fav_pills"] = (
        typed.strip().upper()
        if typed.strip().upper() in st.session_state.get("watchlist", [])
        else None)
    st.rerun()  # 讓搜尋框提示的「目前：代號」跟上剛查的股票

code = st.session_state["stock_code"]

timeframe = "日K" if st.session_state.get("page_choice") == "AI 操盤室" else (st.session_state.get("timeframe_pills") or "日K")

settings = {
    "5分": ("5d", "5m"),
    "15分": ("5d", "15m"),
    "30分": ("1mo", "30m"),
    "60分": ("1mo", "60m"),
    "日K": ("2y", "1d"),
    "週K": ("5y", "1wk"),
    "月K": ("10y", "1mo")
}

period, interval = settings[timeframe]

if timeframe == "日K":
    stock_code = code.split(".")[0]
    name = stock_code
    with st.spinner("查詢中…"):
        symbol, df = get_daily_history(stock_code)
    if df.empty:
        symbol, name, df = get_stock(code, period, interval)
else:
    symbol, name, df = get_stock(
        code, period, interval
    )       
if df.empty:
    st.error("無法取得股票資料，請確認代號或稍後再試。")
    st.stop()

shown_code = code.strip().upper().split(".")[0]
display_name = stock_names.get(shown_code)
if not display_name:
    try:
        _rk = _daily_ranking()
        _m = _rk[_rk["代號"] == shown_code]
        display_name = str(_m["名稱"].iloc[0]) if not _m.empty else shown_code
    except Exception:
        display_name = shown_code

# 我的最愛（點一下加入/移除，點晶片切換）
# 存檔方式（登入上線前）：寫進網址參數 ?fav=代號,代號，把連結加書籤/主畫面即可保留；
# 不收集任何個人資料。注意：分享連結時對方會看到你的最愛清單。
_fav_param = st.query_params.get("fav", "")
_url_favs = [c.upper() for c in _fav_param.split(",")
             if c.isalnum() and 3 <= len(c) <= 6][:30]
_url_fav_str = ",".join(_url_favs)
if "watchlist" not in st.session_state:
    st.session_state["watchlist"] = _url_favs
    st.session_state["_fav_url_seen"] = _url_fav_str
elif _url_fav_str and st.session_state.get("_fav_url_seen") != _url_fav_str:
    # 只在網址最愛變更時合併，刪除後才不會被舊網址加回來
    st.session_state["watchlist"] = list(dict.fromkeys(
        st.session_state["watchlist"] + _url_favs))[:30]
    st.session_state["_fav_url_seen"] = _url_fav_str
_watch = st.session_state["watchlist"]
_fav_str = ",".join(_watch)
if _fav_str and st.query_params.get("fav") != _fav_str:
    st.query_params["fav"] = _fav_str
    st.session_state["_fav_url_seen"] = _fav_str
elif not _fav_str and "fav" in st.query_params:
    del st.query_params["fav"]
    st.session_state["_fav_url_seen"] = ""
if st.session_state.get("page_choice") == "個股概況":
    _current = code.split(".")[0]
    _fav_cols = st.columns([2, 3])
    _fav_cols[0].markdown("**⭐ 我的最愛**")
    if _current in _watch:
        if _fav_cols[1].button(f"★ 已加入 {_current}（點此移除）", width="stretch"):
            st.session_state["watchlist"] = [c for c in _watch if c != _current]
            st.rerun()
    else:
        if _fav_cols[1].button(f"☆ 加入最愛 {_current}", width="stretch", type="primary"):
            _watch.append(_current)
            st.rerun()
    if _watch:
        _fav_pick = st.pills(
            "我的最愛（左右滑動選擇）",
            _watch,
            default=_current if _current in _watch else None,
            format_func=lambda c: f"★ {stock_names.get(c, c)} {c}",
            label_visibility="collapsed",
            key="fav_pills",
        )
        if _fav_pick and _fav_pick != _current:
            st.session_state["stock_code"] = _fav_pick
            st.rerun()
    with st.expander("我的最愛管理（點開展開）", expanded=False):
        if not _watch:
            st.caption("尚無最愛，點上方「加入最愛」。")
        if _watch:
            st.caption("點 ✕ 刪除最愛：")
            _del_cols = st.columns(3)
            for _i, _c in enumerate(list(_watch)):
                if _del_cols[_i % 3].button(f"✕ {stock_names.get(_c, _c)} {_c}", key=f"fav_del_{_c}", width="stretch"):
                    st.session_state["watchlist"] = [x for x in _watch if x != _c]
                    st.rerun()
if st.session_state.get("page_choice") == "個股概況":
    with st.expander("👤 登入／我的帳號（點開展開）", expanded=False):
        if not _login_ready:
            st.caption("登入尚未設定完成。目前不收集個人資料。")
        elif _user_email:
            st.write(f"已登入：{_user_email}")
            st.caption("最愛、投資筆記會自動同步到你的帳號，換裝置登入即可使用。"
                       "本站目前同步 email、最愛與筆記，不保存密碼。")
            _lc1, _lc2 = st.columns(2)
            if _lc1.button("登出", width="stretch"):
                st.logout()
            if _lc2.button("刪除我的全部資料", width="stretch"):
                from urllib.parse import quote as _q
                _del = _db_request("DELETE", f"user_data?email=eq.{_q(_user_email)}")
                if _del is None:
                    st.error("刪除失敗，請稍後再試。")
                else:
                    st.session_state["cloud_deleted_for"] = _user_email
                    st.session_state["watchlist"] = []
                    for _k in [k for k in st.session_state if k.startswith("note_")]:
                        del st.session_state[_k]
                    st.session_state.pop("cloud_last_sync", None)
                    st.success("已刪除雲端保存的全部資料。")
        else:
            st.caption("用 Google 帳號登入後，最愛、筆記跨裝置同步。"
                       "本站目前同步 email、最愛與筆記，不保存密碼、不賣資料。"
                       "未滿 18 歲請在家長或監護人同意下使用。")
            _consent = st.checkbox("我同意隱私權政策（見頁尾）並同意保存上述資料")
            if st.button("使用 Google 登入", width="stretch", disabled=not _consent):
                try:
                    st.login("google")
                except Exception:
                    st.error("登入暫時無法開始，請稍後再試。")

# 表頭固定用日K最新一筆，不隨K線週期改變（週K/月K/分K曾污染表頭、出現 nan）
_header_df = df
if timeframe != "日K":
    try:
        _hs, _hdf = get_daily_history(shown_code)
        if _hdf is not None and not _hdf.empty:
            _header_df = _hdf
    except Exception:
        pass
_header_df = _header_df.dropna(subset=["Close"])
if _header_df.empty:
    _header_df = df.dropna(subset=["Close"])
latest_price = float(_header_df["Close"].iloc[-1])
prev_price = float(_header_df["Close"].iloc[-2]) if len(_header_df) >= 2 else latest_price
change = latest_price - prev_price
change_pct = change / prev_price * 100 if prev_price else 0.0
volume = float(_header_df["Volume"].iloc[-1])
open_price = float(_header_df["Open"].iloc[-1])
high_price = float(_header_df["High"].iloc[-1])
low_price = float(_header_df["Low"].iloc[-1])
direction_color = "#d32f2f" if change > 0 else "#2e7d32" if change < 0 else "inherit"

_ma60_now = float(_header_df["Close"].rolling(60).mean().iloc[-1])
_amplitude = (high_price - low_price) / prev_price * 100 if prev_price else 0.0
_vs_ma60 = ((latest_price - _ma60_now) / _ma60_now * 100
            if pd.notna(_ma60_now) and _ma60_now else float("nan"))
_vs_ma60_text = f"{_vs_ma60:+.2f}%" if pd.notna(_vs_ma60) else "—"
_is_crypto = shown_code in ("BTC", "ETH", "SOL", "XRP", "DOGE", "PEPE")
_is_us = bool(symbol) and not str(symbol).endswith((".TW", ".TWO"))
_market_label = ("加密貨幣（USD）" if _is_crypto else "美股（USD）" if _is_us else
                 "上市" if str(symbol).endswith(".TW") else "上櫃")
_fp = lambda v: f"{v:,.10f}".rstrip("0").rstrip(".") if abs(v) < 1 else f"{v:,.2f}"
if st.session_state.get("page_choice") == "個股概況":
    st.html(
        f"""
        <div class="quote-head" aria-label="最後資料報價">
          <span class="stock-name">{display_name if display_name != shown_code else ""} {shown_code}</span>
          <span class="big-price" style="color:{direction_color}">{_fp(latest_price)}</span>
          <span class="chg" style="color:{direction_color}">{_fp(change)}　{change_pct:+.2f}%</span>
        </div>
        <div class="field-grid">
          <div><div class="lab">開盤</div><div class="val">{_fp(open_price)}</div></div>
          <div><div class="lab">昨收</div><div class="val">{_fp(prev_price)}</div></div>
          <div><div class="lab">最高</div><div class="val">{_fp(high_price)}</div></div>
          <div><div class="lab">最低</div><div class="val">{_fp(low_price)}</div></div>
          <div><div class="lab">成交量（{"顆" if _is_crypto else "股" if _is_us else "張·Yahoo"}）</div><div class="val">{volume if _is_crypto else volume / 1000:,.0f}</div></div>
          <div><div class="lab">振幅</div><div class="val">{_amplitude:.2f}%</div></div>
          <div><div class="lab">離季線</div><div class="val">{_vs_ma60_text}</div></div>
          <div><div class="lab">{_market_label}・資料日期</div>
            <div class="val">{_header_df.index[-1].strftime('%Y-%m-%d')}</div></div>
        </div>
        """
    )

    if True:
        with st.expander("日成交，最後5筆"):
            recent_official = _header_df.tail(5)[["Open", "High", "Low", "Close", "Volume"]].copy()
            recent_official.columns = ["開盤價", "最高價", "最低價", "收盤價", "成交股數"]
            st.dataframe(recent_official)

page = st.session_state["page_choice"]
# =========================
# 2. 技術指標計算
# =========================

df = df.copy()

df["MA5"] = df["Close"].rolling(5).mean()
df["MA20"] = df["Close"].rolling(20).mean()
df["MA60"] = df["Close"].rolling(60).mean()
df["MA10"] = df["Close"].rolling(10).mean()
df["MA120"] = df["Close"].rolling(120).mean()
df["MA240"] = df["Close"].rolling(240).mean()
df["EMA12"] = df["Close"].ewm(
    span=12, adjust=False
).mean()

df["EMA26"] = df["Close"].ewm(
    span=26, adjust=False
).mean()

df["DIF"] = df["EMA12"] - df["EMA26"]

df["Signal"] = df["DIF"].ewm(
    span=9, adjust=False
).mean()

df["Histogram"] = df["DIF"] - df["Signal"]
df["K"], df["D"] = _kd_series(df)
df["RSI"] = _rsi_series(df["Close"])
# 支撐與壓力：最近 20 根 K 線的最低點與最高點
recent = df.tail(20)
support = recent["Low"].min()
resistance = recent["High"].max()

# MACD 黃金交叉：DIF 由下往上穿過 Signal
golden_cross = (
    (df["DIF"].shift(1) <= df["Signal"].shift(1))
    & (df["DIF"] > df["Signal"])
)
# MACD 死亡交叉：DIF 由上往下穿過 Signal
death_cross = (
    (df["DIF"].shift(1) >= df["Signal"].shift(1))
    & (df["DIF"] < df["Signal"])
)


# =========================
# 3. K線與MACD圖表
# =========================
_is_tech = page == "技術分析"

if page == "大盤總覽":
    st.header("大盤總覽")
    with st.expander("今日我的雷達（點選開合）", expanded=False):
        st.caption("每天一分鐘，看懂市場和你的股票。僅供參考，非投資建議。")
        _fav=st.session_state.get("watchlist") or ["2330","0050"]
        if not st.session_state.get("watchlist"): st.caption("範例組合，加入最愛後會換成你的股票。")
        for _c in _fav[:5]:
            try:
                _sym,_d=get_daily_history(_c)
                if _d is not None and len(_d)>=21:
                    _chg=(float(_d["Close"].iloc[-1])/float(_d["Close"].iloc[-2])-1)*100
                    _vol=float(_d["Volume"].iloc[-1])/max(float(_d["Volume"].tail(20).mean()),1)
                    _ma20=float(_d["Close"].rolling(20).mean().iloc[-1]); _px=float(_d["Close"].iloc[-1])
                    st.write(f"**{_c}** {_chg:+.2f}%，量比 {_vol:.2f}，{'站上' if _px>_ma20 else '跌破'}月線。")
            except Exception: pass
        st.caption(f"資料來源：Yahoo Finance公開資料，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M} 台北時間。明日觀察：量能與月線得失。")
    for _idx_name, _idx_symbol in (("加權指數", "^TWII"), ("櫃買指數", "^TWOII"),
                                   ("道瓊工業指數", "^DJI"),
                                   ("那斯達克指數", "^IXIC"),
                                   ("標普500指數", "^GSPC")):
        _idx = _index_history(_idx_symbol)
        if _idx.empty and _idx_name == "櫃買指數":
            _idx = _tpex_index_history()
        if _idx.empty or len(_idx) < 2:
            st.info(f"{_idx_name}資料暫時無法取得。")
            continue
        _last = float(_idx["Close"].iloc[-1])
        _prev = float(_idx["Close"].iloc[-2])
        _chg = _last - _prev
        _pct = _chg / _prev * 100 if _prev else 0.0
        _color = "#d32f2f" if _chg > 0 else "#2e7d32" if _chg < 0 else "inherit"
        _close_only = (_idx_name == "櫃買指數" and float(_idx["Open"].iloc[-1]) == _last)
        _o_v = "—" if _close_only else f"{float(_idx['Open'].iloc[-1]):,.2f}"
        _h_v = "—" if _close_only else f"{float(_idx['High'].iloc[-1]):,.2f}"
        _l_v = "—" if _close_only else f"{float(_idx['Low'].iloc[-1]):,.2f}"
        st.html(f"""
        <div class="quote-head">
          <span class="stock-name">{_idx_name}</span>
          <span class="big-price" style="color:{_color}">{_last:,.2f}</span>
          <span class="chg" style="color:{_color}">{_chg:+,.2f}　{_pct:+.2f}%</span>
        </div>
        <div class="field-grid">
          <div><div class="lab">開盤</div><div class="val">{_o_v}</div></div>
          <div><div class="lab">最高</div><div class="val">{_h_v}</div></div>
          <div><div class="lab">最低</div><div class="val">{_l_v}</div></div>
          <div><div class="lab">資料日期</div><div class="val">{_idx.index[-1].strftime('%Y-%m-%d')}</div></div>
        </div>
        """)
        if _idx_name == "櫃買指數" and float(_idx["Open"].iloc[-1]) == _last:
            st.caption("櫃買指數官方備援資料僅提供收盤指數，開盤／最高／最低無資料。")
        _tail = _idx.tail(60)
        _has_ohlc = not (_tail["Open"] == _tail["Close"]).all()
        _has_vol = ("Volume" in _tail.columns
                    and float(_tail["Volume"].fillna(0).sum()) > 0)
        if _has_ohlc:
            _fig_idx = make_subplots(rows=2, cols=1, shared_xaxes=True,
                                     row_heights=[0.72, 0.28],
                                     vertical_spacing=0.04)
            _xdates = _tail.index.strftime("%Y-%m-%d")
            _fig_idx.add_trace(go.Candlestick(
                x=_xdates, open=_tail["Open"], high=_tail["High"],
                low=_tail["Low"], close=_tail["Close"], name="K線",
                increasing_line_color="#d32f2f",
                decreasing_line_color="#2e7d32"), row=1, col=1)
            for _ma, _mc in ((5, "#f4b400"), (20, "#7b1fa2"), (60, "#1565c0")):
                _fig_idx.add_trace(go.Scatter(
                    x=_xdates,
                    y=_idx["Close"].rolling(_ma).mean().tail(len(_tail)),
                    mode="lines", name=f"MA{_ma}",
                    line=dict(color=_mc, width=1.2)), row=1, col=1)
            if _has_vol:
                _vcol = ["#d32f2f" if c >= o else "#2e7d32"
                         for c, o in zip(_tail["Close"], _tail["Open"])]
                _fig_idx.add_trace(go.Bar(
                    x=_xdates, y=_tail["Volume"] / 1e8, name="成交量（億股）",
                    marker_color=_vcol), row=2, col=1)
            _fig_idx.update_layout(
                height=420, margin=dict(l=4, r=4, t=10, b=4),
                xaxis=dict(fixedrange=True, rangeslider=dict(visible=False),
                           type="category", nticks=6),
                xaxis2=dict(fixedrange=True, type="category", nticks=6),
                yaxis=dict(fixedrange=True, title="指數",
                           range=[float(_tail["Low"].min()) * 0.99,
                                  float(_tail["High"].max()) * 1.01]),
                yaxis2=dict(fixedrange=True, title="量（億股）"),
                legend=dict(orientation="h", y=1.08, x=0),
                showlegend=True)
        else:
            _fig_idx = go.Figure(go.Scatter(
                x=_tail.index, y=_tail["Close"], mode="lines",
                line=dict(color=_color if _chg != 0 else "#888", width=2)))
            _fig_idx.update_layout(
                height=260, margin=dict(l=4, r=4, t=10, b=4),
                xaxis=dict(fixedrange=True),
                yaxis=dict(fixedrange=True,
                           range=[float(_tail["Close"].min()) * 0.995,
                                  float(_tail["Close"].max()) * 1.005]))
        st.plotly_chart(_fig_idx, width="stretch",
                        config={"displayModeBar": False, "scrollZoom": False,
                                "doubleClick": False})
    _heatmap()
    st.subheader("上市漲跌幅排行")
    _rank = _daily_ranking()
    if _rank.empty:
        st.info("排行資料暫時無法取得，請稍後再試。")
    else:
        _cols = ["代號", "名稱", "收盤", "漲跌幅%"]
        st.markdown("**漲幅前 10**")
        st.dataframe(_rank.nlargest(10, "漲跌幅%")[_cols], hide_index=True,
                     width="stretch")
        st.markdown("**跌幅前 10**")
        st.dataframe(_rank.nsmallest(10, "漲跌幅%")[_cols], hide_index=True,
                     width="stretch")
        st.caption("來源：證券交易所公開資料，僅供參考，不構成投資建議。")
    st.subheader("三大法人合計（上市）")
    _mi = None
    _mi_day = None
    with st.spinner("查詢法人資料…"):
        for _d in reversed(df.index[-5:]):
            _mi = _market_insti(_d.strftime("%Y-%m-%d"))
            if _mi:
                _mi_day = _d
                break
    if not _mi:
        st.info("法人合計資料暫時無法取得，請稍後再試。")
    else:
        st.dataframe(pd.DataFrame({
            "法人": ["外資", "投信", "自營商", "合計"],
            "買賣超（張）": [f"{_mi[k]:+,.0f}" for k in ("外資", "投信", "自營商", "合計")],
        }), hide_index=True, width="stretch")
        st.caption(f"資料日期 {_mi_day:%Y-%m-%d}，來源：證交所公開資料加總，僅供參考，不構成投資建議。")

if page in ["個股概況", "技術分析"]:

    _draw_tool = st.session_state.get("draw_tool", "✖ 關閉")
    _draw_mode = _draw_tool not in (None, "✖ 關閉")
    _ov = st.pills("圖表工具",
                   ["趨勢線", "20日高點", "費波那契", "SMC"],
                   selection_mode="multi", key="overlay_pills") or []
    _show_trend = "趨勢線" in _ov
    _show_neck = "20日高點" in _ov
    _show_fib = "費波那契" in _ov
    _show_smc = "SMC" in _ov
    _ma_colors = {"MA5": "orange", "MA10": "blue", "MA20": "blue", "MA60": "violet", "MA120": "gray", "MA240": "gray"}
    show_ma = st.pills(
        "均線", list(_ma_colors),
        default=["MA5", "MA10", "MA20", "MA60"],
        selection_mode="multi",
        format_func=lambda m: f":{_ma_colors[m]}[{m}]") or []
    st.pills("K線週期", ["5分", "15分", "30分", "60分", "日K", "週K", "月K"], default="日K", key="timeframe_pills")
    if _draw_mode:
        st.caption("在圖上拖曳作畫；橡皮擦點一下要刪的圖形。"
                   "切換股票或重新整理後畫的線會消失。")

    chart_data = df.dropna(subset=["Open", "High", "Low", "Close"]).tail(120)
    chart_data = chart_data.copy()
    _intraday = timeframe in ("5分", "15分", "30分", "60分")
    chart_data.index = [(_d.strftime("%m-%d %H:%M") if _intraday and hasattr(_d, "strftime")
                         else str(_d)[:10]) for _d in chart_data.index]
    chart_data = chart_data[
        chart_data[["Open", "High", "Low", "Close"]].notna().all(axis=1)
    ]

    _macd_row = 4 if _is_tech else 2
    fig = make_subplots(
        rows=_macd_row,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=([0.50, 0.14, 0.16, 0.20] if _is_tech
                     else [0.72, 0.28])
    )

    fig.add_trace(
        go.Candlestick(
            x=chart_data.index,
            open=chart_data["Open"],
            high=chart_data["High"],
            low=chart_data["Low"],
            close=chart_data["Close"],
            increasing=dict(line=dict(color="#d32f2f", width=1.4),
                            fillcolor="#d32f2f"),
            decreasing=dict(line=dict(color="#2e7d32", width=1.4),
                            fillcolor="#2e7d32"),
            name="K線"
        ),
        row=1,
        col=1
    )

    ma_colors = {
        "MA5": "#e8a33d",
        "MA10": "#5aa9c9",
        "MA20": "#7a8fc7",
        "MA60": "#9a7bb8",
        "MA120": "brown",
        "MA240": "gray"
    }

    for ma in show_ma:
        fig.add_trace(
            go.Scatter(
                x=chart_data.index,
                y=chart_data[ma],
                name=ma,
                line=dict(color=ma_colors[ma], width=1.1)
            ),
            row=1,
            col=1
        )

    volume_colors = [
        "rgba(229,57,53,0.9)" if c >= o else "rgba(0,166,81,0.9)"
        for o, c in zip(
            chart_data["Open"],
            chart_data["Close"]
        )
    ]

    fig.add_trace(
        go.Bar(
            x=chart_data.index,
            y=chart_data["Volume"],
            marker_color=volume_colors,
            name="成交量",
            showlegend=False
        ),
        row=2,
        col=1
    )
    for _mv, _mvc in ((5, "#5aa9c9"), (20, "#e8a33d")):
        fig.add_trace(go.Scatter(
            x=chart_data.index,
            y=df["Volume"].rolling(_mv).mean().tail(len(chart_data)).values,
            name=f"MV{_mv}", showlegend=False,
            line=dict(color=_mvc, width=1.8)), row=2, col=1)

    if _is_tech:
        macd_colors = [
            "rgba(229,57,53,0.9)" if value >= 0 else "rgba(0,166,81,0.9)"
            for value in chart_data["Histogram"]
        ]

        fig.add_trace(
            go.Bar(
                x=chart_data.index,
                y=chart_data["Histogram"],
                marker_color=macd_colors,
                name="MACD柱狀圖",
                showlegend=False
            ),
            row=_macd_row,
            col=1
        )

        fig.add_trace(
            go.Scatter(
                x=chart_data.index,
                y=chart_data["DIF"],
                name="DIF",
                line=dict(color="#ffb300", width=1)
            ),
            row=_macd_row,
            col=1
        )

        fig.add_trace(
            go.Scatter(
                x=chart_data.index,
                y=chart_data["Signal"],
                name="訊號線",
                line=dict(color="#64b5f6", width=1)
            ),
            row=_macd_row,
            col=1
        )

        golden_data = chart_data[
            pd.Series(golden_cross.tail(len(chart_data)).values, index=chart_data.index).fillna(False)
        ]

        fig.add_trace(
            go.Scatter(
                x=golden_data.index,
                y=golden_data["DIF"],
                mode="markers",
                marker=dict(
                    color="red",
                    size=11,
                    symbol="triangle-up"
                ),
                name="黃金交叉",
                showlegend=False
            ),
            row=_macd_row,
            col=1
        )
        death_data = chart_data[
            pd.Series(death_cross.tail(len(chart_data)).values, index=chart_data.index).fillna(False)
        ]

        fig.add_trace(
            go.Scatter(
                x=death_data.index,
                y=death_data["DIF"],
                mode="markers",
                marker=dict(
                    color="green",
                    size=11,
                    symbol="triangle-down"
                ),
                name="死亡交叉",
                showlegend=False
            ),
            row=_macd_row,
            col=1
        )

    if _is_tech:
        for _kd_col, _kd_name, _kd_color in (
                ("K", "K", "orange"), ("D", "D", "deepskyblue")):
            fig.add_trace(
                go.Scatter(x=chart_data.index, y=chart_data[_kd_col],
                           name=_kd_name, showlegend=False,
                           line=dict(color=_kd_color, width=1.4)),
                row=3, col=1)
        for _level in (20, 80):
            fig.add_hline(y=_level, line_dash="dot", line_color="gray",
                          row=3, col=1)
        fig.update_yaxes(range=[0, 100], nticks=3, row=3, col=1)

    fig.update_layout(
        height=840 if _is_tech else 620,
        autosize=True,
        xaxis_rangeslider_visible=False,
        dragmode=False,
        margin=dict(l=4, r=4, t=58, b=4),
        font=dict(size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.01,
                    xanchor="left", x=0, font=dict(size=11),
                    tracegroupgap=2, itemwidth=30),
        hovermode="x unified",
    )
    # Price axis framed on the candles themselves (padded), so a far-away
    # MA120/MA240 can no longer squash the K-line out of sight.
    price_low = float(chart_data["Low"].min())
    price_high = float(chart_data["High"].max())
    pad = max((price_high - price_low) * 0.03, price_high * 0.003)
    fig.update_yaxes(range=[price_low - pad, price_high + pad],
                     nticks=7, tickformat=",.2f", row=1, col=1)
    # Volume axis never goes below zero (item 1), compact tick labels.
    volume_max = chart_data["Volume"].max()
    volume_max = float(volume_max) if pd.notna(volume_max) else 0.0
    fig.update_yaxes(range=[0, volume_max * 1.08 if volume_max else 1],
                     rangemode="nonnegative", nticks=4,
                     tickformat=".2s", row=2, col=1)
    if _is_tech:
        fig.update_yaxes(nticks=5, row=_macd_row, col=1)
    # Panel labels inside the plot instead of subplot titles.
    _panel_labels = [(2, "成交量")] + ([(3, "KD"), (4, "MACD")] if _is_tech else [])
    for row, label in _panel_labels:
        axis = "y" if row == 1 else f"y{row}"
        fig.add_annotation(text=label, xref="x domain", yref=f"{axis} domain",
                           x=0.005, y=0.97, showarrow=False,
                           font=dict(size=12), opacity=0.75)
    chart_days = pd.to_datetime(chart_data.index).normalize()

    all_days = pd.date_range(
        chart_days.min(),
        chart_days.max(),
        freq="D"
    )

    holiday_days = []

    if timeframe == "日K":
        holiday_days = [
            day.strftime("%Y-%m-%d")
            for day in all_days.difference(chart_days)
            if day.day_of_week < 5
        ]

    fig.update_xaxes(type="category", nticks=6)
    fig.update_xaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="gray",
        spikethickness=1,
        spikedash="dot"
    )

    fig.update_yaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="gray",
        spikethickness=1,
        spikedash="dot"
    )

    if _show_trend and len(chart_data) >= 20:
        _x = list(range(len(chart_data)))
        _coef = pd.Series(chart_data["Close"].values).rolling(1).mean()
        import numpy as _np
        _slope, _intercept = _np.polyfit(_x, chart_data["Close"].values, 1)
        fig.add_trace(go.Scatter(
            x=chart_data.index, y=_intercept + _slope * pd.Series(_x).values,
            mode="lines", name="趨勢線",
            line=dict(color="#1565c0", width=2, dash="dash")), row=1, col=1)
    if _show_neck:
        fig.add_hline(y=float(df["High"].tail(20).max()), line_dash="solid",
                      line_color="#7b1fa2", annotation_text="20日高點",
                      row=1, col=1)
    if _show_fib:
        _seg = df.tail(120)
        _hi, _lo = float(_seg["High"].max()), float(_seg["Low"].min())
        for _r in (0.236, 0.382, 0.5, 0.618):
            fig.add_hline(y=_hi - (_hi - _lo) * _r, line_dash="dot",
                          line_color="#f4b400",
                          annotation_text=f"Fib {_r:.3f}", row=1, col=1)
    if _show_smc and len(df) >= 30:
        _seg = df.tail(60)
        _ph = float(_seg["High"].iloc[:-5].max())
        _pl = float(_seg["Low"].iloc[:-5].min())
        fig.add_hline(y=_ph, line_dash="dash", line_color="#d32f2f",
                      annotation_text="區間前高", row=1, col=1)
        fig.add_hline(y=_pl, line_dash="dash", line_color="#2e7d32",
                      annotation_text="區間前低", row=1, col=1)
        _last = float(df["Close"].iloc[-1])
        if _last > _ph:
            fig.add_annotation(x=chart_data.index[-1], y=_last,
                               text="越過區間高點↑", showarrow=True,
                               font=dict(color="#d32f2f", size=13),
                               row=1, col=1)
        elif _last < _pl:
            fig.add_annotation(x=chart_data.index[-1], y=_last,
                               text="結構跌破↓", showarrow=True,
                               font=dict(color="#2e7d32", size=13),
                               row=1, col=1)
        _down = _seg[_seg["Close"] < _seg["Open"]]
        if not _down.empty:
            _ob = _down.iloc[-1]
            fig.add_shape(type="rect", xref="x", yref="y",
                          x0=_down.index[-1], x1=chart_data.index[-1],
                          y0=float(_ob["Low"]), y1=float(_ob["High"]),
                          fillcolor="rgba(21,101,192,0.18)",
                          line=dict(color="#1565c0", width=1),
                          row=1, col=1)
            fig.add_annotation(x=chart_data.index[-1],
                               y=float(_ob["High"]), text="最近下跌K棒區間",
                               showarrow=False,
                               font=dict(color="#1565c0", size=12),
                               row=1, col=1)
    fig.update_xaxes(fixedrange=True, nticks=5, showline=True,
                     linecolor="rgba(128,128,128,0.5)", mirror=True)
    _tick_idx = list(range(0, len(chart_data), max(1, len(chart_data) // 5)))[:6]
    fig.update_xaxes(tickmode="array",
                     tickvals=[chart_data.index[i] for i in _tick_idx],
                     ticktext=[str(chart_data.index[i])[5:] for i in _tick_idx])
    fig.update_yaxes(fixedrange=True, showline=True,
                     linecolor="rgba(128,128,128,0.5)", mirror=True,
                     gridcolor="rgba(128,128,128,0.18)")
    if _draw_mode:
        fig.update_layout(
            dragmode={"╱ 直線": "drawline", "▭ 方框": "drawrect",
                      "○ 圓形": "drawcircle", "🖊 自由畫": "drawopenpath",
                      "🧽 橡皮擦": "eraseshape"}.get(_draw_tool, "drawline"),
            newshape=dict(line_color="#d32f2f", line_width=2,
                          fillcolor="rgba(211,47,47,0.25)"))
        _chart_config = {
            "displayModeBar": True,
            "scrollZoom": False,
            "doubleClick": False,
            "modeBarButtonsToAdd": ["drawline", "drawrect", "drawcircle",
                                    "drawopenpath", "eraseshape"],
            "modeBarButtonsToRemove": ["zoom", "pan", "select", "lasso2d",
                                       "zoomIn", "zoomOut", "autoScale",
                                       "resetScale", "toImage"],
        }
    else:
        fig.update_layout(dragmode=False)
        _chart_config = {"displayModeBar": True, "scrollZoom": True,
                         "doubleClick": "reset"}
    st.plotly_chart(fig, width="stretch", config=_chart_config)


    if page == "個股概況":
        _support_levels, _resistance_levels = _support_resistance_levels(
            df, latest_price)
        with st.expander("支撐壓力（點選開合）", expanded=True):
            _sr_rows = ""
            for _level in _resistance_levels:
                _sr_rows += (f'<div class="row"><span>壓力</span>'
                             f'<span style="color:#d32f2f">{_level:,.2f}</span></div>')
            _sr_rows += (f'<div class="row cur"><span>現價</span>'
                         f'<span style="color:{direction_color}">'
                         f'{_fp(latest_price)}</span></div>')
            for _level in _support_levels:
                _sr_rows += (f'<div class="row"><span>支撐</span>'
                             f'<span style="color:#2e7d32">{_level:,.2f}</span></div>')
            st.html(f'<div class="sr-card">{_sr_rows}</div>')
            st.caption("以近 60 根 K 線成交量集中的價格區間估算，僅供參考。")

def _render_insti_summary():
    _market = "TWSE" if str(symbol).endswith(".TW") else "TPEX"
    _insti = pd.DataFrame()
    with st.spinner("查詢法人資料…"):
        for _d in reversed(df.index[-5:]):  # 先查最新一天，沒有才往前找
            _insti = get_insti_history(
                _market, shown_code, (_d.strftime("%Y-%m-%d"),))
            if not _insti.empty:
                break
    if _insti.empty:
        st.info("法人資料暫時無法取得，請稍後再試。")
    else:
        _row = _insti.iloc[-1]
        _src = "證交所" if _market == "TWSE" else "櫃買中心"
        st.dataframe(pd.DataFrame({
            "法人": ["外資", "投信", "自營商", "合計"],
            "買進（張）": [_row["外資買進"], _row["投信買進"],
                          _row["自營商買進"], _row["外資買進"] + _row["投信買進"] + _row["自營商買進"]],
            "賣出（張）": [_row["外資賣出"], _row["投信賣出"],
                          _row["自營商賣出"], _row["外資賣出"] + _row["投信賣出"] + _row["自營商賣出"]],
            "買賣超（張）": [_row["外資買賣超"], _row["投信買賣超"],
                            _row["自營商買賣超"], _row["合計買賣超"]],
        }), hide_index=True, width="stretch")
        st.caption(f"資料日期 {_row['日期']:%Y-%m-%d}，來源：{_src}。")


if page == "個股概況":
    st.selectbox("畫筆選單", ["✖ 關閉", "╱ 直線", "▭ 方框", "○ 圓形",
                      "🖊 自由畫", "🧽 橡皮擦"], key="draw_tool")
    with st.expander("三大法人摘要（點選展開）", expanded=True):
        if _is_us:
            st.info("三大法人為台股專屬資料，美股不適用。")
        else:
            _render_insti_summary()

    with st.expander("指標與成交量（點選展開）", expanded=True):
        _k_ser, _d_ser = _kd_series(df)
        _rsi_now = float(_rsi_series(df["Close"]).iloc[-1])
        _vol5 = float(df["Volume"].tail(5).mean())
        _vol20 = float(df["Volume"].tail(20).mean())
        _vol_ratio = (volume / _vol5) if _vol5 else float("nan")
        _ma20_now = float(df["Close"].rolling(20).mean().iloc[-1])
        _bias20 = ((latest_price - _ma20_now) / _ma20_now * 100
                   if pd.notna(_ma20_now) and _ma20_now else float("nan"))
        _dif_now = float(df["DIF"].iloc[-1]) if "DIF" in df else float("nan")
        st.html(f"""
        <div class="field-grid">
          <div><div class="lab">RSI(14)</div><div class="val">{_rsi_now:.1f}</div></div>
          <div><div class="lab">KD</div><div class="val">K {float(_k_ser.iloc[-1]):.1f}／D {float(_d_ser.iloc[-1]):.1f}</div></div>
          <div><div class="lab">MACD DIF</div><div class="val">{_dif_now:+.2f}</div></div>
          <div><div class="lab">月線乖離</div><div class="val">{_bias20:+.2f}%</div></div>
          <div><div class="lab">今日量（{"顆" if _is_crypto else "股" if _is_us else "張"}）</div><div class="val">{volume if (_is_crypto or _is_us) else volume / 1000:,.0f}</div></div>
          <div><div class="lab">量比（對5日均量）</div><div class="val">{_vol_ratio:.2f} 倍</div></div>
          <div><div class="lab">5日均量（張）</div><div class="val">{_vol5 / 1000:,.0f}</div></div>
          <div><div class="lab">20日均量（張）</div><div class="val">{_vol20 / 1000:,.0f}</div></div>
        </div>
        """)
        st.caption("指標依目前選擇的K線週期計算，僅供參考，不構成投資建議。")

    with st.expander("均線數值（點選展開）", expanded=True):
                _ma_cells = []
                for _n in (5, 10, 20, 60, 120, 240):
                    _ser = df["Close"].rolling(_n).mean()
                    if len(_ser.dropna()) >= 2:
                        _v, _pv = float(_ser.iloc[-1]), float(_ser.iloc[-2])
                        _arrow = "↑" if _v > _pv else "↓" if _v < _pv else "→"
                        _ma_cells.append(
                            f'<div><div class="lab">MA{_n}</div>'
                            f'<div class="val">{_v:,.2f}{_arrow}</div></div>')
                if _ma_cells:
                    st.html('<div class="field-grid">' + "".join(_ma_cells) + "</div>")
                _ema_cells = []
                for _n in (5, 10, 20, 30, 60):
                    _ser = df["Close"].ewm(span=_n, adjust=False).mean()
                    if len(_ser) >= 2:
                        _v, _pv = float(_ser.iloc[-1]), float(_ser.iloc[-2])
                        _arrow = "↑" if _v > _pv else "↓" if _v < _pv else "→"
                        _ema_cells.append(
                            f'<div><div class="lab">EMA{_n}</div>'
                            f'<div class="val">{_v:,.2f}{_arrow}</div></div>')
                if _ema_cells:
                    st.html('<div class="field-grid">' + "".join(_ema_cells) + "</div>")

    with st.expander("五檔報價（點選展開）", expanded=True):
                if _is_us:
                    st.info("五檔報價為台股專屬資料，美股不適用。")
                else:
                    _five = _five_levels(shown_code, "TWSE" if str(symbol).endswith(".TW") else "TPEX")
                    if not _five:
                        st.info("五檔資料暫時無法取得（非交易時段或官方資料延遲時會如此）。")
                    else:
                        _rows = []
                        for _i in range(5):
                            _b = _five["bid"][_i] if _i < len(_five["bid"]) else ("—", "—")
                            _a = _five["ask"][_i] if _i < len(_five["ask"]) else ("—", "—")
                            _rows.append({"委買量（張）": _b[1], "買價": _b[0],
                                          "賣價": _a[0], "委賣量（張）": _a[1]})
                        st.dataframe(pd.DataFrame(_rows), hide_index=True,
                                     width="stretch")
                        st.caption(f"來源：證券交易所公開資料，時間 {_five['time']}，"
                                   "可能延遲，僅供參考。")

    with st.expander("盤中走勢（點選展開）", expanded=True):
                try:
                    _intra = _intraday(symbol)
                except Exception:
                    _intra = pd.DataFrame()
                if _intra.empty or len(_intra) < 5:
                    st.info("盤中走勢暫時無法取得（非交易時段或資料延遲時會如此）。")
                else:
                    _fig_i = make_subplots(rows=2, cols=1, shared_xaxes=True,
                                           row_heights=[0.72, 0.28],
                                           vertical_spacing=0.04)
                    _icol = "#d32f2f" if float(_intra["Close"].iloc[-1]) >= prev_price else "#2e7d32"
                    _fig_i.add_trace(go.Scatter(
                        x=_intra.index, y=_intra["Close"], mode="lines",
                        name="價格", line=dict(color=_icol, width=1.6),
                        fill="tozeroy"), row=1, col=1)
                    _fig_i.add_hline(y=prev_price, line_dash="dash",
                                     line_color="#888", row=1, col=1)
                    if "Volume" in _intra.columns:
                        _fig_i.add_trace(go.Bar(
                            x=_intra.index, y=_intra["Volume"] / 1000,
                            name="量（張）", marker_color="#f4b400"), row=2, col=1)
                    _fig_i.update_layout(
                        height=380, margin=dict(l=4, r=4, t=10, b=4),
                        xaxis=dict(fixedrange=True), xaxis2=dict(fixedrange=True),
                        yaxis=dict(fixedrange=True, title="價格",
                                   range=[float(_intra["Close"].min()) * 0.998,
                                          float(_intra["Close"].max()) * 1.002]),
                        yaxis2=dict(fixedrange=True, title="量（張）"),
                        showlegend=False)
                    st.plotly_chart(_fig_i, width="stretch",
                                    config={"displayModeBar": False,
                                            "scrollZoom": False, "doubleClick": False})
                    st.caption("來源：Yahoo Finance，可能延遲，僅供參考。")

    with st.expander("累計漲跌（點選展開）", expanded=True):
                _long = _long_history(symbol)
                if _long.empty:
                    st.info("累計漲跌資料暫時無法取得。")
                else:
                    _now = float(_long["Close"].iloc[-1])
                    _periods = [("週", 5), ("月", 21), ("季", 63), ("半年", 126),
                                ("1年", 252), ("3年", 756), ("5年", 1260)]
                    _rows = []
                    for _label, _days in _periods:
                        _seg = _long.tail(_days)
                        if len(_seg) < 2:
                            continue
                        _base = float(_seg["Close"].iloc[0])
                        _rows.append({
                            "區間": _label,
                            "最高價": round(float(_seg["High"].max()), 2),
                            "最低價": round(float(_seg["Low"].min()), 2),
                            "漲跌幅%": round((_now / _base - 1) * 100, 2) if _base else None,
                        })
                    _ytd = _long[_long.index.year == _long.index[-1].year]
                    if len(_ytd) >= 2:
                        _base = float(_ytd["Close"].iloc[0])
                        _rows.insert(4, {
                            "區間": "今年",
                            "最高價": round(float(_ytd["High"].max()), 2),
                            "最低價": round(float(_ytd["Low"].min()), 2),
                            "漲跌幅%": round((_now / _base - 1) * 100, 2) if _base else None,
                        })
                    st.dataframe(pd.DataFrame(_rows), hide_index=True, width="stretch")
                    st.caption("以收盤價計算，來源：Yahoo Finance，僅供參考，不構成投資建議。")

    with st.expander("個股新聞（點選展開）", expanded=True):
                with st.spinner("查詢新聞…"):
                    _news = _stock_news(shown_code, display_name)
                if not _news:
                    st.info("新聞暫時無法取得，請稍後再試。")
                else:
                    for _n in _news:
                        _meta = "・".join(x for x in (_n["source"], _n["date"][:25]) if x)
                        st.markdown(f"- [{_n['title']}]({_n['link']})" + (f"  \n  {_meta}" if _meta else ""))
                    st.caption("新聞標題來自各媒體，點標題看原文；本站不轉載內文，內容以原媒體為準。")


def _recent_days(count=10):
    _days = pd.DatetimeIndex(df.index).normalize().unique().sort_values()
    return tuple(d.strftime("%Y-%m-%d") for d in _days[-count:])


_market_code = "TWSE" if str(symbol).endswith(".TW") else "TPEX"
_source_name = "證交所" if _market_code == "TWSE" else "櫃買中心"

if page == "法人動態":
    st.header("法人動態（三大法人買賣超）"); st.caption("單位：張，四捨五入後合計可能差1張。來源：證交所／櫃買中心官方資料。")
    if _is_us:
        st.info("三大法人為台股專屬資料，美股不適用。")
    with st.spinner("查詢法人資料…"):
        _insti = (pd.DataFrame() if _is_us else
                  get_insti_history(_market_code, shown_code, _recent_days(10)))
    if _insti.empty:
        st.info("法人資料暫時無法取得（興櫃股或官方資料尚未更新時會如此），"
                "請稍後再試。")
    else:
        _row = _insti.iloc[-1]
        st.subheader(f"最新一日：{_row['日期']:%Y-%m-%d}")
        st.dataframe(pd.DataFrame({
            "法人": ["外資", "投信", "自營商", "合計"],
            "買進（張）": [_row["外資買進"], _row["投信買進"],
                          _row["自營商買進"], _row["外資買進"] + _row["投信買進"] + _row["自營商買進"]],
            "賣出（張）": [_row["外資賣出"], _row["投信賣出"],
                          _row["自營商賣出"], _row["外資賣出"] + _row["投信賣出"] + _row["自營商賣出"]],
            "買賣超（張）": [_row["外資買賣超"], _row["投信買賣超"],
                            _row["自營商買賣超"], _row["合計買賣超"]],
        }), hide_index=True, width="stretch")
        if len(_insti) >= 2:
            _fig = go.Figure()
            for _col, _color in (("外資買賣超", "#d32f2f"),
                                 ("投信買賣超", "orange"),
                                 ("自營商買賣超", "deepskyblue")):
                _fig.add_trace(go.Bar(x=_insti["日期"], y=_insti[_col],
                                      name=_col.replace("買賣超", ""),
                                      marker_color=_color))
            _fig.update_layout(barmode="group", height=380,
                               legend=dict(orientation="h", y=1.08),
                               margin=dict(l=4, r=4, t=40, b=4),
                               yaxis_title="買賣超（張）",
                               yaxis=dict(rangemode="tozero", fixedrange=True),
                               xaxis=dict(fixedrange=True))
            st.plotly_chart(_fig, width="stretch",
                            config={"displayModeBar": False,
                                    "scrollZoom": False, "doubleClick": False})
        _net5 = float(_insti["合計買賣超"].tail(5).sum())
        _direction = "買超" if _net5 > 0 else "賣超" if _net5 < 0 else "持平"
        with st.expander("法人買賣超排行（個股／ETF）", expanded=False):
            _sd3 = pd.DataFrame()
            for _back in range(7):
                _sd3 = _screener_data(str((pd.Timestamp.now() - pd.Timedelta(days=_back)).date()))
                if not _sd3.empty and _sd3["法人買賣超（張）"].notna().any(): break
            if _sd3.empty:
                st.info("排行資料暫時無法取得。")
            else:
                _q=st.text_input("搜尋 ETF 代號或名稱"); _cat = st.selectbox("分類", ["個股", "ETF"], key="insti_cat")
                _sd3 = _sd3.dropna(subset=["法人買賣超（張）"])
                _f = _sd3[_sd3["代號"].str.startswith("00")] if _cat == "ETF" else _sd3[~_sd3["代號"].str.startswith("00")]
                st.markdown("**買超前 10**")
                st.dataframe(_f.nlargest(10, "法人買賣超（張）")[["代號", "名稱", "法人買賣超（張）"]], hide_index=True, width="stretch")
                st.markdown("**賣超前 10**")
                st.dataframe(_f.nsmallest(10, "法人買賣超（張）")[["代號", "名稱", "法人買賣超（張）"]], hide_index=True, width="stretch")
        st.subheader("籌碼健檢")
        st.write(f"三大法人近 {min(5, len(_insti))} 日合計{_direction} "
                 f"{abs(_net5):,.0f} 張；最新一日外資買賣超 "
                 f"{_row['外資買賣超']:+,.0f} 張、投信 "
                 f"{_row['投信買賣超']:+,.0f} 張、自營商 "
                 f"{_row['自營商買賣超']:+,.0f} 張。")
        st.caption(f"來源：{_source_name}公開資料，僅供參考，不構成投資建議。")
        st.subheader("集保大戶持股")
        with st.spinner("查詢集保資料…"):
            _tdcc = _tdcc_holders(shown_code)
        if _tdcc:
            st.write(f"400 張以上大戶持股 {_tdcc['big_pct']:.2f}%；"
                     f"100 張以下持股 {_tdcc['retail_pct']:.2f}%；"
                     f"股東人數 {_tdcc['holders']:,.0f} 人"
                     f"（資料日期 {_tdcc['date']}）。")
            st.caption("來源：臺灣集中保管結算所開放資料（每週更新），"
                       f"資料為最近交易日，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M}。僅供參考，不構成投資建議。")
        else:
            st.info("集保資料暫時無法取得，請稍後再試。")

if page == "資券變化":
    st.header("資券變化（融資融券）"); st.caption("使用率＝餘額÷次一營業日限額，官方公開資料。")
    if _is_us:
        st.info("融資融券為台股專屬資料，美股不適用。")
    with st.spinner("查詢資券資料…"):
        _margin = (pd.DataFrame() if _is_us else
                   get_margin_history(_market_code, shown_code, _recent_days(10)))
    if _margin.empty:
        st.info("資券資料暫時無法取得（興櫃股或官方資料尚未更新時會如此），"
                "請稍後再試。")
    else:
        _row = _margin.iloc[-1]
        st.subheader(f"最新一日：{_row['日期']:%Y-%m-%d}")
        st.dataframe(pd.DataFrame({
            "項目": ["融資", "融券"],
            "買進（張）": [_row["融資買進"], _row["融券買進"]],
            "賣出（張）": [_row["融資賣出"], _row["融券賣出"]],
            "餘額（張）": [_row["融資餘額"], _row["融券餘額"]],
            "使用率（%）": [
                f"{_row['融資使用率']:.2f}" if _row["融資使用率"] else "—",
                f"{_row['融券使用率']:.2f}" if _row["融券使用率"] else "—"],
        }), hide_index=True, width="stretch")
        if len(_margin) >= 2:
            _fig = go.Figure()
            _fig.add_trace(go.Scatter(x=_margin["日期"], y=_margin["融資餘額"],
                                      name="融資餘額", line=dict(color="#d32f2f")))
            _fig.add_trace(go.Scatter(x=_margin["日期"], y=_margin["融券餘額"],
                                      name="融券餘額",
                                      line=dict(color="#2e7d32"), yaxis="y2"))
            _fig.update_layout(
                height=380, legend=dict(orientation="h", y=1.08),
                margin=dict(l=4, r=4, t=40, b=4),
                yaxis=dict(title="融資餘額（張）", fixedrange=True,
                           range=[float(_margin["融資餘額"].min()) * 0.98,
                                  float(_margin["融資餘額"].max()) * 1.02]),
                yaxis2=dict(title="融券餘額（張）", overlaying="y", side="right",
                            fixedrange=True, rangemode="nonnegative",
                            range=[0, max(float(_margin["融券餘額"].max()) * 1.2, 1)]),
                xaxis=dict(fixedrange=True))
            st.plotly_chart(_fig, width="stretch",
                            config={"displayModeBar": False,
                                    "scrollZoom": False, "doubleClick": False})
            _fin_change = float(_margin["融資餘額"].iloc[-1]
                                - _margin["融資餘額"].iloc[0])
            st.write(f"近 {len(_margin)} 日融資餘額"
                     f"{'增加' if _fin_change > 0 else '減少' if _fin_change < 0 else '持平'} "
                     f"{abs(_fin_change):,.0f} 張。")
        st.caption(f"來源：{_source_name}公開資料，僅供參考，不構成投資建議。")

if page == "基本財報":
                st.header("基本財報")
                _sup_lv, _res_lv = _support_resistance_levels(df, latest_price)
                _insti_net5 = None
                try:
                    _insti_h = get_insti_history(
                        _market_code, shown_code, _recent_days(5))
                    if not _insti_h.empty:
                        _insti_net5 = float(_insti_h["合計買賣超"].sum())
                except Exception:
                    _insti_net5 = None
                _highlights, _risks = _highlight_risk(
                    df, latest_price, _sup_lv, _res_lv, _insti_net5)
                st.subheader("投資亮點／風險")
                st.caption("系統依公開資料自動整理，僅供參考，不構成投資建議。")
                _hl_col, _risk_col = st.columns(2)
                with _hl_col:
                    st.markdown("**🔴 亮點**")
                    if _highlights:
                        for _item in _highlights:
                            st.write(f"・{_item}")
                    else:
                        st.write("・目前無明顯亮點訊號")
                with _risk_col:
                    st.markdown("**🟢 風險**")
                    if _risks:
                        for _item in _risks:
                            st.write(f"・{_item}")
                    else:
                        st.write("・目前無明顯風險訊號")
                st.subheader("基本資料")
                with st.spinner("查詢基本資料…"):
                    _fund = _fundamentals(symbol)
                _info = _fund.get("info") or {}

                def _fmt(v, kind="num"):
                    if v is None or (isinstance(v, float) and pd.isna(v)):
                        return "—"
                    if kind == "pct":
                        return f"{v:.2f}%" if abs(v) > 1 else f"{v * 100:.2f}%"
                    if kind == "big":
                        if abs(v) >= 1e12:
                            return f"{v / 1e12:.2f} 兆"
                        if abs(v) >= 1e8:
                            return f"{v / 1e8:.1f} 億"
                        return f"{v:,.0f}"
                    return f"{v:,.2f}"

                _fields = [
                    ("本益比（Yahoo近四季）", _fmt(_info.get("trailingPE"))),
                    ("股價淨值比", _fmt(_info.get("priceToBook"))),
                    ("殖利率", _fmt((_info.get("trailingAnnualDividendYield") or 0) * 100) + "%" if _info.get("trailingAnnualDividendYield") else "—"),
                    ("EPS（Yahoo近四季）", _fmt(_info.get("trailingEps"))),
                    ("ROE", _fmt((_info.get("returnOnEquity") or 0) * 100) + "%" if _info.get("returnOnEquity") is not None else "—"),
                    ("毛利率", _fmt(_info.get("grossMargins"), "pct")),
                    ("營益率", _fmt(_info.get("operatingMargins"), "pct")),
                    ("淨利率", _fmt(_info.get("profitMargins"), "pct")),
                    ("負債權益比", _fmt(_info.get("debtToEquity"))),
                    ("市值（美元）" if _is_us else "市值（元）", _fmt(_info.get("marketCap"), "big")),
                    ("流通股數", _fmt(_info.get("sharesOutstanding"), "big")),
                    ("52週高／低", f"{_fmt(_info.get('fiftyTwoWeekHigh'))}／{_fmt(_info.get('fiftyTwoWeekLow'))}"),
                ]
                _cells = "".join(
                    f'<div><div class="lab">{k}</div><div class="val">{v}</div></div>'
                    for k, v in _fields)
                st.html(f'<div class="field-grid">{_cells}</div>')
                _sector = "・".join(x for x in (_info.get("sector"),
                                               _info.get("industry")) if x)
                if _sector:
                    st.caption(f"產業分類：{_sector}（Yahoo Finance 分類）")

                st.subheader("近年財報")
                _annual = _fund.get("annual")
                if _annual is None or _annual.empty:
                    st.info("近年財報暫時無法取得，請稍後再試。")
                else:
                    _rows = {}
                    for _aliases, _zh in (
                            (("Total Revenue", "Operating Revenue"), "營收"),
                            (("Gross Profit",), "毛利"),
                            (("Operating Income",), "營業利益"),
                            (("Net Income", "Net Income Common Stockholders"), "淨利"),
                            (("Diluted EPS", "Basic EPS"), "EPS")):
                        for _a in _aliases:
                            if _a in _annual.index:
                                _rows[_a] = _zh
                                break
                    _cols = list(_annual.columns[:4])
                    _table = {}
                    for _en, _zh in _rows.items():
                        if _en in _annual.index:
                            _table[_zh] = [
                                (f"{_annual.loc[_en, c] / 1e8:,.1f} 億"
                                 if "EPS" not in _en
                                 else f"{_annual.loc[_en, c]:,.2f}")
                                if pd.notna(_annual.loc[_en, c]) else "—"
                                for c in _cols]
                    try:
                        _eps_y = _eps_table(symbol)
                        if not _eps_y.empty:
                            _eps_y = _eps_y.copy()
                            _eps_y["年"] = _eps_y.index.year
                            _eps_sum = _eps_y.groupby("年")["Reported EPS"].sum()
                            _table["EPS（公告年加總）"] = [
                                f"{_eps_sum.get(pd.Timestamp(c).year, float('nan')):,.2f}"
                                if pd.Timestamp(c).year in _eps_sum else "—"
                                for c in _cols]
                    except Exception:
                        pass
                    if _table:
                        st.dataframe(pd.DataFrame(
                            _table,
                            index=[pd.Timestamp(c).strftime("%Y") + "年"
                                   for c in _cols]).T,
                            width="stretch")
                        st.caption(f"金額單位：{'美元' if _is_us else '新台幣'}億元（EPS 為{'美元' if _is_us else '元'}）。來源：Yahoo Finance 公開財報資料，僅供參考。")
                    _rev_key = next((k for k in ("Total Revenue", "Operating Revenue")
                                     if k in _annual.index), None)
                    _net_key = next((k for k in ("Net Income", "Net Income Common Stockholders")
                                     if k in _annual.index), None)
                    if _rev_key and _net_key:
                        _years = [pd.Timestamp(c).strftime("%Y")
                                  for c in reversed(_cols)]
                        _fig_fin = go.Figure()
                        _fig_fin.add_trace(go.Bar(
                            x=_years, name="營收（億）",
                            y=[_annual.loc[_rev_key, c] / 1e8
                               for c in reversed(_cols)],
                            marker_color="#1976d2"))
                        _fig_fin.add_trace(go.Bar(
                            x=_years, name="淨利（億）",
                            y=[_annual.loc[_net_key, c] / 1e8
                               for c in reversed(_cols)],
                            marker_color="#d32f2f"))
                        _fig_fin.update_layout(
                            barmode="group", height=340,
                            legend=dict(orientation="h", y=1.08),
                            margin=dict(l=4, r=4, t=40, b=4),
                            xaxis=dict(fixedrange=True),
                            yaxis=dict(fixedrange=True))
                        st.plotly_chart(
                            _fig_fin, width="stretch",
                            config={"displayModeBar": False,
                                    "scrollZoom": False,
                                    "doubleClick": False})

                st.subheader("月營收")
                with st.spinner("查詢月營收…"):
                    _rev = (None if _is_us else
                            _monthly_revenue(shown_code, _market_code))
                if not _rev:
                    st.info("月營收資料暫時無法取得，請稍後再試。")
                else:
                    def _rv(*keys):
                        for _k in keys:
                            if _rev.get(_k) not in (None, ""):
                                return str(_rev[_k])
                        return "—"

                    def _rv_money(*keys):
                        _v = _num(_rv(*keys))
                        return f"{_v / 1e5:,.1f} 億" if pd.notna(_v) else "—"

                    def _rv_pct(*keys):
                        _v = _num(_rv(*keys))
                        return f"{_v:+.2f}%" if pd.notna(_v) else "—"
                    _rev_cells = "".join(
                        f'<div><div class="lab">{k}</div><div class="val">{v}</div></div>'
                        for k, v in [
                            ("資料年月", _rv("資料年月")),
                            ("當月營收", _rv_money("營業收入-當月營收")),
                            ("月增率", _rv_pct("營業收入-上月比較增減(%)")),
                            ("年增率", _rv_pct("營業收入-去年同月增減(%)")),
                            ("累計營收", _rv_money("累計營業收入-當月累計營收")),
                            ("累計年增率", _rv_pct("累計營業收入-前期比較增減(%)")),
                        ])
                    st.html(f'<div class="field-grid">{_rev_cells}</div>')
                    st.caption("來源：公開資訊觀測站月營收公告，僅供參考。")

                with st.expander("資產負債表（近年）（點選展開）", expanded=False):
                    _bs = _fund.get("balance")
                    if _bs is None or _bs.empty:
                        st.info("資產負債表資料暫時無法取得（ETF 或資料未公開時會如此）。")
                    else:
                        _bs_rows = {}
                        for _aliases, _zh in (
                                (("Total Assets",), "總資產"),
                                (("Total Liabilities Net Minority Interest", "Total Liabilities"), "總負債"),
                                (("Stockholders Equity", "Total Equity Gross Minority Interest"), "股東權益"),
                                (("Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"), "現金及約當現金"),
                                (("Total Debt",), "總借款"),
                                (("Current Assets",), "流動資產"),
                                (("Current Liabilities",), "流動負債"),
                                (("Inventory",), "存貨"),
                                (("Receivables", "Accounts Receivable"), "應收帳款")):
                            for _a in _aliases:
                                if _a in _bs.index:
                                    _bs_rows[_a] = _zh
                                    break
                        _bs_cols = list(_bs.columns[:4])
                        _bs_table = {}
                        for _en, _zh in _bs_rows.items():
                            _bs_table[_zh] = [
                                f"{_bs.loc[_en, c] / 1e8:,.1f} 億"
                                if pd.notna(_bs.loc[_en, c]) else "—"
                                for c in _bs_cols]
                        if _bs_table:
                            st.dataframe(pd.DataFrame(
                                _bs_table,
                                index=[pd.Timestamp(c).strftime("%Y") + "年"
                                       for c in _bs_cols]).T,
                                width="stretch")
                            st.caption("來源：Yahoo Finance 公開財報資料，僅供參考，"
                                       "正式數字以公司公告財報為準。")
                        else:
                            st.info("資產負債表資料暫時無法取得。")

                with st.expander("現金流量表（近年）（點選展開）", expanded=False):
                    _cf = _fund.get("cashflow")
                    if _cf is None or _cf.empty:
                        st.info("現金流資料暫時無法取得（ETF 或資料未公開時會如此）。")
                    else:
                        _cf_rows = {}
                        for _aliases, _zh in (
                                (("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), "營業現金流"),
                                (("Investing Cash Flow", "Cash Flow From Continuing Investing Activities"), "投資現金流"),
                                (("Financing Cash Flow", "Cash Flow From Continuing Financing Activities"), "融資現金流"),
                                (("Free Cash Flow",), "自由現金流"),
                                (("Capital Expenditure",), "資本支出"),
                                (("Cash Dividends Paid", "Common Stock Dividend Paid"), "現金股利支出")):
                            for _a in _aliases:
                                if _a in _cf.index:
                                    _cf_rows[_a] = _zh
                                    break
                        _cf_cols = list(_cf.columns[:4])
                        _cf_table = {}
                        for _en, _zh in _cf_rows.items():
                            _cf_table[_zh] = [
                                f"{_cf.loc[_en, c] / 1e8:,.1f} 億"
                                if pd.notna(_cf.loc[_en, c]) else "—"
                                for c in _cf_cols]
                        if _cf_table:
                            st.dataframe(pd.DataFrame(
                                _cf_table,
                                index=[pd.Timestamp(c).strftime("%Y") + "年"
                                       for c in _cf_cols]).T,
                                width="stretch")
                            st.caption("來源：Yahoo Finance 公開財報資料，僅供參考，"
                                       "正式數字以公司公告財報為準。")
                        else:
                            st.info("現金流資料暫時無法取得。")

                with st.expander("三率走勢（近季）（點選展開）", expanded=False):
                    try:
                        _q = yf.Ticker(symbol).quarterly_income_stmt
                    except Exception:
                        _q = None
                    _q_rev = None
                    if _q is not None and not _q.empty:
                        _q_rev = next((k for k in ("Total Revenue", "Operating Revenue")
                                       if k in _q.index), None)
                    if _q is None or _q.empty or not _q_rev:
                        st.info("三率資料暫時無法取得，請稍後再試。")
                    else:
                        _qcols = list(reversed(list(_q.columns[:8])))
                        _fig_m = go.Figure()
                        for _en, _zh, _color in (
                                ("Gross Profit", "毛利率", "#d32f2f"),
                                ("Operating Income", "營益率", "#1976d2"),
                                ("Net Income", "淨利率", "#2e7d32")):
                            if _en in _q.index:
                                _fig_m.add_trace(go.Scatter(
                                    x=[pd.Timestamp(c).strftime("%Y/%m") for c in _qcols],
                                    y=[(_q.loc[_en, c] / _q.loc[_q_rev, c] * 100
                                        if pd.notna(_q.loc[_en, c])
                                        and pd.notna(_q.loc[_q_rev, c])
                                        and _q.loc[_q_rev, c] else None)
                                       for c in _qcols],
                                    name=_zh, mode="lines+markers",
                                    line=dict(color=_color, width=2)))
                        _fig_m.update_layout(
                            height=340, legend=dict(orientation="h", y=1.08),
                            margin=dict(l=4, r=4, t=40, b=4),
                            yaxis_title="%",
                            xaxis=dict(fixedrange=True),
                            yaxis=dict(fixedrange=True))
                        st.plotly_chart(_fig_m, width="stretch",
                                        config={"displayModeBar": False,
                                                "scrollZoom": False,
                                                "doubleClick": False})
                        st.caption("毛利率／營益率／淨利率依季財報計算，來源：Yahoo Finance，僅供參考。")

                with st.expander("除權除息（點選展開）", expanded=False):
                    try:
                        _div = _dividend_table()
                        _div = _div[_div["Code"] == shown_code].copy()
                        _div["CashDividend"] = pd.to_numeric(_div["CashDividend"], errors="coerce").round(2)
                        _div["Date"] = _div["Date"].astype(str).map(lambda d: f"{int(d[:3])+1911}-{d[3:5]}-{d[5:7]}" if len(d)==7 and d.isdigit() else d)
                        if _div.empty:
                            st.info("近期無除權除息資料。")
                        else:
                            st.dataframe(_div[["Date", "Name", "Exdividend", "CashDividend"]].rename(columns={"Date": "日期", "Name": "名稱", "Exdividend": "權息", "CashDividend": "現金股利"}), hide_index=True, width="stretch")
                    except Exception:
                        st.info("除權除息資料暫時無法取得。")
                with st.expander("同業比較（點選展開）", expanded=False):
                    _imap2 = _industry_map()
                    _sec2 = _imap2.get(code)
                    if not _sec2:
                        st.info("此股無產業分類資料（美股／ETF／上櫃），同業比較不適用。")
                    else:
                        _sd = _screener_data(str(pd.Timestamp.now().date()))
                        if _sd.empty:
                            st.info("同業資料暫時無法取得。")
                        else:
                            _sd["產業"] = _sd["代號"].map(_imap2)
                            _peer = _sd[_sd["產業"] == _sec2].copy()
                            _peer = _peer[_peer["本益比"] > 0].sort_values("本益比")
                            _peer["名稱"] = _peer.apply(lambda r: r["名稱"]+" ★本股" if r["代號"]==shown_code else r["名稱"], axis=1)
                            st.caption(f"{_sec2}產業共 {len(_peer)} 檔，依本益比排序；"
                                       "本益比低不代表便宜，請搭配成長與風險看。")
                            st.dataframe(_peer[["代號", "名稱", "本益比", "殖利率%",
                                                "股價淨值比", "月營收年增%"]].head(20),
                                         hide_index=True, width="stretch")
                with st.expander("本益比河流圖（點選展開）", expanded=False):

                    eps_table = _eps_table(symbol)
                    if eps_table.empty:
                        st.info("EPS 資料暫時無法取得，河流圖無法繪製。")
                    else:
                        eps_table = eps_table.sort_index()

                
                        eps_table["近四季EPS"] = eps_table["Reported EPS"].rolling(4).sum()
                
                        river_price = yf.Ticker(symbol).history(
                            period="5y",
                            interval="1d",
                            auto_adjust=False
                        )

                
                        if river_price.empty or "Close" not in river_price.columns:
                            st.info("河流圖價格資料暫時無法取得，請稍後再試。")
                            river_price = pd.DataFrame(columns=["Close"])
                        river_price = river_price[["Close"]].copy()
                        if getattr(river_price.index, "tz", None) is not None:
                            river_price.index = pd.to_datetime(
                                river_price.index.tz_convert("Asia/Taipei").tz_localize(None).normalize()
                            ).astype("datetime64[ns]")
                        else:
                            river_price.index = pd.to_datetime(river_price.index).astype("datetime64[ns]")

                        eps_daily = eps_table[["近四季EPS"]].dropna().copy()
                        eps_daily.index = pd.to_datetime(
                            eps_daily.index.tz_convert("Asia/Taipei").tz_localize(None).normalize()
                        ).astype("datetime64[ns]")
                        eps_daily = eps_daily[~eps_daily.index.duplicated(keep="last")]

                        river = pd.merge_asof(
                            river_price.sort_index(),
                            eps_daily.sort_index(),
                            left_index=True,
                            right_index=True,
                            direction="backward"
                        )
                        river = river[river["近四季EPS"] > 0]
                        river["本益比"] = river["Close"] / river["近四季EPS"]

                
                        pe_levels = river["本益比"].quantile([0.1, 0.3, 0.5, 0.7, 0.9])

                        river_fig = go.Figure()
                        band_names = ["很低", "偏低", "中間", "偏高", "很高"]
                        band_colors = [
                            "rgba(144, 202, 249, 0.55)",
                            "rgba(128, 222, 234, 0.50)",
                            "rgba(255, 245, 157, 0.55)",
                            "rgba(255, 204, 128, 0.55)",
                            "rgba(239, 154, 154, 0.55)"
                        ]

                        for i, q in enumerate([0.1, 0.3, 0.5, 0.7, 0.9]):
                            river_fig.add_trace(
                                go.Scatter(
                                    x=river.index,
                                    y=river["近四季EPS"] * pe_levels.loc[q],
                                    name=f"{band_names[i]} {pe_levels.loc[q]:.1f}倍",
                                    mode="lines",
                                    line=dict(width=1),
                                    fill="tonexty" if i > 0 else None,
                                    fillcolor=band_colors[i]
                                )
                            )

                        river_fig.add_trace(
                            go.Scatter(
                                x=river.index,
                                y=river["Close"],
                                name="收盤價",
                                line=dict(color="#d32f2f", width=2)
                            )
                        )
                        river_fig.update_layout(
                            hovermode="x unified"
                        )
                        river_fig.update_xaxes(fixedrange=True)
                        river_fig.update_yaxes(fixedrange=True)
                        st.plotly_chart(river_fig, width="stretch",
                                        config={"displayModeBar": False,
                                                "scrollZoom": False,
                                                "doubleClick": False})
                        with st.expander("詳細數據"):
                            st.write("每季每股盈餘")
                            st.dataframe(eps_table[["Reported EPS", "近四季EPS"]].rename(columns={"Reported EPS":"單季EPS"}))
                            st.write("近5年收盤價，最後5筆")
                            st.dataframe(river_price[["Close"]].tail(5).rename(columns={"Close":"收盤價"}))
                            st.write("股價與近四季EPS對齊後，最後5筆")
                        st.dataframe(river.tail(5).rename(columns={"Close":"收盤價"}).rename_axis("日期"))


# =========================
# 4. 技術分析判讀
# =========================
if page == "ETF專區":
    st.header("ETF專區")
    st.caption("上市ETF依名稱關鍵字分類，一檔可能同時出現在多個分類，分類檔數加總會超過全部。官方公開資料，抓取時間見頁面重新整理，僅供參考。")
    _q=st.text_input("搜尋 ETF 代號或名稱")
    _cat = st.selectbox("分類", ["全部","高股息","台股大盤","美股","債券","槓桿反向","半導體科技","主動式","日本","中國港股","印度","ESG永續","REIT不動產","商品原物料"])
    try:
        _r = _fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL") or []
        _rows=[x for x in _r if x.get("Code","").startswith("00")]
        def _match(n):
            if _cat=="全部": return True
            if _cat=="高股息": return "高股息" in n or "優息" in n
            if _cat=="美股": return any(k in n for k in ["美國","標普","那斯達克","道瓊"])
            if _cat=="債券": return "債" in n
            if _cat=="槓桿反向": return any(k in n for k in ["正2","反1","槓桿"])
            if _cat=="半導體科技": return any(k in n for k in ["半導體","科技","AI"])
            if _cat=="主動式": return "主動" in n
            if _cat=="日本": return "日本" in n or "日經" in n
            if _cat=="中國港股": return any(k in n for k in ["中國","恒生","滬深","上証","深証","港"])
            if _cat=="印度": return "印度" in n
            if _cat=="ESG永續": return any(k in n for k in ["ESG","永續","低碳"])
            if _cat=="REIT不動產": return any(k in n for k in ["REIT","不動產"])
            if _cat=="商品原物料": return any(k in n for k in ["黃金","原油","石油","銅","銀"])
            return any(k in n for k in ["台灣50","台股","加權"])
        _rows=sorted([x for x in _rows if _match(x.get("Name","")) and (not _q or _q in x.get("Code","") or _q in x.get("Name",""))],key=lambda x:x.get("Code",""))
        st.write(f"{_cat}：{len(_rows)}檔")
        with st.expander("ETF熱力圖（成交值前 40）（點選開合）", expanded=True):
            _top=sorted(_rows,key=lambda x:_num(x.get("TradeValue")) or 0,reverse=True)[:40]
            if _top:
                _chg=[((_num(x.get("ClosingPrice")) or 0)/((_num(x.get("ClosingPrice")) or 0)-(_num(x.get("Change")) or 0))-1)*100 if ((_num(x.get("ClosingPrice")) or 0)-(_num(x.get("Change")) or 0)) else 0 for x in _top]
                _fig=go.Figure(go.Treemap(labels=[f"{x['Name']}<br>{x['Code']}<br>{c:+.2f}%" for x,c in zip(_top,_chg)],parents=[""]*len(_top),values=[max(_num(x.get("TradeValue")) or 0,1) for x in _top],marker=dict(colors=_chg,colorscale=[[0,"#2e7d32"],[0.5,"#616161"],[1,"#d32f2f"]],cmid=0,cmin=-5,cmax=5),textfont=dict(size=12,color="white")))
                _fig.update_layout(height=480,margin=dict(l=2,r=2,t=2,b=2)); st.plotly_chart(_fig,width="stretch",config={"displayModeBar":False})
                st.caption(f"方塊大小＝成交值，紅漲綠跌。來源：證交所公開資料，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M} 台北時間，僅供參考，非投資建議。")
        _etf_df=pd.DataFrame([{"代號":x["Code"],"名稱":x["Name"],"收盤":_num(x.get("ClosingPrice")),"成交量":(0 if pd.isna(_num(x.get("TradeVolume"))) else int(_num(x.get("TradeVolume"))))} for x in _rows]); st.caption("點上面任一列代號，直接看成分股佔比。代號、名稱、收盤、成交量。"); _sel=st.dataframe(_etf_df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="etf_table")
        with st.expander("ETF X光（點選開合）", expanded=False):
            st.caption("選2到4檔ETF，看有沒有重複買到同一家公司。以前十大成分股估算，非完整持股。僅供參考，非投資建議。")
            _opts=[f"{x['Code']} {x['Name']}" for x in _rows]
            _xsel=st.multiselect("選 ETF",_opts,default=[o for o in _opts if o.startswith(("0050 ","0056 "))][:2],max_selections=4,key="etf_x")
            if len(_xsel)>=2 and st.button("開始 X光",width="stretch"):
                _agg={}
                for _o in _xsel:
                    _code=_o.split()[0]
                    try: _hold=yf.Ticker(_code+".TW").funds_data.top_holdings
                    except Exception: _hold=None
                    if _hold is None or not len(_hold): st.warning(f"{_o} 抓不到成分股，無法計算。"); continue
                    _h=_hold.reset_index(); _h.columns=["代號","名稱","佔比"][:len(_h.columns)]
                    for _,_r in _h.iterrows():
                        _k=str(_r["代號"]); _agg.setdefault(_k,{"名稱":_r["名稱"],"合計 %":0,"ETF數":0}); _agg[_k]["合計 %"]+=float(_r["佔比"])*100/len(_xsel); _agg[_k]["ETF數"]+=1
                if _agg:
                    _xd=pd.DataFrame(_agg).T.sort_values("合計 %",ascending=False).head(10)
                    _rk=_daily_ranking(); _nm=dict(zip(_rk["代號"],_rk["名稱"])) if not _rk.empty else {}
                    _xd["中文名稱"]=[_nm.get(str(k).split(".")[0],_xd.loc[k,"名稱"]) for k in _xd.index]
                    st.dataframe(_xd[["中文名稱","合計 %","ETF數"]],width="stretch")
                    st.caption(f"等比例估算，來源 Yahoo Finance公開資料，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M} 台北時間。")
        with st.expander("成分股佔比（點選開合）", expanded=False):
            _pick=None
            try:
                _r=_sel.selection.rows
                if _r: _pick=f"{_rows[_r[0]]['Code']} {_rows[_r[0]]['Name']}"
            except Exception: pass
            if not _pick: _pick=f"{_rows[0]['Code']} {_rows[0]['Name']}" if _rows else None
            if _pick:
                _code=_pick.split()[0]
                try:
                    _hold=yf.Ticker(_code+".TW").funds_data.top_holdings
                except Exception:
                    _hold=None
                if _hold is not None and len(_hold):
                    _h=_hold.reset_index(); _h.columns=["代號","名稱","佔比"][:len(_h.columns)]; _rk=_daily_ranking(); _nm=dict(zip(_rk["代號"],_rk["名稱"])) if not _rk.empty else {}; _h["英文名稱"]=_h["名稱"]; _h["名稱"]=_h["代號"].astype(str).str.split(".").str[0].map(_nm).fillna(_h["名稱"]); _h["佔比 %"]=(_h["佔比"]*100).round(2); _h=_h[["代號","名稱","英文名稱","佔比 %"]]
                    _fig=go.Figure(go.Bar(x=_h["佔比 %"],y=_h["名稱"],orientation="h",marker_color="#e53935"))
                    _fig.update_layout(height=420,margin=dict(l=4,r=4,t=10,b=4),xaxis_title="佔比 %",yaxis=dict(autorange="reversed"))
                    st.plotly_chart(_fig,width="stretch",config={"displayModeBar":False})
                    st.dataframe(_h,hide_index=True,width="stretch")
                    st.caption(f"成分股佔比來源：Yahoo Finance公開資料，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M} 台北時間，僅供參考，非投資建議。")
                else:
                    st.info("這檔 ETF 目前抓不到公開成分股佔比資料，不編造。")
    except Exception as _e:
        st.info(f"資料暫時無法取得（{type(_e).__name__}）")

if page == "技術分析":

    st.subheader("均線與MACD判讀")

    last = df.iloc[-1]

    c1, c2, c3 = st.columns(3)

    c1.metric("MA5", f"{last['MA5']:.2f}")
    c2.metric("MA20", f"{last['MA20']:.2f}")
    c3.metric("MA60", f"{last['MA60']:.2f}")

    if pd.notna(last["MA60"]):

        if latest_price > last["MA5"] > last["MA20"] > last["MA60"]:
            st.write("🔴 均線呈多頭排列")

        elif latest_price < last["MA5"] < last["MA20"] < last["MA60"]:
            st.write("🟢 均線呈空頭排列")

        else:
            st.write("🟡 均線未呈完整多頭或空頭排列")

    else:
        st.info("歷史資料不足，部分均線無法計算。")

    if len(df) >= 2:

        prev = df.iloc[-2]

        if prev["DIF"] <= prev["Signal"] and last["DIF"] > last["Signal"]:
            st.write("🔴 MACD 黃金交叉")

        elif prev["DIF"] >= prev["Signal"] and last["DIF"] < last["Signal"]:
            st.write("🟢 MACD 死亡交叉")

        else:
            st.write("MACD 尚未出現新的交叉訊號")

        h1 = prev["Histogram"]
        h2 = last["Histogram"]

        if h2 > 0 and h2 > h1:
            st.write("紅柱增強：正向動能增加")

        elif h2 > 0 and h2 < h1:
            st.write("紅柱縮短：正向動能減弱")

        elif h2 < 0 and h2 < h1:
            st.write("綠柱增強：負向動能增加")

        elif h2 < 0 and h2 > h1:
            st.write("綠柱縮短：負向動能減弱")

    with st.expander("費波那契回撤（近120日高低點）（點選展開）", expanded=False):
        _seg = df.tail(120)
        _swing_hi = float(_seg["High"].max())
        _swing_lo = float(_seg["Low"].min())
        _hi_date = _seg["High"].idxmax()
        _lo_date = _seg["Low"].idxmin()
        _fib_rows = []
        for _r in (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0):
            _lvl = _swing_hi - (_swing_hi - _swing_lo) * _r
            _fib_rows.append({"回撤比例": f"{_r:.3f}", "價位": round(_lvl, 2),
                              "距現價%": round((_lvl / latest_price - 1) * 100, 2)
                              if latest_price else None})
        st.dataframe(pd.DataFrame(_fib_rows), hide_index=True, width="stretch")
        st.caption(
            f"波段高點 {_swing_hi:,.2f}（{_hi_date:%Y-%m-%d}）、"
            f"低點 {_swing_lo:,.2f}（{_lo_date:%Y-%m-%d}）。"
            "回撤價位為常見觀察關卡，僅供參考，不構成投資建議。")

    with st.expander("型態健檢（量價・型態・關卡）（點選展開）", expanded=False):
        _checks = []
        _recent_lo = float(df["Low"].tail(20).min())
        _prior_lo = float(df["Low"].tail(60).head(40).min()) if len(df) >= 60 else _recent_lo
        _checks.append(("低點墊高（近20日低點高於前40日）", _recent_lo > _prior_lo))
        _checks.append(("站上月線 MA20",
                        pd.notna(last["MA20"]) and latest_price > float(last["MA20"])))
        _checks.append(("站上季線 MA60",
                        pd.notna(last["MA60"]) and latest_price > float(last["MA60"])))
        _checks.append(("均線多頭排列（MA5>MA20>MA60）",
                        pd.notna(last["MA60"]) and float(last["MA5"]) > float(last["MA20"]) > float(last["MA60"])))
        _vol5 = float(df["Volume"].tail(5).mean())
        _vol20 = float(df["Volume"].tail(20).mean())
        _checks.append(("量能放大（5日均量>20日均量）", _vol5 > _vol20))
        _checks.append(("MACD DIF 在零軸上方", float(last["DIF"]) > 0))
        _checks.append(("MACD 紅柱（DIF>Signal）", float(last["DIF"]) > float(last["Signal"])))
        _hi20 = float(df["High"].tail(20).max())
        _checks.append(("接近20日高點（距高點5%內，留意突破關卡）",
                        latest_price >= _hi20 * 0.95))
        for _label, _ok in _checks:
            st.write(("✅ " if _ok else "⬜ ") + _label)
        _passed = sum(1 for _, _ok in _checks if _ok)
        st.caption(f"符合 {_passed}/{len(_checks)} 項。型態判讀為規則整理，"
                   "底部完成與否仍需搭配量價與關卡確認，僅供參考，不構成投資建議。")

    st.subheader("技術分析判讀"); st.caption("KD/RSI起始值50，初期數值僅供參考。")
    _k_ser, _d_ser = _kd_series(df)
    _rsi_now = float(_rsi_series(df["Close"]).iloc[-1])
    _k_now, _d_now = float(_k_ser.iloc[-1]), float(_d_ser.iloc[-1])
    _vol5 = float(df["Volume"].tail(5).mean())
    _vol_ratio = (volume / _vol5) if _vol5 else float("nan")
    _hi20 = float(df["High"].tail(20).max())
    _lo20 = float(df["Low"].tail(20).min())
    _sup_lv, _res_lv = _support_resistance_levels(df, latest_price)
    _score = 0
    _notes = []
    if pd.notna(last["MA20"]) and latest_price > last["MA20"]:
        _score += 1; _notes.append(f"🔴 股價在月線（{last['MA20']:.2f}）之上，短線偏多")
    elif pd.notna(last["MA20"]):
        _score -= 1; _notes.append(f"🟢 股價在月線（{last['MA20']:.2f}）之下，短線偏弱")
    if pd.notna(last["MA60"]) and latest_price > last["MA60"]:
        _score += 1; _notes.append(f"🔴 股價在季線（{last['MA60']:.2f}）之上，中線趨勢向上")
    elif pd.notna(last["MA60"]):
        _score -= 1; _notes.append(f"🟢 股價在季線（{last['MA60']:.2f}）之下，中線趨勢向下")
    if _rsi_now >= 70:
        _score -= 1; _notes.append(f"🟡 RSI {_rsi_now:.1f} 進入過熱區，追高風險上升")
    elif _rsi_now <= 30:
        _score += 1; _notes.append(f"🟡 RSI {_rsi_now:.1f} 進入超賣區，短線跌深")
    else:
        _notes.append(f"RSI {_rsi_now:.1f}，動能中性")
    if _k_now > _d_now:
        _score += 1; _notes.append(f"🔴 KD 黃金交叉（K {_k_now:.1f} > D {_d_now:.1f}）")
    else:
        _score -= 1; _notes.append(f"🟢 KD 死亡交叉（K {_k_now:.1f} < D {_d_now:.1f}）")
    if _k_now <= 20:
        _notes.append("🟡 K 值在 20 以下低檔區")
    if last["DIF"] > last["Signal"]:
        _score += 1; _notes.append("🔴 MACD 在訊號線之上")
    else:
        _score -= 1; _notes.append("🟢 MACD 在訊號線之下")
    if pd.notna(_vol_ratio):
        if _vol_ratio >= 1.5 and change > 0:
            _score += 1; _notes.append(f"🔴 量比 {_vol_ratio:.2f} 倍且收紅，量價配合")
        elif _vol_ratio >= 1.5 and change < 0:
            _score -= 1; _notes.append(f"🟢 量比 {_vol_ratio:.2f} 倍且收黑，賣壓較重")
        else:
            _notes.append(f"量比 {_vol_ratio:.2f} 倍，量能平穩")
    _notes.append(f"近 20 日高點 {_hi20:,.2f}、低點 {_lo20:,.2f}")
    if _sup_lv:
        _notes.append(f"下方支撐 {_sup_lv[0]:,.2f}（在現價下方 {abs(latest_price / _sup_lv[0] - 1) * 100:.1f}%）")
    if _res_lv:
        _notes.append(f"上方壓力 {_res_lv[0]:,.2f}（在現價上方 {abs(_res_lv[0] / latest_price - 1) * 100:.1f}%）")
    for _n in _notes:
        st.write(f"・{_n}")
    _verdict = ("偏多" if _score >= 2 else "偏空" if _score <= -2 else "中性整理")
    st.markdown(f"**綜合判讀：{_verdict}**（訊號分數 {_score:+d}，系統依均線／RSI／KD／MACD／量價自動整理）")
    st.caption("技術指標僅供分析，不代表必然漲跌，不構成投資建議。")

# =========================
# 5. 資金管理
# =========================
if page == "資金管理":

    st.header("股票資金管理")

    capital = st.number_input(
        "投資本金（元）",
        min_value=1.0,
        value=100000.0,
        step=1000.0
    )

    risk_pct = st.number_input(
        "單筆最大容許虧損（%）",
        min_value=0.1,
        max_value=100.0,
        value=2.0,
        step=0.1
    )

    st.subheader("關卡價參考（停損／止盈）")
    _sup_lv, _res_lv = _support_resistance_levels(df, latest_price)
    _neck = float(df["High"].tail(20).max())
    _seg = df.tail(120)
    _hi, _lo = float(_seg["High"].max()), float(_seg["Low"].min())
    _levels = []
    for _v in _sup_lv:
        _levels.append((f"支撐 {_v:,.2f}", _v, "stop"))
    _levels.append((f"頸線（20日高）{_neck:,.2f}", _neck, "target"))
    for _v in _res_lv:
        _levels.append((f"壓力 {_v:,.2f}", _v, "target"))
    for _r in (0.382, 0.618):
        _v = _hi - (_hi - _lo) * _r
        _levels.append((f"Fib {_r:.3f} {_v:,.2f}", _v,
                        "stop" if _v < latest_price else "target"))
    _cols = st.columns(3)
    for _i, (_label, _v, _kind) in enumerate(_levels):
        _dist = (_v / latest_price - 1) * 100 if latest_price else 0
        if _cols[_i % 3].button(f"{_label}（{_dist:+.1f}%）",
                                key=f"lvl_{symbol}_{_i}", width="stretch"):
            st.session_state[f"{_kind}_{symbol}"] = round(float(_v), 2)
            st.rerun()
    st.caption("點關卡價自動帶入下方停損或目標欄位。關卡為量價估算，僅供參考，"
               "不構成投資建議。")

    entry = st.number_input(
        "預計買進價格",
        min_value=0.01,
        value=round(latest_price, 2),
        step=0.01,
        key=f"entry_{symbol}"
    )

    stop = st.number_input(
        "預計停損價格",
        min_value=0.01,
        value=round(latest_price * 0.95, 2),
        step=0.01,
        key=f"stop_{symbol}"
    )

    target = st.number_input(
        "預計目標價格",
        min_value=0.01,
        value=round(latest_price * 1.15, 2),
        step=0.01,
        key=f"target_{symbol}"
    )

    # =========================
    # 6. 交易成本設定
    # =========================

    st.header("交易成本與風險設定")

    fee_pct = st.number_input(
        "買賣手續費率（%）",
        min_value=0.0,
        max_value=5.0,
        value=0.1425,
        format="%.4f"
    )

    tax_pct = st.number_input(
        "賣出證交稅率（%）",
        min_value=0.0,
        max_value=5.0,
        value=0.1 if str(shown_code).startswith("00") else 0.3,
        format="%.4f",
        key=f"tax_{shown_code}"
    )
    st.caption("手續費預設 0.1425% 為證券交易所規定上限，實際依你的券商折扣調整；"
               "證交稅一般股票 0.3%、ETF 0.1%（已依代號自動帶入），"
               "以財政部／證交所公告為準。")

    min_fee = st.number_input(
        "每筆最低手續費（依券商設定）",
        min_value=0.0,
        value=20.0,
        step=1.0
    )

    slippage_pct = st.number_input(
        "停損滑價假設（%）",
        min_value=0.0,
        max_value=50.0,
        value=0.5,
        step=0.1
    )

    gap_pct = st.number_input(
        "額外跳空下跌假設（%）",
        min_value=0.0,
        max_value=90.0,
        value=3.0,
        step=0.5
    )

    fee = fee_pct / 100
    tax = tax_pct / 100

    def commission(amount):
        if amount <= 0:
            return 0.0

        return max(amount * fee, min_fee)


    def trade_profit(shares, exit_price):

        buy_amount = entry * shares
        sell_amount = exit_price * shares

        buy_fee = commission(buy_amount)
        sell_fee = commission(sell_amount)
        sell_tax = sell_amount * tax

        return (
            sell_amount
            - buy_amount
            - buy_fee
            - sell_fee
            - sell_tax
        )


    # =========================
    # 7. 計算交易計畫
    # =========================

    if st.button(
        "開始計算交易計畫",
        type="primary",
        width="stretch"
    ):

        if not stop < entry < target:

            st.error(
                "價格設定錯誤：停損價必須低於買進價，"
                "目標價必須高於買進價。"
            )

        else:

            max_loss = capital * risk_pct / 100

            stop_execution = stop * (
                1 - slippage_pct / 100
            )

            gap_execution = stop_execution * (
                1 - gap_pct / 100
            )

            risk_per_share = entry - stop
            reward_per_share = target - entry

            gross_rr = reward_per_share / risk_per_share

            # 二分搜尋符合本金與風險預算的最大股數

            low = 0
            high = math.floor(capital / entry)

            while low < high:

                mid = (low + high + 1) // 2

                buy_cost = (
                    entry * mid
                    + commission(entry * mid)
                )

                estimated_loss = -trade_profit(
                    mid, stop_execution
                )

                if buy_cost <= capital and estimated_loss <= max_loss:
                    low = mid

                else:
                    high = mid - 1

            shares = low

            if shares == 0:

                st.warning(
                    "目前本金或風險預算不足以買進一股。"
                )

            else:

                buy_amount = entry * shares
                buy_fee = commission(buy_amount)

                sell_amount = target * shares
                sell_fee = commission(sell_amount)
                sell_tax = sell_amount * tax

                total_cost = buy_fee + sell_fee + sell_tax

                net_profit = trade_profit(
                    shares, target
                )

                actual_loss = -trade_profit(
                    shares, stop_execution
                )

                gap_loss = -trade_profit(
                    shares, gap_execution
                )

                net_rr = net_profit / actual_loss

                net_return = (
                    net_profit
                    / (buy_amount + buy_fee)
                    * 100
                )

                # 損益兩平價，包含最低手續費

                left = entry
                right = entry * 2 + 2 * min_fee / shares

                for _ in range(60):

                    middle = (left + right) / 2

                    if trade_profit(shares, middle) >= 0:
                        right = middle

                    else:
                        left = middle

                breakeven = right

                st.header("五、交易計算結果")

                a, b = st.columns(2)

                a.metric(
                    "最大容許虧損",
                    f"{max_loss:,.2f} 元"
                )

                b.metric(
                    "建議股數（試算）",
                    f"{shares:,} 股"
                )

                a.metric(
                    "買進總支出",
                    f"{buy_amount + buy_fee:,.2f} 元"
                )

                b.metric(
                    "預估交易成本",
                    f"{total_cost:,.2f} 元"
                )

                a.metric(
                    "理論風險報酬比",
                    f"1 : {gross_rr:.2f}"
                )

                b.metric(
                    "扣除成本後報酬／風險",
                    f"{net_rr:.2f}"
                )

                a.metric(
                    "目標淨獲利",
                    f"{net_profit:,.2f} 元"
                )

                b.metric(
                    "淨報酬率",
                    f"{net_return:.2f}%"
                )

                a.metric(
                    "預估停損虧損",
                    f"{actual_loss:,.2f} 元"
                )

                b.metric(
                    "理論損益兩平價",
                    f"{breakeven:.4f} 元"
                )

                st.subheader("交易成本明細")

                costs = pd.DataFrame({
                    "項目": [
                        "買進手續費",
                        "賣出手續費",
                        "證券交易稅",
                        "總交易成本"
                    ],
                    "金額（元）": [
                        buy_fee,
                        sell_fee,
                        sell_tax,
                        total_cost
                    ]
                })

                st.dataframe(
                    costs.round(2),
                    hide_index=True,
                    width="stretch"
                )

                st.subheader("跳空風險模擬")

                st.write(
                    f"滑價後停損成交價："
                    f"{stop_execution:.2f} 元"
                )

                st.write(
                    f"跳空情境成交價："
                    f"{gap_execution:.2f} 元"
                )

                st.metric(
                    "跳空情境預估虧損",
                    f"{gap_loss:,.2f} 元"
                )

                if gap_loss > max_loss:

                    st.warning(
                        f"跳空情境可能超出風險預算 "
                        f"{gap_loss - max_loss:,.2f} 元"
                    )

                st.write(
                    f"停損後預估資產："
                    f"{capital - actual_loss:,.2f} 元"
                )

                st.write(
                    f"達標後預估資產："
                    f"{capital + net_profit:,.2f} 元"
                )

                if net_rr >= 3:
                    st.success("淨報酬／風險達到3倍試算條件")

                elif net_rr >= 2:
                    st.info("淨報酬／風險介於2至3倍")

                else:
                    st.warning("淨報酬／風險低於2倍")

                import io as _io
                _export = pd.DataFrame([
                    ["股票代號", shown_code], ["投資本金（元）", capital],
                    ["單筆最大容許虧損（%）", risk_pct],
                    ["最大容許虧損（元）", round(max_loss, 2)],
                    ["預計買進價格", entry], ["預計停損價格", stop],
                    ["預計目標價格", target],
                    ["建議股數（試算）", shares],
                    ["買進總支出（元）", round(buy_amount + buy_fee, 2)],
                    ["預估交易成本（元）", round(total_cost, 2)],
                    ["理論風險報酬比", round(gross_rr, 2)],
                    ["扣除成本後報酬／風險", round(net_rr, 2)],
                    ["預估淨獲利（元）", round(net_profit, 2)],
                    ["淨報酬率（%）", round(net_return, 2)],
                    ["預估停損虧損（元）", round(actual_loss, 2)],
                    ["理論損益兩平價", round(breakeven, 2)],
                    ["手續費率（%）", fee_pct], ["證交稅率（%）", tax_pct],
                    ["說明", "試算僅供參考，不構成投資建議"],
                ], columns=["項目", "數值"])
                _buf = _io.BytesIO()
                with pd.ExcelWriter(_buf, engine="openpyxl") as _writer:
                    _export.to_excel(_writer, index=False,
                                     sheet_name="資金管理試算")
                st.download_button(
                    "下載 Excel 試算表",
                    data=_buf.getvalue(),
                    file_name=f"J台股看盤_資金管理_{shown_code}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


if page == "熱力圖":
    _heatmap()
    try:
        _r=_daily_ranking()
        if not _r.empty:
            _up=int((_r["漲跌幅%"]>=9.5).sum()); _dn=int((_r["漲跌幅%"]<=-9.5).sum())
            st.write(f"漲停家數 {_up}｜跌停家數 {_dn}")
            st.subheader("漲幅排行"); st.dataframe(_r.sort_values("漲跌幅%",ascending=False).head(10),hide_index=True,width="stretch")
            st.subheader("跌幅排行"); st.dataframe(_r.sort_values("漲跌幅%").head(10),hide_index=True,width="stretch")
            st.subheader("成交值排行"); st.dataframe(_r.sort_values("成交值（億）",ascending=False).head(10) if "成交值（億）" in _r else _r.head(10),hide_index=True,width="stretch")
    except Exception:
        st.info("排行資料暫時無法取得")

if page == "加密貨幣":
    st.header("加密貨幣")
    st.caption(f"OKX公開行情（免登入），抓取時間 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M:%S} 台北時間，重新整理更新。點幣種看詳情，點看K線進圖表。本站不真下單。")
    _coins = [("BTC","比特幣"),("ETH","以太幣"),("SOL","Solana"),("XRP","瑞波幣"),("DOGE","狗狗幣"),("PEPE","Pepe")]
    def _fetch_tick(_coin):
        try:
            _r = requests.get("https://www.okx.com/api/v5/market/ticker", params={"instId": f"{_coin}-USDT"}, timeout=8)
            return _coin, _r.json()["data"][0]
        except Exception:
            return _coin, None
    with ThreadPoolExecutor(max_workers=6) as _pool:
        _tick = {k: v for k, v in _pool.map(_fetch_tick, [c for c, _ in _coins]) if v}
    if not _tick:
        st.warning("OKX行情暫時無法取得，請稍後重新整理；K線仍可點看。")
    _sel = st.pills("幣種", [c for c, _ in _coins], default="BTC", key="crypto_sel") or "BTC"
    _d = _tick.get(_sel)
    if _d:
        _cp = float(_d["last"]); _o = float(_d["open24h"])
        _chg = (_cp / _o - 1) * 100 if _o else 0
        _col = "#e53935" if _chg >= 0 else "#00a651"
        _price = f"{_cp:,.8f}".rstrip("0").rstrip(".")
        st.html(f'<div style="font-size:2rem;font-weight:700;color:{_col}">{_price}</div>'
                f'<div style="color:{_col}">{_sel}/USDT　{_chg:+.2f}%（24小時）</div>')
        _g = st.columns(2)
        _g[0].metric("24小時最高", f'{float(_d["high24h"]):,.8f}'.rstrip("0").rstrip("."))
        _g[1].metric("24小時最低", f'{float(_d["low24h"]):,.8f}'.rstrip("0").rstrip("."))
        _g[0].metric("24小時量", f'{float(_d["vol24h"]):,.0f}')
        _g[1].metric("24小時額 USDT", f'{float(_d["volCcy24h"]):,.0f}')
    else:
        st.warning("OKX行情暫時抓不到，請稍後重新整理。")
    _b = st.columns(2)
    if _b[0].button(f"看 {_sel} K線", width="stretch", type="primary"):
        st.session_state["stock_code"] = _sel; st.session_state["page_choice"] = "個股概況"; st.rerun()
    if _b[1].button("模擬交易", width="stretch"):
        st.session_state["stock_code"] = _sel; st.session_state["page_choice"] = "模擬交易"; st.rerun()
    with st.expander("加密貨幣熱力圖（24小時）（點選開合）", expanded=True):
        if _tick:
            _labels=[];_vals=[];_cols=[]
            for _coin,_cname in _coins:
                _d=_tick.get(_coin)
                if not _d: continue
                _chg=(float(_d["last"])/float(_d["open24h"])-1)*100 if float(_d["open24h"]) else 0
                _labels.append(f"{_cname}<br>{_coin}<br>{_chg:+.2f}%");_vals.append(max(float(_d["volCcy24h"]),1));_cols.append(_chg)
            _fig=go.Figure(go.Treemap(labels=_labels,parents=[""]*len(_labels),values=_vals,marker=dict(colors=_cols,colorscale=[[0,"#2e7d32"],[0.5,"#616161"],[1,"#d32f2f"]],cmid=0,cmin=-5,cmax=5),textfont=dict(size=14,color="white")))
            _fig.update_layout(height=420,margin=dict(l=2,r=2,t=2,b=2));st.plotly_chart(_fig,width="stretch",config={"displayModeBar":False})
            st.caption(f"方塊大小＝24小時成交額 USDT，紅漲綠跌。來源：OKX公開行情，抓取 {pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d %H:%M:%S} 台北時間，僅供參考，非投資建議。")
    st.subheader("幣種行情（點看K線）")
    for _coin, _cname in _coins:
        _d = _tick.get(_coin)
        if not _d: continue
        _cp = float(_d["last"]); _o = float(_d["open24h"])
        _chg = (_cp / _o - 1) * 100 if _o else 0
        _price = f"{_cp:,.8f}".rstrip("0").rstrip(".")
        _cc = st.columns([3, 2])
        _cc[0].markdown(f"**{_cname} {_coin}/USDT**  \n{_price}　{_chg:+.2f}%")
        if _cc[1].button("看K線", key=f"crypto_k_{_coin}", width="stretch"):
            st.session_state["stock_code"] = _coin; st.session_state["page_choice"] = "個股概況"; st.rerun()
    st.subheader("常用功能")
    _funcs = [("現貨行情","加密貨幣"),("模擬交易","模擬交易"),("AI 操盤室","AI 操盤室"),("ETF專區","ETF專區"),("大盤總覽","大盤總覽"),("資金管理","資金管理")]
    _fc = st.columns(3)
    for _i, (_label, _target) in enumerate(_funcs):
        if _fc[_i % 3].button(_label, key=f"crypto_func_{_label}", width="stretch"):
            st.session_state["page_choice"] = _target; st.rerun()
    with st.expander("合約／跟單（概念）"):
        st.write("合約：永續合約可做多/做空與槓桿，風險高。跟單：複製專家下單，專家分潤、跟單者承擔虧損。兩者本站先不開放真交易，需用戶自己的交易所帳戶授權。")
    st.caption("行情來源：OKX 公開 API，K線為 Yahoo Finance 公開資料，僅供參考。")

if page == "模擬交易":
    st.header("模擬交易"); st.subheader(f"{shown_code} 最後資料價 {_fp(latest_price)}")
    st.caption("虛擬資金練習，不真下單；市價成交，限價未支援。台股以張計（×1000股），美股以股計，加密貨幣以顆計可小數。")
    if "paper_cash" not in st.session_state:
        st.session_state["paper_cash"] = 10000000.0
        st.session_state["paper_hold"] = {}; st.session_state.setdefault("paper_log", [])
    _mult = 1000 if shown_code[:1].isdigit() else 1
    _hold_px = {}
    for _k in st.session_state["paper_hold"]:
        if _k == shown_code:
            _hold_px[_k] = latest_price
        else:
            _s2, _d2 = get_daily_history(_k)
            _hold_px[_k] = float(_d2["Close"].iloc[-1]) if _d2 is not None and len(_d2) else None
    _hold_val = sum(v[0]*(_hold_px.get(k) or v[1])*(v[2] if len(v)>2 else 1000) for k, v in st.session_state["paper_hold"].items())
    _cur = st.session_state["paper_hold"].get(shown_code)
    _unreal = sum((_hold_px.get(k, v[1])-v[1])*v[0]*(v[2] if len(v)>2 else 1000) for k, v in st.session_state["paper_hold"].items() if _hold_px.get(k))
    st.markdown(f"資產淨值（約，混幣別未換匯） **{st.session_state['paper_cash']+_hold_val:,.0f}**　可用現金 **{st.session_state['paper_cash']:,.0f}**　未實現 **{_unreal:+,.0f}**")
    _side = st.radio("買入／賣出", ["買入", "賣出"], horizontal=True, key="paper_side")
    _pct = st.radio("快速選量", ["自訂", "25%", "50%", "100%"], horizontal=True, key="paper_pct")
    _qty = st.number_input("數量（張/股/顆）", min_value=0.001, value=1.0, step=0.001, key="paper_qty")
    if _pct != "自訂":
        _base = st.session_state["paper_cash"]/(latest_price*_mult) if _side=="買入" else (_cur[0] if _cur else 0)
        _qty = _base * int(_pct.strip('%'))/100
    st.caption(f"預估金額 {latest_price*_qty*_mult:,.0f}（數量 {_qty:g}）")
    if st.button(f"模擬{_side}", type="primary"):
        if _side == "買入":
            _cost = latest_price*_qty*_mult
            if _qty>0 and _cost <= st.session_state["paper_cash"]:
                st.session_state["paper_cash"] -= _cost
                _h = st.session_state["paper_hold"].get(shown_code, [0,0.0,_mult])
                _h[1] = (_h[1]*_h[0]+latest_price*_qty)/(_h[0]+_qty); _h[0]+=_qty; _h=_h[:2]+[_mult]
                st.session_state["paper_hold"][shown_code]=_h
                st.session_state["paper_log"].append({"時間":str(pd.Timestamp.now(tz="Asia/Taipei"))[:16],"代號":shown_code,"動作":"買進","價格":latest_price,"數量":_qty,"獲利":"—"})
                st.rerun()
            else: st.error("虛擬現金不足")
        else:
            _h = st.session_state["paper_hold"].get(shown_code)
            if _h and _h[0] >= _qty > 0:
                _profit=(latest_price-_h[1])*_qty*_mult
                st.session_state["paper_cash"] += latest_price*_qty*_mult
                st.session_state["paper_log"].append({"時間":str(pd.Timestamp.now(tz="Asia/Taipei"))[:16],"代號":shown_code,"動作":"賣出","價格":latest_price,"數量":_qty,"獲利":round(_profit)})
                _h[0]-=_qty
                if _h[0]<=1e-9: st.session_state["paper_hold"].pop(shown_code)
                st.rerun()
            else: st.error("持股不足")
    if st.session_state["paper_hold"]:
        st.dataframe(pd.DataFrame([{"代號":k,"幣別":"台幣" if k[:1].isdigit() else "美元","數量":v[0],"成本":round(v[1],2),"最後資料價":_hold_px.get(k),"市值":round(v[0]*(_hold_px.get(k) or v[1])*(v[2] if len(v)>2 else 1000)),"未實現損益":round((_hold_px[k]-v[1])*v[0]*(v[2] if len(v)>2 else 1000)) if _hold_px.get(k) else None} for k,v in st.session_state["paper_hold"].items()]), hide_index=True, width="stretch")
    if st.session_state.get("paper_log"): st.dataframe(pd.DataFrame(st.session_state["paper_log"]), hide_index=True, width="stretch")
    if st.button("重置模擬帳戶"):
        st.session_state["paper_cash"]=10000000.0; st.session_state["paper_hold"]={}; st.session_state["paper_log"]=[]
        st.rerun()

if page == "資金管理":
    with st.expander("投資筆記（點開展開）", expanded=False):
        st.caption("未登入時筆記只存在本次瀏覽；登入後可同步到你的帳號。")
        st.text_area(f"{display_name}（{shown_code}）投資筆記",
                     key=f"note_{shown_code}", height=90)

if page == "個股概況":
    # Cookie 同意（20 項合規基本要求）：只用維持運作的必要 Cookie，不放追蹤/廣告
    if "cookie_choice" not in st.session_state and not st.query_params.get("cookie"):
        st.info("本站只使用維持網站運作的必要 Cookie，不放廣告追蹤。詳見頁尾 Cookie 政策。")
        _c1, _c2 = st.columns(2)
        if _c1.button("同意", width="stretch"):
            st.session_state["cookie_choice"] = "all"; st.query_params["cookie"] = "1"
            st.rerun()
        if _c2.button("僅必要", width="stretch"):
            st.session_state["cookie_choice"] = "necessary"; st.query_params["cookie"] = "1"
            st.rerun()

if page == "個股概況":
    st.divider()
    with st.expander("說明與政策（資料來源・隱私・條款・Cookie）", expanded=False):
        st.caption(
            "本系統為財務金融與Python學習用途，"
            "不構成投資建議。交易費率請依商品與券商調整。"
            "實際費用取整、價格跳動單位、流動性及"
            "成交結果可能與試算不同。"
        )
        st.caption(
            "資料來源：日K優先使用 Yahoo Finance，無法取得時使用證交所／櫃買中心公開資料；"
            "三大法人、融資融券、月營收與選股器為證交所／櫃買中心官方公開資料。"
            "週K、月K與分K為 Yahoo Finance。"
        )

        st.markdown("**隱私權政策**")
        st.write(
            "未登入使用時，本站不收集姓名、電話、Email 等個人資料；"
            "我的最愛寫在網址參數中由你自行保存，筆記只存在本次瀏覽。"
            "若你使用 Google 登入，本站目前同步你的 Email、我的最愛、投資筆記，"
            "用於跨裝置同步，存放在 Supabase 資料庫，不保存密碼、不出售資料；"
            "你可在「登入／我的帳號」隨時刪除全部保存資料。"
            "行情資料來自臺灣證券交易所、證券櫃檯買賣中心公開資料與 Yahoo Finance，"
            "新聞標題來自 Google News，登入服務由 Google 提供。"
            "未滿 18 歲使用者請在家長或監護人同意下使用。"
            "其他疑問請透過網站公告的聯絡方式提出（聯絡方式待填寫）。"
        )
        st.markdown("**服務條款與退款政策**")
        st.write(
            "本站為免費資訊工具，所有行情與分析僅供參考，不構成投資建議，"
            "不保證獲利，投資決策與損益由使用者自行承擔。"
            "資料可能延遲或有誤，請以證交所／櫃買中心公告為準。"
            "本站目前完全免費、無付費方案、無隱藏費用，因此無退款事項；"
            "未來若推出付費功能，將事先公告價格與退款方式，經你同意才收費。"
            "本站沒有電子報或訂閱推播，因此無取消訂閱事項。"
        )
        st.markdown("**Cookie 政策**")
        st.write(
            "本站只使用維持網站運作的必要 Cookie（例如記住本次瀏覽狀態），"
            "不使用廣告追蹤 Cookie。第三方服務僅有網站託管（Streamlit）"
            "與行情資料來源（證交所、櫃買中心、Yahoo Finance），"
            "已檢查其用途與本站功能直接相關。你可在瀏覽器設定中封鎖 Cookie，"
            "但部分功能可能無法正常運作。"
        )
        st.caption("營運者資訊：待填寫（正式營運前補上名稱與聯絡方式）｜字型使用系統字型，標誌為本站自有圖檔")




    # 雲端同步：最愛/筆記有變更時才寫入
    if (_user_email and st.session_state.get("cloud_loaded_for") == _user_email
            and st.session_state.get("cloud_deleted_for") != _user_email):
        _sync_state = json.dumps({
            "f": st.session_state.get("watchlist", []),
            "n": {k: v for k, v in st.session_state.items()
                  if k.startswith("note_") and v},
        }, sort_keys=True, ensure_ascii=False)
        if st.session_state.get("cloud_last_sync") != _sync_state:
            _db_save(_user_email)
            st.session_state["cloud_last_sync"] = _sync_state

if page == "遊戲區":
    import random as _rnd
    _mode="弱：猜漲跌"
    _pool=["2330","2317","2454","2308","2382","2881","2891","1301","2002","2603","3008","3711","2303","2412","1216"]
    def _new_q():
        for _try in range(8):
            _c=_rnd.choice(_pool)
            if _c==st.session_state.get("blind_code"): continue
            _sym,_d=get_daily_history(_c)
            if _d is None or len(_d)<120: continue
            _end=_rnd.randint(80,len(_d)-6)
            st.session_state.update(blind_code=_c,blind_df=_d.iloc[_end-60:_end+5].copy(),blind_ans=None)
            return True
        return False
    if "blind_df" not in st.session_state:
        if not _new_q(): st.error("資料暫時抓不到，請按下一題重抽。")
    st.session_state.setdefault("blind_score",0); st.session_state.setdefault("blind_total",0); st.session_state.setdefault("blind_streak",0)
    if "blind_df" in st.session_state:
        _d=st.session_state["blind_df"].copy(); _base=float(_d["Close"].iloc[59])
        for _col in ["Open","High","Low","Close"]: _d[_col]=_d[_col]/_base*100
        _show=_d if st.session_state.get("blind_ans") else _d.iloc[:60]
        _fig=go.Figure()
        _fig.add_trace(go.Candlestick(x=list(range(len(_show))),open=_show["Open"],high=_show["High"],low=_show["Low"],close=_show["Close"],increasing_line_color="#d32f2f",decreasing_line_color="#2e7d32",name="K線"))
        for _n,_c in [(5,"#f9a825"),(20,"#1e88e5"),(60,"#8e24aa")]:
            _ma=_d["Close"].rolling(_n).mean().iloc[:len(_show)]
            _fig.add_trace(go.Scatter(x=list(range(len(_show))),y=_ma,name=f"MA{_n}",line=dict(width=1,color=_c)))
        _fig.add_trace(go.Bar(x=list(range(len(_show))),y=_show["Volume"],name="成交量",yaxis="y2",marker_color="#90a4ae",opacity=.6))
        if st.session_state.get("blind_ans"):
            _fig.add_vrect(x0=59.5,x1=64.5,fillcolor="orange",opacity=.18,line_width=0)
        _fig.update_layout(height=520,dragmode=False,xaxis_rangeslider_visible=False,xaxis=dict(fixedrange=True),yaxis=dict(fixedrange=True),yaxis_title="相對價格（遮蔽日=100）",yaxis2=dict(overlaying="y",side="right",showgrid=False),margin=dict(l=4,r=4,t=10,b=4),legend=dict(orientation="h"))
        st.plotly_chart(_fig,width="stretch",config={"displayModeBar":False})
        if not st.session_state.get("blind_ans"):
            _bc=st.columns(2)
            if _bc[0].button("🚀 看漲／會飆",width="stretch",type="primary"): st.session_state["blind_ans"]="up"; st.rerun()
            if _bc[1].button("🐢 看跌／不會飆",width="stretch"): st.session_state["blind_ans"]="down"; st.rerun()
        else:
            _chg=(float(_d["Close"].iloc[64])/100-1)*100; _up=_chg>0; _m=st.session_state.get("blind_mode",""); _hit=_chg>0 if _m.startswith("弱") else _chg>10 if _m.startswith("中") else any(float(_d["Close"].iloc[i])/float(_d["Close"].iloc[i-1])-1>=0.095 for i in range(60,65)); _ok=(st.session_state["blind_ans"]=="up")==_hit
            if not st.session_state.get("blind_counted"):
                st.session_state["blind_total"]+=1; st.session_state["blind_score"]+=1 if _ok else 0
                st.session_state["blind_streak"]=st.session_state["blind_streak"]+1 if _ok else 0
                st.session_state["blind_counted"]=True
            st.subheader(("✅ 答對！" if _ok else "❌ 答錯") + f" 5日後 {_chg:+.2f}%")
            _pre=_d.iloc[:60]; _ma5=_pre["Close"].rolling(5).mean().iloc[-1]; _ma20=_pre["Close"].rolling(20).mean().iloc[-1]; _ma60=_pre["Close"].rolling(60).mean().iloc[-1]
            _vol=_pre["Volume"].tail(5).mean()/max(_pre["Volume"].tail(20).mean(),1)
            st.write(f"講解（只看遮蔽當下）：MA5 {_ma5:.1f}、MA20 {_ma20:.1f}、MA60 {_ma60:.1f}，均線{'多頭排列偏強' if _ma5>_ma20>_ma60 else '空頭排列偏弱' if _ma5<_ma20<_ma60 else '糾結方向不明'}；近5日量能約為20日均量 {_vol:.2f} 倍。歷史練習不保證未來，非投資建議。")
            _t=st.session_state["blind_total"]; _pts=st.session_state["blind_score"]*10+st.session_state["blind_streak"]*5; _title="漲停王" if _pts>=100 else "飆股獵人" if _pts>=50 else "散戶高手" if _pts>=20 else "新手"; st.write(f"積分 {_pts}（{_title}），分數 {st.session_state['blind_score']}／{_t}，連勝 {st.session_state['blind_streak']}，正確率 {st.session_state['blind_score']/_t*100:.0f}%"); st.caption("排行榜：登入後積分會上榜。"); st.info("小知識：均線往上代表趨勢偏強，量比放大代表今天比平常熱鬧。")
            if st.button("下一題",width="stretch",type="primary"):
                st.session_state["blind_counted"]=False
                if _new_q(): st.rerun()
                else: st.error("資料暫時抓不到，請再按一次。")
