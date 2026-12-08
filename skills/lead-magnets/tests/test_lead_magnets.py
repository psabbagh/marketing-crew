"""lead-magnets: scoring, the numbers, and the plan check. Offline, invented content.
Run: python3 -m unittest discover lead-magnets/tests"""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import business as B  # noqa: E402
import lm  # noqa: E402

PLAN = {"magnet": {"title": "The inbox setup checklist", "problem": "leads wait hours for a reply",
                   "format": "checklist", "minutes": 10,
                   "outline": [{"part": "Inbox rules", "gives": "a setup that sorts leads"},
                               {"part": "Reply templates", "gives": "three replies ready to send"},
                               {"part": "The checklist itself", "gives": "every step to tick"}]},
        "opt_in": {"headline": "Set up your inbox in 10 minutes", "fields": ["email"],
                   "button": "Send me the checklist", "reassurance": "One email a week. Leave any time."},
        "delivery": "By email at once.", "bridge": {"next_step": "The last item links to the trial."},
        "follow_up": "Welcome, quick win, offer.",
        "measure": [{"metric": "opt-in rate", "now": "unknown", "target": "<<NEED: a target>>"}]}


def ideas(score2_evidence=True):
    s = {c["id"]: {"score": 1} for c in lm.rubric()["criteria"]}
    s["one-problem"] = {"score": 2, "evidence": "business file" if score2_evidence else ""}
    return {"ideas": [{"title": "Checklist", "format": "checklist", "scores": s},
                      {"title": "Ebook", "format": "short guide", "scores": {k: {"score": 0} for k in s}}]}


class LeadMagnets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ[B.HOME_ENV] = self.tmp.name

    def tearDown(self):
        os.environ.pop(B.HOME_ENV, None)
        self.tmp.cleanup()

    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = lm.main(argv)
        return rc, buf.getvalue()

    def dump(self, obj, name):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as f:
            json.dump(obj, f)
        return p

    def test_seven_criteria(self):
        self.assertEqual(len(lm.rubric()["criteria"]), 7)

    def test_score_ranks_and_needs_evidence(self):
        rc, out = self.run_cli(["score", self.dump(ideas(), "i.json")])
        self.assertEqual(rc, 0)
        self.assertLess(out.index("Checklist"), out.index("Ebook"))
        rc, out = self.run_cli(["score", self.dump(ideas(False), "i2.json")])
        self.assertEqual(rc, 1)
        self.assertIn("needs evidence", out)

    def test_numbers(self):
        rc, out = self.run_cli(["numbers", "--visitors", "1000", "--signups", "50", "--target", "100"])
        self.assertIn("5.0%", out)
        self.assertIn("2,000 visitors", out)

    def test_a_good_plan_passes(self):
        self.assertEqual(lm.check_plan(copy.deepcopy(PLAN), None), [])

    def test_too_many_fields_and_a_generic_button(self):
        p = copy.deepcopy(PLAN)
        p["opt_in"]["fields"] = ["email", "name", "phone"]
        p["opt_in"]["button"] = "Submit"
        probs = lm.check_plan(p, None)
        self.assertTrue(any("3 fields" in x for x in probs))
        self.assertTrue(any("generic" in x for x in probs))

    def test_a_promise_the_outline_does_not_keep(self):
        p = copy.deepcopy(PLAN)
        p["magnet"]["title"] = "Pricing, hiring, taxes and payroll for agencies"
        self.assertTrue(any("does not cover" in x for x in lm.check_plan(p, None)))

    def test_an_invented_number(self):
        p = copy.deepcopy(PLAN)
        p["opt_in"]["headline"] = "Join 4,000 coaches"
        self.assertTrue(any("4000" in x for x in lm.check_plan(p, None)))
        p["owner_numbers"] = {"subscribers": 4000}
        self.assertEqual([x for x in lm.check_plan(p, None) if "numbers" in x], [])

    def test_check_writes_the_plan(self):
        rc, out = self.run_cli(["check", self.dump(PLAN, "plan.json")])
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.tmp.name, "lead-magnet.md")) as f:
            self.assertIn("Send me the checklist", f.read())


if __name__ == "__main__":
    unittest.main()
