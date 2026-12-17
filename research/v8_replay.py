"""Reproduce the frozen V8 research with explicitly supplied, identified CSVs.
Usage: python replay.py --root /path/to/work --app /path/to/V7/app.py
The root must contain source.json and data/ as described in source manifest.
"""
import argparse, ast, json, math, hashlib, warnings
from pathlib import Path
import pandas as pd
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quant_exit as qe

def load_v7(app):
    tree=ast.parse(app.read_text(encoding="utf-8")); nodes=[]
    for n in tree.body:
        if isinstance(n,ast.FunctionDef) and n.name.startswith(("_jq_","_qe_")):
            n.decorator_list=[];nodes.append(n)
        elif isinstance(n,ast.Assign) and any((isinstance(t,ast.Name) and t.id.startswith(("_JQ_","_QE_"))) or (isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id=="_JQ_STRATEGIES") for t in n.targets):
            nodes.append(n)
        elif isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and isinstance(n.value.func.value,ast.Name) and n.value.func.value.id=="_JQ_STRATEGIES":
            nodes.append(n)
    g={"pd":pd,"math":math,"json":json,"_DESK_INDEXES":{"台灣":"^TWII","櫃買":"^TWOII","美國":"^GSPC"}}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<JQ7 historical core>","exec"),g)
    return g

def data(path,market):
    d=pd.read_csv(path)
    raw=len(d)
    if market in ("US","index"):
        d=d.set_index("Date")
        for k in ("Open","High","Low","Close","Volume","Adj Close"):d[k]=pd.to_numeric(d[k],errors="coerce")
        ratio=d["Adj Close"]/d["Close"]
        for k in ("Open","High","Low","Close"):d[k]=d[k]*ratio
    else:
        d=d.rename(columns={"date":"Date","open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"}).set_index("Date")
        for c in ("Open","High","Low","Close","Volume"):d[c]=pd.to_numeric(d[c],errors="coerce")
    d.index=pd.to_datetime(d.index)
    cols=["Open","High","Low","Close","Volume"]
    d=d[cols].sort_index()
    valid=d.notna().all(axis=1)&np.isfinite(d).all(axis=1)&(d[cols[:4]]>0).all(axis=1)&(d.Volume>=0)&(d.High>=d[["Open","Close"]].max(axis=1))&(d.Low<=d[["Open","Close"]].min(axis=1))
    return d.loc[valid & ~d.index.duplicated(keep="last")],raw

