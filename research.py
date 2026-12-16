"""End-of-day research. Functions with no Streamlit calls are reusable in tests."""
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf

import j10_watch as j

GROUPS = {
    '今日總覽': ['大盤總覽','指數與資金','熱力圖','ETF專區','加密貨幣'],
    '智慧雷達': ['選股器','市場掃描','歷史回測','條件選股'],
    '個股研究': ['個股概況','技術分析','法人動態','資券變化','基本財報'],
    '資金管理': ['資金管理','模擬交易'],
    '投資學院': ['模擬下單','練習教室','遊戲區'],
    '我的中心': ['我的中心','交易日誌'],
}
LINKS = dict(lab='模擬下單',signals='選股器',market='市場掃描',test='歷史回測',study='個股概況',
             money='資金管理',learn='練習教室',me='我的中心',journal='交易日誌',home='大盤總覽')


def go(page, code=None):
    st.session_state.page_choice=page
    if code:
        st.session_state.stock_code=code
        st.session_state.pop('fav_pills',None)
    st.rerun()


def nav():
    page=st.session_state.get('page_choice') or LINKS.get(st.query_params.get('page'),'大盤總覽')
    group=next((g for g,pages in GROUPS.items() if page in pages),'今日總覽')
    pages=GROUPS[group]
    if page not in pages:
        page=pages[0]
    st.session_state.page_choice=page
    for start in (0,3):
        for col,g in zip(st.columns(3),list(GROUPS)[start:start+3]):
            if col.button(g,key='jump_'+g,type='primary' if g==group else 'secondary',width='stretch'):
                go(GROUPS[g][0])
    with st.container(key='nav_scroll'):
        for col,item in zip(st.columns(len(pages)),pages):
            if col.button(item,key='section_'+item,type='primary' if item==page else 'secondary'):
                go(item)
    return page


def now():
    return pd.Timestamp.now(tz='Asia/Taipei')


def trend(d):
    c=d.Close
    def state(s,n):
        if len(s)<n+1:
            return '資料不足'
        m=s.rolling(n).mean()
        if s.iloc[-1]>m.iloc[-1] and m.iloc[-1]>m.iloc[-2]:
            return '偏強'
        if s.iloc[-1]<m.iloc[-1] and m.iloc[-1]<m.iloc[-2]:
            return '偏弱'
        return '整理'
    w=c.resample('W-FRI').last().dropna()
    m=c.groupby(c.index.to_period('M')).last()
    return {'月K':state(m.loc[m.index<c.index[-1].to_period('M')],6),
            '週K':state(w.loc[w.index<=c.index[-1]],10),'日K':state(c,20)}


def market_flows(d,inst):
    if inst is None or inst.empty or '合計買賣超' not in inst:
        return None
    f=inst.set_index('日期')['合計買賣超']
    f.index=pd.DatetimeIndex(f.index).tz_localize(None).normalize()
    if not f.index.is_unique:
        return None
    x=f.reindex(d.index[-3:])
    if x.isna().any():
        return None
    return float(x.sum()),bool((x<0).all())


def exit_rows(d,inst=None,inc=None,trail=8):
    c,h=d.Close,d.High
    dif=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
    peaks=h[h.eq(h.rolling(5,center=True).max())]
    peaks=peaks.loc[peaks.index>=d.index[-40]]
    div=False
    note='近40日兩個左右各兩日確認的高點，最近在5日內，價創高而 DIF 走低。'
    if len(peaks)>=2:
        a,b=peaks.index[-2:]
        div=b>=d.index[-5] and h[b]>h[a] and dif[b]<dif[a]
        note+=f' 高點 {h[a]:.2f} → {h[b]:.2f}，DIF {dif[a]:.2f} → {dif[b]:.2f}。'
    v=d.Volume.iloc[-1]/d.Volume.iloc[-21:-1].mean()
    ch=c.iloc[-1]/c.iloc[-2]-1
    line=c.iloc[-21:-1].max()*(1-trail/100)
    floor=d.Low.iloc[-21:-1].min()
    flow=market_flows(d,inst)
    fundamental=None
    why='需最近兩期可比較的季度營收與營業利益。'
    if isinstance(inc,pd.DataFrame) and {'Total Revenue','Operating Income'}.issubset(inc.index):
        q=inc.loc[['Total Revenue','Operating Income']].T.sort_index()
        q.index=pd.DatetimeIndex(q.index).tz_localize(None)
        q=q.loc[q.index<=d.index[-1]].tail(2)
        if len(q)==2 and q.notna().all().all() and 75<=(q.index[1]-q.index[0]).days<=105 and (d.index[-1]-q.index[-1]).days<=200:
            fundamental=(q.iloc[-1]<q.iloc[0]).all()
            why=f'{q.index[0]:%Y/%m} → {q.index[1]:%Y/%m}，營收及營業利益同時季減才提醒，留意季節性。'
    return [
        ('J15 MACD頂背離',div,note),
        ('J16 爆量滯漲',v>=2 and abs(ch)<=.015 and c.iloc[-1]>=.95*h.iloc[-21:-1].max(),
         f'量比 {v:.2f}，須達2倍、漲跌幅絕對值 ≤ 1.5%、收盤達前20日高點95%才提醒。'),
        ('J17 法人連賣',flow[1] if flow else None,
         f'最近3個交易日法人合計 {flow[0]:+,.0f} 張，須逐日淨賣超。' if flow else '需最近3個交易日完整的三大法人資料。'),
        ('J18 移動停利參考',c.iloc[-1]<=line,
         f'收盤回落至前20日最高收盤下方 {trail}% 的界線 {line:.2f} 元。未代入個人持股成本。'),
        ('J19 支撐跌破',c.iloc[-1]<floor,f'收盤跌破前20日最低價 {floor:.2f} 元才提醒。'),
        ('J20 基本面轉弱',fundamental,why)]


