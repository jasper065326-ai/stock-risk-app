import ast,json,math
from pathlib import Path
import pandas as pd,numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quant_exit as q
# Load the previous core without executing Streamlit.
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/ "app.py"
tree=ast.parse(p.read_text())
f=next((x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="_jq_simulate"),None)
# _jq_simulate 已從 app.py 移除；要做新舊對照請把舊版 app.py 路徑當參數傳入，
# 沒傳就跳過對照段，其餘 quant_exit 行為測試照跑。
g={"pd":pd}
if f is not None:
 exec(compile(ast.Module(body=[f],type_ignores=[]),"<baseline>","exec"),g)
rng=np.random.default_rng(7)
idx=pd.bdate_range("2020-01-01",periods=300)
cl=100*np.cumprod(1+rng.normal(.0002,.017,len(idx)))
op=cl*(1+rng.normal(0,.003,len(idx)))
d=pd.DataFrame({"Open":op,"High":np.maximum(op,cl)*1.01,"Low":np.minimum(op,cl)*.99,"Close":cl,"Volume":1000},index=idx)
sig=pd.Series(np.arange(len(d))%17==0,index=idx);ex=pd.Series(np.arange(len(d))%13==0,index=idx)
ready=pd.Series(True,index=idx);reg=pd.Series("多頭",index=idx)
if f is not None:
 old=g["_jq_simulate"](d,sig,ex,80,len(d),.002,.005)
 new=q.simulate(d,sig,ex,ready,reg,80,len(d),.002,.005)
 for key in ("return","benchmark","drawdown","win","expectancy"):
    assert math.isclose(old[key],new[key],abs_tol=1e-8),(key,old[key],new[key])
 assert old["count"]==new["count"] and old["open"]==new["open"]
 assert np.allclose(old["equity"]["策略"],new["equity"]["策略"])
 print("PASS V7 parity: return, trades, equity, drawdown, costs")
else:
 print("SKIP V7 parity: baseline _jq_simulate not in app.py (pass old app.py path to compare)")
# Close decision then next open, deliberately large gap.
idx=pd.bdate_range("2021-01-01",periods=35)
d=pd.DataFrame({"Open":100.,"High":102.,"Low":98.,"Close":100.,"Volume":1000},index=idx)
d.iloc[21,d.columns.get_loc("Close")]=94.
d.iloc[21,d.columns.get_loc("Low")]=93.
d.iloc[22,d.columns.get_loc("Open")]=75.
d.iloc[22,d.columns.get_loc("Low")]=74.
sig=pd.Series(False,index=idx);sig.iloc[19]=True
ex=pd.Series(False,index=idx);rd=pd.Series(True,index=idx);reg=pd.Series("多頭",index=idx)
r=q.simulate(d,sig,ex,rd,reg,16,30,0,0,"固定停損")
t=r["trades"].iloc[0]
assert t["進場日期"]==str(idx[20].date()) and t["出場訊號日"]==str(idx[21].date())
assert t["出場日期"]==str(idx[22].date()) and t["出場價"]==75 and math.isclose(t["淨報酬%"],-25.)
print("PASS gap: 5% close stop can experience 25% loss next open; no trigger-price fills")
# A no-volume bar rejects/defer orders.
d0=d.copy();d0.iloc[20,d0.columns.get_loc("Volume")]=0
r0=q.simulate(d0,sig,ex,rd,reg,16,30,0,0,"固定停損")
assert r0["count"]==0 and r0["zero_volume_entry_canceled"]==1
d1=d.copy();d1.iloc[22,d1.columns.get_loc("Volume")]=0
r1=q.simulate(d1,sig,ex,rd,reg,16,30,0,0,"固定停損")
assert r1["zero_volume_exit_delay_days"]==1 and r1["trades"].iloc[0]["出場日期"]==str(idx[23].date())
print("PASS zero volume")
# Market benchmark unavailable must not produce pretend return.
missing=pd.Series("資料不足",index=idx)
assert not q.simulate(d,sig,ex,rd,missing,16,30,0,0,"市場轉弱")["available"]
# Buy-limit guard cancels open above 3% threshold; no look into intraday low.
d2=d.copy();d2.iloc[20,d2.columns.get_loc("Open")]=105;d2.iloc[20,d2.columns.get_loc("High")]=106
r2=q.simulate(d2,sig,ex,rd,reg,16,30,0,0,"進場限價")
assert r2["gap_canceled"]==1 and r2["count"]==0
# Changing future data never changes earlier equity/trades.
changed=d.copy();changed.loc[idx[27]:,["Open","High","Low","Close"]]*=1.4
for policy in q.SPECS:
 a=q.simulate(d,sig,ex,rd,reg,16,27,0,0,policy)
 b=q.simulate(changed,sig,ex,rd,reg,16,27,0,0,policy)
 assert a["available"]==b["available"]
 assert np.array_equal(a["equity"]["策略"].to_numpy(),b["equity"]["策略"].to_numpy()),policy
print("PASS frozen policies, no future-bar influence, missing benchmark and cap guard")
