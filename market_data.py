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


# =========================
# 先給舊資料、背景更新（stale-while-revalidate）
# 一般快取過期時，下一個打開網頁的人要等重新抓完（櫃買中心從海外抓要數十秒）＝畫面空白。
# 這裡改成：過期了先回上一份資料，同時在背景執行緒更新；只有這個行程第一次才需要等。
# =========================
import threading as _threading
import time as _time

_SWR = {}
_SWR_LOCK = _threading.Lock()
_SWR_KEY_LOCKS = {}


def _swr_key_lock(key):
    with _SWR_LOCK:
        return _SWR_KEY_LOCKS.setdefault(key, _threading.Lock())


def swr(ttl, keep_if=None):
    """keep_if(new, old) 為 True 時保留舊資料（例如新抓的比較不完整）。

    第一次抓取用 per-key 鎖做 single-flight：背景暖機和第一個使用者同時要同一份
    資料時，只抓一次、其他人等同一份結果，不重複打官方/Yahoo（重複抓只會更慢）。
    """
    def deco(fn):
        def wrapper(*args):
            key = (fn.__module__, fn.__name__) + tuple(args)
            with _SWR_LOCK:
                ent = _SWR.get(key)
            if ent is None:
                with _swr_key_lock(key):
                    with _SWR_LOCK:
                        ent = _SWR.get(key)
                    if ent is None:
                        val = fn(*args)
                        ent = {"t": _time.time(), "v": val, "busy": False}
                        with _SWR_LOCK:
                            _SWR[key] = ent
                        return val
            # 過期：先回舊值，背景更新（busy 旗標在鎖內設定，避免同時開兩個更新執行緒）
            with _SWR_LOCK:
                stale = _time.time() - ent["t"] > ttl and not ent["busy"]
                if stale:
                    ent["busy"] = True
            if stale:
                def job():
                    try:
                        new = fn(*args)
                        if not (keep_if and keep_if(new, ent["v"])):
                            ent["v"] = new
                    except Exception:  # noqa: BLE001
                        pass
                    finally:
                        ent["t"] = _time.time()
                        ent["busy"] = False
                _threading.Thread(target=job, daemon=True).start()
            return ent["v"]
        wrapper.__wrapped__ = fn
        return wrapper
    return deco


def expire_all():
    """「🔄 更新」：全部標成過期，下一次讀取會在背景重抓，畫面先顯示目前的資料。"""
    with _SWR_LOCK:
        for ent in _SWR.values():
            ent["t"] = 0


def _market_worse(new, old):
    """新抓的資料若少了某個市場（逾時），先保留舊的那份。"""
    try:
        n_new, n_old = new[1], old[1]
        return any(n_new.get(k) is None and n_old.get(k) is not None for k in MARKETS)
    except Exception:  # noqa: BLE001
        return False


def _empty_worse(new, old):
    try:
        return len(new[0]) == 0 and len(old[0]) > 0
    except Exception:  # noqa: BLE001
        return False
STOCK_RE = re.compile(r"^\d{4}$")
ETF_RE = re.compile(r"^00\d{2,4}[A-Z]?$")


ERRORS = {}  # 最近一次失敗原因（顯示在畫面上，方便判斷是逾時、被擋還是格式變了）


def _get(url, timeout=(10, 40), tries=2):
    """抓官方 JSON：requests 失敗就改用 urllib 再試，兩種都失敗才放棄並記錄原因。"""
    import json as _json
    import time as _time
    from urllib.request import Request, urlopen
    import requests
    head = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json"}
    last = ""
    for i in range(tries):
        try:
            r = requests.get(url, timeout=timeout, headers=head)
            r.raise_for_status()
            data = r.json()
            if isinstance(data, list):
                ERRORS.pop(url, None)
                return data
            last = f"格式不是清單（{type(data).__name__}）"
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {str(e)[:90]}"
        try:
            with urlopen(Request(url, headers=head), timeout=timeout[1]) as resp:
                data = _json.loads(resp.read().decode("utf-8-sig"))
            if isinstance(data, list):
                ERRORS.pop(url, None)
                return data
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {str(e)[:90]}"
        _time.sleep(0.8 * (i + 1))
    ERRORS[url] = last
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


