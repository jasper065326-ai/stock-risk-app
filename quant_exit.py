"""JQ-8.0-r1: frozen close-confirmed exit-policy comparisons.

This is research only. No broker integration or execution promises.
Signals use only completed bars; assumed fills occur at the next observed
eligible session's open, not at a stop's trigger price. Baseline V7 matches
the earlier simulator for data with valid volume.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd

VERSION = "JQ-8.0-r1"
BASE = "V7原退出"
PRIMARY = "ATR初始＋移動"
SPECS = {
    BASE: "沿用原策略退出訊號＋20個交易日持有上限",
    "固定停損": "原退出＋收盤低於進場價5%（次有效開盤退出）",
    "ATR初始停損": "原退出＋進場價減訊號日ATR14×2；收盤觸發",
    PRIMARY: "原退出＋2ATR14初始停損＋最高收盤減3ATR14的只升不降移動停損",
    "時間停損": "原退出＋持有滿8日、收盤不高於進場價則次有效開盤退出",
    "市場轉弱": "原退出＋所屬市場當日確認空頭；基準覆蓋不足不研究",
    "進場限價": "原退出＋信號收盤×1.03的次日開盤買進上限；超過即取消當次委託",
}
COSTS = {"US": (.0015,.0015), "TW": (.002,.005)}
MAX_DAYS = 20
ATR_PERIOD = 14
FIXED_PCT = .05
INITIAL_ATR = 2.
TRAIL_ATR = 3.
TIME_DAYS = 8
ENTRY_CAP_PCT = .03

def prepare(d):
    """Past-only ATR and arrays used for multiple policies."""
    if not d.index.is_monotonic_increasing or d.index.has_duplicates:
        raise ValueError("dates not strictly increasing")
    cols = ["Open", "High", "Low", "Close"]
    a = d[cols].to_numpy(dtype=float)
    if not np.isfinite(a).all() or (a <= 0).any():
        raise ValueError("nonfinite/nonpositive OHLC")
    if (a[:,1] < np.maximum(a[:,0],a[:,3])).any() or (a[:,2] > np.minimum(a[:,0],a[:,3])).any():
        raise ValueError("invalid high/low")
    c = d["Close"]
    tr = pd.concat([d["High"]-d["Low"], (d["High"]-c.shift()).abs(), (d["Low"]-c.shift()).abs()],axis=1).max(axis=1)
    atr = tr.rolling(ATR_PERIOD,min_periods=ATR_PERIOD).mean().to_numpy(dtype=float)
    vol = pd.to_numeric(d["Volume"],errors="coerce").to_numpy(dtype=float) if "Volume" in d else np.zeros(len(d))
    return dict(open=a[:,0],close=a[:,3],atr=atr,volume=vol,dates=d.index.strftime("%Y-%m-%d").to_numpy(),index=d.index)

def _array(x, index, default=False):
    if x is None:
        return np.full(len(index),default)
    return x.reindex(index).fillna(default).to_numpy()

def compare_coverage(ready,regime,policy,index,start,end,prepared):
    usable=_array(ready,index).astype(bool)
    if policy=="市場轉弱":
        usable &= _array(regime,index,"資料不足")!="資料不足"
    if policy in ("ATR初始停損",PRIMARY):
        usable &= np.isfinite(prepared["atr"]) & (prepared["atr"]>0)
    return float(usable[start:end].mean())

def simulate(d,signal,exit_signal,ready,regime,start,end,cost_buy,cost_sell,policy=BASE,*,use_volume=True,prepared=None,detail=True):
    if policy not in SPECS: raise ValueError("unknown policy")
    if not (0<=start<end<=len(d)): raise ValueError("invalid window")
    if not (0<=cost_buy<.1 and 0<=cost_sell<.1): raise ValueError("invalid fractional costs")
    z=prepared if prepared is not None else prepare(d)
    op,cl,atr,vol,dates=z["open"],z["close"],z["atr"],z["volume"],z["dates"]
    idx=z["index"]
    sig=_array(signal,idx).astype(bool)
    ex=_array(exit_signal,idx).astype(bool)
    rd=_array(ready,idx).astype(bool)
    reg=_array(regime,idx,"資料不足")
    cov=compare_coverage(ready,regime,policy,idx,start,end,z)
    if cov<.85:
        return {"available":False,"coverage":cov,"reason":"規則或必要市場／ATR資料覆蓋不足85%"}
    cash=1.; shares=0.; entry_cost=0.; entry_i=-1; entry_price=0.; entry_signal=-1
    peak_close=0.; initial_stop=np.nan; trail_stop=np.nan; mae=0.; mfe=0.
    pending=None; pending_signal=-1; pending_price=np.nan; pending_atr=np.nan
    curves=[]; bench=[]; traded=[]; trades=[]; skipped_zero=0; delayed=0; gap_cancel=0; exposure=0
    benchmark_shares=1./(op[start]*(1+cost_buy))
    # No carried-in position/order at a research window's left boundary.
    for i in range(start,end):
        opening=float(op[i]); close=float(cl[i]); fill_ok=(not use_volume) or (math.isfinite(vol[i]) and vol[i]>0)
        if pending=="BUY" and shares==0:
            if not fill_ok:
                skipped_zero+=1
            elif policy=="進場限價" and opening>pending_price*(1+ENTRY_CAP_PCT)+1e-12:
                gap_cancel+=1
            else:
                entry_cost=cash; shares=cash/(opening*(1+cost_buy)); cash=0.
                entry_i=i; entry_price=opening; entry_signal=pending_signal
                peak_close=opening; mae=mfe=0.
                initial_stop=opening-INITIAL_ATR*pending_atr if math.isfinite(pending_atr) else np.nan
                trail_stop=initial_stop
            pending=None; pending_signal=-1
        elif pending is not None and shares>0:
            if not fill_ok:
                delayed+=1
            else:
                cash=shares*opening*(1-cost_sell)
                net=(cash/entry_cost-1)*100
                traded.append(net)
                if detail:
                    trades.append({"進場訊號日":dates[entry_signal],"進場日期":dates[entry_i],"進場價":entry_price,
                        "出場訊號日":dates[pending_signal],"出場日期":dates[i],"出場價":opening,
                        "出場原因":pending,"持有交易日":i-entry_i,"淨報酬%":net,
                        "出場跳空%":(opening/cl[pending_signal]-1)*100,
                        "持有期收盤MAE%":mae*100,"持有期收盤MFE%":mfe*100,
                        "進場市場環境":str(reg[entry_signal])})
                shares=0.; entry_i=-1; pending=None; pending_signal=-1
        equity=cash+shares*close*(1-cost_sell)
        curves.append(equity); bench.append(benchmark_shares*close*(1-cost_sell))
        if shares>0:
            exposure+=1
            r=close/entry_price-1; mae=min(mae,r); mfe=max(mfe,r)
            peak_close=max(peak_close,close)
            if policy==PRIMARY and math.isfinite(atr[i]) and atr[i]>0:
                trail_stop=max(trail_stop,peak_close-TRAIL_ATR*atr[i]) if math.isfinite(trail_stop) else peak_close-TRAIL_ATR*atr[i]
            # A pending exit delayed by a zero-volume session is not overwritten.
            if pending is not None: continue
            why=None
            # Protective triggers deliberately precede original exit labels. They
            # are all close-confirmed and execute at the same next eligible open.
            if policy=="固定停損" and close<=entry_price*(1-FIXED_PCT): why="5%固定停損"
            elif policy=="ATR初始停損" and math.isfinite(initial_stop) and close<=initial_stop: why="2ATR初始停損"
            elif policy==PRIMARY and math.isfinite(trail_stop) and close<=trail_stop: why="ATR移動停損"
            elif policy=="時間停損" and i-entry_i+1>=TIME_DAYS and close<=entry_price: why="8日時間停損"
            elif policy=="市場轉弱" and reg[i]=="空頭": why="市場轉弱"
            elif ex[i]: why="原策略退出"
            elif i-entry_i+1>=MAX_DAYS: why="持有期限"
            if why:pending=why;pending_signal=i
        elif sig[i] and rd[i]:
            if policy not in ("ATR初始停損",PRIMARY) or (math.isfinite(atr[i]) and atr[i]>0):
                pending="BUY";pending_signal=i;pending_price=close;pending_atr=float(atr[i])
    curve=np.asarray(curves,dtype=float); bench=np.asarray(bench,dtype=float)
    peak=np.maximum.accumulate(np.r_[1.,curve])[1:]
    wins=[x for x in traded if x>0]; losses=[x for x in traded if x<0]
    outcome={"available":True,"coverage":cov,"return":float((curve[-1]-1)*100),
        "benchmark":float((bench[-1]-1)*100),"drawdown":float(((curve/peak)-1).min()*100),
        "count":len(traded),"win":100*len(wins)/len(traded) if traded else None,
        "expectancy":float(np.mean(traded)) if traded else None,
        "profit_factor":sum(wins)/abs(sum(losses)) if losses else None,
        "exposure":100*exposure/(end-start),"open":shares>0,
        "pending":pending,"pending_signal_date":str(dates[pending_signal]) if pending_signal>=0 else None,
        "signals":int((sig[start:end]&rd[start:end]).sum()),"gap_canceled":gap_cancel,
        "zero_volume_entry_canceled":skipped_zero,"zero_volume_exit_delay_days":delayed,
        "open_entry_date":str(dates[entry_i]) if shares>0 else None,
        "open_entry_price":float(entry_price) if shares>0 else None,
        "last_trail_stop":float(trail_stop) if shares>0 and math.isfinite(trail_stop) else None}
    if detail:
        outcome.update({"equity":pd.DataFrame({"策略":curve,"買入持有":bench},index=idx[start:end]),
                        "trades":pd.DataFrame(trades)})
    return outcome

def statistics(p):
    if not p["available"]:
        return {"規則覆蓋%":round(p["coverage"]*100,2),"資料狀態":"資料不足","理由":p["reason"]}
    f=lambda x:round(float(x),4) if x is not None and math.isfinite(x) else None
    return {"規則覆蓋%":round(p["coverage"]*100,2),"資料狀態":"可研究",
          "淨報酬%":f(p["return"]),"買入持有%":f(p["benchmark"]),"最大回撤%":f(p["drawdown"]),
          "平倉筆數":p["count"],"勝率%":f(p["win"]),"每筆平均淨報酬%":f(p["expectancy"]),
          "獲利因子":f(p["profit_factor"]),"持倉交易日%":f(p["exposure"]),
          "取消追價筆數":p["gap_canceled"],"無量取消進場":p["zero_volume_entry_canceled"],
          "無量延遲出場天數":p["zero_volume_exit_delay_days"],"期末持倉":p["open"]}

def paired_windows(d,signal,exit_signal,ready,regime,buy,sell,policy,*,use_volume=True,prepared=None):
    """Fixed 252-day context then non-overlapping 63-day test, reset cash."""
    z=prepared if prepared is not None else prepare(d)
    rows=[]
    for start in range(80+252,len(d)-62,63):
        end=start+63
        kw={"use_volume":use_volume,"prepared":z,"detail":False}
        b=simulate(d,signal,exit_signal,ready,regime,start,end,buy,sell,BASE,**kw)
        p=simulate(d,signal,exit_signal,ready,regime,start,end,buy,sell,policy,**kw)
        if not b["available"] or not p["available"]:continue
        rows.append({"起日":str(z["dates"][start]),"迄日":str(z["dates"][end-1]),"原規則%":b["return"],
                     "變體%":p["return"],"淨報酬差百分點":p["return"]-b["return"],
                     "原回撤%":b["drawdown"],"變體回撤%":p["drawdown"],"回撤改善百分點":p["drawdown"]-b["drawdown"],
                     "原平倉筆數":b["count"],"變體平倉筆數":p["count"]})
    return rows