def technical(d,trail=8):
    checks,_,watch,event,ratio,_=j.features(d)
    return j.signals(d,checks,event,ratio,watch)+j.risks(d,ratio.iloc[-1],None)[:2]+[
        row for row in exit_rows(d,trail=trail) if not row[0].startswith(('J17','J20'))]


def replay(d,trail=8,limit=250):
    data=[]
    for end in range(max(80,len(d)-limit+1),len(d)+1):
        part=d.iloc[:end]
        data.append({name:(bool(on) if on is not None else pd.NA) for name,on,_ in technical(part,trail)})
    return pd.DataFrame(data,index=d.index[-len(data):],dtype="boolean") if data else pd.DataFrame()


def trials(d,flags,days,cost,refs):
    # At the signal close we only know the next possible entry date retrospectively.
    entries=[]
    last=-1
    for date in flags.index[flags.eq(True)]:
        i=d.index.get_loc(date)
        if i+days>=len(d) or i+1<=last:
            continue
        last=i+days
        start,finish=d.index[i+1],d.index[last]
        r=d.Close.iloc[last]/d.Open.iloc[i+1]-1
        row={'訊號日':date.date(),'進場日':start.date(),'結束日':finish.date(),'毛報酬%':r*100,
             '淨報酬%':r*100-cost,'期間最低相對開盤%':100*(d.Low.iloc[i+1:last+1].min()/d.Open.iloc[i+1]-1)}
        for name,b in refs.items():
            row[name]=np.nan
            if start in b.index and finish in b.index and b.Open.at[start]>0 and b.Close.at[finish]>0:
                row[name]=100*(b.Close.at[finish]/b.Open.at[start]-1)
        entries.append(row)
    return pd.DataFrame(entries)


def stats(t):
    x=t['淨報酬%']
    curve=np.r_[1,(1+x.to_numpy()/100).cumprod()]
    return {'樣本':len(t),'淨正報酬率%':100*(x>0).mean(),'平均淨報酬%':x.mean(),
            '平均獲利%':x[x>0].mean(),'平均虧損%':x[x<0].mean(),
            '結算最大回撤%':100*(curve/np.maximum.accumulate(curve)-1).min(),
            '0050均值%':t['0050%'].mean(),'大盤均值%':t['大盤%'].mean()}


@st.cache_data(ttl=1800,show_spinner=False,max_entries=30)
def reference(symbol):
    raw=yf.Ticker(symbol).history(period='5y',interval='1d',auto_adjust=False)
    if raw.empty:
        return pd.DataFrame()
    f=raw[['Open','Close']].copy().apply(pd.to_numeric,errors='coerce')
    if f.index.tz is not None:
        f.index=f.index.tz_convert('Asia/Taipei').tz_localize(None)
    f.index=f.index.normalize()
    return f[(f.index<=cutoff()) & ~f.index.duplicated(keep=False)].sort_index().where(lambda v: (v>0)&np.isfinite(v))


@st.cache_data(ttl=1800,show_spinner=False,max_entries=30)
def history(symbol):
    raw=yf.Ticker(symbol).history(period='5y',interval='1d',auto_adjust=False)
    return j.closed_bars(raw,now())


