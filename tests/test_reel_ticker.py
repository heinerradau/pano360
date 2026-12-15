import unittest
from reel_ticker import metrics


class TestMetrics(unittest.TestCase):
    def setUp(self):
        self.data = dict(fixed=30, fixed_days=30, travel_food=20, travel_days=5,
                         income=60, income_days=30, spent=100, earned=70,
                         base=200, pot=103)

    def test_income_does_not_extend_runway(self):
        m = metrics(self.data)
        self.assertEqual((m['burn'], m['income'], m['days'], m['index']), (5, 2, 20, 51.5))
        self.assertEqual(metrics(dict(self.data, income=0))['days'], 20)

    def test_no_spend_or_no_income_data(self):
        m = metrics(dict(self.data, fixed=0, travel_food=0, income_days=0))
        self.assertIsNone(m['days'])
        self.assertIsNone(m['income'])

    def test_invalid_inputs(self):
        for key in ('fixed_days', 'base', 'travel_days'):
            with self.assertRaises(ValueError):
                metrics(dict(self.data, **{key: 0}))

    def test_negative_pot(self):
        self.assertEqual(metrics(dict(self.data, pot=-50))['days'], 0)
