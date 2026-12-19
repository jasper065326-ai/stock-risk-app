"""J 量化終端：AI操盤室的高密度儀表板。

每個面板都由真資料即時計算（Yahoo Finance 還原日 K，一次批次下載約 50 檔大型股＋0050），
不放裝飾用的假數字：
- 掃描環：大型股依產業排成一圈，離圓心越遠分數越高；連線＝近 60 日報酬相關係數 ≥ 0.6
- 分數階梯：趨勢／動能／量能／低波動四個因子的橫斷面百分位加權
- 訊號強度：焦點股票的分數歷史（跟當天其他 19 檔比）
- 蒙地卡羅：把策略在所有大型股的歷史交易報酬重抽 400 次
- 市場寬度、交易紀錄帶、組合績效、模擬盤帳本
"""

from __future__ import annotations

import datetime as _dt
import html as _html
import json
import math
import threading as _threading
import time as _time
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import backtest_engine as bt
from market_data import swr as md_swr

UNIVERSE = [
    # (代號, 名稱, 產業)：約 50 檔台股大型權值股（接近台灣 50 成分），抓不到的代號會自動略過
    ("2330", "台積電", "半導體"), ("2454", "聯發科", "半導體"), ("2303", "聯電", "半導體"),
    ("3711", "日月光", "半導體"), ("3034", "聯詠", "半導體"), ("2379", "瑞昱", "半導體"),
    ("3661", "世芯-KY", "半導體"), ("3443", "創意", "半導體"), ("2408", "南亞科", "半導體"),
    ("6415", "矽力-KY", "半導體"),
    ("2317", "鴻海", "電子"), ("2382", "廣達", "電子"), ("2308", "台達電", "電子"),
    ("2357", "華碩", "電子"), ("2395", "研華", "電子"), ("3231", "緯創", "電子"),
    ("2345", "智邦", "電子"), ("4938", "和碩", "電子"), ("2301", "光寶科", "電子"),
    ("2327", "國巨", "電子"), ("3017", "奇鋐", "電子"), ("2383", "台光電", "電子"),
    ("6669", "緯穎", "電子"), ("3008", "大立光", "電子"), ("2360", "致茂", "電子"),
    ("2881", "富邦金", "金融"), ("2882", "國泰金", "金融"), ("2891", "中信金", "金融"),
    ("2886", "兆豐金", "金融"), ("2892", "第一金", "金融"), ("5880", "合庫金", "金融"),
    ("2884", "玉山金", "金融"), ("2885", "元大金", "金融"), ("2880", "華南金", "金融"),
    ("2890", "永豐金", "金融"), ("5876", "上海商銀", "金融"),
    ("2002", "中鋼", "傳產"), ("1301", "台塑", "傳產"), ("1303", "南亞", "傳產"),
    ("1326", "台化", "傳產"), ("6505", "台塑化", "傳產"), ("1216", "統一", "傳產"),
    ("2207", "和泰車", "傳產"), ("1101", "台泥", "傳產"), ("2912", "統一超", "傳產"),
    ("2603", "長榮", "航運"), ("2609", "陽明", "航運"), ("2615", "萬海", "航運"),
    ("2412", "中華電", "電信"), ("3045", "台灣大", "電信"), ("4904", "遠傳", "電信"),
]
NAMES = {c: n for c, n, _ in UNIVERSE}
SECTOR = {c: s for c, _, s in UNIVERSE}
BENCH = "0050"
SECTORS = ["半導體", "電子", "金融", "傳產", "航運", "電信", "自選"]
WEIGHTS = {"趨勢": 0.35, "動能": 0.30, "量能": 0.20, "低波動": 0.15}
ENTRY, WATCH = 70, 55

RED, GREEN, GRAY, INK, MUTED, HAIR = "#c62828", "#2e7d32", "#9e9e9e", "#111", "#666", "#d9d9d9"
BLUE = "#257de0"


# =========================
# 資料
# =========================

def default_meta():
    return dict(core=[c for c, *_ in UNIVERSE], names=dict(NAMES), sectors=dict(SECTOR),
                sym={c: c + ".TW" for c, *_ in UNIVERSE}, market={c: "上市" for c, *_ in UNIVERSE}, source="內建")


@md_swr(3600)
def dynamic_universe(top_n: int = 70):
    """宇宙＝51 檔核心權值股＋今天上市/上櫃成交值最大的 top_n 檔（官方資料，每天自動換）。
    產業用證交所/櫃買中心的官方產業別。官方資料抓不到時退回內建 51 檔。"""
    meta = default_meta()
    try:
        import market_data as md
        df, _ = md.full_market()
    except Exception:  # noqa: BLE001
        df = pd.DataFrame()
    if df.empty:
        return meta
    ind = dict(zip(df["代號"], df["產業"]))
    mk = dict(zip(df["代號"], df["市場"]))
    for c in meta["core"]:
        meta["sectors"][c] = ind.get(c, meta["sectors"][c])
        meta["sym"][c] = c + (".TWO" if mk.get(c) == "上櫃" else ".TW")
        meta["market"][c] = mk.get(c, "上市")
    pool = df[(df["類型"] == "股票") & (df["市場"].isin(["上市", "上櫃"])) & (~df["代號"].isin(meta["core"]))]
    for _, r in pool.nlargest(top_n, "成交值").iterrows():
        c = r["代號"]
        meta["core"].append(c)
        meta["names"][c] = r["名稱"]
        meta["sectors"][c] = r["產業"]
        meta["sym"][c] = c + (".TWO" if r["市場"] == "上櫃" else ".TW")
        meta["market"][c] = r["市場"]
    meta["source"] = f"官方成交值前 {top_n}＋核心 {len(UNIVERSE)}"
    return meta


