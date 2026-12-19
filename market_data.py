"""全市場行情：上市（證交所）＋上櫃、興櫃（櫃買中心）官方公開資料。

每個來源各自抓、各自失敗；抓不到的市場標成「暫無資料」，不會影響其他市場，也不會補假資料。
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

TWSE_DAY = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
TWSE_INFO = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TPEX_DAY = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
TPEX_INFO = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
ESB_DAY = "https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics"
ESB_INFO = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_R"

INDUSTRY = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織", "05": "電機", "06": "電器電纜",
            "08": "玻璃陶瓷", "09": "造紙", "10": "鋼鐵", "11": "橡膠", "12": "汽車", "14": "建材營造",
            "15": "航運", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨", "19": "綜合", "20": "其他",
            "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊",
            "26": "光電", "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務",
            "31": "其他電子", "32": "文化創意", "33": "農業科技", "34": "電子商務", "35": "綠能環保",
            "36": "數位雲端", "37": "運動休閒", "38": "居家生活"}
MARKETS = ["上市", "上櫃", "興櫃"]
STOCK_RE = re.compile(r"^\d{4}$")
ETF_RE = re.compile(r"^00\d{2,4}[A-Z]?$")


def _get(url, timeout=15):
    import requests
    try:
        r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else None
    except Exception:  # noqa: BLE001
        return None


def num(v):
    """官方資料的數字可能是 '1,234'、'+0.12'、'--'、''，一律轉成 float 或 NaN。"""
    if v is None:
        return float("nan")
    s = str(v).replace(",", "").replace("+", "").strip()
    if s in ("", "-", "--", "---", "----"):
        return float("nan")
    try:
        return float(s)
    except ValueError:
        return float("nan")


def _kind(code):
    return "股票" if STOCK_RE.match(code) else "ETF" if ETF_RE.match(code) else None


def parse_listed(rows):
    out = []
    for r in rows or []:
        c = str(r.get("Code", "")).strip()
        k = _kind(c)
        close, chg = num(r.get("ClosingPrice")), num(r.get("Change"))
        if not k or not np.isfinite(close) or close <= 0:
            continue
        chg = 0.0 if not np.isfinite(chg) else chg
        prev = close - chg
        out.append(dict(代號=c, 名稱=str(r.get("Name", "")).strip(), 市場="上市", 類型=k, 收盤=close, 漲跌=chg,
                        漲跌幅=chg / prev * 100 if prev > 0 else 0.0,
                        成交量=num(r.get("TradeVolume")), 成交值=num(r.get("TradeValue"))))
    return out


def parse_otc(rows):
    out = []
    for r in rows or []:
        c = str(r.get("SecuritiesCompanyCode", "")).strip()
        k = _kind(c)
        close, chg = num(r.get("Close")), num(r.get("Change"))
        if not k or not np.isfinite(close) or close <= 0:
            continue
        raw = str(r.get("Change", "")).strip()
        chg = 0.0 if not np.isfinite(chg) else (-abs(chg) if raw.startswith("-") else chg)
        prev = close - chg
        out.append(dict(代號=c, 名稱=str(r.get("CompanyName", "")).strip(), 市場="上櫃", 類型=k, 收盤=close, 漲跌=chg,
                        漲跌幅=chg / prev * 100 if prev > 0 else 0.0,
                        成交量=num(r.get("TradingShares")), 成交值=num(r.get("TransactionAmount"))))
    return out


def parse_esb(rows):
    """興櫃沒有收盤價，用最新成交價對前一日均價；成交值以當日均價 × 成交股數估算。"""
    out = []
    for r in rows or []:
        c = str(r.get("SecuritiesCompanyCode", "")).strip()
        if not STOCK_RE.match(c):
            continue
        last, prev = num(r.get("LatestPrice")), num(r.get("PreviousAveragePrice"))
        vol, avg = num(r.get("TransactionVolume")), num(r.get("Average"))
        if not np.isfinite(last) or last <= 0:
            continue
        chg = last - prev if np.isfinite(prev) and prev > 0 else 0.0
        out.append(dict(代號=c, 名稱=str(r.get("CompanyName", "")).strip(), 市場="興櫃", 類型="股票", 收盤=last,
                        漲跌=chg, 漲跌幅=chg / prev * 100 if np.isfinite(prev) and prev > 0 else 0.0,
                        成交量=vol, 成交值=(avg if np.isfinite(avg) else last) * (vol if np.isfinite(vol) else 0)))
    return out


def parse_industry(rows, code_key, ind_key):
    out = {}
    for r in rows or []:
        c = str(r.get(code_key, "")).strip()
        if c:
            out[c] = INDUSTRY.get(str(r.get(ind_key, "")).strip(), "其他")
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def industry_map():
    m = {}
    m.update(parse_industry(_get(ESB_INFO), "SecuritiesCompanyCode", "SecuritiesIndustryCode"))
    m.update(parse_industry(_get(TPEX_INFO), "SecuritiesCompanyCode", "SecuritiesIndustryCode"))
    m.update(parse_industry(_get(TWSE_INFO), "公司代號", "產業別"))
    return m


@st.cache_data(ttl=300, show_spinner=False)
def full_market():
    """回傳 (DataFrame, {市場: 筆數或 None})。None＝這個市場這次抓不到。"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        f = {k: pool.submit(_get, u) for k, u in (("上市", TWSE_DAY), ("上櫃", TPEX_DAY), ("興櫃", ESB_DAY))}
        raw = {k: v.result() for k, v in f.items()}
    rows = parse_listed(raw["上市"]) + parse_otc(raw["上櫃"]) + parse_esb(raw["興櫃"])
    df = pd.DataFrame(rows, columns=["代號", "名稱", "市場", "類型", "收盤", "漲跌", "漲跌幅", "成交量", "成交值"])
    df = df.drop_duplicates("代號", keep="first")
    ind = industry_map()
    df["產業"] = np.where(df["類型"] == "ETF", "ETF", df["代號"].map(ind).fillna("其他"))
    status = {k: (int((df["市場"] == k).sum()) if raw[k] is not None else None) for k in MARKETS}
    return df.reset_index(drop=True), status


def summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for mkt in MARKETS:
        g = df[(df["市場"] == mkt) & (df["類型"] == "股票")]
        if g.empty:
            continue
        lim = g["漲跌幅"] >= 9.5 if mkt != "興櫃" else pd.Series(False, index=g.index)
        limd = g["漲跌幅"] <= -9.5 if mkt != "興櫃" else pd.Series(False, index=g.index)
        rows.append(dict(市場=mkt, 家數=len(g), 上漲=int((g["漲跌"] > 0).sum()), 下跌=int((g["漲跌"] < 0).sum()),
                         平盤=int((g["漲跌"] == 0).sum()), 漲停=int(lim.sum()), 跌停=int(limd.sum()),
                         成交值億=float(g["成交值"].sum() / 1e8)))
    return pd.DataFrame(rows)


def industry_heat(df: pd.DataFrame, min_count=3) -> pd.DataFrame:
    g = df[df["類型"] == "股票"].groupby("產業")
    out = pd.DataFrame({
        "家數": g.size(),
        "平均漲跌幅": g["漲跌幅"].mean(),
        "上漲比例": g.apply(lambda x: (x["漲跌"] > 0).mean() * 100),
        "成交值億": g["成交值"].sum() / 1e8,
    })
    return out[out["家數"] >= min_count].sort_values("成交值億", ascending=False)


# =========================
# 熱力圖
# =========================

_STOPS = [(-6, (27, 94, 32)), (-2, (102, 187, 106)), (0, (158, 158, 158)), (2, (239, 83, 80)), (6, (183, 28, 28))]


def chg_color(v):
    """漲跌幅 → 顏色（紅漲綠跌，±6% 封頂）。自己算顏色，才能讓外框維持白色。"""
    v = 0.0 if v is None or not np.isfinite(v) else max(-6.0, min(6.0, float(v)))
    for (x0, c0), (x1, c1) in zip(_STOPS, _STOPS[1:]):
        if v <= x1:
            t = (v - x0) / (x1 - x0)
            return "#%02x%02x%02x" % tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
    return "#%02x%02x%02x" % _STOPS[-1][1]


def treemap(df: pd.DataFrame, height=560):
    secs = list(df.groupby("產業")["成交值"].sum().sort_values(ascending=False).index)
    sec_chg = df.groupby("產業").apply(lambda g: np.average(g["漲跌幅"], weights=g["成交值"].clip(lower=1)))
    root = "全部"
    ids = [root] + secs + [f"{r['產業']}/{r['代號']}" for _, r in df.iterrows()]
    labels = [root] + secs + [f"{r['名稱']}<br>{r['代號']}<br>{r['漲跌幅']:+.2f}%" for _, r in df.iterrows()]
    parents = [""] + [root] * len(secs) + list(df["產業"])
    values = [0] + [0] * len(secs) + list(df["成交值"].clip(lower=1))
    colors = ["#ffffff"] + [chg_color(sec_chg.get(x, 0)) for x in secs] + [chg_color(v) for v in df["漲跌幅"]]
    hover = [f"全部 {len(df)} 檔"] + [f"{x}<br>成交值加權漲跌 {sec_chg.get(x, 0):+.2f}%" for x in secs] + [
        f"{r['名稱']} {r['代號']}（{r['市場']}）<br>收盤 {r['收盤']:,.2f}　{r['漲跌幅']:+.2f}%"
        f"<br>成交值 {r['成交值'] / 1e8:,.2f} 億" for _, r in df.iterrows()]
    fig = go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="remainder",
        marker=dict(colors=colors, line=dict(color="#fff", width=1)),
        hovertext=hover, hoverinfo="text", textfont=dict(size=12, color="white"),
        tiling=dict(pad=2), pathbar=dict(visible=True, textfont=dict(color="#111")),
        root_color="#ffffff", maxdepth=3))
    fig.update_layout(height=height, margin=dict(l=2, r=2, t=24, b=2), paper_bgcolor="#ffffff")
    return fig