@swr(86400, keep_if=lambda new, old: len(new) < len(old) * 0.5)
def industry_map():
    # 三個官方來源平行抓（以前依序抓，冷啟動要等三段時間相加）
    from concurrent.futures import ThreadPoolExecutor
    jobs = [(ESB_INFO, "SecuritiesCompanyCode"), (TPEX_INFO, "SecuritiesCompanyCode"),
            (TWSE_INFO, "公司代號")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        got = list(pool.map(lambda j: parse_industry(_get(j[0]), j[1], "SecuritiesIndustryCode"
                                                     if j[1] != "公司代號" else "產業別"), jobs))
    m = {}
    for part in got:  # 合併順序與以前相同：興櫃 → 上櫃 → 上市
        m.update(part)
    return m


@swr(600, keep_if=_market_worse)
def full_market():
    """回傳 (DataFrame, {市場: 筆數或 None})。None＝這個市場這次抓不到。"""
    from concurrent.futures import ThreadPoolExecutor
    # 產業別跟三個市場行情平行抓，不等行情抓完才開始
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_ind = pool.submit(industry_map)
        f = {k: pool.submit(_get, u) for k, u in (("上市", TWSE_DAY), ("上櫃", TPEX_DAY), ("興櫃", ESB_DAY))}
        raw = {k: v.result() for k, v in f.items()}
        ind = f_ind.result()
    rows = parse_listed(raw["上市"]) + parse_otc(raw["上櫃"]) + parse_esb(raw["興櫃"])
    df = pd.DataFrame(rows, columns=["代號", "名稱", "市場", "類型", "收盤", "漲跌", "漲跌幅", "成交量", "成交值"])
    df = df.drop_duplicates("代號", keep="first")
    df["產業"] = np.where(df["類型"] == "ETF", "ETF", df["代號"].map(ind).fillna("其他"))
    status = {k: (int((df["市場"] == k).sum()) if raw[k] is not None else None) for k in MARKETS}
    urls = {"上市": TWSE_DAY, "上櫃": TPEX_DAY, "興櫃": ESB_DAY}
    status["_errors"] = {k: ERRORS.get(urls[k], "") for k in MARKETS if status[k] is None}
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


def _wchg(g):
    return float(np.average(g["漲跌幅"], weights=g["成交值"].clip(lower=1)))


def treemap(df: pd.DataFrame, height=560, by_market=False):
    """by_market=True：全部 → 上市／上櫃／興櫃 → 產業 → 個股；否則 全部 → 產業 → 個股。"""
    root = "全部"
    ids, labels, parents, colors, hover = [root], [root], [""], ["#ffffff"], [f"全部 {len(df)} 檔"]
    groups = [(m, df[df["市場"] == m]) for m in MARKETS] if by_market else [(None, df)]
    for mkt, g in groups:
        if g.empty:
            continue
        top = root
        if mkt:
            ids.append(mkt); labels.append(f"{mkt}（{len(g)} 檔）"); parents.append(root)
            colors.append("#f4f4f4"); hover.append(f"{mkt} {len(g)} 檔<br>成交值加權漲跌 {_wchg(g):+.2f}%")
            top = mkt
        for sec in g.groupby("產業")["成交值"].sum().sort_values(ascending=False).index:
            gs = g[g["產業"] == sec]
            sid = f"{top}/{sec}"
            ids.append(sid); labels.append(sec); parents.append(top)
            colors.append(chg_color(_wchg(gs))); hover.append(f"{mkt + '・' if mkt else ''}{sec} {len(gs)} 檔<br>成交值加權漲跌 {_wchg(gs):+.2f}%")
            for _, r in gs.iterrows():
                ids.append(f"{sid}/{r['代號']}")
                labels.append(f"{r['名稱']}<br>{r['代號']}<br>{r['漲跌幅']:+.2f}%")
                parents.append(sid)
                colors.append(chg_color(r["漲跌幅"]))
                hover.append(f"{r['名稱']} {r['代號']}（{r['市場']}・{r['產業']}）<br>收盤 {r['收盤']:,.2f}　{r['漲跌幅']:+.2f}%"
                             f"<br>成交值 {r['成交值'] / 1e8:,.2f} 億")
    # 分市場時，每個市場佔固定面積比例（上市 50%、上櫃 30%、興櫃 20%），市場內再依成交值分；
    # 否則興櫃成交值太小，方塊會小到看不見
    share = {"上市": 0.5, "上櫃": 0.3, "興櫃": 0.2}
    tot = float(df["成交值"].clip(lower=1).sum())
    scale = {}
    if by_market:
        present = {m: float(df.loc[df["市場"] == m, "成交值"].clip(lower=1).sum()) for m in MARKETS}
        wsum = sum(share[m] for m, v in present.items() if v > 0) or 1
        scale = {m: (share[m] / wsum) * tot / v for m, v in present.items() if v > 0}
    leaf = {f"{(r['市場'] + '/') if by_market else ''}{r['產業']}/{r['代號']}":
            max(r["成交值"], 1) * scale.get(r["市場"], 1.0) for _, r in df.iterrows()}
    values = [max(float(leaf.get(i.replace(root + "/", "", 1), 0)), 0) if i.count("/") >= (2 if by_market else 1) else 0
              for i in ids]
    values = [max(v, 1) if v else 0 for v in values]
    fig = go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="remainder",
        marker=dict(colors=colors, line=dict(color="#fff", width=1)),
        hovertext=hover, hoverinfo="text",
        textfont=dict(size=12, color=["#111" if i in MARKETS or i == root else "white" for i in ids]),
        tiling=dict(pad=2), pathbar=dict(visible=True, textfont=dict(color="#111")),
        root_color="#ffffff", maxdepth=4 if by_market else 3))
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
        mkt = c1.segmented_control("市場", ["全部", "上市", "上櫃", "興櫃", "美股"], default=markets_default,
                                   key=f"{key}_mkt") or "全部"
        n = c2.select_slider("檔數（依成交值）", [30, 60, 100, 150, 200, 300], value=n_default, key=f"{key}_n")
        etf = c3.toggle("含 ETF", value=False, key=f"{key}_etf")
    else:
        mkt, n, etf = markets_default, n_default, False
    if mkt == "美股":
        us, _idx = us_market()
        if us.empty:
            st.info("美股資料暫時抓不到（Yahoo Finance），請稍後再試。")
            return
        d = us
    else:
        d = df if mkt == "全部" else df[df["市場"] == mkt]
    if not etf:
        d = d[d["類型"] == "股票"]
    secs = ["全部"] + sorted(d["產業"].unique())
    sec = st.selectbox("產業", secs, key=f"{key}_sec") if show_controls else "全部"
    if sec != "全部":
        d = d[d["產業"] == sec]
    d = d[d["成交值"] > 0]
    if mkt == "全部":
        # 三個市場各自取成交值前幾名（上市 50%、上櫃 30%、興櫃 20%），興櫃才不會被大型股擠掉
        quota = {"上市": round(n * 0.5), "上櫃": round(n * 0.3), "興櫃": n - round(n * 0.5) - round(n * 0.3)}
        d = pd.concat([d[d["市場"] == m].nlargest(q, "成交值") for m, q in quota.items()])
    else:
        d = d.nlargest(n, "成交值")
    if d.empty:
        st.info("這個條件下沒有資料。")
        return
    st.plotly_chart(treemap(d, by_market=(mkt == "全部")), width="stretch", config={"displayModeBar": False}, key=f"{key}_fig", theme=None)
    miss = [m for m in MARKETS if status.get(m) is None]
    st.caption(f"顯示 {len(d)} 檔（{mkt}{'、含 ETF' if etf else ''}）。"
               + ("先分上市／上櫃／興櫃，再依產業分組；三個市場分別取 50%／30%／20% 的檔數與面積，市場內方塊大小＝成交值。" if mkt == "全部"
                  else "美股約 100 檔大型股，依產業分組，成交值＝收盤價×成交股數（美元）。" if mkt == "美股" else "依產業分組。")
               + ("" if mkt == "全部" else "方塊大小＝成交值，") + "紅漲綠跌。"
               "點產業方塊可放大，點上方路徑可返回。來源：證交所、櫃買中心公開資料；"
               "興櫃以最新成交價對前一日均價計算。"
               + (f"　⚠️ {'、'.join(miss)} 這次抓不到，未顯示（{'；'.join(f'{k}：{v}' for k, v in status.get('_errors', {}).items() if v)}）。"
                  if miss else ""))