@st.cache_data(ttl=1800,show_spinner=False,max_entries=24)
def cached_replay(d,trail,length):
    return replay(d,trail,length)


def backtest(fetch):
    st.header('歷史回測')
    st.caption('用已收盤日K逐日重算。看見訊號後，從下一交易日開盤算到第 5、10、20 日收盤。')
    code=st.text_input('台股代號',value='6829',key='btcode').strip()
    length=st.select_slider('回看交易日',options=[120,250,500,1000],value=250)
    cost=st.number_input('來回成本合計（%，含稅費及滑價，自行調整）',0.,10.,0.6,0.05)
    trail=st.slider('J18 回落幅度（%）',3,25,8)
    if not re.fullmatch('[0-9]{4,6}',code):
        st.info('請輸入一檔台股代號。')
        return
    if st.button('執行歷史回測',type='primary'):
        st.session_state.pop('bt_result',None)
        with st.spinner('逐日還原當時可見的訊號與同期基準…'):
            symbol,short=fetch(code)
            try:
                d=history(symbol) if symbol else None
                if d is None:
                    raise ValueError()
            except Exception:
                try:
                    d=j.closed_bars(short,now())
                except Exception:
                    st.warning('有效日K不足，無法執行。')
                    return
            flags=cached_replay(d,trail,length)
            refs={}
            for name,s in [('0050%','0050.TW'),('大盤%','^TWII')]:
                try:
                    refs[name]=reference(s)
                except Exception:
                    refs[name]=pd.DataFrame()
            st.session_state.bt_result=(code,length,trail,d,flags,refs)
    result=st.session_state.get('bt_result')
    if not result or result[:3]!=(code,length,trail):
        return
    _,_,_,d,flags,refs=result
    st.caption(f'{code} · 訊號期間 {flags.index[0]:%Y/%m/%d} 至 {d.index[-1]:%Y/%m/%d}，共 {len(flags)} 個交易日。Yahoo Finance 或原站日K。')
    pick=st.selectbox('檢視訊號',flags.columns.tolist(),index=next((i for i,x in enumerate(flags) if x.startswith('J10')),0))
    periods=[5,10,20]
    rows=[]
    detail={}
    for days in periods:
        t=trials(d,flags[pick],days,cost,refs)
        detail[days]=t
        if not t.empty:
            rows.append({'持有天數':days,**stats(t),'0050樣本':t['0050%'].count(),'大盤樣本':t['大盤%'].count()})
    st.write(f'共觸發 {int(flags[pick].sum())} 日。各期間剔除重疊持倉與未到期樣本。')
    st.caption('風險警示也統計後續做多報酬，供檢查警示效果。基準按相同日期、不扣成本，空白表示缺值。回撤只看每筆出場結算。未還原現金股利，未模擬漲跌停無法成交與跳空滑價。')
    if rows:
        st.dataframe(pd.DataFrame(rows).round(2),hide_index=True,width='stretch')
        days=st.radio('交易明細天數',periods,horizontal=True)
        t=detail[days]
        if len(t)<30:
            st.warning('有效樣本少於30筆，結果容易受單筆漲跌影響。')
        if not t.empty:
            st.dataframe(t.round(2),hide_index=True,width='stretch')
            st.download_button('下載明細 CSV',t.to_csv(index=False).encode('utf-8-sig'),f'{code}-{pick[:3]}-{days}.csv')
    else:
        st.info('沒有可結算的樣本。可切換訊號或延長區間。')
    st.caption('J05 假突破定義為突破後5個交易日內任一收盤跌回原上緣下方。J13、J14、J17、J20 尚未納入，避免將最新財報或籌碼套回過去。')
    top=d.High.shift().rolling(20).max()
    hits=flags.index[flags.iloc[:,4].eq(True)].intersection(d.index[:-5])
    if len(hits):
        bad=sum(d.Close.iloc[d.index.get_loc(t)+1:d.index.get_loc(t)+6].min()<top[t] for t in hits)
        st.write(f'J05 假突破 {bad}/{len(hits)}（{bad/len(hits):.1%}）')
    else:
        st.write('J05 沒有已滿5日的突破樣本。')

