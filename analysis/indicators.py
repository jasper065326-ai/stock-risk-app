import pandas as pd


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
