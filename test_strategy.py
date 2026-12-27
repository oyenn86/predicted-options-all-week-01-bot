import unittest

from strategy import (contracts_for_budget, exit_action, parse_occ,
                      pick_straddle, usable)


def contract(symbol, bid, ask):
    return {"symbol": symbol, "bid": bid, "ask": ask}


class TestOptions(unittest.TestCase):
    def test_parse_occ(self):
        info = parse_occ("SPY270115C00600000")
        self.assertEqual(info["strike"], 600.0)
        self.assertEqual(info["kind"], "C")
        self.assertIsNone(parse_occ("BTC_USDC-29JAN27-50000-C"))

    def test_spread_filter(self):
        wide = contract("SPY270115C00600000", 1.0, 1.5)
        self.assertIsNone(usable(wide, 600.0))
        tight = contract("SPY270115C00600000", 2.45, 2.55)
        self.assertAlmostEqual(usable(tight, 600.0), 2.5)

    def test_pick_straddle(self):
        chain = [contract("SPY270115C00600000", 2.45, 2.55),
                 contract("SPY270115P00600000", 2.35, 2.45),
                 contract("SPY270115C00700000", 0.45, 0.55)]
        picked = pick_straddle(chain, 600.0)
        self.assertEqual(picked[0]["symbol"], "SPY270115C00600000")
        self.assertEqual(picked[1]["symbol"], "SPY270115P00600000")

    def test_budget_whole_contracts(self):
        self.assertEqual(contracts_for_budget(100000, 2.5), 6)
        self.assertEqual(contracts_for_budget(100000, 20.0), 0)

    def test_exit_rules(self):
        self.assertEqual(exit_action(2.5, 4.1), "take_profit")
        self.assertEqual(exit_action(2.5, 1.4), "stop_loss")
        self.assertIsNone(exit_action(2.5, 2.6))


if __name__ == "__main__":
    unittest.main()
