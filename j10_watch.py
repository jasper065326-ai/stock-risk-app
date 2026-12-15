"""J10 research screen. All features are trailing. Labels are separate."""
import re
import numpy as np
import pandas as pd


def closed_bars(data, now):
    d = data[['Open', 'High', 'Low', 'Close', 'Volume']].copy()
    idx = pd.DatetimeIndex(d.index)
    if idx.tz is not None:
        idx = idx.tz_convert('Asia/Taipei').tz_localize(None)
    d.index = idx.normalize()
    cutoff = now.normalize().tz_localize(None) - pd.Timedelta(days=int(now.hour < 15))
    d = d.loc[d.index <= cutoff].sort_index().apply(pd.to_numeric, errors='coerce')
    if d.index.has_duplicates:
        raise ValueError('日期重複')
    # Exclude historical no-trade placeholders, never substitute a stale latest bar.
    skip = (d.Volume.eq(0) & d.High.eq(d.Low) & d.Open.eq(d.Close) &
            d.Open.eq(d.High) & (d.index != d.index.max()))
    d = d.loc[~skip].copy()
    d.attrs['skipped'] = int(skip.sum())
    bad = (~np.isfinite(d).all(axis=1) | (d <= 0).any(axis=1) |
           (d.High < d[['Open','Close']].max(axis=1)) |
           (d.Low > d[['Open','Close']].min(axis=1)))
    if bad.any():
        last_bad = d.index[bad][-1]
        d = d.loc[d.index > last_bad]
        if len(d) < 80:
            raise ValueError(f'{last_bad:%Y-%m-%d} 量價缺漏、零量或異常後僅 {len(d)} 根有效日K')
    if len(d) < 80:
        raise ValueError(f'僅有 {len(d)} 根已收盤日K，需要80根')
    return d


def features(d):
    c = d.Close
    ratio = d.Volume / d.Volume.shift().rolling(20).mean()
    ceiling = d.High.shift().rolling(20).max()
    gap = 1 - c / ceiling
    dif = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    osc = dif - dif.ewm(span=9, adjust=False).mean()
    width = 4 * c.rolling(20).std(ddof=0) / c.rolling(20).mean()
    checks = pd.DataFrame({
        '近5日低點高於前5日': d.Low.rolling(5).min() > d.Low.shift(5).rolling(5).min(),
        '收盤低於前20日高點且相距≤5%': (gap > 0) & (gap <= .05000001),
        '量比1.2至2倍': ratio.between(1.2, 2),
        'MACD柱連升兩天': (osc.diff() > 0) & (osc.diff().shift() > 0),
        '布林帶寬在前60日最低三成': width <= width.shift().rolling(60).quantile(.3),
    })
    body = c / d.Open - 1
    eligible = (pd.Series(np.arange(len(c)), index=c.index) >= 79) & (
        c.pct_change().abs() < .03 - 1e-10) & (body.abs() < .03 - 1e-10)
    watch = eligible & checks.iloc[:, :2].all(axis=1) & (checks.iloc[:, 2:].sum(axis=1) >= 2)
    event = (body >= .03 - 1e-10) & (ratio >= 1.5) & (c > c.shift())
    return checks, eligible, watch, event, ratio, ceiling


def outcomes(eligible, watch, event):
    # Only score dates with five completed follow-up bars.
    future = pd.concat([event.shift(-i, fill_value=False) for i in range(1, 6)], axis=1)
    hit = future.any(axis=1).iloc[:-5]
    def rate(mask):
        sample = hit.loc[mask.iloc[:-5]]
        return f'{sample.sum()}/{len(sample)}（{sample.mean():.1%}）' if len(sample) else '無樣本'
    return rate(watch), rate(eligible & ~watch)


def latest_event(watch, event):
    # Only past alerts count. Do not count the long candle itself.
    dates = event.index[event]
    if dates.empty:
        return '資料期間未出現放量長紅'
    day = dates[-1]
    i = event.index.get_loc(day)
    prefix = f'最近放量長紅 {day:%Y-%m-%d}｜'
    if i < 84:
        return prefix + '先前資料不足'
    leads = [str(n) for n in range(5, 0, -1) if watch.iloc[i-n]]
    return prefix + ('提前 ' + '、'.join(leads) + ' 個交易日符合' if leads else '前5個交易日均未入選')


