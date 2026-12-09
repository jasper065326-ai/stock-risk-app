import csv
import io
import math
from datetime import date
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="股票資金管理 V3.2",
    page_icon="📈",
    layout="wide"
)

st.title("jasper 交易風險管理")
st.caption("行情查詢｜指標狀態｜資金試算｜交易紀錄")
st.info(
    "本工具僅供教育與計算練習，不提供任何個股買賣建議，也不保證獲利。"
    "投資有風險，請自行判斷並負擔盈虧。"
)
st.caption(
    "本工具不收集、也不儲存個人資料。"
    "交易紀錄只留在這次的瀏覽器工作階段，重新整理或關掉分頁後就會消失。"
)

with st.expander("📘 使用說明與安全提醒（第一次用請先看）"):
    st.markdown(
        """
**怎麼用**
1. 第一區查股價和K線，第二區看均線、MACD 的狀態。
2. 第三、四區填本金、買進價、停損價、風險 % 和手續費，第五區就會算出試算股數和損益。
3. 第七區記錄已經賣出的交易。關掉網頁前，按「下載交易紀錄 CSV」存到手機或電腦；下次打開按 Upload 選這個檔，再按「把 CSV 加進紀錄」。

**安全提醒**
- 正確網址只有 `jasper-stock-risk.streamlit.app`，長得很像的網址或短網址請不要點。
- 本工具唯一的下載是你自己的交易紀錄 CSV。
- 本工具**不會**要你安裝任何軟體，也**不會**詢問密碼、身分證字號、銀行帳號或信用卡號。看到這類要求就是假的，請立刻關閉。
- 本工具不提供明牌、不收費，也不會私訊邀你加入群組或代操。
"""
    )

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


stock_names = {
    "2330": "台積電",
    "2317": "鴻海",
    "2454": "聯發科",
    "6140": "訊達",
    "0050": "元大台灣50",
    "00662": "富邦NASDAQ",
    "00626": "元大上證50"
}

st.header("一、股票行情查詢")

code = st.text_input(
    "輸入股票代號",
    value="0050",
    placeholder="例如 0050",
    help="預設是 0050，只是拿來練習查詢，不是推薦標的。",
)

timeframe = st.radio(
    "選擇K線週期",
    ["日K", "週K", "月K"],
    horizontal=True
)

settings = {
    "日K": ("2y", "1d"),
    "週K": ("5y", "1wk"),
    "月K": ("10y", "1mo")
}

period, interval = settings[timeframe]

symbol, name, df = get_stock(
    code, period, interval
)

if df.empty:
    st.error("無法取得股票資料，請確認代號或稍後再試。")
    st.stop()

display_name = stock_names.get(
    code.split(".")[0],
    name
)

latest_price = float(df["Close"].iloc[-1])

st.subheader(f"{display_name}（{symbol}）")
st.metric("最近一筆K線收盤價", f"{latest_price:,.2f} 元")

st.caption(
    f"資料日期：{df.index[-1].strftime('%Y-%m-%d')}"
)

st.caption(
    "行情來自第三方 Yahoo Finance（程式用 yfinance 讀取）。"
    "資料可能延遲或錯誤，當期 K 線可能尚未收盤。"
)

# =========================
# 2. 技術指標計算
# =========================

df = df.copy()

df["MA5"] = df["Close"].rolling(5).mean()
df["MA20"] = df["Close"].rolling(20).mean()
df["MA60"] = df["Close"].rolling(60).mean()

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

# =========================
# 3. K線與MACD圖表
# =========================

st.header("二、股票技術分析")

show_ma = st.multiselect(
    "顯示均線",
    ["MA5", "MA20", "MA60"],
    default=["MA5", "MA20", "MA60"]
)

chart_data = df.tail(120)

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
    "MA20": "blue",
    "MA60": "purple"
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

fig.update_layout(
    height=750,
    xaxis_rangeslider_visible=False,
    margin=dict(l=10, r=10, t=50, b=10)
)

st.plotly_chart(fig, width="stretch")

st.caption(
    "均線依選擇週期計算：日K為日均線、"
    "週K為週均線、月K為月均線。"
)

# =========================
# 4. 技術分析判讀
# =========================

st.subheader("均線與MACD判讀")

last = df.iloc[-1]

c1, c2, c3 = st.columns(3)

c1.metric("MA5", f"{last['MA5']:.2f}")
c2.metric("MA20", f"{last['MA20']:.2f}")
c3.metric("MA60", f"{last['MA60']:.2f}")

if pd.notna(last["MA60"]):

    if latest_price > last["MA5"] > last["MA20"] > last["MA60"]:
        st.write("🔴 均線多頭排列（指標狀態描述，非買賣建議）")

    elif latest_price < last["MA5"] < last["MA20"] < last["MA60"]:
        st.write("🟢 均線空頭排列（指標狀態描述，非買賣建議）")

    else:
        st.write("🟡 均線沒有排成完整的多頭或空頭（指標狀態描述，非買賣建議）")

else:
    st.info("歷史資料不足，部分均線無法計算。")

if len(df) >= 2:

    prev = df.iloc[-2]

    if prev["DIF"] <= prev["Signal"] and last["DIF"] > last["Signal"]:
        st.write("🔴 MACD：DIF 向上穿越 Signal（指標狀態描述，非買賣建議）")

    elif prev["DIF"] >= prev["Signal"] and last["DIF"] < last["Signal"]:
        st.write("🟢 MACD：DIF 向下穿越 Signal（指標狀態描述，非買賣建議）")

    else:
        st.write("這根 K 線的 MACD 沒有新的交叉（指標狀態描述，非買賣建議）")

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

st.caption(
    "上面只描述均線和 MACD 現在的狀態，不是買進或賣出訊號，也不是看多或看空的建議。"
)

# =========================
# 5. 資金管理的計算公式
# 畫面在下面。這裡先把數學寫清楚，方便對照。
#
# 範例：本金 10000、買進 38.5、停損 35.85、風險 2%、R = 3
# 每股風險 = 38.5 - 35.85 = 2.65
# 每股報酬 = 2.65 × 3 = 7.95
# 目標價 = 38.5 + 7.95 = 46.45
# 最大虧損 = 10000 × 2% = 200
# 風險股數 = 200 ÷ 2.65 = 75.47，無條件捨去 = 75 股
# 未扣成本虧損 = 75 × 2.65 = 198.75
# 未扣成本獲利 = 75 × 7.95 = 596.25
# 手續費、證交稅另外算，不拿去改這 75 股。
# 算出來的目標價、停損價會再對齊台灣升降單位。
# 38.5、35.85、46.45 都已經落在 0.05 這一檔，所以範例數字不會被改掉。
# =========================

# 台灣券商手續費上限：買進收一次、賣出再收一次。
STANDARD_FEE_RATE = 0.001425

# 證交稅只在賣出時收。股票 0.3%，ETF 0.1%。
TAX_RATE_BY_PRODUCT = {
    "股票": 0.003,
    "ETF": 0.001,
}

# 手上所有部位加起來，停損虧損超過本金的這個比例就提醒。
HEAT_WARN_PCT = 6.0

# 計畫股數超過日均量的這個比例，就提醒可能不好成交。
VOLUME_WARN_RATIO = 0.01

# 台股普通股跌停大約是參考價往下 10%。
LIMIT_DOWN_RATIO = 0.10


def tick_size(price, product):
    """這一檔股價，最小跳動多少元。

    股票（臺灣證券交易所升降單位）：
    未滿 10 元 0.01，10 以上未滿 50 為 0.05，
    50 以上未滿 100 為 0.1，100 以上未滿 500 為 0.5，
    500 以上未滿 1000 為 1，1000 以上未滿 5000 為 5，
    5000 以上為 10。
    ETF：未滿 50 元 0.01，50 元以上 0.05。
    """
    price = abs(float(price))
    if product == "ETF":
        if price < 50:
            return 0.01
        return 0.05

    if price < 10:
        return 0.01
    if price < 50:
        return 0.05
    if price < 100:
        return 0.1
    if price < 500:
        return 0.5
    if price < 1000:
        return 1.0
    if price < 5000:
        return 5.0
    return 10.0


def round_to_tick(price, product, direction="nearest"):
    """把價格改成看盤軟體上真的下得了單的價格。

    direction:
    nearest 四捨五入到最近一檔
    up 往上調到下一檔（停損移到兩平時用，避免賣得比成本低）
    down 往下調到下一檔
    """
    if price is None:
        return None
    price = float(price)
    if not math.isfinite(price) or price <= 0:
        return None

    current = round(price, 4)
    rounding = {
        "up": ROUND_CEILING,
        "down": ROUND_FLOOR,
    }.get(direction, ROUND_HALF_UP)

    for _ in range(4):
        tick = tick_size(current, product)
        units = Decimal(str(current)) / Decimal(str(tick))
        units = units.quantize(Decimal("1"), rounding=rounding)
        new_price = round(float(units * Decimal(str(tick))), 4)
        if new_price <= 0:
            return tick
        if tick_size(new_price, product) == tick:
            return new_price
        # 四捨五入後跨到另一個價位區間，用新區間的升降單位再對一次。
        current = new_price
        rounding = ROUND_HALF_UP

    return current


