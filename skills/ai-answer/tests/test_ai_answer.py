"""Tests for ai-answer. Run: python3 -m unittest discover -s ai-answer/tests

Every site, business, phone and answer here is invented.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import ai_answer as aa  # noqa: E402

DASHES = "[" + chr(0x2013) + chr(0x2014) + "]"

ROBOTS = """User-agent: *
Disallow: /private/

User-agent: GPTBot
Disallow: /

User-agent: PerplexityBot
Disallow: /

Sitemap: {base}/sitemap.xml
"""

SITEMAP = """<?xml version="1.0"?><urlset>
<url><loc>{base}/</loc></url>
<url><loc>{base}/water-heaters</loc></url>
<url><loc>{base}/hidden</loc></url>
<url><loc>{base}/app</loc></url>
<url><loc>{base}/private/secret</loc></url>
</urlset>"""

HOME = """<!doctype html><html><head><title>Maple Pipe Co | Plumbers in Brookfield</title>
<meta name="description" content="Plumbing repairs in Brookfield.">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
 {"@type":"Plumber","name":"Maple Pipe Co","url":"https://maplepipe.example","telephone":"(555) 010-9999",
  "address":{"@type":"PostalAddress","streetAddress":"12 Birch Street","addressLocality":"Brookfield"}}]}</script>
</head><body><main><h1>Maple Pipe Co</h1>
<p>Plumbers serving Brookfield since the spring. Call (555) 010-2000. Visit us at 12 Birch Street.</p>
<h2>Drain cleaning</h2><p>We clear blocked drains the same day.</p>
<a href="/water-heaters">Water heaters</a> <a href="/contact">Contact</a>
</main></body></html>"""

WATER = """<html><head><title>Water heater replacement in Brookfield</title></head><body><main>
<h1>Water heater replacement</h1><p>A new tank water heater in Brookfield usually costs between two and four
thousand dollars installed. Call 555-010-2000.</p></main></body></html>"""

HIDDEN = """<html><head><title>Old page</title><meta name="robots" content="noindex, nosnippet"></head>
<body><p>Old offer text.</p></body></html>"""

APP = "<html><head><title>App</title></head><body><div id=root></div><script>" + ("var x=1;" * 4000) + "</script></body></html>"

CONTACT = """<html><head><title>Contact</title></head><body><main><p>Phone (555) 010-2000. Office at 40 Cedar Avenue.</p>
</main></body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    pages = {}

    def do_GET(self):
        body = self.pages.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        ctype = "text/plain" if self.path.endswith((".txt", ".xml")) else "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, *args):
        pass


