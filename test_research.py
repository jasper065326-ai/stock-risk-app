import unittest
from unittest.mock import patch
import pandas as pd
import numpy as np
import research as r
import j10_watch as j


def sample(n=300):
    x=np.arange(n)
    c=100+np.sin(x/5)*4+x*.04
    return pd.DataFrame(dict(Open=c-.2,High=c+1,Low=c-1,Close=c,Volume=1000.),index=pd.bdate_range(end='2026-12-15',periods=n))


class ResearchTests(unittest.TestCase):
    def test_walk_forward(self):
        d=sample()
        first=r.replay(d,limit=6)
        d.loc[d.index[-1],'Close']=999
        other=r.replay(d,limit=6)
        pd.testing.assert_frame_equal(first.iloc[:-1],other.iloc[:-1])
        self.assertEqual(len(first.columns),16)

    def test_costs_overlap_dates(self):
        d=sample(20)
        t=r.trials(d,pd.Series(True,index=d.index),5,.6,{'0050%':d,'大盤%':d.iloc[:0]})
        self.assertEqual(len(t),3)
        self.assertAlmostEqual(t['淨報酬%'].iloc[0],100*(d.Close.iloc[5]/d.Open.iloc[1]-1)-.6)
        self.assertTrue(t['大盤%'].isna().all())
        self.assertLessEqual(r.stats(t)['結算最大回撤%'],0)

    def test_flows(self):
        d=sample()
        x=pd.DataFrame({'日期':d.index[-3:],'合計買賣超':[-50,-1,-2]})
        self.assertTrue(r.market_flows(d,x)[1])
        self.assertIsNone(r.market_flows(d,x.iloc[:2]))
        x.loc[0,'合計買賣超']=0
        self.assertFalse(r.market_flows(d,x)[1])

    def test_exit(self):
        d=sample()
        d.iloc[-1]=[110,112,68,70,2200]
        inc=pd.DataFrame([[50,40],[20,15]],index=['Total Revenue','Operating Income'],columns=pd.to_datetime(['2026-06-30','2026-09-30']))
        exits=r.exit_rows(d,inc=inc)
        self.assertEqual([bool(row[1]) for row in exits[3:]],[True,True,True])
        self.assertIsNone(exits[2][1])

    def test_market(self):
        days=sample(22).index
        f=pd.concat([r.clean_rows([['2330','測試',100,101,98,100,1000],['0050','ETF',100,101,98,100,1000]],'上市',day) for day in days])
        f.loc[f.日期==days[-1],['高','收','量']]=[107,106,2000]
        record=r.screen(f).iloc[0]
        self.assertIn('J02',record['新出現'])
        self.assertIn('J05',record['新出現'])
        self.assertTrue(r.screen(f.iloc[1:]).empty)
        self.assertEqual(r.day_parse('1151215'),days[-1])

    def test_no_unfinished_month(self):
        d=sample()
        a=r.trend(d)
        d.iloc[-1,3]=10
        self.assertEqual(a['月K'],r.trend(d)['月K'])
        self.assertEqual(a['週K'],r.trend(d)['週K'])

    def test_zero_missing(self):
        self.assertTrue(r.clean_rows([['1234','X',5,5,5,5,None]],'上市',r.now()).empty)
        self.assertTrue(r.clean_rows([['1234','X',5,5,5,5,0]],'上市',r.now()).empty)

    def test_market_signals_follow_symbol(self):
        days=sample(22).index
        f=pd.concat([r.clean_rows([['3008','A',100,101,98,100,1000],['2330','B',100,101,98,100,1000]],'上市',day) for day in days])
        f.loc[(f.日期==days[-1])&(f.代號=='3008'),['高','收','量']]=[107,106,2000]
        records=r.screen(f).set_index('代號')
        self.assertIn('J02',records.at['3008','新出現'])
        self.assertNotIn('J02',records.at['2330','新出現'])

    def test_missing_reference(self):
        d=sample(20)
        ref=d.copy()
        ref.iloc[5,3]=np.nan
        t=r.trials(d,pd.Series(True,index=d.index),5,.6,{'0050%':ref,'大盤%':ref})
        self.assertTrue(pd.isna(t['0050%'].iloc[0]))
        self.assertEqual(t['0050%'].count(),2)
