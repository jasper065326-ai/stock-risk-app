
import streamlit as st
from decimal import Decimal

st.set_page_config(
    page_title="股票資金管理",
    page_icon="📈",
    layout="centered"
)

st.title("📈 股票資金管理 APP")
st.caption("Finance Python V3.1")

st.subheader("一、交易設定")

stock = st.text_input("股票名稱或代號", "訊達 6140")

capital = st.number_input(
    "投資本金（元）",
    min_value=1.0,
    value=10000.0
)

entry = st.number_input(
    "買進價格（元）",
    min_value=0.01,
    value=38.50,
    step=0.05
)

stop = st.number_input(
    "停損價格（元）",
    min_value=0.01,
    value=35.85,
    step=0.05
)

risk_percent = st.slider(
    "最大虧損比例（%）",
    0.5, 5.0, 2.0, 0.5
)

rr = st.selectbox(
    "風險報酬倍數",
    [1, 2, 3, 4, 5],
    index=2
)

if st.button("開始計算", type="primary"):

    capital = Decimal(str(capital))
    entry = Decimal(str(entry))
    stop = Decimal(str(stop))
    risk_percent = Decimal(str(risk_percent))
    rr = Decimal(str(rr))

    if entry <= stop:
        st.error("停損價格必須低於買進價格！")

    else:
        risk = entry - stop
        reward = risk * rr
        target = entry + reward

        max_loss = capital * risk_percent / 100

        shares = min(
            int(max_loss / risk),
            int(capital / entry)
        )

        investment = shares * entry
        actual_loss = shares * risk
        profit = shares * reward
        cash = capital - investment
        usage = investment / capital * 100

        st.divider()
        st.subheader(f"二、{stock} 分析結果")

        st.metric("可買進股數", f"{shares} 股")
        st.metric("買進總金額", f"{investment:,.2f} 元")

        col1, col2 = st.columns(2)

        col1.metric("每股風險", f"{risk:.2f} 元")
        col2.metric("每股報酬", f"{reward:.2f} 元")

        col1.metric("最大容許虧損", f"{max_loss:.2f} 元")
        col2.metric("理論目標價格", f"{target:.2f} 元")

        st.write(f"風險報酬比：1:{rr}")

        st.subheader("三、風險與報酬")

        st.error(f"停損預估虧損：-{actual_loss:,.2f} 元")
        st.success(f"達標潛在獲利：+{profit:,.2f} 元")

        st.subheader("四、資金配置")

        st.metric("剩餘現金", f"{cash:,.2f} 元")
        st.write(f"資金使用率：{usage:.2f}%")

        st.progress(float(usage / 100))

        st.bar_chart({
            "項目": ["股票投入", "剩餘現金"],
            "金額": [float(investment), float(cash)]
        }, x="項目", y="金額")

        st.subheader("五、交易後資產試算")

        st.write(f"停損後資產：{capital - actual_loss:,.2f} 元")
        st.write(f"達標後資產：{capital + profit:,.2f} 元")

        st.warning("未包含手續費、證交稅、滑價及跳空風險。理論目標價並非股價預測。")
