import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import math
import time
from plotly.subplots import make_subplots
import json
import re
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

# Style-only HTML is not laid out, so the title spacing stays the same.
# The logo is sized in em so it tracks the heading on phone and desktop.
st.html(
    f"""
    <style>
    [data-testid="stHeading"] h1::before {{
      content: "";
      display: inline-block;
      width: 1.15em;
      height: 1.15em;
      margin-right: 0.22em;
      vertical-align: -0.22em;
      background-image: url("{_brand_logo_url()}");
      background-repeat: no-repeat;
      background-position: center;
      background-size: contain;
    }}
    /* 手機上表單提示「Press Enter to submit form」會蓋住輸入框並擋住點擊 */
    [data-testid="InputInstructions"],
    [data-testid="stTextInput"] div:has(> [data-testid="InputInstructions"]) {{
      display: none !important;
      pointer-events: none !important;
      height: 0 !important;
    }}
    .js-plotly-plot .plotly .modebar {{ display: none !important; }}
    .q-wrap {{
      border: 1px solid rgba(128,128,128,.35);
      border-radius: 0.55rem;
      padding: 0.32rem 0.6rem 0.28rem;
    }}
    .q-top {{ display: flex; justify-content: space-between; align-items: flex-end;
      gap: 0.45rem; }}
    .q-left {{ min-width: 0; }}
    .q-name {{ font-size: 0.98rem; font-weight: 800; line-height: 1.2;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .q-name .mkt {{ font-size: 0.72rem; font-weight: 650; opacity: .7; margin-left: 0.35rem; }}
    .q-px {{ font-size: 1.85rem; font-weight: 800; line-height: 1.05; letter-spacing: -0.02em; }}
    .q-chg {{ font-size: 0.92rem; font-weight: 750; line-height: 1.2; }}
    .q-ba {{ display: flex; gap: 0.65rem; flex: 0 0 auto; }}
    .q-ba .lab {{ font-size: 0.72rem; opacity: .7; line-height: 1.1; }}
    .q-ba .px {{ font-size: 1.05rem; font-weight: 800; line-height: 1.15; }}
    .q-ba .bid {{ text-align: right; min-width: 3.6rem; }}
    .q-ba .ask {{ text-align: right; min-width: 3.6rem; }}
    .q-meta {{ display: flex; gap: 0.55rem; overflow-x: auto; flex-wrap: nowrap;
      font-size: 0.75rem; line-height: 1.3; padding-top: 0.22rem;
      scrollbar-width: none; white-space: nowrap; }}
    .q-meta::-webkit-scrollbar {{ display: none; }}
    .q-meta .lab {{ opacity: .65; margin-right: 0.12rem; }}
    .c-card {{ border: 1px solid rgba(128,128,128,.35); border-radius: 0.55rem;
      padding: 0.35rem 0.45rem 0.3rem; min-height: 3.4rem; }}
    .c-card .nm {{ font-size: 0.78rem; font-weight: 750; line-height: 1.2;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .c-card .px {{ font-size: 1.02rem; font-weight: 800; line-height: 1.15; }}
    .c-card .chg {{ font-size: 0.75rem; font-weight: 700; line-height: 1.2; }}
    .st-key-dash_top [data-testid="stColumn"] [data-testid="stColumn"] [data-testid="stVerticalBlock"] {{
      gap: 0.25rem; }}
    @media (max-width: 640px) {{
      [data-testid="stVerticalBlock"].st-key-dash_top > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
      }}
      [data-testid="stVerticalBlock"].st-key-dash_top > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        flex: 1 1 auto !important;
        min-width: 100% !important;
      }}
    }}
    .block-container {{ padding: 0.1rem 0.6rem 2rem; max-width: 860px; }}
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
    @media (max-width: 640px) {{
      .st-key-nav_scroll {{ max-width: 100%; }}
      .st-key-nav_scroll [data-testid="stButton"] button {{
        padding: 0.4rem 0.72rem; font-size: 0.92rem; }}
    }}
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
    @media (max-width:640px) {{
      [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: 0.35rem !important; }}
      [data-testid="stColumn"] {{ min-width: 0 !important; }}
      [data-testid="stHorizontalBlock"] {{ flex-direction: row !important; }}
      [data-testid="stRadio"] div[role="radiogroup"] {{ flex-wrap: wrap; gap: 0.2rem 0.6rem; }}
      .field-grid {{ grid-template-columns:repeat(3,1fr); }}
      .quote-head .big-price {{ font-size:1.9rem; }}
      .quote-head .stock-name {{ font-size:1.3rem; }}
      .block-container {{ padding:0.05rem 0.35rem 1.5rem; }}
      [data-testid="stHeading"] h1 {{ font-size: 1.85rem; }}
      [data-testid="stHeading"] h2 {{ font-size: 1.35rem; }}
    }}
    </style>
    """
)
_tc, _rc = st.columns([4, 1])
_tc.title("J台股看盤")
if _rc.button("🔄 重新整理"):
    st.cache_data.clear()
    st.rerun()
_NAV_PAGES = ["大盤總覽", "加密貨幣", "個股概況", "技術分析", "法人動態", "資券變化", "基本財報", "選股器", "ETF分類", "資金管理", "模擬交易", "我的資料"]
_OLD_PAGE_MAP = {"走勢圖": "個股概況", "河流圖": "基本財報"}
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
# 只存：email、最愛、筆記、鬧鈴。設定步驟見 docs/login-setup.md
# =========================


_EMAIL_OK = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_SYMBOL_OK = re.compile(r"^[A-Za-z0-9]{1,12}$")
_PRIVACY_NOTE = (
    "未登入時，本站不收集姓名或 Email。"
    "登入後只保存 Email、我的最愛、投資筆記、到價鬧鈴、均線設定和規則提醒，用來換裝置繼續使用。"
    "模擬交易只留在這次瀏覽，不會上傳。"
    "你可以在「我的資料」隨時下載或刪除。"
    "本站不保存密碼，也不出售資料。"
)


def _clean_email(value):
    text = str(value or "").strip().lower()
    if 3 <= len(text) <= 200 and _EMAIL_OK.match(text) and ".." not in text:
        return text
    return None


def _clean_symbol(value):
    text = str(value or "").strip().upper()
    return text if _SYMBOL_OK.match(text) else None


def _finite(value, lo, hi):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    if number < lo or number > hi:
        return None
    return number


def _clean_favorites(value):
    out = []
    for item in value or []:
        symbol = _clean_symbol(item)
        if symbol and symbol not in out:
            out.append(symbol)
        if len(out) >= 30:
            break
    return out


def _clean_notes(value):
    out = {}
    if not isinstance(value, dict):
        return out
    for key, text in value.items():
        symbol = _clean_symbol(key)
        note = str(text or "").strip()
        if symbol and note:
            out[symbol] = note[:2000]
        if len(out) >= 50:
            break
    return out


def _clean_alarms(value):
    out = {}
    if not isinstance(value, dict):
        return out
    for key, row in value.items():
        if str(key).startswith("__") or not isinstance(row, dict):
            continue
        symbol = _clean_symbol(key)
        if row.get("direction") not in ("漲到", "跌到"):
            continue
        price = _finite(row.get("price"), 0, 1e12)
        if symbol and price is not None:
            out[symbol] = {"direction": row["direction"], "price": price}
        if len(out) >= 50:
            break
    return out


def _clean_ma_periods(value):
    out = []
    for item in value or []:
        number = _finite(item, 1, 500)
        if number is None:
            continue
        period = int(number)
        if period not in out:
            out.append(period)
        if len(out) >= 8:
            break
    return out


def _clean_rules(value):
    out = []
    if not isinstance(value, list):
        return out
    for row in value:
        if not isinstance(row, dict):
            continue
        symbol = _clean_symbol(row.get("symbol"))
        if not symbol:
            continue
        side = row.get("ma_side") if row.get("ma_side") in ("下破", "上穿") else "下破"
        ma = _finite(row.get("ma"), 1, 500)
        item = {
            "symbol": symbol,
            "stop": _finite(row.get("stop"), 0, 1e12),
            "take": _finite(row.get("take"), 0, 1e12),
            "ma": int(ma) if ma else None,
            "ma_side": side,
            "weight_pct": _finite(row.get("weight_pct"), 0, 100),
            "capital": _finite(row.get("capital"), 0, 1e15),
            "qty": _finite(row.get("qty"), 0, 1e12),
        }
        if not any(item[key] for key in ("stop", "take", "ma", "weight_pct")):
            continue
        out = [rule for rule in out if rule["symbol"] != symbol]
        out.append(item)
        if len(out) >= 50:
            break
    return out


def _clean_paper(value):
    if not isinstance(value, dict):
        return {"cash": None, "holdings": {}, "log": []}
    cash = _finite(value.get("cash"), 0, 1e15)
    holdings = {}
    raw = value.get("holdings") if isinstance(value.get("holdings"), dict) else {}
    for key, row in raw.items():
        symbol = _clean_symbol(key)
        if not symbol or not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        qty = _finite(row[0], 0, 1e12)
        cost = _finite(row[1], 0, 1e12)
        default_mult = 1000.0 if symbol[:1].isdigit() else 1.0
        mult = _finite(row[2], 0, 1e6) if len(row) > 2 else default_mult
        if qty and cost is not None and mult:
            holdings[symbol] = [qty, cost, mult]
        if len(holdings) >= 50:
            break
    log = []
    for row in (value.get("log") or [])[-40:]:
        if not isinstance(row, dict):
            continue
        symbol = _clean_symbol(row.get("代號"))
        if symbol and row.get("動作") in ("買進", "賣出"):
            log.append({
                "時間": str(row.get("時間") or "")[:16],
                "代號": symbol,
                "動作": row["動作"],
                "價格": row.get("價格"),
                "數量": row.get("數量"),
                "獲利": row.get("獲利"),
            })
    return {"cash": cash, "holdings": holdings, "log": log}


def _notes_from_state(state):
    notes = {}
    for key, val in state.items():
        if isinstance(key, str) and key.startswith("note_") and val and not key.startswith("note___"):
            notes[key[5:]] = val
    return notes


