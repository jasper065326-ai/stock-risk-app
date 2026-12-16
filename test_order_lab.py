import unittest
from order_lab import Lab, fee, tax

class Orders(unittest.TestCase):
    def test_odd(self):
        a=Lab()
        a.submit(1,10,True,2708)
        with self.assertRaises(ValueError): a.close()
        a.advance(True,10)
        a.close()
        self.assertEqual(a.cash-10000000,90-fee(27080)-fee(27170)-tax(27170))
        self.assertEqual(a.results[0]['day'],2)
    def test_validity(self):
        for tif,qty in [('ROD',1000),('IOC',1000),('FOK',0)]:
            a=Lab()
            a.submit(1,2000,False,2708,tif)
            self.assertEqual(a.qty,qty)
            self.assertEqual(bool(a.pending),tif=='ROD')
            if a.pending:
                a.advance(delta=0)
                self.assertEqual(a.qty,2000)
    def test_short(self):
        a=Lab()
        a.submit(-1,1000,stop=2717,goal=2677)
        with self.assertRaises(ValueError):a.advance(True)
        a.advance(delta=12)
        self.assertEqual(a.qty,0)
        self.assertLess(a.results[0]['cents'],0)
    def test_profit(self):
        a=Lab()
        a.submit(1,1000,goal=2738)
        a.advance(delta=31)
        self.assertEqual(a.results[0]['cents'],30000-fee(2708000)-fee(2738000)-tax(2738000))
    def test_expire(self):
        a=Lab()
        a.submit(1,1000,limit=2600)
        a.advance(True,-111)
        self.assertFalse(a.pending)
        self.assertEqual(a.qty,0)
    def test_guard(self):
        a=Lab()
        with self.assertRaises(ValueError):a.submit(-1,10,True,2707)
        with self.assertRaises(ValueError):a.submit(1,4000)
        with self.assertRaises(ValueError):a.submit(1,1000,stop=2750)
    def test_cancel(self):
        a=Lab()
        a.submit(1,2000,limit=2708)
        a.cancel()
        self.assertEqual(a.qty,1000)
        self.assertFalse(a.pending)
