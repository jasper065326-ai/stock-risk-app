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
        st.text_input.return_value='6829, 6829 2330'
        render_watch(st, lambda code:(code, self.d if code=='6829' else None))
        rows=st.session_state['j_all_report_v1'][1]
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0][1],'列入觀察')
        st.warning.assert_called_once()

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