def signals(d, checks, event, ratio, watch):
    c, h, low = d.Close, d.High, d.Low
    price, vol = c.iloc[-1], ratio.iloc[-1]
    rows = []

    def add(name, active, reason):
        rows.append((name, None if active is None else bool(active), reason))

    add('J01 潛龍出海', checks.iloc[-1,4] and checks.iloc[-1,3] and price > c.tail(20).mean(),
        '布林帶寬處於低三成、MACD柱連升兩天且收盤站上20日均線。')
    add('J02 紅色巨根', event.iloc[-1],
        f'紅K實體 {(price/d.Open.iloc[-1]-1):.1%}，需至少3%、收高且量比至少1.5。')

    # Ordered, non-overlapping windows. A and C are lows, B is a high.
    a = low.iloc[-31:-21].min()
    b = h.iloc[-21:-11].max()
    tail = low.iloc[-11:-1]
    t = int(tail.argmin())
    pivot = tail.iloc[t]
    target = pivot + b - a
    setup = a < pivot < b and b >= a*1.05 and h.iloc[-11:-1].max() <= b
    add('J03 N字第二波', setup and price > b and vol >= 1.2,
        f'前30日分三段各10日，低 A {a:.2f}、高 B {b:.2f}、低 C {pivot:.2f}。首波≥5%、A<C<B、末段未越B，今天收過B且量比≥1.2。')

    dif = c.ewm(span=12, adjust=False).mean()-c.ewm(span=26, adjust=False).mean()
    lows = low[low.eq(low.rolling(5, center=True).min())].tail(20)
    lows = lows.loc[lows.index >= d.index[-40]]
    div = False
    why = '近40日需有兩個左右各兩日確認的低點，最近一個在近5日，價更低而DIF更高。'
    if len(lows)>=2:
        i, j = lows.index[-2:]
        div = j >= d.index[-5] and low[j]<low[i] and dif[j]>dif[i]
        why += f' 低點 {low[i]:.2f} → {low[j]:.2f}，DIF {dif[i]:.2f} → {dif[j]:.2f}。'
    add('J04 MACD底背離', div, why)

    top = h.shift().rolling(20).max()
    bottom = low.shift().rolling(20).min()
    broken = (top <= bottom*1.15) & (c > top) & (ratio >= 1.2)
    add('J05 箱型突破', broken.iloc[-1],
        f'前20日區間 {bottom.iloc[-1]:.2f}～{top.iloc[-1]:.2f}，高低差需≤低點15%、收過上緣且量比≥1.2。')
    recent = broken.iloc[-6:-1]
    retest = failed = False
    note = '前5日沒有 J05。'
    if recent.any():
        day = recent[recent].index[-1]
        line = top[day]
        held = c.loc[day:].iloc[:-1].min() >= line
        failed = held and price < line
        retest = held and abs(low.iloc[-1]/line-1)<=.02 and price >= line
        note = f'{day:%m/%d} 突破線 {line:.2f} 元。'
    add('J06 頸線回測', retest, note+' 突破後收盤守穩，今天低點距線≤2%。')

    weeks = d.resample('W-FRI').agg({'Close':'last','Low':'min','High':'max'}).dropna()
    weeks = weeks.loc[weeks.index <= d.index[-1]]
    if len(weeks)<26:
        add('J07 週K大底', None, '不足26根已結束的週K。')
    else:
        base = weeks.Low.iloc[-13:-4].min()
        w = weeks.Close
        add('J07 週K大底', base <= .8*weeks.High.iloc[-26:-13].max() and
            weeks.Low.tail(4).min()>base and w.iloc[-1]>w.tail(10).mean(),
            f'截至 {w.index[-1]:%Y/%m/%d}，前13週高點至接續9週低點跌≥20%，近4週低點墊高、收盤站上10週線。')
    add('J08 假突破', failed, note+' 近5日突破後，今天首次收回線下。')
    add('J09 N字滿足點', setup and price>b and h.iloc[-1]>=target,
        (f'等幅 D＝C＋B−A，參考 {target:.2f} 元。收過B且最高觸及D才標記。'
         if setup else '尚無符合 J03 結構的 A、B、C，暫不估算。'))
    add('J10 長紅前觀察', watch.iloc[-1], '看下方條件與歷史比較。')
    return rows


