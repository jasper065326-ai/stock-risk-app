import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import math
import time
from plotly.subplots import make_subplots
import json
import re
import html as _html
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
_NAV_PAGES = ["大盤總覽", "熱力圖", "加密貨幣", "個股概況", "ETF專區", "技術分析", "AI操盤室", "量化回測", "模擬練習", "法人動態", "資券變化", "基本財報", "選股器"]
_OLD_PAGE_MAP = {"走勢圖": "個股概況", "河流圖": "基本財報", "遊戲區": "模擬練習", "模擬交易": "模擬練習", "資金管理": "模擬練習"}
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
    _rows = _db_request("GET", f"user_data?email=eq.{_q(email)}&select=*")
    return _rows[0] if _rows else None


def _db_save(email):
    _notes = {k[5:]: v for k, v in st.session_state.items()
              if k.startswith("note_") and v}
    _db_request("POST", "user_data", {
        "email": email,
        "favorites": st.session_state.get("watchlist", []),
        "notes": _notes,
        "alarms": st.session_state.get("price_alarms", {}),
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
        if _cloud.get("alarms"):
            st.session_state["price_alarms"] = _cloud["alarms"]
    st.session_state["cloud_loaded_for"] = _user_email

# =========================
# 說明與政策：每一頁都顯示（免責・資料來源・隱私・條款・Cookie）
# 寫成函式：頁尾呼叫一次；提早結束的頁面（量化回測、查無資料）在 st.stop() 前也呼叫
# =========================
_CONTACT_URL = "https://github.com/jasper065326-ai/stock-risk-app/issues"


def _policy_footer():
    st.divider()
    st.caption("資料僅供參考，不構成投資建議，也不保證獲利。資料可能延遲或有誤，請以交易所公告為準。")
    with st.expander("說明與政策（資料來源・隱私・條款・Cookie）", expanded=False):
        st.caption(
            "本系統為財務金融與Python學習用途，"
            "不構成投資建議，本站並非證券投資顧問事業，不提供個別買賣推介。"
            "交易費率請依商品與券商調整。"
            "實際費用取整、價格跳動單位、流動性及"
            "成交結果可能與試算不同。"
        )
        st.caption(
            "資料來源：台股日K優先使用臺灣證券交易所／證券櫃檯買賣中心官網公開資料，無法取得時才用 Yahoo Finance；"
            "三大法人、融資融券、月營收、指數與選股器為證交所／櫃買中心官方公開資料（政府資料開放授權）。"
            "週K、月K、分K與量化回測（還原除權息日K）為 Yahoo Finance；加密貨幣行情為 OKX 公開 API；新聞標題與連結來自 Google News，"
            "內容著作權屬原媒體所有，本站只顯示標題並連回原文。"
            "各資料之著作權與使用條款屬原提供者，本站為免費、非商業用途，不轉售資料。"
        )

        st.markdown("**隱私權政策與個人資料蒐集告知事項（依個人資料保護法第 8 條）**")
        st.markdown(f"""
    未登入使用時，本站不收集姓名、電話、Email 等個人資料；我的最愛寫在網址參數中由你自行保存，筆記與鬧鈴只存在本次瀏覽。
    以下為你選擇用 Google 登入時的告知事項：

    1. **蒐集者名稱**：J台股看盤（個人開發者，非營利、非證券業者）。
    2. **蒐集目的**：跨裝置同步你的設定（法定特定目的：○九○ 消費者、客戶管理與服務；一三五 資（通）訊服務；一三六 資（通）訊與資料庫管理）。不做行銷、不出售、不做個人化廣告。
    3. **個人資料類別**：C001 辨識個人者（Google 帳號 Email），以及你自行輸入的我的最愛、投資筆記與價格鬧鈴。不保存密碼、姓名、電話或身分證字號。
    4. **利用期間、地區、對象及方式**：
       - 期間：保存到你刪除資料或停止使用為止。
       - 地區：資料存放在 Supabase 雲端資料庫，伺服器可能位於臺灣境外；登入驗證由 Google 提供。
       - 對象：僅限本站營運者，以及受託處理的服務商（Supabase、Google、Streamlit）。
       - 方式：以加密連線傳輸，只用於載入與同步你的設定。
    5. **你的權利與行使方式（個資法第 3 條）**：
       - 查詢、閱覽、製給複製本：在「個股概況」頁的「登入／我的帳號」按「下載我的資料」。
       - 刪除、停止蒐集處理利用：在同一處按「刪除我的全部資料」，或直接登出不再使用。
       - 補充或更正：直接在網站修改最愛、筆記與鬧鈴，資料會自動更新。
       - 其他請求：請到 [GitHub Issues]({_CONTACT_URL}) 提出。
    6. **不提供的影響**：你可以自由選擇不登入，所有看盤與試算功能都照常可用，只是無法跨裝置同步最愛、筆記與鬧鈴。

    **資料安全**：資料庫金鑰只放在伺服器端設定，不寫在程式碼中；每個帳號只能讀寫自己的資料。若發生資料外洩等事故，將在查明後以網站公告通知。

    未滿 18 歲使用者請在家長或監護人同意下使用。本政策如有修改，將於本頁更新公告。
    """)
        st.markdown("**服務條款與退款政策**")
        st.write(
            "本站為免費資訊工具，所有行情與分析僅供參考，不構成投資建議，"
            "不保證獲利，投資決策與損益由使用者自行承擔。"
            "資料可能延遲或有誤，請以證交所／櫃買中心公告為準；本站不對資料錯誤、延遲或中斷造成的損失負責。"
            "模擬交易與鬧鈴不會真的下單。"
            "本站目前完全免費、無付費方案、無隱藏費用，因此無退款事項；"
            "未來若推出付費功能，將事先公告價格與退款方式，經你同意才收費。"
            "本站沒有電子報或訂閱推播，因此無取消訂閱事項。"
            "請勿以自動程式大量存取本站。本站程式碼以 MIT 授權開源（見 GitHub 上的 LICENSE）；市場資料的權利屬各原提供者，不在 MIT 授權範圍內。"
        )
        st.markdown("**Cookie 政策**")
        st.write(
            "本站只使用維持網站運作的必要 Cookie（例如記住本次瀏覽狀態與登入狀態），"
            "不使用廣告追蹤 Cookie。第三方服務包含網站託管（Streamlit）、"
            "Google 登入、Supabase 資料庫，以及行情資料來源（證交所、櫃買中心、Yahoo Finance、OKX、Google News），"
            "已檢查其用途與本站功能直接相關。你可在瀏覽器設定中封鎖 Cookie，"
            "但部分功能（例如登入）可能無法正常運作。"
        )
        st.caption("營運者：J台股看盤 個人開發者（非商業、非證券業者）｜聯絡方式：GitHub Issues｜"
                   "字型使用系統字型，標誌為本站自有圖檔｜政策更新日期：2026-12-19")


def _cloud_sync():
    """雲端同步：最愛/筆記/鬧鈴有變更時才寫入（每一頁都會同步，不只個股概況）"""
    if (_user_email and st.session_state.get("cloud_loaded_for") == _user_email
            and st.session_state.get("cloud_deleted_for") != _user_email):
        _sync_state = json.dumps({
            "f": st.session_state.get("watchlist", []),
            "n": {k: v for k, v in st.session_state.items()
                  if k.startswith("note_") and v},
            "a": st.session_state.get("price_alarms", {}),
        }, sort_keys=True, ensure_ascii=False)
        if st.session_state.get("cloud_last_sync") != _sync_state:
            _db_save(_user_email)
            st.session_state["cloud_last_sync"] = _sync_state


# =========================
# 量化回測（QuantConnect 風格）：獨立頁面，不需要先抓個股報價，直接進入
# 引擎在 backtest_engine.py、畫面在 backtest_page.py
# =========================
if st.session_state.get("page_choice") == "量化回測":
    import backtest_page as _bt_page
    _bt_page.render(_user_email, st.session_state.get("stock_code", "2330"))
    _cloud_sync()
    _policy_footer()
    st.stop()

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

            df = _drop_nontrading(df)  # Yahoo 休市日會給成交量 0 的平棒，不畫假 K 棒
            if df is not None and not df.empty:
                # stock.info 是額外一次慢請求，且畫面顯示名稱不使用它，直接略過
                return symbol, symbol, df

        except Exception:
            continue

    return None, None, pd.DataFrame()
def _drop_nontrading(frame):
    """無成交日（休市、價格 '--'、成交量 0 的平棒）不畫進 K 線，也不留空檔。
    有成交的一字漲跌停（開高低收相同但成交量 > 0）要保留。
    指數與部分美股成交量全為 0，這種整段沒有成交量的資料不過濾。"""
    if frame is None or len(frame) == 0:
        return frame
    out = frame.copy()
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    need = [c for c in ("Open", "High", "Low", "Close") if c in out.columns]
    out = out.dropna(subset=need)
    if "Volume" in out.columns and (out["Volume"].fillna(0) > 0).any():
        out = out.loc[out["Volume"].fillna(0) > 0]
    if hasattr(out.index, "duplicated"):
        out = out.loc[~out.index.duplicated(keep="last")]
    return out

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
    # 台股日K優先證交所/櫃買中心官網逐月資料；官方抓不到才退回 Yahoo。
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
        for _suffix in (".TW", ".TWO"):
            try:
                _df = yf.Ticker(code + _suffix).history(
                    period="18mo", interval="1d", auto_adjust=False)
                _df = _drop_nontrading(_df.dropna(subset=["Close"]))
                if len(_df) >= 60:
                    return code + _suffix, _df
            except Exception:
                continue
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
    _hist=_rows_to_history(rows)
    if len(_hist)>=60: return code + suffix, _hist
    for _suffix in (".TW", ".TWO"):
        try:
            _df = yf.Ticker(code + _suffix).history(
                period="18mo", interval="1d", auto_adjust=False)
            _df = _drop_nontrading(_df.dropna(subset=["Close"]))
            if len(_df) >= 60:
                return code + _suffix, _df
        except Exception:
            continue
    return (code+suffix,_hist) if len(_hist) else (None,pd.DataFrame())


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
        _bad=("CMoney","爆料","同學會","論壇","PTT","Dcard","Mobile01")
        _good=("中央社","經濟日報","工商時報","聯合新聞網","自由財經","自由時報","中時新聞網","中國時報","鉅亨","MoneyDJ","財訊","今周刊","商業周刊","天下雜誌","Reuters","Bloomberg","公開資訊觀測站")
        if _title and _link and (code in _title or name in _title) and not any(b in _src or b in _title for b in _bad) and any(g in _src for g in _good):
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
    with st.expander("台股熱力圖（成交值前 60）（點選開合）", expanded=False):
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

if st.session_state.get("page_choice") == "個股概況":
    _heatmap()
if st.session_state.get("page_choice") == "技術分析":
    _ta_opts = {"大盤加權指數":"^TWII","櫃買指數":"^TWOII","道瓊指數":"^DJI","那斯達克":"^IXIC","標普500":"^GSPC","台積電 2330":"2330","元大台灣50 0050":"0050","蘋果 AAPL":"AAPL","輝達 NVDA":"NVDA","比特幣 BTC":"BTC","以太幣 ETH":"ETH"}
    _cur=[k for k,v in _ta_opts.items() if v==st.session_state.get("stock_code")]
    if _cur and st.session_state.get("ta_pick") not in _ta_opts: st.session_state["ta_pick"]=_cur[0]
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
        max_chars=12,
    )
    submitted = button_col.form_submit_button("查詢", width="stretch")

# 安全：代號只允許英數與 . - ^，長度 1~12；公司名稱只允許中英數字。
# 同一瀏覽每分鐘最多查 30 次，避免被拿來大量打官方 API。
_CODE_RE = re.compile(r"^[A-Z0-9.^-]{1,12}$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9]{1,12}$")
if submitted and typed.strip():
    _t = typed.strip()
    _now = time.time()
    _hits = [t for t in st.session_state.get("_search_hits", []) if _now - t < 60]
    if len(_hits) >= 30:
        st.warning("查詢太頻繁，請稍等一分鐘再試。")
        submitted = False
    elif not (_CODE_RE.match(_t.upper()) or _NAME_RE.match(_t)):
        st.warning("格式不正確：請輸入代號（英文字母、數字、. - ^）或公司名稱，最多 12 字。")
        submitted = False
    else:
        st.session_state["_search_hits"] = _hits + [_now]
if submitted and typed.strip():
    _t = typed.strip()
    _rk = _daily_ranking()
    _m = _rk[_rk["名稱"].str.contains(_t, na=False, regex=False)] if not _rk.empty and not _CODE_RE.match(_t.upper()) else _rk.iloc[0:0]
    if len(_m):
        st.session_state["stock_code"] = str(_m.iloc[0]["代號"])
    elif _CODE_RE.match(_t.upper()):
        st.session_state["stock_code"] = _t.upper()
    else:
        _m = None
        st.warning(f"找不到名稱含「{_t}」的股票，請改用代號查詢。目前仍顯示 {st.session_state['stock_code']}。")
    if _m is not None:
        st.session_state["fav_pills"] = (
            typed.strip().upper()
            if typed.strip().upper() in st.session_state.get("watchlist", [])
            else None)
        st.rerun()  # 讓搜尋框提示的「目前：代號」跟上剛查的股票

code = st.session_state["stock_code"]

timeframe = st.session_state.get("timeframe_pills") or "日K"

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
    _cloud_sync()
    _policy_footer()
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
            st.caption("最愛、投資筆記、鬧鈴會自動同步到你的帳號，換裝置登入即可使用。"
                       "本站只保存 email、最愛、筆記與鬧鈴，不保存密碼。")
            _lc1, _lc2 = st.columns(2)
            if _lc1.button("登出", width="stretch"):
                st.logout()
            _my_data = {"email": _user_email,
                        "favorites": st.session_state.get("watchlist", []),
                        "notes": {k[5:]: v for k, v in st.session_state.items()
                                  if k.startswith("note_") and v},
                        "alarms": st.session_state.get("price_alarms", {})}
            st.download_button("下載我的資料（JSON）",
                               data=json.dumps(_my_data, ensure_ascii=False, indent=2, default=str),
                               file_name="my_data.json", mime="application/json",
                               width="stretch")
            if _lc2.button("刪除我的全部資料", width="stretch"):
                from urllib.parse import quote as _q
                _del = _db_request("DELETE", f"user_data?email=eq.{_q(_user_email)}")
                if _del is None:
                    st.error("刪除失敗，請稍後再試。")
                else:
                    st.session_state["cloud_deleted_for"] = _user_email
                    st.session_state["watchlist"] = []
                    st.session_state["price_alarms"] = {}
                    for _k in [k for k in st.session_state if k.startswith("note_")]:
                        del st.session_state[_k]
                    st.session_state.pop("cloud_last_sync", None)
                    st.success("已刪除雲端保存的最愛、筆記與鬧鈴。")
        else:
            st.caption("用 Google 帳號登入後，最愛、筆記、鬧鈴跨裝置同步。"
                       "只保存 email、最愛、筆記與鬧鈴，不保存密碼、不賣資料。"
                       "未滿 18 歲請在家長或監護人同意下使用。")
            st.caption("蒐集者：J台股看盤（個人開發者）｜目的：跨裝置同步｜資料：Email、最愛、筆記、鬧鈴｜"
                       "存放：Supabase（可能位於境外）｜你可隨時下載或刪除｜不登入不影響看盤功能。"
                       "完整告知事項見頁尾「說明與政策」。")
            _consent = st.checkbox("我已閱讀個人資料蒐集告知事項與隱私權政策，並同意保存上述資料")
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
          <span class="stock-name">{_html.escape(str(display_name)) if display_name != shown_code else ""} {_html.escape(str(shown_code))}</span>
          <span class="big-price" style="color:{direction_color}">{_fp(latest_price)}</span>
          <span class="chg" style="color:{direction_color}">{_fp(change)}　{change_pct:+.2f}%</span>
        </div>
        <div class="field-grid">
          <div><div class="lab">開盤</div><div class="val">{_fp(open_price)}</div></div>
          <div><div class="lab">昨收</div><div class="val">{_fp(prev_price)}</div></div>
          <div><div class="lab">最高</div><div class="val">{_fp(high_price)}</div></div>
          <div><div class="lab">最低</div><div class="val">{_fp(low_price)}</div></div>
          <div><div class="lab">成交量（{"顆" if _is_crypto else "股" if _is_us else "張·官網"}）</div><div class="val">{volume if _is_crypto else volume / 1000:,.0f}</div></div>
          <div><div class="lab">振幅</div><div class="val">{_amplitude:.2f}%</div></div>
          <div><div class="lab">離季線</div><div class="val">{_vs_ma60_text}</div></div>
          <div><div class="lab">{_market_label}・資料日期</div>
            <div class="val">{_header_df.index[-1].strftime('%Y-%m-%d')}</div></div>
        </div>
        """
    )

    # 投資鬧鈴（中信亮點式到價提醒；僅開啟本頁時檢查，不推播）
    _alarms = st.session_state.setdefault("price_alarms", {})
    _alarm = _alarms.get(shown_code)
    if _alarm:
        _hit = ((latest_price >= _alarm["price"]) if _alarm["direction"] == "漲到"
                else (latest_price <= _alarm["price"]))
        if _hit:
            st.warning(
                f"🔔 投資鬧鈴：{display_name}（{shown_code}）最後資料價 {_fp(latest_price)}，"
                f"已{_alarm['direction']}你設定的 {_alarm['price']:,.2f}")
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
          <span class="stock-name">{_html.escape(str(_idx_name))}</span>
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
            name="K線",
            customdata=list(zip(
                chart_data["Open"], chart_data["High"], chart_data["Low"],
                chart_data["Close"],
                ((chart_data["Close"] / chart_data["Close"].shift(1) - 1) * 100).fillna(0),
                chart_data["Volume"])),
            hovertemplate=(
                "日期 %{x}<br>開盤 %{customdata[0]:,.2f}<br>最高 %{customdata[1]:,.2f}"
                "<br>最低 %{customdata[2]:,.2f}<br>收盤 %{customdata[3]:,.2f}"
                "<br>漲跌 %{customdata[4]:+.2f}%"
                "<br>成交量 %{customdata[5]:,.0f}<extra></extra>")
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
                line=dict(color=ma_colors[ma], width=1.1),
                hovertemplate=ma + " %{y:.2f}<extra></extra>"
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
            showlegend=False,
            hovertemplate="成交量 %{y:,.0f}<extra></extra>"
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
    _mv5_now = df["Volume"].rolling(5).mean()
    _mv20_now = df["Volume"].rolling(20).mean()
    _vol_now = float(chart_data["Volume"].iloc[-1])
    _mv5_txt = f"{float(_mv5_now.iloc[-1]):,.0f}" if pd.notna(_mv5_now.iloc[-1]) else "—"
    _mv20_txt = f"{float(_mv20_now.iloc[-1]):,.0f}" if pd.notna(_mv20_now.iloc[-1]) else "—"
    _vol_legend = f"成交量 {_vol_now:,.0f}　MV5 {_mv5_txt}　MV20 {_mv20_txt}"
    _panel_labels = [(2, _vol_legend)] + ([(3, "KD"), (4, "MACD")] if _is_tech else [])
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
    _hi_y = float(chart_data["High"].max())
    _lo_y = float(chart_data["Low"].min())
    fig.add_annotation(x=chart_data["High"].idxmax(), y=_hi_y,
                       text=f"高 {_hi_y:,.2f}", showarrow=False,
                       font=dict(size=11, color="#d32f2f"), yshift=10,
                       row=1, col=1)
    fig.add_annotation(x=chart_data["Low"].idxmin(), y=_lo_y,
                       text=f"低 {_lo_y:,.2f}", showarrow=False,
                       font=dict(size=11, color="#2e7d32"), yshift=-10,
                       row=1, col=1)
    _ma_bits = []
    for _ma in show_ma:
        if _ma not in chart_data.columns:
            continue
        _s = chart_data[_ma].dropna()
        if _s.empty:
            continue
        _last_ma = float(_s.iloc[-1])
        _prev_ma = float(_s.iloc[-2]) if len(_s) > 1 else _last_ma
        if _last_ma > _prev_ma:
            _arrow, _ac = "↑", "#d32f2f"
        elif _last_ma < _prev_ma:
            _arrow, _ac = "↓", "#2e7d32"
        else:
            _arrow, _ac = "→", "#616161"
        _ma_bits.append(
            f'<span style="color:{ma_colors[_ma]};font-weight:700">{_ma} {_last_ma:,.2f}'
            f'<span style="color:{_ac}">{_arrow}</span></span>')
    if _ma_bits:
        st.html(
            '<div style="display:flex;flex-wrap:wrap;gap:0.35rem 0.75rem;font-size:0.92rem">'
            + "".join(_ma_bits) + "</div>")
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
                    st.info("正規媒體新聞暫時無法取得；重大訊息請查公開資訊觀測站 https://mopsov.twse.com.tw/mops/web/index 。不以論壇貼文充數。")
                else:
                    for _n in _news:
                        _meta = "・".join(x for x in (_n["source"], _n["date"][:25]) if x)
                        st.markdown(f"- [{_n['title']}]({_n['link']})" + (f"  \n  {_meta}" if _meta else ""))
                    st.caption("新聞標題來自正規媒體（中央社/經濟日報/工商時報等），重大訊息以公開資訊觀測站為準，點標題看原文；本站不轉載內文，內容以原媒體為準。")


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
        for _d in reversed(df.index[-5:]):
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
        _etf_df=pd.DataFrame([{"代號":x["Code"],"名稱":x["Name"],"收盤":(_num(x.get("ClosingPrice")) if pd.notna(_num(x.get("ClosingPrice"))) else 0),"成交量":(0 if pd.isna(_num(x.get("TradeVolume"))) else int(_num(x.get("TradeVolume"))))} for x in _rows]); st.caption("點上面任一列代號，直接看成分股佔比。代號、名稱、收盤、成交量。"); _sel=st.dataframe(_etf_df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="etf_table")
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
# 模擬練習（遊戲區＋模擬交易＋資金管理整合）
# =========================
_practice_section = st.session_state.get("practice_section", "遊戲區")
if page == "模擬練習":
    st.header("模擬練習")
    st.caption("先練習再說：遊戲區 K線盲測、模擬交易、資金管理，虛擬練習不真下單。")
    _practice_section = st.radio("練習區塊", ["遊戲區", "模擬交易", "資金管理"], horizontal=True, key="practice_section")
if page == "模擬練習" and _practice_section == "資金管理":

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


if page == "AI操盤室":
    st.header("J 量化研究引擎")
    st.caption("邏輯性・規律性・數據化・可驗證性・紀律性。歷史回測僅供研究，非投資建議，不保證未來獲利。")
    _ai_section = st.radio("研究區塊", ["五條件回測", "波段回測", "量化儀表板", "AI解讀"], horizontal=True, key="ai_section")
    if _ai_section == "五條件回測":
        _qc = st.text_input("研究代號", value=st.session_state.get("stock_code","2330"), key="quant_code").strip().upper()
        _hold = st.selectbox("持有天數", [5,10,20], index=0, key="quant_hold")
        _volx = st.slider("爆量倍數",1.0,3.0,1.5,0.1,key="quant_vol")
        _sq = st.slider("布林收斂百分位",0.1,0.9,0.3,0.1,key="quant_sq")
        if st.button("執行回測", width="stretch") or True:
            _sym,_df = get_daily_history(_qc, months=14)
            if _df is None or len(_df)<80:
                st.warning("資料不足或暫時無法取得，不編造結果。")
            else:
                _d=_df.copy(); _c=_d["Close"]; _v=_d["Volume"]
                _ma20=_c.rolling(20).mean(); _sd=_c.rolling(20).std()
                _bw=(4*_sd/_ma20); _squeeze=_bw<_bw.rolling(60).quantile(_sq)
                _ema12=_c.ewm(span=12,adjust=False).mean(); _ema26=_c.ewm(span=26,adjust=False).mean()
                _macd=_ema12-_ema26; _sig=_macd.ewm(span=9,adjust=False).mean(); _hist=_macd-_sig
                _cond=_squeeze & (_v>_v.rolling(20).mean()*_volx) & (_hist>_hist.shift(1)) & (_hist.shift(1)>_hist.shift(2)) & (_c>_ma20) & (_c>_c.shift(1))
                _fwd=_c.shift(-_hold)/_c-1
                _trades=pd.DataFrame({"日期":_d.index,"收盤":_c,"未來報酬%":_fwd*100})[_cond & _fwd.notna()]
                st.caption(f"資料 {_d.index[0]:%Y-%m-%d} 至 {_d.index[-1]:%Y-%m-%d}，共 {len(_d)} 日；條件：布林收斂＋爆量1.5倍＋MACD柱連縮＋站上MA20＋收紅。")
                _miss=int(_d[["Open","High","Low","Close","Volume"]].isna().sum().sum())
                st.caption(f"資料品質檢查：缺值 {_miss}，重複日期 {int(_d.index.duplicated().sum())}，來源官網優先、Yahoo備援。證據不足時標未驗證。")
                if _trades.empty:
                    st.info("這段期間沒有同時符合五條件的訊號。沒有訊號也是結果，不放寬條件湊數。")
                else:
                    _r=_trades["未來報酬%"]/100; _win=(_r>0).mean()*100
                    _eq=(1+_r).cumprod(); _dd=(_eq/_eq.cummax()-1).min()*100
                    _half=len(_trades)//2; _oos=_trades.iloc[_half:]["未來報酬%"] if _half else _trades["未來報酬%"]
                    import numpy as _np; _rng=_np.random.default_rng(42)
                    _mc=[_np.prod(1+_rng.choice(_r.values,size=len(_r),replace=True))-1 for _ in range(500)]
                    _cols=st.columns(4)
                    _cols[0].metric("訊號次數",len(_trades)); _cols[1].metric("勝率",f"{_win:.1f}%")
                    _cols[2].metric("期望值/次",f"{_r.mean()*100:+.2f}%"); _cols[3].metric("最大回撤",f"{_dd:.1f}%")
                    st.write(f"樣本外（後半段）平均報酬 {_oos.mean():+.2f}%，次數 {len(_oos)}。蒙地卡羅500次：中位總報酬 {_np.median(_mc)*100:+.1f}%，最差5% {_np.percentile(_mc,5)*100:+.1f}%。")
                    _fig=go.Figure(); _fig.add_trace(go.Scatter(x=_trades["日期"],y=(_eq-1)*100,mode="lines+markers",name="累計報酬%")); _fig.update_layout(title="訊號累計報酬曲線（%）",height=300,margin=dict(l=10,r=10,t=40,b=10)); st.plotly_chart(_fig,width="stretch")
                    _fig2=go.Figure(go.Bar(x=_trades["日期"].astype(str),y=_trades["未來報酬%"],marker_color=["#d32f2f" if x>0 else "#2e7d32" for x in _trades["未來報酬%"]])); _fig2.update_layout(title="每次訊號未來報酬（%）紅賺綠賠",height=300,margin=dict(l=10,r=10,t=40,b=10)); st.plotly_chart(_fig2,width="stretch")
                    st.dataframe(_trades.tail(30),hide_index=True,width="stretch")
                    st.subheader("參數敏感度（爆量倍數）")
                    _sens=[]
                    for _vx in (1.0,1.5,2.0,2.5):
                        _cd=_squeeze & (_v>_v.rolling(20).mean()*_vx) & (_hist>_hist.shift(1)) & (_c>_ma20)
                        _rr=_fwd[_cd & _fwd.notna()]*100
                        _sens.append([_vx,len(_rr),f"{(_rr>0).mean()*100:.0f}%" if len(_rr) else "-",f"{_rr.mean():+.2f}%" if len(_rr) else "-"])
                    st.dataframe(pd.DataFrame(_sens,columns=["爆量倍數","訊號","勝率","期望值"]),hide_index=True,width="stretch")
                    st.subheader("專業數據報表")
                    st.dataframe(pd.DataFrame([["資料期間",f"{_d.index[0]:%Y-%m-%d} 至 {_d.index[-1]:%Y-%m-%d}"],["樣本日數",len(_d)],["訊號次數",len(_trades)],["勝率",f"{_win:.1f}%"],["期望值/次",f"{_r.mean()*100:+.2f}%"],["平均獲利",f"{_r[_r>0].mean()*100:+.2f}%" if (_r>0).any() else "無"],["平均虧損",f"{_r[_r<0].mean()*100:+.2f}%" if (_r<0).any() else "無"],["最大回撤",f"{_dd:.1f}%"],["樣本外平均",f"{_oos.mean():+.2f}%"],["蒙地卡羅中位",f"{_np.median(_mc)*100:+.1f}%"],["證據等級","不足（訊號<30）" if len(_trades)<30 else "可參考"]],columns=["項目","數值"]),hide_index=True,width="stretch")
                    st.caption("策略衰退監測：若樣本外期望值轉負或連續虧損擴大，應暫停使用並重新研究，不因情緒改規則。")

        if page=="AI操盤室" and st.button("大樣本掃描（20檔大型股）", width="stretch"):
            _pool=["2330","2317","2454","2308","2382","2881","2882","2891","2412","2303","3711","2357","2395","3034","2886","2892","5880","2002","1301","1303"]
            _all=[]
            for _code in _pool:
                _sym,_df2=get_daily_history(_code,months=14)
                if _df2 is None or len(_df2)<80: continue
                _c2=_df2["Close"]; _v2=_df2["Volume"]; _ma=_c2.rolling(20).mean(); _bw2=4*_c2.rolling(20).std()/_ma
                _macd2=_c2.ewm(span=12,adjust=False).mean()-_c2.ewm(span=26,adjust=False).mean(); _hist2=_macd2-_macd2.ewm(span=9,adjust=False).mean()
                _cond2=(_bw2<_bw2.rolling(60).quantile(_sq)) & (_v2>_v2.rolling(20).mean()*_volx) & (_hist2>_hist2.shift(1)) & (_hist2.shift(1)>_hist2.shift(2)) & (_c2>_ma) & (_c2>_c2.shift(1))
                _fwd2=_c2.shift(-_hold)/_c2-1
                for _dt,_rr in _fwd2[_cond2 & _fwd2.notna()].items(): _all.append([_code,str(_dt)[:10],round(_rr*100,2)])
            if _all:
                _adf=pd.DataFrame(_all,columns=["代號","日期","未來報酬%"]); _r2=_adf["未來報酬%"]/100
                _net=_r2-0.00585; _h=len(_net)//2
                st.write(f"大樣本結果（嚴格五條件）：{len(_pool)}檔、訊號{len(_adf)}次、勝率{(_r2>0).mean()*100:.1f}%、期望值{_r2.mean()*100:+.2f}%/次。扣成本0.585%後勝率{(_net>0).mean()*100:.1f}%、期望值{_net.mean()*100:+.2f}%/次；前半段{_net.iloc[:_h].mean()*100:+.2f}%、後半段{_net.iloc[_h:].mean()*100:+.2f}%。")
                st.dataframe(_adf.tail(50),hide_index=True,width="stretch")
            else: st.info("大樣本無訊號，不放寬條件。")

    if _ai_section == "波段回測":
        st.divider()
        st.subheader("波段回測")
        st.error("⚠️ 全市場回測結果：負期望、未證明有效。僅供研究參考，非投資建議，不可當成有效策略使用。")
        st.write("規則：跌深打底 A → 第一波 B → 回測頸線 C 不破進場 → 跌破 C 停損、到 2N 止盈。以下為固定定義 v1 的全市場歷史回測，數據不好看也照實顯示。")
        _nc=st.columns(2)
        _nc[0].metric("交易筆數","6,057"); _nc[1].metric("勝率（扣成本）","18.7%")
        _nc=st.columns(2)
        _nc[0].metric("淨期望值/筆","-1.08%"); _nc[1].metric("中位數","-5.64%")
        _nfig=go.Figure(go.Bar(x=["停損出場","2N止盈","滿60日出場"],y=[79,6,15],
            marker_color=["#2e7d32","#d32f2f","#757575"],text=["79%（4,789筆）","6%（362筆）","15%（906筆）"],textposition="outside"))
        _nfig.update_layout(title="出場原因比例（%）：大多數被停損",height=300,margin=dict(l=10,r=10,t=40,b=10),yaxis=dict(range=[0,90]))
        st.plotly_chart(_nfig,width="stretch")
        st.subheader("專業數據報表（波段回測 v1）")
        st.dataframe(pd.DataFrame([
            ["訊號期間","2024-08-05 至 2026-12-10"],
            ["範圍","上市+上櫃 4碼普通股 1,960 檔，抓到 1,952 檔（99.6%）"],
            ["交易筆數（同股不重疊）","6,057"],
            ["勝率（扣成本）","18.7%"],
            ["期望值 毛 / 淨","-0.49% / -1.08% 每筆"],
            ["中位數（淨）","-5.64%"],
            ["平均賺 / 平均賠（淨）","+23.98% / -6.83%"],
            ["平均持有 / 1N觸及率","23.1 交易日 / 16.6%"],
            ["出場","停損 79%（4,789）/ 2N止盈 6%（362）/ 滿60日 15%（906）"],
            ["前半段 3,028筆","勝率 17.1%、淨期望值 -2.31%"],
            ["後半段 3,029筆（樣本外概念）","勝率 20.2%、淨期望值 +0.15%"],
            ["上市 4,146筆 / 上櫃 1,911筆","淨期望值 -0.87% / -1.54%"],
            ["成本","來回 0.585%（手續費各0.1425%+證交稅0.3%，未含滑價）"],
            ["敏感度","回檔放寬 -1.04% / EMA價差放寬 -1.09% / 回檔收緊 -0.78%，三組全為負"],
            ["結論","負期望、未證明有效，靠少數大賺撐平均"],
            ["資料來源","Yahoo Finance 公開日K（非官方，可能延遲或有誤）；清單為 TWSE/TPEx 官方"],
        ],columns=["項目","數值"]),hide_index=True,width="stretch")
        st.caption("定義 v1（事前固定）：第一波漲15%到80%、回檔38%到78%不破A、現價在C上方0%到8%、站上EMA5、EMA(5,10,30,60)價差<10%、MACD OSC>0或連2日改善、20日均量≥300張；次日開盤進場，收盤破C停損，2N=C+2(B-A)止盈，最長60日。1N高度定義有歧義，本次用 B-A 版。")
        st.subheader("v2 研究結論（2026-12-18，研究中、未證明有效）")
        st.write("診斷：v1 負期望主因是 C 點猜底勝率太低——勝率 18.7%，賺賠比約 3.5 倍仍需 22.1% 才損益兩平；停損 79% 代表回檔還沒結束就進場，貼著 C 買勝率僅 12.6%，等離 C 5~8% 反而 22.2%。21 個單因子改法（放寬停損、降目標、量比過濾等）沒有一個翻正。")
        st.dataframe(pd.DataFrame([
            ["v2 過濾","第一段漲幅 25~60%＋回檔 45~65%＋均量≥1,000張"],
            ["確認2日+過濾","824 筆、勝率 25.2%、期望值 +0.24%/筆（歷史回測）"],
            ["突破B+過濾","351 筆、勝率 44.2%、期望值 +1.17%/筆（歷史回測）"],
            ["證據等級","未證明有效：參數經全樣本挑選、歷史樣本外已污染，敏感度小改就翻正負"],
            ["下一步","V2 模擬盤自 2026-12-18 累積真樣本外（目標100筆或3個月），見「量化儀表板」子分頁 V2 模擬盤面板"],
        ],columns=["項目","數值"]),hide_index=True,width="stretch")
        st.caption("模擬盤為研究用途，非實盤、不連券商、不下單；僅供參考，非投資建議。")
        st.subheader("2026-12-18 C點掃描（盤中 provisional，僅觀察）")
        st.dataframe(pd.DataFrame([
            ["5522","遠雄",63.3,59.6,68.9,78.2],["2069","運錩",23.5,22.2,32.55,42.9],
            ["2618","長榮航",45.2,42.15,52.9,63.65],["3227","原相",189.5,175.5,213.5,251.5],
            ["3023","信邦",284.5,268.5,337.0,405.5],["6186","新潤",29.55,28.15,32.5,36.85],
            ["3703","欣陸",21.9,20.7,25.95,31.2],["2006","東和鋼鐵",88.2,84.0,101.5,119.0],
            ["2851","中再保",43.25,41.3,59.55,77.8],["2385","群光",95.2,91.7,106.9,122.1],
        ],columns=["代號","名稱","現價","C(停損參考)","1N","2N"]),hide_index=True,width="stretch")
        st.caption("掃描為 2026-12-18 盤中值，收盤後會變，須以官方收盤再確認。符合共11檔，列前10。僅觀察名單，非買賣建議；且本頁回測顯示此定義整體負期望。")

    if _ai_section == "量化儀表板":
        import random as _rnd
        import statistics as _stat
        _rows = [
            ("2607","榮運",55.4,52.0,63.95),("2069","運錩",23.4,22.2,32.55),
            ("2618","長榮航",45.05,42.15,52.9),("2603","長榮",251.5,233.0,299.5),
            ("2461","光群雷",16.65,16.0,18.45),("3023","信邦",284.0,268.5,337.0),
            ("3045","台灣大",128.5,122.0,151.0),("2006","東和鋼鐵",87.1,84.0,101.5),
            ("3703","欣陸",21.75,20.7,25.95),("6186","新潤",29.7,28.15,32.5),
        ]
        _ladder = ""
        for _code,_name,_close,_c,_n1 in _rows:
            _dist = (_close/_c-1)*100
            _space = (_n1/_close-1)*100
            _score = max(40, round(99-_dist*7))
            _bg = "#1b7a43" if _score>=70 else ("#c98a00" if _score>=55 else "#b3261e")
            _ladder += (f"<tr><td><span class='qd-score' style='background:{_bg}'>{_score}</span></td>"
                        f"<td class='qd-l'><b>{_code}</b> {_name}</td><td>{_close:g}</td><td>{_c:g}</td>"
                        f"<td>{_n1:g}</td><td>+{_dist:.1f}%</td><td>+{_space:.1f}%</td><td>觀察</td></tr>")
        # 蜂群圓環（SVG 示意，節點代表掃描股票）
        _rng = _rnd.Random(42); _pts = []
        for _i in range(700):
            _a = _rng.uniform(0, 6.2832); _r = 78 + _rng.gauss(0, 16)
            _pts.append((160+_r*math.cos(_a), 160+_r*math.sin(_a)))
        _swarm = "".join(f"<circle cx='{x:.0f}' cy='{y:.0f}' r='1' fill='#222'/>" for x,y in _pts)
        _chords = ""
        for _i in range(0, 700, 7):
            _x1,_y1 = _pts[_i]; _x2,_y2 = _pts[(_i+37) % 700]
            _chords += f"<line x1='{_x1:.0f}' y1='{_y1:.0f}' x2='{_x2:.0f}' y2='{_y2:.0f}' stroke='#999' stroke-width='.4'/>"
        _ticks = ""
        for _i in range(72):
            _a = _i*6.2832/72
            _ticks += (f"<line x1='{160+138*math.cos(_a):.0f}' y1='{160+138*math.sin(_a):.0f}' "
                       f"x2='{160+148*math.cos(_a):.0f}' y2='{160+148*math.sin(_a):.0f}' stroke='#333' stroke-width='.7'/>")
        _swarm_svg = (f"<svg viewBox='0 0 320 320' style='width:100%;max-width:340px;display:block;margin:auto'>"
                      f"{_chords}{_swarm}{_ticks}<circle cx='160' cy='160' r='34' fill='#fff'/></svg>")
        # 蒙地卡羅：勝率18.7%、平均賺+23.98%、平均賠-6.83%（期望值約-1.08%/筆），200路徑×100筆複利
        _mrng = _rnd.Random(7); _paths = []
        for _p in range(200):
            _eq = 1.0; _path = [1.0]
            for _t in range(100):
                _eq *= 1 + (0.2398 if _mrng.random() < 0.187 else -0.0683)
                _path.append(max(_eq, 0.001))
            _paths.append(_path)
        _med = [_stat.median(_paths[p][t] for p in range(200)) for t in range(101)]
        _pos = sum(1 for _path in _paths if _path[-1] > 1)
        def _xy(_path):
            return " ".join(f"{8+i*6.24:.0f},{205-min(v,2.2)/2.2*190:.0f}" for i,v in enumerate(_path))
        _mc_lines = "".join(f"<polyline points='{_xy(_paths[p])}' fill='none' stroke='#bbb' stroke-width='.6'/>"
                            for p in range(0, 200, 3))
        _mc_svg = (f"<svg viewBox='0 0 640 220' style='width:100%;display:block'>"
                   f"<line x1='8' y1='{205-1/2.2*190:.0f}' x2='632' y2='{205-1/2.2*190:.0f}' stroke='#333' stroke-dasharray='4 3'/>"
                   f"{_mc_lines}<polyline points='{_xy(_med)}' fill='none' stroke='#b3261e' stroke-width='2'/></svg>")
        # V2 模擬盤帳本（repo 根目錄 paper_trades.json，初始空帳本，不造假交易）
        _paper = {"start_date": "2026-12-18", "open_positions": [], "closed_trades": [], "equity_curve": []}
        try:
            _paper = json.loads((Path(__file__).resolve().parent / "paper_trades.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        _p_open = _paper.get("open_positions", []); _p_closed = _paper.get("closed_trades", [])
        _p_rets = [float(t.get("net_return_pct", 0)) for t in _p_closed]
        if len(_p_closed) >= 30:
            _p_stats = (f"勝率<b>{sum(1 for r in _p_rets if r > 0)/len(_p_rets)*100:.1f}%</b>　"
                        f"期望值<b>{sum(_p_rets)/len(_p_rets):+.2f}%/筆</b>")
        else:
            _p_stats = "勝率/期望值<b>累積中（樣本&lt;30不下結論）</b>"
        _eq_pts = [(e.get("date", ""), float(e.get("equity", 1.0))) for e in _paper.get("equity_curve", [])]
        if len(_eq_pts) >= 2:
            _lo = min(v for _, v in _eq_pts + [("", 1.0)]); _hi = max(v for _, v in _eq_pts + [("", 1.0)])
            _span = max(_hi - _lo, 0.02)
            _line = " ".join(f"{8+i*(624/max(len(_eq_pts)-1,1)):.0f},{105-(v-_lo)/_span*90:.0f}"
                             for i, (_, v) in enumerate(_eq_pts))
            _eq_svg = (f"<svg viewBox='0 0 640 120' style='width:100%;display:block'>"
                       f"<line x1='8' y1='{105-(1.0-_lo)/_span*90:.0f}' x2='632' y2='{105-(1.0-_lo)/_span*90:.0f}' stroke='#333' stroke-dasharray='4 3'/>"
                       f"<polyline points='{_line}' fill='none' stroke='#111' stroke-width='2'/></svg>"
                       f"<div class='qd-note'>權益曲線（起始 1.0，虛線為基準；最新 {_eq_pts[-1][0]} = {_eq_pts[-1][1]:.4f}）</div>")
        else:
            _eq_svg = ("<svg viewBox='0 0 640 120' style='width:100%;display:block'>"
                       "<line x1='8' y1='60' x2='632' y2='60' stroke='#333' stroke-dasharray='4 3'/></svg>"
                       "<div class='qd-note'>權益曲線：尚無已平倉，僅起始基準線 1.0，不造假曲線。</div>")
        _p_hold = "".join(
            f"<tr><td class='qd-l'><b>{t.get('code','')}</b> {t.get('name','')}</td>"
            f"<td>{t.get('entry_type','')}</td><td>{t.get('entry_date','')}</td>"
            f"<td>{t.get('entry_price','')}</td><td>{t.get('stop_c','')}</td><td>{t.get('target_2n','')}</td></tr>"
            for t in _p_open)
        _p_hold_html = (f"<div style='overflow-x:auto'><table><tr><th class='qd-l'>持倉</th><th>進場類型</th>"
                        f"<th>進場日</th><th>進場價</th><th>停損C</th><th>2N</th></tr>{_p_hold}</table></div>"
                        if _p_open else "<div class='qd-note'>目前無持倉。</div>")
        _paper_panel = f"""
<div class="qd-panel" style="border-right:none"><div class="qd-title">V2 模擬盤 • PAPER • 研究中・未證明有效・非實盤</div>
<div class="qd-nums"><span>起始日<b>{_paper.get('start_date','2026-12-18')}</b></span><span>已平倉<b>{len(_p_closed)} 筆</b></span><span>持倉<b>{len(_p_open)}</b></span><span>{_p_stats}</span></div>
{_eq_svg}{_p_hold_html}
<div class="qd-note">規則（固定，不改參數）：第一段漲幅 25~60%＋回檔 45~65%＋均量≥1,000張過濾；確認2日進場（歷史回測 824 筆、勝率 25.2%、期望值 +0.24%/筆）與突破B進場（351 筆、44.2%、+1.17%/筆）分開記帳；跌破C停損、2N止盈、滿60日出場、成本 0.585%。<b>未證明有效</b>：v2 參數經全樣本挑選，歷史樣本外已被污染；本模擬盤自 2026-12-18 起累積真樣本外，目標 100 筆已平倉或 3 個月。模擬非實盤、不連券商、不下單、非投資建議。帳本 paper_trades.json，每日收盤後依規則更新。</div></div>
"""
        _html = f"""
<style>
.qd{{background:#fff;color:#111;font-family:ui-monospace,Menlo,Consolas,monospace;border:1px solid #111}}
.qd *{{box-sizing:border-box}}
.qd-head{{display:flex;flex-wrap:wrap;gap:0;border-bottom:1px solid #111;font-size:11px;letter-spacing:.08em}}
.qd-head span{{padding:6px 10px;border-right:1px solid #ccc}}
.qd-grid{{display:grid;grid-template-columns:1fr 1fr}}
.qd-panel{{border-right:1px solid #ccc;border-bottom:1px solid #ccc;padding:10px;min-width:0}}
.qd-title{{font-size:11px;letter-spacing:.14em;color:#444;border-bottom:1px solid #ddd;padding-bottom:5px;margin-bottom:8px}}
.qd-big{{font-size:42px;font-weight:700;line-height:1.1}}
.qd-red{{color:#b3261e}} .qd-green{{color:#1b7a43}}
.qd-nums{{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;margin-top:6px}}
.qd-nums b{{font-size:20px;display:block}}
.qd table{{width:100%;border-collapse:collapse;font-size:12px}}
.qd td,.qd th{{padding:5px 3px;border-bottom:1px solid #e3e3e3;text-align:right;white-space:nowrap}}
.qd th{{font-size:10px;letter-spacing:.1em;color:#555}}
.qd .qd-l{{text-align:left}}
.qd-score{{color:#fff;font-weight:700;padding:2px 6px;border-radius:2px}}
.qd-bar{{height:14px;background:#eee;position:relative;margin:4px 0 10px}}
.qd-bar i{{position:absolute;left:0;top:0;bottom:0}}
.qd-note{{font-size:11px;color:#555;line-height:1.6}}
.qd-foot{{border-top:1px solid #111;padding:7px 10px;font-size:11px;letter-spacing:.06em;overflow-x:auto;white-space:nowrap}}
@media(max-width:640px){{.qd-grid{{grid-template-columns:1fr}}.qd-big{{font-size:36px}}.qd table{{font-size:11px}}}}
</style>
<div class="qd">
<div class="qd-head"><span><b>AI操盤室 • 量化儀表板</b></span><span>原型</span><span>非投資建議</span><span>不上實盤</span><span>資料 2026-12-18 收盤</span></div>
<div class="qd-grid">
<div class="qd-panel"><div class="qd-title">波段回測 v1 • 全市場</div>
<div class="qd-big qd-red">-1.08%</div><div class="qd-note">淨期望值/筆 • <b class="qd-red">負期望・未證明有效</b></div>
<div class="qd-nums"><span>交易筆數<b>6,057</b></span><span>勝率（扣成本）<b>18.7%</b></span><span>中位數<b>-5.64%</b></span></div>
<div class="qd-note">訊號期間 2024-08-05 至 2026-12-10，上市+上櫃 1,960 檔。來源 Yahoo Finance 公開日K（非官方）。</div></div>
<div class="qd-panel"><div class="qd-title">五條件回測 • 嚴格版</div>
<div class="qd-big">+1.53%</div><div class="qd-note">扣成本期望值/次 • <b>未證明有效</b>（前後半段不穩）</div>
<div class="qd-nums"><span>訊號<b>41</b></span><span>樣本<b>20 檔大型股</b></span><span>2330 單檔<b>僅 2 次</b></span></div>
<div class="qd-note">樣本小、穩定性不足。下一步是擴大樣本與樣本外驗證，不是拿真錢試。</div></div>
<div class="qd-panel"><div class="qd-title">掃描蜂群 • 示意圖</div>{_swarm_svg}
<div class="qd-note">視覺化示意：節點代表全市場掃描股票，不是即時運算中的 AI 代理。</div></div>
<div class="qd-panel"><div class="qd-title">出場原因 • 波段回測 v1</div>
<div>停損出場 79%（4,789 筆）</div><div class="qd-bar"><i style="width:79%;background:#2e7d32"></i></div>
<div>滿 60 日出場 15%（906 筆）</div><div class="qd-bar"><i style="width:15%;background:#757575"></i></div>
<div>2N 止盈 6%（362 筆）</div><div class="qd-bar"><i style="width:6%;background:#d32f2f"></i></div>
<div class="qd-note">大多數交易被停損，靠少數大賺（平均 +23.98%）撐平均。</div></div>
</div>
<div class="qd-panel" style="border-right:none"><div class="qd-title">決策評分表 • 2026-12-18 收盤 C 點符合 13 檔列前 10 • 僅觀察</div>
<div style="overflow-x:auto"><table><tr><th>評分</th><th class="qd-l">代號 名稱</th><th>收盤</th><th>C</th><th>1N</th><th>離C</th><th>距1N</th><th>狀態</th></tr>{_ladder}</table></div>
<div class="qd-note">評分為原型示意算法（離 C 越近分數越高），未經回測驗證，不可當買進依據。資料日期 2026-12-18 收盤，來源 Yahoo Finance 公開日K（非官方）；之後由每日掃描更新，本頁不假裝即時。僅觀察名單，非買賣建議。</div></div>
<div class="qd-panel" style="border-right:none"><div class="qd-title">蒙地卡羅模擬 • 勝率 18.7% / 平均賺 +23.98% / 平均賠 -6.83%</div>
{_mc_svg}
<div class="qd-note">模擬 200 條路徑 × 100 筆複利（紅線為中位數路徑，中位終值 {(_med[-1]-1)*100:+.1f}%，正報酬路徑 {_pos}/200）。參數來自波段回測 v1，期望值約 -1.08%/筆；模擬結果多數向下，符合負期望。虛線為本金。</div></div>
{_paper_panel}
<div class="qd-panel" style="border-right:none"><div class="qd-title">研究紀錄 • LOG</div>
<div class="qd-note">
2026-12-18 全市場波段回測 v1 完成：6,057 筆、勝率 18.7%、淨期望值 -1.08%，判定負期望未證明有效。<br>
2026-12-18 五條件嚴格版複核：41 訊號、扣成本 +1.53%/次，前後半段不穩，未證明有效。<br>
2026-12-18 收盤 C 點掃描：符合 13 檔，列前 10 觀察（上表）。<br>
2026-12-18 波段回測 v2 研究完成：診斷 v1 負期望主因是 C 點猜底勝率太低（18.7%，需 22.1% 才損益兩平）；v2 組合（過濾＋確認2日/突破B）歷史期望值 +0.24%/+1.17%，但參數經全樣本挑選、樣本外已污染，未證明有效。V2 模擬盤同日啟動累積真樣本外（上方面板）。<br>
下一步：模擬盤累積 100 筆或 3 個月再評估；負期望策略不上實盤。</div></div>
<div class="qd-foot">風控：單筆風險上限寫死 • 跌破 C 停損 • 樣本 &lt;30 不下結論 • 負期望不上實盤 • 不連券商不下單 • 僅供參考非投資建議</div>
</div>
"""
        st.markdown(_html, unsafe_allow_html=True)
        st.caption("資料來源與限制：回測與 C 點名單為 Yahoo Finance 公開日K（非官方，可能延遲或有誤），上市清單日期 2026-12-18、上櫃清單日期 2026-12-17。本頁為研究原型，不連接券商、不下單、不收個資；僅供參考，非投資建議。")

    if _ai_section == "AI解讀":
        st.subheader("AI解讀（規則式，免費）")
        st.caption("規則式AI解讀、僅供參考非投資建議、不是買賣訊號。無API、無成本，數字只用本頁既有回測數據自動整理，不編造。")
        _ai_code = str(st.session_state.get("quant_code") or st.session_state.get("stock_code") or "2330").strip().upper()
        _ai_hold = st.session_state.get("quant_hold", 5)
        _ai_volx = st.session_state.get("quant_vol", 1.5)
        _ai_sq = st.session_state.get("quant_sq", 0.3)
        _ai_n = None; _ai_win = None; _ai_exp = None
        try:
            _ai_sym, _ai_df = get_daily_history(_ai_code, months=14)
            if _ai_df is not None and len(_ai_df) >= 80:
                _ac = _ai_df["Close"]; _av = _ai_df["Volume"]
                _ama20 = _ac.rolling(20).mean(); _abw = 4 * _ac.rolling(20).std() / _ama20
                _ahist = (_ac.ewm(span=12, adjust=False).mean() - _ac.ewm(span=26, adjust=False).mean())
                _ahist = _ahist - _ahist.ewm(span=9, adjust=False).mean()
                _acond = (_abw < _abw.rolling(60).quantile(_ai_sq)) & (_av > _av.rolling(20).mean() * _ai_volx) & (_ahist > _ahist.shift(1)) & (_ahist.shift(1) > _ahist.shift(2)) & (_ac > _ama20) & (_ac > _ac.shift(1))
                _afwd = (_ac.shift(-_ai_hold) / _ac - 1)[_acond & (_ac.shift(-_ai_hold) / _ac - 1).notna()]
                _ai_n = len(_afwd)
                if _ai_n:
                    _ai_win = (_afwd > 0).mean() * 100; _ai_exp = _afwd.mean() * 100
        except Exception:
            _ai_n = None
        st.markdown("**1. 五條件回測怎麼看**")
        if _ai_n is None:
            st.write(f"目前研究代號 {_ai_code} 資料不足或暫時無法取得，不編造結論。單檔訊號通常只有 1-2 次，樣本太小、未證明有效。")
        elif _ai_n == 0:
            st.write(f"{_ai_code} 這段期間五條件訊號 0 次。沒有訊號也是結果，不放寬條件湊數；樣本太小、未證明有效。")
        else:
            st.write(f"{_ai_code} 五條件訊號 {_ai_n} 次、勝率 {_ai_win:.1f}%、期望值 {_ai_exp:+.2f}%/次（持有 {_ai_hold} 天，未扣成本）。" + ("訊號少於 30 次，樣本太小、未證明有效，勝率再高也不能當證據。" if _ai_n < 30 else "訊號達 30 次以上，可參考但仍要看樣本外與扣成本後結果。"))
        st.markdown("**2. 波段回測結論**")
        st.write("全市場 6,057 筆、勝率 18.7%、扣成本淨期望值 -1.08%/筆、中位數 -5.64%，停損出場 79%。白話：照這套固定規則機械式操作，長期是負期望、未證明有效，靠少數大賺（平均賺 +23.98%）撐平均，大多數交易被停損（平均賠 -6.83%）。前半段 -2.31%、後半段 +0.15%，前後不一致，更不能說有效。")
        st.markdown("**3. 怎麼讀勝率／期望值／樣本數**")
        st.write("勝率只說贏的比例，不說贏多少；期望值才是每筆平均賺賠，負的長期就賠。樣本數決定可不可信：幾次訊號的 100% 勝率沒有統計意義，幾千筆的負期望才是真證據。還要扣成本（來回約 0.585%）、看中位數和樣本外，數字才完整。")
        st.markdown("**4. 結論**")
        st.write("目前兩套規則都未證明有效。下一步是改定義、擴大樣本、做樣本外驗證，不是拿真錢試。規則式AI解讀、僅供參考非投資建議、不是買賣訊號。")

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
        st.session_state["stock_code"] = _sel; st.session_state["page_choice"] = "模擬練習"; st.session_state["practice_section"] = "模擬交易"; st.rerun()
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
    _funcs = [("現貨行情","加密貨幣",None),("模擬交易","模擬練習","模擬交易"),("選股器","選股器",None),("ETF專區","ETF專區",None),("大盤總覽","大盤總覽",None),("資金管理","模擬練習","資金管理")]
    _fc = st.columns(3)
    for _i, (_label, _target, _section) in enumerate(_funcs):
        if _fc[_i % 3].button(_label, key=f"crypto_func_{_label}", width="stretch"):
            st.session_state["page_choice"] = _target
            if _section: st.session_state["practice_section"] = _section
            st.rerun()
    with st.expander("合約／跟單（概念）"):
        st.write("合約：永續合約可做多/做空與槓桿，風險高。跟單：複製專家下單，專家分潤、跟單者承擔虧損。兩者本站先不開放真交易，需用戶自己的交易所帳戶授權。")
    st.caption("行情來源：OKX 公開 API，K線為 Yahoo Finance 公開資料，僅供參考。")

if page == "模擬練習" and _practice_section == "模擬交易":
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

if page == "模擬練習" and _practice_section == "資金管理":
    # _alarm 原本只在個股概況分支定義，直接進此區塊會 NameError，先在此補定義
    _alarms = st.session_state.setdefault("price_alarms", {})
    _alarm = _alarms.get(shown_code)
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


if page == "模擬練習" and _practice_section == "遊戲區":
    st.subheader("遊戲區：K線盲測")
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
            _chg=(float(_d["Close"].iloc[64])/100-1)*100; _up=_chg>0; _m=st.session_state.get("blind_mode","弱"); _hit=_chg>0 if _m.startswith("弱") else _chg>10 if _m.startswith("中") else any(float(_d["Close"].iloc[i])/float(_d["Close"].iloc[i-1])-1>=0.095 for i in range(60,65)); _ok=(st.session_state["blind_ans"]=="up")==_hit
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


# 每一頁最後：雲端同步＋說明與政策
_cloud_sync()
_policy_footer()
