"""page-check: reading structure, measuring flags, and the findings check. Offline, invented pages.
Run: python3 -m unittest discover marketing-psychology/tests"""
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
import pc  # noqa: E402

PAGE = """<html><head><title>Inbox Coach</title><script>var x = 1;</script></head><body>
<nav><a href="/">Home</a><a href="/about">About</a><a href="/blog">Blog</a></nav>
<h1>Inbox Coach</h1>
<p>We are a software company founded to help with communication across many channels and devices for
modern professionals who care about their productivity and their time and their clients every day of the week
and want a better way to work with the tools they already use in their business today and tomorrow.</p>
<p>More words here so that the first button falls below the first screen of text on this page for the test, with a few more words added here.</p>
<a class="btn" href="/trial">Start my free trial</a>
<a class="btn" href="/demo">Book a demo</a>
<button>Learn more</button>
<a class="button" href="/pricing">See pricing</a>
<form action="/lead"><label for="e">Email</label><input id="e" name="email" type="email" required>
<input name="phone" placeholder="Phone" required><input name="company" placeholder="Company" required>
<input name="size" placeholder="Team size" required><input type="hidden" name="t" value="1">
<button type="submit">Submit</button></form>
<h2>Welcome</h2><p>Plans start at $49 a month.</p>
<img src="a.png"><img src="b.png" alt="logo">
</body></html>"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ[B.HOME_ENV] = self.tmp.name
        path = os.path.join(self.tmp.name, "page.html")
        with open(path, "w") as f:
            f.write(PAGE)
        buf = io.StringIO()
        with redirect_stdout(buf):
            pc.main(["read", path, "--source", "https://inboxcoach.example/"])
            self.run_dir = buf.getvalue().split("RUN ")[1].split("\n")[0]
            pc.main(["measure", self.run_dir])
        self.m = pc.read_json(os.path.join(self.run_dir, "measures.json"))

    def tearDown(self):
        os.environ.pop(B.HOME_ENV, None)
        self.tmp.cleanup()

    def report(self, doc):
        path = os.path.join(self.tmp.name, "findings.json")
        with open(path, "w") as f:
            json.dump(doc, f)
        return pc.check_findings(self.run_dir, doc)


class Measure(Base):
    def test_structure(self):
        st = pc.read_json(os.path.join(self.run_dir, "structure.json"))
        self.assertEqual([h["text"] for h in st["headings"]], ["Inbox Coach", "Welcome"])
        self.assertEqual(len(st["forms"]), 1)
        self.assertEqual(len(st["forms"][0]["fields"]), 4)  # the hidden field is left out
        self.assertNotIn("var x", " ".join(l["text"] for l in st["lines"]))

    def test_flags(self):
        f = self.m["flags"]
        for k in ("few-form-fields", "required-only-when-needed", "labels-visible", "one-main-action",
                  "action-on-first-screen", "button-says-what-happens", "proof-near-the-top", "specific-proof",
                  "scannable", "mobile-ready", "images-described", "search-snippet"):
            self.assertIn(k, f, k)
        self.assertNotIn("price-or-path-to-price", f)
        self.assertIn("Submit", f["button-says-what-happens"])
        self.assertIn("Learn more", f["button-says-what-happens"])

    def test_menu_links_are_not_actions(self):
        self.assertNotIn("Home", [a["text"] for a in self.m["facts"]["actions"]])

    def test_the_checklist_has_unique_ids_and_valid_ratings(self):
        checks = pc.load_checks()
        ids = [c["id"] for c in checks]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 20)
        for c in checks:
            self.assertIn(c["impact"], (1, 2, 3))
            self.assertIn(c["effort"], (1, 2, 3))
        self.assertIn("%d-point checklist" % len(checks), (SKILL / "SKILL.md").read_text())
        auto = {c.get("auto") for c in checks}
        self.assertIn("forms", auto)


def good_doc(flags):
    findings = [
        {"check": "few-form-fields", "impact": 3, "effort": 1, "evidence": {"measure": "few-form-fields"},
         "change": "Ask only for the email.", "why": "Every field loses people."},
        {"check": "five-second-message", "impact": 3, "effort": 1, "evidence": {"line": 2, "quote": "Inbox Coach"},
         "change": "Say the result.", "after": "Answer every lead in minutes, from $49 a month", "why": "Clarity."},
        {"check": "proof-near-the-top", "impact": 3, "effort": 2, "evidence": {"absent": "no proof"},
         "change": "Add <<NEED: a real customer count>> under the headline.", "why": "Trust."},
    ]
    used = {f["check"] for f in findings}
    return {"page": "test", "findings": findings,
            "dismissed": [{"check": k, "reason": "minor here"} for k in flags if k not in used]}


class Report(Base):
    def test_a_good_report_passes(self):
        self.assertEqual(self.report(good_doc(self.m["flags"])), [])

    def test_a_misquote_fails(self):
        doc = good_doc(self.m["flags"])
        doc["findings"][1]["evidence"]["quote"] = "Inbox Coach is great"
        self.assertTrue(any("not on line" in p for p in self.report(doc)))

    def test_out_of_order_fails(self):
        doc = good_doc(self.m["flags"])
        doc["findings"].reverse()
        self.assertTrue(any("out of order" in p for p in self.report(doc)))

    def test_an_undismissed_flag_fails(self):
        doc = good_doc(self.m["flags"])
        doc["dismissed"] = doc["dismissed"][1:]
        self.assertTrue(any("neither a finding nor dismissed" in p for p in self.report(doc)))

    def test_an_invented_number_fails(self):
        doc = good_doc(self.m["flags"])
        doc["findings"][1]["after"] = "Join 500 coaches"
        self.assertTrue(any("500" in p for p in self.report(doc)))

    def test_a_number_inside_need_is_fine(self):
        doc = good_doc(self.m["flags"])
        doc["findings"][1]["after"] = "Join <<NEED: how many, e.g. 500>> coaches"
        self.assertEqual(self.report(doc), [])

    def test_a_new_rating_needs_a_reason(self):
        doc = good_doc(self.m["flags"])
        doc["findings"][0]["effort"] = 2
        doc["findings"] = [doc["findings"][1], doc["findings"][0], doc["findings"][2]]
        self.assertTrue(any("why_rated" in p for p in self.report(doc)))

    def test_report_writes_the_file(self):
        path = os.path.join(self.tmp.name, "f.json")
        with open(path, "w") as f:
            json.dump(good_doc(self.m["flags"]), f)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = pc.main(["report", self.run_dir, "--findings", path])
        self.assertEqual(rc, 0, buf.getvalue())
        text = open(os.path.join(self.run_dir, "report.md")).read()
        self.assertIn("## Change these first", text)
        self.assertLess(text.index("Ask only for the email"), text.index("<<NEED"))


if __name__ == "__main__":
    unittest.main()
