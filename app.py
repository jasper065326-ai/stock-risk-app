import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import math
from plotly.subplots import make_subplots
import json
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
    layout="centered"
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
    </style>
    """
)
st.title("J台股看盤")
st.caption("股票行情｜技術分析｜資金管理｜交易風險")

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
                name = symbol

                try:
                    info = stock.info
                    name = info.get("longName") or symbol
                except Exception:
                    pass

                return symbol, name, df

        except Exception:
            continue

    return None, None, pd.DataFrame()
@st.cache_data(ttl=300)
def get_twse_month(code):
    today = pd.Timestamp.today()
    date = f"{today.year}{today.month:02d}01"
    url = (
        "https://www.twse.com.tw/exchangeReport/STOCK_DAY"
        f"?response=json&date={date}&stockNo={code}"
    )
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=20) as r:
        obj = json.loads(r.read().decode("utf-8"))

    if obj.get("stat") != "OK":
        return pd.DataFrame()

    rows = []
    for item in obj.get("data") or []:
        y, m, d = item[0].split("/")
        rows.append({
            "日期": pd.Timestamp(int(y) + 1911, int(m), int(d)),
            "開盤價": float(item[3].replace(",", "")),
            "最高價": float(item[4].replace(",", "")),
            "最低價": float(item[5].replace(",", "")),
            "收盤價": float(item[6].replace(",", "")),
            "成交股數": float(item[1].replace(",", "")),
        })
    return pd.DataFrame(rows)
@st.cache_data(ttl=300)
def get_twse_history(code, months=24):
    today = pd.Timestamp.today().normalize()
    year, month = today.year, today.month
    month_list = []
    for _ in range(months):
        month_list.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1

    def fetch_month(item):
        year, month = item
        date = f"{year}{month:02d}01"
        url = (
            "https://www.twse.com.tw/exchangeReport/STOCK_DAY"
            f"?response=json&date={date}&stockNo={code}"
        )
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return {}

    rows = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(fetch_month, month_list))

    for obj in results:
        if obj.get("stat") == "OK":
            for item in obj.get("data") or []:
                y, m, d = item[0].split("/")
                rows.append({
                    "日期": pd.Timestamp(int(y) + 1911, int(m), int(d)),
                    "Open": float(str(item[3]).replace(",", "")),
                    "High": float(str(item[4]).replace(",", "")),
                    "Low": float(str(item[5]).replace(",", "")),
                    "Close": float(str(item[6]).replace(",", "")),
                    "Volume": float(str(item[1]).replace(",", "")),
                })

    if not rows:
        return pd.DataFrame()

    history = pd.DataFrame(rows).drop_duplicates("日期").sort_values("日期")
    history = history.set_index("日期")
    history.index = history.index.tz_localize("Asia/Taipei")
    return history

@st.cache_data(ttl=300)
def get_tpex_history(code, months=24):
    today = pd.Timestamp.today().normalize()
    year, month = today.year, today.month
    rows = []

    for _ in range(months):
        date = f"{year}/{month:02d}/01"
        url = (
            "https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock"
            f"?code={code}&date={date}&response=json"
        )
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=20) as r:
                obj = json.loads(r.read().decode("utf-8"))
        except Exception:
            obj = {}

        tables = obj.get("tables") or []
        data = []
        if tables:
            data = tables[0].get("data") or []

        for item in data:
            y, m, d = item[0].split("/")
            rows.append({
                "日期": pd.Timestamp(int(y) + 1911, int(m), int(d)),
                "Open": float(str(item[3]).replace(",", "")),
                "High": float(str(item[4]).replace(",", "")),
                "Low": float(str(item[5]).replace(",", "")),
                "Close": float(str(item[6]).replace(",", "")),
                "Volume": float(str(item[1]).replace(",", "")) * 1000,
            })

        month -= 1
        if month == 0:
            month = 12
            year -= 1

    if not rows:
        return pd.DataFrame()

    history = pd.DataFrame(rows).drop_duplicates("日期").sort_values("日期")
    history = history.set_index("日期")
    history.index = history.index.tz_localize("Asia/Taipei")
    return history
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
}

st.header("一、股票行情查詢")

code = st.text_input(
    "輸入股票代號",
    value="2330",
    placeholder="搜尋個股或題材",
    label_visibility="collapsed",
    icon=":material/search:"
)

timeframe = st.radio(
    "選擇K線週期",
    ["5分", "15分", "30分", "60分", "日K", "週K", "月K"],
    horizontal=True,
    index=4
)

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
    df = get_twse_history(stock_code)
    if not df.empty:
        symbol = stock_code + ".TW"
    else:
        df = get_tpex_history(stock_code)
        if not df.empty:
            symbol = stock_code + ".TWO"
        else:
            symbol, name, df = get_stock(
                code, period, interval
            )
else:
    symbol, name, df = get_stock(
        code, period, interval
    )       
if df.empty:
    st.error("無法取得股票資料，請確認代號或稍後再試。")
    st.stop()

shown_code = code.strip().upper().split(".")[0]
display_name = stock_names.get(
    shown_code,
    shown_code
)

latest_price = float(df["Close"].iloc[-1])

st.subheader(f"{display_name}（{shown_code}）")
prev_price = float(df["Close"].iloc[-2])
change = latest_price - prev_price
change_pct = change / prev_price * 100
volume = float(df["Volume"].iloc[-1])

q1, q2, q3, q4 = st.columns(4)
q1.metric("收盤價", f"{latest_price:,.2f}")
q2.metric("漲跌", f"{change:+.2f}", f"{change_pct:+.2f}%")
q3.metric("漲跌幅", f"{change_pct:+.2f}%")
q4.metric("成交量", f"{volume:,.0f}")
open_price = float(df["Open"].iloc[-1])
high_price = float(df["High"].iloc[-1])
low_price = float(df["Low"].iloc[-1])

st.write(
    f"開 {open_price:.2f}　"
    f"高 {high_price:.2f}　"
    f"低 {low_price:.2f}　"
    f"收 {latest_price:.2f}　"
    f"量 {volume:,.0f}　"
    f"漲跌 {change:+.2f}"
)

st.caption(
    f"資料日期：{df.index[-1].strftime('%Y-%m-%d')}"
)


if timeframe == "日K":
    official = get_twse_month(code.split(".")[0])
    with st.expander("證交所本月日成交，最後5筆"):
        st.dataframe(official.tail(5))
page = st.radio(
    "選擇頁面",
    ["走勢圖", "技術分析", "河流圖", "資金管理"],
    horizontal=True,
    label_visibility="collapsed"
)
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
if page in ["走勢圖", "技術分析"]:
    st.header("二、股票技術分析")

    show_ma = st.multiselect(
        "顯示均線",
        ["MA5", "MA10", "MA20", "MA60", "MA120", "MA240"],
        default=["MA5", "MA10", "MA20", "MA60", "MA120", "MA240"]
    )

    chart_data = df.tail(120)

    if timeframe == "日K":
        chart_data = chart_data[chart_data["Volume"] > 0]

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.55, 0.15, 0.30],
        subplot_titles=("K線與均線", "成交量", "MACD")
    )

    fig.add_trace(
        go.Candlestick(
            x=chart_data.index,
            open=chart_data["Open"],
            high=chart_data["High"],
            low=chart_data["Low"],
            close=chart_data["Close"],
            increasing_line_color="red",
            decreasing_line_color="green",
            name="K線"
        ),
        row=1,
        col=1
    )

    ma_colors = {
        "MA5": "orange",
        "MA10": "deepskyblue",
        "MA20": "blue",
        "MA60": "purple",
        "MA120": "brown",
        "MA240": "gray"
    }

    for ma in show_ma:
        fig.add_trace(
            go.Scatter(
                x=chart_data.index,
                y=chart_data[ma],
                name=ma,
                line=dict(color=ma_colors[ma])
            ),
            row=1,
            col=1
        )

    volume_colors = [
        "red" if c >= o else "green"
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
            name="成交量"
        ),
        row=2,
        col=1
    )

    macd_colors = [
        "red" if value >= 0 else "green"
        for value in chart_data["Histogram"]
    ]

    fig.add_trace(
        go.Bar(
            x=chart_data.index,
            y=chart_data["Histogram"],
            marker_color=macd_colors,
            name="MACD柱狀圖"
        ),
        row=3,
        col=1
    )

    fig.add_trace(
        go.Scatter(
            x=chart_data.index,
            y=chart_data["DIF"],
            name="DIF",
            line=dict(color="orange")
        ),
        row=3,
        col=1
    )

    fig.add_trace(
        go.Scatter(
            x=chart_data.index,
            y=chart_data["Signal"],
            name="Signal",
            line=dict(color="blue")
        ),
        row=3,
        col=1
    )

    chart_golden = golden_cross.tail(120)
    golden_data = chart_data[chart_golden]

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
            name="黃金交叉"
        ),
        row=3,
        col=1
    )
    chart_death = death_cross.tail(120)
    death_data = chart_data[chart_death]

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
            name="死亡交叉"
        ),
        row=3,
        col=1
    )

    fig.update_layout(
        height=750,
        xaxis_rangeslider_visible=False,
        dragmode="pan",
        margin=dict(l=10, r=10, t=50, b=10)
    )
    chart_days = pd.to_datetime(
        chart_data.index.tz_convert("Asia/Taipei").tz_localize(None)
    ).normalize()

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

    fig.update_xaxes(
        rangebreaks=[
            dict(bounds=["sat", "mon"]),
            dict(values=holiday_days)
        ]
    )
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
    fig.add_hline(
        y=support,
        line_dash="dash",
        line_color="green",
        annotation_text="支撐",
        row=1,
        col=1
    )
    fig.add_hline(
        y=resistance,
        line_dash="dash",
        line_color="red",
        annotation_text="壓力",
        row=1,
        col=1
    )

    st.plotly_chart(
        fig,
        width="stretch",
        config={
            "displayModeBar": True,
            "modeBarButtonsToAdd": [
                "drawline",
                "drawrect",
                "eraseshape"
            ]
        }
    )

    st.caption("工具列說明：房子＝恢復原樣｜放大鏡＝框選放大｜十字箭頭＝平移｜斜線＝畫直線｜方框＝畫框｜橡皮擦＝清除畫的線")
    st.write(f"支撐（最近 20 根 K 線最低點）：{support:.2f}")
    st.write(f"壓力（最近 20 根 K 線最高點）：{resistance:.2f}")

    st.caption(
        "均線依選擇週期計算：日K為日均線、"
        "週K為週均線、月K為月均線。"
    )
if page == "河流圖":
                st.header("五、本益比河流圖")

                eps_table = yf.Ticker(symbol).earnings_dates
                eps_table = eps_table.dropna(subset=["Reported EPS"])
                eps_table = eps_table.sort_index()

                
                eps_table["近四季EPS"] = eps_table["Reported EPS"].rolling(4).sum()
                
                river_price = yf.Ticker(symbol).history(
                    period="5y",
                    interval="1d",
                    auto_adjust=False
                )

                
                river_price = river_price[["Close"]].copy()
                river_price.index = pd.to_datetime(
                    river_price.index.tz_convert("Asia/Taipei").tz_localize(None).normalize()
                ).astype("datetime64[ns]")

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
                st.plotly_chart(river_fig, width="stretch")
                with st.expander("詳細數據"):
                    st.write("每季每股盈餘")
                    st.dataframe(eps_table[["Reported EPS", "近四季EPS"]])
                    st.write("近5年收盤價，最後5筆")
                    st.dataframe(river_price[["Close"]].tail(5))
                    st.write("股價與近四季EPS對齊後，最後5筆")
                    st.dataframe(river.tail(5))
# =========================
# 4. 技術分析判讀
# =========================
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

    st.caption("技術指標僅供分析，不代表必然漲跌。")

# =========================
# 5. 資金管理
# =========================
if page == "資金管理":

    st.header("三、股票資金管理")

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

    st.header("四、交易成本與風險設定")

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
        value=0.3,
        format="%.4f"
    )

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

st.divider()

st.caption(
    "本系統為財務金融與Python學習用途，"
    "不構成投資建議。交易費率請依商品與券商調整。"
    "實際費用取整、價格跳動單位、流動性及"
    "成交結果可能與試算不同。"
)
st.caption(
    "資料來源：日K上市股票為臺灣證券交易所，"
    "日K上櫃股票為證券櫃檯買賣中心。"
    "週K、月K與分K仍為 Yahoo Finance。"
)