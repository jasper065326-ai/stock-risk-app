import unittest
import numpy as np
import pandas as pd
from j06 import *

def synthetic(n=360):
    rng=np.random.default_rng(21)
    drifts=np.resize(np.repeat([-.009,.0001,.01],40),n)
    close=100*np.exp(np.cumsum(drifts+rng.normal(0,.012,n)))
    op=close*np.exp(rng.normal(0,.006,n))
    return pd.DataFrame(dict(Open=op,High=np.maximum(op,close)*1.01,Low=np.minimum(op,close)*.99,Close=close,Volume=rng.integers(100000,500000,n)),index=pd.bdate_range("2020-01-01",periods=n))

class TestJ06(unittest.TestCase):
    def test_quality(self):
        d=synthetic()
        self.assertEqual(len(clean_history(d)),360)
        damaged=d.copy(); damaged.iloc[10,4]=-1
        with self.assertRaises(ValueError): clean_history(damaged)
        with self.assertRaises(ValueError): clean_history(pd.concat([d,d.iloc[:1]]))
        self.assertEqual(len(clean_history(d, d.index[-2])),359)
    def test_walkforward(self):
        x=contiguous_latest(features(synthetic()))
        p,b=walk_forward(x)
        self.assertTrue((b["訓練迄"]<b["驗證起"]).all())
        self.assertEqual(len(p),len(x)-120)
        self.assertTrue(np.isfinite(p).all().all())
        np.testing.assert_allclose(p.sum(axis=1),1,atol=1e-9)
        # Changing subsequent observations cannot change past predictions.
        altered=x.copy(); altered.iloc[-10:]*=99
        p2,_=walk_forward(altered)
        np.testing.assert_allclose(p.iloc[:-10],p2.iloc[:-10],atol=1e-10)
    def test_chip_missing(self):
        raw=pd.DataFrame({"date":["2020-01-01"]*3,"branch":["A","B","C"],"buy_shares":[100,20,30],"sell_shares":[20,100,30]})
        c=branch_features(raw)
        self.assertAlmostEqual(c.iloc[0]["分點淨買集中"],80/300)
        with self.assertRaises(ValueError): branch_features(pd.concat([raw,raw.iloc[:1]]))
        with self.assertRaises(ValueError): contiguous_latest(features(synthetic(),c))
    def test_oos_trade(self):
        d=synthetic()
        p=pd.DataFrame({"強勢型":1.},index=d.index[120:])
        t=backtest(d,p,hold=5)
        self.assertTrue((t["訊號日"]<t["進場日"]).all())
        self.assertTrue((t["進場日"].iloc[1:].to_numpy()>t["出場日"].iloc[:-1].to_numpy()).all())
        expected=d.Close.iloc[125]*(1-.0005)*(1-.001425-.003)/(d.Open.iloc[121]*(1+.0005)*(1+.001425))-1
        self.assertAlmostEqual(t.iloc[0]["淨報酬"],expected)
        self.assertTrue(backtest(d,p.assign(強勢型=0)).empty)
    def test_model(self):
        x=contiguous_latest(features(synthetic()))
        m=train_model(x.iloc[:120])
        self.assertTrue(np.isfinite(m["trans"]).all())
        np.testing.assert_allclose(m["trans"].sum(axis=1),1)
        self.assertAlmostEqual(m["pca_ratio"].sum(),1)
        self.assertTrue((np.diff(m["state_return"])>=0).all())
        np.testing.assert_allclose((m["last"]@np.linalg.matrix_power(m["trans"],5)).sum(),1)
    def test_missing_history(self):
        with self.assertRaises(ValueError): walk_forward(contiguous_latest(features(synthetic(100))))

if __name__=="__main__": unittest.main()
