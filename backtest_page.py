"""量化回測頁面（Streamlit）。引擎在 backtest_engine.py。"""

from __future__ import annotations

import datetime as _dt
import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots

import backtest_engine as bt

# 圖表顏色：三條比較線用固定順序的色票；K 線沿用台股紅漲綠跌
C_STRAT, C_HOLD, C_BENCH = "#257de0", "#f47230", "#00b894"
C_UP, C_DOWN = "#d32f2f", "#2e7d32"
GRID = "#e7e7e7"


# =========================
# 資料
# =========================

def _candidates(code: str):
    code = code.strip().upper()
    if not code:
        return []
    if "." in code or code.startswith("^") or "-" in code:
        return [code]
    if code[:4].isdigit():  # 2330、00878、00632R
        return [code + ".TW", code + ".TWO"]
    return [code]


@st.cache_data(ttl=3600, show_spinner=False)
def load_prices(code: str, start: _dt.date, end: _dt.date):
    """還原除權息後的日 K（Yahoo Finance）。回傳 (代號, DataFrame)。"""
    for sym in _candidates(code):
        try:
            df = yf.Ticker(sym).history(start=start, end=end + _dt.timedelta(days=1),
                                        interval="1d", auto_adjust=True)
        except Exception:  # noqa: BLE001
            continue
        if df is None or df.empty:
            continue
        df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        df = df[df["Volume"].fillna(0) > 0] if (df["Volume"] > 0).mean() > 0.5 else df
        if getattr(df.index, "tz", None) is not None:
            df.index = df.index.tz_localize(None)
        df.index = df.index.normalize()
        if len(df) >= 30:
            return sym, df
    return None, pd.DataFrame()


def _market_of(sym: str) -> str:
    return "TW" if sym.endswith((".TW", ".TWO")) else "US"


def _secret(name):
    try:
        return st.secrets.get(name)
    except Exception:  # noqa: BLE001
        return None


def custom_code_allowed(user_email):
    """自訂程式碼會在伺服器上執行，雲端只開放給白名單帳號；本機一律可用。"""
    on_cloud = str(Path(__file__).resolve()).startswith("/mount/src")
    if not on_cloud:
        return True, ""
    allow = _secret("BACKTEST_CODE_USERS") or []
    if isinstance(allow, str):
        allow = [x.strip() for x in allow.split(",")]
    allow = {str(x).strip().lower() for x in allow if str(x).strip()}
    if user_email and user_email.lower() in allow:
        return True, ""
    if not user_email:
        return False, "自訂 Python 策略會在伺服器上執行程式碼，請先登入，且帳號需在站長白名單內。"
    return False, "這個帳號沒有自訂程式碼權限。站長可在 Streamlit Secrets 設定 BACKTEST_CODE_USERS。"


# =========================
# 格式
# =========================

def _pct(x, digits=1, sign=True):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    return f"{x * 100:+.{digits}f}%" if sign else f"{x * 100:.{digits}f}%"


def _num(x, digits=2):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    return f"{x:,.{digits}f}"


def _money(x, cur):
    return f"{cur} {x:,.0f}"


# =========================
# 圖表
# =========================

def _base_layout(fig, height, title=None):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=40 if title else 16, b=8),
        title=dict(text=title, font=dict(size=15)) if title else None,
        plot_bgcolor="white", paper_bgcolor="white", hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0),
        dragmode="pan",
    )
    fig.update_xaxes(showgrid=False, linecolor="#c2c2c2")
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def equity_chart(res, hold, bench, bench_name, capital):
    fig = go.Figure()
    lines = [(res["equity"], "策略", C_STRAT, 2.5)]
    if hold is not None:
        lines.append((hold["equity"], "買進持有", C_HOLD, 1.8))
    if bench is not None and len(bench):
        b = bench.reindex(res["equity"].index).ffill().dropna()
        if len(b):
            lines.append((b / b.iloc[0] * capital, f"基準 {bench_name}", C_BENCH, 1.8))
    for s, name, color, w in lines:
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines",
                                 line=dict(color=color, width=w),
                                 hovertemplate="%{y:,.0f}"))
    return _base_layout(fig, 340)


