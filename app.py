import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import math
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="股票資金管理 V3.2",
    page_icon="📈",
    layout="wide"
)

st.title("📈 股票資金管理 V3.2")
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
    value="2330"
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
    "資料來源：Yahoo Finance。行情可能延遲，"
    "當期K線可能尚未收盤。"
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
# =========================

# 台灣券商手續費上限：買進收一次、賣出再收一次。
STANDARD_FEE_RATE = 0.001425

# 證交稅只在賣出時收。股票 0.3%，ETF 0.1%。
TAX_RATE_BY_PRODUCT = {
    "股票": 0.003,
    "ETF": 0.001,
}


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
    headline = "風險太大或本金不足，建議不要進場"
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
    entry = float(entry)
    stop = float(stop)
    r_multiple = float(r_multiple)
    min_fee = float(min_fee)

    # 10 折 = 不打折 = 乘上 1；6 折 = 乘上 0.6。
    fee_rate = STANDARD_FEE_RATE * (float(discount_zhe) / 10)
    tax_rate = TAX_RATE_BY_PRODUCT[product]

    # 價格先四捨五入，避免 38.5 - 35.85 變成 2.649999。
    risk_per_share = round(entry - stop, 4)
    reward_per_share = round(risk_per_share * r_multiple, 4)
    target = round(entry + reward_per_share, 4)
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

    # 滑價和跳空只做情境，不回頭改建議股數。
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
        ("建議股數", share_how, f"{plan['shares']:,} 股"),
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


def render_plan(plan):
    """把計算結果畫到畫面上。"""
    st.header("五、交易計算結果")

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
        "建議股數 = 風險股數和本金股數取較小值。"
        "風險股數只看買進價和停損價的價差，先不扣手續費；"
        "本金股數會把買進手續費算進去，避免買了股票卻付不起手續費。"
    )
    st.dataframe(
        formula_table(plan),
        hide_index=True,
        width="stretch",
    )

    if plan["shares"] <= 0:
        st.caption("建議股數是 0，所以不再往下試算投入金額和損益。")
        return

    if plan["shares_by_risk"] < plan["shares_by_capital"]:
        st.write("這次風險預算先到上限，建議股數等於風險股數。")
    elif plan["shares_by_capital"] < plan["shares_by_risk"]:
        st.write("這次本金先不夠（已含買進手續費），建議股數等於本金股數。")
    else:
        st.write("風險股數和本金股數相同。")

    a, b = st.columns(2)

    a.metric("建議股數（試算）", f"{plan['shares']:,} 股")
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
            "會超過風險預算。若你希望連成本都控在預算內，就要再少買一點。"
            "上面的建議股數仍依照價差計算，沒有偷偷改掉。"
        )

    st.subheader("跳空風險模擬")
    st.caption(
        "滑價和跳空只是更差的成交價情境，不會改變上面的建議股數。"
        "建議股數仍然用你填的停損價來算。"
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
        st.warning("扣完手續費和證交稅之後，就算漲到目標價仍然虧損。")
    elif plan["net_rr"] is None:
        pass
    elif plan["net_rr"] >= 3:
        st.success("淨報酬／風險達到 3 倍試算條件")
    elif plan["net_rr"] >= 2:
        st.info("淨報酬／風險介於 2 至 3 倍")
    else:
        st.warning("淨報酬／風險低於 2 倍")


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

stop = st.number_input(
    "預計停損價格",
    min_value=0.01,
    value=round(latest_price * 0.95, 2),
    step=0.01,
    key=f"stop_{symbol}",
)

# 不設下限，這樣填 0 或負數時，才能用中文提醒，而不是直接當掉。
r_multiple = st.number_input(
    "報酬倍數 R",
    value=3.0,
    step=0.5,
    help="目標價 = 買進價 +（買進價 − 停損價）× R。填 3 代表賺的價差是風險的 3 倍。",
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
            render_plan(plan)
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

st.caption(
    "本系統為財務金融與 Python 學習用途，不構成投資建議。"
    "手續費預設為法定上限 0.1425%，再乘上你填的折扣；"
    "證交稅股票 0.3%、ETF 0.1%，只在賣出時收取。"
    "實際費用可能四捨五入成整數元，成交價也可能和試算不同。"
)
