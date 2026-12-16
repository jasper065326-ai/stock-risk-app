"""Isolated synthetic ETF exercise. Prices and cash in integer cents."""
from dataclasses import dataclass, field
from random import choice
import streamlit as st

def money(x):
    return f'{x/100:,.2f}'

def fee(value):
    return (value*1425+500000)//1000000

def tax(value):
    return (value+500)//1000

@dataclass
class Lab:
    cash:int=10000000
    mid:int=2707
    day:int=1
    step:int=0
    qty:int=0
    odd:bool=False
    pending:dict|None=None
    logs:list=field(default_factory=list)
    results:list=field(default_factory=list)
    cost:int=0
    opened:int=0
    stop:int=0
    goal:int=0
    paid:int=0
    levy:int=0
    used:dict=field(default_factory=dict)
    notice:str='先看五檔，再試填一筆委託。'
    last_exit:str=''

    def book(self, buy, odd):
        return [(self.mid+(i+1 if buy else -i),
                 (n*100 if odd else n*1000)-self.used.get((buy,odd,i),0))
                for i,n in enumerate([1,2,1,3,2])]

    def log(self,action,q=0,price=None,fees=0,taxes=0):
        self.logs.append(dict(日=self.day,步=self.step,紀錄=action,股數=q,
                              成交均價=money(price) if price else '—',
                              手續費=money(fees),證交稅=money(taxes)))

    def cancel(self):
        if self.pending:
            self.log('撤銷未成交部分',self.pending['left'])
            self.pending=None
            self.notice='已取消剩餘委託，已成交部位仍保留。'

    def submit(self,side,q,odd=False,limit=None,tif='ROD',stop=0,goal=0):
        if self.pending or self.qty:
            raise ValueError('請先撤銷掛單並結束原部位。')
        if side not in (-1,1) or q<=0 or (odd and (q>999 or side<0 or limit is None or tif!='ROD')) or (not odd and q%1000):
            raise ValueError('零股限 1～999 股、限價 ROD 做多。整股以千股為單位。')
        ref=limit if limit is not None else self.mid+(side>0)
        if (stop and (ref-stop)*side<=0) or (goal and (goal-ref)*side<=0):
            raise ValueError('做多時停損要低於委託參考價，停利要高於它。做空則相反。')
        value=q*(max(self.mid,ref) if side<0 else ref if limit else self.mid+5)
        if value+fee(value)+tax(value)>self.cash:
            raise ValueError('超過虛擬資金。練習做空也須預留等值資金。')
        self.odd=odd
        self.stop,self.goal=stop,goal
        self.last_exit=''
        self.pending=dict(side=side,left=q,limit=limit,tif=tif,closing=False)
        self.match()

    def match(self):
        o=self.pending
        buy=o['side']==1
        left=o['left']
        fills=[]
        for i,(p,n) in enumerate(self.book(buy,self.odd)):
            if o['limit'] is not None and (p-o['limit'])*o['side']>0:
                break
            take=min(left,n)
            if take:
                fills.append((i,p,take))
                left-=take
            if not left:
                break
        if o['tif']=='FOK' and left:
            fills=[]
            left=o['left']
        q=o['left']-left
        value=sum(p*n for i,p,n in fills)
        for i,p,n in fills:
            self.used[buy,self.odd,i]=self.used.get((buy,self.odd,i),0)+n
        if q:
            f,t=fee(value),0 if buy else tax(value)
            self.paid+=f
            self.levy+=t
            self.cash-=o['side']*value+f+t
            if o["closing"]:
                self.cost=round(self.cost*(abs(self.qty)-q)/abs(self.qty))
            self.qty+=o['side']*q
            label=('買回' if buy else '賣出') if o['closing'] else ('買進' if buy else '當沖先賣')
            self.log(label+'成交',q,value/q,f,t)
            if not o['closing']:
                self.opened=self.day
                self.cost+=value
            if not self.qty:
                net=self.cash-10000000-sum(r['cents'] for r in self.results)
                self.logs[-1]["結算淨損益"]=money(net)
                self.results.append(dict(day=self.day,cents=net))
                self.cost=self.stop=self.goal=0
        o['left']=left
        self.notice=f'本次成交 {q:,} 股'
        if left and o['tif']=='ROD' and o['limit'] is not None:
            self.notice+=f'，尚有 {left:,} 股排隊。'
            self.log('排隊中',left)
        else:
            self.pending=None
            if left:
                self.log(o['tif']+' 取消剩餘',left)
                self.notice+=f'，取消 {left:,} 股。'

    def close(self,reason='手動平倉'):
        if not self.qty or (self.odd and self.opened==self.day):
            raise ValueError('零股當天不能沖銷，請先進入下一模擬日。')
        self.cancel()
        self.pending=dict(side=-1 if self.qty>0 else 1,left=abs(self.qty),
                          limit=self.mid if self.odd else None,tif='ROD' if self.odd else 'IOC',closing=True)
        self.match()
        self.last_exit=reason
        self.notice=reason+' ｜ '+self.notice

    def advance(self,new_day=False,delta=None):
        if new_day:
            if self.qty<0:
                raise ValueError('做空練習須先買回才能換日。真實未沖銷可能產生借券費用。')
            self.cancel()
            self.day+=1
            self.step=0
        self.step+=1
        self.mid=max(2400,min(3000,self.mid+(choice([-12,-4,-1,0,2,5,11]) if delta is None else delta)))
        self.used.clear()
        self.notice='模擬五檔已更新。'
        if self.pending:
            self.match()
        if self.qty and not (self.pending and self.pending["closing"]) and (not self.odd or self.opened<self.day):
            sign=1 if self.qty>0 else -1
            p=self.mid+(sign<0)
            if self.stop and (p-self.stop)*sign<=0:
                self.close('停損觸發')
            elif self.goal and (p-self.goal)*sign>=0:
                self.close('停利觸發')