def clean_rows(rows,market,date):
    f=pd.DataFrame(rows,columns=['代號','名稱','開','高','低','收','量'])
    f=f[f['代號'].astype(str).str.fullmatch('[1-9][0-9]{3}')].copy()
    for col in '開高低收量':
        f[col]=pd.to_numeric(f[col].astype(str).str.replace(',','',regex=False),errors='coerce')
    ok=(f[list('開高低收量')]>0).all(axis=1)&(f.高>=f[['開','收']].max(axis=1))&(f.低<=f[['開','收']].min(axis=1))
    f=f.loc[ok & ~f.代號.duplicated(keep=False)].copy()
    f['市場']=market
    f['日期']=date
    return f


def day_parse(v):
    t=re.sub('[^0-9]','',str(v))
    if len(t)==7:
        t=str(int(t[:3])+1911)+t[3:]
    return pd.to_datetime(t,format='%Y%m%d',errors='raise')


def bulk(market,date=None):
    listed=market=='上市'
    if date is None:
        url=('https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL' if listed
             else 'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes')
    else:
        url=(f'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={date:%Y%m%d}&type=ALLBUT0999&response=json' if listed
             else f'https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={date:%Y/%m/%d}&type=ALL&response=json')
    try:
        obj=requests.get(url,timeout=(15,80 if date is not None else 15)).json()
        if date is None:
            fields=('Code Name OpeningPrice HighestPrice LowestPrice ClosingPrice TradeVolume' if listed
                    else 'SecuritiesCompanyCode CompanyName Open High Low Close TradingShares').split()
            if len({r['Date'] for r in obj})!=1:
                return pd.DataFrame()
            return clean_rows([[r.get(k) for k in fields] for r in obj],market,day_parse(obj[0]['Date']))
        if day_parse(obj['date'])!=date:
            return pd.DataFrame()
        fields=('證券代號 證券名稱 開盤價 最高價 最低價 收盤價 成交股數' if listed
                else '代號 名稱 開盤 最高 最低 收盤 成交股數').split()
        table=next(t for t in obj['tables'] if set(fields)<=set(t.get('fields',[])))
        ix=[table['fields'].index(k) for k in fields]
        return clean_rows([[r[k] for k in ix] for r in table['data'] if len(r)>max(ix)],market,date)
    except (requests.RequestException,ValueError,KeyError,IndexError,TypeError,StopIteration,AttributeError):
        return pd.DataFrame()


@st.cache_data(ttl=900,show_spinner=False)
def snapshots(slot):
    with ThreadPoolExecutor(2) as p:
        return list(p.map(bulk,['上市','上櫃']))


def cutoff():
    t=now()
    return t.normalize().tz_localize(None)-pd.Timedelta(days=int(t.hour<15))


def valid_day():
    return [x for x in snapshots(now().strftime('%Y%m%d%H')) if not x.empty and x.日期.max()<=cutoff()]


def screen(series):
    # Align on market trading dates. Require full rows per stock, no filling.
    blocks=[]
    for market,frame in series.groupby('市場'):
        dates=sorted(frame.日期.unique())[-22:]
        if len(dates)<22:
            continue
        frame=frame[frame.日期.isin(dates)].sort_values('日期')
        g=frame.groupby('代號')
        frame=frame[g['日期'].transform('nunique')==22].copy()
        if frame.empty:
            continue
        mats={k:frame.pivot(index='日期',columns='代號',values=k) for k in '開高低收量'}
        o,h,l,c,v=[mats[k] for k in '開高低收量']
        def calc(i):
            top=h.iloc[i-20:i].max()
            bottom=l.iloc[i-20:i].min()
            ratio=v.iloc[i]/v.iloc[i-20:i].mean()
            price=c.iloc[i]
            gap=(1-price/top)*100
            tests={'接近突破':gap.between(0,5)&(price<top)&(l.iloc[i-4:i+1].min()>l.iloc[i-9:i-4].min())&((price/c.iloc[i-1]-1).abs().lt(.03)),
                   '量縮回測':(v.iloc[i]<v.iloc[i-5:i].mean()*.8)&(price<c.iloc[i-1])&(price>=c.iloc[i-19:i+1].mean())&((price/c.iloc[i-19:i+1].mean())<=1.03),
                   'J02':(price/o.iloc[i]>=1.03-1e-10)&(ratio>=1.5)&(price>c.iloc[i-1]),
                   'J05':(top<=bottom*1.15)&(price>top)&(ratio>=1.2),
                   'J11':(h.iloc[i]>=top)&(ratio>=2)&(price<o.iloc[i])&((price-l.iloc[i])<=(h.iloc[i]-l.iloc[i])/3),
                   'J19':price<bottom}
            return pd.DataFrame(tests),ratio
        today,ratio=calc(21)
        prev,_=calc(20)
        base=frame.loc[frame.日期==dates[-1]].set_index('代號')[['名稱','市場','收']]
        base['量比']=ratio.round(2)
        base['漲跌%']=((c.iloc[-1]/c.iloc[-2]-1)*100).round(2)
        for label,mask in [('本日',today),('新出現',today&~prev),('前日',prev)]:
            base[label]=pd.Series([' '.join(mask.columns[row]) for row in mask.to_numpy(dtype=bool)],index=mask.index)
        blocks.append(base.reset_index())
    return pd.concat(blocks,ignore_index=True) if blocks else pd.DataFrame()