def run_cli(*argv) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = aa.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.base = base
        Handler.pages = {
            "/robots.txt": ROBOTS.format(base=base),
            "/sitemap.xml": SITEMAP.format(base=base),
            "/": HOME, "/water-heaters": WATER, "/hidden": HIDDEN, "/app": APP,
            "/contact": CONTACT, "/private/secret": "<html>secret</html>",
        }
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ[aa.HOME_ENV] = self.tmp
        code, out, err = run_cli("init", "--site", self.base, "--name", "Maple Pipe Co", "--alias", "Maple Pipe",
                                 "--area", "Brookfield", "--services", "water heaters, drains", "--local")
        self.assertEqual(code, 0, err)
        self.run_path = out.strip()
        code, out, err = run_cli("crawl", "--run", self.run_path, "--delay", "0")
        self.assertEqual(code, 0, err)
        self.crawl_out = out

    def tearDown(self):
        shutil.rmtree(self.tmp)
        os.environ.pop(aa.HOME_ENV, None)

    def raw(self, name):
        with open(os.path.join(self.run_path, "raw", name)) as fh:
            return json.load(fh)

    def test_init_writes_business(self):
        info = aa.business(self.run_path)
        self.assertEqual(info["name"], "Maple Pipe Co")
        self.assertTrue(info["local"])
        self.assertEqual(info["services"], ["water heaters", "drains"])
        self.assertTrue(self.run_path.startswith(self.tmp))

    def test_crawl_obeys_robots_and_follows_links(self):
        crawl = aa.load_crawl(self.run_path)
        self.assertIn("CRAWL FINISHED", self.crawl_out)
        self.assertEqual(crawl["pages"][self.base + "/private/secret"]["status"], "blocked by robots.txt")
        self.assertIn(self.base + "/contact", crawl["pages"])  # found by link, not in the sitemap
        self.assertEqual(crawl["pages"][self.base + "/"]["h1"], ["Maple Pipe Co"])

    def test_access_separates_search_from_training(self):
        run_cli("access", "--run", self.run_path)
        data = self.raw("access.json")
        bots = {b["bot"]: b for b in data["bots"]}
        self.assertFalse(bots["GPTBot"]["allowed_by_robots"])
        self.assertFalse(bots["PerplexityBot"]["allowed_by_robots"])
        self.assertTrue(bots["Googlebot"]["allowed_by_robots"])
        whats = " ".join(f["what"] for f in data["findings"])
        self.assertIn("PerplexityBot", whats)
        self.assertNotIn("GPTBot", whats)  # training only: not a finding
        self.assertIn("not to index", whats)
        self.assertIn("snippets", whats)
        self.assertIn("JavaScript", whats)

    def test_access_never_claims_firewall_is_fine(self):
        run_cli("access", "--run", self.run_path)
        data = self.raw("access.json")
        joined = " ".join(data["owner_checks"])
        self.assertIn("cannot see", joined)
        self.assertIn("Search generative AI", joined)
        src = open(os.path.join(SKILL, "scripts", "ai_answer.py")).read()
        self.assertEqual(src.count("User-Agent"), 1)  # one honest user agent, never a bot's
        self.assertNotRegex(src, r'"User-Agent":\s*"(Googlebot|GPTBot|OAI-SearchBot)')

    def test_schema_catches_phone_mismatch(self):
        run_cli("schema", "--run", self.run_path)
        data = self.raw("schema.json")
        self.assertIn("Plumber", data["business_block"]["types"])
        whats = " ".join(f["what"] for f in data["findings"])
        self.assertIn("phone", whats)
        self.assertIn("openingHours", " ".join(f["evidence"] for f in data["findings"]))

    def test_nap_finds_two_streets_and_listing_mismatch(self):
        listings = os.path.join(self.tmp, "listings.json")
        with open(listings, "w") as fh:
            json.dump({"listings": [
                {"site": "yelp.com", "url": "https://yelp.example/maple", "found": True, "phone": "555-010-7777",
                 "address": "12 Birch Street, Brookfield"},
                {"site": "bbb.org", "found": False}]}, fh)
        run_cli("nap", "--run", self.run_path, "--listings", listings)
        data = self.raw("nap.json")
        self.assertEqual(data["main_phone"], "5550102000")
        streets = {s["street"] for s in data["streets"]}
        self.assertIn("12 Birch Street", streets)
        self.assertIn("40 Cedar Avenue", streets)
        whats = " ".join(f["what"] for f in data["findings"])
        self.assertIn("yelp.com shows a different phone", whats)
        self.assertIn("no listing found on bbb.org", whats)

    def write_questions(self):
        with open(os.path.join(self.run_path, "questions.json"), "w") as fh:
            json.dump({"questions": [{"q": "how much does water heater replacement cost in brookfield"},
                                     {"q": "emergency plumber open sunday brookfield"}]}, fh)

    def test_coverage_finds_best_page(self):
        self.write_questions()
        code, out, _ = run_cli("coverage", "--run", self.run_path)
        self.assertEqual(code, 0)
        data = self.raw("coverage.json")
        self.assertEqual(data["questions"][0]["best_pages"][0]["url"], self.base + "/water-heaters")
        self.assertIn("Q2", out)  # sunday and emergency are nowhere

    def test_answer_detects_named_and_cited_and_allows_override(self):
        self.write_questions()
        ans = os.path.join(self.tmp, "a.txt")
        with open(ans, "w") as fh:
            fh.write("Top picks: Maple Pipe Co (maplepipe.example is not this one) and Oak Drains, see oakdrains.example/prices.")
        code, out, _ = run_cli("answer", "--run", self.run_path, "--q", "1", "--engine", "chatgpt", "--file", ans,
                               "--others", "Oak Drains")
        self.assertEqual(code, 0)
        rec = aa.answers_grid(self.run_path)[0]
        self.assertTrue(rec["named"])
        self.assertFalse(rec["cited"])  # the site here is 127.0.0.1, not maplepipe.example
        self.assertIn("oakdrains.example", rec["domains"])
        self.assertEqual(rec["method"], "by-hand")
        run_cli("answer", "--run", self.run_path, "--q", "1", "--engine", "chatgpt", "--file", ans, "--named", "no")
        rows = aa.answers_grid(self.run_path)
        self.assertEqual(len(rows), 1)  # replaced, not duplicated
        self.assertFalse(rows[0]["named"])
        self.assertTrue(rows[0]["named_detected"])

    def test_name_match_needs_word_boundaries(self):
        info = {"name": "Maple Pipe Co", "aliases": [], "domain": "maplepipe.example"}
        self.assertFalse(aa.detect("Maple Pipe Company is great", info)["named"])
        self.assertTrue(aa.detect("Try maple pipe co.", info)["named"])
        self.assertTrue(aa.detect("see https://www.maplepipe.example/x", info)["cited"])

    def write_check(self, cid, status="needs work", findings=None):
        path = os.path.join(self.run_path, "checks", f"{cid}.json")
        with open(path, "w") as fh:
            json.dump({"check": cid, "status": status, "summary": "Two plain sentences. For the owner.",
                       "findings": findings or [], "could_not_see": ["one look from one place"], "sources": []}, fh)

    def test_report_validates_and_ranks(self):
        self.write_questions()
        self.write_check("answers", findings=[{"what": "not named for Q1", "evidence": "chatgpt", "fix": "add prices",
                                               "where": "site", "impact": "high"}])
        self.write_check("access-speed", status="good", findings=[{"what": "slow", "evidence": "x", "fix": "y",
                                                                  "where": "site", "impact": "low"}])
        code, out, err = run_cli("report", "--run", self.run_path)
        self.assertEqual(code, 0, err)
        report = open(os.path.join(self.run_path, "report.md")).read()
        self.assertLess(report.index("not named for Q1"), report.index("slow"))
        self.assertIn("did not run", report)
        self.assertIn("could not see", report)
        self.assertIn("no tool can make them name you", report)
        self.assertNotRegex(report, DASHES)
        self.write_check("profile-reviews", status="great")
        code, _, err = run_cli("report", "--run", self.run_path)
        self.assertEqual(code, 2)
        self.assertIn("status must be", err)

    def test_changes_refuse_placeholder_and_bad_schema(self):
        with open(os.path.join(self.run_path, "changes.json"), "w") as fh:
            json.dump({"changes": [
                {"id": "C1", "kind": "page_text", "target": "index.html", "text": "Prices start at <<NEED: price range>>."},
                {"id": "C2", "kind": "schema", "target": "index.html", "text": "{not json"}]}, fh)
        code, out, _ = run_cli("changes", "--run", self.run_path)
        self.assertEqual(code, 1)
        self.assertIn("<<NEED: price range>>", out)
        self.assertIn("not valid JSON", out)
        code, _, err = run_cli("approve", "--run", self.run_path, "--id", "C1", "--said", "yes")
        self.assertEqual(code, 2)