def render():
    st.header('模擬下單練習室')
    st.caption('00878 教學情境  ·  虛擬本金 10 萬元  ·  無真實委託、無即時行情')
    if 'paper_lab' not in st.session_state:
        st.session_state.paper_lab=Lab()
    a=st.session_state.paper_lab
    if not a.qty and not a.pending:
        st.info('第一次練習？先選零股，填 10 股，對照右邊賣一價填限價。送出模擬單後，看下方成交紀錄。')
    st.write(f'**第 {a.day} 日 · 第 {a.step} 步**　帳面現金 {money(a.cash)} 元')
    st.caption('做空賣款包含在現金中，需買回才能結算。每次只練一個部位。')
    def act(fn,*args):
        try:
            fn(*args)
        except ValueError as e:
            st.error(str(e))
        else:
            st.rerun()
    l,r=st.columns(2)
    if l.button('下一筆行情',width='stretch'):
        act(a.advance)
    if r.button('下一模擬日',width='stretch'):
        act(a.advance,True)
    st.write('**'+a.notice+'**')
    busy=a.pending or a.qty
    if busy:
        odd=a.odd
        st.caption('目前市場 · '+('零股' if odd else '整股'))
    else:
        odd=st.radio('交易單位',['零股','整股'],index=0 if a.odd or not a.logs else 1,horizontal=True)=='零股'
    st.markdown('**模擬五檔**　左邊有人要買，右邊有人要賣')
    st.table([{'買量':n,'買價':money(p),'賣價':money(s),'賣量':v}
              for (p,n),(s,v) in zip(a.book(False,odd),a.book(True,odd))])
    st.caption('數量以股計。買進看賣價，賣出看買價。第一列是買一和賣一，數量為 0 時看下一檔。')
    if a.pending:
        o=a.pending
        st.warning(f'委託中 · {"買" if o["side"]>0 else "賣"} {o["left"]:,} 股 · 限價 {money(o["limit"])} 元')
        if st.button('撤銷未成交委託'):
            act(a.cancel)
    if a.qty:
        price=a.mid+(a.qty<0)
        pl=price*a.qty-(1 if a.qty>0 else -1)*a.cost
        st.subheader('持有多單' if a.qty>0 else '當沖空單')
        st.write(f'{abs(a.qty):,} 股 · 成交均價 {money(a.cost/abs(a.qty))} 元 · 未扣費價差 {money(pl)} 元')
        st.caption(f'停損 {money(a.stop) if a.stop else "未設"}　停利 {money(a.goal) if a.goal else "未設"}')
        if odd and a.opened==a.day:
            st.warning('當天買入的零股無法當沖。按「下一模擬日」後才能賣出，停損停利也從那時起檢查。')
        elif st.button('模擬賣出全部' if a.qty>0 else '模擬買回全部',type='primary'):
            act(a.close)
        st.caption('平倉會先撤單。整股按五檔市價撮合，零股按買一限價撮合。')
    if not busy:
        side=1
        if not odd:
            side=1 if st.radio('方向',['現股買進','當沖先賣（做空）'],horizontal=True)=='現股買進' else -1
        else:
            st.write('現股買進 · 零股不可當沖')
        mode='限價' if odd else st.radio('價格方式',['限價','市價'],horizontal=True)
        tif='ROD' if odd else st.radio('有效方式',['ROD','IOC','FOK'] if mode=='限價' else ['IOC','FOK'],horizontal=True)
        st.caption({'ROD':'當日有效，限價未成交部分會繼續排隊。','IOC':'立即成交可成交的數量，剩下取消。','FOK':'無法立即全部成交就整筆取消。'}[tif])
        if mode=='市價':
            st.caption('練習版市價只提供 IOC、FOK，以目前五檔估算，實際模擬成交價可能有差異。')
        q=st.number_input('股數' if odd else '張數（每張 1,000 股）',1,999 if odd else 3,1)*(1 if odd else 1000)
        limit=None
        if mode=='限價':
            limit=round(100*st.number_input('每股限價（元）',20.,35.,(a.mid+(side>0))/100,.01,key=f'limit_{side}_{odd}'))
        ref=limit or a.mid+(side>0)
        stop=goal=0
        if st.checkbox('設定模擬停損與停利'):
            stop=round(100*st.number_input('停損價',15.,40.,(ref-side*10)/100,.01,key=f'sl_{side}'))
            goal=round(100*st.number_input('停利價',15.,40.,(ref+side*30)/100,.01,key=f'tp_{side}'))
            st.caption('推進行情時才檢查，觸發後按五檔平倉，成交價可能不同。')
        v=q*ref
        st.subheader(f'{"買進" if side>0 else "先賣"} {q:,} 股 · 約 {money(v)} 元')
        st.caption(f'按參考價 {money(ref)} 元估算 · 手續費 {money(fee(v))} 元 · 賣出稅 {money(tax(v) if side<0 else 0)} 元')
        if st.button('送出模擬買單' if side>0 else '送出模擬先賣單',type='primary',width='stretch'):
            act(a.submit,side,q,odd,limit,tif,stop,goal)
    st.subheader('結算與紀錄')
    for d in sorted({a.day}|{r['day'] for r in a.results},reverse=True):
        nets=[r['cents'] for r in a.results if r['day']==d]
        rate=f'{sum(x>0 for x in nets)/len(nets):.0%}' if nets else '—'
        st.write(f'第 {d} 日　淨損益 {money(sum(nets))} 元　{len(nets)} 筆　勝率 {rate}')
    st.caption(f'完整平倉才計入當日勝率及淨損益。累計手續費 {money(a.paid)} 元，證交稅 {money(a.levy)} 元。')
    if a.logs:
        import pandas as pd
        frame=pd.DataFrame(a.logs[::-1])
        st.dataframe(frame,hide_index=True,width='stretch')
        st.download_button('下載練習紀錄 CSV',frame.to_csv(index=False).encode('utf-8-sig'),'practice.csv','text/csv')
    with st.expander('模擬規則與重設'):
        st.write('按按鈕才更新虛構行情。每步重建深度，簡化為按價格逐檔成交，省略排隊順位、集合競價、借券與交割。換日取消掛單，整股多單可留倉。每次撮合手續費假設 0.1425%，ETF 賣出稅 0.1%，四捨五入到分，忽略最低手續費。')
        st.write('限本次連線，重新整理可能清空。練習不計入券商成交筆數。')
        if st.checkbox('確認清空本次練習') and st.button('重新開始'):
            st.session_state.paper_lab=Lab()
            st.rerun()