def full_market(days,progress=None):
    def single(pair):
        f=bulk(*pair)
        if f.empty:
            f=bulk(*pair)
        return f
    with ThreadPoolExecutor(4) as pool:
        pending=[pool.submit(single,(m,d)) for d in reversed(days) for m in ('上市','上櫃')]
        frames=[]
        for task in as_completed(pending):
            frames.append(task.result())
            if progress is not None:
                progress['count']=len(frames)
    return screen(pd.concat(frames,ignore_index=True)) if any(not a.empty for a in frames) else pd.DataFrame()


@st.cache_resource(ttl=21600,show_spinner=False,max_entries=4)
def shared_scan(days):
    # This cache holds public quotes only, never a user's watchlist.
    state={'count':0}
    worker=ThreadPoolExecutor(1)
    task=worker.submit(full_market,days,state)
    worker.shutdown(wait=False)
    return task,state


@st.fragment(run_every=5)
def show_progress(days):
    task,state=shared_scan(days)
    if task.done():
        st.rerun()
    else:
        st.progress(state['count']/44,text=f"已處理 {state['count']}/44 份兩市日報。可先查看其他頁面，再回來看結果。")


def open_stock(codes):
    if codes:
        s=st.selectbox('選一檔看個股摘要',codes)
        if st.button('開啟個股研究'):
            go('個股概況',s)


def market_page(fetch):
    st.header('市場掃描')
    st.caption('上市、上櫃四位數非 0 開頭代號，排除無量或異常報價。興櫃與 ETF 未納入。')
    frames=valid_day()
    if not frames:
        st.warning('未取得收盤快照。仍可嘗試逐日掃描。')
    for f in frames:
        st.write(f'{f.市場.iloc[0]} · {f.日期.iloc[0]:%Y/%m/%d} · {len(f):,} 檔有效報價')
    if any((cutoff()-df.日期.max()).days>=4 for df in frames):
        st.warning('收盤快照已超過3個日曆日，請先確認最近交易日。')
    if len(frames)<2:
        st.warning('快照未涵蓋兩個市場。')
    with st.expander('快速掃描｜開盤到收盤的變化',expanded=True):
        if frames:
            df=pd.concat(frames,ignore_index=True)
            df['實體%']=((df.收/df.開-1)*100).round(2)
            df['收盤位置%']=((df.收-df.低)/(df.高-df.低).replace(0,np.nan)*100).round(1)
            df['成交張數']=(df.量/1000).round()
            channel=st.radio('當日型態',['長紅','高檔回落','全部'],horizontal=True)
            if channel=='長紅':
                df=df.loc[(df['實體%']>=3)&(df['收盤位置%']>=75)]
            if channel=='高檔回落':
                df=df.loc[(df.高>=df.開*1.03)&(df.收<df.開)&(df['收盤位置%']<=33.34)]
            st.caption('長紅取實體至少3%且收在區間上四分之一。回落取最高比開盤高至少3%、收黑且收在下三分之一。此處未檢查均量。')
            st.dataframe(df.sort_values('成交張數',ascending=False)[['代號','名稱','市場','收','實體%','收盤位置%','成交張數','日期']],hide_index=True,width='stretch',height=245)
    st.subheader('跨日比較')
    st.caption('依加權指數或 0050 最近22個有效交易日，逐日讀取證交所與櫃買中心行情。首次查詢需要等待，完成後快取6小時。')
    key='bulk_results'
    if st.button('掃描兩市近 22 日',type='primary'):
        st.session_state.pop(key,None)
        try:
            try:
                index=reference('^TWII')
                days=tuple(index.index[index.Open.notna()][-22:])
            except Exception:
                days=()
            if len(days)!=22:
                _,data=fetch('0050')
                days=tuple(j.closed_bars(data,now()).index[-22:])
            if len(days)!=22:
                raise ValueError('資料不足')
            st.session_state[key]=days
        except (ValueError,KeyError,TypeError,AttributeError):
            st.warning('無法核對交易日。')
    if key not in st.session_state:
        return
    days=st.session_state[key]
    task,progress=shared_scan(days)
    if not task.done():
        show_progress(days)
        return
    try:
        result=task.result()
    except Exception:
        st.error('兩市資料未完成，請改看當日快照。')
        return
    if result.empty:
        st.warning('未取得完整22日行情。請先看上方當日快速掃描。')
        if st.button('重試缺漏的兩市行情'):
            shared_scan.clear(days)
            st.rerun()
        return
    st.write(f'{days[-1]:%Y/%m/%d} · 有效 {len(result):,} 檔 · 前日 {days[-2]:%m/%d}')
    if result.市場.nunique()<2 and st.button('重試兩市資料'):
        shared_scan.clear(days)
        st.rerun()
    for m in ['上市','上櫃']:
        count=int((result.市場==m).sum())
        if not count:
            st.warning(f'{m}未取得完整22日資料，已排除。')
        else:
            st.caption(f'{m} {count} 檔')
    st.caption('新出現指昨日未觸發而今日觸發。接近突破看收盤距前高5%內、低點墊高、漲跌不到3%。量縮回測看收跌、成交量低於前5日均量八成且在月線上方3%內。')
    scope=st.radio('訊號日期',['新出現','本日','前日'],horizontal=True)
    sel=st.selectbox('條件',['全部','接近突破','量縮回測','J02','J05','J11','J19'])
    if any(not f.empty and f.日期.max()>days[-1] for f in frames):
        st.warning('快照日期較新，請留意本次跨日資料落後。')
    s=result.loc[result[scope].str.contains(sel,regex=False) if sel!='全部' else result[scope].ne('')].sort_values('量比',ascending=False)
    st.write(f'符合 {len(s)} 檔')
    st.dataframe(s,hide_index=True,width='stretch')
    st.download_button('下載這次篩選結果',s.to_csv(index=False).encode('utf-8-sig'),'radar.csv')
    open_stock(s.代號.tolist())