@md_swr(1800, keep_if=lambda new, old: len(new) < len(old) * 0.8)
def load_universe(symbols: tuple = (), period: str = "2y"):
    """一次批次下載宇宙＋0050。回傳 {代號: DataFrame}，抓不到的代號不放進來。"""
    import yfinance as yf
    tickers = list(symbols or [c + ".TW" for c, *_ in UNIVERSE]) + [BENCH + ".TW"]
    raw = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                      group_by="ticker", threads=True, progress=False)
    out = {}
    for t in tickers:
        try:
            df = raw[t][["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        except Exception:  # noqa: BLE001
            continue
        if getattr(df.index, "tz", None) is not None:
            df.index = df.index.tz_localize(None)
        df.index = pd.to_datetime(df.index).normalize()
        df = df[df["Volume"].fillna(0) > 0]
        if len(df) >= 130:
            out[t.split(".")[0]] = df
    return out


def _clean_yf(df):
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    if getattr(df.index, "tz", None) is not None:
        df.index = df.index.tz_localize(None)
    df.index = pd.to_datetime(df.index).normalize()
    if (df["Volume"].fillna(0) > 0).mean() > 0.5:
        df = df[df["Volume"].fillna(0) > 0]
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_symbol(code: str, period: str = "2y"):
    """搜尋任一檔：台股先試上市再上櫃，英文代號當美股。回傳 (代號, 市場, DataFrame) 或 None。"""
    import yfinance as yf
    code = code.strip().upper()
    cands = [code] if ("." in code or not code[:4].isdigit()) else [code + ".TW", code + ".TWO"]
    for sym in cands:
        try:
            df = yf.Ticker(sym).history(period=period, interval="1d", auto_adjust=True)
        except Exception:  # noqa: BLE001
            continue
        if df is not None and len(df) >= 130:
            mkt = "台股" if sym.endswith((".TW", ".TWO")) else "美股"
            return sym.split(".")[0], mkt, _clean_yf(df)
    return None


# 常見美股中文名（搜尋與顯示用）
US_NAMES = {
    "NVDA": "輝達", "AAPL": "蘋果", "MSFT": "微軟", "GOOGL": "谷歌", "GOOG": "谷歌", "AMZN": "亞馬遜",
    "META": "Meta", "TSLA": "特斯拉", "AMD": "超微", "AVGO": "博通", "TSM": "台積電ADR", "INTC": "英特爾",
    "NFLX": "網飛", "QCOM": "高通", "MU": "美光", "ARM": "安謀", "ASML": "艾司摩爾", "SMCI": "美超微",
    "PLTR": "Palantir", "ORCL": "甲骨文", "CRM": "Salesforce", "ADBE": "Adobe", "COST": "好市多",
    "WMT": "沃爾瑪", "KO": "可口可樂", "MCD": "麥當勞", "DIS": "迪士尼", "NKE": "耐吉", "SBUX": "星巴克",
    "JPM": "摩根大通", "BAC": "美國銀行", "V": "Visa", "MA": "萬事達", "BRK-B": "波克夏", "UNH": "聯合健康",
    "LLY": "禮來", "PFE": "輝瑞", "JNJ": "嬌生", "XOM": "埃克森美孚", "BA": "波音", "UBER": "優步",
    "COIN": "Coinbase", "SPY": "標普500 ETF", "QQQ": "那斯達克100 ETF", "VOO": "標普500 ETF(VOO)",
    "VTI": "全美股市 ETF", "SOXX": "半導體 ETF", "TLT": "美債20年 ETF",
}


@st.cache_data(ttl=86400, show_spinner=False)
def name_table() -> pd.DataFrame:
    """代號↔中文名稱：上市、上櫃、興櫃官方名單（market_data.full_market）＋內建＋常見美股。
    任何一個來源抓不到就略過，不影響其他來源。"""
    rows = []
    try:
        import market_data as md
        df, _ = md.full_market()
        rows += list(df[["代號", "名稱", "市場"]].itertuples(index=False, name=None))
    except Exception:  # noqa: BLE001
        pass
    rows += [(c, n, "上市") for c, n, _ in UNIVERSE]
    rows += [(c, n, "美股") for c, n in US_NAMES.items()]
    df = pd.DataFrame(rows, columns=["代號", "名稱", "市場"]).drop_duplicates("代號", keep="first")
    return df.reset_index(drop=True)


def find_stocks(query: str, table: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    """用名稱或代號找股票：完全相同優先，其次開頭相同，再來是包含；同類型台股優先、名稱短的先。"""
    q = query.strip()
    if not q or table is None or table.empty:
        return pd.DataFrame(columns=["代號", "名稱", "市場"])
    qu = q.upper()
    name_u = table["名稱"].str.upper()
    code_u = table["代號"].str.upper()
    exact = (code_u == qu) | (name_u == qu)
    starts = name_u.str.startswith(qu) | code_u.str.startswith(qu)
    contains = name_u.str.contains(qu, regex=False)
    hit = table[exact | starts | contains].copy()
    if hit.empty:
        return hit
    hit["_r"] = np.where(exact.loc[hit.index], 0, np.where(starts.loc[hit.index], 1, 2))
    hit["_m"] = (hit["市場"] == "美股").astype(int)   # 台股優先
    hit["_l"] = hit["名稱"].str.len()                  # 名稱短的（越接近輸入）優先
    return hit.sort_values(["_r", "_m", "_l", "代號"]).head(limit).drop(columns=["_r", "_m", "_l"])


def market_open(now=None):
    now = now or pd.Timestamp.now(tz="Asia/Taipei")
    return now.weekday() < 5 and (9 * 60) <= now.hour * 60 + now.minute <= (13 * 60 + 35)


# =========================
# 計算（純函式，可測試）
# =========================

def factor_panel(prices: dict, core=None) -> dict:
    """每天的四因子橫斷面百分位與總分。回傳 {因子: DataFrame(日期×代號)}。"""
    core = core or [c for c, *_ in UNIVERSE]
    codes = _codes(prices, core)
    base = [c for c in core if c in prices]
    # 以台股交易日為準；搜尋加入的美股對齊到台股日期（沿用前一個收盤）
    close = pd.DataFrame({c: prices[c]["Close"] for c in base}).sort_index().ffill()
    vol = pd.DataFrame({c: prices[c]["Volume"] for c in base}).reindex(close.index).fillna(0)
    for c in codes[len(base):]:
        close[c] = prices[c]["Close"].reindex(close.index.union(prices[c].index)).ffill().reindex(close.index)
        vol[c] = prices[c]["Volume"].reindex(close.index).fillna(0)
    raw = {
        "趨勢": close / close.rolling(60).mean() - 1,
        "動能": close / close.shift(60) - 1,
        "量能": vol.rolling(5).mean() / vol.rolling(20).mean().replace(0, np.nan),
        "低波動": -close.pct_change().rolling(20).std(),
    }
    ranks = {k: v.rank(axis=1, pct=True) * 100 for k, v in raw.items()}
    score = sum(ranks[k] * w for k, w in WEIGHTS.items())
    ranks["總分"] = score
    ranks["_close"] = close
    return ranks


def _codes(prices, core=None):
    """先放固定的大型股宇宙，再放使用者搜尋加入的（0050 只當基準，不排名）。"""
    core = core or [c for c, *_ in UNIVERSE]
    base = [c for c in core if c in prices]
    return base + [c for c in prices if c not in base and c != BENCH]


def status_of(score, above_ma20):
    if not np.isfinite(score):
        return "資料不足"
    if score >= ENTRY and above_ma20:
        return "進場候選"
    if score >= WATCH:
        return "觀察"
    return "略過"


def snapshot(prices: dict, panel: dict, extra_names=None, meta=None) -> pd.DataFrame:
    extra_names = extra_names or {}
    meta = meta or default_meta()
    names, sectors, core = meta["names"], meta["sectors"], set(meta["core"])
    close = panel["_close"]
    last = close.index[-1]
    rows = []
    for c in close.columns:
        s = close[c].dropna()
        ma20 = s.rolling(20).mean().iloc[-1]
        chg = s.iloc[-1] / s.iloc[-2] - 1 if len(s) > 1 else np.nan
        sc = panel["總分"][c].iloc[-1]
        turnover = float((prices[c]["Close"] * prices[c]["Volume"]).tail(20).mean())
        rows.append(dict(
            代號=c, 名稱=names.get(c) or extra_names.get(c, c),
            產業=sectors.get(c, "自選") if c in core else "自選",
            搜尋=c not in core, 市場=meta.get("market", {}).get(c, "自選") if c in core else "自選",
            收盤=float(s.iloc[-1]), 漲跌=chg,
            總分=sc, 趨勢=panel["趨勢"][c].iloc[-1], 動能=panel["動能"][c].iloc[-1],
            量能=panel["量能"][c].iloc[-1], 低波動=panel["低波動"][c].iloc[-1],
            站上月線=bool(s.iloc[-1] > ma20), 成交值=turnover, 走勢=s.tail(30).to_numpy(),
            狀態=status_of(sc, s.iloc[-1] > ma20),
        ))
    snap = pd.DataFrame(rows).sort_values("總分", ascending=False, na_position="last").reset_index(drop=True)
    snap.attrs["date"] = last
    return snap


def correlations(panel: dict, window: int = 60) -> pd.DataFrame:
    rets = panel["_close"].pct_change().tail(window)
    return rets.corr()


def breadth(panel: dict, days: int = 60) -> pd.DataFrame:
    close = panel["_close"]
    a20 = (close > close.rolling(20).mean()).mean(axis=1) * 100
    a60 = (close > close.rolling(60).mean()).mean(axis=1) * 100
    return pd.DataFrame({"站上月線%": a20, "站上季線%": a60}).dropna().tail(days)


def regime(prices: dict, br: pd.DataFrame):
    b = prices.get(BENCH)
    if b is None or len(b) < 61 or br.empty:
        return "資料不足", MUTED
    c = b["Close"]
    up = c.iloc[-1] > c.rolling(60).mean().iloc[-1]
    w = br["站上季線%"].iloc[-1]
    if up and w >= 60:
        return "多頭", RED
    if not up and w <= 40:
        return "空頭", GREEN
    return "盤整", "#b26a00"


def portfolio_backtest(prices: dict, name: str, params: dict, capital=1_000_000, core=None):
    """每檔分配相同資金各自跑策略，合併成等權組合；同時給出 0050 買進持有。"""
    costs = bt.CostModel(market="TW", fee_discount=0.6)
    core = core or [c for c, *_ in UNIVERSE]
    codes = [c for c in core if c in prices]  # 組合績效只算固定宇宙，搜尋加入的不影響
    per = capital / max(len(codes), 1)
    curves, trades, orders = [], [], []
    for c in codes:
        res = bt.run_builtin(prices[c], name, params, capital=per, costs=costs)
        curves.append(res["equity"].rename(c))
        if len(res["trades"]):
            t = res["trades"].copy()
            t["代號"] = c
            trades.append(t)
        if len(res["orders"]):
            o = res["orders"].copy()
            o["代號"] = c
            orders.append(o)
    eq = pd.concat(curves, axis=1).sort_index().ffill().bfill().sum(axis=1)
    pos = pd.Series(1.0, index=eq.index)
    trades = pd.concat(trades, ignore_index=True) if trades else pd.DataFrame()
    orders = pd.concat(orders, ignore_index=True) if orders else pd.DataFrame()
    res = dict(equity=eq, position=pos, trades=trades, orders=orders, capital=capital,
               total_fees=0.0, total_tax=0.0)
    bench = prices.get(BENCH)
    bench_eq = None
    if bench is not None:
        b = bench["Close"].reindex(eq.index).ffill().dropna()
        bench_eq = b / b.iloc[0] * capital
    m = bt.compute_metrics(res, bench["Close"] if bench is not None else None)
    return res, bench_eq, m


def monte_carlo(trade_returns_pct, n_paths=400, n_trades=50, seed=7):
    r = np.asarray(trade_returns_pct, dtype=float) / 100
    r = r[np.isfinite(r)]
    if len(r) < 5:
        return None
    rng = np.random.default_rng(seed)
    draws = rng.choice(r, size=(n_paths, n_trades), replace=True)
    paths = np.cumprod(1 + draws, axis=1)
    paths = np.hstack([np.ones((n_paths, 1)), paths])
    q = np.percentile(paths, [5, 25, 50, 75, 95], axis=0)
    return dict(paths=paths, q=q, p_win=float((paths[:, -1] > 1).mean()),
                med=float(q[2, -1] - 1), p5=float(q[0, -1] - 1), p95=float(q[4, -1] - 1), n=len(r))


# =========================
# SVG 小工具
# =========================

def _f(x, d=1):
    return f"{x:.{d}f}"


def _poly(xs, ys):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys) if np.isfinite(y))


def spark(values, w=78, h=22, color=INK):
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return ""
    lo, hi = v.min(), v.max()
    span = hi - lo or 1
    xs = np.linspace(1, w - 1, len(v))
    ys = h - 2 - (v - lo) / span * (h - 4)
    col = RED if v[-1] >= v[0] else GREEN
    return (f"<svg viewBox='0 0 {w} {h}' width='{w}' height='{h}' class='qt-spark'>"
            f"<polyline points='{_poly(xs, ys)}' fill='none' stroke='{col}' stroke-width='1.3'/></svg>")


def ring_sectors(snap: pd.DataFrame, max_n=8):
    """掃描環的分區：家數最多的 max_n 個產業，其餘併成「其他」，搜尋加入的放「自選」。"""
    cnt = snap.loc[snap["產業"] != "自選", "產業"].value_counts()
    keep = list(cnt.index[:max_n])
    mapping = {s: (s if s in keep else "其他") for s in cnt.index}
    mapping["自選"] = "自選"
    order = keep + (["其他"] if len(cnt) > max_n else []) + ["自選"]
    return order, mapping


def ring_svg(snap: pd.DataFrame, corr: pd.DataFrame, size=380, names=None):
    names = names or NAMES
    sectors, smap = ring_sectors(snap)
    snap = snap.assign(產業=snap["產業"].map(smap).fillna("其他"))
    cx = cy = size / 2
    r_in, r_out = 62, 150
    counts = {s: int((snap["產業"] == s).sum()) for s in sectors}
    total = sum(counts.values()) + len(sectors)  # 每個產業之間留一格空隙
    pos, ang, k = {}, {}, 0
    arcs = []
    for s in sectors:
        members = snap[snap["產業"] == s].sort_values("代號")
        a0 = k / total * 2 * math.pi
        for _, row in members.iterrows():
            a = k / total * 2 * math.pi - math.pi / 2
            sc = row["總分"] if np.isfinite(row["總分"]) else 0
            r = r_in + sc / 100 * (r_out - r_in)
            pos[row["代號"]] = (cx + r * math.cos(a), cy + r * math.sin(a))
            ang[row["代號"]] = a
            k += 1
        a1 = k / total * 2 * math.pi
        arcs.append((s, a0 - math.pi / 2, a1 - math.pi / 2))
        k += 1
    parts = [f"<svg viewBox='-28 -6 {size + 56} {size + 12}' class='qt-ring' role='img' aria-label='掃描環'>"]
    # 分數刻度圈
    for sc in (25, 50, 75, 100):
        rr = r_in + sc / 100 * (r_out - r_in)
        dash = "" if sc == 100 else "stroke-dasharray='2 3'"
        parts.append(f"<circle cx='{cx}' cy='{cy}' r='{rr:.1f}' fill='none' stroke='{HAIR}' stroke-width='.7' {dash}/>")
    er = r_in + ENTRY / 100 * (r_out - r_in)
    parts.append(f"<circle cx='{cx}' cy='{cy}' r='{er:.1f}' fill='none' stroke='{RED}' stroke-width='.8' "
                 f"stroke-dasharray='5 3' opacity='.6'><title>進場門檻 {ENTRY} 分</title></circle>")
    # 外圈刻度（緩慢旋轉，純裝飾的只有這圈）
    ticks = []
    for i in range(120):
        a = i / 120 * 2 * math.pi
        l1 = 166 if i % 10 else 160
        ticks.append(f"<line x1='{cx + l1 * math.cos(a):.1f}' y1='{cy + l1 * math.sin(a):.1f}' "
                     f"x2='{cx + 172 * math.cos(a):.1f}' y2='{cy + 172 * math.sin(a):.1f}' stroke='#333' stroke-width='.6'/>")
    parts.append(f"<g class='qt-spin' style='transform-origin:{cx}px {cy}px'>{''.join(ticks)}</g>")
    # 掃描指針：每 6 秒轉一圈（動畫，不代表資料）
    parts.append(f"<defs><linearGradient id='qtsw' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='{BLUE}' stop-opacity='0'/>"
                 f"<stop offset='1' stop-color='{BLUE}' stop-opacity='.35'/></linearGradient></defs>"
                 f"<g class='qt-sweep' style='transform-origin:{cx}px {cy}px'>"
                 f"<path d='M{cx},{cy} L{cx + r_out},{cy} A{r_out},{r_out} 0 0 0 {cx + r_out * math.cos(-0.5):.1f},{cy + r_out * math.sin(-0.5):.1f} Z' fill='url(#qtsw)'/>"
                 f"<line x1='{cx}' y1='{cy}' x2='{cx + r_out}' y2='{cy}' stroke='{BLUE}' stroke-width='1.2' opacity='.7'/></g>")
    # 產業弧與標籤
    for s, a0, a1 in arcs:
        if a1 <= a0:
            continue
        rr = 178
        x0, y0 = cx + rr * math.cos(a0), cy + rr * math.sin(a0)
        x1, y1 = cx + rr * math.cos(a1 - 0.08), cy + rr * math.sin(a1 - 0.08)
        parts.append(f"<path d='M{x0:.1f},{y0:.1f} A{rr},{rr} 0 0 1 {x1:.1f},{y1:.1f}' fill='none' stroke='{INK}' stroke-width='2'/>")
        am = (a0 + a1 - 0.08) / 2
        lx, ly = cx + (rr + 0) * math.cos(am), cy + (rr + 0) * math.sin(am)
        parts.append(f"<text x='{lx:.1f}' y='{ly:.1f}' class='qt-sec' text-anchor='middle' dominant-baseline='middle' "
                     f"transform='translate({math.cos(am) * 14:.1f},{math.sin(am) * 14:.1f})'>{s}</text>")
    # 相關係數連線（真資料）：用 numpy 矩陣一次取上三角，
    # 不要逐對 corr.loc（121 檔＝7,260 對，pandas 逐格存取是整頁最慢的一段）
    codes = list(pos)
    pairs = []
    if len(codes) > 1 and corr is not None and not corr.empty:
        mat = corr.reindex(index=codes, columns=codes).to_numpy(dtype=float)
        iu = np.triu_indices(len(codes), 1)
        vals = mat[iu]
        keep = np.isfinite(vals) & (vals >= 0.6)
        pairs = [(float(vals[k]), codes[i], codes[j])
                 for k, (i, j) in enumerate(zip(iu[0], iu[1])) if keep[k]]
    pairs = sorted(pairs, reverse=True)[:160]  # 最多畫 160 條最強的連線
    for v, a, b in pairs:
                if True:
                    (x1, y1), (x2, y2) = pos[a], pos[b]
                    nchord = len(parts)
                    # 控制點＝兩點中點往圓心拉 55%：線會往內彎，但不會全部擠到圓心被白圓蓋住
                    qx = cx + ((x1 + x2) / 2 - cx) * 0.45
                    qy = cy + ((y1 + y2) / 2 - cy) * 0.45
                    parts.append(f"<path d='M{x1:.1f},{y1:.1f} Q{qx:.1f},{qy:.1f} {x2:.1f},{y2:.1f}' fill='none' pathLength='1' "
                                 f"class='qt-draw' style='animation-delay:{(nchord % 40) * 0.04:.2f}s' "
                                 f"stroke='#555' stroke-width='{0.4 + (v - 0.6) * 3:.2f}' opacity='{0.25 + (v - 0.6) * 1.2:.2f}'>"
                                 f"<title>{names.get(a, a)} × {names.get(b, b)} 相關 {v:.2f}</title></path>")
    # 節點
    tv = snap.set_index("代號")["成交值"]
    tv_rank = tv.rank(pct=True)
    placed = []  # 已放好的標籤方框，避免名字疊在一起
    ranked = snap.dropna(subset=["總分"])
    label_set = set(ranked.head(6)["代號"]) | set(ranked.tail(3)["代號"])

    def _label_pos(x, y, a, rad, text):
        w_txt = 10.0 * len(text)
        for push in (0, 9, 18, 27, 36):
            d = rad + 5 + push
            tx, ty = x + d * math.cos(a), y + d * math.sin(a)
            c = math.cos(a)
            x0 = tx if c > 0.15 else tx - w_txt if c < -0.15 else tx - w_txt / 2
            box = (x0, ty - 6, x0 + w_txt, ty + 6)
            if all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3] for b in placed):
                placed.append(box)
                return tx, ty
        placed.append(box)
        return tx, ty

    for _, row in snap.iterrows():
        c = row["代號"]
        if c not in pos:
            continue
        x, y = pos[c]
        chg = row["漲跌"]
        col = RED if chg > 0 else GREEN if chg < 0 else GRAY
        rad = (2.5 + tv_rank.get(c, 0.5) * 4) if len(snap) > 30 else (3.5 + tv_rank.get(c, 0.5) * 5)
        ring = (f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{rad + 3:.1f}' fill='none' stroke='{INK}' stroke-width='1.2'/>"
                f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{rad + 3:.1f}' fill='none' stroke='{INK}' stroke-width='1' class='qt-ping'/>") \
            if row["狀態"] == "進場候選" else ""
        if row.get("搜尋"):
            ring += f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{rad + 5:.1f}' fill='none' stroke='{BLUE}' stroke-width='2' class='qt-ping'/>"
        a = ang[c]
        show_label = (len(snap) <= 30 or row["狀態"] == "進場候選" or row.get("搜尋")
                      or c in label_set)
        tx, ty = _label_pos(x, y, a, rad, str(row["名稱"])) if show_label else (x, y)
        anchor = "start" if math.cos(a) > 0.15 else "end" if math.cos(a) < -0.15 else "middle"
        parts.append(
            f"<g class='qt-node' style='animation-delay:{len(parts) % 20 * 0.05:.2f}s'><title>{row['名稱']} {c}｜分數 {row['總分']:.0f}｜{row['狀態']}｜"
            f"今日 {chg * 100:+.2f}%</title>{ring}"
            f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{rad:.1f}' fill='{col}' stroke='#fff' stroke-width='1.5'/>"
            + (f"<text x='{tx:.1f}' y='{ty:.1f}' class='qt-lab' text-anchor='{anchor}' dominant-baseline='middle'>{row['名稱']}</text>"
               if show_label else "") + "</g>")
    n_in = int((snap["狀態"] == "進場候選").sum())
    n_w = int((snap["狀態"] == "觀察").sum())
    n_s = int((snap["狀態"] == "略過").sum())
    parts.append(f"<circle cx='{cx}' cy='{cy}' r='{r_in - 8}' fill='#fff' stroke='{INK}' stroke-width='1'/>")
    parts.append(f"<text x='{cx}' y='{cy - 18}' class='qt-c1' text-anchor='middle'>{n_in}</text>")
    parts.append(f"<text x='{cx}' y='{cy - 3}' class='qt-c2' text-anchor='middle'>進場候選</text>")
    parts.append(f"<text x='{cx}' y='{cy + 14}' class='qt-c3' text-anchor='middle'>觀察 {n_w}・略過 {n_s}</text>")
    parts.append("</svg>")
    return "".join(parts)


def line_chart(series_list, w=640, h=170, y_min=None, y_max=None, bands=(), y_fmt="{:.0f}",
               baseline=None, x_labels=True):
    """series_list: [(pd.Series, color, width, label)]，共用一個 y 軸。"""
    idx = series_list[0][0].index
    allv = np.concatenate([s.to_numpy(dtype=float) for s, *_ in series_list])
    allv = allv[np.isfinite(allv)]
    lo = y_min if y_min is not None else allv.min()
    hi = y_max if y_max is not None else allv.max()
    if baseline is not None:
        lo, hi = min(lo, baseline), max(hi, baseline)
    pad = (hi - lo) * 0.06 or 1
    lo, hi = (lo if y_min is not None else lo - pad), (hi if y_max is not None else hi + pad)
    L, R, T, B = 44, 8, 8, 18
    pw, ph = w - L - R, h - T - B
    n = len(idx)
    X = lambda i: L + i / max(n - 1, 1) * pw  # noqa: E731
    Y = lambda v: T + (1 - (v - lo) / (hi - lo)) * ph  # noqa: E731
    p = [f"<svg viewBox='0 0 {w} {h}' class='qt-chart'>"]
    for b0, b1, fill in bands:
        p.append(f"<rect x='{L}' y='{Y(b1):.1f}' width='{pw}' height='{Y(b0) - Y(b1):.1f}' fill='{fill}'/>")
    for t in np.linspace(lo, hi, 4):
        p.append(f"<line x1='{L}' x2='{w - R}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='#eee' stroke-width='1'/>"
                 f"<text x='{L - 4}' y='{Y(t) + 3:.1f}' class='qt-ax' text-anchor='end'>{y_fmt.format(t)}</text>")
    if baseline is not None:
        p.append(f"<line x1='{L}' x2='{w - R}' y1='{Y(baseline):.1f}' y2='{Y(baseline):.1f}' stroke='#333' stroke-dasharray='4 3' stroke-width='1'/>")
    for s, color, width, label in series_list:
        v = s.to_numpy(dtype=float)
        p.append(f"<polyline points='{_poly([X(i) for i in range(len(v))], [Y(x) for x in v])}' fill='none' pathLength='1' class='qt-draw' "
                 f"stroke='{color}' stroke-width='{width}' stroke-linejoin='round'><title>{label}</title></polyline>")
        last = v[np.isfinite(v)]
        if len(last):
            p.append(f"<circle cx='{X(len(v) - 1):.1f}' cy='{Y(last[-1]):.1f}' r='3' fill='{color}' stroke='#fff' stroke-width='1.5'/>"
                     f"<circle cx='{X(len(v) - 1):.1f}' cy='{Y(last[-1]):.1f}' r='3' fill='none' stroke='{color}' class='qt-ping'/>")
    if x_labels and n > 1 and hasattr(idx, "strftime"):
        dfmt = "%Y-%m" if (idx[-1] - idx[0]).days > 300 else "%m-%d"
        for i in (0, n // 2, n - 1):
            p.append(f"<text x='{X(i):.1f}' y='{h - 4}' class='qt-ax' text-anchor='{'start' if i == 0 else 'end' if i == n - 1 else 'middle'}'>"
                     f"{idx[i].strftime(dfmt)}</text>")
    p.append("</svg>")
    return "".join(p)


def mc_svg(mc, w=640, h=190):
    q, paths = mc["q"], mc["paths"]
    n = q.shape[1]
    lo = max(min(q[0].min(), 0.8), 0.2)
    hi = max(q[4].max(), 1.2)
    L, R, T, B = 38, 8, 8, 18
    pw, ph = w - L - R, h - T - B
    X = lambda i: L + i / (n - 1) * pw  # noqa: E731
    Y = lambda v: T + (1 - (min(max(v, lo), hi) - lo) / (hi - lo)) * ph  # noqa: E731
    p = [f"<svg viewBox='0 0 {w} {h}' class='qt-chart'>"]
    for t in np.linspace(lo, hi, 4):
        p.append(f"<line x1='{L}' x2='{w - R}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='#eee'/>"
                 f"<text x='{L - 4}' y='{Y(t) + 3:.1f}' class='qt-ax' text-anchor='end'>{(t - 1) * 100:+.0f}%</text>")
    for j, k in enumerate(range(0, len(paths), 16)):
        p.append(f"<polyline points='{_poly([X(i) for i in range(n)], [Y(v) for v in paths[k]])}' fill='none' stroke='#bdbdbd' "
                 f"stroke-width='.6' pathLength='1' class='qt-draw' style='animation-delay:{j * 0.08:.2f}s'/>")
    up = " ".join(f"{X(i):.1f},{Y(q[4, i]):.1f}" for i in range(n))
    dn = " ".join(f"{X(i):.1f},{Y(q[0, i]):.1f}" for i in reversed(range(n)))
    p.append(f"<polygon points='{up} {dn}' fill='rgba(37,125,224,.10)'><title>5%～95% 區間</title></polygon>")
    up = " ".join(f"{X(i):.1f},{Y(q[3, i]):.1f}" for i in range(n))
    dn = " ".join(f"{X(i):.1f},{Y(q[1, i]):.1f}" for i in reversed(range(n)))
    p.append(f"<polygon points='{up} {dn}' fill='rgba(37,125,224,.22)'><title>25%～75% 區間</title></polygon>")
    p.append(f"<line x1='{L}' x2='{w - R}' y1='{Y(1):.1f}' y2='{Y(1):.1f}' stroke='#333' stroke-dasharray='4 3'/>")
    p.append(f"<polyline points='{_poly([X(i) for i in range(n)], [Y(v) for v in q[2]])}' fill='none' stroke='{RED}' stroke-width='2' "
             f"pathLength='1' class='qt-draw' style='animation-delay:1.8s'><title>中位數路徑</title></polyline>")
    for i in (0, (n - 1) // 2, n - 1):
        p.append(f"<text x='{X(i):.1f}' y='{h - 4}' class='qt-ax' text-anchor='{'start' if i == 0 else 'end' if i == n - 1 else 'middle'}'>第 {i} 筆</text>")
    p.append("</svg>")
    return "".join(p)


def breadth_svg(br: pd.DataFrame, w=640, h=120):
    L, R, T, B = 38, 8, 8, 18
    pw, ph = w - L - R, h - T - B
    n = len(br)
    bw = pw / max(n, 1)
    Y = lambda v: T + (1 - v / 100) * ph  # noqa: E731
    p = [f"<svg viewBox='0 0 {w} {h}' class='qt-chart'>"]
    for t in (0, 50, 100):
        dash = 'stroke-dasharray="4 3"' if t == 50 else ""
        stroke = "#333" if t == 50 else "#eee"
        p.append(f"<line x1='{L}' x2='{w - R}' y1='{Y(t):.1f}' y2='{Y(t):.1f}' stroke='{stroke}' {dash}/>"
                 f"<text x='{L - 4}' y='{Y(t) + 3:.1f}' class='qt-ax' text-anchor='end'>{t}%</text>")
    for i, (d, v) in enumerate(br["站上月線%"].items()):
        col = RED if v >= 50 else GREEN
        p.append(f"<rect x='{L + i * bw + 1:.1f}' y='{Y(v):.1f}' width='{max(bw - 2, 1):.1f}' height='{Y(0) - Y(v):.1f}' "
                 f"fill='{col}' opacity='.75' class='qt-grow' style='animation-delay:{i * 0.015:.2f}s'><title>{d:%m-%d} 站上月線 {v:.0f}%</title></rect>")
    v60 = br["站上季線%"].to_numpy()
    p.append(f"<polyline points='{_poly([L + (i + .5) * bw for i in range(n)], [Y(v) for v in v60])}' fill='none' stroke='{INK}' stroke-width='1.6'><title>站上季線比例</title></polyline>")
    p.append(f"<text x='{L}' y='{h - 4}' class='qt-ax'>{br.index[0]:%m-%d}</text>"
             f"<text x='{w - R}' y='{h - 4}' class='qt-ax' text-anchor='end'>{br.index[-1]:%m-%d}</text></svg>")
    return "".join(p)


SEARCH_TAG = ' <span class="qt-tag" style="color:#257de0;border-color:#257de0">搜尋</span>'


def factor_bars(row):
    out = []
    for k in WEIGHTS:
        v = row[k] if np.isfinite(row[k]) else 0
        out.append(f"<span class='qt-fb' title='{k} {v:.0f}'><i style='height:{max(v, 4):.0f}%;"
                   f"background:{BLUE if v >= 50 else '#9ab9e6'}'></i></span>")
    return "<span class='qt-fbs'>" + "".join(out) + "</span>"


# =========================
# 版面
# =========================

CSS = """
<style>
.qt{background:#fff;color:#111;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Noto Sans Mono CJK TC",monospace;border:1.5px solid #111;font-variant-numeric:tabular-nums}
.qt *{box-sizing:border-box}
.qt-top{display:flex;flex-wrap:wrap;border-bottom:1.5px solid #111;font-size:11px;letter-spacing:.06em}
.qt-top span{padding:6px 10px;border-right:1px solid #d9d9d9;white-space:nowrap}
.qt-top b{font-weight:800}
.qt-live{color:#d50000;margin-right:5px;font-size:12px;animation:qtblink 1.6s infinite;text-shadow:0 0 4px rgba(213,0,0,.5)}
@keyframes qtblink{50%{opacity:.45}}
.qt-grid{display:grid;grid-template-columns:repeat(12,1fr)}
.qt-p{border-right:1px solid #d9d9d9;border-bottom:1px solid #d9d9d9;padding:10px 12px;min-width:0}
.qt-s4{grid-column:span 4}.qt-s5{grid-column:span 5}.qt-s6{grid-column:span 6}.qt-s7{grid-column:span 7}.qt-s8{grid-column:span 8}.qt-s12{grid-column:span 12}
.qt-h{display:flex;justify-content:space-between;gap:8px;font-size:10.5px;letter-spacing:.14em;color:#333;border-bottom:1px solid #e3e3e3;padding-bottom:5px;margin-bottom:8px;text-transform:uppercase}
.qt-h em{font-style:normal;color:#888;letter-spacing:.04em;text-transform:none}
.qt-tag{border:1px solid #111;padding:0 5px;font-size:9.5px;letter-spacing:.08em}
.qt-big{font-size:40px;font-weight:800;line-height:1.05;letter-spacing:-.02em}
.qt-kv{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px 10px;margin-top:8px}
.qt-kv div{font-size:10px;color:#666;letter-spacing:.06em}
.qt-kv b{display:block;font-size:16px;color:#111;letter-spacing:0;margin-top:1px}
.qt-note{font-size:10.5px;color:#666;line-height:1.6;margin-top:6px}
.qt-leg{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:10.5px;color:#444;margin:2px 0 4px}
.qt-leg i{display:inline-block;width:14px;height:2.5px;vertical-align:middle;margin-right:4px}
.qt-chart{width:100%;height:auto;display:block}
.qt-ax{font-size:10.5px;fill:#777}
.qt-ring{width:100%;max-width:440px;display:block;margin:0 auto}
.qt-spin{animation:qtspin 90s linear infinite}
@keyframes qtspin{to{transform:rotate(360deg)}}
.qt-lab{font-size:9.5px;fill:#222}
.qt-sec{font-size:10px;font-weight:700;fill:#111;letter-spacing:.1em}
.qt-c1{font-size:26px;font-weight:800;fill:#111}.qt-c2{font-size:9.5px;fill:#111;letter-spacing:.12em}.qt-c3{font-size:9px;fill:#777}
.qt-node:hover circle{stroke:#111}
.qt table{width:100%;border-collapse:collapse;font-size:11.5px}
.qt td,.qt th{padding:4px 4px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap;vertical-align:middle}
.qt th{font-size:9.5px;letter-spacing:.1em;color:#777;font-weight:600}
.qt .l{text-align:left}
.qt-score{display:inline-block;min-width:30px;text-align:center;color:#fff;font-weight:800;padding:3px 0;font-size:13px}
.qt-st{font-size:10px;padding:1px 5px;border:1px solid currentColor;letter-spacing:.06em}
.qt-fbs{display:inline-flex;gap:2px;align-items:flex-end;height:18px;vertical-align:middle}
.qt-fb{display:inline-flex;align-items:flex-end;width:6px;height:18px;background:#f0f0f0}
.qt-fb i{display:block;width:100%}
.qt-spark{vertical-align:middle}
.qt-heat td{text-align:center;font-size:10.5px;padding:3px 2px;border:1px solid #fff}
.qt-tape{font-size:10.5px;line-height:1.75;height:260px;overflow:hidden;position:relative}
.qt-roll{animation:qtroll 60s linear infinite}
.qt-tape:hover .qt-roll{animation-play-state:paused}
@keyframes qtroll{to{transform:translateY(-50%)}}
.qt-draw{stroke-dasharray:1;stroke-dashoffset:1;animation:qtdraw 1.8s ease-out forwards}
@keyframes qtdraw{to{stroke-dashoffset:0}}
.qt-sweep{animation:qtspin 6s linear infinite}
.qt-ping{transform-box:fill-box;transform-origin:center;animation:qtping 2.2s ease-out infinite}
@keyframes qtping{0%{transform:scale(1);opacity:.9}100%{transform:scale(2.4);opacity:0}}
.qt-node{animation:qtfade .6s ease-out both}
@keyframes qtfade{from{opacity:0}to{opacity:1}}
.qt-grow{transform-box:fill-box;transform-origin:bottom;animation:qtgrow .7s ease-out both}
@keyframes qtgrow{from{transform:scaleY(0)}to{transform:scaleY(1)}}
.qt-big{animation:qtfade 1s ease-out both}
@media (prefers-reduced-motion:reduce){.qt *{animation:none!important;stroke-dashoffset:0!important}}
.qt-tape div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-bottom:1px dotted #e3e3e3}
.qt-tape .b{color:#c62828;font-weight:700}.qt-tape .s{color:#2e7d32;font-weight:700}.qt-tape .d{color:#888}
.qt-foot{border-top:1.5px solid #111;padding:7px 12px;font-size:10.5px;letter-spacing:.05em;overflow-x:auto;white-space:nowrap}
.qt-scroll{overflow-x:auto}
.qt-tall{max-height:560px;overflow-y:auto}
.qt-tall th{position:sticky;top:0;background:#fff;z-index:1}
.qt-sbar{display:grid;grid-template-columns:52px 1fr 64px;gap:6px;align-items:center;font-size:11px;margin:5px 0}
.qt-sbar .t{height:12px;background:#f0f0f0;position:relative}
.qt-sbar .t i{position:absolute;left:0;top:0;bottom:0;background:#257de0;transform-origin:left;animation:qtgrowx .9s ease-out both}
.qt-sbar .t b{position:absolute;left:50%;top:-2px;bottom:-2px;border-left:1px dashed #333}
@keyframes qtgrowx{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.qt-ud{display:flex;height:10px;margin-top:2px}
.qt-ud i{display:block;height:100%}
.qt-gx{transform-origin:left;animation:qtgrowx .9s ease-out both}
.qt-mk{margin:6px 0 10px}
.qt-mk-h{display:flex;gap:12px;align-items:baseline;font-size:11px;margin-bottom:3px}
.qt-mk-h b{font-size:13px}
.qt-mk-f{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:10.5px;margin-top:3px;color:#555}
.qt-tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:3px}
.qt-tile{padding:6px 7px;min-height:58px;display:flex;flex-direction:column;justify-content:space-between;animation:qtfade .8s ease-out both}
.qt-tile b{font-size:12px}.qt-tile span{font-size:15px;font-weight:800}.qt-tile em{font-style:normal;font-size:9.5px;opacity:.85}
@media(max-width:900px){.qt-s4,.qt-s5,.qt-s6,.qt-s7,.qt-s8{grid-column:span 12}.qt-p{border-right:none}}
@media(max-width:640px){.qt-big{font-size:32px}.qt table{font-size:11px}.qt-hide-m{display:none}
.qt-top{font-size:10px;letter-spacing:.02em}.qt-top span{padding:4px 6px}
.qt-h{font-size:9.5px;letter-spacing:.08em}.qt-h em{display:none}}
</style>
"""


def _pct(x, d=1):
    return "—" if x is None or not np.isfinite(x) else f"{x * 100:+.{d}f}%"


def _col(x):
    return RED if x is not None and np.isfinite(x) and x > 0 else GREEN if x is not None and np.isfinite(x) and x < 0 else INK


MKT_COLOR = {"上市": "#1458a8", "上櫃": "#7b1fa2", "興櫃": "#b26a00", "自選": "#257de0"}


# =========================
# 重計算快取（只加速，不改任何數字或畫面）
# 以前每切一次「分數階梯市場／焦點股票」，整頁都重算：121 檔因子排名＋
# 121 檔各跑一次策略回測＋蒙地卡羅。這些結果只跟行情資料（和策略）有關，
# 跟切換的市場/焦點無關，所以用行情指紋當 key 快取，資料變了指紋就變。
# =========================
_PARTS_CACHES = {"panel": {}, "portfolio": {}}
_PARTS_LOCKS = {}
_PARTS_LOCK = _threading.Lock()
_PARTS_TTL = 1800  # 跟 load_universe 的 SWR 週期一致；指紋相同才會命中
_PARTS_MAX = 4     # 每種最多留 4 份，避免記憶體一直長


def _prices_key(prices, meta):
    items = []
    for c in sorted(prices):
        df = prices[c]
        if len(df):
            items.append((c, len(df), str(df.index[0]), str(df.index[-1]),
                          round(float(np.nansum(df["Close"].to_numpy(dtype=float))), 4),
                          round(float(np.nansum(df["Volume"].to_numpy(dtype=float))), 2),
                          round(float(df["Close"].iloc[-1]), 6)))
        else:
            items.append((c, 0))
    core = tuple(meta["core"])
    meta_key = (core,
                tuple(meta["names"].get(c, c) for c in core),
                tuple(meta["sectors"].get(c, "") for c in core),
                tuple(meta.get("market", {}).get(c, "") for c in core))
    return (tuple(items), meta_key)


def _cached_parts(kind, key, compute):
    cache = _PARTS_CACHES[kind]
    with _PARTS_LOCK:
        ent = cache.get(key)
        if ent is not None and _time.time() - ent[0] <= _PARTS_TTL:
            return ent[1]
        lock = _PARTS_LOCKS.setdefault((kind, key), _threading.Lock())
    # single-flight：暖機和使用者同時要同一份時只算一次，其他人等同一份
    with lock:
        with _PARTS_LOCK:
            ent = cache.get(key)
            if ent is not None and _time.time() - ent[0] <= _PARTS_TTL:
                return ent[1]
        try:
            val = compute()
        except Exception:
            with _PARTS_LOCK:
                _PARTS_LOCKS.pop((kind, key), None)
            raise
        with _PARTS_LOCK:
            cache[key] = (_time.time(), val)
            while len(cache) > _PARTS_MAX:
                cache.pop(next(iter(cache)))
            _PARTS_LOCKS.pop((kind, key), None)
        return val


def _panel_parts(prices, meta, extra_names, base_key=None):
    """因子面板＋快照＋相關＋寬度＋市場狀態（只跟行情有關）。"""
    def compute():
        panel = factor_panel(prices, meta["core"])
        snap = snapshot(prices, panel, extra_names, meta)
        corr = correlations(panel)
        br = breadth(panel)
        reg, reg_col = regime(prices, br)
        return panel, snap, corr, br, reg, reg_col
    key = (base_key or _prices_key(prices, meta), tuple(sorted(extra_names.items())))
    return _cached_parts("panel", key, compute)


def _portfolio_parts(prices, meta, strategy, params, base_key=None):
    """組合回測＋蒙地卡羅（只跟行情和策略有關，跟焦點/階梯市場無關）。"""
    def compute():
        res, bench_eq, m = portfolio_backtest(prices, strategy, params, core=meta["core"])
        trades = res["trades"]
        mc = monte_carlo(trades["報酬率%"]) if len(trades) else None
        return res, bench_eq, m, mc
    key = (base_key or _prices_key(prices, meta), strategy, tuple(sorted(params.items())))
    return _cached_parts("portfolio", key, compute)


def build_html(prices, strategy, params, focus, paper=None, now=None, extra_names=None, meta=None,
               market=None, ladder_market="全部", us=None, us_idx=None, market_status=None):
    extra_names = extra_names or {}
    meta = meta or default_meta()
    NAMES_ = {**meta["names"], **extra_names}
    _base_key = _prices_key(prices, meta)  # 指紋只算一次，兩份快取共用
    panel, snap, corr, br, reg, reg_col = _panel_parts(prices, meta, extra_names, _base_key)
    res, bench_eq, m, mc = _portfolio_parts(prices, meta, strategy, params, _base_key)
    date = snap.attrs["date"]
    now = now or pd.Timestamp.now(tz="Asia/Taipei")
    esc = _html.escape
    ptxt = "／".join(f"{v:g}" for v in params.values())

    # --- 頂列 ---
    n_extra = int(snap["搜尋"].sum())
    n_extra_txt = f"＋搜尋 {n_extra}" if n_extra else ""
    top = (f"<div class='qt-top'><span><span class='qt-live'>●</span><b>J QUANT TERMINAL</b></span>"
           f"<span>{date:%m-%d} 收盤</span><span>宇宙 {len(snap) - n_extra} 檔{n_extra_txt}</span>"
           f"<span>市場狀態 <b style='color:{reg_col}'>{reg}</b></span>"
           f"<span class='qt-hide-m'>平均分數 <b>{snap['總分'].mean():.0f}</b></span>"
           f"<span>策略 <b>{esc(strategy)} {ptxt}</b></span>"
           f"<span class='qt-hide-m'>更新 {now:%H:%M}</span><span>非實盤</span></div>")

    # --- 組合績效 ---
    eq = res["equity"]
    eq_ret = eq / eq.iloc[0] - 1
    vs = m["總報酬"] - m["基準總報酬"] if np.isfinite(m["基準總報酬"]) else float("nan")
    series = [((eq / eq.iloc[0] - 1) * 100, BLUE, 2, "策略組合")]
    if bench_eq is not None:
        series.append(((bench_eq / bench_eq.iloc[0] - 1) * 100, "#f47230", 1.6, "0050 買進持有"))
    wallet = (
        f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 組合績效 · 大型股等權</span><em>近 2 年回測</em></div>"
        f"<div class='qt-big' style='color:{_col(eq_ret.iloc[-1])}'>{_pct(eq_ret.iloc[-1])}</div>"
        f"<div class='qt-note' style='margin-top:2px'>策略總報酬 · 相對 0050 <b style='color:{_col(vs)}'>{_pct(vs)}</b></div>"
        f"<div class='qt-kv'><div>年化<b>{_pct(m['年化報酬'])}</b></div><div>最大回撤<b>{_pct(m['最大回撤'])}</b></div>"
        f"<div>夏普<b>{m['夏普值']:.2f}</b></div><div>交易<b>{m['交易次數']:,}</b></div>"
        f"<div>勝率<b>{(m['勝率'] * 100 if np.isfinite(m['勝率']) else float('nan')):.0f}%</b></div>"
        f"<div>獲利因子<b>{m['獲利因子']:.2f}</b></div></div>"
        f"<div class='qt-leg' style='margin-top:10px'><span><i style='background:{BLUE}'></i>策略組合</span>"
        f"<span><i style='background:#f47230'></i>0050 買進持有</span></div>"
        + line_chart(series, w=340, h=150, y_fmt="{:+.0f}%", baseline=0) +
        "<div class='qt-note'>每檔分配相同資金各自執行策略，已扣台股手續費 6 折、證交稅、滑價。</div></div>")

    # --- 掃描環 ---
    ring = (f"<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 掃描環 · SCAN RING</span>"
            f"<em>離圓心越遠分數越高・連線＝60 日相關 ≥ 0.6</em></div>{ring_svg(snap, corr, names=NAMES_)}"
            f"<div class='qt-leg' style='justify-content:center'><span><i style='background:{RED};height:8px;width:8px;border-radius:50%'></i>今日上漲</span>"
            f"<span><i style='background:{GREEN};height:8px;width:8px;border-radius:50%'></i>今日下跌</span>"
            f"<span>○ 外框＝進場候選</span><span>圓點大小＝成交值</span><span style='color:{RED}'>-- 進場門檻 {ENTRY}</span></div></div>")

    # --- 分數階梯 ---
    rows = []
    lsnap = snap if ladder_market == "全部" else snap[snap["市場"].isin([ladder_market, "自選"])]
    for _, r in lsnap.iterrows():
        sc = r["總分"]
        bg = GREEN if r["狀態"] == "進場候選" else "#b26a00" if r["狀態"] == "觀察" else RED
        stc = {"進場候選": GREEN, "觀察": "#b26a00", "略過": RED}.get(r["狀態"], MUTED)
        rows.append(
            f"<tr><td class='l'><span class='qt-score' style='background:{bg}'>{sc:.0f}</span></td>"
            f"<td class='l'><b>{esc(str(r['名稱']))}</b> <span style='color:#888'>{esc(str(r['代號']))}</span>"
            f" <span class='qt-tag' style='color:{MKT_COLOR.get(r['市場'], MUTED)};border-color:{MKT_COLOR.get(r['市場'], MUTED)}'>"
            f"{'搜尋' if r['搜尋'] else r['市場']}</span></td>"
            f"<td>{factor_bars(r)}</td><td class='qt-hide-m'>{spark(r['走勢'])}</td>"
            f"<td>{r['收盤']:,.2f}</td><td style='color:{_col(r['漲跌'])}'>{_pct(r['漲跌'], 2)}</td>"
            f"<td><span class='qt-st' style='color:{stc}'>{r['狀態']}</span></td></tr>")
    ladder = (f"<div class='qt-p qt-s12'><div class='qt-h'><span>◆ 分數階梯 · SCORE LADDER</span>"
              f"<em>{ladder_market}・{len(lsnap)} 檔（上市 {int((snap['市場'] == '上市').sum())}／上櫃 {int((snap['市場'] == '上櫃').sum())}）・可上下捲動</em></div><div class='qt-scroll qt-tall'><table>"
              f"<tr><th class='l'>分數</th><th class='l'>標的</th><th>因子</th><th class='qt-hide-m'>30 日</th>"
              f"<th>收盤</th><th>今日</th><th>狀態</th></tr>{''.join(rows)}</table></div>"
              f"<div class='qt-note'>分數＝當天跟其他標的比的百分位：趨勢（離季線）35%、動能（60 日漲幅）30%、"
              f"量能（5 日/20 日均量）20%、低波動 15%。≥{ENTRY} 且站上月線＝進場候選，≥{WATCH}＝觀察。"
              f"規則式評分，不是買賣建議。</div></div>")

    # --- 訊號強度 ---
    fs = panel["總分"][focus].dropna().tail(120) if focus in panel["總分"] else pd.Series(dtype=float)
    fp = panel["_close"][focus].reindex(fs.index) if len(fs) else fs
    osc = ""
    if len(fs) > 5:
        fname = esc(NAMES_.get(focus, focus))
        osc = (f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 訊號強度 · {fname}</span>"
               f"<em>近 120 日分數</em></div>"
               f"<div class='qt-kv' style='margin:0 0 6px'><div>目前分數<b>{fs.iloc[-1]:.0f}</b></div>"
               f"<div>20 日前<b>{fs.iloc[-21] if len(fs) > 21 else float('nan'):.0f}</b></div>"
               f"<div>120 日平均<b>{fs.mean():.0f}</b></div></div>"
               + line_chart([(fs, INK, 1.8, "分數")], w=340, h=150, y_min=0, y_max=100,
                            bands=[(ENTRY, 100, "rgba(46,125,50,.08)"), (0, WATCH, "rgba(198,40,40,.06)")]) +
               "<div class='qt-leg'><span><i style='background:rgba(46,125,50,.35);height:8px'></i>進場區 ≥70</span>"
               "<span><i style='background:rgba(198,40,40,.25);height:8px'></i>略過區 &lt;55</span></div>"
               + line_chart([(fp, BLUE, 1.4, "收盤價")], w=340, h=90, y_fmt="{:,.0f}", x_labels=True) +
               "<div class='qt-note'>上：分數（0~100）；下：同期收盤價。分開畫，不共用兩種刻度。</div></div>")

    # --- 蒙地卡羅 ---
    if mc:
        mc_html = (f"<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 出場模擬 · MONTE CARLO</span>"
                   f"<em>{mc['n']} 筆歷史交易重抽 400 條 × 50 筆</em></div>"
                   f"<div class='qt-kv' style='margin:0 0 6px'><div>獲利機率<b>{mc['p_win'] * 100:.0f}%</b></div>"
                   f"<div>中位數<b style='color:{_col(mc['med'])}'>{_pct(mc['med'])}</b></div>"
                   f"<div>最差 5%<b style='color:{_col(mc['p5'])}'>{_pct(mc['p5'])}</b></div></div>"
                   + mc_svg(mc, w=460, h=200) +
                   f"<div class='qt-leg'><span><i style='background:{RED}'></i>中位數</span>"
                   f"<span><i style='background:rgba(37,125,224,.45);height:8px'></i>25%～75%</span>"
                   f"<span><i style='background:rgba(37,125,224,.2);height:8px'></i>5%～95%</span>"
                   f"<span><i style='background:#bdbdbd'></i>抽樣路徑</span></div>"
                   "<div class='qt-note'>假設未來 50 筆交易的報酬分布跟過去一樣（每筆全額複利），用來看運氣好壞的範圍。</div></div>")
    else:
        mc_html = ("<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 出場模擬 · MONTE CARLO</span></div>"
                   "<div class='qt-note'>交易筆數不足 5 筆，不做模擬。</div></div>")

    # --- 市場寬度 ---
    breadth_html = (f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 市場寬度 · BREADTH</span><em>近 60 日</em></div>"
                    f"<div class='qt-kv' style='margin:0 0 6px'><div>站上月線<b>{br['站上月線%'].iloc[-1]:.0f}%</b></div>"
                    f"<div>站上季線<b>{br['站上季線%'].iloc[-1]:.0f}%</b></div><div>狀態<b style='color:{reg_col}'>{reg}</b></div></div>"
                    + breadth_svg(br, w=340, h=130) +
                    f"<div class='qt-leg'><span><i style='background:{RED};height:8px;opacity:.75'></i>站上月線 ≥50%</span>"
                    f"<span><i style='background:{GREEN};height:8px;opacity:.75'></i>&lt;50%</span>"
                    f"<span><i style='background:{INK}'></i>站上季線比例</span></div>"
                    "<div class='qt-note'>狀態：0050 在季線上且 ≥60% 站上季線＝多頭；反之 ≤40%＝空頭；其餘盤整。</div></div>")

    # --- 因子熱度 ---
    top10 = snap.head(10)
    heat_rows = []
    for _, r in top10.iterrows():
        cells = []
        for k in WEIGHTS:
            v = r[k] if np.isfinite(r[k]) else 0
            a = 0.08 + v / 100 * 0.85
            tc = "#fff" if v >= 60 else "#111"
            cells.append(f"<td style='background:rgba(20,88,168,{a:.2f});color:{tc}'>{v:.0f}</td>")
        heat_rows.append(f"<tr><td class='l' style='text-align:left'>{r['名稱']}</td>{''.join(cells)}</tr>")
    heat = (f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 因子熱度 · 前 10</span><em>百分位 0~100</em></div>"
            f"<table class='qt-heat'><tr><th class='l'>標的</th>{''.join(f'<th>{k}</th>' for k in WEIGHTS)}</tr>{''.join(heat_rows)}</table>"
            f"<div class='qt-note'>顏色越深＝該因子在 {len(snap)} 檔中越前面。</div></div>")

    # --- 產業強弱 ---
    sec_rows = []
    for sec in snap["產業"].unique():
        g = snap[snap["產業"] == sec]
        if g.empty:
            continue
        avg = g["總分"].mean()
        up = int((g["漲跌"] > 0).sum()); dn = int((g["漲跌"] < 0).sum()); fl = len(g) - up - dn
        chg = g["漲跌"].mean()
        sec_rows.append((avg, sec, len(g), up, dn, fl, chg))
    sec_html = []
    # 產業多時只列家數最多的 10 個（其餘看下方「產業熱度・全市場」）
    sec_rows = sorted(sorted(sec_rows, key=lambda r: -r[2])[:10], reverse=True)
    for avg, sec, n, up, dn, fl, chg in sec_rows:
        sec_html.append(
            f"<div class='qt-sbar'><span><b>{sec}</b> <span style='color:#888'>{n}</span></span>"
            f"<span><span class='t' title='平均分數 {avg:.0f}'><i style='width:{avg:.0f}%'></i><b></b></span>"
            f"<span class='qt-ud' title='上漲 {up}・平盤 {fl}・下跌 {dn}'>"
            f"<i style='flex:{up};background:{RED}'></i><i style='flex:{fl};background:#ccc'></i><i style='flex:{dn};background:{GREEN}'></i></span></span>"
            f"<span style='text-align:right'>{avg:.0f} 分<br><span style='color:{_col(chg)}'>{_pct(chg, 2)}</span></span></div>")
    n_up = int((snap["漲跌"] > 0).sum()); n_dn = int((snap["漲跌"] < 0).sum())
    sector = (f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 產業強弱 · 宇宙內</span><em>家數最多的 10 個產業・依平均分數排序</em></div>"
              f"<div class='qt-kv' style='margin:0 0 6px'><div>上漲<b style='color:{RED}'>{n_up}</b></div>"
              f"<div>下跌<b style='color:{GREEN}'>{n_dn}</b></div><div>平盤<b>{len(snap) - n_up - n_dn}</b></div></div>"
              + "".join(sec_html) +
              "<div class='qt-note'>藍條＝產業平均分數（虛線 50＝中間）；下方細條＝今日上漲／平盤／下跌檔數比例；右側＝平均漲跌幅。</div></div>")

    # --- 全市場（上市/上櫃/興櫃）＋產業熱度 ---
    mkt_html = ""
    heat_ind = ""
    esb_html = ""
    if market is not None and len(market):
        import market_data as md
        sm = md.summary(market)
        usum = md.us_summary(us)
        if usum:
            sm = pd.concat([sm, pd.DataFrame([usum])], ignore_index=True)
        bars = []
        for _, r in sm.iterrows():
            n = max(r["家數"], 1)
            bars.append(
                f"<div class='qt-mk'><div class='qt-mk-h'><b>{r['市場']}</b><span>{r['家數']:,} 檔</span>"
                f"<span>成交值 <b>{r['成交值億']:,.0f}</b> {'億美元' if r['市場'] == '美股' else '億'}</span></div>"
                f"<div class='qt-ud' style='height:14px' title='上漲 {r['上漲']}・平盤 {r['平盤']}・下跌 {r['下跌']}'>"
                f"<i class='qt-gx' style='flex:{r['上漲']};background:{RED}'></i><i class='qt-gx' style='flex:{r['平盤']};background:#ccc'></i>"
                f"<i class='qt-gx' style='flex:{r['下跌']};background:{GREEN}'></i></div>"
                f"<div class='qt-mk-f'><span style='color:{RED}'>漲 {r['上漲']}（{r['上漲'] / n * 100:.0f}%）</span>"
                f"<span>平 {r['平盤']}</span><span style='color:{GREEN}'>跌 {r['下跌']}（{r['下跌'] / n * 100:.0f}%）</span>"
                + (f"<span>漲停 {r['漲停']}・跌停 {r['跌停']}</span>" if r["市場"] in ("上市", "上櫃")
                   else "<span>無漲跌幅限制</span>" if r["市場"] == "興櫃" else "<span>約 100 檔大型股</span>")
                + "</div></div>")
        tot = int(sm["家數"].sum())
        idx_html = ""
        if us_idx is not None and len(us_idx):
            idx_html = "<div class='qt-kv' style='grid-template-columns:repeat(4,minmax(0,1fr));margin:2px 0 8px'>" + "".join(
                f"<div>{r['名稱']}<b style='color:{_col(r['漲跌幅'])}'>{r['漲跌幅']:+.2f}%</b>"
                f"<span style='font-size:10px;color:#888'>{r['收盤']:,.0f}</span></div>" for _, r in us_idx.iterrows()) + "</div>"
        miss_txt = ""
        if market_status:
            miss = [k for k in ("上市", "上櫃", "興櫃") if market_status.get(k) is None]
            if miss:
                why = "；".join(f"{k}：{v}" for k, v in market_status.get("_errors", {}).items() if v)
                miss_txt = f"<div class='qt-note' style='color:#b26a00'>⚠ {'、'.join(miss)} 這次抓不到（{esc(why)}），稍後會自動重試。</div>"
        mkt_html = (f"<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 全市場 · 上市／上櫃／興櫃／美股</span>"
                    f"<em>{tot:,} 檔股票（不含 ETF）</em></div>{idx_html}{''.join(bars)}{miss_txt}"
                    "<div class='qt-note'>證交所、櫃買中心當日公開行情。興櫃以最新成交價對前一日均價計算，成交值為均價×股數估算。</div></div>")
        ih = md.industry_heat(market).head(24)
        tiles = []
        for ind, r in ih.iterrows():
            v = r["平均漲跌幅"]
            a = min(abs(v) / 4, 1) * 0.85 + 0.08
            bg = f"rgba(198,40,40,{a:.2f})" if v > 0 else f"rgba(46,125,50,{a:.2f})" if v < 0 else "#eee"
            fg = "#fff" if a > 0.45 else "#111"
            tiles.append(f"<div class='qt-tile' style='background:{bg};color:{fg}' title='{ind}：{int(r['家數'])} 檔，"
                         f"上漲比例 {r['上漲比例']:.0f}%，成交值 {r['成交值億']:,.0f} 億'>"
                         f"<b>{ind}</b><span>{v:+.2f}%</span><em>{int(r['家數'])} 檔・{r['成交值億']:,.0f} 億</em></div>")
        esb = market[(market["市場"] == "興櫃") & (market["類型"] == "股票")].nlargest(10, "成交值")
        esb_rows = "".join(
            f"<tr><td class='l'><b>{esc(str(r['名稱']))}</b> <span style='color:#888'>{r['代號']}</span></td>"
            f"<td class='l' style='color:#888'>{esc(str(r['產業']))}</td><td>{r['收盤']:,.2f}</td>"
            f"<td style='color:{_col(r['漲跌幅'])}'>{r['漲跌幅']:+.2f}%</td><td>{r['成交值'] / 1e8:,.2f}</td></tr>"
            for _, r in esb.iterrows())
        esb_html = (f"<div class='qt-p qt-s5'><div class='qt-h'><span>◆ 興櫃熱門 · 成交值前 10</span>"
                    f"<span class='qt-tag' style='color:{MKT_COLOR['興櫃']};border-color:{MKT_COLOR['興櫃']}'>興櫃</span></div>"
                    f"<div class='qt-scroll'><table><tr><th class='l'>標的</th><th class='l'>產業</th><th>最新</th><th>漲跌</th><th>成交值(億)</th></tr>"
                    f"{esb_rows}</table></div><div class='qt-note'>興櫃沒有可用的長期日K，所以不進分數排名，只看當日熱度。"
                    "漲跌＝最新成交價對前一日均價。</div></div>") if len(esb) else ""
        heat_ind = (f"<div class='qt-p qt-s12'><div class='qt-h'><span>◆ 產業熱度 · 全市場</span>"
                    f"<em>依成交值排序前 {len(ih)} 個產業・顏色＝平均漲跌幅</em></div>"
                    f"<div class='qt-tiles'>{''.join(tiles)}</div></div>")

    # --- 交易紀錄帶 ---
    tape_lines = []
    o = res["orders"]
    if len(o):
        o = o.sort_values("日期", ascending=False).head(24)
        for _, r in o.iterrows():
            cls = "b" if r["動作"] == "買進" else "s"
            tag = "BUY " if r["動作"] == "買進" else "SELL"
            tape_lines.append(f"<div><span class='d'>{pd.Timestamp(r['日期']):%Y-%m-%d}</span> <span class='{cls}'>{tag}</span> "
                              f"{r['代號']} {NAMES_.get(r['代號'], '')} @{r['價格']:,.2f} × {r['股數']:,.0f} "
                              f"<span class='d'>{r['原因']}</span></div>")
    tape = (f"<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 交易紀錄帶 · TRADE TAPE</span>"
            f"<em>策略最近 24 筆委託（回測）・游標移上去暫停</em></div><div class='qt-tape'><div class='qt-roll'>"
            + ("".join(tape_lines) * 2 if tape_lines else "<div class='d'>沒有委託</div>") + "</div></div></div>")

    # --- 模擬盤帳本＋研究紀錄 ---
    paper = paper or {}
    p_open, p_closed = paper.get("open_positions", []), paper.get("closed_trades", [])
    ledger = (f"<div class='qt-p qt-s7'><div class='qt-h'><span>◆ 模擬盤帳本 · V2 PAPER</span><span class='qt-tag'>研究中</span></div>"
              f"<div class='qt-kv' style='margin:0'><div>起始日<b>{esc(str(paper.get('start_date', '—')))}</b></div>"
              f"<div>已平倉<b>{len(p_closed)}</b></div><div>持倉<b>{len(p_open)}</b></div></div>"
              f"<div class='qt-note'>{'樣本 &lt; 30 筆，勝率與期望值累積中，不下結論。' if len(p_closed) < 30 else ''}"
              "帳本檔 paper_trades.json，沒有成交就不畫曲線、不造假。</div>"
              "<div class='qt-h' style='margin-top:10px'><span>◆ 研究紀錄 · LOG</span></div>"
              "<div class='qt-note' style='margin:0'>12-18 波段回測 v1 全市場 6,057 筆：勝率 18.7%、淨期望值 -1.08%/筆 → 負期望，未證明有效。<br>"
              "12-18 五條件嚴格版 20 檔大型股：41 次訊號、扣成本 +1.53%/次，前後半段不穩 → 未證明有效。<br>"
              "12-18 v2 過濾＋確認進場：歷史 +0.24%~+1.17%/筆，參數經全樣本挑選 → 以模擬盤累積樣本外驗證。</div></div>")

    foot = ("<div class='qt-foot'>RISK ▸ 只做多 · 隔日開盤成交 · 已扣手續費證交稅滑價 · 樣本 &lt;30 不下結論 · "
            "負期望不上實盤 · 不連券商不下單 · 規則式評分非投資建議 · 資料 Yahoo Finance 還原日K（非官方，可能延遲）</div>")

    if mkt_html:
        sector_full = sector  # 宇宙內產業強弱（s5）跟全市場（s7）同一列
        body = (top + "<div class='qt-grid'>" + mkt_html + (esb_html or sector_full) + heat_ind
                + ring + wallet + ladder + osc + mc_html + (sector_full if esb_html else "") + tape
                + breadth_html + ledger + heat.replace("qt-s5", "qt-s12", 1) + "</div>" + foot)
    else:
        body = (top + "<div class='qt-grid'>" + ring + wallet + ladder + osc + mc_html + sector + tape
                + breadth_html + ledger + heat.replace("qt-s5", "qt-s12", 1) + "</div>" + foot)
    return CSS + f"<div class='qt'>{body}</div>", dict(snap=snap, metrics=m, mc=mc, regime=reg)


def _load_paper():
    try:
        return json.loads((Path(__file__).resolve().parent / "paper_trades.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _add_symbol(code: str):
    """把搜尋到的代號加進比較清單並設為焦點；成功回傳 True。"""
    code = code.strip().upper()
    if code in (st.session_state.get("qt_core") or NAMES):
        st.session_state["qt_focus_code"] = code
        left = [r for r in st.session_state.get("qt_cands") or [] if r["代號"] != code]
        st.session_state["qt_cands"] = left or None
        return True
    got = load_symbol(code)
    if got is None:
        st.session_state["qt_msg"] = f"查不到 {code} 的兩年日K（興櫃股票、或上市未滿半年的股票沒有足夠歷史資料）。"
        return False
    c = got[0]
    ex = [e for e in st.session_state["qt_extra"] if e != c] + [c]
    st.session_state["qt_extra"] = ex[-5:]
    st.session_state["qt_focus_code"] = c
    left = [r for r in st.session_state.get("qt_cands") or [] if r["代號"] != c]
    st.session_state["qt_cands"] = left or None
    return True


def render(name_lookup=None):
    """name_lookup：額外的代號→名稱（可省略，預設用官方名單）。"""
    import re as _re
    try:
        table = name_table()
    except Exception:  # noqa: BLE001
        table = pd.DataFrame(columns=["代號", "名稱", "市場"])
    lookup = dict(zip(table["代號"], table["名稱"]))
    lookup.update(name_lookup or {})
    names = [n for n in bt.STRATEGIES if n != "買進持有"]
    st.session_state.setdefault("qt_extra", [])
    try:
        meta = dynamic_universe()
    except Exception:  # noqa: BLE001
        meta = default_meta()
    st.session_state["qt_core"] = meta["core"]
    with st.form("qt_search", clear_on_submit=True, border=False):
        s1, s2 = st.columns([4, 1])
        q = s1.text_input("查詢股票", placeholder="輸入代號或中文名稱（如 長榮、00878、輝達、NVDA）",
                          label_visibility="collapsed", max_chars=12, icon=":material/search:")
        go_ = s2.form_submit_button("查詢", width="stretch")
    if go_ and q.strip():
        q = q.strip()
        if not _re.match(r"^[\u4e00-\u9fffA-Za-z0-9.^\- ]{1,12}$", q):
            st.warning("只能輸入中英文、數字與 . - ^，最多 12 字。")
        else:
            hits = find_stocks(q, table)
            exact = hits[(hits["代號"].str.upper() == q.upper()) | (hits["名稱"].str.upper() == q.upper())]
            if len(exact) == 1 or len(hits) == 1:
                pick = (exact if len(exact) == 1 else hits).iloc[0]
                others = hits[hits["代號"] != pick["代號"]]
                # 例如「長榮」直接加入長榮，同時列出長榮航、長榮鋼讓你選
                st.session_state["qt_cands"] = others.to_dict("records") if len(others) else None
                st.session_state["qt_cands_q"] = q
                st.session_state["qt_cands_also"] = True
                with st.spinner(f"查詢 {pick['名稱']} {pick['代號']}…"):
                    _add_symbol(pick["代號"])
            elif len(hits) > 1:
                st.session_state["qt_cands"] = hits.to_dict("records")
                st.session_state["qt_cands_q"] = q
                st.session_state["qt_cands_also"] = False
            elif _re.match(r"^[A-Z0-9.^-]{1,12}$", q.upper()):
                with st.spinner(f"查詢 {q.upper()}…"):
                    _add_symbol(q.upper())  # 名單裡沒有的代號（例如其他美股）也試著直接抓
            else:
                st.warning(f"找不到名稱含「{q}」的股票，可以改用代號查詢。")
    if st.session_state.get("qt_msg"):
        st.warning(st.session_state.pop("qt_msg"))
    cands = st.session_state.get("qt_cands")
    if cands:
        _qq = st.session_state.get("qt_cands_q", "")
        st.caption(f"名稱也含「{_qq}」的還有 {len(cands)} 檔，點一下加入：" if st.session_state.get("qt_cands_also")
                   else f"「{_qq}」找到 {len(cands)} 檔，點一下加入：")
        cols = st.columns(min(len(cands), 4))
        for i, r in enumerate(cands):
            cols[i % len(cols)].button(f"{r['名稱']} {r['代號']}", key=f"qt_cand_{r['代號']}",
                                       on_click=_add_symbol, args=(r["代號"],), width="stretch")
    name_lookup = lookup
    extras = st.session_state["qt_extra"]
    if extras:
        st.caption("已加入比較：" + "、".join(f"{name_lookup.get(e, e)} {e}" for e in extras) + "（最多 5 檔）")
        if st.button("清除搜尋加入的股票", key="qt_clear"):
            st.session_state["qt_extra"] = []
            st.session_state.pop("qt_focus_code", None)
            st.rerun()
    focus_opts = ([f"{meta['names'].get(c, c)} {c}" for c in meta["core"]]
                  + [f"{name_lookup.get(e, e)} {e}" for e in extras])
    fc = st.session_state.pop("qt_focus_code", None)
    if fc:
        st.session_state["qt_focus"] = next((o for o in focus_opts if o.endswith(" " + fc)), focus_opts[0])
    if st.session_state.get("qt_focus") not in focus_opts:
        st.session_state.pop("qt_focus", None)
    live = market_open()

    # 控制項跟看板放同一個 fragment：切策略/焦點/階梯市場時只重跑這一塊，
    # 不重跑整支 app（導覽、登入檢查、名單、政策頁尾都不用再算再傳一次）。
    # 畫面位置與順序不變。
    @st.fragment(run_every=60 if live else None)
    def _board():
        c1, c2 = st.columns(2)
        ladder_market = st.segmented_control("分數階梯要看哪個市場", ["全部", "上市", "上櫃"], default="全部",
                                             key="qt_ladder_mkt") or "全部"
        strategy = c1.selectbox("策略", names, key="qt_strategy")
        focus = c2.selectbox("焦點股票", focus_opts, key="qt_focus").split()[-1]
        params = {k: d for k, _, d, *_ in bt.STRATEGIES[strategy]["params"]}
        # 三份資料互不相依，平行抓：冷啟動等最慢的那一份就好，不用三段時間相加。
        # 抓取函式都是 SWR 快取，暖機正在抓時會共用同一份（single-flight），不重複打。
        import market_data as md
        from concurrent.futures import ThreadPoolExecutor
        with st.spinner(f"下載 {len(meta['core'])} 檔日K、計算因子與回測…（第一次約需 20～40 秒）"):
            with ThreadPoolExecutor(max_workers=3) as pool:
                f_prices = pool.submit(load_universe, tuple(meta["sym"][c] for c in meta["core"]))
                f_market = pool.submit(md.full_market)
                f_us = pool.submit(md.us_market)
                try:
                    prices = dict(f_prices.result())
                except Exception as e:  # noqa: BLE001
                    prices = {}
                    st.caption(f"下載失敗：{type(e).__name__}")
                try:
                    market, market_status = f_market.result()
                    us, us_idx = f_us.result()
                except Exception:  # noqa: BLE001
                    market, us, us_idx, market_status = None, None, None, None
        if len(prices) < 10:
            st.error("行情資料暫時抓不到（Yahoo Finance），本頁不顯示假資料。請稍後按右上角「更新」。")
            return
        for e in extras:
            got = load_symbol(e)
            if got:
                prices[got[0]] = got[2]
        html, _ = build_html(prices, strategy, params, focus, paper=_load_paper(),
                             extra_names={e: name_lookup.get(e, e) for e in extras}, meta=meta, market=market,
                             ladder_market=ladder_market, us=us, us_idx=us_idx, market_status=market_status)
        st.markdown(html, unsafe_allow_html=True)
        st.caption(("● 盤中每 60 秒自動更新（Yahoo 行情約延遲 15~20 分鐘）。" if live else
                    "目前非台股交易時段，顯示最近收盤資料；開盤時間會每 60 秒自動更新。")
                   + "策略參數用預設值；要調參數或做最佳化，請到「量化回測」分頁。")

    _board()


def _warm_up():
    """網站一啟動就在背景先抓好資料，第一個打開首頁的人不用從零開始等。

    順序照首頁實際需要的先後：全市場 → 宇宙 → 日K → 預算因子與預設策略回測；
    美股跟這條鏈無關，另開執行緒平行抓，不擋在日K前面。
    """
    try:
        import market_data as md
        _threading.Thread(target=lambda: _quiet(md.us_market), daemon=True).start()
        md.full_market()
        meta = dynamic_universe()
        prices = load_universe(tuple(meta["sym"][c] for c in meta["core"]))
        if len(prices) >= 10:
            _panel_parts(prices, meta, {})
            _name = next(n for n in bt.STRATEGIES if n != "買進持有")
            _params = {k: d for k, _, d, *_ in bt.STRATEGIES[_name]["params"]}
            _portfolio_parts(prices, meta, _name, _params)
    except Exception:  # noqa: BLE001
        pass


def _quiet(fn):
    try:
        fn()
    except Exception:  # noqa: BLE001
        pass


try:
    if st.runtime.exists():
        import threading as _th
        _th.Thread(target=_warm_up, daemon=True).start()
except Exception:  # noqa: BLE001
    pass