def _export_document(email, state):
    paper = _clean_paper({
        "cash": state.get("paper_cash"),
        "holdings": state.get("paper_hold") or {},
        "log": state.get("paper_log") or [],
    })
    return {
        "app": "J台股看盤",
        "version": 1,
        "account_email": _clean_email(email),
        "stored_in_account": {
            "favorites": _clean_favorites(state.get("watchlist")),
            "notes": _clean_notes(_notes_from_state(state)),
            "price_alarms": _clean_alarms(state.get("price_alarms")),
            "crypto_alarms": _clean_alarms(state.get("crypto_alarms")),
            "ma_periods": _clean_ma_periods(state.get("ma_periods")),
            "rules": _clean_rules(state.get("rules")),
            "crypto_rules": _clean_rules(state.get("crypto_rules")),
        },
        "session_only": {
            "paper_cash": paper["cash"],
            "paper_holdings": paper["holdings"],
            "paper_log": paper["log"],
        },
    }


def _holdings_csv(holdings):
    lines = ["代號,數量,成本,單位乘數"]
    for symbol, row in (holdings or {}).items():
        lines.append("%s,%s,%s,%s" % (symbol, row[0], row[1], row[2]))
    return "\n".join(lines) + "\n"


def _parse_import(payload, owner_email):
    if not isinstance(payload, dict) or payload.get("app") != "J台股看盤" or payload.get("version") != 1:
        return None, "檔案不是本站匯出的 JSON。"
    stored = payload.get("stored_in_account")
    if not isinstance(stored, dict):
        return None, "檔案缺少資料內容。"
    file_email = _clean_email(payload.get("account_email"))
    owner = _clean_email(owner_email)
    if owner and file_email and file_email != owner:
        return None, "這份檔案屬於另一個帳號，不能匯入。"
    session = payload.get("session_only") if isinstance(payload.get("session_only"), dict) else {}
    periods = _clean_ma_periods(stored.get("ma_periods"))
    return {
        "favorites": _clean_favorites(stored.get("favorites")),
        "notes": _clean_notes(stored.get("notes")),
        "price_alarms": _clean_alarms(stored.get("price_alarms")),
        "crypto_alarms": _clean_alarms(stored.get("crypto_alarms")),
        "ma_periods": periods or [5, 10, 20, 60],
        "rules": _clean_rules(stored.get("rules")),
        "crypto_rules": _clean_rules(stored.get("crypto_rules")),
        "paper": _clean_paper({
            "cash": session.get("paper_cash"),
            "holdings": session.get("paper_holdings") or {},
            "log": session.get("paper_log") or [],
        }),
    }, None


def _secret(name):
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def _db_request(method, path, payload=None, owner=None):
    if not str(path).startswith("user_data"):
        return None
    owner = _clean_email(owner)
    if owner and payload is not None and _clean_email(payload.get("email")) != owner:
        return None
    _url = _secret("SUPABASE_URL")
    _key = _secret("SUPABASE_SERVICE_KEY")
    if not _url or not _key:
        return None
    _req = Request(
        f"{str(_url).rstrip('/')}/rest/v1/{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"apikey": _key, "Authorization": f"Bearer {_key}",
                 "Content-Type": "application/json", "Accept": "application/json",
                 "Prefer": "resolution=merge-duplicates,return=representation"},
        method=method)
    try:
        with urlopen(_req, timeout=10) as _r:
            _body = _r.read().decode()
            data = json.loads(_body) if _body else []
    except Exception:
        return None
    if owner and isinstance(data, list):
        data = [row for row in data
                if not isinstance(row, dict) or _clean_email(row.get("email")) == owner]
    return data


def _db_user_path(email):
    from urllib.parse import quote
    owner = _clean_email(_current_user_email())
    if not owner or _clean_email(email) != owner:
        return None
    return "user_data?email=eq." + quote(owner, safe="")


def _db_load(email):
    path = _db_user_path(email)
    if not path:
        return None
    rows = _db_request(
        "GET", path + "&select=email,favorites,notes,alarms,updated_at", owner=email)
    if not isinstance(rows, list) or not rows:
        return None
    row = rows[0]
    if _clean_email(row.get("email")) != _clean_email(email):
        return None
    return row


def _partition_rules(rows):
    """台股規則與加密貨幣規則分開存，換分頁不會混在一起。"""
    stock, crypto = [], []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("symbol", "")).upper() in _CRYPTO:
            crypto.append(row)
        else:
            stock.append(row)
    return stock, crypto


def _partition_alarms(raw):
    stock, crypto = {}, {}
    for key, value in (raw or {}).items():
        if str(key).startswith("__"):
            continue
        if str(key).upper() in _CRYPTO:
            crypto[str(key).upper()] = value
        else:
            stock[key] = value
    return stock, crypto


def _db_save(email):
    owner = _clean_email(email)
    if not owner or owner != _clean_email(_current_user_email()):
        return None
    alarms = _clean_alarms(st.session_state.get("price_alarms"))
    alarms.update(_clean_alarms(st.session_state.get("crypto_alarms")))
    alarms["__ma_periods__"] = _clean_ma_periods(st.session_state.get("ma_periods")) or [5, 10, 20, 60]
    alarms["__rules__"] = (
        _clean_rules(st.session_state.get("rules"))
        + _clean_rules(st.session_state.get("crypto_rules")))
    return _db_request("POST", "user_data?on_conflict=email", {
        "email": owner,
        "favorites": _clean_favorites(st.session_state.get("watchlist")),
        "notes": _clean_notes(_notes_from_state(st.session_state)),
        "alarms": alarms,
    }, owner=owner)


def _db_delete(email):
    path = _db_user_path(email)
    if not path:
        return None
    return _db_request("DELETE", path, owner=email)

def _current_user_email():
    try:
        if st.user.is_logged_in:
            return st.user.email
    except Exception:
        pass
    return None


_login_ready = False and bool(_secret("SUPABASE_URL") and _secret("SUPABASE_SERVICE_KEY")
                    and _secret("auth"))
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
        st.session_state["watchlist"] = _clean_favorites(_merged)[:30]
        for _code, _text in _clean_notes(_cloud.get("notes") or {}).items():
            st.session_state.setdefault(f"note_{_code}", _text)
        if _cloud.get("alarms"):
            _raw_alarms = dict(_cloud["alarms"])
            st.session_state["ma_periods"] = (
                _clean_ma_periods(_raw_alarms.pop("__ma_periods__", [])) or [5, 10, 20, 60])
            st.session_state["rules"] = _clean_rules(_raw_alarms.pop("__rules__", []))
            st.session_state["price_alarms"] = _clean_alarms(_raw_alarms)
        st.session_state["cloud_updated_at"] = str(_cloud.get("updated_at") or "")
    st.session_state["cloud_loaded_for"] = _user_email

# =========================
# 1. 股票資料查詢
# =========================

_CRYPTO = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "PEPE")
_CRYPTO_MAIN = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE")
_CRYPTO_NAMES = {
    "BTC": "比特幣", "ETH": "以太幣", "SOL": "Solana", "BNB": "幣安幣",
    "XRP": "瑞波幣", "DOGE": "狗狗幣", "PEPE": "Pepe",
}
_OKX_BAR = {
    "1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "60m": "1H",
    "1h": "1H", "1d": "1D", "1wk": "1W", "1mo": "1M",
}


def _okx_frame(rows):
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows, columns=[
        "ts", "Open", "High", "Low", "Close", "Volume",
        "volCcy", "volCcyQuote", "confirm"])
    frame["Date"] = pd.to_datetime(pd.to_numeric(frame["ts"]), unit="ms", utc=True).dt.tz_convert("Asia/Taipei")
    for col in ("Open", "High", "Low", "Close", "Volume"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    return frame.dropna(subset=["Close"]).set_index("Date").sort_index()


def _okx_candles(code, bar, limit=300):
    try:
        resp = requests.get(
            "https://www.okx.com/api/v5/market/history-candles",
            params={"instId": f"{code.upper()}-USDT", "bar": bar, "limit": str(limit)},
            timeout=10)
        return _okx_frame(resp.json().get("data") or [])
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=30, show_spinner=False)
def _okx_ticker(code):
    """OKX 公開報價（免金鑰）。從美國機房可連，幣安現貨網域常常不行。"""
    try:
        resp = requests.get(
            "https://www.okx.com/api/v5/market/ticker",
            params={"instId": f"{code.upper()}-USDT"}, timeout=8)
        row = (resp.json().get("data") or [None])[0]
        if not row:
            return None
        return {
            "last": float(row["last"]), "bid": float(row["bidPx"]),
            "ask": float(row["askPx"]), "open": float(row["open24h"]),
            "high": float(row["high24h"]), "low": float(row["low24h"]),
            "vol": float(row["vol24h"]),
        }
    except Exception:
        return None


@st.cache_data(ttl=300)
def get_stock(code, period, interval):
    code = code.strip().upper()

    if code in _CRYPTO:
        try:
            df = yf.Ticker(code + "-USD").history(
                period=period, interval=interval, auto_adjust=False)
            df = _drop_nontrading(df)
            if df is not None and not df.empty:
                return code, code, df
        except Exception:
            pass
        candles = _okx_candles(code, _OKX_BAR.get(interval, "1D"))
        if candles is not None and not candles.empty:
            return code, code, candles
        return None, None, pd.DataFrame()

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
                df = _drop_nontrading(df)
                if not df.empty:
                    return symbol, symbol, df

        except Exception:
            continue

    return None, None, pd.DataFrame()
def _drop_nontrading(frame):
    """無成交日（休市、價格 '--'、成交量 0 的平棒）不畫進 K 線，也不留空檔。
    有成交的一字漲跌停（開高低收相同但成交量 > 0）要保留。"""
    if frame is None or len(frame) == 0:
        return frame
    out = frame.copy()
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    need = [c for c in ("Open", "High", "Low", "Close") if c in out.columns]
    out = out.dropna(subset=need)
    if "Volume" in out.columns:
        out = out.loc[out["Volume"].fillna(0) > 0]
    if hasattr(out.index, "duplicated"):
        out = out.loc[~out.index.duplicated(keep="last")]
    return out


