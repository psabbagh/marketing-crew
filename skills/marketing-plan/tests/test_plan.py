"""marketing-plan: today's numbers, and the plan check against budget, hours and today's rates.
Offline, invented numbers. Run: python3 -m unittest discover marketing-plan/tests"""
import copy
import math
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import plan as P  # noqa: E402


class Now(unittest.TestCase):
    def setUp(self):
        self.a = P.analyse_now(copy.deepcopy(P.EXAMPLE_NOW))

    def test_rates_customers_and_costs(self):
        ig = self.a["channels"][0]
        self.assertAlmostEqual(ig["rates"][0]["rate"], 0.15)
        self.assertEqual(ig["customers"], 6)
        self.assertAlmostEqual(ig["hours_per_customer"], 20 / 6)
        self.assertEqual(ig["weakest"]["to"], "trials")
        self.assertEqual(self.a["customers"], 8)
        self.assertAlmostEqual(self.a["channels"][0]["share"], 0.75)

    def test_gap_and_what_closing_it_takes(self):
        self.assertEqual(self.a["gap"], 12)
        ig = self.a["closing"][0]
        self.assertAlmostEqual(ig["factor"], 3.0)
        self.assertFalse(ig["fits_hours"])  # 40 more hours on top of 22 used, over the 40 available
        self.assertTrue(self.a["closing"][1]["fits_hours"])

    def test_counts_that_grow_are_refused(self):
        spec = copy.deepcopy(P.EXAMPLE_NOW)
        spec["channels"][0]["steps"][2]["count"] = 900
        with self.assertRaises(P.PlanError):
            P.analyse_now(spec)

    def test_an_unknown_count_says_what_to_do(self):
        spec = copy.deepcopy(P.EXAMPLE_NOW)
        spec["channels"][0]["steps"][-1]["count"] = None
        with self.assertRaises(P.PlanError) as e:
            P.analyse_now(spec)
        self.assertIn("result", str(e.exception))

    def test_the_last_step_can_be_named(self):
        spec = copy.deepcopy(P.EXAMPLE_NOW)
        spec["result"] = "email signups"
        self.assertIn("Email signups", P.render_now(P.analyse_now(spec)))

    def test_a_channel_with_no_customers(self):
        spec = copy.deepcopy(P.EXAMPLE_NOW)
        spec["channels"][1]["steps"][-1]["count"] = 0
        a = P.analyse_now(spec)
        self.assertTrue(math.isinf(a["channels"][1]["cost_per_customer"]))
        self.assertFalse(a["closing"][1]["possible"])


class Plan(unittest.TestCase):
    def check(self, plan):
        return P.check_plan(plan, copy.deepcopy(P.EXAMPLE_NOW))

    def test_the_example_passes_and_says_it_falls_short(self):
        probs, res = self.check(copy.deepcopy(P.EXAMPLE_PLAN))
        self.assertEqual(probs, [])
        text = P.render_plan(P.EXAMPLE_PLAN, res)
        self.assertIn("does not get there", text)

    def test_over_the_hours_fails(self):
        plan = copy.deepcopy(P.EXAMPLE_PLAN)
        plan["channels"][0]["founder_hours_per_month"] = 60
        probs, _ = self.check(plan)
        self.assertTrue(any("over the 40 available" in p for p in probs), probs)

    def test_over_the_budget_fails(self):
        plan = copy.deepcopy(P.EXAMPLE_PLAN)
        plan["channels"][1]["cost_per_month"] = 900
        probs, _ = self.check(plan)
        self.assertTrue(any("over the budget" in p for p in probs), probs)

    def test_a_rate_said_to_be_today_must_be_today(self):
        plan = copy.deepcopy(P.EXAMPLE_PLAN)
        plan["channels"][0]["steps"][1]["rate"] = 0.2
        probs, _ = self.check(plan)
        self.assertTrue(any("not today's" in p for p in probs), probs)
        plan["channels"][0]["steps"][1]["source"] = "estimate: after the page fix"
        self.assertEqual(self.check(plan)[0], [])

    def test_a_channel_needs_actions_a_metric_and_a_reason(self):
        plan = copy.deepcopy(P.EXAMPLE_PLAN)
        del plan["channels"][0]["actions"]
        del plan["channels"][0]["metric"]
        probs, _ = self.check(plan)
        self.assertEqual(len([p for p in probs if "Instagram" in p]), 2)

    def test_reaching_the_goal_is_said(self):
        plan = copy.deepcopy(P.EXAMPLE_PLAN)
        plan["channels"][0]["reach"] = [2000, 4000, 6000]
        plan["channels"][0]["founder_hours_per_month"] = 30
        probs, res = self.check(plan)
        self.assertEqual(probs, [])
        self.assertIn("reaches the goal", P.render_plan(plan, res))


if __name__ == "__main__":
    unittest.main()
