"""J-06 v0.1: causal features, diagonal Gaussian HMM and walk-forward research.
No brokerage orders, fabricated market data or external ML service.
"""
import numpy as np
import pandas as pd

VERSION = "J-06 v0.1"
STATES = ["弱勢型", "中性型", "強勢型"]
BASE = ["5日報酬", "20日報酬", "20日波動", "均量比", "EMA30偏離", "MACD柱相對價", "回撤20日", "布林寬度"]
CHIP = ["分點淨買集中", "分點淨賣集中", "分點成交集中"]


def dates(index):
    idx = pd.DatetimeIndex(pd.to_datetime(index, errors="raise"))
    if idx.isna().any():
        raise ValueError("日期缺漏。")
    if idx.tz is not None:
        idx = idx.tz_convert("Asia/Taipei").tz_localize(None)
    return idx.normalize()


def clean_history(raw, asof=None):
    if raw is None or not len(raw):
        raise ValueError("未取得日K資料。")
    required = ["Open", "High", "Low", "Close", "Volume"]
    if not set(required).issubset(raw.columns):
        raise ValueError("日K缺少 OHLCV 欄位。")
    d = raw[required].apply(pd.to_numeric, errors="coerce").copy()
    d.index = dates(d.index)
    if d.index.duplicated().any():
        raise ValueError("行情日期重複，請先核對來源。")
    d = d.sort_index()
    if asof is not None:
        d = d.loc[:pd.Timestamp(asof)]
    good = np.isfinite(d).all(axis=1) & (d[required[:4]] > 0).all(axis=1)
    good &= (d.Volume > 0) & (d.High >= d[["Open","Close","Low"]].max(axis=1))
    good &= d.Low <= d[["Open","Close","High"]].min(axis=1)
    if not good.all():
        raise ValueError(f"日K有 {int((~good).sum())} 筆無效/無量記錄，請先核對，不填補。")
    return d


def branch_features(raw):
    """Input one stock only; dates and buy/sell SHARES (not lots). Missing days remain missing."""
    required = ["date", "branch", "buy_shares", "sell_shares"]
    if not set(required).issubset(raw.columns):
        raise ValueError("分點 CSV 必須有 date, branch, buy_shares, sell_shares。")
    if len(raw) > 300000:
        raise ValueError("分點 CSV 超過 30 萬列，請縮小日期範圍。")
    d = raw[required].copy()
    if not d["date"].astype(str).str.fullmatch(r"\d{4}-\d{2}-\d{2}").all():
        raise ValueError("分點日期必須為 YYYY-MM-DD。")
    d["date"] = dates(d["date"])
    if d.branch.isna().any() or (d.branch.astype(str).str.strip()=="").any():
        raise ValueError("分點名稱缺漏。")
    d["branch"] = d.branch.astype(str).str.strip()
    d[required[2:]] = d[required[2:]].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(d[required[2:]]).all().all() or (d[required[2:]] < 0).any().any():
        raise ValueError("買賣股數必須為非負有限數字。")
    if d.duplicated(["date","branch"]).any():
        raise ValueError("同日分點重複，請先核對。")
    rows = []
    for date, g in d.groupby("date", sort=True):
        gross = g.buy_shares + g.sell_shares
        net = g.buy_shares - g.sell_shares
        total = gross.sum()
        if total <= 0 or len(g) < 3:
            continue
        rows.append([date, net.clip(lower=0).nlargest(3).sum()/total,
                     (-net).clip(lower=0).nlargest(3).sum()/total,
                     gross.nlargest(3).sum()/total, len(g)])
    if not rows:
        raise ValueError("分點資料無可計算日期（每日至少3個分點且總成交量大於0）。")
    return pd.DataFrame(rows, columns=["date"]+CHIP+["涵蓋分點數"]).set_index("date")