@st.cache_data(ttl=21600,show_spinner=False,max_entries=100)
def income(symbol):
    try:
        return yf.Ticker(symbol).quarterly_income_stmt
    except Exception:
        return None


def external(code,symbol,d,inst_fetch):
    inst=None
    if code!='7719' and symbol and symbol.endswith(('.TW','.TWO')):
        try:
            inst=inst_fetch('TWSE' if symbol.endswith('.TW') else 'TPEX',code,tuple(d.index[-3:].strftime('%Y-%m-%d')))
        except Exception:
            pass
    return inst,income(symbol)


def verify(code,d):
    frames=valid_day()
    for raw in frames:
        part=raw.loc[raw.代號==code]
        if part.empty:
            continue
        x=part.iloc[0]
        if x.日期!=d.index[-1]:
            return f'官方日期 {x.日期:%Y/%m/%d} 與日K不同，暫不核對。'
        if abs(x.收-d.Close.iloc[-1])>.005:
            return f'收盤價不一致，官方 {x.收:.2f}、日K {d.Close.iloc[-1]:.2f}，請先查明。'
        return '同日官方收盤價相符。'
    return '官方快照缺少此代號，未交叉核對。'


@st.cache_data(ttl=600,show_spinner=False,max_entries=80)
def hourly(symbol,slot):
    try:
        df=yf.Ticker(symbol).history(period='1mo',interval='60m',auto_adjust=False)
        c=df.loc[df.index+pd.Timedelta(hours=1)<=now(),'Close'].dropna()
        if len(c)>=21:
            return f'60分K · {c.index[-1]:%m/%d %H:%M} 起始棒 · 收盤在20根均線'+('上方' if c.iloc[-1]>c.tail(20).mean() else '下方')
    except Exception:
        pass
    return '60分K資料不足。'