def render_page():
    """熱力圖分頁：全市場概況＋熱力圖＋三個市場的排行。"""
    st.header("熱力圖・全市場")
    df, status = full_market()
    if df.empty:
        st.error("證交所／櫃買中心資料暫時抓不到，請稍後按「🔄 更新」。")
        return
    overview_strip()
    heatmap_block("hmp", n_default=100)

    st.subheader("排行")
    m = st.segmented_control("排行市場", ["全部", "上市", "上櫃", "興櫃", "美股"], default="全部", key="rank_mkt") or "全部"
    if m == "美股":
        d, _i = us_market()
        if d.empty:
            st.info("美股資料暫時抓不到。")
            return
    else:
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
        st.caption("只列成交值 1,000 萬以上，避免冷門股一筆成交就上榜（美股單位為美元）。")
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


# =========================
# 美股（Yahoo Finance，約 100 檔大型股＋四大指數）
# =========================

US_UNIVERSE = [
    # 科技
    ("AAPL", "蘋果", "科技"), ("MSFT", "微軟", "科技"), ("ORCL", "甲骨文", "科技"), ("CRM", "Salesforce", "科技"),
    ("ADBE", "Adobe", "科技"), ("IBM", "IBM", "科技"), ("NOW", "ServiceNow", "科技"), ("INTU", "Intuit", "科技"),
    ("PLTR", "Palantir", "科技"), ("CSCO", "思科", "科技"), ("ACN", "埃森哲", "科技"), ("PANW", "Palo Alto", "科技"),
    ("CRWD", "CrowdStrike", "科技"), ("SNOW", "Snowflake", "科技"), ("DELL", "戴爾", "科技"), ("HPQ", "惠普", "科技"),
    # 半導體
    ("NVDA", "輝達", "半導體"), ("AVGO", "博通", "半導體"), ("AMD", "超微", "半導體"), ("TSM", "台積電ADR", "半導體"),
    ("QCOM", "高通", "半導體"), ("INTC", "英特爾", "半導體"), ("MU", "美光", "半導體"), ("TXN", "德州儀器", "半導體"),
    ("AMAT", "應用材料", "半導體"), ("LRCX", "科林研發", "半導體"), ("KLAC", "科磊", "半導體"), ("ASML", "艾司摩爾", "半導體"),
    ("ARM", "安謀", "半導體"), ("MRVL", "邁威爾", "半導體"), ("ADI", "亞德諾", "半導體"), ("SMCI", "美超微", "半導體"),
    # 通訊服務
    ("GOOGL", "谷歌", "通訊服務"), ("META", "Meta", "通訊服務"), ("NFLX", "網飛", "通訊服務"), ("DIS", "迪士尼", "通訊服務"),
    ("TMUS", "T-Mobile", "通訊服務"), ("VZ", "威訊", "通訊服務"), ("T", "AT&T", "通訊服務"), ("CMCSA", "康卡斯特", "通訊服務"),
    # 非必需消費
    ("AMZN", "亞馬遜", "非必需消費"), ("TSLA", "特斯拉", "非必需消費"), ("HD", "家得寶", "非必需消費"), ("MCD", "麥當勞", "非必需消費"),
    ("NKE", "耐吉", "非必需消費"), ("SBUX", "星巴克", "非必需消費"), ("LOW", "勞氏", "非必需消費"), ("BKNG", "Booking", "非必需消費"),
    ("UBER", "優步", "非必需消費"), ("ABNB", "Airbnb", "非必需消費"),
    # 必需消費
    ("WMT", "沃爾瑪", "必需消費"), ("COST", "好市多", "必需消費"), ("PG", "寶僑", "必需消費"), ("KO", "可口可樂", "必需消費"),
    ("PEP", "百事", "必需消費"), ("PM", "菲利普莫里斯", "必需消費"),
    # 金融
    ("BRK-B", "波克夏", "金融"), ("JPM", "摩根大通", "金融"), ("V", "Visa", "金融"), ("MA", "萬事達", "金融"),
    ("BAC", "美國銀行", "金融"), ("WFC", "富國銀行", "金融"), ("GS", "高盛", "金融"), ("MS", "摩根士丹利", "金融"),
    ("AXP", "美國運通", "金融"), ("C", "花旗", "金融"), ("BLK", "貝萊德", "金融"), ("PYPL", "PayPal", "金融"),
    ("COIN", "Coinbase", "金融"), ("SCHW", "嘉信理財", "金融"),
    # 醫療保健
    ("LLY", "禮來", "醫療保健"), ("UNH", "聯合健康", "醫療保健"), ("JNJ", "嬌生", "醫療保健"), ("ABBV", "艾伯維", "醫療保健"),
    ("MRK", "默克", "醫療保健"), ("PFE", "輝瑞", "醫療保健"), ("TMO", "賽默飛", "醫療保健"), ("ABT", "亞培", "醫療保健"),
    ("ISRG", "直覺手術", "醫療保健"), ("AMGN", "安進", "醫療保健"), ("NVO", "諾和諾德", "醫療保健"),
    # 工業
    ("GE", "奇異", "工業"), ("CAT", "開拓重工", "工業"), ("BA", "波音", "工業"), ("RTX", "雷神", "工業"),
    ("HON", "漢威聯合", "工業"), ("UPS", "優比速", "工業"), ("DE", "強鹿", "工業"), ("LMT", "洛克希德", "工業"),
    # 能源、公用、原物料、房地產
    ("XOM", "埃克森美孚", "能源"), ("CVX", "雪佛龍", "能源"), ("COP", "康菲", "能源"),
    ("NEE", "新紀元能源", "公用事業"), ("SO", "南方電力", "公用事業"),
    ("LIN", "林德", "原物料"), ("FCX", "自由港", "原物料"),
    ("PLD", "普洛斯", "房地產"), ("AMT", "美國電塔", "房地產"),
]
US_INDEX = [("^DJI", "道瓊"), ("^IXIC", "那斯達克"), ("^GSPC", "標普500"), ("^SOX", "費城半導體")]


