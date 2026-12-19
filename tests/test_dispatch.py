import unittest
from projects.dispatch import EXAMPLE as R, Limits, schedule, options


class DispatchTests(unittest.TestCase):
    def test_enumeration(self):
        for p in [Limits(),Limits(drone_kmh=20),Limits(range_km=2),Limits(recover=20),Limits(capacity=.3)]:
            def visit(i):
                if i==len(R)-1:
                    return 0
                return min(leg.minutes+visit(leg.end) for leg in options(R,i,p))
            self.assertAlmostEqual(schedule(R,p)[0],visit(0))

    def test_locked_out(self):
        for p in [Limits(capacity=0),Limits(range_km=0)]:
            self.assertTrue(all(x.delivery is None for x in schedule(R,p)[1]))

    def test_exclusive_use(self):
        total,legs=schedule(R)
        self.assertAlmostEqual(sum(x.minutes for x in legs),total)
        self.assertTrue(all(a.end==b.start for a,b in zip(legs,legs[1:])))
        self.assertTrue(any(x.delivery is not None for x in legs))
        for l in legs:
            if l.delivery is not None:
                self.assertLess(l.start,l.delivery)
                self.assertGreater(l.end,l.delivery)
                self.assertLessEqual(R[l.delivery].kg,2)
                self.assertGreaterEqual(l.minutes,1.5+max(l.truck,l.air))
