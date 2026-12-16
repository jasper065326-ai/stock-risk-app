import unittest
import pandas as pd
import numpy as np
from j10_watch import signals, closed_bars, features, outcomes, render_watch


class WatchTest(unittest.TestCase):
    def setUp(self):
        c = np.r_[100+np.sin(np.arange(80))*4, np.linspace(99,100,20)]
        self.d = pd.DataFrame(dict(Open=c, High=c+1, Low=c-1, Close=c, Volume=1000),
                              index=pd.bdate_range('2025-01-01', periods=100))
        self.d.iloc[-1,4]=1500

    def test_later_data(self):
        before = features(self.d)[2]
        self.assertTrue(before.iloc[-1])
        self.d.loc[self.d.index[-1]+pd.Timedelta(days=1)] = [100,104,99,103,2500]
        _, _, watch, event, *_ = features(self.d)
        self.assertTrue(event.iloc[-1])
        self.assertFalse(watch.iloc[-1])
        self.assertListEqual(before.tolist(), watch.iloc[:-1].tolist())

    def test_windows(self):
        flags = pd.Series([True]*8)
        watch = pd.Series([True, False, False, True, True, True, True, True])
        event = pd.Series([True, False, False, False, False, False, True, False])
        self.assertEqual(outcomes(flags,watch,event), ('0/1（0.0%）','2/2（100.0%）'))
        event[5]=True
        self.assertEqual(outcomes(flags,watch,event)[0],'1/1（100.0%）')

    def test_cutoff(self):
        now = self.d.index[-1].tz_localize('Asia/Taipei')
        self.assertEqual(len(closed_bars(self.d, now)),99)
        self.assertEqual(len(closed_bars(self.d, now+pd.Timedelta(hours=15))),100)
        with self.assertRaises(ValueError):
            closed_bars(self.d.head(60), now)

    def test_render(self):
        from unittest.mock import MagicMock
        st = MagicMock()
        st.session_state = {}
        st.slider.return_value=8
        st.text_input.return_value='6829, 6829 2330'
        render_watch(st, lambda code:(code, self.d if code=='6829' else None))
        rows=st.session_state['j_all_report_v3'][1]
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0][1],'列入觀察')
        st.warning.assert_any_call('2330 · 未取得日K，請確認代號或稍後再試')

    def test_history(self):
        from j10_watch import latest_event
        event = pd.Series(False, index=self.d.index)
        watch = event.copy()
        event.iloc[-1] = watch.iloc[-1] = True
        self.assertIn('未入選', latest_event(watch, event))
        watch.iloc[[-6,-3]] = True
        self.assertIn('提前 5、2', latest_event(watch, event))

    def test_data_quality(self):
        now = self.d.index[-1].tz_localize('Asia/Taipei')+pd.Timedelta(hours=16)
        self.d.iloc[4,4]=0
        self.assertEqual(len(closed_bars(self.d, now)),95)
        self.d.iloc[-1,4]=0
        with self.assertRaises(ValueError):
            closed_bars(self.d, now)

    def scan(self):
        a, _, w, e, r, _ = features(self.d)
        result = signals(self.d,a,e,r,w)
        self.assertEqual(len(result),10)
        return [x[1] for x in result]

    def test_break_and_retest(self):
        self.d.iloc[-23:] = [100,101,99,100,1000]
        self.d.iloc[-2] = [100,106,100,105,2000]
        self.d.iloc[-1] = [103,104,101,102,1000]
        self.assertTrue(self.scan()[5])
        self.d.iloc[-1] = [103,104,99,100,1000]
        self.assertTrue(self.scan()[7])
        self.d=self.d.iloc[:-1]
        self.assertTrue(self.scan()[4])
        self.assertTrue(self.scan()[1])

    def test_n(self):
        self.d.iloc[-31:-21]=[95,96,90,95,1000]
        self.d.iloc[-21:-11]=[99,100,98,99,1000]
        self.d.iloc[-11:-1]=[97,98,95,97,1000]
        self.d.iloc[-1]=[100,106,99,105,2000]
        result=self.scan()
        self.assertTrue(result[2] and result[8])
        self.assertIsNone(result[6])

    def test_zero_placeholder(self):
        self.d.iloc[-20]=[100,100,100,100,0]
        d=closed_bars(self.d,self.d.index[-1].tz_localize('Asia/Taipei')+pd.Timedelta(hours=16))
        self.assertEqual(len(d),99)
        self.assertEqual(d.attrs['skipped'],1)

    def test_alerts(self):
        from j10_watch import risks
        self.d.iloc[-21:-1] = [104,112,100,104,1000]
        self.d.iloc[-1] = [114,115,102,103,2500]
        alerts = risks(self.d, 2.5, None)
        self.assertEqual([bool(a[1]) for a in alerts], [True,False,False])
        self.assertIsNone(alerts[2][1])
        self.d.iloc[-1,3] = 104
        self.assertTrue(risks(self.d, 1, None)[1][1])
        self.d.iloc[-1,3] = 113
        self.assertIsNone(risks(self.d, 1, None)[1][1])

    def test_revenue(self):
        from j10_watch import revenue_gap
        self.d.iloc[-1,3] = 150
        prev = self.d.index[-1] - pd.DateOffset(months=1)
        row = {'資料年月':f'{prev.year-1911}/{prev.month:02}',
               '營業收入-當月營收':'1,000','營業收入-去年當月營收':'1,100'}
        self.assertTrue(revenue_gap(self.d,row)[1])
        row['營業收入-去年當月營收']='0'
        self.assertIsNone(revenue_gap(self.d,row)[1])

    def test_link(self):
        from j10_watch import linkage
        peer = self.d.copy()
        peer.iloc[-1]=[100,110,99,109,3000]
        data={'8272':self.d,'6829':peer}
        self.assertTrue(linkage('8272',data)[1])
        self.assertFalse(linkage('6829',data)[1])
        self.d.iloc[-1]=[100,100,88,89,3000]
        self.assertFalse(linkage('8272',data)[1])
        data['6829']=peer.iloc[:-1]
        self.assertIsNone(linkage('8272',data)[1])
        self.assertIsNone(linkage('8272',{'8272':self.d})[1])

    def test_different_history_lengths(self):
        from j10_watch import linkage
        peer = self.d.copy()
        peer.iloc[-1]=[100,110,99,109,3000]
        data={'8272':self.d.iloc[-80:],'6829':peer}
        self.assertTrue(linkage('8272',data)[1])
        self.assertFalse(linkage('6829',data)[1])