@swr(900, keep_if=_empty_worse)
def us_market():
    """回傳 (個股 DataFrame, 指數 DataFrame)。抓不到就回兩個空表，不補假資料。"""
    try:
        import yfinance as yf
        tickers = [c for c, *_ in US_UNIVERSE] + [c for c, _ in US_INDEX]
        raw = yf.download(tickers, period="7d", interval="1d", auto_adjust=False,
                          group_by="ticker", threads=True, progress=False)
    except Exception:  # noqa: BLE001
        return pd.DataFrame(), pd.DataFrame()

    def last2(t):
        try:
            d = raw[t].dropna(subset=["Close"])
        except Exception:  # noqa: BLE001
            return None
        if len(d) < 2:
            return None
        return d.iloc[-1], d.iloc[-2], d.index[-1]

    rows = []
    for c, n, sec in US_UNIVERSE:
        got = last2(c)
        if not got:
            continue
        a, b, day = got
        chg = float(a["Close"] - b["Close"])
        rows.append(dict(代號=c, 名稱=n, 市場="美股", 類型="股票", 收盤=float(a["Close"]), 漲跌=chg,
                         漲跌幅=chg / float(b["Close"]) * 100, 成交量=float(a["Volume"]),
                         成交值=float(a["Close"] * a["Volume"]), 產業=sec, 日期=day))
    idx = []
    for c, n in US_INDEX:
        got = last2(c)
        if got:
            a, b, day = got
            idx.append(dict(代號=c, 名稱=n, 收盤=float(a["Close"]), 漲跌=float(a["Close"] - b["Close"]),
                            漲跌幅=float(a["Close"] / b["Close"] - 1) * 100, 日期=day))
    return pd.DataFrame(rows), pd.DataFrame(idx)