def features(d, chip=None):
    c, v = d.Close, d.Volume
    ma = c.rolling(20).mean()
    macd = c.ewm(span=12, adjust=False, min_periods=26).mean()-c.ewm(span=26, adjust=False, min_periods=26).mean()
    hist = macd-macd.ewm(span=9, adjust=False, min_periods=9).mean()
    x = pd.DataFrame({
        "5日報酬": c.pct_change(5, fill_method=None),
        "20日報酬": c.pct_change(20, fill_method=None),
        "20日波動": c.pct_change(fill_method=None).rolling(20).std(),
        "均量比": v/v.shift(1).rolling(20).mean(),
        "EMA30偏離": c/c.ewm(span=30, adjust=False, min_periods=30).mean()-1,
        "MACD柱相對價": hist/c,
        "回撤20日": c/c.rolling(20).max()-1,
        "布林寬度": 4*c.rolling(20).std()/ma,
    })
    if chip is not None:
        x = x.join(chip[CHIP], how="left")
    return x.replace([np.inf,-np.inf], np.nan)


def contiguous_latest(x):
    """Never bridge holes in features or substitute zeros for missing chip days."""
    ok = x.notna().all(axis=1)
    if not len(ok) or not ok.iloc[-1]:
        raise ValueError("最近一日缺少完整特徵，不能產生最新狀態。")
    bad = np.flatnonzero(~ok.to_numpy())
    start = int(bad[-1]+1) if len(bad) else 0
    return x.iloc[start:]


def _emissions(z, means, var):
    log = -.5*(np.log(2*np.pi*var)[None,:,:]+(z[:,None,:]-means[None,:,:])**2/var[None,:,:]).sum(axis=2)
    # common offset cancels in posterior calculations
    return np.exp(np.clip(log-log.max(axis=1,keepdims=True), -700, 0))


def _forward(b, trans, start):
    a=np.empty_like(b); scales=np.empty(len(b))
    prev=start
    for t in range(len(b)):
        pred=prev if t==0 else prev@trans
        row=pred*b[t]; scales[t]=max(row.sum(),1e-300)
        a[t]=row/scales[t]; prev=a[t]
    return a,scales


def train_model(x, iters=18):
    """Fit only the historical training window; order states by fitted 5-day return mean."""
    arr=np.asarray(x,float)
    if len(arr)<100 or not np.isfinite(arr).all():
        raise ValueError("模型需至少100筆完整訓練資料。")
    center=arr.mean(axis=0); spread=arr.std(axis=0)
    spread=np.where(spread>1e-10,spread,1.)
    z=np.clip((arr-center)/spread,-8,8)
    if np.std(z[:,0])<1e-6:
        raise ValueError("5日報酬無足夠變異，不能辨識狀態。")
    order=np.argsort(z[:,0]); groups=np.array_split(order,3)
    means=np.array([z[g].mean(axis=0) for g in groups])
    var=np.maximum(np.array([z[g].var(axis=0) for g in groups]),.08)
    trans=np.full((3,3),.075); np.fill_diagonal(trans,.85)
    start=np.ones(3)/3
    for _ in range(iters):
        b=_emissions(z,means,var); a,sc=_forward(b,trans,start)
        beta=np.ones_like(a)
        for t in range(len(z)-2,-1,-1):
            beta[t]=(trans@(b[t+1]*beta[t+1]))/sc[t+1]
        g=a*beta; g/=np.maximum(g.sum(axis=1,keepdims=True),1e-300)
        xi=a[:-1,:,None]*trans[None,:,:]*(b[1:]*beta[1:])[:,None,:]
        xi/=np.maximum(xi.sum(axis=(1,2),keepdims=True),1e-300)
        trans=xi.sum(axis=0)+.5; trans/=trans.sum(axis=1,keepdims=True)
        weight=g.sum(axis=0)+1e-10
        means=(g.T@z)/weight[:,None]
        var=np.maximum((g.T@(z*z))/weight[:,None]-means**2,.08)
        start=(g[0]+.05); start/=start.sum()
    permutation=np.argsort(means[:,0])
    trans=trans[np.ix_(permutation,permutation)]; means=means[permutation]; var=var[permutation]; start=start[permutation]
    b=_emissions(z,means,var)
    a,_=_forward(b,trans,start)
    # PCA of train-only standardized inputs, via SVD.
    _,sing,vec=np.linalg.svd(z-z.mean(0), full_matrices=False)
    ratio=sing**2/max((sing**2).sum(),1e-20)
    return dict(center=center,spread=spread,means=means,var=var,trans=trans,last=a[-1],pca_ratio=ratio,pca_loadings=vec,state_return=means[:,0]*spread[0]+center[0],occupancy=a.mean(axis=0))


