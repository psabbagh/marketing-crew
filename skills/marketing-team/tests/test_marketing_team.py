"""marketing-team: the business file, the router, and the shared copies across the bundle.
Offline. Run: python3 -m unittest discover marketing-team/tests"""
import filecmp
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ROOT = SKILL.parent
sys.path.insert(0, str(SKILL / "scripts"))
import business as B  # noqa: E402
import route as R  # noqa: E402

BUNDLE = ["marketing-psychology", "offer", "offer-price", "offer-build", "marketing-plan",
          "marketing-council", "ai-answer", "lead-magnets", "emails"]


def run(fn, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fn(argv)
    return rc, buf.getvalue()


class BusinessFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ[B.HOME_ENV] = self.tmp.name

    def tearDown(self):
        os.environ.pop(B.HOME_ENV, None)
        self.tmp.cleanup()

    def test_init_lists_everything_missing_except_the_website(self):
        rc, out = run(B.main, ["init", "Inbox Coach", "--website", "https://inboxcoach.example"])
        self.assertEqual(rc, 0)
        self.assertIn("CREATED", out)
        self.assertIn("MISSING: product, audience", out)
        self.assertNotIn("website:", out.split("MISSING:")[1].split("\n")[0])

    def test_set_then_missing_only_asks_for_the_rest(self):
        run(B.main, ["init", "Inbox Coach"])
        run(B.main, ["set", "product", "--text", "Drafts replies to leads"])
        run(B.main, ["set", "audience", "--text", "Solo coaches"])
        rc, out = run(B.main, ["missing", "--need", "product,audience,offer"])
        self.assertEqual(out.splitlines()[0], "MISSING: offer")
        rc, out = run(B.main, ["missing", "--need", "product", "audience", "offer"])
        self.assertEqual(out.splitlines()[0], "MISSING: offer")

    def test_round_trip_keeps_every_field_and_the_learned_lines(self):
        run(B.main, ["init", "Inbox Coach"])
        for k in B.KEYS:
            run(B.main, ["set", k, "--text", "value for %s\nsecond line" % k])
        run(B.main, ["learn", "page-check", "The button is below the fold.", "--date", "2026-12-07"])
        data = B.load("inbox-coach")
        for k in B.KEYS:
            self.assertEqual(data[k], "value for %s\nsecond line" % k)
        self.assertEqual(data["learned"], ["- 2026-12-07, page-check: The button is below the fold."])
        self.assertEqual(data["name"], "Inbox Coach")
        self.assertEqual(B.missing(data), [])

    def test_unknown_values_count_as_missing(self):
        run(B.main, ["init", "X Co"])
        run(B.main, ["set", "offer", "--text", "unknown"])
        self.assertIn("offer", B.missing(B.load("x-co"), ["offer"]))

    def test_several_businesses_need_a_name(self):
        run(B.main, ["init", "One"])
        run(B.main, ["init", "Two"])
        os.remove(os.path.join(self.tmp.name, "current"))
        with self.assertRaises(B.BusinessError):
            B.resolve(None)
        self.assertEqual(B.resolve("Two"), "two")

    def test_unknown_field_is_refused(self):
        run(B.main, ["init", "One"])
        with self.assertRaises(B.BusinessError):
            B.missing(B.load("one"), ["revenue"])


class Router(unittest.TestCase):
    def setUp(self):
        self.routes = R.load_routes()

    def test_every_example_routes_to_its_skill(self):
        for e in self.routes["skills"]:
            for ex in e["examples"]:
                r = R.pick(ex, self.routes)
                self.assertEqual(r.get("name"), e["name"], "%r went to %s" % (ex, r))

    def test_the_reel_request_picks_the_plan(self):
        r = R.pick("I need more traffic to my website", self.routes)
        self.assertEqual(r["action"], "PICK")
        self.assertEqual(r["name"], "marketing-plan")

    def test_instagram_points_to_the_separate_pack(self):
        r = R.pick("Write me a caption for my Instagram reel", self.routes)
        self.assertEqual(r["name"], "IG Skills")
        self.assertTrue(r["url"].startswith("https://github.com/"))

    def test_nothing_matched_asks(self):
        self.assertEqual(R.pick("hello there", self.routes)["action"], "ASK")

    def test_routes_cover_the_whole_bundle_and_only_it(self):
        self.assertEqual(sorted(e["name"] for e in self.routes["skills"]), sorted(BUNDLE))
        for e in self.routes["skills"]:
            self.assertTrue((ROOT / e["name"] / "SKILL.md").is_file(), e["name"])
            for k in e["needs"]:
                self.assertIn(k, B.KEYS, "%s needs unknown field %s" % (e["name"], k))


class SharedCopies(unittest.TestCase):
    def test_business_py_is_identical_in_every_skill(self):
        mine = SKILL / "scripts" / "business.py"
        for s in BUNDLE:
            other = ROOT / s / "scripts" / "business.py"
            self.assertTrue(other.is_file(), "%s has no business.py" % s)
            self.assertTrue(filecmp.cmp(mine, other, shallow=False), "%s/scripts/business.py has drifted" % s)

    def test_every_skill_reads_the_business_file_first(self):
        for s in BUNDLE:
            text = (ROOT / s / "SKILL.md").read_text()
            self.assertIn("business.py\" show --need", text, s)

    def test_other_shared_copies(self):
        pairs = [("marketing-psychology/scripts/pc.py", "lead-magnets/scripts/pc.py")]
        for a, b in pairs:
            self.assertTrue(filecmp.cmp(ROOT / a, ROOT / b, shallow=False), "%s has drifted from %s" % (b, a))

    def test_readme_count_matches_the_bundle(self):
        readme = (ROOT.parent / "README.md").read_text()
        total = len(BUNDLE) + 1
        self.assertEqual(total, 10)
        self.assertIn("%d skills" % total, readme)
        self.assertIn("Marketing Crew", readme)


if __name__ == "__main__":
    unittest.main()