def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,list):return [clean(v) for v in x]
    if isinstance(x,np.generic):return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x):return None
    return x

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--root",type=Path,required=True);ap.add_argument("--app",type=Path,required=True)
    args=ap.parse_args();root=args.root;out=root/"results";out.mkdir(exist_ok=True)
    warnings.filterwarnings("ignore",category=FutureWarning)
    source=json.loads((root/"source.json").read_text());plan=source["plan"];meta=source["meta"]
    g=load_v7(args.app)
    g["_jq_now"]=lambda ticker:pd.Timestamp(plan["tw_end"] if ticker.endswith((".TW",".TWO")) else plan["us_end"])
    us_market,_=data(root/"data/GSPC.csv","index")
    tw_market=pd.read_csv(root/"data/TWII_FMTQIK.csv",parse_dates=["Date"]).set_index("Date").sort_index()
    tw_ohlc=pd.read_csv(root/"data/TWII.csv",parse_dates=["Date"]).set_index("Date")
    common=tw_market.join(tw_ohlc[["Close"]],how="inner",lsuffix="_fmt",rsuffix="_ohlc")
    assert len(common) and (common.Close_fmt==common.Close_ohlc).all()
    twd,_=data(root/"data/2330.csv","listed")
    cut_dates={"US":us_market.index[80+int((len(us_market)-80)*.6)],"TW":twd.index[80+int((len(twd)-80)*.6)]}
    quality=[];cases=[];regime_rows=[];errors=[]
    for m in meta:
        code=m["key"];market=m["market"]
        if market=="index":continue
        try:
            d,raw=data(root/"data"/f"{code}.csv",market)
            excluded_transition=0
            if code=="6945":
                # Documented 2026-06-05 transfer from emerging to OTC.
                before=len(d);d=d[d.index>=pd.Timestamp("2026-06-05")];excluded_transition=before-len(d)
            mk="US" if market=="US" else "TW"
            d=d[(d.index>=pd.Timestamp(plan["us_start"] if mk=="US" else plan["tw_start"]))&(d.index<=pd.Timestamp(plan["us_end"] if mk=="US" else plan["tw_end"]))]
            ticker=code if mk=="US" else code+(".TW" if market=="listed" else ".TWO")
            bm=us_market if market=="US" else tw_market if market=="listed" else pd.DataFrame()
            item={"ticker":ticker,"d":d,"source":"Yahoo historical snapshot adjusted OHLC" if mk=="US" else "TWSTOCK adjusted archive (volume scope unverified)",
                  "market":bm,"benchmark":"^GSPC" if mk=="US" else "^TWII" if market=="listed" else "^TWOII",
                  "market_source":"MANTA public historical GSPC" if mk=="US" else "TWSE partial official close" if market=="listed" else "未取得","raw_rows":raw,"excluded_rows":max(0,raw-len(d)-excluded_transition)}
            q=g["_qe_quality"](item);base=g["_jq_quality"](item)
            qr={"code":code,"market":market,"sector":m["sector"],"market_transition_excluded":excluded_transition,**q["row"]}
            if mk=="TW":
                qr["研究資料限制"]="來源未全面獨立校驗；成交量口徑可能不同；短期重播"
            quality.append(qr)
            if base:
                for strategy in g["_JQ_STRATEGIES"]:
                    for policy in qe.SPECS:cases.append({"code":code,"market":market,"strategy":strategy,"policy":policy,"資料狀態":"資料不足","理由":base})
                print("SKIP",code,base,flush=True);continue
            prepared=qe.prepare(d);setup=g["_qe_safe_setup"](item);reg=setup["regime"];cut=int(d.index.searchsorted(cut_dates[mk]))
            if not (80<cut<len(d)):
                raise ValueError("insufficient common split")
            b,s=qe.COSTS[mk]
            for strategy,(signal,exit_signal,ready,_) in setup["rules"].items():
                kw={"use_volume":True,"prepared":prepared}
                original=qe.simulate(d,signal,exit_signal,ready,reg,cut,len(d),b,s,qe.BASE,**kw)
                for policy in qe.SPECS:
                    v=qe.simulate(d,signal,exit_signal,ready,reg,cut,len(d),b,s,policy,**kw)
                    r={"code":code,"market":market,"sector":m["sector"],"strategy":strategy,"policy":policy,
                      "data_start":str(d.index[0].date()),"data_end":str(d.index[-1].date()),"test_start":str(d.index[cut].date()),"test_sessions":len(d)-cut,
                      "quality":q["status"],**qe.statistics(v)}
                    if v["available"] and original["available"]:
                        training=qe.simulate(d,signal,exit_signal,ready,reg,80,cut,b,s,policy,detail=False,**kw)
                        w=qe.paired_windows(d,signal,exit_signal,ready,reg,b,s,policy,**kw)
                        # Only windows where both policies closed at least one trade
                        # count in win-like paired comparisons; all-window count retained.
                        eligible=[z for z in w if z["原平倉筆數"]>0 and z["變體平倉筆數"]>0]
                        r.update({"原規則淨報酬%":original["return"],"原規則最大回撤%":original["drawdown"],"原規則平倉筆數":original["count"],
                                  "報酬差百分點":v["return"]-original["return"],"回撤改善百分點":v["drawdown"]-original["drawdown"],
                                  "研究期淨報酬%":training["return"] if training["available"] else None,
                                  "完整可比窗口數":len(w),"雙方有平倉窗口數":len(eligible),
                                  "有平倉窗口報酬改善數":sum(z["淨報酬差百分點"]>1e-9 for z in eligible),
                                  "有平倉窗口回撤改善數":sum(z["回撤改善百分點"]>1e-9 for z in eligible),
                                  "比較證據":"雙方各≥10筆" if min(v["count"],original["count"])>=10 else "平倉樣本少"})
                        if len(v["trades"]):
                            for regime,part in v["trades"].groupby("進場市場環境"):
                                regime_rows.append({"market":market,"code":code,"strategy":strategy,"policy":policy,"regime":regime,
                                    "trades":len(part),"wins":int((part["淨報酬%"]>0).sum()),"sum_return":float(part["淨報酬%"].sum())})
                    cases.append(r)
            print("OK",code,market,len(d),flush=True)
        except Exception as e:
            import traceback;traceback.print_exc();errors.append({"code":code,"error":repr(e)})
    # Keep fetch failures explicit; do not synthesize prices or results.
    for missed in source["bad"]:
        quality.append({"code":missed["key"],"market":missed["market"],"品質":"資料不足","原因":"未取得可核對日K"})
    c=pd.DataFrame(cases);qf=pd.DataFrame(quality);rf=pd.DataFrame(regime_rows)
    c.to_csv(out/"cases.csv",index=False,encoding="utf-8-sig");qf.to_csv(out/"quality.csv",index=False,encoding="utf-8-sig")
    rf.to_csv(out/"market_regime.csv",index=False,encoding="utf-8-sig")
    agg=[]
    for (market,strategy,policy),part in c.groupby(["market","strategy","policy"]):
        v=part[(part["資料狀態"]=="可研究") & part["報酬差百分點"].notna()]
        traded=v[(v["平倉筆數"]>=10)&(v["原規則平倉筆數"]>=10)]
        a={"market":market,"strategy":strategy,"policy":policy,"attempts":len(part),"comparable":len(v),"paired_10_trades":len(traded),
            "trades":v["平倉筆數"].sum(),"median_return":v["淨報酬%"].median(),"median_excess":v["報酬差百分點"].median(),
            "median_dd_improvement":v["回撤改善百分點"].median(),"better_return":int((v["報酬差百分點"]>1e-9).sum()),
            "better_drawdown":int((v["回撤改善百分點"]>1e-9).sum()),"both_better":int(((v["報酬差百分點"]>1e-9)&(v["回撤改善百分點"]>1e-9)).sum()),
            "strong_median_delta":traded["報酬差百分點"].median(),"strong_median_dd_improvement":traded["回撤改善百分點"].median(),
            "complete_paired_windows":v["完整可比窗口數"].sum(),"paired_traded_windows":v["雙方有平倉窗口數"].sum()}
        agg.append(a)
    af=pd.DataFrame(agg);af.to_csv(out/"policy_summary.csv",index=False,encoding="utf-8-sig")
    for m in meta:m["replay_file_sha256"]=hashlib.sha256((root/"data"/(m["key"]+".csv")).read_bytes()).hexdigest()
    s={"version":qe.VERSION,"research_id":plan["research_id"],"plan":plan,"policy_rules":qe.SPECS,"source_manifest":meta,"fetch_failed":source["bad"],"errors":errors,
       "sample_counts":qf.groupby("market")["有效日K"].agg(["count","sum","min","max"]).reset_index().to_dict("records"),
       "totals":{"downloaded_stocks":len(meta)-1,"unavailable_fetch":len(source["bad"]),"attempted_policy_cases":len(c),"comparable_cases":int(c["報酬差百分點"].notna().sum()),
                 "missing_rule_cases":int(c["資料狀態"].eq("資料不足").sum()),"paired_min_10_trades":int(((c["平倉筆數"]>=10)&(c["原規則平倉筆數"]>=10)).sum()),"eligible_daily_rows":int(qf["有效日K"].sum()),
                 "official_index_overlap":len(common)},
       "cut_dates":{k:str(v.date()) for k,v in cut_dates.items()},"aggregates":agg,
       "limitations":["固定政策在研究前鎖定；舊時間區間重播，不等於真正前瞻驗證。美股是先前V7研究期間之前的時間區間，同樣現存公司的便利樣本。","台股期間與V7重疊，還原行情新來源但完整性及成交量口徑未全面核驗，僅探索。6945於2026-06-05轉上櫃，轉板前資料移除；6814興櫃未取到資料。","上市加權指數部分月份缺漏，櫃買指數未取得；市場依賴政策缺資料時停用。","全部次有效交易日開盤為模擬價；不是停損保證，無交易所撮合、容量、股息現金帳或逐筆滑價。","單標的分開模擬、不是投資組合；重疊市場期間的案例並不獨立。","不以回測結果自動選擇最佳策略或核准實際交易。"]}
    s["files"]={p.name:{"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in out.glob("*.csv")}
    (out/"summary.json").write_text(json.dumps(clean(s),ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    print("SUMMARY",json.dumps(clean(s["totals"]),ensure_ascii=False),flush=True)
    print("ERRORS",errors,flush=True)

if __name__=="__main__":main()
