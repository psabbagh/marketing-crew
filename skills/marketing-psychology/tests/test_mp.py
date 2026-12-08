"""mp.py: the principle library (count, loss aversion and anchoring, every entry usable), reading a page,
the scan, the offer-library context with and without a run, and the markup check.
Offline. Run: python3 -m unittest discover marketing-psychology/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "mp.py"
sys.path.insert(0, str(SCRIPT.parent))
import mp as M  # noqa: E402


def jdump(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f)


def slurp(path):
    with open(path) as f:
        return f.read()

PAGE = """<html><head><title>x</title><script>var a=1;</script></head><body>
<h1>Stop losing clients to slow replies</h1>
<p>Join 212 coaches who answer every lead in under five minutes.</p>
<p>Inbox Coach drafts your replies so you can send them in one tap.</p>
<h2>Pricing</h2><p>$49 per month. Cancel anytime.</p>
<button>Start my free trial</button>
<p>Questions? Write to us and a real person answers within a day.</p>
</body></html>"""


class Library(unittest.TestCase):
    def test_more_than_50_principles(self):
        n = len(M.principles())
        self.assertGreater(n, 50)
        self.assertTrue(55 <= n <= 60, n)

    def test_loss_aversion_and_anchoring_are_there(self):
        ids = M.by_id()
        for pid, word in (("loss-aversion", "loss"), ("anchoring", "anchor")):
            self.assertIn(pid, ids)
            self.assertIn(word, ids[pid]["name"].lower())

    def test_every_principle_says_how_to_use_it(self):
        ids = [p["id"] for p in M.principles()]
        self.assertEqual(len(ids), len(set(ids)))
        for p in M.principles():
            for k in ("id", "name", "group", "what", "use"):
                self.assertTrue(str(p[k]).strip(), (p["id"], k))
            self.assertGreaterEqual(len(p["use"].split()), 8, p["id"])
            self.assertIsInstance(p["signals"], list)


class Reading(unittest.TestCase):
    def test_html_to_lines(self):
        lines = M.text_lines(PAGE)
        self.assertIn("Stop losing clients to slow replies", lines)
        self.assertIn("$49 per month. Cancel anytime.", lines)
        self.assertNotIn("var a=1;", " ".join(lines))

    def test_scan_finds_used_principles(self):
        hits = M.scan(M.text_lines(PAGE))
        for pid in ("loss-aversion", "risk-reversal", "zero-price", "social-proof", "price-per-day"):
            self.assertIn(pid, hits)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, MARKETING_PSYCHOLOGY_DIR=os.path.join(self.tmp.name, "mp"),
                        OFFER_LIBRARY=os.path.join(self.tmp.name, "offers"))

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, str(SCRIPT)] + list(args), env=self.env, input=stdin,
                              capture_output=True, text=True)

    def read_page(self):
        r = self.cli("read", "-", "--name", "Inbox Coach", "--source", "https://inbox.example", stdin=PAGE)
        self.assertEqual(r.returncode, 0, r.stderr)
        run = [l[4:] for l in r.stdout.splitlines() if l.startswith("RUN ")][0]
        self.assertTrue(run.startswith(os.path.join(self.tmp.name, "mp", "inbox-coach")))
        return run

    def test_read_and_scan(self):
        run = self.read_page()
        self.assertTrue(os.path.exists(os.path.join(run, "page.txt")))
        r = self.cli("scan", run)
        self.assertIn("Loss aversion", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(run, "scan.json")))

    def test_too_little_text_points_to_the_fallback(self):
        r = self.cli("read", "-", stdin="<html><body><div id=app></div></body></html>")
        self.assertEqual(r.returncode, 2)
        self.assertIn("need JavaScript", r.stderr)

    def test_context_without_a_library_says_so(self):
        r = self.cli("context", "Inbox Coach")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Working without it", r.stdout)

    def test_context_reads_the_newest_offer_run(self):
        base = os.path.join(self.tmp.name, "offers", "inbox-coach")
        for day, price in (("2026-11-01", "$80/mo"), ("2026-11-20", "$99/mo")):
            os.makedirs(os.path.join(base, day))
            rows = [
                {"competitor": "you", "name": "Inbox Coach", "service": "Pro", "price_text": "$49/mo", "amount": 49.0,
                 "currency": "USD", "period": "month", "status": "checked", "guarantee": ""},
                {"competitor": "replyhero", "name": "ReplyHero", "service": "Team", "price_text": price,
                 "amount": float(price[1:3]), "currency": "USD", "period": "month", "status": "checked",
                 "guarantee": "30-day refund", "source_url": "https://replyhero.example/pricing"},
                {"competitor": "fastmail", "name": "FastReply", "service": "Free", "price_text": "Free", "amount": 0.0,
                 "currency": "USD", "period": "month", "status": "checked", "guarantee": ""},
                {"competitor": "quiet", "name": "Quiet", "service": "(nothing found)", "price_text": "", "amount": None,
                 "currency": None, "period": "", "status": "unknown", "guarantee": ""},
            ]
            jdump({"business": "Inbox Coach", "date": day, "rows": rows}, os.path.join(base, day, "table.json"))
        run = self.read_page()
        r = self.cli("context", "Inbox Coach", "--run", run)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("2026-11-20", r.stdout)
        self.assertIn("ReplyHero, Team: $99/mo", r.stdout)
        self.assertNotIn("$80/mo", r.stdout)
        self.assertIn("FastReply", r.stdout)
        self.assertIn("30-day refund", r.stdout)
        c = json.loads(slurp(os.path.join(run, "context.json")))
        self.assertEqual(c["competitors"], 3)
        self.assertEqual(c["own_prices"][0]["price"], "$49/mo")

    def test_report_checks_the_markup(self):
        run = self.read_page()
        good = {"used": [{"principle": "risk-reversal", "line": 5, "quote": "Cancel anytime."}],
                "findings": [
                    {"principle": "anchoring", "line": 5, "impact": "high", "before": "$49 per month. Cancel anytime.",
                     "after": "A part-time assistant costs <<NEED: what one costs a month>>. Inbox Coach is $49. Cancel anytime.",
                     "why": "Shows a bigger number first so $49 reads as small."},
                    {"principle": "loss-aversion", "impact": "medium", "before": "", "place": "under the headline",
                     "after": "Every lead you answer tomorrow instead of today is one your competitor answered first.",
                     "why": "Names the loss of waiting."}]}
        path = os.path.join(self.tmp.name, "markup.json")
        jdump(good, path)
        r = self.cli("report", run, "--markup", path)
        self.assertEqual(r.returncode, 0, r.stdout)
        report = slurp(os.path.join(run, "report.md"))
        self.assertLess(report.index("Price anchoring"), report.index("Loss aversion"))
        self.assertIn("A part-time assistant costs", report)

        bad = json.loads(json.dumps(good))
        bad["findings"].reverse()                                    # low before high
        bad["findings"].append({"principle": "made-up", "impact": "low", "before": "Not on the page at all",
                                "after": "x", "why": "y"})
        bad["used"][0]["quote"] = "Satisfaction guaranteed"
        jdump(bad, path)
        r = self.cli("report", run, "--markup", path)
        self.assertEqual(r.returncode, 1)
        for words in ("most important first", "unknown principle", "not on the page word for word", "quote is not"):
            self.assertIn(words, r.stdout)

    def test_same_rewrite_and_missing_place(self):
        lines = M.text_lines(PAGE)
        probs = M.check_markup({"findings": [
            {"principle": "anchoring", "impact": "high", "before": "$49 per month. Cancel anytime.",
             "after": "$49 per month.  Cancel anytime.", "why": "w"},
            {"principle": "scarcity", "impact": "low", "before": "", "after": "Only 20 spots", "why": "w"}]}, lines)
        self.assertTrue(any("same as the original" in p for p in probs))
        self.assertTrue(any("needs 'place'" in p for p in probs))


class InventedNumbers(unittest.TestCase):
    def base(self, after, **extra):
        f = {"principle": "anchoring", "impact": "high", "before": "$49 per month. Cancel anytime.",
             "after": after, "why": "w"}
        f.update(extra)
        return M.check_markup({"findings": [f]}, M.text_lines(PAGE), "")

    def test_a_number_from_nowhere_is_refused(self):
        self.assertTrue(any("not on the page" in p and "1200" in p for p in self.base("Others charge $1,200. We charge $49.")))

    def test_numbers_on_the_page_in_need_or_in_a_source_pass(self):
        self.assertEqual(self.base("212 coaches pay $49 a month."), [])
        self.assertEqual(self.base("Others charge <<NEED: a competitor's price>>. We charge $49."), [])
        self.assertEqual(self.base("A call is $500.", source={"url": "https://inbox.example/book",
                                                              "quote": "$500 for 20 minutes"}), [])
        self.assertTrue(any("needs both" in p for p in self.base("A call is $500.", source={"url": "x"})))

    def test_numbers_from_the_offer_library_pass(self):
        f = {"principle": "anchoring", "impact": "high", "before": "", "place": "above the price",
             "after": "ReplyHero charges $99 a month.", "why": "w"}
        self.assertTrue(M.check_markup({"findings": [f]}, M.text_lines(PAGE), ""))
        self.assertEqual(M.check_markup({"findings": [f]}, M.text_lines(PAGE), '{"price": "$99/mo"}'), [])


class Metadata(unittest.TestCase):
    def test_frontmatter_and_openai_yaml(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: marketing-psychology\n"))
        y = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("$marketing-psychology", y)
        short = [l for l in y.splitlines() if "short_description" in l][0].split('"')[1]
        self.assertTrue(25 <= len(short) <= 64, short)


if __name__ == "__main__":
    unittest.main()