def render_watch(st, fetch):
    st.header('J01～J10｜選股訊號')
    st.caption('自訂規則研究版，點開代號看判斷依據。觸發不代表買賣建議 · 台北時間 15 點前排除當日K。只看資料日期，無法保證已更新。')
    with st.expander('J10 怎麼入選？怎麼驗證？'):
        st.write('當日漲跌幅及紅黑K實體幅度都小於 3%。近5日最低價墊高、收盤距前20日高點在5%內且仍低於該高點。量比、MACD、布林三項至少符合兩項。')
        st.write('量比用前20日均量。MACD 採12、26、9，布林採20日上下各2個標準差。')
        st.write('比較同一檔股票平靜日中，入選與未入選後5根日K內，有幾次出現收高、收盤比開盤高至少3%、量比至少1.5的長紅。未滿5根不計。')
        st.caption('以日為單位，視窗可能重疊。樣本少、除權息、停牌及自選股偏差會影響結果。這是歷史出現率，無法代表交易勝率。')
    fav = [str(x).split('.')[0] for x in st.session_state.get('watchlist', [])]
    fav = [x for x in fav if re.fullmatch('[0-9]{4,6}', x)]
    if len(fav) > 10:
        st.caption('預填前10檔台股，可自行替換代號。')
    raw = st.text_input('台股代號（最多10檔，空格隔開）', ' '.join(fav[:10]) or '6829', key='j10_codes')
    codes = list(dict.fromkeys(re.findall(r'[^,，、\s]+', raw)))
    if not codes or len(codes)>10 or any(not re.fullmatch('[0-9]{4,6}', x) for x in codes):
        st.info('請輸入1至10檔純數字代號。')
        return
    if st.button('檢查十種訊號', key='j10_run'):
        now = pd.Timestamp.now(tz='Asia/Taipei')
        results = []
        for code in codes:
            try:
                symbol, data = fetch(code)
                if data is None or data.empty:
                    results.append((code, '未取得日K，請確認代號或稍後再試'))
                    continue
                try:
                    d = closed_bars(data, now)
                except ValueError as err:
                    results.append((code, str(err)[:70]))
                    continue
                checks, eligible, watch, event, ratio, ceiling = features(d)
                yes, no = outcomes(eligible, watch, event)
                status = ('已出現長紅' if event.iloc[-1] else '列入觀察' if watch.iloc[-1]
                          else '波動過大' if not eligible.iloc[-1] else '條件不足')
                results.append((code, status, d.index[-1], checks.iloc[-1].to_dict(),
                                ratio.iloc[-1], ceiling.iloc[-1], yes, no, d.index[79], latest_event(watch, event),
                                signals(d, checks, event, ratio, watch), d.attrs.get('skipped',0)))
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, RuntimeError) as err:
                results.append((code, f'資料異常，略過（{type(err).__name__}）'))
        st.session_state['j_all_report_v1'] = (codes, results, now)
    saved = st.session_state.get('j_all_report_v1')
    if not saved or saved[0] != codes:
        return
    st.caption(f'查詢於 {saved[2]:%Y-%m-%d %H:%M} · 沿用原站 Yahoo Finance／證交所／櫃買中心日K')
    for row in sorted(saved[1], key=lambda r: r[1] != '列入觀察'):
        if len(row)==2:
            st.warning(' · '.join(row))
            continue
        code, status, date, checks, ratio, high, yes, no, start, last, rows, skipped = row
        hits = '、'.join(name for name, active, _ in rows if active)
        st.write(f'**{code}**　{hits or "沒有觸發訊號"}')
        with st.expander(f'{code} ｜ J10 {status} · {date:%Y-%m-%d}', expanded=status=='列入觀察'):
            if skipped:
                st.caption(f'略過 {skipped} 筆零量且四價相同的歷史紀錄，天數依有效日K計。')
            for name, active, why in rows:
                flag = '資料不足' if active is None else ('觸發' if active else '未觸發')
                st.write(f'**{name}** · {flag}')
                st.caption(why)
            st.info(last)
            st.write(f'前20日高點 {high:,.2f} 元 · 量比 {ratio:.2f} 倍')
            for label, passed in checks.items():
                st.write(('✓ ' if passed else '✗ ') + label)
            st.write(f'自 {start:%Y-%m-%d} 起，後5日出現放量長紅')
            st.write(f'觀察日 {yes} ｜ 其他平靜日 {no}')