def summary(code,symbol,raw,rev_fetch,inst_fetch,email,secret):
    if not re.fullmatch('[0-9]{4,6}',code):
        return
    try:
        d=j.closed_bars(raw,now())
    except (ValueError,KeyError,TypeError,AttributeError):
        st.info('有效日K未滿80根或行情異常，暫不判讀。')
        return
    date=d.index[-1]
    cols=trend(d)
    vr=d.Volume.iloc[-1]/d.Volume.iloc[-21:-1].mean()
    alerts=j.risks(d,vr,None)[:2]+exit_rows(d)
    with st.container(border=True):
        st.subheader('個股摘要')
        st.caption(f'{code} · 收盤日 {date:%Y/%m/%d} · {d.Close.iloc[-1]:.2f} 元 · 量比 {vr:.2f}')
        st.write('　'.join(f'**{k}** {v}' for k,v in cols.items()))
        st.caption('月、週、日各以最近已結束的 6、10、20 期均線及斜率判斷。當月不計。')
        status='趨勢方向一致' if len(set(cols.values()))==1 and '資料不足' not in cols.values() else '週期未一致或資料不足'
        st.write('**觀察結論**　'+status+('，風報比未達門檻。' if alerts[1][1] else '，請同時核對支撐與成本。'))
        if alerts[1][1] is None:
            st.info(alerts[1][2])
        else:
            (st.warning if alerts[1][1] else st.success)(alerts[1][2])
        active=[title for title,a,_ in alerts if a and not title.startswith('J12')]
        if active:
            st.warning('留意 '+'、'.join(active))
        st.write(f'若收盤低於 {d.Low.iloc[-21:-1].min():.2f}，近20日支撐失守，需重新評估。')
        key=(code,str(date),float(d.Close.iloc[-1]))
        if st.button('核對報價、60 分K、法人與財報',key='check_full'):
            inst,inc=external(code,symbol,d,inst_fetch)
            rev=rev_fetch(code,'TWSE' if str(symbol).endswith('.TW') else 'TPEX')
            st.session_state.review_data=(key,verify(code,d),hourly(symbol,now().strftime('%Y%m%d%H')),j.revenue_gap(d,rev),exit_rows(d,inst,inc))
        res=st.session_state.get('review_data')
        if res and res[0]==key:
            _,quote,hour,rev,exits=res
            st.write(quote)
            st.write(hour)
            alerts=alerts[:2]+[rev]+exits
            for n,a,why in (rev,exits[2],exits[-1]):
                st.write(f'**{n}** · '+('暫不判定' if a is None else '觸發' if a else '未觸發'))
                st.caption(why)
        with st.expander('風險判斷依據'):
            for name,on,msg in alerts:
                flag='暫不判定' if on is None else ('觸發' if on else '未觸發')
                st.write(f'**{name}** · {flag}')
                st.caption(msg)
        with st.expander('AI 個股研究助理'):
            prompt=(f'只根據以下公開數據，用繁體中文解釋 {code} 截至 {date:%Y/%m/%d} 的觀察理由、風險、失效條件與缺漏。'
                    '說明哪些證據互相矛盾，不預測價格、不下買賣指令。\n'+str(cols)+'\n'+
                    '\n'.join(f'{n}：{msg}' + ('（觸發）' if a else '（未觸發）') for n,a,msg in alerts if a is not None))
            st.caption('可複製下列內容到 ChatGPT。只含代號及公開行情分析，不含帳號、部位與筆記。')
            st.code(prompt,language=None,wrap_lines=True)
            if email and email==secret('RESEARCH_OWNER_EMAIL') and secret('OPENAI_API_KEY'):
                st.caption('按下後把上方資料送至 OpenAI API，可能產生費用。')
                if st.button('送出一次研究請求'):
                    try:
                        resp=requests.post('https://api.openai.com/v1/responses',
                            headers={'Authorization':'Bearer '+secret('OPENAI_API_KEY')},
                            json={'model':secret('RESEARCH_MODEL') or 'gpt-4.1-mini','store':False,
                                  'input':prompt,'max_output_tokens':700},timeout=30)
                        resp.raise_for_status()
                        text=''.join(p.get('text','') for o in resp.json()['output'] for p in o.get('content',[]) if p.get('type')=='output_text')
                        st.text(text or '未取得文字結果。')
                    except Exception:
                        st.warning('研究服務未回應，請用上方資料自行核對。')