class PersonBlockTest(unittest.TestCase):
    def test_person_counts_for_an_online_business_only(self):
        tmp = tempfile.mkdtemp()
        os.environ[aa.HOME_ENV] = tmp
        try:
            for local, expect in ((False, True), (True, False)):
                args = ["init", "--site", "https://jo.example", "--name", "Jo Rivera"] + (["--local"] if local else [])
                run = run_cli(*args)[1].strip()
                page = aa.parse_page("https://jo.example/", '<html><head><script type="application/ld+json">'
                                      '{"@type":"Person","name":"Jo Rivera","url":"https://jo.example"}</script></head>'
                                      '<body><h1>Jo Rivera</h1></body></html>')
                page["status"] = 200
                aa.write_json(os.path.join(run, "crawl.json"), {"pages": {"https://jo.example/": page}})
                run_cli("schema", "--run", run)
                found = bool(aa.read_json(os.path.join(run, "raw", "schema.json"))["business_block"])
                self.assertEqual(found, expect)
        finally:
            shutil.rmtree(tmp)
            os.environ.pop(aa.HOME_ENV, None)


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ[aa.HOME_ENV] = self.tmp
        _, out, _ = run_cli("init", "--site", "https://maplepipe.example", "--name", "Maple Pipe Co")
        self.run_path = out.strip()
        self.site = os.path.join(self.tmp, "site")
        os.makedirs(self.site)
        with open(os.path.join(self.site, "index.html"), "w") as fh:
            fh.write("<html><head><title>x</title></head><body><main><p>Hi</p></main></body></html>")
        self.changes = {"changes": [
            {"id": "C1", "kind": "page_text", "target": "index.html", "text": "<h2>Do you work Sundays?</h2><p>Yes, 8 to 4.</p>"},
            {"id": "C2", "kind": "schema", "target": "index.html", "text": json.dumps({"@type": "Plumber", "name": "Maple Pipe Co"})},
            {"id": "C3", "kind": "new_page", "target": "sunday-plumber.html", "text": "<html>Sunday</html>"},
            {"id": "C4", "kind": "profile", "where": "Google Business Profile, description", "text": "Plumbers in Brookfield."},
            {"id": "C5", "kind": "page_text", "target": "../outside.html", "text": "nope"}]}
        self.save()

    def tearDown(self):
        shutil.rmtree(self.tmp)
        os.environ.pop(aa.HOME_ENV, None)

    def save(self):
        with open(os.path.join(self.run_path, "changes.json"), "w") as fh:
            json.dump(self.changes, fh)

    def test_needs_approval_then_applies_with_backup(self):
        _, out, _ = run_cli("apply", "--run", self.run_path, "--site", self.site, "--id", "C1")
        self.assertIn("NOT changed C1: no approval", out)
        run_cli("approve", "--run", self.run_path, "--id", "C1", "C2", "C3", "C4", "C5", "--said", "yes to those")
        _, out, _ = run_cli("apply", "--run", self.run_path, "--site", self.site, "--id", "C1", "C2", "C3", "C4", "C5")
        page = open(os.path.join(self.site, "index.html")).read()
        self.assertLess(page.index("Sundays"), page.index("</main>"))
        self.assertLess(page.index("ld+json"), page.index("</head>"))
        self.assertTrue(os.path.exists(os.path.join(self.site, "ai-answer-drafts", "sunday-plumber.html")))
        self.assertIn("C4: a profile change is made by the owner", out)
        self.assertIn("NOT changed C5", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "outside.html")))
        backups = [f for f in os.listdir(self.site) if f.endswith(".bak")]
        self.assertTrue(backups)
        self.assertIn("Nothing was committed", out)

    def test_edit_after_approval_voids_it(self):
        run_cli("approve", "--run", self.run_path, "--id", "C1", "--said", "yes")
        self.changes["changes"][0]["text"] = "<p>Yes, every Sunday, 24 hours.</p>"
        self.save()
        _, out, _ = run_cli("apply", "--run", self.run_path, "--site", self.site, "--id", "C1")
        self.assertIn("NOT changed C1: no approval", out)

    def test_paste_lists_what_is_left(self):
        run_cli("approve", "--run", self.run_path, "--id", "C1", "--said", "yes")
        run_cli("apply", "--run", self.run_path, "--site", self.site, "--id", "C1")
        run_cli("paste", "--run", self.run_path)
        text = open(os.path.join(self.run_path, "paste-ready.md")).read()
        self.assertNotIn("C1:", text)
        self.assertIn("C4: Google Business Profile", text)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ[aa.HOME_ENV] = self.tmp

    def tearDown(self):
        shutil.rmtree(self.tmp)
        os.environ.pop(aa.HOME_ENV, None)

    def make_run(self, date, answers):
        _, out, _ = run_cli("init", "--site", "https://maplepipe.example", "--name", "Maple Pipe Co", "--date", date)
        run = out.strip()
        with open(os.path.join(run, "questions.json"), "w") as fh:
            json.dump({"questions": [{"q": "q one"}, {"q": "q two"}]}, fh)
        for q, engine, text, method in answers:
            path = os.path.join(self.tmp, "ans.txt")
            with open(path, "w") as fh:
                fh.write(text)
            args = ["answer", "--run", run, "--q", str(q), "--engine", engine, "--file", path]
            if method:
                args += ["--method", method]
            self.assertEqual(run_cli(*args)[0], 0)
        return run

    def test_like_for_like_and_warnings(self):
        before = self.make_run("2026-11-01", [(1, "chatgpt", "Oak Drains", None), (2, "chatgpt", "Maple Pipe Co", None),
                                              (1, "google-ai-mode", "Oak Drains", None)])
        for cid in aa.CHECK_IDS[:1]:
            with open(os.path.join(before, "checks", f"{cid}.json"), "w") as fh:
                json.dump({"check": cid, "status": "good", "summary": "ok", "findings": [], "could_not_see": []}, fh)
        self.assertEqual(run_cli("report", "--run", before)[0], 0)
        after = self.make_run("2026-12-01", [(1, "chatgpt", "Maple Pipe Co is good", None), (2, "chatgpt", "Oak Drains", None),
                                             (1, "google-ai-mode", "Maple Pipe Co", "claude-search")])
        code, out, _ = run_cli("compare", "--before", before, "--after", after)
        self.assertEqual(code, 0)
        text = open(os.path.join(after, "before-after.md")).read()
        self.assertIn("NOW NAMED: q one (chatgpt)", text)
        self.assertIn("NO LONGER NAMED: q two (chatgpt)", text)
        self.assertIn("not compared", text)
        self.assertIn("WARNING", out)