def filter_test(model,x):
    z=np.clip((np.asarray(x,float)-model["center"])/model["spread"],-8,8)
    b=_emissions(z,model["means"],model["var"])
    p,_=_forward(b,model["trans"],model["last"]@model["trans"])
    return p


def walk_forward(x, min_train=120, block=20, window=240):
    """Each test block filtered using fit from strictly earlier bars."""
    if len(x)<min_train+20:
        raise ValueError(f"完整特徵僅 {len(x)} 日，至少需要 {min_train+20} 日（含樣本外）。")
    out=[]; bounds=[]
    for i in range(min_train,len(x),block):
        train=x.iloc[max(0,i-window):i]
        test=x.iloc[i:i+block]
        model=train_model(train)
        p=filter_test(model,test)
        out.append(pd.DataFrame(p,index=test.index,columns=STATES))
        bounds.append([train.index[0],train.index[-1],test.index[0],test.index[-1]])
    return pd.concat(out),pd.DataFrame(bounds,columns=["訓練起","訓練迄","驗證起","驗證迄"])


def backtest(d, probs, hold=5, threshold=.65, fee=.001425, tax=.003, slip=.0005):
    """Non-overlapping event study: signal at close t, next open, exit close at t+hold."""
    if hold not in (5,10,20) or not 0<threshold<=1:
        raise ValueError("回測參數不合法。")
    rows=[]; next_available=0
    for dt,p in probs["強勢型"].items():
        pos=d.index.get_loc(dt)
        if p<threshold or pos+1<next_available or pos+hold>=len(d): continue
        entry=pos+1; exit=pos+hold
        buy=d.Open.iloc[entry]*(1+slip)*(1+fee)
        sell=d.Close.iloc[exit]*(1-slip)*(1-fee-tax)
        net=sell/buy-1
        rows.append([dt,d.index[entry],d.index[exit],p,d.Open.iloc[entry],d.Close.iloc[exit],net])
        next_available=exit+1
    return pd.DataFrame(rows,columns=["訊號日","進場日","出場日","強勢狀態機率","開盤進場","收盤出場","淨報酬"])