def drawdown_chart(res, hold):
    fig = go.Figure()
    dd = bt.drawdown(res["equity"]) * 100
    fig.add_trace(go.Scatter(x=dd.index, y=dd.values, name="策略", fill="tozeroy", mode="lines",
                             line=dict(color=C_STRAT, width=1.5), fillcolor="rgba(37,125,224,0.18)",
                             hovertemplate="%{y:.1f}%"))
    if hold is not None:
        hd = bt.drawdown(hold["equity"]) * 100
        fig.add_trace(go.Scatter(x=hd.index, y=hd.values, name="買進持有", mode="lines",
                                 line=dict(color=C_HOLD, width=1.2, dash="dot"),
                                 hovertemplate="%{y:.1f}%"))
    fig.update_yaxes(ticksuffix="%")
    return _base_layout(fig, 230)


def price_chart(df, res, overlays):
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.78, 0.22])
    fig.add_trace(go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"],
                                 close=df["Close"], name="K線",
                                 increasing_line_color=C_UP, decreasing_line_color=C_DOWN,
                                 increasing_fillcolor=C_UP, decreasing_fillcolor=C_DOWN), row=1, col=1)
    palette = ["#6a4ce2", "#f2a600", "#00b894", "#ee7fac", "#008a17"]
    for j, (name, s) in enumerate(overlays.items()):
        s = s.reindex(df.index)
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines",
                                 line=dict(width=1.3, color=palette[j % len(palette)])), row=1, col=1)
    orders = res["orders"]
    if len(orders):
        buys = orders[orders["動作"] == "買進"]
        sells = orders[orders["動作"] == "賣出"]
        lows = df["Low"].reindex(buys["日期"]).values
        highs = df["High"].reindex(sells["日期"]).values
        fig.add_trace(go.Scatter(
            x=buys["日期"], y=lows * 0.97, mode="markers", name="買進",
            marker=dict(symbol="triangle-up", size=11, color=C_UP, line=dict(color="white", width=1.5)),
            customdata=np.array(list(zip(buys["價格"], buys["股數"])), dtype=object),
            hovertemplate="買進 %{customdata[0]:,.2f}<br>%{customdata[1]:,.0f} 股<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=sells["日期"], y=highs * 1.03, mode="markers", name="賣出",
            marker=dict(symbol="triangle-down", size=11, color=C_DOWN, line=dict(color="white", width=1.5)),
            customdata=np.array(list(zip(sells["價格"], sells["股數"], sells["原因"])), dtype=object),
            hovertemplate="賣出 %{customdata[0]:,.2f}<br>%{customdata[1]:,.0f} 股・%{customdata[2]}<extra></extra>"),
            row=1, col=1)
    pos = res["position"] * 100
    fig.add_trace(go.Scatter(x=pos.index, y=pos.values, name="持股比例", mode="lines", fill="tozeroy",
                             line=dict(color=C_STRAT, width=1, shape="hv"), fillcolor="rgba(37,125,224,0.2)",
                             hovertemplate="%{y:.0f}%", showlegend=False), row=2, col=1)
    fig.update_yaxes(ticksuffix="%", range=[0, 105], row=2, col=1, title_text="持股", title_font=dict(size=11))
    fig.update_xaxes(rangeslider_visible=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    _base_layout(fig, 540)
    fig.update_layout(hovermode="x")
    return fig


def monthly_heatmap(table):
    months = [c for c in table.columns if c != "全年"]
    z = table[months].values
    text = [[("" if not np.isfinite(v) else f"{v:+.1f}") for v in row] for row in z]
    lim = np.nanmax(np.abs(z)) if np.isfinite(z).any() else 1
    fig = go.Figure(go.Heatmap(
        z=z, x=months, y=[str(y) for y in table.index], text=text, texttemplate="%{text}",
        textfont=dict(size=11), zmid=0, zmin=-lim, zmax=lim, xgap=2, ygap=2,
        colorscale=[[0, C_DOWN], [0.5, "#efefef"], [1, C_UP]], showscale=False,
        hovertemplate="%{y} %{x}：%{z:+.2f}%<extra></extra>"))
    fig.update_yaxes(autorange="reversed", type="category")
    _base_layout(fig, 40 + 34 * len(table))
    fig.update_layout(hovermode="closest")
    return fig


# =========================
# 結果區
# =========================

def _overlays_for(name, params, df):
    c = df["Close"]
    if name == "均線交叉":
        return {f"MA{params['fast']}": bt.sma(c, params["fast"]), f"MA{params['slow']}": bt.sma(c, params["slow"])}
    if name == "EMA 交叉":
        return {f"EMA{params['fast']}": bt.ema(c, params["fast"]), f"EMA{params['slow']}": bt.ema(c, params["slow"])}
    if name == "布林通道回歸":
        up, mid, lo = bt.bollinger(c, params["period"], params["k"])
        return {"上軌": up, "中軌": mid, "下軌": lo}
    if name == "唐奇安突破（海龜）":
        return {f"{params['entry']}日高": df["High"].rolling(params["entry"]).max().shift(1),
                f"{params['exit']}日低": df["Low"].rolling(params["exit"]).min().shift(1)}
    return {}


def show_results(pack):
    res, hold, bench = pack["res"], pack["hold"], pack["bench"]
    cur = "NT$" if pack["market"] == "TW" else "US$"
    capital = pack["capital"]
    m = bt.compute_metrics(res, bench, rf=pack["rf"])
    mh = bt.compute_metrics(hold, bench, rf=pack["rf"]) if hold is not None else None

    st.subheader(f"回測結果：{pack['title']}")
    st.caption(f"{pack['symbol']}｜{res['equity'].index[0]:%Y-%m-%d} 至 {res['equity'].index[-1]:%Y-%m-%d}"
               f"（{m['期間年數']:.1f} 年）｜初始資金 {_money(capital, cur)}")

    beat = mh is not None and m["期末資產"] > mh["期末資產"]
    r1 = st.columns(3)
    # 台股習慣紅漲綠跌，所以用 inverse（正數紅色）
    r1[0].metric("總報酬", _pct(m["總報酬"]),
                 f"{(m['總報酬'] - mh['總報酬']) * 100:+.1f} 個百分點" if mh else None,
                 delta_color="inverse", delta_description="相對買進持有" if mh else None)
    r1[1].metric("年化報酬", _pct(m["年化報酬"]))
    r1[2].metric("最大回撤", _pct(m["最大回撤"]))
    r2 = st.columns(3)
    r2[0].metric("夏普值", _num(m["夏普值"]))
    r2[1].metric("勝率", _pct(m["勝率"], 0, sign=False) if m["交易次數"] else "—")
    r2[2].metric("交易次數", f"{m['交易次數']}")

    if mh is not None:
        st.caption(f"同期買進持有：總報酬 {_pct(mh['總報酬'])}｜年化 {_pct(mh['年化報酬'])}｜"
                   f"最大回撤 {_pct(mh['最大回撤'])}｜夏普值 {_num(mh['夏普值'])}")
        if beat and m["最大回撤"] >= mh["最大回撤"]:
            st.success("這段期間策略賺得比買進持有多，回撤也比較小。")
        elif beat:
            st.info("策略賺得比買進持有多，但回撤比較大，要能承受得住。")
        elif m["最大回撤"] > mh["最大回撤"]:
            st.info("策略賺得比買進持有少，但回撤比較小，屬於用報酬換穩定。")
        else:
            st.warning("這段期間策略賺得比買進持有少、回撤也沒比較小：直接買進持有更好。")
    if m["交易次數"] < 30:
        st.caption(f"⚠️ 只有 {m['交易次數']} 筆交易，樣本太少，勝率與期望值的參考性有限。")

    st.markdown("**資產曲線**")
    st.plotly_chart(equity_chart(res, hold, bench, pack["bench_name"], capital), width="stretch",
                    config={"displaylogo": False})
    st.markdown("**回撤**（離前高跌了多少）")
    st.plotly_chart(drawdown_chart(res, hold), width="stretch", config={"displaylogo": False})
    overlays = dict(pack.get("overlays") or {})
    for k, s in (res.get("plots") or {}).items():
        overlays[k] = s
    st.markdown("**K 線與買賣點**（▲買進 ▼賣出，下方為持股比例）")
    st.plotly_chart(price_chart(pack["df"], res, overlays), width="stretch",
                    config={"displaylogo": False, "scrollZoom": True})

    table = bt.monthly_returns(res["equity"])
    st.markdown("**每月報酬（%）**　紅賺綠賠")
    st.plotly_chart(monthly_heatmap(table), width="stretch", config={"displaylogo": False})

    st.subheader("專業數據報表")
    rows = [
        ("期末資產", _money(m["期末資產"], cur), _money(mh["期末資產"], cur) if mh else "—"),
        ("總報酬", _pct(m["總報酬"]), _pct(mh["總報酬"]) if mh else "—"),
        ("年化報酬（CAGR）", _pct(m["年化報酬"]), _pct(mh["年化報酬"]) if mh else "—"),
        ("年化波動", _pct(m["年化波動"], sign=False), _pct(mh["年化波動"], sign=False) if mh else "—"),
        ("夏普值", _num(m["夏普值"]), _num(mh["夏普值"]) if mh else "—"),
        ("索提諾比率", _num(m["索提諾"]), _num(mh["索提諾"]) if mh else "—"),
        ("最大回撤", _pct(m["最大回撤"]), _pct(mh["最大回撤"]) if mh else "—"),
        ("最長回撤期間", f"{m['最長回撤天數']} 天", f"{mh['最長回撤天數']} 天" if mh else "—"),
        ("卡瑪比（年化／回撤）", _num(m["卡瑪比"]), _num(mh["卡瑪比"]) if mh else "—"),
        ("Alpha（年化，對基準）", _pct(m["Alpha"]), _pct(mh["Alpha"]) if mh else "—"),
        ("Beta（對基準）", _num(m["Beta"]), _num(mh["Beta"]) if mh else "—"),
        ("持倉時間比例", _pct(m["持倉時間比例"], 0, sign=False), _pct(mh["持倉時間比例"], 0, sign=False) if mh else "—"),
        ("交易次數", f"{m['交易次數']}", "1"),
        ("勝率", _pct(m["勝率"], 1, sign=False), "—"),
        ("平均獲利／平均虧損", f"{_num(m['平均獲利%'])}% / {_num(m['平均虧損%'])}%", "—"),
        ("獲利因子（總賺／總賠）", _num(m["獲利因子"]), "—"),
        ("每筆期望值", f"{_num(m['期望值%'])}%", "—"),
        ("平均持有天數", _num(m["平均持有天數"], 1), "—"),
        ("最大連續虧損筆數", f"{m['最大連續虧損']}", "—"),
        ("手續費＋證交稅", _money(m["手續費合計"] + m["證交稅合計"], cur),
         _money(mh["手續費合計"] + mh["證交稅合計"], cur) if mh else "—"),
        (f"基準 {pack['bench_name']} 總報酬／年化", f"{_pct(m['基準總報酬'])} / {_pct(m['基準年化'])}", ""),
    ]
    st.dataframe(pd.DataFrame(rows, columns=["指標", "策略", "買進持有"]), hide_index=True, width="stretch")

    with st.expander(f"交易紀錄（{len(res['trades'])} 筆）", expanded=False):
        if len(res["trades"]):
            t = res["trades"].copy()
            t["進場日"] = pd.to_datetime(t["進場日"]).dt.strftime("%Y-%m-%d")
            t["出場日"] = pd.to_datetime(t["出場日"]).dt.strftime("%Y-%m-%d")
            st.dataframe(t.round(2), hide_index=True, width="stretch")
            st.download_button("下載交易紀錄 CSV", t.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"回測交易_{pack['symbol']}.csv", mime="text/csv")
        else:
            st.write("這段期間沒有任何交易。")
    with st.expander(f"委託明細（{len(res['orders'])} 筆）", expanded=False):
        if len(res["orders"]):
            o = res["orders"].copy()
            o["日期"] = pd.to_datetime(o["日期"]).dt.strftime("%Y-%m-%d")
            st.dataframe(o.round(2), hide_index=True, width="stretch")
    with st.expander("每月報酬表", expanded=False):
        st.dataframe(table.round(2), width="stretch")
    if res.get("logs"):
        with st.expander(f"策略日誌（{len(res['logs'])} 行）", expanded=False):
            st.code("\n".join(res["logs"][-300:]), language=None)

    st.caption("回測假設：收盤產生訊號、隔日開盤成交；價格為 Yahoo Finance 還原除權息日 K，"
               "所以股息已算進報酬，但成本以還原價估算會略有誤差。停損停利以盤中高低價判斷，"
               "跳空時以開盤價成交；同一根 K 線同時碰到停損與停利時，保守假設先停損。"
               "只做多、不融資融券。歷史回測不代表未來績效，僅供研究，非投資建議。")


# =========================
# 主頁面
# =========================

def _strategy_param_inputs(name, prefix="bt_p"):
    spec = bt.STRATEGIES[name]
    params = {}
    if not spec["params"]:
        return params
    cols = st.columns(min(len(spec["params"]), 3))
    for j, (key, label, default, lo, hi, step) in enumerate(spec["params"]):
        wkey = f"{prefix}_{name}_{key}"
        isf = isinstance(default, float)
        st.session_state.setdefault(wkey, float(default) if isf else int(default))
        with cols[j % len(cols)]:
            if isf:
                params[key] = float(st.number_input(label, float(lo), float(hi), step=float(step),
                                                    key=wkey, format="%.1f"))
            else:
                params[key] = int(st.number_input(label, int(lo), int(hi), step=int(step), key=wkey))
    return params


def _apply_best(name, best: dict):
    for k, v in best.items():
        spec_default = dict((p[0], p[2]) for p in bt.STRATEGIES[name]["params"])[k]
        st.session_state[f"bt_p_{name}_{k}"] = float(v) if isinstance(spec_default, float) else int(v)
    st.session_state["bt_strategy"] = name
    st.session_state["bt_mode"] = "內建策略"
    st.session_state["bt_autorun"] = True


def _load_template():
    st.session_state["bt_code"] = bt.TEMPLATES[st.session_state["bt_template"]]


def render(user_email=None, default_code="2330"):
    st.header("量化回測實驗室")
    st.caption("內建策略、自訂 Python 策略、參數最佳化。收盤出訊號、隔日開盤成交，"
               "已算入手續費、證交稅與滑價。歷史回測僅供研究，非投資建議。")

    mode = st.radio("模式", ["內建策略", "自訂 Python", "參數最佳化"], horizontal=True, key="bt_mode",
                    label_visibility="collapsed")

    # ---- 共用設定 ----
    c1, c2 = st.columns([3, 2])
    code = c1.text_input("代號（台股如 2330、00878；美股如 AAPL、SPY）",
                         value=default_code, key="bt_code_sym")
    years = c2.selectbox("期間", ["1 年", "2 年", "3 年", "5 年", "10 年", "自訂"], index=3, key="bt_years")
    today = _dt.date.today()
    if years == "自訂":
        d1, d2 = st.columns(2)
        start = d1.date_input("開始", today - _dt.timedelta(days=365 * 5), key="bt_start",
                              min_value=_dt.date(1990, 1, 1), max_value=today)
        end = d2.date_input("結束", today, key="bt_end", min_value=_dt.date(1990, 1, 1), max_value=today)
    else:
        start, end = today - _dt.timedelta(days=int(365.25 * int(years.split()[0]))), today

    with st.expander("資金、成本、停損停利設定", expanded=False):
        a1, a2 = st.columns(2)
        capital = a1.number_input("初始資金", 10_000, 1_000_000_000, 1_000_000, 100_000, key="bt_capital")
        alloc = a2.slider("每次投入資金比例（%）", 10, 100, 100, 10, key="bt_alloc") / 100
        b1, b2 = st.columns(2)
        stop_loss = b1.number_input("停損（%，0 = 不設）", 0.0, 50.0, 0.0, 0.5, key="bt_sl") / 100
        take_profit = b2.number_input("停利（%，0 = 不設）", 0.0, 500.0, 0.0, 1.0, key="bt_tp") / 100
        st.markdown("**台股成本**")
        t1, t2, t3 = st.columns(3)
        discount = t1.number_input("手續費折數", 0.1, 1.0, 0.6, 0.05, key="bt_disc", help="6 折填 0.6")
        min_fee = t2.number_input("最低手續費", 0, 100, 20, 1, key="bt_minfee")
        lot = t3.radio("買賣單位", ["零股", "整張"], horizontal=True, key="bt_lot")
        st.markdown("**共用／美股**")
        u1, u2, u3 = st.columns(3)
        slip = u1.number_input("滑價（%）", 0.0, 2.0, 0.1, 0.05, key="bt_slip") / 100
        us_comm = u2.number_input("美股每筆佣金（US$）", 0.0, 50.0, 0.0, 0.5, key="bt_uscomm")
        rf = u3.number_input("無風險利率（%）", 0.0, 10.0, 1.5, 0.25, key="bt_rf",
                             help="計算夏普值用，台灣約 1.5%（定存）、美國約 4%") / 100
        bench_in = st.text_input("比較基準（留空自動：台股 0050、美股 SPY）", "", key="bt_bench")

    def build_costs(sym):
        market = _market_of(sym)
        base = sym.split(".")[0]
        if market == "US":
            return bt.CostModel(market="US", us_commission=us_comm, slippage=slip, tax_rate=0.0, min_fee=0.0)
        return bt.CostModel(market="TW", fee_discount=discount, min_fee=float(min_fee),
                            tax_rate=0.001 if base.startswith("00") else 0.003, slippage=slip,
                            lot_size=1000 if lot == "整張" else 1)

    def get_data():
        if start >= end:
            st.error("開始日期要早於結束日期。")
            return None
        with st.spinner("下載歷史資料…"):
            sym, df = load_prices(code, start, end)
        if sym is None:
            st.error(f"抓不到 {code} 的歷史資料：請確認代號，或稍後再試（資料來源 Yahoo Finance）。")
            return None
        market = _market_of(sym)
        bname = bench_in.strip().upper() or ("0050" if market == "TW" else "SPY")
        bsym, bdf = load_prices(bname, start, end) if bname != code.strip().upper() else (sym, df)
        bench = bdf["Close"] if bsym else None
        return sym, df, market, (bsym or bname), bench

    def finish(title, sym, df, market, bname, bench, res, overlays=None):
        costs = build_costs(sym)
        hold = bt.run_builtin(df, "買進持有", {}, capital=capital, costs=costs, alloc=1.0)
        st.session_state["bt_pack"] = dict(
            title=title, symbol=sym, df=bt._clean(df), market=market, bench_name=bname.replace(".TW", ""),
            bench=bench, res=res, hold=hold, capital=capital, rf=rf, overlays=overlays or {})

    kw_common = lambda sym: dict(capital=capital, costs=build_costs(sym), alloc=alloc,  # noqa: E731
                                 stop_loss=stop_loss, take_profit=take_profit)

    # ---- 內建策略 ----
    if mode == "內建策略":
        name = st.selectbox("策略", list(bt.STRATEGIES), key="bt_strategy")
        st.caption(bt.STRATEGIES[name]["desc"])
        params = _strategy_param_inputs(name)
        ok = bt.STRATEGIES[name]["valid"](params) if params else True
        if not ok:
            st.warning("參數不合理：短週期要小於長週期、低檔要小於高檔。")
        run = st.button("開始回測", type="primary", width="stretch", disabled=not ok, key="bt_run")
        if (run or st.session_state.pop("bt_autorun", False)) and ok:
            got = get_data()
            if got:
                sym, df, market, bname, bench = got
                res = bt.run_builtin(df, name, params, **kw_common(sym))
                ptxt = "／".join(f"{params[k]:g}" for k, *_ in bt.STRATEGIES[name]["params"])
                finish(f"{name} {ptxt}" if ptxt else name, sym, df, market, bname, bench, res,
                       _overlays_for(name, params, bt._clean(df)))

    # ---- 自訂 Python ----
    elif mode == "自訂 Python":
        allowed, why = custom_code_allowed(user_email)
        st.selectbox("從範本開始", list(bt.TEMPLATES), key="bt_template", on_change=_load_template)
        if "bt_code" not in st.session_state:
            st.session_state["bt_code"] = bt.TEMPLATES[st.session_state.get("bt_template") or list(bt.TEMPLATES)[0]]
        st.text_area("策略程式碼（Python）", key="bt_code", height=380)
        with st.expander("可以用的函式（API 說明）"):
            st.markdown(bt.API_DOC)
        if not allowed:
            st.info(why + "　你仍可以看範本與 API，或改用「內建策略」與「參數最佳化」。")
        run = st.button("執行策略", type="primary", width="stretch", disabled=not allowed, key="bt_run_code")
        if run and allowed:
            try:
                bt.validate_code(st.session_state["bt_code"])
            except bt.StrategyCodeError as e:
                st.error(f"程式碼檢查沒過：{e}")
            else:
                got = get_data()
                if got:
                    sym, df, market, bname, bench = got
                    try:
                        with st.spinner("執行策略中…"):
                            res = bt.run_custom_isolated(df, st.session_state["bt_code"], timeout=30,
                                                         **kw_common(sym))
                    except bt.StrategyCodeError as e:
                        st.error(f"策略執行失敗：{e}")
                    else:
                        finish("自訂策略", sym, df, market, bname, bench, res)

    # ---- 參數最佳化 ----
    else:
        names = [n for n in bt.STRATEGIES if bt.STRATEGIES[n]["params"]]
        name = st.selectbox("要最佳化的策略", names, key="bt_opt_strategy")
        spec = bt.STRATEGIES[name]
        labels = {k: lab for k, lab, *_ in spec["params"]}
        sweep = st.multiselect("要掃描的參數（最多 2 個）", list(labels), default=list(labels)[:2],
                               format_func=lambda k: labels[k], max_selections=2, key=f"bt_opt_keys_{name}")
        grid, base = {}, {}
        for key, label, default, lo, hi, step in spec["params"]:
            if key in sweep:
                g1, g2, g3 = st.columns(3)
                isf = isinstance(default, float)
                d_lo = max(lo, int(default * 0.5)) if not isf else max(lo, default - 0.5)
                d_hi = min(hi, int(default * 2)) if not isf else min(hi, default + 1.0)
                d_step = (step * 2 if isf else max(1, int(round((d_hi - d_lo) / 8))))
                cast = float if isf else int
                v_lo = g1.number_input(f"{label} 從", cast(lo), cast(hi), cast(d_lo), cast(step), key=f"bt_g_{name}_{key}_lo")
                v_hi = g2.number_input("到", cast(lo), cast(hi), cast(d_hi), cast(step), key=f"bt_g_{name}_{key}_hi")
                v_st = g3.number_input("間隔", cast(step), cast(hi), cast(d_step), cast(step), key=f"bt_g_{name}_{key}_st")
                vals = bt.frange(v_lo, v_hi, v_st)
                grid[key] = [cast(v) for v in vals]
            else:
                base[key] = default
        o1, o2 = st.columns(2)
        objective = o1.selectbox("目標", ["夏普值", "年化報酬", "報酬回撤比"], key="bt_obj")
        train_pct = o2.slider("訓練期比例（%）", 50, 90, 70, 5, key="bt_train",
                              help="前段用來挑參數，後段（測試期）沒參與挑選，用來檢查是不是過度擬合")
        n_combo = int(np.prod([len(v) for v in grid.values()])) if grid else 0
        st.caption(f"共 {n_combo} 組參數（上限 400）。")
        run = st.button("開始最佳化", type="primary", width="stretch",
                        disabled=not grid or n_combo > 400, key="bt_run_opt")
        if n_combo > 400:
            st.warning("組合太多，請加大間隔或縮小範圍。")
        if run and grid:
            got = get_data()
            if got:
                sym, df, *_ = got
                defaults = {k: d for k, _, d, *__ in spec["params"]}
                with st.spinner(f"跑 {n_combo} 組回測…"):
                    out, split = bt.optimize(df, name, {**defaults, **base}, grid, objective=objective,
                                             train_ratio=train_pct / 100, **kw_common(sym))
                st.session_state["bt_opt"] = dict(out=out, split=split, name=name, keys=list(grid),
                                                  objective=objective, symbol=sym, labels=labels)
        opt = st.session_state.get("bt_opt")
        if opt and opt["name"] == name and len(opt["out"]):
            _show_optimization(opt)
        elif opt and opt["name"] == name:
            st.info("沒有符合條件的參數組合。")

    pack = st.session_state.get("bt_pack")
    if pack and mode != "參數最佳化":
        st.divider()
        show_results(pack)


def _show_optimization(opt):
    out, keys, labels = opt["out"], opt["keys"], opt["labels"]
    obj_col = {"夏普值": "訓練_夏普值", "年化報酬": "訓練_年化報酬", "報酬回撤比": "訓練_報酬回撤比"}[opt["objective"]]
    st.subheader(f"最佳化結果：{opt['name']}（{opt['symbol']}）")
    if opt["split"] is not None:
        st.caption(f"訓練期到 {opt['split']:%Y-%m-%d} 為止，之後是測試期。依「訓練期{opt['objective']}」排序。")
    best = out.iloc[0]
    best_params = {k: best[k] for k in keys}
    btxt = "／".join(f"{best[k]:g}" for k in keys)
    m1, m2, m3 = st.columns(3)
    m1.metric("最佳參數", btxt, help="／".join(labels[k] for k in keys))
    m2.metric("訓練期夏普", _num(best["訓練_夏普值"]))
    if "測試_夏普值" in out:
        m3.metric("測試期夏普", _num(best["測試_夏普值"]),
                  f"{best['測試_夏普值'] - best['訓練_夏普值']:+.2f}" if math.isfinite(best["測試_夏普值"]) else None,
                  delta_color="off", delta_description="相對訓練期")
        tr, te = out["訓練_夏普值"], out["測試_夏普值"]
        valid = tr.notna() & te.notna()
        if valid.sum() >= 5:
            corr = tr[valid].corr(te[valid])
            if not math.isfinite(best["測試_夏普值"]) or best["測試_夏普值"] < 0:
                st.error("最佳參數在測試期表現轉負：很可能是過度擬合，不建議採用。")
            elif math.isfinite(corr) and corr < 0.2:
                st.warning(f"訓練期好的參數，測試期不一定好（相關係數 {corr:.2f}）。結果偏運氣，請保守看待。")
            else:
                st.success(f"訓練期與測試期表現方向一致（相關係數 {corr:.2f}），參數相對穩健。")

    if len(keys) == 2:
        k1, k2 = keys
        piv = out.pivot_table(index=k2, columns=k1, values=obj_col, aggfunc="first").sort_index()
        z = piv.values
        fig = go.Figure(go.Heatmap(
            z=z, x=[f"{v:g}" for v in piv.columns], y=[f"{v:g}" for v in piv.index],
            colorscale=[[0, "#f4f8fd"], [1, "#1458a8"]], xgap=2, ygap=2,
            text=[[("" if not np.isfinite(v) else f"{v:.2f}") for v in row] for row in z],
            texttemplate="%{text}" if z.size <= 120 else None, textfont=dict(size=10),
            colorbar=dict(thickness=10, title=dict(text=opt["objective"], side="right")),
            hovertemplate=f"{labels[k1]} %{{x}}<br>{labels[k2]} %{{y}}<br>{opt['objective']} %{{z:.3f}}<extra></extra>"))
        fig.update_xaxes(title_text=labels[k1], type="category")
        fig.update_yaxes(title_text=labels[k2], type="category")
        _base_layout(fig, 420, f"訓練期{opt['objective']}熱力圖（越深越好）")
        fig.update_layout(hovermode="closest")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
        st.caption("看的是一整片深色區，而不是單一最深的格子：周圍都好的參數比較不會是運氣。")
    else:
        k1 = keys[0]
        s = out.sort_values(k1)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=s[k1], y=s["訓練_夏普值"], name="訓練期夏普", mode="lines+markers",
                                 line=dict(color=C_STRAT, width=2), marker=dict(size=8)))
        if "測試_夏普值" in s:
            fig.add_trace(go.Scatter(x=s[k1], y=s["測試_夏普值"], name="測試期夏普", mode="lines+markers",
                                     line=dict(color=C_HOLD, width=2), marker=dict(size=8)))
        fig.update_xaxes(title_text=labels[k1])
        st.plotly_chart(_base_layout(fig, 340, "參數 vs 夏普值"), width="stretch", config={"displaylogo": False})

    if "測試_夏普值" in out:
        fig = go.Figure(go.Scatter(
            x=out["訓練_夏普值"], y=out["測試_夏普值"], mode="markers", name="參數組合",
            marker=dict(size=9, color=C_STRAT, opacity=0.75, line=dict(color="white", width=1)),
            customdata=out[keys].values,
            hovertemplate="訓練 %{x:.2f}｜測試 %{y:.2f}<br>" + "、".join(
                f"{labels[k]} %{{customdata[{i}]}}" for i, k in enumerate(keys)) + "<extra></extra>"))
        fig.add_trace(go.Scatter(x=[best["訓練_夏普值"]], y=[best["測試_夏普值"]], mode="markers",
                                 name="最佳參數", marker=dict(size=14, color=C_HOLD, symbol="star",
                                                         line=dict(color="white", width=1.5))))
        fig.add_hline(y=0, line_color="#c2c2c2", line_width=1)
        fig.update_xaxes(title_text="訓練期夏普值")
        fig.update_yaxes(title_text="測試期夏普值")
        _base_layout(fig, 340, "過度擬合檢查：訓練期 vs 測試期")
        fig.update_layout(hovermode="closest")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})

    show = out.head(15).copy()
    show = show.rename(columns={k: labels[k] for k in keys})
    for col in [c for c in show.columns if c.endswith(("年化報酬", "最大回撤"))]:
        show[col] = (show[col] * 100).round(2)
    show.columns = [c + "%" if c.endswith(("年化報酬", "最大回撤")) else c for c in show.columns]
    st.dataframe(show.round(3), hide_index=True, width="stretch")
    st.button("用最佳參數跑完整回測", type="primary", width="stretch",
              on_click=_apply_best, args=(opt["name"], best_params), key="bt_apply_best")
    st.caption("參數最佳化很容易「擬合過去」：測試期表現才是比較誠實的參考。")
