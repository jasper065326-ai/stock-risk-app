import unittest

import numpy as np
import pandas as pd

from technical_signals import BREAKOUT, EARLY, completed_bars, evaluate, parse_codes, run_scan


def sample():
    return pd.DataFrame({"Open": [100.0]*65, "High": [101.0]*65, "Low": [99.0]*65,
                         "Close": [100.0]*65, "Volume": [100]*65},
                        index=pd.bdate_range(end="2026-12-16", periods=65))


class SignalTests(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(parse_codes("2330，6829 2330"), ["2330", "6829"])
        for text in ("", "0050", "2330,-", "1001,1002,1003,1004,1005,1006,1007,1008,1009"):
            with self.assertRaises(ValueError):
                parse_codes(text)

    def test_same_day_cutoff(self):
        bars = sample()
        self.assertEqual(len(completed_bars(bars, "2026-12-16T14:29:00+08:00")), 64)
        self.assertEqual(len(completed_bars(bars, "2026-12-16T06:30:00Z")), 65)

    def test_no_lookahead_in_breakout_benchmarks(self):
        bars = sample()
        bars.iloc[-1] = [100, 105, 99, 103, 150]
        row = evaluate(bars)
        self.assertIn(BREAKOUT, row["reasons"])
        self.assertEqual(row["ratio"], 1.5)
        self.assertNotIn(EARLY, row["reasons"])
        bars.iloc[-2, bars.columns.get_loc("High")] = 103
        self.assertNotIn(BREAKOUT, evaluate(bars)["reasons"])

    def test_early_turn_below_zero_does_not_imply_breakout(self):
        bars = sample()
        rng = np.random.default_rng(91)
        close = 120 - np.arange(len(bars)) * .3 + rng.normal(0, 1, len(bars)).cumsum() * .4
        close[-19:] = close[-21] - np.linspace(0, 3, 19) + rng.normal(0, .25, 19)
        close[-1] += 3
        for col, values in (("Open", close), ("High", close + 1), ("Low", close - 1), ("Close", close)):
            bars[col] = values
        self.assertEqual(list(evaluate(bars)["reasons"]), [EARLY])

    def test_weak_volume_and_bad_data(self):
        bars = sample()
        bars.iloc[-1] = [100, 105, 99, 103, 149]
        self.assertEqual(evaluate(bars)["reasons"], {})
        self.assertIsNone(evaluate(bars.iloc[:59]))
        bars.iloc[-1, bars.columns.get_loc("Volume")] = 0
        self.assertIsNone(evaluate(bars))

    def test_stale_is_not_a_miss(self):
        bars = sample()
        base, current, stale, missing = run_scan(
            ["2330", "2317", "6829"], lambda c: {
                "2330": bars, "2317": bars.iloc[:-1], "6829": pd.DataFrame()
            }[c], "2026-12-16T15:00:00+08:00")
        self.assertEqual(str(base), "2026-12-16")
        self.assertEqual(list(current), ["2330"])
        self.assertEqual(list(stale), ["2317"])
        self.assertEqual(missing, ["6829"])


if __name__ == "__main__":
    unittest.main()