def us_summary(us: pd.DataFrame):
    if us is None or us.empty:
        return None
    return dict(市場="美股", 家數=len(us), 上漲=int((us["漲跌"] > 0).sum()), 下跌=int((us["漲跌"] < 0).sum()),
                平盤=int((us["漲跌"] == 0).sum()), 漲停=0, 跌停=0, 成交值億=float(us["成交值"].sum() / 1e8))


def overview_strip(include_us=True):
    """大盤總覽最上面的一排：上市／上櫃／興櫃／美股的漲跌家數與成交值，加美股四大指數。"""
    df, status = full_market()
    sm = summary(df) if not df.empty else pd.DataFrame()
    us, idx = (us_market() if include_us else (pd.DataFrame(), pd.DataFrame()))
    rows = list(sm.to_dict("records"))
    u = us_summary(us)
    if u:
        rows.append(u)
    if not rows:
        st.info("全市場概況資料暫時抓不到。")
        return
    def _c(v):
        return "#c62828" if v > 0 else "#2e7d32" if v < 0 else "#111"

    cards = []
    for r in rows:
        n = max(r["家數"], 1)
        up, dn = r["上漲"] / n * 100, r["下跌"] / n * 100
        unit = "億美元" if r["市場"] == "美股" else "億"
        extra = (f"漲停 {r['漲停']}・跌停 {r['跌停']}" if r["市場"] in ("上市", "上櫃")
                 else "無漲跌幅限制" if r["市場"] == "興櫃" else "約 100 檔大型股")
        cards.append(
            f"<div class='ov-c'><div class='ov-h'><b>{r['市場']}</b><span>{r['家數']:,} 檔</span></div>"
            f"<div class='ov-v'>{r['成交值億']:,.0f}<small> {unit}</small></div>"
            f"<div class='ov-bar'><i style='flex:{up:.1f};background:#c62828'></i><i style='flex:{max(100 - up - dn, 0):.1f};background:#ccc'></i>"
            f"<i style='flex:{dn:.1f};background:#2e7d32'></i></div>"
            f"<div class='ov-f'><span style='color:#c62828'>漲 {r['上漲']}</span><span style='color:#2e7d32'>跌 {r['下跌']}</span>"
            f"<span>{extra}</span></div></div>")
    idx_cards = ""
    if idx is not None and len(idx):
        idx_cards = "<div class='ov-g ov-i'>" + "".join(
            f"<div class='ov-c'><div class='ov-h'><b>{r['名稱']}</b></div><div class='ov-v' style='font-size:17px'>{r['收盤']:,.2f}</div>"
            f"<div style='color:{_c(r['漲跌幅'])};font-weight:700;font-size:13px'>{r['漲跌']:+,.2f}　{r['漲跌幅']:+.2f}%</div></div>"
            for _, r in idx.iterrows()) + "</div>"
    st.html("""<style>
.ov-g{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin:4px 0 6px;font-variant-numeric:tabular-nums}
.ov-c{border:1px solid #e0e0e0;border-radius:6px;padding:8px 10px;min-width:0}
.ov-h{display:flex;justify-content:space-between;font-size:12px;color:#555}.ov-h b{color:#111;font-size:13px}
.ov-v{font-size:20px;font-weight:800;margin:2px 0}.ov-v small{font-size:11px;font-weight:400;color:#666}
.ov-bar{display:flex;height:6px;border-radius:3px;overflow:hidden}.ov-bar i{display:block}
.ov-f{display:flex;flex-wrap:wrap;gap:2px 8px;font-size:11px;color:#666;margin-top:4px}
@media(max-width:640px){.ov-g{grid-template-columns:repeat(2,minmax(0,1fr))}.ov-v{font-size:18px}}
</style>""" + "<div style='font-size:14px;font-weight:700;margin-top:4px'>全市場概況 <span style='font-weight:400;color:#888;font-size:12px'>紅漲綠跌</span></div>"
            + "<div class='ov-g'>" + "".join(cards) + "</div>" + idx_cards)
    if idx is not None and len(idx):
        st.caption(f"美股為 {pd.Timestamp(idx['日期'].iloc[-1]):%Y-%m-%d} 收盤（Yahoo Finance，約 100 檔大型股）；"
                   "台股為證交所／櫃買中心公開資料。")