def apply_saved_stop(stop_key, price):
    """按鈕的回呼。

    Streamlit 會在畫面畫出來之前先跑這個函式，
    所以可以安心改「預計停損價格」，不會跟輸入框打架。
    """
    st.session_state[stop_key] = float(price)


def format_number(value):
    """數字去掉多餘的 0。例如 3.0 顯示成 3，2.65 維持 2.65。"""
    number = float(value)
    if number.is_integer():
        return f"{int(number):,}"
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text


def format_price(value):
    """股價最多顯示到小數第 4 位，並加上千分位。"""
    rounded = round(float(value) + 1e-10, 4)
    sign = "-" if rounded < 0 else ""
    rounded = abs(rounded)
    text = f"{rounded:.4f}".rstrip("0").rstrip(".")
    if "." in text:
        whole, frac = text.split(".")
        return f"{sign}{int(whole):,}.{frac}"
    return f"{sign}{int(text):,}"


def format_percent_from_rate(rate):
    """0.001425 顯示成 0.1425%。"""
    text = f"{float(rate) * 100:.6f}".rstrip("0").rstrip(".")
    return text + "%"


def _is_blank(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def _as_float(value):
    """把輸入轉成數字。轉不了就回傳 None。"""
    if _is_blank(value) or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        try:
            number = float(text)
        except ValueError:
            return None
    elif isinstance(value, (int, float)):
        number = float(value)
    else:
        return None
    if not math.isfinite(number):
        return None
    return number


def check_inputs(
    capital,
    risk_pct,
    entry,
    stop,
    r_multiple,
    discount_zhe,
    min_fee,
    slippage_pct,
    gap_pct,
    product,
):
    """輸入不合理時，回傳一句繁體中文。沒問題就回傳 None。"""
    # 文字輸入（若以後改成文字框）先擋下來，避免程式當掉。
    for value in (
        capital,
        risk_pct,
        entry,
        stop,
        r_multiple,
        discount_zhe,
        min_fee,
        slippage_pct,
        gap_pct,
    ):
        if isinstance(value, str) and value.strip() != "":
            try:
                float(value.strip().replace(",", ""))
            except ValueError:
                return "請輸入數字，不要填文字。例如本金填 10000，不要填「一萬」。"

    if any(
        _is_blank(value)
        for value in (
            capital,
            risk_pct,
            entry,
            stop,
            r_multiple,
            discount_zhe,
            min_fee,
            slippage_pct,
            gap_pct,
        )
    ):
        return "有欄位是空的。請輸入數字，不要留白。"

    capital = _as_float(capital)
    risk_pct = _as_float(risk_pct)
    entry = _as_float(entry)
    stop = _as_float(stop)
    r_multiple = _as_float(r_multiple)
    discount_zhe = _as_float(discount_zhe)
    min_fee = _as_float(min_fee)
    slippage_pct = _as_float(slippage_pct)
    gap_pct = _as_float(gap_pct)

    if None in (
        capital,
        risk_pct,
        entry,
        stop,
        r_multiple,
        discount_zhe,
        min_fee,
        slippage_pct,
        gap_pct,
    ):
        return "請輸入正常的數字，不要填文字或空白。"

    if capital <= 0 or entry <= 0 or stop <= 0:
        return "本金和價格都要大於 0，不能是負數或 0。"

    # 風險 0% 沒有部位可算；超過 100% 代表願意虧超過全部本金，這裡不接受。
    if risk_pct <= 0 or risk_pct > 100:
        return "單筆最大虧損要大於 0%，而且不能超過 100%。"

    if stop >= entry:
        return (
            "停損價必須低於買進價。"
            "停損價大於或等於買進價時，沒有辦法計算每股風險。"
        )

    if r_multiple <= 0:
        return "報酬倍數 R 必須大於 0。例如想賺到風險的 3 倍，請填 3。"

    if discount_zhe < 0 or discount_zhe > 10:
        return (
            "手續費折扣請填 0 到 10。"
            "10 是不打折，6 是六折；想打六折請填 6，不要填 60 或 0.6。"
        )

    if min_fee < 0:
        return "最低手續費不能是負數。沒有最低收費請填 0。"

    if slippage_pct < 0 or slippage_pct >= 100:
        return "停損滑價要大於等於 0%，而且要小於 100%。"

    if gap_pct < 0 or gap_pct >= 100:
        return "跳空假設要大於等於 0%，而且要小於 100%。"

    if product not in TAX_RATE_BY_PRODUCT:
        return "請選擇「股票」或「ETF」。"

    return None


def fee_preview_text(product, discount_zhe):
    """輸入區下方的費率說明。數字還沒填好時，也不可以讓畫面當掉。"""
    if product not in TAX_RATE_BY_PRODUCT:
        return "請選擇股票或 ETF。"

    discount = _as_float(discount_zhe)
    if discount is None:
        return "請填寫手續費折扣。10 是不打折，6 是六折。"
    if discount < 0 or discount > 10:
        return (
            "手續費折扣請填 0 到 10。"
            "10 是不打折，6 是六折；不要填 60。"
        )

    fee_rate = STANDARD_FEE_RATE * (discount / 10)
    tax_rate = TAX_RATE_BY_PRODUCT[product]
    return (
        f"買賣手續費各收 {format_percent_from_rate(fee_rate)}"
        f"（法定 0.1425% × {format_number(discount)} 折 ÷ 10）。"
        f"賣出證交稅 {format_percent_from_rate(tax_rate)}，買進不收證交稅。"
    )


def commission_by_rate(amount, fee_rate):
    """只按費率算的手續費，還沒跟最低收費比較。"""
    if amount <= 0:
        return 0.0
    return round(float(amount) * float(fee_rate), 2)


def commission(amount, fee_rate, min_fee):
    """實際手續費：費率和最低收費取較高者。"""
    if amount <= 0:
        return 0.0
    rate_fee = commission_by_rate(amount, fee_rate)
    lowest = round(float(min_fee), 2)
    if rate_fee < lowest:
        return lowest
    return rate_fee


def buy_cash(shares, entry, fee_rate, min_fee):
    """買進要拿出的現金 = 股價 × 股數 + 買進手續費。"""
    if shares <= 0:
        return {
            "buy_amount": 0.0,
            "rate_fee": 0.0,
            "buy_fee": 0.0,
            "total": 0.0,
        }

    buy_amount = round(float(entry) * float(shares), 2)
    rate_fee = commission_by_rate(buy_amount, fee_rate)
    buy_fee = commission(buy_amount, fee_rate, min_fee)
    return {
        "buy_amount": buy_amount,
        "rate_fee": rate_fee,
        "buy_fee": buy_fee,
        "total": round(buy_amount + buy_fee, 2),
    }


def shares_from_risk(max_loss, risk_per_share):
    """風險股數 = 最大虧損 ÷ 每股風險，無條件捨去。不足 1 股就是 0。"""
    if risk_per_share <= 0 or max_loss <= 0:
        return 0
    # 加一個很小的數，避免 75.0 被電腦算成 74.999 再捨去成 74。
    return math.floor(max_loss / risk_per_share + 1e-9)


def shares_from_capital(capital, entry, fee_rate, min_fee):
    """本金股數：買進金額 + 買進手續費不能超過本金。"""
    if entry <= 0 or capital <= 0:
        return 0

    # 手續費至少是「金額 × 費率」，所以這是付得起的上限。
    per_share = entry * (1 + fee_rate)
    by_rate = math.floor(capital / per_share + 1e-9)

    def affordable(shares):
        return buy_cash(shares, entry, fee_rate, min_fee)["total"] <= capital + 0.001

    if by_rate > 0 and affordable(by_rate):
        return by_rate

    # 若最低手續費更高，本金要先扣掉這筆固定費用再買股票。
    cash_left = capital - min_fee
    if cash_left < entry:
        return 0

    shares = math.floor(cash_left / entry + 1e-9)
    if shares > by_rate:
        shares = by_rate

    # 四捨五入可能差 1 股，往下調到真的付得起為止。
    while shares > 0 and not affordable(shares):
        shares -= 1

    return int(shares)


def exit_costs(shares, entry, exit_price, fee_rate, tax_rate, min_fee):
    """賣出後的淨利。淨利是負的，代表這筆交易虧錢。"""
    buy = buy_cash(shares, entry, fee_rate, min_fee)
    sell_amount = round(float(exit_price) * float(shares), 2)
    sell_rate_fee = commission_by_rate(sell_amount, fee_rate)
    sell_fee = commission(sell_amount, fee_rate, min_fee)
    # 證交稅 = 賣出金額 × 稅率，買進不收。
    sell_tax = round(sell_amount * float(tax_rate), 2)
    total_cost = round(buy["buy_fee"] + sell_fee + sell_tax, 2)
    net = round(sell_amount - buy["buy_amount"] - total_cost, 2)
    return {
        "buy_amount": buy["buy_amount"],
        "buy_fee": buy["buy_fee"],
        "buy_rate_fee": buy["rate_fee"],
        "sell_amount": sell_amount,
        "sell_rate_fee": sell_rate_fee,
        "sell_fee": sell_fee,
        "sell_tax": sell_tax,
        "total_cost": total_cost,
        "net": net,
    }


def breakeven_price(shares, entry, fee_rate, tax_rate, min_fee):
    """找一個賣出價，讓扣完手續費和證交稅後剛好不賺不賠。

    做法是折半搜尋：先抓一個虧錢的價格和一個賺錢的價格，
    一直取中間，把範圍縮小。
    """
    if shares <= 0:
        return None

    def net_at(price):
        return exit_costs(shares, entry, price, fee_rate, tax_rate, min_fee)["net"]

    low = float(entry)
    high = float(entry) * 2 + (2 * max(float(min_fee), 0) / shares) + 1

    found = False
    for _ in range(30):
        if net_at(high) >= 0:
            found = True
            break
        high = high * 2 + 1
    if not found:
        return None

    for _ in range(60):
        mid = (low + high) / 2
        if net_at(mid) >= 0:
            high = mid
        else:
            low = mid

    return round(high, 4)


def zero_share_message(shares_by_risk, shares_by_capital):
    """股數是 0 時要講明白，不要只秀一個 0。"""
    headline = "依你設定的風險，算出來是 0 股（風險太大或本金不足）"
    if shares_by_risk <= 0 and shares_by_capital <= 0:
        detail = "一股的虧損就超過風險預算，而且本金也買不起一股（含買進手續費）。"
    elif shares_by_risk <= 0:
        detail = "一股的虧損就已經超過這筆交易允許的最大虧損，所以風險法算出 0 股。"
    else:
        detail = "本金連 1 股的買進價加買進手續費都付不起，所以本金法算出 0 股。"
    return headline, detail


def build_plan(
    capital,
    risk_pct,
    entry,
    stop,
    r_multiple,
    product,
    discount_zhe,
    min_fee,
    slippage_pct,
    gap_pct,
):
    """把一筆交易計畫算完，回傳字典。呼叫前要先通過 check_inputs。"""
    capital = float(capital)
    risk_pct = float(risk_pct)
    entry_input = float(entry)
    stop_input = float(stop)
    r_multiple = float(r_multiple)
    min_fee = float(min_fee)

    # 10 折 = 不打折 = 乘上 1；6 折 = 乘上 0.6。
    fee_rate = STANDARD_FEE_RATE * (float(discount_zhe) / 10)
    tax_rate = TAX_RATE_BY_PRODUCT[product]

    # 先對齊升降單位，後面的股數和損益都用下得了單的價格。
    tick_notes = []
    entry = round_to_tick(entry_input, product, "nearest")
    stop = round_to_tick(stop_input, product, "nearest")
    if entry is None or stop is None:
        return {"error": "價格沒辦法對齊升降單位，請換一組大於 0 的數字。"}

    if abs(entry - entry_input) >= 0.0001:
        tick_notes.append(
            f"買進價 {format_price(entry_input)} 不是升降單位，"
            f"已改成 {format_price(entry)}。"
        )
    if abs(stop - stop_input) >= 0.0001:
        tick_notes.append(
            f"停損價 {format_price(stop_input)} 不是升降單位，"
            f"已改成 {format_price(stop)}。"
        )
    if stop >= entry:
        return {
            "error": (
                "對齊升降單位之後，停損價沒有低於買進價。"
                "請把停損再放低一檔。"
            )
        }

    # 價格先四捨五入到小數，避免 38.5 - 35.85 變成 2.649999。
    risk_per_share = round(entry - stop, 4)
    raw_reward = round(risk_per_share * r_multiple, 4)
    raw_target = round(entry + raw_reward, 4)
    target = round_to_tick(raw_target, product, "nearest")
    if target is None or target <= entry:
        target = round_to_tick(entry + tick_size(entry, product), product, "up")
    if target is not None and abs(target - raw_target) >= 0.0001:
        tick_notes.append(
            f"目標價 {format_price(raw_target)} 已對齊升降單位，"
            f"改成 {format_price(target)}。"
        )
    reward_per_share = round(target - entry, 4)
    max_loss = round(capital * risk_pct / 100, 2)

    if (
        risk_per_share <= 0
        or not math.isfinite(target)
        or not math.isfinite(max_loss)
        or not math.isfinite(reward_per_share)
    ):
        raise ValueError("數字無法計算")

    shares_by_risk = shares_from_risk(max_loss, risk_per_share)
    shares_by_capital = shares_from_capital(capital, entry, fee_rate, min_fee)
    # 兩個上限取較小的，才同時滿足「虧得起」和「買得起」。
    shares = min(shares_by_risk, shares_by_capital)

    plan = {
        "capital": capital,
        "risk_pct": risk_pct,
        "entry": entry,
        "stop": stop,
        "r_multiple": r_multiple,
        "product": product,
        "discount_zhe": float(discount_zhe),
        "min_fee": min_fee,
        "fee_rate": fee_rate,
        "tax_rate": tax_rate,
        "risk_per_share": risk_per_share,
        "reward_per_share": reward_per_share,
        "target": target,
        "max_loss": max_loss,
        "shares_by_risk": shares_by_risk,
        "shares_by_capital": shares_by_capital,
        "shares": shares,
        "gross_rr": round(reward_per_share / risk_per_share, 4),
        "target_raw": raw_target,
        "entry_input": entry_input,
        "stop_input": stop_input,
        "tick_notes": tick_notes,
        "error": None,
    }

    if shares <= 0:
        plan.update(
            {
                "buy_amount": 0.0,
                "buy_fee": 0.0,
                "buy_rate_fee": 0.0,
                "investment": 0.0,
                "remaining_cash": capital,
                "capital_usage_pct": 0.0,
                "loss_before": 0.0,
                "profit_before": 0.0,
                "loss_after": 0.0,
                "profit_after": 0.0,
                "stop_sell_fee": 0.0,
                "target_sell_fee": 0.0,
                "stop_sell_rate_fee": 0.0,
                "target_sell_rate_fee": 0.0,
                "stop_tax": 0.0,
                "target_tax": 0.0,
                "stop_cost_total": 0.0,
                "target_cost_total": 0.0,
                "breakeven": None,
                "net_rr": None,
                "stop_execution": stop,
                "gap_execution": stop,
                "slip_loss": 0.0,
                "gap_loss": 0.0,
                "cash_after_stop": capital,
                "cash_after_target": capital,
            }
        )
        return plan

    at_stop = exit_costs(shares, entry, stop, fee_rate, tax_rate, min_fee)
    at_target = exit_costs(shares, entry, target, fee_rate, tax_rate, min_fee)

    # 未扣成本：只看價差，這組數字要和上面的公式對得起來。
    loss_before = round(shares * risk_per_share, 2)
    profit_before = round(shares * reward_per_share, 2)
    # 含成本：價差再加上買進手續費、賣出手續費、證交稅。
    loss_after = round(-at_stop["net"], 2)
    profit_after = round(at_target["net"], 2)

    investment = at_stop["buy_amount"] + at_stop["buy_fee"]
    investment = round(investment, 2)
    remaining_cash = round(capital - investment, 2)
    capital_usage_pct = round(investment / capital * 100, 2)

    # 滑價和跳空只做情境，不回頭改試算股數。
    stop_execution = stop * (1 - float(slippage_pct) / 100)
    gap_execution = stop_execution * (1 - float(gap_pct) / 100)
    if stop_execution < 0:
        stop_execution = 0.0
    if gap_execution < 0:
        gap_execution = 0.0

    slip = exit_costs(shares, entry, stop_execution, fee_rate, tax_rate, min_fee)
    gaped = exit_costs(shares, entry, gap_execution, fee_rate, tax_rate, min_fee)
    breakeven = breakeven_price(shares, entry, fee_rate, tax_rate, min_fee)

    if loss_after > 0:
        net_rr = round(profit_after / loss_after, 2)
    else:
        net_rr = None

    plan.update(
        {
            "buy_amount": at_stop["buy_amount"],
            "buy_fee": at_stop["buy_fee"],
            "buy_rate_fee": at_stop["buy_rate_fee"],
            "investment": investment,
            "remaining_cash": remaining_cash,
            "capital_usage_pct": capital_usage_pct,
            "loss_before": loss_before,
            "profit_before": profit_before,
            "loss_after": loss_after,
            "profit_after": profit_after,
            "stop_sell_fee": at_stop["sell_fee"],
            "target_sell_fee": at_target["sell_fee"],
            "stop_sell_rate_fee": at_stop["sell_rate_fee"],
            "target_sell_rate_fee": at_target["sell_rate_fee"],
            "stop_tax": at_stop["sell_tax"],
            "target_tax": at_target["sell_tax"],
            "stop_cost_total": at_stop["total_cost"],
            "target_cost_total": at_target["total_cost"],
            "breakeven": breakeven,
            "net_rr": net_rr,
            "stop_execution": stop_execution,
            "gap_execution": gap_execution,
            "slip_loss": round(-slip["net"], 2),
            "gap_loss": round(-gaped["net"], 2),
            "cash_after_stop": round(capital + at_stop["net"], 2),
            "cash_after_target": round(capital + at_target["net"], 2),
        }
    )
    return plan


def resistance_assessment(entry, stop, resistance):
    """第一壓力價的真實報酬風險比 = (壓力 - 買進) / (買進 - 停損)。

    沒填壓力價就回傳 None。填了但不合理，回傳 error 句子。
    """
    if _is_blank(resistance):
        return None

    resistance = _as_float(resistance)
    entry = _as_float(entry)
    stop = _as_float(stop)
    if resistance is None or entry is None or stop is None:
        return {"error": "第一壓力價要填數字。"}
    if resistance <= 0:
        return {"error": "第一壓力價要大於 0。"}
    if stop >= entry:
        return {"error": "要先讓停損價低於買進價，才能算到壓力的報酬。"}
    if resistance <= entry:
        return {
            "error": "第一壓力價要高於買進價。壓力沒有高於買進價時，這個比值不會是正的報酬。"
        }

    risk = entry - stop
    reward = resistance - entry
    rr = reward / risk
    text = f"1:{rr:.2f}"
    warn = None
    if rr < 2:
        warn = f"到第一壓力只有 {text}，低於 1:2，不符合常見的風險報酬條件"
    return {
        "error": None,
        "rr": rr,
        "text": text,
        "warn": warn,
        "resistance": resistance,
    }


def atr_stop_price(entry, atr, multiplier, product):
    """ATR 試算停損 = 買進價 − 倍數 × ATR，再對齊升降單位。"""
    if _is_blank(atr):
        return None, "ATR 可以不填。填了之後會算出一個 ATR 試算停損。"

    entry = _as_float(entry)
    atr = _as_float(atr)
    multiplier = _as_float(multiplier)
    if entry is None or atr is None or multiplier is None:
        return None, "ATR 和倍數要填數字。"
    if atr <= 0 or multiplier <= 0:
        return None, "ATR 和倍數都要大於 0。"

    raw = entry - multiplier * atr
    if raw <= 0:
        return None, "ATR 太大，試算停損會變成 0 或負數。請把倍數改小。"

    price = round_to_tick(raw, product, "nearest")
    if price is None or price >= entry:
        price = round_to_tick(entry - tick_size(entry, product), product, "down")
    if price is None or price >= entry or price < 0.01:
        return None, "ATR 試算停損沒有低於買進價，請把 ATR 或倍數調小。"

    message = (
        f"ATR 試算停損 = 買進價 − {format_number(multiplier)} × ATR"
        f" = {format_price(entry)} − {format_number(multiplier)} × {format_price(atr)}"
        f" = {format_price(raw)}，對齊升降單位後是 {format_price(price)} 元。"
    )
    return price, message


def combined_net(
    entry,
    shares_a,
    price_a,
    shares_b,
    price_b,
    fee_rate,
    tax_rate,
    min_fee,
):
    """同一筆買進，分成兩次賣出之後的淨利（已扣手續費和證交稅）。"""
    total_shares = int(shares_a) + int(shares_b)
    buy = buy_cash(total_shares, entry, fee_rate, min_fee)

    def sell(shares, price):
        if shares <= 0:
            return 0.0, 0.0, 0.0
        amount = round(float(price) * float(shares), 2)
        fee = commission(amount, fee_rate, min_fee)
        tax = round(amount * tax_rate, 2)
        return amount, fee, tax

    amount_a, fee_a, tax_a = sell(shares_a, price_a)
    amount_b, fee_b, tax_b = sell(shares_b, price_b)
    net = (
        amount_a
        + amount_b
        - buy["buy_amount"]
        - buy["buy_fee"]
        - fee_a
        - fee_b
        - tax_a
        - tax_b
    )
    return round(net, 2)


def scale_out_plan(plan):
    """漲 1 個 R 先賣一半，剩下的停損移到含成本的兩平價。"""
    shares = int(plan["shares"])
    if shares < 2:
        return {
            "ok": False,
            "message": "至少要 2 股，才能一半先賣、一半留著。",
        }

    half = shares // 2
    rest = shares - half
    one_r = round_to_tick(
        plan["entry"] + plan["risk_per_share"],
        plan["product"],
        "nearest",
    )
    if one_r is None or one_r <= plan["entry"]:
        return {"ok": False, "message": "1R 的價格沒有高於買進價，這次不算分批。"}
    if one_r >= plan["target"]:
        return {
            "ok": False,
            "message": "1R 的價格已經到達或超過目標價，這個分批試算用不上。",
        }

    def net_at(price):
        return combined_net(
            plan["entry"],
            half,
            one_r,
            rest,
            price,
            plan["fee_rate"],
            plan["tax_rate"],
            plan["min_fee"],
        )

    low = 0.01
    high = max(plan["target"], one_r) * 2 + 1
    found = False
    for _ in range(30):
        if net_at(high) >= 0:
            found = True
            break
        high = high * 2 + 1
    if not found:
        return {"ok": False, "message": "沒辦法算出分批之後的兩平價。"}

    for _ in range(60):
        mid = (low + high) / 2
        if net_at(mid) >= 0:
            high = mid
        else:
            low = mid

    # 往上一檔，避免停損單賣在「還沒覆蓋手續費」的價格。
    breakeven_stop = round_to_tick(high, plan["product"], "up")
    if breakeven_stop is None:
        breakeven_stop = round(high, 4)

    flat_net = net_at(breakeven_stop)
    target_net = net_at(plan["target"])
    return {
        "ok": True,
        "half": half,
        "rest": rest,
        "one_r": one_r,
        "breakeven_stop": breakeven_stop,
        "flat_net": flat_net,
        "target_net": target_net,
    }


def limit_down_price(entry, product):
    """從買進價直接跌停 10% 的價格，並對齊升降單位。"""
    raw = float(entry) * (1 - LIMIT_DOWN_RATIO)
    price = round_to_tick(raw, product, "nearest")
    if price is None or price <= 0:
        return None
    if price >= entry:
        price = round_to_tick(entry - tick_size(entry, product), product, "down")
    return price


def liquidity_check(shares, avg_volume_lots):
    """日均量用「張」。1 張 = 1000 股。超過日均量 1% 就提醒。"""
    if _is_blank(avg_volume_lots):
        return None
    lots = _as_float(avg_volume_lots)
    if lots is None:
        return {"error": "日均量要填數字，單位是張。"}
    if lots <= 0:
        return {"error": "日均量要大於 0 張。"}

    daily_shares = lots * 1000
    ratio = shares / daily_shares if daily_shares else None
    return {
        "error": None,
        "lots": lots,
        "daily_shares": daily_shares,
        "ratio": ratio,
        "warn": ratio is not None and shares > daily_shares * VOLUME_WARN_RATIO,
    }


def score_trade(entry, stop, exit_price, shares, fee_rate, tax_rate, min_fee):
    """一筆已平倉交易的扣成本損益，和它是幾個 R。

    R 倍數 = 扣成本後的損益 ÷（（買進價 − 停損價）× 股數）。
    賺到 1R，代表賺的錢剛好等於當初願意虧的價差。
    """
    risk_cash = round((float(entry) - float(stop)) * float(shares), 2)
    net = exit_costs(shares, entry, exit_price, fee_rate, tax_rate, min_fee)["net"]
    if risk_cash <= 0:
        r_multiple = None
    else:
        r_multiple = round(net / risk_cash, 2)
    return {"risk_cash": risk_cash, "net": net, "r": r_multiple}


def summarize_journal(trades):
    """勝率、平均賺賠的 R，以及期望值。

    期望值（R）= 勝率 × 平均賺的 R − 敗率 × 平均賠的 R。
    平均賠的 R 用正數，所以公式是相減。
    損益剛好是 0 的筆數算在總筆數裡，但不算勝也不算敗。
    """
    if not trades:
        return None

    wins = [item for item in trades if item["net"] > 0]
    losses = [item for item in trades if item["net"] < 0]
    total = len(trades)
    win_rate = len(wins) / total
    loss_rate = len(losses) / total
    avg_win_r = sum(item["r"] for item in wins) / len(wins) if wins else 0.0
    avg_loss_r = sum(abs(item["r"]) for item in losses) / len(losses) if losses else 0.0
    avg_win_yuan = sum(item["net"] for item in wins) / len(wins) if wins else 0.0
    avg_loss_yuan = (
        sum(abs(item["net"]) for item in losses) / len(losses) if losses else 0.0
    )
    expectancy_r = win_rate * avg_win_r - loss_rate * avg_loss_r
    expectancy_yuan = win_rate * avg_win_yuan - loss_rate * avg_loss_yuan
    return {
        "total": total,
        "wins": len(wins),
        "losses": len(losses),
        "scratches": total - len(wins) - len(losses),
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "avg_win_r": avg_win_r,
        "avg_loss_r": avg_loss_r,
        "avg_win_yuan": avg_win_yuan,
        "avg_loss_yuan": avg_loss_yuan,
        "expectancy_r": expectancy_r,
        "expectancy_yuan": expectancy_yuan,
    }


def portfolio_heat(capital, risks):
    """總風險金額，以及它占本金的百分比。超過 6% 就該提醒。"""
    capital = float(capital)
    total = round(sum(float(item) for item in risks), 2)
    if capital <= 0:
        return {"total": total, "pct": None, "warn": False}
    pct = total / capital * 100
    return {"total": total, "pct": pct, "warn": pct > HEAT_WARN_PCT}


def journal_rows_for_csv(journal, fee_rate, tax_rate, min_fee):
    """把紀錄做成 CSV 的每一列。損益用現在畫面上的費率重算。"""
    rows = []
    for item in journal:
        scored = score_trade(
            item["entry"],
            item["stop"],
            item["exit"],
            item["shares"],
            fee_rate,
            tax_rate,
            min_fee,
        )
        rows.append(
            {
                "日期": item["date"],
                "股票": item["stock"],
                "買進價": item["entry"],
                "停損價": item["stop"],
                "賣出價": item["exit"],
                "股數": item["shares"],
                "扣成本損益": scored["net"],
                "R倍數": "" if scored["r"] is None else scored["r"],
            }
        )
    return rows


def journal_to_csv_bytes(rows):
    """用 utf-8-sig，Excel 開中文欄名才不會亂碼。"""
    buffer = io.StringIO()
    fieldnames = ["日期", "股票", "買進價", "停損價", "賣出價", "股數", "扣成本損益", "R倍數"]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def parse_journal_csv(raw_bytes):
    """讀回之前下載的 CSV。只收價格和股數，損益會在畫面上重算。"""
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return [], "這個檔案沒有欄位名稱。請用本頁下載的 CSV。"

    trades = []
    skipped = 0
    for row in reader:
        if len(trades) >= 500:
            break
        try:
            entry = float(str(row.get("買進價", "")).strip())
            stop = float(str(row.get("停損價", "")).strip())
            exit_price = float(str(row.get("賣出價", "")).strip())
            shares = int(float(str(row.get("股數", "")).strip()))
            stock = str(row.get("股票", "")).strip()
            traded_on = str(row.get("日期", "")).strip()
        except (TypeError, ValueError):
            skipped += 1
            continue
        if (
            not stock
            or not traded_on
            or shares < 1
            or entry <= 0
            or stop <= 0
            or exit_price <= 0
            or stop >= entry
        ):
            skipped += 1
            continue
        trades.append(
            {
                "date": traded_on,
                "stock": stock,
                "entry": entry,
                "stop": stop,
                "exit": exit_price,
                "shares": shares,
            }
        )
    return trades, skipped


def formula_table(plan):
    """計算過程表。用文字把每一步算式寫出來。"""
    if plan["shares_by_risk"] < plan["shares_by_capital"]:
        share_how = f"取較小的風險股數 {plan['shares_by_risk']:,}"
    elif plan["shares_by_capital"] < plan["shares_by_risk"]:
        share_how = (
            f"取較小的本金股數 {plan['shares_by_capital']:,}（已含買進手續費）"
        )
    else:
        share_how = "兩個股數相同"

    rows = [
        (
            "每股風險",
            f"{format_price(plan['entry'])} - {format_price(plan['stop'])}",
            f"{format_price(plan['risk_per_share'])} 元",
        ),
        (
            "每股報酬",
            (
                f"{format_price(plan['risk_per_share'])} × "
                f"R {format_number(plan['r_multiple'])}"
            ),
            f"{format_price(plan['reward_per_share'])} 元",
        ),
        (
            "目標價",
            (
                f"{format_price(plan['entry'])} + "
                f"{format_price(plan['reward_per_share'])}"
            ),
            f"{format_price(plan['target'])} 元",
        ),
        (
            "最大容許虧損",
            f"{plan['capital']:,.2f} × {format_number(plan['risk_pct'])}%",
            f"{plan['max_loss']:,.2f} 元",
        ),
        (
            "風險股數",
            (
                f"{plan['max_loss']:,.2f} ÷ "
                f"{format_price(plan['risk_per_share'])}，無條件捨去"
            ),
            f"{plan['shares_by_risk']:,} 股",
        ),
        (
            "本金股數",
            "買進金額 + 買進手續費 ≤ 本金",
            f"{plan['shares_by_capital']:,} 股",
        ),
        ("試算股數", share_how, f"{plan['shares']:,} 股"),
    ]
    return pd.DataFrame(rows, columns=["項目", "怎麼算", "結果"])


def cost_table(plan):
    """未扣成本、含成本，並排比較停損和達標。"""
    rows = [
        (
            "未扣成本",
            f"虧損 {plan['loss_before']:,.2f}",
            f"獲利 {plan['profit_before']:,.2f}",
        ),
        (
            "買進手續費",
            f"{plan['buy_fee']:,.2f}",
            f"{plan['buy_fee']:,.2f}",
        ),
        (
            "賣出手續費",
            f"{plan['stop_sell_fee']:,.2f}",
            f"{plan['target_sell_fee']:,.2f}",
        ),
        (
            "證券交易稅",
            f"{plan['stop_tax']:,.2f}",
            f"{plan['target_tax']:,.2f}",
        ),
        (
            "交易成本合計",
            f"{plan['stop_cost_total']:,.2f}",
            f"{plan['target_cost_total']:,.2f}",
        ),
        (
            "扣除成本後",
            f"虧損 {plan['loss_after']:,.2f}",
            f"獲利 {plan['profit_after']:,.2f}",
        ),
    ]
    return pd.DataFrame(rows, columns=["項目", "停損出場（元）", "目標出場（元）"])


def render_resistance_block(plan, resistance):
    """把第一壓力和計畫的 R 目標放在一起看。"""
    assessment = resistance_assessment(plan["entry"], plan["stop"], resistance)
    target_text = (
        f"計畫目標價 {format_price(plan['target'])} 元"
        f"（報酬倍數 R = {format_number(plan['r_multiple'])}，"
        f"價差約 1:{format_number(plan['gross_rr'])}）。"
    )
    st.write(target_text)
    if assessment is None:
        st.caption("這次沒有填第一壓力價，所以上面只看計畫的 R。")
        return
    if assessment.get("error"):
        st.error(assessment["error"])
        return

    st.write(
        f"第一壓力價 {format_price(assessment['resistance'])} 元，"
        f"實際報酬風險比 {assessment['text']}。"
        f"（算法：（{format_price(assessment['resistance'])} − "
        f"{format_price(plan['entry'])}）÷"
        f"（{format_price(plan['entry'])} − {format_price(plan['stop'])}））"
    )
    if assessment["warn"]:
        st.warning(assessment["warn"])
    else:
        st.success(
            f"依你填的第一壓力價，報酬風險比是 {assessment['text']}，"
            "達到常見的 1:2 條件。"
        )


def render_scale_out(plan):
    """分批出場：一半在 1R 賣，剩下的停損改到兩平。"""
    st.subheader("分批出場與移動停損")
    st.caption(
        "這個試算假設：價格到 1 個 R（賺的價差等於每股風險）時先賣一半，"
        "剩下的停損改到兩平價。兩平價有把手續費和證交稅算進去。"
        "若剩下的部位後來停在兩平價，整筆大約不賺不賠；"
        "若繼續到你填的目標價，再另算一列損益。"
    )
    result = scale_out_plan(plan)
    if not result["ok"]:
        st.info(result["message"])
        return

    a, b = st.columns(2)
    a.metric("1R 先賣價格", f"{format_price(result['one_r'])} 元")
    b.metric("剩下部位的兩平停損", f"{format_price(result['breakeven_stop'])} 元")
    st.write(
        f"先賣 {result['half']:,} 股，留下 {result['rest']:,} 股。"
        "股數是奇數時，先賣的一半用無條件捨去，剩下的會多 1 股。"
    )

    rows = [
        (
            "一半在 1R，剩下停在兩平",
            (
                f"{result['half']:,} 股 @ {format_price(result['one_r'])}，"
                f"{result['rest']:,} 股 @ {format_price(result['breakeven_stop'])}"
            ),
            f"{result['flat_net']:,.2f}",
        ),
        (
            "一半在 1R，剩下到目標",
            (
                f"{result['half']:,} 股 @ {format_price(result['one_r'])}，"
                f"{result['rest']:,} 股 @ {format_price(plan['target'])}"
            ),
            f"{result['target_net']:,.2f}",
        ),
        (
            "不分批，全部停損",
            f"{plan['shares']:,} 股 @ {format_price(plan['stop'])}",
            f"{-plan['loss_after']:,.2f}",
        ),
        (
            "不分批，全部到目標",
            f"{plan['shares']:,} 股 @ {format_price(plan['target'])}",
            f"{plan['profit_after']:,.2f}",
        ),
    ]
    st.dataframe(
        pd.DataFrame(rows, columns=["情境", "怎麼賣", "扣成本後損益（元）"]),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "兩平那一列對齊升降單位後，通常會稍微高於剛好 0，所以可能小賺一點點。"
        "分批會多付一次賣出手續費。"
    )


def render_liquidity(plan, avg_volume_lots):
    """日均量太大部位的提醒，以及直接跌停的最壞虧損。"""
    st.subheader("流動性與跌停")
    checked = liquidity_check(plan["shares"], avg_volume_lots)
    if checked is None:
        st.caption("沒填日均量就略過成交量檢查。下面仍會試算跌停。")
    elif checked.get("error"):
        st.error(checked["error"])
    else:
        pct = checked["ratio"] * 100
        st.write(
            f"日均量 {format_number(checked['lots'])} 張"
            f"（{checked['daily_shares']:,.0f} 股）。"
            f"計畫 {plan['shares']:,} 股是日均量的 {pct:.2f}%。"
        )
        if checked["warn"]:
            st.warning(
                f"計畫買進 {plan['shares']:,} 股，超過日均量的 1%"
                f"（日均量 {format_number(checked['lots'])} 張"
                f" = {checked['daily_shares']:,.0f} 股）。"
                "依你填的日均量，試算股數超過 1%。"
            )
        else:
            st.success("計畫股數沒有超過日均量的 1%。")

    down_price = limit_down_price(plan["entry"], plan["product"])
    if down_price is None:
        st.error("沒辦法算出跌停價。")
        return

    down_loss = round(
        -exit_costs(
            plan["shares"],
            plan["entry"],
            down_price,
            plan["fee_rate"],
            plan["tax_rate"],
            plan["min_fee"],
        )["net"],
        2,
    )
    st.write(
        f"若買進後直接跌停（買進價往下 10%，約 {format_price(down_price)} 元），"
        f"扣成本後大約虧 {down_loss:,.2f} 元。"
        f"你原本的停損虧損是 {plan['loss_after']:,.2f} 元。"
    )
    if down_loss > plan["loss_after"] + 0.001:
        st.warning(
            "依這個跌停價，虧損大於你填的停損虧損。"
            "跌停時，掛在停損價的單可能沒有成交。"
        )


def render_plan(plan, resistance=None, avg_volume_lots=None):
    """把計算結果畫到畫面上。"""
    st.header("五、交易計算結果")

    for note in plan.get("tick_notes") or []:
        st.info(note)

    # 第一壓力和計畫目標放在一起，0 股時也要看得到。
    render_resistance_block(plan, resistance)

    # 0 股時先講結論，避免使用者以為「買 0 股」是一筆正常計畫。
    if plan["shares"] <= 0:
        headline, detail = zero_share_message(
            plan["shares_by_risk"],
            plan["shares_by_capital"],
        )
        st.warning(headline)
        st.write(detail)

    st.subheader("計算過程")
    st.caption(
        "試算股數 = 風險股數和本金股數取較小值。"
        "風險股數只看買進價和停損價的價差，先不扣手續費；"
        "本金股數會把買進手續費算進去，避免買進金額加手續費超過本金。"
    )
    st.dataframe(
        formula_table(plan),
        hide_index=True,
        width="stretch",
    )

    if plan["shares"] <= 0:
        st.caption("試算股數是 0，所以不再往下算投入金額和損益。")
        return

    if plan["shares_by_risk"] < plan["shares_by_capital"]:
        st.write("依你設定的風險預算，試算股數等於風險股數。")
    elif plan["shares_by_capital"] < plan["shares_by_risk"]:
        st.write("依你設定的本金（已含買進手續費），試算股數等於本金股數。")
    else:
        st.write("風險股數和本金股數相同。")

    a, b = st.columns(2)

    a.metric("試算股數", f"{plan['shares']:,} 股")
    b.metric("目標價", f"{format_price(plan['target'])} 元")

    a.metric("每股風險", f"{format_price(plan['risk_per_share'])} 元")
    b.metric("每股報酬", f"{format_price(plan['reward_per_share'])} 元")

    a.metric("最大容許虧損", f"{plan['max_loss']:,.2f} 元")
    b.metric("理論風險報酬比", f"1 : {format_number(plan['gross_rr'])}")

    a.metric("買進總支出", f"{plan['investment']:,.2f} 元")
    b.metric("剩餘現金", f"{plan['remaining_cash']:,.2f} 元")

    a.metric("資金使用率", f"{plan['capital_usage_pct']:.2f}%")
    if plan["breakeven"] is None:
        b.metric("理論損益兩平價", "—")
    else:
        b.metric("理論損益兩平價", f"{plan['breakeven']:.4f} 元")

    a.metric("停損虧損（未扣成本）", f"{plan['loss_before']:,.2f} 元")
    b.metric("目標獲利（未扣成本）", f"{plan['profit_before']:,.2f} 元")

    a.metric("停損虧損（含成本）", f"{plan['loss_after']:,.2f} 元")
    b.metric("目標獲利（含成本）", f"{plan['profit_after']:,.2f} 元")

    if plan["net_rr"] is None:
        a.metric("扣除成本後報酬／風險", "—")
    else:
        a.metric("扣除成本後報酬／風險", f"{plan['net_rr']:.2f}")
    b.metric("買進金額（不含手續費）", f"{plan['buy_amount']:,.2f} 元")

    st.write(
        f"停損時：未扣成本虧損 {plan['loss_before']:,.2f} 元，"
        f"扣除手續費和證交稅後虧損 {plan['loss_after']:,.2f} 元。"
    )
    st.write(
        f"達標時：未扣成本獲利 {plan['profit_before']:,.2f} 元，"
        f"扣除手續費和證交稅後獲利 {plan['profit_after']:,.2f} 元。"
    )

    st.subheader("交易成本明細")
    st.caption(
        f"商品：{plan['product']}。"
        f"手續費率 {format_percent_from_rate(plan['fee_rate'])}（買賣各一次），"
        f"賣出證交稅 {format_percent_from_rate(plan['tax_rate'])}。"
        "金額先四捨五入到「分」。實際券商常常再四捨五入到整數元。"
    )
    st.dataframe(
        cost_table(plan),
        hide_index=True,
        width="stretch",
    )

    # 小金額時，費率手續費常常低於券商最低收費，折扣會暫時看不出來。
    min_fee_used = (
        plan["buy_rate_fee"] + 0.001 < plan["buy_fee"]
        or plan["target_sell_rate_fee"] + 0.001 < plan["target_sell_fee"]
    )
    if min_fee_used:
        st.caption(
            f"依費率，買進手續費本來約 {plan['buy_rate_fee']:,.2f} 元，"
            f"低於最低手續費 {plan['min_fee']:,.2f} 元，所以這筆按最低手續費計算。"
            "金額變大，或把最低手續費改成 0，才會明顯看到折扣後的費率。"
        )

    # 風險股數故意不把成本算進去，所以含成本的虧損有可能超過預算。這裡只提醒。
    if plan["loss_after"] > plan["max_loss"] + 0.001:
        st.warning(
            f"補充：未扣成本的停損虧損是 {plan['loss_before']:,.2f} 元，"
            f"沒有超過最大虧損 {plan['max_loss']:,.2f} 元。"
            f"把手續費和證交稅算進去之後，虧損變成 {plan['loss_after']:,.2f} 元，"
            "高於你設定的最大虧損。"
            "若把成本也放進這個上限，試算股數會更少。"
            "目前的試算股數仍只依價差計算。"
        )

    st.subheader("跳空風險模擬")
    st.caption(
        "滑價和跳空只是更差的成交價情境，不會改變上面的試算股數。"
        "試算股數仍然用你填的停損價來算。"
    )
    st.write(f"滑價後停損成交價：{format_price(plan['stop_execution'])} 元")
    st.write(f"跳空情境成交價：{format_price(plan['gap_execution'])} 元")

    c, d = st.columns(2)
    c.metric("滑價後預估虧損（含成本）", f"{plan['slip_loss']:,.2f} 元")
    d.metric("跳空情境預估虧損（含成本）", f"{plan['gap_loss']:,.2f} 元")

    if plan["gap_loss"] > plan["max_loss"]:
        st.warning(
            "跳空情境可能超出風險預算 "
            f"{plan['gap_loss'] - plan['max_loss']:,.2f} 元"
        )

    st.write(f"停損後預估資產：{plan['cash_after_stop']:,.2f} 元")
    st.write(f"達標後預估資產：{plan['cash_after_target']:,.2f} 元")

    if plan["profit_after"] < 0:
        st.warning("依這筆試算，扣完手續費和證交稅之後，目標價的結果仍是虧損。")
    elif plan["net_rr"] is None:
        pass
    elif plan["net_rr"] >= 3:
        st.success("依這筆試算，扣成本後的報酬除以風險達到 3 倍。")
    elif plan["net_rr"] >= 2:
        st.info("依這筆試算，扣成本後的報酬除以風險介於 2 到 3 倍。")
    else:
        st.warning("依這筆試算，扣成本後的報酬除以風險低於 2 倍。")

    render_scale_out(plan)
    render_liquidity(plan, avg_volume_lots)


# =========================
# 6. 資金管理輸入
# =========================

st.header("三、股票資金管理")
st.caption(
    "目標價會用報酬倍數算出來：買進價 +（買進價 − 停損價）× R。"
    "這裡的股數單位是「股」，不是「張」（1 張 = 1000 股）。"
)

capital = st.number_input(
    "投資本金（元）",
    min_value=1.0,
    value=100000.0,
    step=1000.0,
)

risk_pct = st.number_input(
    "單筆最大容許虧損（%）",
    min_value=0.1,
    max_value=100.0,
    value=2.0,
    step=0.1,
)

entry = st.number_input(
    "預計買進價格",
    min_value=0.01,
    value=round(latest_price, 2),
    step=0.01,
    key=f"entry_{symbol}",
)

# 停損價用 session_state，下面的 ATR 按鈕才能在畫面前把它改掉。
# 同一個代號只會在第一次給預設值（大約是現價的 95%）。
stop_key = f"stop_{symbol}"
if stop_key not in st.session_state:
    default_stop = round(float(latest_price) * 0.95, 2)
    if default_stop < 0.01:
        default_stop = 0.01
    st.session_state[stop_key] = default_stop

stop = st.number_input(
    "預計停損價格",
    min_value=0.01,
    step=0.01,
    key=stop_key,
)

# 不設下限，這樣填 0 或負數時，才能用中文提醒，而不是直接當掉。
r_multiple = st.number_input(
    "報酬倍數 R",
    value=3.0,
    step=0.5,
    help="目標價 = 買進價 +（買進價 − 停損價）× R。填 3 代表賺的價差是風險的 3 倍。",
)

# 不設 value 的預設數字，留白代表「這次不看壓力」。
resistance = st.number_input(
    "第一壓力價（元，可以不填）",
    step=0.01,
    value=None,
    help="最近的上方壓力。不填就略過。有填的話，會拿它和計畫的 R 比較。",
)


# =========================
# 7. 交易成本設定
# =========================

st.header("四、交易成本與風險設定")

# 名單裡這幾個是 ETF。其他代號預設當股票，不對還是可以自己改。
etf_codes = {"0050", "00662", "00626"}
product_default = "ETF" if code.split(".")[0] in etf_codes else "股票"

product = st.radio(
    "商品種類",
    ["股票", "ETF"],
    index=0 if product_default == "股票" else 1,
    horizontal=True,
    key=f"product_{symbol}",
    help="股票賣出證交稅 0.3%，ETF 賣出證交稅 0.1%。買進都不收證交稅。",
)

discount_zhe = st.number_input(
    "手續費折扣（折）",
    value=10.0,
    step=0.1,
    help="10 代表不打折，6 代表六折。請填 6，不要填 60 或 0.6。填 0 代表這次試算不收手續費。",
)

st.caption(fee_preview_text(product, discount_zhe))

min_fee = st.number_input(
    "每筆最低手續費（依券商設定）",
    min_value=0.0,
    value=20.0,
    step=1.0,
    help="沒有最低收費就填 0。常見是 1 元或 20 元。",
)

slippage_pct = st.number_input(
    "停損滑價假設（%）",
    min_value=0.0,
    max_value=50.0,
    value=0.5,
    step=0.1,
)

gap_pct = st.number_input(
    "額外跳空下跌假設（%）",
    min_value=0.0,
    max_value=90.0,
    value=3.0,
    step=0.5,
)

st.subheader("ATR 試算停損（可以不填）")
st.caption(
    "ATR 是平均真實波幅，單位是元。"
    "ATR 試算停損 = 買進價 − 倍數 × ATR。常見倍數是 2。"
    "按下按鈕後，上面的「預計停損價格」會改成這個試算價。"
)
atr_value = st.number_input(
    "ATR（元，可以不填）",
    step=0.01,
    value=None,
)
atr_multiplier = st.number_input(
    "ATR 倍數",
    value=2.0,
    step=0.5,
    help="ATR 試算停損 = 買進價 − 倍數 × ATR。",
)
atr_price, atr_message = atr_stop_price(entry, atr_value, atr_multiplier, product)
st.caption(atr_message)
if atr_price is not None:
    if st.button(
        "把 ATR 試算價填進停損欄",
        key=f"apply_atr_{symbol}",
        on_click=apply_saved_stop,
        args=(stop_key, atr_price),
    ):
        st.caption("已把 ATR 試算價填進上面的停損欄。")

avg_volume_lots = st.number_input(
    "日均量（張，可以不填）",
    step=1.0,
    value=None,
    help="1 張 = 1000 股。用來檢查計畫股數會不會超過日均量的 1%。",
)


# =========================
# 8. 計算交易計畫
# =========================

if st.button(
    "開始計算交易計畫",
    type="primary",
    width="stretch",
):
    try:
        error = check_inputs(
            capital,
            risk_pct,
            entry,
            stop,
            r_multiple,
            discount_zhe,
            min_fee,
            slippage_pct,
            gap_pct,
            product,
        )
        if error:
            st.error(error)
        else:
            plan = build_plan(
                capital,
                risk_pct,
                entry,
                stop,
                r_multiple,
                product,
                discount_zhe,
                min_fee,
                slippage_pct,
                gap_pct,
            )
            if plan.get("error"):
                st.error(plan["error"])
            else:
                st.session_state["last_plan"] = plan
                render_plan(plan, resistance, avg_volume_lots)
    except Exception:
        # 真正的錯誤印在終端機，畫面上只留學習者看得懂的說明。
        import traceback

        traceback.print_exc()
        st.error(
            "這些數字沒辦法計算。請改成合理的正數再試一次："
            "停損價要低於買進價，報酬倍數要大於 0，"
            "單筆虧損要在 0% 到 100% 之間。"
        )

st.divider()

# =========================
# 9. 手上部位的總風險
# =========================

st.caption("第五段的計算結果會出現在「開始計算交易計畫」下面。下面這兩段可以隨時使用。")

st.header("六、手上部位的總風險")
st.caption(
    "把每一筆還沒賣的部位，停損時會虧的錢加總，再除以本金。"
    "超過 6% 就代表同時去停損時，本金會少掉太多。"
)

if "open_positions" not in st.session_state:
    st.session_state.open_positions = []

with st.form("add_open_position", clear_on_submit=True):
    position_name = st.text_input("部位名稱", placeholder="例如 0050")
    position_risk = st.number_input(
        "這筆停損會虧的金額（元）",
        min_value=0.0,
        value=0.0,
        step=100.0,
    )
    add_position = st.form_submit_button("加入部位")

if add_position:
    if not str(position_name).strip():
        st.error("請填部位名稱，例如股票代號。")
    elif position_risk <= 0:
        st.error("風險金額要大於 0。這是停損時會虧掉的錢。")
    else:
        st.session_state.open_positions.append(
            {
                "name": str(position_name).strip(),
                "risk": round(float(position_risk), 2),
            }
        )
        st.rerun()

include_this_plan = st.checkbox(
    "把剛剛算出的這一筆也算進去",
    value=True,
)
last_plan = st.session_state.get("last_plan")
plan_risk = 0.0
if include_this_plan and last_plan and last_plan.get("shares", 0) > 0:
    plan_risk = float(last_plan.get("loss_after") or 0.0)
elif include_this_plan:
    st.caption("還沒有算出一筆有效的計畫，所以這一筆先用 0 元。")

heat_rows = []
heat_risks = []
if plan_risk > 0:
    heat_rows.append(("這一筆計畫", plan_risk))
    heat_risks.append(plan_risk)
for item in st.session_state.open_positions:
    heat_rows.append((item["name"], item["risk"]))
    heat_risks.append(item["risk"])

capital_for_heat = _as_float(capital)
if capital_for_heat is None or capital_for_heat <= 0:
    heat = {"total": round(sum(heat_risks), 2), "pct": None, "warn": False}
else:
    heat = portfolio_heat(capital_for_heat, heat_risks)
if heat_rows:
    table_rows = [
        (name, f"{risk:,.2f}")
        for name, risk in heat_rows
    ]
    table_rows.append(("合計", f"{heat['total']:,.2f}"))
    st.dataframe(
        pd.DataFrame(table_rows, columns=["部位", "停損風險（元）"]),
        hide_index=True,
        width="stretch",
    )
    if heat["pct"] is None:
        st.error("本金要大於 0，才算得出風險百分比。")
    else:
        st.metric("總風險占本金", f"{heat['pct']:.2f}%")
        if heat["warn"]:
            st.warning(
                f"目前總風險 {heat['pct']:.2f}%，超過 6%。"
                "依你填的部位，總風險超過本金的 6%。"
            )
        else:
            st.success(f"總風險 {heat['pct']:.2f}%，還沒有超過 6%。")
else:
    st.caption("還沒有部位。可以自己加入，或先按上面的計算再勾選這一筆。")

if st.session_state.open_positions:
    delete_index = st.selectbox(
        "選擇要刪除的部位",
        range(len(st.session_state.open_positions)),
        format_func=lambda index: (
            f"{index + 1}. {st.session_state.open_positions[index]['name']} "
            f"（{st.session_state.open_positions[index]['risk']:,.2f} 元）"
        ),
    )
    if st.button("刪除選取的部位"):
        st.session_state.open_positions.pop(delete_index)
        st.rerun()

st.divider()

# =========================
# 10. 交易紀錄與期望值
# =========================

st.header("七、交易紀錄與期望值")
st.caption(
    "期望值只描述你輸入的這些紀錄：勝率 × 平均賺的 R − 敗率 × 平均賠的 R。"
    "大於 0 表示這份紀錄的平均結果是正的，不代表以後也會賺。"
)
st.caption(
    "每一筆的損益會用上面現在的手續費、證交稅和最低手續費重算。"
    "這裡不收集個人資料。紀錄只留在這次瀏覽器工作階段，"
    "重新整理後會消失，所以可以自己下載 CSV，下次再上傳。"
)

if "journal" not in st.session_state:
    st.session_state.journal = []

discount_number = _as_float(discount_zhe)
if discount_number is None or discount_number < 0 or discount_number > 10:
    journal_fee_rate = STANDARD_FEE_RATE
else:
    journal_fee_rate = STANDARD_FEE_RATE * (discount_number / 10)
journal_tax_rate = TAX_RATE_BY_PRODUCT.get(product, TAX_RATE_BY_PRODUCT["股票"])
journal_min_fee = float(min_fee) if _as_float(min_fee) is not None else 0.0

with st.form("add_journal_trade", clear_on_submit=True):
    trade_date = st.date_input("交易日期", value=date.today())
    trade_stock = st.text_input("股票代號或名稱", placeholder="例如 0050")
    trade_entry = st.number_input("實際買進價", min_value=0.0, value=0.0, step=0.01)
    trade_stop = st.number_input("當初停損價", min_value=0.0, value=0.0, step=0.01)
    trade_exit = st.number_input("實際賣出價", min_value=0.0, value=0.0, step=0.01)
    trade_shares = st.number_input("股數", min_value=0, value=0, step=1)
    add_trade = st.form_submit_button("加入這筆交易")

if add_trade:
    try:
        if not str(trade_stock).strip():
            st.error("請填股票代號或名稱。")
        elif trade_entry <= 0 or trade_stop <= 0 or trade_exit <= 0 or trade_shares < 1:
            st.error("買進價、停損價、賣出價和股數都要大於 0。")
        elif trade_stop >= trade_entry:
            st.error("當初停損價必須低於實際買進價，才算得出 R。")
        else:
            # 紀錄裡的價格也對齊升降單位，之後算出的 R 才跟下單價一致。
            entry_px = round_to_tick(trade_entry, product, "nearest")
            stop_px = round_to_tick(trade_stop, product, "nearest")
            exit_px = round_to_tick(trade_exit, product, "nearest")
            if (
                entry_px is None
                or stop_px is None
                or exit_px is None
                or stop_px >= entry_px
            ):
                st.error("對齊升降單位之後，停損價沒有低於買進價。請把停損再放低。")
            else:
                st.session_state.journal.append(
                    {
                        "date": trade_date.isoformat(),
                        "stock": str(trade_stock).strip(),
                        "entry": entry_px,
                        "stop": stop_px,
                        "exit": exit_px,
                        "shares": int(trade_shares),
                    }
                )
                st.rerun()
    except Exception:
        st.error("這筆交易沒辦法加入。請檢查日期和數字。")

scored_trades = []
for item in st.session_state.journal:
    try:
        scored = score_trade(
            item["entry"],
            item["stop"],
            item["exit"],
            item["shares"],
            journal_fee_rate,
            journal_tax_rate,
            journal_min_fee,
        )
        scored_trades.append({**item, **scored})
    except Exception:
        continue

if scored_trades:
    display_rows = []
    for item in scored_trades:
        r_text = "—" if item["r"] is None else f"{item['r']:.2f}"
        display_rows.append(
            {
                "日期": item["date"],
                "股票": item["stock"],
                "買進價": item["entry"],
                "停損價": item["stop"],
                "賣出價": item["exit"],
                "股數": item["shares"],
                "損益（元，含成本）": item["net"],
                "R倍數（含成本）": r_text,
            }
        )
    st.dataframe(pd.DataFrame(display_rows), hide_index=True, width="stretch")

    summary = summarize_journal(scored_trades)
    if summary:
        c1, c2, c3 = st.columns(3)
        c1.metric("筆數", f"{summary['total']}")
        c2.metric("勝率", f"{summary['win_rate'] * 100:.1f}%")
        c3.metric("敗率", f"{summary['loss_rate'] * 100:.1f}%")
        c1.metric("平均賺的 R", f"{summary['avg_win_r']:.2f}")
        c2.metric("平均賠的 R", f"{summary['avg_loss_r']:.2f}")
        c3.metric("期望值（R）", f"{summary['expectancy_r']:.2f}")
        st.metric("期望值（元）", f"{summary['expectancy_yuan']:,.2f} 元")
        if summary["scratches"]:
            st.caption(f"其中 {summary['scratches']} 筆損益是 0，不算勝也不算敗。")
        if summary["expectancy_r"] > 0:
            st.success("依目前這幾筆紀錄，期望值是正的。這只描述這份紀錄，樣本很少時更不能外推。")
        elif summary["expectancy_r"] < 0:
            st.warning("依目前這幾筆紀錄，期望值是負的。這只描述這份紀錄。")
        else:
            st.info("依目前這幾筆紀錄，期望值是 0。")

    csv_rows = journal_rows_for_csv(
        st.session_state.journal,
        journal_fee_rate,
        journal_tax_rate,
        journal_min_fee,
    )
    st.download_button(
        "下載交易紀錄 CSV",
        data=journal_to_csv_bytes(csv_rows),
        file_name="交易紀錄.csv",
        mime="text/csv",
    )

    delete_trade = st.selectbox(
        "選擇要刪除的交易",
        range(len(st.session_state.journal)),
        format_func=lambda index: (
            f"{index + 1}. {st.session_state.journal[index]['date']} "
            f"{st.session_state.journal[index]['stock']}"
        ),
    )
    col_delete, col_clear = st.columns(2)
    if col_delete.button("刪除選取的交易"):
        st.session_state.journal.pop(delete_trade)
        st.rerun()
    if col_clear.button("清空全部紀錄"):
        st.session_state.journal = []
        st.rerun()
else:
    st.caption("還沒有交易。上面填一筆已經賣出的交易，就會看到 R 和期望值。")

uploaded_journal = st.file_uploader("上傳之前下載的 CSV", type=["csv"])
if uploaded_journal is not None and st.button("把 CSV 加進紀錄"):
    try:
        file_token = f"{uploaded_journal.name}:{uploaded_journal.size}"
        if st.session_state.get("last_csv_token") == file_token:
            st.info("這個檔案剛剛已經加過了。若要再加一次，請先改檔名或重新下載。")
        else:
            loaded, skipped = parse_journal_csv(uploaded_journal.getvalue())
            if not loaded:
                st.error(
                    "沒有讀到任何一筆完整的交易。"
                    "請確認欄位有日期、股票、買進價、停損價、賣出價、股數。"
                )
            else:
                st.session_state.journal.extend(loaded)
                st.session_state["last_csv_token"] = file_token
                if skipped:
                    st.warning(f"已加入 {len(loaded)} 筆，略過 {skipped} 筆格式不對的資料。")
                else:
                    st.success(f"已加入 {len(loaded)} 筆。")
                st.rerun()
    except Exception:
        st.error("這個 CSV 讀取失敗。請用本頁下載的檔案再試一次。")

st.divider()

st.caption("教育用途，非投資建議。")
st.caption(
    "行情來自第三方 Yahoo Finance（程式用 yfinance 讀取），可能延遲或錯誤。"
    "本工具不收集、也不儲存個人資料；交易紀錄只留在這次瀏覽器工作階段。"
)
st.caption(
    "手續費預設為法定上限 0.1425%，再乘上你填的折扣；"
    "證交稅股票 0.3%、ETF 0.1%，只在賣出時收取。"
    "股價會對齊台灣升降單位。實際費用可能四捨五入成整數元，"
    "成交價也可能和試算不同。"
)