def heatmap_block(key="hm", n_default=60, markets_default="全部", show_controls=True):
    """可重複使用的熱力圖區塊（熱力圖分頁、個股概況都用這個）。"""
    df, status = full_market()
    if df.empty:
        st.info("熱力圖資料暫時無法取得（證交所／櫃買中心），請稍後再試。")
        return
    if show_controls:
        c1, c2, c3 = st.columns([2, 2, 1])
        mkt = c1.segmented_control("市場", ["全部", "上市", "上櫃", "興櫃"], default=markets_default,
                                   key=f"{key}_mkt") or "全部"
        n = c2.select_slider("檔數（依成交值）", [30, 60, 100, 150, 200, 300], value=n_default, key=f"{key}_n")
        etf = c3.toggle("含 ETF", value=False, key=f"{key}_etf")
    else:
        mkt, n, etf = markets_default, n_default, False
    d = df if mkt == "全部" else df[df["市場"] == mkt]
    if not etf:
        d = d[d["類型"] == "股票"]
    secs = ["全部"] + sorted(d["產業"].unique())
    sec = st.selectbox("產業", secs, key=f"{key}_sec") if show_controls else "全部"
    if sec != "全部":
        d = d[d["產業"] == sec]
    d = d[d["成交值"] > 0].nlargest(n, "成交值")
    if d.empty:
        st.info("這個條件下沒有資料。")
        return
    st.plotly_chart(treemap(d), width="stretch", config={"displayModeBar": False}, key=f"{key}_fig", theme=None)
    miss = [m for m, v in status.items() if v is None]
    st.caption(f"顯示 {len(d)} 檔（{mkt}{'、含 ETF' if etf else ''}）。方塊大小＝成交值、依產業分組，紅漲綠跌。"
               "點產業方塊可放大，點上方路徑可返回。來源：證交所、櫃買中心公開資料；"
               "興櫃以最新成交價對前一日均價計算。"
               + (f"　⚠️ {'、'.join(miss)} 這次抓不到，未顯示。" if miss else ""))


def render_page():
    """熱力圖分頁：全市場概況＋熱力圖＋三個市場的排行。"""
    st.header("熱力圖・全市場")
    df, status = full_market()
    if df.empty:
        st.error("證交所／櫃買中心資料暫時抓不到，請稍後按「🔄 更新」。")
        return
    sm = summary(df)
    cols = st.columns(max(len(sm), 1))
    for col, (_, r) in zip(cols, sm.iterrows()):
        col.metric(f"{r['市場']} {r['家數']:,} 檔", f"{r['成交值億']:,.0f} 億",
                   f"漲 {r['上漲']}・跌 {r['下跌']}", delta_color="off", delta_arrow="off")
        if r["市場"] != "興櫃":
            col.caption(f"漲停 {r['漲停']}｜跌停 {r['跌停']}｜平盤 {r['平盤']}")
        else:
            col.caption(f"平盤／未成交 {r['平盤']}（興櫃無漲跌幅限制）")
    heatmap_block("hmp", n_default=100)

    st.subheader("排行")
    m = st.segmented_control("排行市場", ["全部", "上市", "上櫃", "興櫃"], default="全部", key="rank_mkt") or "全部"
    d = df[df["類型"] == "股票"]
    d = d if m == "全部" else d[d["市場"] == m]
    show = d.assign(成交值億=(d["成交值"] / 1e8).round(2), 漲跌幅=d["漲跌幅"].round(2))[
        ["代號", "名稱", "市場", "產業", "收盤", "漲跌", "漲跌幅", "成交值億"]]
    cfg = {"漲跌幅": st.column_config.NumberColumn("漲跌幅%", format="%.2f"),
           "成交值億": st.column_config.NumberColumn("成交值（億）", format="%.2f"),
           "收盤": st.column_config.NumberColumn(format="%.2f")}
    t1, t2, t3, t4 = st.tabs(["漲幅", "跌幅", "成交值", "產業"])
    with t1:
        st.dataframe(show[d["成交值"] > 1e7].nlargest(20, "漲跌幅"), hide_index=True, width="stretch", column_config=cfg)
        st.caption("只列成交值 1,000 萬以上，避免冷門股一筆成交就上榜。")
    with t2:
        st.dataframe(show[d["成交值"] > 1e7].nsmallest(20, "漲跌幅"), hide_index=True, width="stretch", column_config=cfg)
    with t3:
        st.dataframe(show.nlargest(20, "成交值億"), hide_index=True, width="stretch", column_config=cfg)
    with t4:
        ih = industry_heat(d).round(2).reset_index()
        st.dataframe(ih, hide_index=True, width="stretch", column_config={
            "平均漲跌幅": st.column_config.NumberColumn("平均漲跌幅%", format="%.2f"),
            "上漲比例": st.column_config.ProgressColumn("上漲比例", format="%.0f%%", min_value=0, max_value=100),
            "成交值億": st.column_config.NumberColumn("成交值（億）", format="%.1f")})
    st.caption("資料來源：臺灣證券交易所、證券櫃檯買賣中心公開資料（收盤後更新，盤中為前一交易日）。僅供參考，非投資建議。")