def render(get_history, get_insti=None, default_code="2330"):
    import streamlit as st
    import plotly.graph_objects as go
    st.subheader("J-06 籌碼與市場狀態研究")
    st.caption(f"{VERSION}｜多變量統計 × 高斯隱馬可夫模型（HMM）× 滾動樣本外驗證。研究用途，不是買賣指令。")
    st.info("可先研究價格量能；只有匯入足夠且連續的分點資料，才會啟用籌碼維度。分點不等於特定主力，模型狀態不代表吸籌／出貨的真實意圖。")
    code=st.text_input("台股普通股代號",value=str(default_code),key="j06_code").strip()
    months=st.selectbox("官方歷史行情範圍",[14,24,36],key="j06_months")
    hold=st.selectbox("樣本外固定持有交易日",[5,10,20],key="j06_hold")
    st.caption("預先固定研究規則：強勢狀態機率 ≥65%，下一日開盤進、持有指定日數收盤出；不重疊交易。")
    up=st.file_uploader("選用：該股歷史券商分點 CSV（股數）",type=["csv"],key="j06_branch")
    st.caption("欄位：date（YYYY-MM-DD）、branch、buy_shares、sell_shares；同日同分點一列。限已公開可取得的資料，請勿上傳帳戶、個資或委託單。")
    st.download_button("下載空白分點格式","date,branch,buy_shares,sell_shares\n",file_name="j06_branch_template.csv",key="j06_template")
    source=st.text_input("分點來源與涵蓋範圍（有上傳時必填）",key="j06_source",placeholder="資料提供者、全分點或部分分點")
    fetch_insti=st.checkbox("另外查最近20個交易日官方三大法人（可能較久）",key="j06_insti")
    if not st.button("執行 J-06 研究",type="primary",width="stretch",key="j06_run"):
        return
    if len(code)!=4 or not code.isdigit() or code.startswith("0"):
        st.error("請輸入四碼台股普通股代號（不含 ETF）。"); return
    if up is not None and not source.strip():
        st.error("請填入分點資料來源與涵蓋範圍。"); return
    try:
        with st.spinner("取得日K、計算特徵與逐段訓練模型…"):
            sym,raw=get_history(code,months=months)
            # Conservatively exclude current Taipei date even after close; no intraday partial-bar leakage.
            cutoff=pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).normalize()-pd.Timedelta(days=1)
            d=clean_history(raw,cutoff)
            chip=branch_features(pd.read_csv(up)) if up is not None else None
            x=contiguous_latest(features(d,chip))
            probs,bounds=walk_forward(x)
            # Future-state projection from a fresh fit through latest complete data.
            model=train_model(x.iloc[-240:])
            now=model["last"]; future=now@np.linalg.matrix_power(model["trans"],5)
            trades=backtest(d,probs,hold)
    except Exception as exc:
        st.error(f"研究未完成：{exc}")
        st.caption("資料缺漏時停止，不填造行情或機率。")
        return
    st.caption(f"{sym}｜日K {d.index[0]:%Y-%m-%d} 至 {d.index[-1]:%Y-%m-%d}（{len(d)}筆）；來源沿用原站官方優先、Yahoo 備援，實際來源未獨立追蹤。保守排除當日K棒。")
    st.caption("日K為原站未還原價格；除權息/分割、暫停交易、缺日與成交可行性可能影響結果。")
    if chip is not None:
        st.success(f"已使用匯入分點特徵：{source}；最新連續完整樣本 {len(x)}日。涵蓋程度由上傳者聲明、未獨立核驗。")
        st.dataframe(chip.tail(10),width="stretch")
    else:
        st.warning("尚無券商分點歷史資料；本次只做價格量能 HMM，不宣稱驗證主力行為。")
    st.write(f"**有效特徵 {len(x.columns)} 項｜連續完整特徵 {len(x)} 日｜樣本外 {len(probs)} 日**")
    st.subheader("市場狀態機率")
    chart=pd.DataFrame({"目前狀態":now,"5筆交易日後狀態":future},index=STATES)*100
    fig=go.Figure()
    for col,color in [("目前狀態","#2563eb"),("5筆交易日後狀態","#f59e0b")]:
        fig.add_trace(go.Bar(name=col,x=STATES,y=chart[col],marker_color=color,hovertemplate="%{x}：%{y:.2f}%<extra></extra>"))
    fig.update_layout(barmode="group",yaxis=dict(range=[0,100],ticksuffix="%"),height=330,margin=dict(l=10,r=10,t=10,b=10),legend=dict(orientation="h",y=-0.2))
    st.plotly_chart(fig,width="stretch")
    st.dataframe(chart.round(2),width="stretch")
    st.caption("HMM 三個隱藏狀態依訓練期間5日報酬中心排序；是模型狀態機率，不是未來上漲機率。5日推演使用固定轉移矩陣，並非價格預測；機率未校準，接近100%也不代表確定。")
    state_table=pd.DataFrame(model["trans"]*100,index=STATES,columns=STATES)
    st.caption("目前機率來自全可用近期訓練窗的最後一筆濾波；歷史模型績效另以樣本外計算。")
    st.dataframe(pd.DataFrame({"訓練5日報酬中心 (%)":model["state_return"]*100,"訓練濾波平均占比 (%)":model["occupancy"]*100},index=STATES).round(2),width="stretch")
    st.write("狀態轉移矩陣（單日，%）")
    st.dataframe(state_table.round(1),width="stretch")
    st.write("樣本外每日狀態演變（%）")
    st.line_chart(probs*100)
    st.subheader("訓練資料多變量統計")
    st.write("主成分解釋變異（%）")
    st.bar_chart(pd.Series(model["pca_ratio"]*100,index=[f"PC{i+1}" for i in range(len(x.columns))]))
    st.dataframe(pd.DataFrame({"PC1權重":model["pca_loadings"][0]},index=x.columns).sort_values("PC1權重",key=abs,ascending=False),width="stretch")
    corr=x.iloc[-240:].corr()
    heat=go.Figure(go.Heatmap(z=corr.to_numpy(),x=corr.columns,y=corr.index,zmin=-1,zmax=1,colorscale="RdBu_r"))
    heat.update_layout(height=420,margin=dict(l=10,r=10,t=10,b=10))
    st.plotly_chart(heat,width="stretch")
    st.caption("相關性及 PCA 僅描述變數結構，非因果或預測重要性。")
    st.subheader("滾動樣本外驗證")
    st.caption("初始120日訓練；每20日重訓（最多240個歷史觀測），每個驗證區塊只用之前資料；正向濾波不看未來。雙向手續費各0.1425%、賣出稅0.3%、雙向滑價各0.05%為研究假設，未含最低手續費或特殊稅率。")
    st.dataframe(bounds,hide_index=True,width="stretch")
    if trades.empty:
        st.warning("沒有已到期且符合固定門檻的樣本外交易。")
    else:
        r=trades["淨報酬"]
        a,b,c=st.columns(3)
        a.metric("交易數",len(r)); b.metric("淨勝率",f"{(r>0).mean():.1%}"); c.metric("淨期望值",f"{r.mean():+.2%}")
        equity=pd.Series(np.r_[1.,(1+r).cumprod()],name="資產倍數")
        dd=(equity/equity.cummax()-1).min()
        st.write(f"已結算交易資產曲線最大回撤：{dd:.2%}（全資金單股、非逐日盯市）。")
        st.line_chart(equity)
        st.dataframe(trades,hide_index=True,width="stretch")
        st.download_button("下載樣本外事件結果",trades.to_csv(index=False).encode("utf-8-sig"),file_name=f"J06_{code}_oos.csv",key="j06_export",on_click="ignore")
        st.warning("尚未證明有效。單股、樣本依賴、選股偏差、未還原價格、成交限制均可能影響結論。" + (" 交易不足30筆，證據尤其薄弱。" if len(r)<30 else " 即使超過30筆也仍需獨立驗證。"))
    if fetch_insti and get_insti and sym and (sym.endswith(".TW") or sym.endswith(".TWO")):
        try:
            with st.spinner("查詢最近20個交易日法人資料…"):
                inst=get_insti("TPEX" if sym.endswith(".TWO") else "TWSE",code,tuple(d.index[-20:].strftime("%Y-%m-%d")))
            st.subheader("近期法人買賣超（獨立觀察，不參與本次 HMM）")
            if inst is None or inst.empty:
                st.warning("無可核實法人資料。")
            else:
                st.caption(f"原站官方法人資料解析：取得 {len(inst)}/20個日期（張）；未核實欄位對應，不作模型輸入。")
                st.dataframe(inst,hide_index=True,width="stretch")
        except Exception:
            st.warning("法人資料取得失敗，保留已完成的日K研究。")
    st.caption("模型不會下單、不會將使用者 CSV 寫入 GitHub；每次按鈕運算重新訓練。自動每日學習、全市場/產業共振模型與權證避險資料尚未接入。")