def _fmt_px(value):
    """報價數字：去掉多餘的 0，沒有資料顯示 —。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if math.isnan(number):
        return "—"
    # 股價與一般漲跌用兩位；只有很小的幣價才保留更多小數，避免浮點尾巴。
    if abs(number) < 0.01:
        return f"{number:,.8f}".rstrip("0").rstrip(".") or "0"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def _eval_rules(rules, symbol, price, closes, holding_value, total_capital):
    """規則引擎：停損、停利、收盤穿越均線、單檔占總資產比例。回傳中文警示。"""
    notes = []
    symbol = str(symbol).upper()
    series = list(closes) if closes is not None else []
    for rule in rules or []:
        if str(rule.get("symbol", "")).upper() != symbol:
            continue
        stop = rule.get("stop")
        if stop not in (None, "") and price <= float(stop):
            notes.append(f"停損：{symbol} 現價 {_fmt_px(price)} 已低於停損價 {_fmt_px(stop)}")
        take = rule.get("take")
        if take not in (None, "") and price >= float(take):
            notes.append(f"停利：{symbol} 現價 {_fmt_px(price)} 已高於停利價 {_fmt_px(take)}")
        period = rule.get("ma")
        side = rule.get("ma_side") or "下破"
        if period and len(series) > int(period) + 1:
            window = int(period)
            prev_ma = sum(series[-window - 1:-1]) / window
            last_ma = sum(series[-window:]) / window
            prev_close, last_close = series[-2], series[-1]
            if side == "下破" and prev_close >= prev_ma and last_close < last_ma:
                notes.append(
                    f"均線：{symbol} 收盤 {_fmt_px(last_close)} 跌破 MA{window}"
                    f"（均線 {_fmt_px(last_ma)}）")
            if side == "上穿" and prev_close <= prev_ma and last_close > last_ma:
                notes.append(
                    f"均線：{symbol} 收盤 {_fmt_px(last_close)} 上穿 MA{window}"
                    f"（均線 {_fmt_px(last_ma)}）")
        limit = rule.get("weight_pct")
        if limit not in (None, "") and holding_value and total_capital:
            share = holding_value / total_capital * 100
            if share > float(limit):
                notes.append(
                    f"占比：{symbol} 持股市值約 {_fmt_px(holding_value)}，"
                    f"占總資產 {_fmt_px(share)}%，超過設定的 {float(limit):.0f}%")
    return notes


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
    if code.isalpha() or code.upper() in _CRYPTO:  # 美股/加密貨幣
        try:
            _df = yf.Ticker(code + "-USD" if code.upper() in _CRYPTO else code).history(period="18mo", interval="1d",
                                            auto_adjust=False)
            _df = _drop_nontrading(_df)
            if len(_df) >= 20:
                return code, _df
        except Exception:
            pass
        if code.upper() in _CRYPTO:
            _df = _okx_candles(code, "1D")
            if _df is not None and len(_df) >= 20:
                return code, _df
        return None, pd.DataFrame()
    for _suffix in (".TW", ".TWO"):
        try:
            _df = yf.Ticker(code + _suffix).history(
                period="18mo", interval="1d", auto_adjust=False)
            _df = _drop_nontrading(_df)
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
    return code + suffix, _drop_nontrading(_rows_to_history(rows))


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
                if len(n) < 17:
                    return None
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
            if len(n) < 22:
                return None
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


def _finmind_insti(code, days):
    """興櫃（以及官方檔查無資料時）的三大法人。FinMind 彙整證交所／櫃買公開數字，單位股，這裡換成張。"""
    parsed = [pd.Timestamp(d) for d in days]
    if not parsed:
        return pd.DataFrame()
    start, end = min(parsed), max(parsed)
    url = ("https://api.finmindtrade.com/api/v4/data"
           "?dataset=TaiwanStockInstitutionalInvestorsBuySell"
           f"&data_id={code}&start_date={start:%Y-%m-%d}&end_date={end:%Y-%m-%d}")
    obj = _fetch_json(url)
    data = (obj or {}).get("data") if isinstance(obj, dict) else None
    if not data:
        return pd.DataFrame()
    wanted = {d.strftime("%Y-%m-%d") for d in parsed}
    buckets = {}
    for row in data:
        day = str(row.get("date") or "")
        if day not in wanted:
            continue
        buy, sell = _num(row.get("buy")), _num(row.get("sell"))
        buckets.setdefault(day, {})[str(row.get("name") or "")] = (
            0.0 if math.isnan(buy) else buy,
            0.0 if math.isnan(sell) else sell,
        )
    rows = []
    for day, slot in buckets.items():
        def _sum(keys, _slot=slot):
            buy = sell = 0.0
            for key in keys:
                if key in _slot:
                    buy += _slot[key][0]
                    sell += _slot[key][1]
            return buy, sell
        fb, fs = _sum(["Foreign_Investor", "Foreign_Dealer_Self"])
        tb, ts = _sum(["Investment_Trust"])
        if any(k in slot for k in ("Dealer_self", "Dealer_Self", "Dealer_Hedging")):
            db, ds = _sum(["Dealer_self", "Dealer_Self", "Dealer_Hedging"])
        else:
            db, ds = _sum(["Dealer"])
        lots = lambda n: n / 1000.0
        rows.append({
            "日期": pd.Timestamp(day),
            "外資買進": lots(fb), "外資賣出": lots(fs), "外資買賣超": lots(fb - fs),
            "投信買進": lots(tb), "投信賣出": lots(ts), "投信買賣超": lots(tb - ts),
            "自營商買進": lots(db), "自營商賣出": lots(ds), "自營商買賣超": lots(db - ds),
            "合計買賣超": lots((fb - fs) + (tb - ts) + (db - ds)),
        })
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows).sort_values("日期").reset_index(drop=True)
    for _c in out.columns:
        if _c != "日期":
            out[_c] = out[_c].round(0)
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def get_insti_history(market, code, days):
    """days: tuple of 'YYYY-MM-DD'。回傳 DataFrame（可能為空）。
    興櫃不在上市／上櫃三大法人檔裡，改查公開彙整；官方檔沒有這檔時也同樣改查。"""
    if market == "ESB":
        return _finmind_insti(code, days)
    parsed = [pd.Timestamp(d) for d in days]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(lambda d: _insti_one_day(market, code, d), parsed))
    rows = [r for r in rows if r]
    if not rows:
        return _finmind_insti(code, days)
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
        _ps = [p for p in str(prices or "").split("_") if p not in ("", "-")]
        _vs = [v for v in str(vols or "").split("_") if v not in ("", "-")]
        return list(zip(_ps, _vs))
    _bid = _pairs(_row.get("b"), _row.get("g"))
    _ask = _pairs(_row.get("a"), _row.get("f"))
    if not _bid and not _ask:
        return None
    return {"bid": _bid, "ask": _ask, "time": _row.get("t", ""),
            "name": str(_row.get("n") or "").strip()}


def _book_from_mis_row(row):
    if not row or not str(row.get("n") or "").strip():
        return None
    bids = [p for p in str(row.get("b") or "").split("_") if p not in ("", "-")]
    asks = [p for p in str(row.get("a") or "").split("_") if p not in ("", "-")]
    if not bids and not asks:
        return None
    key = str(row.get("key") or "")
    market = "上市" if key.startswith("tse_") else "上櫃" if key.startswith("otc_") else ""
    return {
        "name": str(row.get("n") or "").strip(),
        "bid": _num(bids[0]) if bids else float("nan"),
        "ask": _num(asks[0]) if asks else float("nan"),
        "market": market,
    }


@st.cache_data(ttl=300, show_spinner=False)
def _emerging_quotes():
    """興櫃當日買賣價與名稱。6812 這類股票不在上市／上櫃行情檔。"""
    obj = _fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics")
    out = {}
    if not isinstance(obj, list):
        return out
    for row in obj:
        code = str(row.get("SecuritiesCompanyCode") or "").strip()
        if not code:
            continue
        out[code] = {
            "name": str(row.get("CompanyName") or "").strip(),
            "bid": _num(row.get("BuyingPrice")),
            "ask": _num(row.get("SellingPrice")),
            "market": "興櫃",
        }
    return out


@st.cache_data(ttl=60, show_spinner=False)
def _live_book(code):
    """最佳買進／賣出。上市上櫃用證交所行情，興櫃用櫃買興櫃行情。"""
    if not str(code).isdigit():
        return None
    url = ("https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
           f"?ex_ch=tse_{code}.tw|otc_{code}.tw&json=1&delay=0")
    obj = _fetch_json(url)
    for row in (obj or {}).get("msgArray") or []:
        book = _book_from_mis_row(row)
        if book:
            return book
    return _emerging_quotes().get(str(code))


@st.cache_data(ttl=86400, show_spinner=False)
def _official_names():
    """上市、上櫃、興櫃簡稱。給行情檔沒帶到名稱時用。"""
    names = {}

    def _take(rows, code_key, name_keys):
        if not isinstance(rows, list):
            return
        for row in rows:
            code = str(row.get(code_key) or "").strip()
            if not code or code in names:
                continue
            for key in name_keys:
                name = str(row.get(key) or "").strip()
                if name:
                    names[code] = name
                    break

    with ThreadPoolExecutor(max_workers=4) as pool:
        listed, day_all, otc, quotes = pool.map(_fetch_json, (
            "https://openapi.twse.com.tw/v1/opendata/t187ap03_L",
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O",
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
        ))
    _take(listed, "公司代號", ("公司簡稱", "公司名稱"))
    _take(day_all, "Code", ("Name",))
    _take(otc, "SecuritiesCompanyCode", ("CompanyAbbreviation", "CompanyName"))
    _take(quotes, "SecuritiesCompanyCode", ("CompanyName",))
    for code, row in _emerging_quotes().items():
        if row.get("name") and code not in names:
            names[code] = row["name"]
    return names


@st.cache_data(ttl=300, show_spinner=False)
def _intraday(symbol):
    """盤中走勢（Yahoo 1分K，可能延遲）。"""
    try:
        _df = yf.Ticker(symbol).history(period="1d", interval="1m",
                                        auto_adjust=False)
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
_stock_root = str(st.session_state["stock_code"]).split(".")[0].upper()
if _stock_root in _CRYPTO:
    st.session_state["crypto_code"] = _stock_root
    st.session_state["stock_code"] = "2330"
if st.session_state.get("crypto_code") not in _CRYPTO:
    st.session_state["crypto_code"] = "BTC"
if "crypto_rules" not in st.session_state:
    _stock_rules, _coin_rules = _partition_rules(st.session_state.get("rules"))
    st.session_state["rules"] = _stock_rules
    st.session_state["crypto_rules"] = _coin_rules
if "crypto_alarms" not in st.session_state:
    _stock_alarms, _coin_alarms = _partition_alarms(st.session_state.get("price_alarms"))
    st.session_state["price_alarms"] = _stock_alarms
    st.session_state["crypto_alarms"] = _coin_alarms

page = st.session_state["page_choice"]
_show_quote = page in ("個股概況", "加密貨幣")
_stock_pages = {"個股概況", "技術分析", "法人動態", "資券變化", "基本財報", "資金管理", "模擬交易"}

if page in _stock_pages:
    with st.form("stock_search", clear_on_submit=True, border=False):
        search_col, button_col = st.columns([4, 1])
        typed = search_col.text_input(
            "輸入股票代號",
            value="",
            placeholder=f"代號（目前 {st.session_state['stock_code']}）",
            label_visibility="collapsed",
            icon=":material/search:",
        )
        submitted = button_col.form_submit_button("查詢", width="stretch")
    if submitted and typed.strip():
        _typed = typed.strip().upper().split(".")[0]
        if _typed in _CRYPTO:
            st.session_state["crypto_code"] = _typed
            st.session_state["coin_pick"] = _typed
            st.session_state["page_choice"] = "加密貨幣"
        else:
            st.session_state["stock_code"] = _typed
            st.session_state["fav_pills"] = (
                _typed if _typed in st.session_state.get("watchlist", []) else None)
        st.rerun()

if page == "加密貨幣":
    st.header("加密貨幣")
    _coin_now = st.session_state["crypto_code"]
    _coin_options = list(_CRYPTO_MAIN)
    if _coin_now not in _coin_options:
        _coin_options = [_coin_now] + _coin_options
    _coin_pick = st.pills(
        "幣種", _coin_options,
        default=_coin_now,
        format_func=lambda c: _CRYPTO_NAMES.get(c, c),
        key="coin_pick", label_visibility="collapsed") or _coin_now
    if _coin_pick != _coin_now:
        st.session_state["crypto_code"] = _coin_pick
        st.rerun()
    code = st.session_state["crypto_code"]
elif page in _stock_pages:
    code = str(st.session_state["stock_code"]).split(".")[0]
    if code in _CRYPTO:
        st.session_state["stock_code"] = "2330"
        code = "2330"
else:
    code = None

if code:
    stock_code = code.split(".")[0]
    name = stock_code
    with st.spinner("查詢中…"):
        symbol, df = get_daily_history(stock_code)
    if df is None or df.empty:
        symbol, name, df = get_stock(code, "2y", "1d")
    if df.empty:
        st.error("無法取得股票資料，請確認代號或稍後再試。")
        st.stop()

    shown_code = code.strip().upper().split(".")[0]
    _is_crypto = shown_code in _CRYPTO
    _is_us = bool(symbol) and not str(symbol).endswith((".TW", ".TWO"))
    _book = None if not shown_code.isdigit() else _live_book(shown_code)
    display_name = stock_names.get(shown_code)
    if not display_name and _book and _book.get("name"):
        display_name = _book["name"]
    if not display_name and shown_code.isdigit():
        try:
            display_name = _official_names().get(shown_code)
        except Exception:
            display_name = None
    if not display_name and shown_code.isdigit():
        try:
            _rk = _daily_ranking()
            _m = _rk[_rk["代號"] == shown_code]
            display_name = str(_m["名稱"].iloc[0]) if not _m.empty else None
        except Exception:
            display_name = None
    if not display_name:
        display_name = _CRYPTO_NAMES.get(shown_code, shown_code)

    latest_price = float(df["Close"].iloc[-1])
    prev_price = float(df["Close"].iloc[-2]) if len(df) >= 2 else latest_price
    change = latest_price - prev_price
    change_pct = change / prev_price * 100 if prev_price else 0.0
    volume = float(df["Volume"].iloc[-1])
    open_price = float(df["Open"].iloc[-1])
    high_price = float(df["High"].iloc[-1])
    low_price = float(df["Low"].iloc[-1])
    direction_color = "#d32f2f" if change > 0 else "#2e7d32" if change < 0 else "inherit"
    if _is_crypto:
        _ticker = _okx_ticker(shown_code)
        if _ticker:
            latest_price = _ticker["last"]
            prev_price = _ticker["open"]
            change = latest_price - prev_price
            change_pct = change / prev_price * 100 if prev_price else 0.0
            high_price = _ticker["high"]
            low_price = _ticker["low"]
            open_price = _ticker["open"]
            volume = _ticker["vol"]
            direction_color = "#d32f2f" if change > 0 else "#2e7d32" if change < 0 else "inherit"
            _book = {"bid": _ticker["bid"], "ask": _ticker["ask"], "market": "USD",
                     "name": _CRYPTO_NAMES.get(shown_code, shown_code)}

    _fp = _fmt_px
    if _book and _book.get("market"):
        _market_label = _book["market"]
    elif _is_crypto:
        _market_label = "加密貨幣"
    elif _is_us:
        _market_label = "美股"
    elif str(symbol).endswith(".TW"):
        _market_label = "上市"
    else:
        _market_label = "上櫃"
    _quote_title = shown_code if display_name == shown_code else f"{display_name} {shown_code}"
    _bid_txt = _fmt_px((_book or {}).get("bid"))
    _ask_txt = _fmt_px((_book or {}).get("ask"))
    if _is_crypto:
        _vol_txt = f"{volume:,.0f}顆"
    elif _is_us:
        _vol_txt = f"{volume:,.0f}股"
    else:
        _vol_txt = f"{volume / 1000:,.0f}張"
    if _show_quote:
        st.html(
            f"""
            <div class="q-wrap" aria-label="最新報價">
              <div class="q-top">
                <div class="q-left">
                  <div class="q-name">{_quote_title}<span class="mkt">{_market_label}</span></div>
                  <div class="q-px" style="color:{direction_color}">{_fmt_px(latest_price)}</div>
                  <div class="q-chg" style="color:{direction_color}">{'+' if change > 0 else ''}{_fp(change)}　{change_pct:+.2f}%</div>
                </div>
                <div class="q-ba">
                  <div class="bid"><div class="lab">買進</div><div class="px" style="color:#d32f2f">{_bid_txt}</div></div>
                  <div class="ask"><div class="lab">賣出</div><div class="px" style="color:#2e7d32">{_ask_txt}</div></div>
                </div>
              </div>
              <div class="q-meta">
                <span><span class="lab">開</span>{_fmt_px(open_price)}</span>
                <span><span class="lab">高</span>{_fmt_px(high_price)}</span>
                <span><span class="lab">低</span>{_fmt_px(low_price)}</span>
                <span><span class="lab">昨</span>{_fmt_px(prev_price)}</span>
                <span><span class="lab">量</span>{_vol_txt}</span>
              </div>
            </div>
            """
        )

    _alarm_key = "crypto_alarms" if _is_crypto else "price_alarms"
    _alarms = st.session_state.setdefault(_alarm_key, {})
    _alarm = _alarms.get(shown_code)
    _rule_key = "crypto_rules" if _is_crypto else "rules"
    _rules = st.session_state.setdefault(_rule_key, [])
    if _show_quote:
        if _alarm:
            _hit = ((latest_price >= _alarm["price"]) if _alarm["direction"] == "漲到"
                    else (latest_price <= _alarm["price"]))
            if _hit:
                st.warning(
                    f"🔔 投資鬧鈴：{display_name}（{shown_code}）最後資料價 {_fp(latest_price)}，"
                    f"已{_alarm['direction']}你設定的 {_alarm['price']:,.2f}")
        _hold = (st.session_state.get("paper_hold") or {}).get(shown_code)
        _mult = 1000 if shown_code[:1].isdigit() else 1
        if _hold:
            _hold_value = float(_hold[0]) * latest_price * (float(_hold[2]) if len(_hold) > 2 else _mult)
        else:
            _hold_value = 0.0
        _cash = st.session_state.get("paper_cash")
        _other = 0.0
        for _hk, _hv in (st.session_state.get("paper_hold") or {}).items():
            if _hk == shown_code:
                continue
            _hm = float(_hv[2]) if len(_hv) > 2 else (1000 if str(_hk)[:1].isdigit() else 1)
            _other += float(_hv[0]) * float(_hv[1]) * _hm
        _total_cap = (_cash + _hold_value + _other) if _cash is not None and (_hold or _other) else None
        for _rule in _rules:
            if str(_rule.get("symbol", "")).upper() == shown_code and not _hold_value:
                if _rule.get("qty") and _rule.get("capital"):
                    _hold_value = float(_rule["qty"]) * latest_price * _mult
                    _total_cap = float(_rule["capital"])
        if len(df) >= 2:
            for _msg in _eval_rules(_rules, shown_code, latest_price, list(df["Close"].astype(float)),
                                    _hold_value, _total_cap):
                st.warning(_msg)
        with st.expander("規則提醒（停損、停利、均線、占比）", expanded=False):
            st.caption("開啟本頁或按重新整理時檢查。登入後會跟這個帳號一起保存；未登入只留在這次瀏覽。")
            _mine = next((r for r in _rules if str(r.get("symbol", "")).upper() == shown_code), {})
            _rc1, _rc2 = st.columns(2)
            _stop_in = _rc1.number_input("停損價（0 表示不設）", min_value=0.0,
                                         value=float(_mine.get("stop") or 0.0), key=f"rule_stop_{shown_code}")
            _take_in = _rc2.number_input("停利價（0 表示不設）", min_value=0.0,
                                         value=float(_mine.get("take") or 0.0), key=f"rule_take_{shown_code}")
            _rm1, _rm2 = st.columns(2)
            _ma_in = _rm1.number_input("穿越均線週期（0 表示不設）", min_value=0, max_value=500,
                                       value=int(_mine.get("ma") or 0), step=1, key=f"rule_ma_{shown_code}")
            _side_in = _rm2.selectbox("穿越方向", ["下破", "上穿"],
                                      index=0 if (_mine.get("ma_side") or "下破") == "下破" else 1,
                                      key=f"rule_side_{shown_code}")
            _rw1, _rw2, _rw3 = st.columns(3)
            _pct_in = _rw1.number_input("單檔占比上限％（0 表示不設）", min_value=0.0, max_value=100.0,
                                        value=float(_mine.get("weight_pct") or 0.0), key=f"rule_pct_{shown_code}")
            _cap_in = _rw2.number_input("總資金（沒有模擬帳戶時用）", min_value=0.0,
                                        value=float(_mine.get("capital") or 0.0), key=f"rule_cap_{shown_code}")
            _qty_in = _rw3.number_input("持股數量（張/顆，沒有模擬帳戶時用）", min_value=0.0,
                                        value=float(_mine.get("qty") or 0.0), key=f"rule_qty_{shown_code}")
            if st.button("儲存此檔規則", key=f"rule_save_{shown_code}"):
                _kept = [r for r in _rules if str(r.get("symbol", "")).upper() != shown_code]
                _kept.append({
                    "symbol": shown_code,
                    "stop": _stop_in or None,
                    "take": _take_in or None,
                    "ma": int(_ma_in) or None,
                    "ma_side": _side_in,
                    "weight_pct": _pct_in or None,
                    "capital": _cap_in or None,
                    "qty": _qty_in or None,
                })
                st.session_state[_rule_key] = _kept
                st.rerun()
            if _mine and st.button("清除此檔規則", key=f"rule_clear_{shown_code}"):
                st.session_state[_rule_key] = [
                    r for r in _rules if str(r.get("symbol", "")).upper() != shown_code]
                st.rerun()
        if page == "個股概況":
            with st.expander("日成交，最後5筆"):
                recent_official = df.tail(5)[["Open", "High", "Low", "Close", "Volume"]].copy()
                recent_official.columns = ["開盤價", "最高價", "最低價", "收盤價", "成交股數"]
                st.dataframe(recent_official)
    elif page in ("技術分析", "法人動態", "資券變化", "基本財報", "資金管理", "模擬交易"):
        st.caption(f"{display_name}（{shown_code}）")

else:
    symbol = None
    df = pd.DataFrame()
    shown_code = str(st.session_state["stock_code"]).split(".")[0]
    name = shown_code
    _is_crypto = False
    _is_us = False
    _book = None
    display_name = stock_names.get(shown_code, shown_code)
    latest_price = prev_price = change = change_pct = 0.0
    volume = open_price = high_price = low_price = 0.0
    direction_color = "inherit"
    _fp = _fmt_px
    _alarms = st.session_state.setdefault("price_alarms", {})
    _alarm = None
    _rules = st.session_state.setdefault("rules", [])
    support = resistance = None
    golden_cross = death_cross = None

page = st.session_state["page_choice"]
# =========================
# 2. 技術指標計算
# =========================

support = resistance = None
golden_cross = death_cross = None
if df is not None and not df.empty:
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

def _render_crypto_board():
    """大盤旁的加密貨幣報價。點卡片進入該幣的報價和 K 線。"""
    st.markdown("**加密貨幣（美元）**")
    _cards = [(c, _CRYPTO_NAMES[c], _okx_ticker(c)) for c in _CRYPTO_MAIN]
    for _i in range(0, len(_cards), 2):
        _cols = st.columns(2)
        for _col, (_sym, _name, _tick) in zip(_cols, _cards[_i:_i + 2]):
            if not _tick:
                _col.html(f'<div class="c-card"><div class="nm">{_name} {_sym}</div>'
                          f'<div class="chg">行情暫時無法取得</div></div>')
            else:
                _last = _tick["last"]
                _chg = _last - _tick["open"]
                _pct = _chg / _tick["open"] * 100 if _tick["open"] else 0.0
                _color = "#d32f2f" if _chg > 0 else "#2e7d32" if _chg < 0 else "inherit"
                _sign = "+" if _chg > 0 else ""
                _col.html(
                    f'<div class="c-card"><div class="nm">{_name} {_sym}</div>'
                    f'<div class="px" style="color:{_color}">{_fmt_px(_last)}</div>'
                    f'<div class="chg" style="color:{_color}">{_sign}{_fmt_px(_chg)}　{_pct:+.2f}%</div></div>')
            if _col.button("看報價", key=f"dash_crypto_{_sym}", width="stretch"):
                st.session_state["crypto_code"] = _sym
                st.session_state["coin_pick"] = _sym
                st.session_state["page_choice"] = "加密貨幣"
                st.rerun()


if page == "大盤總覽":
    st.header("大盤總覽")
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
        _quote_html = f"""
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
        """
        if _idx_name == "加權指數":
            with st.container(key="dash_top"):
                _dash_l, _dash_r = st.columns([1.15, 1])
                with _dash_l:
                    st.html(_quote_html)
                with _dash_r:
                    _render_crypto_board()
        else:
            st.html(_quote_html)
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
                    x=_xdates, y=_tail["Volume"] / 1e8, name="成交量（億）",
                    marker_color=_vcol), row=2, col=1)
            _fig_idx.update_layout(
                height=420, margin=dict(l=4, r=4, t=10, b=4),
                xaxis=dict(fixedrange=True, rangeslider=dict(visible=False),
                           type="category", nticks=6),
                xaxis2=dict(fixedrange=True, type="category", nticks=6),
                yaxis=dict(fixedrange=True, title="指數",
                           range=[float(_tail["Low"].min()) * 0.99,
                                  float(_tail["High"].max()) * 1.01]),
                yaxis2=dict(fixedrange=True, title="量（億）"),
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

def _render_session_chart(symbol, prev_close):
    """行情：當日分時線＋成交量，可拖曳平移、雙擊回到全時段。"""
    intra = _drop_nontrading(_intraday(symbol))
    if intra is None or len(intra) < 5:
        st.info("盤中走勢暫時無法取得（非交易時段或資料延遲時會如此）。")
        return
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.72, 0.28], vertical_spacing=0.04)
    x = pd.to_datetime(intra.index)
    if getattr(x, "tz", None) is not None:
        x = x.tz_localize(None)
    color = "#d32f2f" if float(intra["Close"].iloc[-1]) >= prev_close else "#2e7d32"
    fig.add_trace(go.Scatter(
        x=x, y=intra["Close"], mode="lines", name="價格",
        line=dict(color=color, width=1.6)), row=1, col=1)
    fig.add_hline(y=prev_close, line_dash="dash", line_color="#888", row=1, col=1)
    vol = intra["Volume"].clip(lower=0) if "Volume" in intra.columns else None
    if vol is not None:
        fig.add_trace(go.Bar(x=x, y=vol, name="成交量",
                             marker_color="rgba(232,163,61,0.75)",
                             showlegend=False), row=2, col=1)
        vmax = float(vol.max()) if len(vol) else 0.0
        fig.update_yaxes(range=[0, vmax * 1.15 if vmax else 1],
                         autorange=False, rangemode="nonnegative",
                         tickformat=".2s", nticks=3, side="right",
                         ticklabeloverflow="hide past domain",
                         row=2, col=1)
    y0 = float(intra["Close"].min())
    y1 = float(intra["Close"].max())
    pad = max((y1 - y0) * 0.08, y1 * 0.002)
    fig.update_layout(
        height=460, margin=dict(l=4, r=4, t=8, b=4),
        showlegend=False, hovermode="x unified", dragmode="pan",
        uirevision=f"session-{symbol}")
    fig.update_xaxes(type="date", tickformat="%H:%M", nticks=4,
                     fixedrange=False, automargin=True,
                     ticklabeloverflow="hide past domain",
                     rangebreaks=[dict(bounds=["sat", "mon"]),
                                  dict(bounds=[14, 9], pattern="hour")])
    fig.update_yaxes(side="right", automargin=True, fixedrange=False,
                     ticklabeloverflow="hide past domain",
                     range=[y0 - pad, y1 + pad], nticks=5, row=1, col=1)
    fig.add_annotation(text="成交量", xref="x domain", yref="y2 domain",
                       x=0.01, y=0.95, showarrow=False,
                       font=dict(size=11), opacity=0.7)
    st.plotly_chart(fig, width="stretch", config={
        "displayModeBar": False, "scrollZoom": True, "doubleClick": "reset"})


if page in ["個股概況", "技術分析", "加密貨幣"]:

    _k_period = st.pills(
        "週期", ["行情", "日K", "週K", "月K", "分"],
        default="日K", key="k_period", label_visibility="collapsed") or "日K"
    _minute = "5分"
    if _k_period == "分":
        _minute = st.pills(
            "分鐘", ["1分", "5分", "15分", "30分", "60分"],
            default="5分", key="k_minute", label_visibility="collapsed") or "5分"
    if _k_period == "行情":
        _render_session_chart(symbol, prev_price)
    else:
        _draw_tool = st.session_state.get("draw_tool", "✖ 關閉")
        _draw_mode = _draw_tool not in (None, "✖ 關閉")
        _ov = st.pills("圖表工具",
                       ["趨勢線", "20日高點", "費波那契", "SMC"],
                       selection_mode="multi", key="overlay_pills") or []
        _show_trend = "趨勢線" in _ov
        _show_neck = "20日高點" in _ov
        _show_fib = "費波那契" in _ov
        _show_smc = "SMC" in _ov
        if not st.session_state.get("ma_periods"):
            st.session_state["ma_periods"] = [5, 10, 20, 60]
        _ma_edit, _ma_add = st.columns([3, 1])
        _ma_new = _ma_edit.number_input(
            "均線週期", min_value=1, max_value=500, value=5, step=1,
            key="ma_new_period", label_visibility="collapsed")
        if _ma_add.button("加入均線", width="stretch"):
            _period = int(_ma_new)
            _have = [int(n) for n in st.session_state["ma_periods"]]
            if _period not in _have and len(_have) < 8:
                st.session_state["ma_periods"] = sorted(_have + [_period])
                st.rerun()
        _ma_now = [int(n) for n in st.session_state["ma_periods"]]
        if _ma_now:
            _ma_cols = st.columns(len(_ma_now))
            for _i, _n in enumerate(_ma_now):
                if _ma_cols[_i].button(f"MA{_n} ✕", key=f"ma_rm_{_n}", width="stretch"):
                    st.session_state["ma_periods"] = [n for n in _ma_now if n != _n]
                    st.rerun()
        else:
            st.caption("尚未選擇均線，可在上方輸入週期後按加入。")
        _ma_palette = ["#e8a33d", "#5aa9c9", "#7a8fc7", "#9a7bb8", "#ef6c00", "#00897b", "brown", "gray"]
        ma_colors = {f"MA{n}": _ma_palette[i % len(_ma_palette)] for i, n in enumerate(_ma_now)}
        show_ma = [f"MA{n}" for n in _ma_now]
        st.selectbox("畫筆選單", ["✖ 關閉", "╱ 直線", "▭ 方框", "○ 圓形",
                              "🖊 自由畫", "🧽 橡皮擦"], key="draw_tool")
        if _draw_mode:
            st.caption("在圖上拖曳作畫；橡皮擦點一下要刪的圖形。"
                       "切換股票或重新整理後畫的線會消失。")
        _src = df
        if _k_period == "週K":
            _alt = get_stock(symbol, "5y", "1wk")[2]
            if _alt is not None and not _alt.empty:
                _src = _alt
        elif _k_period == "月K":
            _alt = get_stock(symbol, "10y", "1mo")[2]
            if _alt is not None and not _alt.empty:
                _src = _alt
        elif _k_period == "分":
            _per, _iv = {"1分": ("5d", "1m"), "5分": ("5d", "5m"), "15分": ("5d", "15m"),
                         "30分": ("1mo", "30m"), "60分": ("1mo", "60m")}[_minute]
            _alt = get_stock(symbol, _per, _iv)[2]
            if _alt is not None and not _alt.empty:
                _src = _alt
        if _src is not df:
            _src = _src.copy()
            _close = _src["Close"]
            for _n in st.session_state.get("ma_periods") or [5, 10, 20, 60]:
                _src[f"MA{_n}"] = _close.rolling(int(_n)).mean()
            _src["DIF"] = (_close.ewm(span=12, adjust=False).mean()
                           - _close.ewm(span=26, adjust=False).mean())
            _src["Signal"] = _src["DIF"].ewm(span=9, adjust=False).mean()
            _src["Histogram"] = _src["DIF"] - _src["Signal"]
            _src["K"], _src["D"] = _kd_series(_src)
        chart_data = _src[_src[["Open", "High", "Low", "Close"]].notna().all(axis=1)].copy()
        if chart_data.empty:
            st.info("這個週期的K線暫時無法取得。")
        else:
            _x = pd.to_datetime(chart_data.index)
            if getattr(_x, "tz", None) is not None:
                _x = _x.tz_localize(None)
            chart_data.index = _x
            _visible_n = {"日K": 60, "週K": 78, "月K": 48, "分": 72}.get(_k_period, 60)
            _view20 = chart_data.tail(20)
            support = float(_view20["Low"].min())
            resistance = float(_view20["High"].max())
            _macd_row = 4 if _is_tech else 3
            fig = make_subplots(
                rows=_macd_row, cols=1, shared_xaxes=True, vertical_spacing=0.05,
                row_heights=([0.50, 0.14, 0.15, 0.21] if _is_tech else [0.62, 0.15, 0.23]))
            fig.add_trace(go.Candlestick(
                x=chart_data.index, open=chart_data["Open"], high=chart_data["High"],
                low=chart_data["Low"], close=chart_data["Close"],
                increasing=dict(line=dict(color="#d32f2f", width=1.4), fillcolor="#d32f2f"),
                decreasing=dict(line=dict(color="#2e7d32", width=1.4), fillcolor="#2e7d32"),
                name="K線"), row=1, col=1)
            for _n in show_ma:
                _period = int(_n[2:])
                chart_data[_n] = chart_data["Close"].rolling(_period).mean()
            for ma in show_ma:
                fig.add_trace(go.Scatter(
                    x=chart_data.index, y=chart_data[ma], name=ma,
                    line=dict(color=ma_colors[ma], width=1.1)), row=1, col=1)
            volume_colors = ["rgba(229,57,53,0.9)" if c >= o else "rgba(0,166,81,0.9)"
                             for o, c in zip(chart_data["Open"], chart_data["Close"])]
            fig.add_trace(go.Bar(
                x=chart_data.index, y=chart_data["Volume"].clip(lower=0),
                marker_color=volume_colors, name="成交量", showlegend=False), row=2, col=1)
            for _mv, _mvc in ((5, "#5aa9c9"), (20, "#e8a33d")):
                fig.add_trace(go.Scatter(
                    x=chart_data.index,
                    y=chart_data["Volume"].clip(lower=0).rolling(_mv).mean(),
                    name=f"MV{_mv}", showlegend=False,
                    line=dict(color=_mvc, width=1.8)), row=2, col=1)
            macd_colors = ["rgba(229,57,53,0.9)" if value >= 0 else "rgba(0,166,81,0.9)"
                           for value in chart_data["Histogram"]]
            fig.add_trace(go.Bar(
                x=chart_data.index, y=chart_data["Histogram"], marker_color=macd_colors,
                name="MACD柱狀圖", showlegend=False), row=_macd_row, col=1)
            fig.add_trace(go.Scatter(
                x=chart_data.index, y=chart_data["DIF"], name="DIF",
                line=dict(color="#ffb300", width=1)), row=_macd_row, col=1)
            fig.add_trace(go.Scatter(
                x=chart_data.index, y=chart_data["Signal"], name="訊號線",
                line=dict(color="#64b5f6", width=1)), row=_macd_row, col=1)
            golden_data = chart_data[(
                (chart_data["DIF"].shift(1) <= chart_data["Signal"].shift(1))
                & (chart_data["DIF"] > chart_data["Signal"])).fillna(False)]
            fig.add_trace(go.Scatter(
                x=golden_data.index, y=golden_data["DIF"], mode="markers",
                marker=dict(color="red", size=11, symbol="triangle-up"),
                name="黃金交叉", showlegend=False), row=_macd_row, col=1)
            death_data = chart_data[(
                (chart_data["DIF"].shift(1) >= chart_data["Signal"].shift(1))
                & (chart_data["DIF"] < chart_data["Signal"])).fillna(False)]
            fig.add_trace(go.Scatter(
                x=death_data.index, y=death_data["DIF"], mode="markers",
                marker=dict(color="green", size=11, symbol="triangle-down"),
                name="死亡交叉", showlegend=False), row=_macd_row, col=1)
            if _is_tech:
                for _kd_col, _kd_name, _kd_color in (("K", "K", "orange"), ("D", "D", "deepskyblue")):
                    fig.add_trace(go.Scatter(
                        x=chart_data.index, y=chart_data[_kd_col], name=_kd_name,
                        showlegend=False, line=dict(color=_kd_color, width=1.4)), row=3, col=1)
                for _level in (20, 80):
                    fig.add_hline(y=_level, line_dash="dot", line_color="gray", row=3, col=1)
                fig.update_yaxes(range=[0, 100], nticks=3, row=3, col=1)
            _view = chart_data.tail(min(_visible_n, len(chart_data)))
            if len(_view) >= 2:
                _bar = _view.index[-1] - _view.index[-2]
            else:
                _bar = pd.Timedelta(days=1)
            _x_range = [_view.index[0] - _bar * 0.6, _view.index[-1] + _bar * 0.6]
            fig.update_layout(
                height=620 if _is_tech else 520, autosize=True,
                xaxis_rangeslider_visible=False, dragmode="pan",
                margin=dict(l=2, r=2, t=6, b=2), font=dict(size=11),
                showlegend=False, hovermode="x unified",
                uirevision=f"{shown_code}-{_k_period}-{_minute}")
            price_low = float(_view["Low"].min())
            price_high = float(_view["High"].max())
            pad = max((price_high - price_low) * 0.06, price_high * 0.004)
            _axis_font = dict(size=10)
            fig.update_yaxes(side="right", automargin=True, showline=False,
                             tickfont=_axis_font, ticklabeloverflow="hide past domain",
                             gridcolor="rgba(128,128,128,0.18)")
            fig.update_yaxes(range=[price_low - pad, price_high + pad],
                             nticks=5, tickformat=",.2f", fixedrange=False, row=1, col=1)
            fig.update_yaxes(nticks=4, fixedrange=True, row=_macd_row, col=1)
            _panel_labels = [(2, "成交量")] + ([(3, "KD")] if _is_tech else []) + [(_macd_row, "MACD")]
            for row, label in _panel_labels:
                axis = "y" if row == 1 else f"y{row}"
                fig.add_annotation(text=label, xref="x domain", yref=f"{axis} domain",
                                   x=0.01, y=0.96, showarrow=False, font=dict(size=11), opacity=0.7)
            _breaks = [dict(bounds=["sat", "mon"])]
            if _k_period == "分":
                _breaks.append(dict(bounds=[14, 9], pattern="hour"))
                _tickformat = "%m/%d %H:%M"
            else:
                _tickformat = "%Y/%m" if _k_period == "月K" else "%m/%d"
                if len(chart_data) >= 2:
                    _days = pd.DatetimeIndex(chart_data.index).normalize().unique()
                    _missing = pd.bdate_range(_days.min(), _days.max()).difference(_days)
                    if len(_missing):
                        _breaks.append(dict(values=[d.strftime("%Y-%m-%d") for d in _missing]))
            fig.update_xaxes(type="date", tickformat=_tickformat, nticks=4,
                             fixedrange=False, automargin=True, tickfont=_axis_font,
                             ticklabeloverflow="hide past domain", rangebreaks=_breaks,
                             rangeslider_visible=False, range=_x_range)
            if _show_trend and len(chart_data) >= 20:
                _xn = list(range(len(chart_data)))
                import numpy as _np
                _slope, _intercept = _np.polyfit(_xn, chart_data["Close"].values, 1)
                fig.add_trace(go.Scatter(
                    x=chart_data.index, y=_intercept + _slope * pd.Series(_xn).values,
                    mode="lines", name="趨勢線",
                    line=dict(color="#1565c0", width=2, dash="dash")), row=1, col=1)
            if _show_neck:
                fig.add_hline(y=float(chart_data["High"].tail(20).max()), line_dash="solid",
                              line_color="#7b1fa2", annotation_text="20日高點",
                              annotation_position="top left", row=1, col=1)
            if _show_fib:
                _seg = chart_data.tail(120)
                _hi, _lo = float(_seg["High"].max()), float(_seg["Low"].min())
                for _r in (0.236, 0.382, 0.5, 0.618):
                    fig.add_hline(y=_hi - (_hi - _lo) * _r, line_dash="dot", line_color="#f4b400",
                                  annotation_text=f"Fib {_r:.3f}", annotation_position="top left",
                                  row=1, col=1)
            if _show_smc and len(chart_data) >= 30:
                _seg = chart_data.tail(60)
                _ph = float(_seg["High"].iloc[:-5].max())
                _pl = float(_seg["Low"].iloc[:-5].min())
                fig.add_hline(y=_ph, line_dash="dash", line_color="#d32f2f",
                              annotation_text="區間前高", annotation_position="top left", row=1, col=1)
                fig.add_hline(y=_pl, line_dash="dash", line_color="#2e7d32",
                              annotation_text="區間前低", annotation_position="bottom left", row=1, col=1)
                _last = float(chart_data["Close"].iloc[-1])
                if _last > _ph:
                    fig.add_annotation(x=chart_data.index[-1], y=_last, text="越過區間高點↑",
                                       showarrow=True, font=dict(color="#d32f2f", size=12), row=1, col=1)
                elif _last < _pl:
                    fig.add_annotation(x=chart_data.index[-1], y=_last, text="結構跌破↓",
                                       showarrow=True, font=dict(color="#2e7d32", size=12), row=1, col=1)
                _down = _seg[_seg["Close"] < _seg["Open"]]
                if not _down.empty:
                    _ob = _down.iloc[-1]
                    fig.add_shape(type="rect", xref="x", yref="y",
                                  x0=_down.index[-1], x1=chart_data.index[-1],
                                  y0=float(_ob["Low"]), y1=float(_ob["High"]),
                                  fillcolor="rgba(21,101,192,0.18)",
                                  line=dict(color="#1565c0", width=1), row=1, col=1)
                    fig.add_annotation(x=chart_data.index[-1], y=float(_ob["High"]),
                                       text="最近下跌K棒區間", showarrow=False,
                                       font=dict(color="#1565c0", size=11), row=1, col=1)
            _vol_max = chart_data["Volume"].clip(lower=0).max()
            _vol_max = float(_vol_max) if pd.notna(_vol_max) else 0.0
            fig.update_yaxes(range=[0, _vol_max * 1.18 if _vol_max else 1],
                             autorange=False, rangemode="nonnegative", fixedrange=True,
                             tickformat=".2s", nticks=3, side="right",
                             ticklabeloverflow="hide past domain", row=2, col=1)
            if _draw_mode:
                fig.update_layout(
                    dragmode={"╱ 直線": "drawline", "▭ 方框": "drawrect",
                              "○ 圓形": "drawcircle", "🖊 自由畫": "drawopenpath",
                              "🧽 橡皮擦": "eraseshape"}.get(_draw_tool, "drawline"),
                    newshape=dict(line_color="#d32f2f", line_width=2,
                                  fillcolor="rgba(211,47,47,0.25)"))
                _chart_config = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}
            else:
                fig.update_layout(dragmode="pan")
                _chart_config = {"displayModeBar": False, "scrollZoom": True, "doubleClick": "reset"}
            st.plotly_chart(fig, width="stretch", config=_chart_config)


    if page == "個股概況":
        _support_levels, _resistance_levels = _support_resistance_levels(
            df, latest_price)
        st.subheader("支撐壓力")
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

def _insti_market():
    if _is_us or _is_crypto:
        return None
    if _book and _book.get("market") == "興櫃":
        return "ESB"
    if str(symbol).endswith(".TW"):
        return "TWSE"
    return "TPEX"


def _render_insti_summary():
    _market = _insti_market()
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
        st.dataframe(pd.DataFrame({
            "法人": ["外資", "投信", "自營商", "合計"],
            "買進（張）": [_row["外資買進"], _row["投信買進"],
                          _row["自營商買進"], _row["外資買進"] + _row["投信買進"] + _row["自營商買進"]],
            "賣出（張）": [_row["外資賣出"], _row["投信賣出"],
                          _row["自營商賣出"], _row["外資賣出"] + _row["投信賣出"] + _row["自營商賣出"]],
            "買賣超（張）": [_row["外資買賣超"], _row["投信買賣超"],
                            _row["自營商買賣超"], _row["合計買賣超"]],
        }), hide_index=True, width="stretch")
        _src = ("公開三大法人彙整" if _market == "ESB"
                else "證交所" if _market == "TWSE" else "櫃買中心")
        st.caption(f"資料日期 {_row['日期']:%Y-%m-%d}，來源：{_src}。")


if page == "個股概況":
    with st.expander("三大法人摘要（點選展開）", expanded=True):
        if _is_us or _is_crypto:
            st.info("三大法人為台股專屬資料。")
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

    with st.expander("均線數值（點選展開）", expanded=False):
                _ma_cells = []
                for _n in (st.session_state.get("ma_periods") or [5, 10, 20, 60]):
                    _ser = df["Close"].rolling(int(_n)).mean()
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

    with st.expander("五檔報價（點選展開）", expanded=False):
                if _is_us:
                    st.info("五檔報價為台股專屬資料。")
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

    with st.expander("盤中走勢（點選展開）", expanded=False):
                _intra = _intraday(symbol)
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

    with st.expander("累計漲跌（點選展開）", expanded=False):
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


def _recent_days(count=10):
    _days = pd.DatetimeIndex(df.index).normalize().unique().sort_values()
    return tuple(d.strftime("%Y-%m-%d") for d in _days[-count:])


_market_code = _insti_market() or ("TWSE" if str(symbol).endswith(".TW") else "TPEX")
_source_name = {"TWSE": "證交所", "ESB": "公開三大法人彙整"}.get(_market_code, "櫃買中心")

if page == "法人動態":
    st.header("法人動態（三大法人買賣超）"); st.caption("單位：張，四捨五入後合計可能差1張。來源：證交所／櫃買中心官方資料。")
    if _is_us or _is_crypto:
        st.info("三大法人為台股專屬資料。")
    with st.spinner("查詢法人資料…"):
        _insti = (pd.DataFrame() if (_is_us or _is_crypto) else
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
                _cat = st.selectbox("分類", ["個股", "ETF"], key="insti_cat")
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
        st.info("融資融券為台股專屬資料。")
    with st.spinner("查詢資券資料…"):
        _margin = (pd.DataFrame() if (_is_us or _is_crypto) else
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
                            st.dataframe(eps_table[["Reported EPS", "近四季EPS"]])
                            st.write("近5年收盤價，最後5筆")
                            st.dataframe(river_price[["Close"]].tail(5))
                            st.write("股價與近四季EPS對齊後，最後5筆")
                        st.dataframe(river.tail(5))

if page == "選股器":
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
        _screen_days = pd.bdate_range(
            end=pd.Timestamp.now(tz="Asia/Taipei").normalize(), periods=6)
        for _d in reversed(_screen_days):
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

# =========================
# 4. 技術分析判讀
# =========================
if page == "ETF分類":
    st.header("ETF分類")
    st.caption("上市ETF依名稱關鍵字分類，一檔可能同時出現在多個分類，分類檔數加總會超過全部。官方公開資料，僅供參考。")
    _cat = st.selectbox("分類", ["全部","高股息","台股大盤","美股","債券","槓桿反向","半導體科技","主動式"])
    try:
        _r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL", timeout=20).json()
        _rows=[x for x in _r if x.get("Code","").startswith("00")]
        def _match(n):
            if _cat=="全部": return True
            if _cat=="高股息": return "高股息" in n or "優息" in n
            if _cat=="美股": return any(k in n for k in ["美國","標普","那斯達克","道瓊"])
            if _cat=="債券": return "債" in n
            if _cat=="槓桿反向": return any(k in n for k in ["正2","反1","槓桿"])
            if _cat=="半導體科技": return any(k in n for k in ["半導體","科技","AI"])
            if _cat=="主動式": return "主動" in n
            return any(k in n for k in ["台灣50","台股","加權"])
        _rows=[x for x in _rows if _match(x.get("Name",""))]
        st.write(f"{_cat}：{len(_rows)}檔")
        st.dataframe(pd.DataFrame([{"代號":x["Code"],"名稱":x["Name"],"收盤":x.get("ClosingPrice"),"成交量":x.get("TradeVolume")} for x in _rows]), hide_index=True, width="stretch")
    except Exception:
        st.info("資料暫時無法取得")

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
        st.dataframe(pd.DataFrame([{"代號":k,"數量":v[0],"成本":round(v[1],2),"最後資料價":_hold_px.get(k),"市值":round(v[0]*(_hold_px.get(k) or v[1])*(v[2] if len(v)>2 else 1000)),"未實現損益":round((_hold_px[k]-v[1])*v[0]*(v[2] if len(v)>2 else 1000)) if _hold_px.get(k) else None} for k,v in st.session_state["paper_hold"].items()]), hide_index=True, width="stretch")
    if st.session_state.get("paper_log"): st.dataframe(pd.DataFrame(st.session_state["paper_log"]), hide_index=True, width="stretch")
    if st.button("重置模擬帳戶"):
        st.session_state["paper_cash"]=10000000.0; st.session_state["paper_hold"]={}; st.session_state["paper_log"]=[]
        st.rerun()

if page == "資金管理":
    with st.expander("投資鬧鈴・投資筆記（點開展開）", expanded=False):
        st.caption("鬧鈴僅在開啟本頁時檢查，不會主動推播；筆記只存在本次瀏覽。")
        _alarm_cols = st.columns([1, 2, 1])
        _alarm_dir = _alarm_cols[0].selectbox(
            "條件", ["漲到", "跌到"], key=f"alarm_dir_{shown_code}",
            index=0 if not _alarm or _alarm["direction"] == "漲到" else 1)
        _alarm_price = _alarm_cols[1].number_input(
            "提醒價格", min_value=0.0, key=f"alarm_price_{shown_code}",
            value=float(_alarm["price"]) if _alarm else latest_price, step=0.5)
        if _alarm_cols[2].button("設定鬧鈴"):
            _alarms[shown_code] = {"direction": _alarm_dir, "price": _alarm_price}
            st.rerun()
        if _alarm and st.button("取消鬧鈴"):
            _alarms.pop(shown_code, None)
            st.rerun()
        st.text_area(f"{display_name}（{shown_code}）投資筆記",
                     key=f"note_{shown_code}", height=90)

# 我的最愛只在個股概況顯示（main 的調整）。Cookie 提示不再每次跳出。
_fav_param = st.query_params.get("fav", "")
_url_favs = [c.upper() for c in _fav_param.split(",")
             if c.isalnum() and 3 <= len(c) <= 6][:30]
_url_fav_str = ",".join(_url_favs)
if "watchlist" not in st.session_state:
    st.session_state["watchlist"] = _url_favs
    st.session_state["_fav_url_seen"] = _url_fav_str
elif _url_fav_str and st.session_state.get("_fav_url_seen") != _url_fav_str:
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
if page == "個股概況":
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
            "我的最愛（左右滑動選擇）", _watch,
            default=_current if _current in _watch else None,
            format_func=lambda c: f"★ {stock_names.get(c, c)} {c}",
            label_visibility="collapsed", key="fav_pills")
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
                if _del_cols[_i % 3].button(
                        f"✕ {stock_names.get(_c, _c)} {_c}", key=f"fav_del_{_c}", width="stretch"):
                    st.session_state["watchlist"] = [x for x in _watch if x != _c]
                    st.rerun()
    st.divider()
    with st.expander("👤 登入／我的帳號（點開展開）", expanded=False):
        if not _login_ready:
            st.caption("登入功能暫時關閉，之後再開放。"
                       "目前最愛可先用網址書籤保存，不收集個人資料。")
        elif _user_email:
            st.write(f"已登入：{_user_email}")
            st.caption("最愛、筆記、鬧鈴、均線和規則會同步到你的帳號。"
                       "查看、下載或刪除請到「我的資料」。")
            if st.button("開啟我的資料", width="stretch"):
                st.session_state["page_choice"] = "我的資料"
                st.rerun()
            if st.button("登出", width="stretch"):
                st.logout()
        else:
            st.caption("用 Google 帳號登入後，最愛、筆記、鬧鈴跨裝置同步。"
                       "只保存 email、最愛、筆記與鬧鈴，不保存密碼、不賣資料。"
                       "未滿 18 歲請在家長或監護人同意下使用。")
            _consent = st.checkbox("我同意隱私權政策（見頁尾）並同意保存上述資料")
            if st.button("使用 Google 登入", width="stretch", disabled=not _consent):
                st.login("google")
    with st.expander("說明與政策（資料來源・隱私・條款・Cookie）", expanded=False):
        st.caption("本系統為財務金融與Python學習用途，"
                   "不構成投資建議。交易費率請依商品與券商調整。"
                   "實際費用取整、價格跳動單位、流動性及成交結果可能與試算不同。")
        st.caption("資料來源：日K優先使用 Yahoo Finance，無法取得時使用證交所／櫃買中心公開資料；"
                   "三大法人、融資融券、月營收與選股器為證交所／櫃買中心官方公開資料。"
                   "週K、月K與分K為 Yahoo Finance。加密貨幣行情為 OKX 公開 API。")
        st.markdown("**隱私權政策**")
        st.write(_PRIVACY_NOTE
                 + " 行情資料來自臺灣證券交易所、證券櫃檯買賣中心公開資料、Yahoo Finance 與 OKX，"
                 "登入服務由 Google 提供。"
                 "未滿 18 歲使用者請在家長或監護人同意下使用。"
                 "其他疑問請透過網站公告的聯絡方式提出（聯絡方式待填寫）。")
        st.markdown("**服務條款與退款政策**")
        st.write("本站為免費資訊工具，所有行情與分析僅供參考，不構成投資建議，"
                 "不保證獲利，投資決策與損益由使用者自行承擔。"
                 "資料可能延遲或有誤，請以證交所／櫃買中心公告為準。"
                 "本站目前完全免費、無付費方案、無隱藏費用，因此無退款事項；"
                 "未來若推出付費功能，將事先公告價格與退款方式，經你同意才收費。"
                 "本站沒有電子報或訂閱推播，因此無取消訂閱事項。")
        st.markdown("**Cookie 政策**")
        st.write("本站只使用維持網站運作的必要 Cookie（例如記住本次瀏覽狀態），"
                 "不使用廣告追蹤 Cookie。第三方服務僅有網站託管（Streamlit）"
                 "與行情資料來源（證交所、櫃買中心、Yahoo Finance、OKX），"
                 "已檢查其用途與本站功能直接相關。你可在瀏覽器設定中封鎖 Cookie，"
                 "但部分功能可能無法正常運作。")
        st.caption("營運者資訊：待填寫（正式營運前補上名稱與聯絡方式）｜字型使用系統字型，標誌為本站自有圖檔")






def _apply_privacy_bundle(bundle):
    st.session_state["watchlist"] = bundle["favorites"]
    st.session_state["price_alarms"] = bundle["price_alarms"]
    st.session_state["crypto_alarms"] = bundle.get("crypto_alarms") or {}
    st.session_state["ma_periods"] = bundle["ma_periods"]
    st.session_state["rules"] = bundle["rules"]
    st.session_state["crypto_rules"] = bundle.get("crypto_rules") or []
    for key in [k for k in list(st.session_state.keys()) if str(k).startswith("note_")]:
        del st.session_state[key]
    for code, note in bundle["notes"].items():
        st.session_state["note_" + code] = note
    paper = bundle["paper"]
    if paper["cash"] is not None:
        st.session_state["paper_cash"] = paper["cash"]
        st.session_state["paper_hold"] = paper["holdings"]
        st.session_state["paper_log"] = paper["log"]
    st.session_state.pop("cloud_deleted_for", None)
    st.session_state.pop("cloud_last_sync", None)
    st.session_state["confirm_wipe"] = False


def _clear_privacy_state():
    st.session_state["watchlist"] = []
    st.session_state["price_alarms"] = {}
    st.session_state["crypto_alarms"] = {}
    st.session_state["ma_periods"] = [5, 10, 20, 60]
    st.session_state["rules"] = []
    st.session_state["crypto_rules"] = []
    st.session_state["paper_cash"] = 10000000.0
    st.session_state["paper_hold"] = {}
    st.session_state["paper_log"] = []
    for key in [k for k in list(st.session_state.keys()) if str(k).startswith("note_")]:
        del st.session_state[key]
    if "fav" in st.query_params:
        del st.query_params["fav"]
    st.session_state.pop("cloud_last_sync", None)
    st.session_state["confirm_wipe"] = False


def _fmt_rule(rule):
    bits = [rule["symbol"]]
    if rule.get("stop"):
        bits.append("停損 %s" % rule["stop"])
    if rule.get("take"):
        bits.append("停利 %s" % rule["take"])
    if rule.get("ma"):
        bits.append("MA%s %s" % (rule["ma"], rule.get("ma_side") or ""))
    if rule.get("weight_pct"):
        bits.append("占比 %s%%" % rule["weight_pct"])
    return " ".join(bits)


if page == "我的資料":
    st.header("我的資料")
    st.info(_PRIVACY_NOTE)
    _doc = _export_document(_user_email, st.session_state)
    _stored = _doc["stored_in_account"]
    _paper = _doc["session_only"]
    if _user_email:
        st.write("帳號：" + _user_email)
        _updated = st.session_state.get("cloud_updated_at") or ""
        st.caption("下面這些會存進你的帳號" + (("，上次更新 " + _updated) if _updated else "。"))
    else:
        st.write("目前沒有登入。")
        st.caption("下面這些只在這次瀏覽，沒有上傳到伺服器。")
    _fav = "、".join(_stored["favorites"]) or "沒有"
    _notes = "、".join("%s（%d 字）" % (k, len(v)) for k, v in _stored["notes"].items()) or "沒有"
    _alarm_rows = dict(_stored["price_alarms"])
    _alarm_rows.update(_stored.get("crypto_alarms") or {})
    _alarms_txt = "、".join(
        "%s %s %s" % (k, v["direction"], v["price"]) for k, v in _alarm_rows.items()
    ) or "沒有"
    _ma_txt = "、".join(str(n) for n in _stored["ma_periods"]) or "尚未自訂（畫面上預設 5、10、20、60）"
    _rule_rows = list(_stored["rules"]) + list(_stored.get("crypto_rules") or [])
    _rules_txt = "、".join(_fmt_rule(r) for r in _rule_rows) or "沒有"
    _holds = _paper["paper_holdings"]
    _hold_txt = "、".join("%s %s 單位、成本 %s" % (k, v[0], v[1]) for k, v in _holds.items()) or "沒有"
    st.markdown("**存在帳號裡的資料**" if _user_email else "**這次瀏覽的資料（沒有上傳）**")
    st.write("我的最愛：" + _fav)
    st.write("投資筆記：" + _notes)
    if _stored["notes"]:
        with st.expander("筆記全文"):
            for _code, _note in _stored["notes"].items():
                st.write("%s：%s" % (_code, _note))
    st.write("到價鬧鈴：" + _alarms_txt)
    st.write("均線設定：" + _ma_txt)
    st.write("規則提醒：" + _rules_txt)
    st.markdown("**只留在這次瀏覽，不會上傳**")
    st.write("模擬現金：" + ("沒有" if _paper["paper_cash"] is None else str(_paper["paper_cash"])))
    st.write("模擬持股：" + _hold_txt)
    st.write("模擬成交紀錄：%d 筆" % len(_paper["paper_log"]))
    st.download_button(
        "下載全部資料（JSON）",
        data=json.dumps(_doc, ensure_ascii=False, indent=2),
        file_name="j-my-data.json",
        mime="application/json",
        width="stretch")
    st.download_button(
        "下載模擬持股（CSV）",
        data=_holdings_csv(_holds),
        file_name="j-holdings.csv",
        mime="text/csv",
        width="stretch")
    st.caption("CSV 是這次瀏覽的模擬持股。還沒有持股時，檔案只會有欄位名稱。")
    _upload = st.file_uploader("匯入先前下載的 JSON", type=["json"], key="privacy_import")
    if st.button("匯入並覆蓋現有資料", width="stretch"):
        if _upload is None:
            st.error("請先選擇檔案。")
        elif _upload.size and _upload.size > 500_000:
            st.error("檔案太大。")
        else:
            try:
                _payload = json.loads(_upload.getvalue().decode("utf-8"))
            except Exception:
                _payload = None
            _bundle, _err = _parse_import(_payload, _user_email)
            if _err:
                st.error(_err)
            else:
                _apply_privacy_bundle(_bundle)
                st.success("已匯入。登入時會一併存進你的帳號；模擬持股仍只留在這次瀏覽。")
                st.rerun()
    if not st.session_state.get("confirm_wipe"):
        _wipe_label = "刪除我的全部資料並登出" if _user_email else "清除這次瀏覽的資料"
        if st.button(_wipe_label, width="stretch"):
            st.session_state["confirm_wipe"] = True
            st.rerun()
    else:
        st.warning("確定要刪除？最愛、筆記、鬧鈴、均線、規則都會清掉"
                   + ("，並登出。" if _user_email else "。這次瀏覽的模擬交易也會重置。")
                   + "此動作無法復原。")
        if st.button("確定刪除", type="primary", width="stretch"):
            if _user_email:
                _gone = _db_delete(_user_email)
                if _gone is None:
                    st.error("雲端刪除失敗，資料還在，請稍後再試。")
                else:
                    st.session_state["cloud_deleted_for"] = _user_email
                    _clear_privacy_state()
                    st.logout()
            else:
                _clear_privacy_state()
                st.rerun()
        if st.button("取消", width="stretch"):
            st.session_state["confirm_wipe"] = False
            st.rerun()


# 雲端同步：最愛/筆記/鬧鈴有變更時才寫入
if (_user_email and st.session_state.get("cloud_loaded_for") == _user_email
        and st.session_state.get("cloud_deleted_for") != _user_email):
    _sync_state = json.dumps({
        "f": st.session_state.get("watchlist", []),
        "n": {k: v for k, v in st.session_state.items()
              if k.startswith("note_") and v},
        "a": st.session_state.get("price_alarms", {}),
        "ca": st.session_state.get("crypto_alarms", {}),
        "m": st.session_state.get("ma_periods") or [],
        "r": st.session_state.get("rules") or [],
        "cr": st.session_state.get("crypto_rules") or [],
    }, sort_keys=True, ensure_ascii=False, default=str)
    if st.session_state.get("cloud_last_sync") != _sync_state:
        _db_save(_user_email)
        st.session_state["cloud_last_sync"] = _sync_state
