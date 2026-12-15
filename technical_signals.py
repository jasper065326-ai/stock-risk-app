"""Daily-bar research signals. No orders, account data, or network calls here."""
import re

import numpy as np
import pandas as pd

MAX_CODES = 8
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
EARLY = "低檔轉強"
BREAKOUT = "長紅放量突破"


def parse_codes(raw):
    codes = list(dict.fromkeys(re.split(r"[,，、\s]+", raw.strip()))) if raw.strip() else []
    if not codes or any(not re.fullmatch(r"[1-9][0-9]{3}", c) for c in codes):
        raise ValueError("請輸入台股四位數股票代號，例如 2330、2317。此版不掃 ETF 或海外商品。")
    if len(codes) > MAX_CODES:
        raise ValueError(f"每次最多掃描 {MAX_CODES} 檔。")
    return codes


def completed_bars(frame, now):
    """At/after 14:30 Taipei, same-date official daily data may be used."""
    if not isinstance(frame, pd.DataFrame) or not set(COLUMNS).issubset(frame.columns):
        return pd.DataFrame(columns=COLUMNS)
    now = pd.Timestamp(now)
    if now.tzinfo is None:
        raise ValueError("Scan clock must have an explicit timezone")
    local = now.tz_convert("Asia/Taipei")
    cutoff = local.normalize()
    if local.hour * 60 + local.minute < 14 * 60 + 30:
        cutoff -= pd.DateOffset(days=1)
    bars = frame[COLUMNS].copy()
    index = pd.to_datetime(bars.index, errors="coerce")
    index = index.tz_localize("Asia/Taipei") if index.tz is None else index.tz_convert("Asia/Taipei")
    bars.index = index.normalize()
    bars = bars.loc[bars.index.notna() & (bars.index <= cutoff)]
    return bars.loc[~bars.index.duplicated(keep="last")].sort_index()


def evaluate(bars):
    """Evaluate the final available bar without using current volume/high in baselines."""
    if len(bars) < 60:
        return None
    bars = bars[COLUMNS].apply(pd.to_numeric, errors="coerce")
    if (not np.isfinite(bars.to_numpy(dtype=float)).all()
            or (bars[COLUMNS[:4]] <= 0).any().any()
            or (bars.Volume < 0).any()
            or (bars.High < bars[["Open", "Low", "Close"]].max(axis=1)).any()
            or (bars.Low > bars[["Open", "Close"]].min(axis=1)).any()):
        return None
    close = bars.Close
    v20 = bars.Volume.iloc[-21:-1].mean()
    if v20 <= 0 or bars.Volume.iloc[-1] <= 0:
        return None
    ratio = bars.Volume.iloc[-1] / v20
    body = (close.iloc[-1] / bars.Open.iloc[-1] - 1) * 100
    prior_high = bars.High.iloc[-21:-1].max()
    dif = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    dea = dif.ewm(span=9, adjust=False).mean()
    mid = close.rolling(20).mean()
    width = 4 * close.rolling(20).std(ddof=0) / mid
    reasons = {}
    # Treat the downslope as a recent crossing event, not persistent positive OSC alone.
    if (dif.iloc[-2] <= dea.iloc[-2] < 0 and dea.iloc[-1] < dif.iloc[-1] < 0
            and close.iloc[-2] <= mid.iloc[-2] and close.iloc[-1] > mid.iloc[-1]
            and width.iloc[-2] < width.iloc[-7]):
        reasons[EARLY] = (f"零軸下 MACD 剛金叉、收盤站回布林中軌；"
                          f"前一日帶寬 {width.iloc[-2]:.1%}，比再前 5 日 {width.iloc[-7]:.1%} 窄")
    if body >= 3 - 1e-9 and ratio >= 1.5 and close.iloc[-1] > prior_high:
        reasons[BREAKOUT] = (f"紅K實體 {body:.2f}%；量比 {ratio:.2f} 倍；"
                             f"收盤 {close.iloc[-1]:g} 高於前 20 日最高 {prior_high:g}")
    return {"date": bars.index[-1].date(), "close": float(close.iloc[-1]),
            "ratio": float(ratio), "reasons": reasons}


def run_scan(codes, loader, now):
    local_now = pd.Timestamp(now).tz_convert("Asia/Taipei")
    checked = {}
    missing = []
    for code in codes:
        try:
            bars = completed_bars(loader(code), local_now)
            result = evaluate(bars)
        except (OSError, ValueError, TypeError, KeyError):
            result = None
        if result is None or (local_now.date() - result["date"]).days > 7:
            missing.append(code)
        else:
            checked[code] = result
    newest = max((r["date"] for r in checked.values()), default=None)
    stale = {c: r["date"] for c, r in checked.items() if r["date"] != newest}
    current = {c: r for c, r in checked.items() if c not in stale}
    return newest, current, stale, missing


def render(st, loader, now):
    with st.expander("技術訊號雷達｜收盤日K", expanded=True):
        st.caption("手動掃描最多 8 檔上市／上櫃個股，不是全市場掃描。使用證交所／櫃買中心日成交資料；台灣時間 14:30 前不讀當日K。")
        st.caption("自訂練習規則，不是截圖原系統的公式，尚未回測，也不是買賣指令。")
        with st.form("technical_signal_scan"):
            raw = st.text_input("股票代號（逗號或空格分隔）", "2330, 2317, 6829")
            submitted = st.form_submit_button("掃描技術訊號", width="stretch")
        if submitted:
            try:
                codes = parse_codes(raw)
            except ValueError as exc:
                st.session_state.pop("technical_signal_result", None)
                st.warning(str(exc))
                return
            with st.spinner("讀取收盤日K並檢查條件…"):
                st.session_state["technical_signal_result"] = run_scan(codes, loader, now)
        saved = st.session_state.get("technical_signal_result")
        if saved is None:
            return
        newest, current, stale, missing = saved
        if newest:
            st.write(f"本次最新有效資料：{newest}｜同日可比較：{len(current)} 檔")
        if missing:
            st.warning("資料取得失敗、不足 60 根、價格／成交量無效或已過舊，未判定：" + "、".join(missing))
        if stale:
            st.warning("資料日期較舊，未列入同日結果：" + "、".join(f"{c}（{d}）" for c, d in stale.items()))
        hits = 0
        for code, row in current.items():
            if row["reasons"]:
                for label, why in row["reasons"].items():
                    st.markdown(f"**{code}｜{label}**")
                    st.caption(why)
                hits += 1
        no_hit = [code for code, row in current.items() if not row["reasons"]]
        if current:
            st.write(f"入選 {hits}／{len(current)} 檔")
        if no_hit:
            st.caption("未符合：" + "、".join(no_hit))