def center(email):
    st.header('我的中心')
    st.caption('已登入' if email else '訪客模式 · 重新開啟網站時，本次工作階段的資料可能消失。')
    fav=st.session_state.get('watchlist',[])
    st.write('我的最愛　'+('、'.join(fav) or '尚未加入股票'))
    if fav:
        open_stock(fav)
    st.caption('最愛不再自動寫進網址。可下載清單保管，或到個股概況的帳號區登入與管理同步。')
    st.download_button('下載自選股清單',json.dumps(fav),'watchlist.json')
    f=st.file_uploader('從已下載的清單合併代號',type='json')
    if f and st.button('合併到我的最愛'):
        try:
            items=json.loads(f.getvalue())
            if not isinstance(items,list) or not all(isinstance(x,str) and re.fullmatch('[A-Za-z0-9]{1,10}',x) for x in items):
                raise ValueError()
            st.session_state.watchlist=list(dict.fromkeys(fav+[x.upper() for x in items]))[:30]
            st.rerun()
        except ValueError:
            st.error('清單格式不符。')
    if st.button('前往個股概況與帳號管理'):
        go('個股概況')
    st.subheader('本次模擬交易')
    log=st.session_state.get('paper_log',[])
    if log:
        tab=pd.DataFrame(log)
        realized=pd.to_numeric(tab['獲利'],errors='coerce').dropna()
        if len(realized):
            st.write(f'已賣出 {len(realized)} 筆 · 獲利筆數占比 {(realized>0).mean():.1%}（未扣成本）')
        st.dataframe(tab,hide_index=True)
        st.download_button('下載模擬紀錄',tab.to_csv(index=False).encode('utf-8-sig'),'paper.csv')
    else:
        st.caption('目前沒有模擬紀錄。')
    if st.button('開啟離線交易日誌'):
        go('交易日誌')


def journal():
    st.header('離線交易日誌')
    st.write('下載後在電腦瀏覽器開啟，輸入已結束的交易。每次結束前下載備份，下次開啟可匯入延續。')
    st.caption('資料只在離線頁面記憶體中處理，不傳回網站。備份是未加密檔案，請自行妥善保管。')
    st.download_button('下載離線日誌',Path(__file__).with_name('journal.html').read_bytes(),'J-trades.html','text/html',type='primary')


def learn():
    st.header('風報比練習')
    st.write('假設進場100元，停損95元，目標115元。每股願意承擔5元風險。')
    choice=st.radio('不計成本，風險與可能利潤的比例是多少？',['1：2','1：3','3：1'],index=None)
    if choice=='1：3':
        st.success('答對了。可能利潤15元除以每股風險5元，得到3。')
    elif choice:
        st.info('先算 115 − 100，再除以 100 − 95。')
    st.caption('即使達到1：3，也要看勝率、成本與跳空風險。')
    if st.button('用自己的價格試算'):
        go('資金管理')


def home():
    st.header('今日總覽')
    st.caption('台股收盤資料 · 台北時間 15 點前排除當日未確認行情')
    a,b=st.columns(2)
    if a.button('找觀察名單',width='stretch',type='primary'):
        go('市場掃描')
    if b.button('檢查自選股',width='stretch'):
        go('選股器')
    with st.spinner('核對上市、上櫃收盤資料…'):
        frames=valid_day()
    for df in frames:
        up=int((df.收>df.開).sum())
        down=int((df.收<df.開).sum())
        value=df.收/df.開-1
        with st.container(border=True):
            st.subheader(f'{df.市場.iloc[0]}　{df.日期.iloc[0]:%m/%d}')
            st.write(f'**{up:,}** 收紅　 **{down:,}** 收黑　 **{len(df)-up-down}** 開收同價')
            st.progress(up/len(df),text=f'收紅占 {up/len(df):.1%} · 有效報價 {len(df):,} 檔')
            st.caption(f'紅K實體至少3%有 {(value>=.03).sum()} 檔，黑K實體至少3%有 {(value<=-.03).sum()} 檔。')
    if any((cutoff()-df.日期.max()).days>=4 for df in frames):
        st.warning('收盤快照已超過3個日曆日，請先確認最近交易日。')
    if len(frames)<2:
        st.info('行情尚未齊全。缺少的市場未列入統計。')
    st.caption('證交所及櫃買中心 · 四位數非0開頭、有成交的有效報價。紅黑依當日開收比較，與相對昨收的漲跌家數不同。')
    if st.button('看指數、成交與法人資金',width='stretch'):
        go('指數與資金')
    st.subheader('上次自選股檢查')
    report=st.session_state.get('j_all_report_v3')
    if report:
        st.caption(f'查詢時間 {report[2]:%Y/%m/%d %H:%M}，重查可更新。')
        for r in report[1]:
            if len(r)==2:
                st.write(' · '.join(r))
            else:
                st.write(f'{r[0]}　{r[2]:%m/%d}　' + ('、'.join(n for n,on,_ in r[-2] if on) or '可判定項目未觸發'))
    else:
        st.caption('到智慧雷達檢查代號，這裡會列出本次瀏覽最近一次的結果。')