class ConsistencyTest(unittest.TestCase):
    def test_crawlers_reference_names_every_bot(self):
        ref = open(os.path.join(SKILL, "references", "crawlers.md")).read()
        for token, *_ in aa.BOTS:
            self.assertIn(f"`{token}`", ref)

    def test_skill_md_names_every_check_and_command(self):
        skill = open(os.path.join(SKILL, "SKILL.md")).read()
        checks = open(os.path.join(SKILL, "references", "checks.md")).read()
        for cid in aa.CHECK_IDS:
            self.assertIn(f"`{cid}`", checks)
        for cmd in ("init", "crawl", "access", "schema", "nap", "coverage", "answer", "report", "changes",
                    "approve", "apply", "paste", "compare"):
            self.assertRegex(skill + checks, rf"TOOL {cmd}\b")

    def test_no_dashes_in_text_people_read(self):
        for root, _, files in os.walk(SKILL):
            for f in files:
                if f.endswith((".md", ".py", ".yaml")):
                    text = open(os.path.join(root, f), encoding="utf-8").read()
                    self.assertIsNone(re.search(DASHES, text), f)

    def test_frontmatter_name_matches_folder(self):
        skill = open(os.path.join(SKILL, "SKILL.md")).read()
        self.assertTrue(skill.startswith("---\nname: ai-answer\n"))


if __name__ == "__main__":
    unittest.main()
