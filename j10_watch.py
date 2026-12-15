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


def render_watch(st, fetch):
    st.header('J10｜長紅前觀察')
    st.caption('自選台股研究版 · 台北時間 15 點前排除當日K。只看資料日期，無法保證已更新。')
    with st.expander('怎麼入選？怎麼驗證？'):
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
    if st.button('檢查長紅前訊號', key='j10_run'):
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
                                ratio.iloc[-1], ceiling.iloc[-1], yes, no, d.index[79], latest_event(watch, event)))
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, RuntimeError) as err:
                results.append((code, f'資料異常，略過（{type(err).__name__}）'))
        st.session_state['j10_report'] = (codes, results, now)
    saved = st.session_state.get('j10_report')
    if not saved or saved[0] != codes:
        return
    st.caption(f'查詢於 {saved[2]:%Y-%m-%d %H:%M} · 沿用原站 Yahoo Finance／證交所／櫃買中心日K')
    for row in sorted(saved[1], key=lambda r: r[1] != '列入觀察'):
        if len(row)==2:
            st.warning(' · '.join(row))
            continue
        code, status, date, checks, ratio, high, yes, no, start, last = row
        with st.expander(f'{code} ｜ {status} · {date:%Y-%m-%d}', expanded=status=='列入觀察'):
            st.info(last)
            st.write(f'前20日高點 {high:,.2f} 元 · 量比 {ratio:.2f} 倍')
            for label, passed in checks.items():
                st.write(('✓ ' if passed else '✗ ') + label)
            st.write(f'自 {start:%Y-%m-%d} 起，後5日出現放量長紅')
            st.write(f'觀察日 {yes} ｜ 其他平靜日 {no}')
