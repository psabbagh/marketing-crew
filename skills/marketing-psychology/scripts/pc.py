#!/usr/bin/env python3
"""marketing-psychology's page check: why a page does not turn visitors into buyers, and what to change first.

Reads a page into numbered lines and its structure (headings, buttons and action links with where
they sit, every form and its fields, proof, prices, links, images, meta tags), measures it against
our own checklist (data/checks.json), and checks the agent's findings before writing the report:
every finding must quote the page or a measure, every measured problem must be answered or
dismissed with a reason, the order must be what to change first (impact, then least effort), and
no number may appear in a change unless it is on the page, in the business file, or inside
<<NEED: ...>>. Python 3.9+, standard library only.

    python3 pc.py read https://example.com/pricing [--business "Inbox Coach"]
    python3 pc.py read page.html --source https://example.com/pricing     # a saved page
    python3 pc.py measure <RUN>
    python3 pc.py checks | show <id>
    python3 pc.py report <RUN> --findings findings.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import business as B  # noqa: E402

CHECKS = os.path.join(os.path.dirname(HERE), "data", "checks.json")
FIRST_SCREEN_WORDS = 80
LAST_RUN = None  # the folder of the newest read, for callers that import this module
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) page-check (marketing-psychology)/1.0"
SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "head"}
BLOCK = {"p", "div", "section", "article", "header", "footer", "main", "aside", "li", "ul", "ol", "br", "tr",
         "td", "th", "table", "h1", "h2", "h3", "h4", "h5", "h6", "form", "label", "button", "nav", "blockquote",
         "figcaption", "dt", "dd", "hr", "option", "select", "textarea", "summary", "details"}
ACTION_WORDS = re.compile(r"^\s*(get|start|book|buy|join|sign ?up|download|try|subscribe|claim|grab|schedule|apply|"
                          r"contact|shop|order|reserve|register|request|see pricing|view pricing|enroll|send me)\b", re.I)
GENERIC = re.compile(r"^\s*(submit|send|click here|learn more|read more|continue|go|ok|next|more|here)\s*[.!>»→]*\s*$", re.I)
PROOF = re.compile(r"(\b\d[\d,.]*\+?\s*(k\+?\s*)?(customers|clients|users|members|students|subscribers|reviews|people|"
                   r"businesses|companies|creators|coaches|teams|downloads|followers|readers)\b)|★|⭐|\btestimonial|"
                   r"\btrusted by\b|\brated\b|\b\d+(\.\d)?\s*/\s*5\b|\bcase stud|\b\d+(\.\d+)?\s?%", re.I)
PRICE = re.compile(r"([$€£]\s?\d[\d,]*(\.\d\d)?)|(\b\d[\d,]*(\.\d\d)?\s?(usd|eur|gbp|cad|dollars)\b)|\bfree\b", re.I)


class PCError(Exception):
    pass


# ---------- reading ----------

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.lines = []
        self.buf = []
        self.words = 0
        self.title = ""
        self.in_title = False
        self.meta = {}
        self.headings = []
        self.cur_heading = None
        self.ctas = []
        self.cur_action = None
        self.forms = []
        self.cur_form = None
        self.labels_for = set()
        self.label_depth = 0
        self.links = 0
        self.nav_links = 0
        self.nav_depth = 0
        self.images = []
        self.blockquotes = 0

    # text plumbing
    def flush(self):
        text = " ".join(" ".join(self.buf).split())
        if text:
            self.lines.append({"text": text, "word": self.words - len(text.split())})
        self.buf = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in SKIP:
            if tag == "head":
                return
            self.skip += 1
            return
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            name = (a.get("name") or a.get("property") or "").lower()
            if name:
                self.meta[name] = a.get("content", "")
        if self.skip:
            return
        if tag in BLOCK:
            self.flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.cur_heading = {"level": int(tag[1]), "text": "", "word": self.words}
        if tag == "nav":
            self.nav_depth += 1
        if tag == "a":
            self.links += 1
            if self.nav_depth:
                self.nav_links += 1
            cls = (a.get("class", "") + " " + a.get("role", "")).lower()
            self.cur_action = {"kind": "link", "text": "", "word": self.words, "href": a.get("href", ""),
                               "styled": bool(re.search(r"btn|button|cta", cls)), "in_nav": bool(self.nav_depth)}
        if tag == "button":
            self.cur_action = {"kind": "button", "text": "", "word": self.words, "styled": True,
                               "in_nav": bool(self.nav_depth), "type": a.get("type", "")}
        if tag == "form":
            self.cur_form = {"action": a.get("action", ""), "word": self.words, "fields": [], "submit": []}
        if tag == "label":
            self.label_depth += 1
            if a.get("for"):
                self.labels_for.add(a["for"])
        if tag in ("input", "select", "textarea"):
            typ = (a.get("type") or ("text" if tag == "input" else tag)).lower()
            if tag == "input" and typ in ("submit", "button", "image"):
                text = a.get("value") or a.get("alt") or "Submit"
                act = {"kind": "button", "text": text, "word": self.words, "styled": True,
                       "in_nav": bool(self.nav_depth)}
                self.ctas.append(act)
                if self.cur_form is not None:
                    self.cur_form["submit"].append(text)
            elif typ != "hidden":
                field = {"tag": tag, "type": typ, "name": a.get("name", ""), "id": a.get("id", ""),
                         "required": "required" in a or a.get("aria-required") == "true",
                         "placeholder": a.get("placeholder", ""),
                         "label": bool(self.label_depth or a.get("aria-label") or a.get("aria-labelledby"))}
                if self.cur_form is not None:
                    self.cur_form["fields"].append(field)
                else:
                    self.forms.append({"action": "", "word": self.words, "fields": [field], "submit": [],
                                       "no_form_tag": True})
        if tag == "img":
            self.images.append({"alt": a.get("alt"), "src": a.get("src", "")[:200]})
        if tag == "blockquote":
            self.blockquotes += 1

    def handle_endtag(self, tag):
        if tag in SKIP:
            if tag != "head" and self.skip:
                self.skip -= 1
            return
        if tag == "title":
            self.in_title = False
        if self.skip:
            return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self.cur_heading is not None:
            self.cur_heading["text"] = " ".join(self.cur_heading["text"].split())
            if self.cur_heading["text"]:
                self.headings.append(self.cur_heading)
            self.cur_heading = None
        if tag == "nav" and self.nav_depth:
            self.nav_depth -= 1
        if tag in ("a", "button") and self.cur_action is not None:
            act = self.cur_action
            act["text"] = " ".join(act["text"].split())
            if act["text"] and (act["kind"] == "button" or act["styled"] or ACTION_WORDS.match(act["text"])):
                if self.cur_form is not None and act["kind"] == "button" and act.get("type") != "button":
                    self.cur_form["submit"].append(act["text"])
                self.ctas.append(act)
            self.cur_action = None
        if tag == "form" and self.cur_form is not None:
            self.forms.append(self.cur_form)
            self.cur_form = None
        if tag == "label" and self.label_depth:
            self.label_depth -= 1
        if tag in BLOCK:
            self.flush()

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.skip:
            return
        n = len(data.split())
        if not n:
            return
        self.words += n
        self.buf.append(data)
        if self.cur_heading is not None:
            self.cur_heading["text"] += " " + data
        if self.cur_action is not None:
            self.cur_action["text"] += " " + data

    def close(self):
        super().close()
        self.flush()
        for f in self.forms:
            for fld in f["fields"]:
                if fld["id"] and fld["id"] in self.labels_for:
                    fld["label"] = True


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read(5_000_000)
        charset = r.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace")


def parse_html(html: str) -> dict:
    p = PageParser()
    p.feed(html)
    p.close()
    return {
        "title": " ".join(p.title.split()),
        "meta": {k: p.meta[k] for k in ("description", "viewport", "og:title", "og:description") if k in p.meta},
        "words": p.words,
        "lines": p.lines,
        "headings": p.headings,
        "ctas": p.ctas,
        "forms": p.forms,
        "links": p.links,
        "nav_links": p.nav_links,
        "images": p.images,
        "blockquotes": p.blockquotes,
        "bytes": len(html.encode("utf-8")),
        "scripts": len(re.findall(r"<script\b", html, re.I)),
    }


def run_root(slug: str, subfolder: str | None = None) -> str:
    return os.path.join(B.home(), slug, subfolder or "page-check")


def new_run(slug: str, today: str | None = None, subfolder: str | None = None) -> str:
    day = today or datetime.date.today().isoformat()
    root = run_root(slug, subfolder)
    os.makedirs(root, exist_ok=True)
    name, n = day, 1
    while os.path.exists(os.path.join(root, name)):
        n += 1
        name = "%s-%d" % (day, n)
    path = os.path.join(root, name)
    os.makedirs(path)
    return path


def business_slug(business: str | None, source: str) -> str:
    try:
        return B.resolve(business)
    except B.BusinessError:
        host = urllib.parse.urlparse(source).netloc or "page"
        return B.slugify(host.replace("www.", ""))


def write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cmd_read(a) -> int:
    src = a.page
    if src == "-":
        html = sys.stdin.read()
        source = a.source or ""
    elif re.match(r"^https?://", src):
        html = fetch(src)
        source = src
    else:
        with open(src, encoding="utf-8", errors="replace") as f:
            html = f.read()
        source = a.source or ""
    if "<" not in html:  # plain text pasted: one line per paragraph
        html = "".join("<p>%s</p>" % ln for ln in html.splitlines() if ln.strip())
    st = parse_html(html)
    st["source"] = source
    global LAST_RUN
    run = new_run(business_slug(a.business, source), subfolder=getattr(a, "subfolder", None))
    LAST_RUN = run
    with open(os.path.join(run, "page.html"), "w", encoding="utf-8") as f:
        f.write(html)
    write_json(os.path.join(run, "structure.json"), st)
    with open(os.path.join(run, "page.txt"), "w", encoding="utf-8") as f:
        for i, ln in enumerate(st["lines"], 1):
            f.write("%d: %s\n" % (i, ln["text"]))
    print("RUN %s" % run)
    print("%d words, %d lines, %d headings, %d buttons or action links, %d forms" %
          (st["words"], len(st["lines"]), len(st["headings"]), len(st["ctas"]), len(st["forms"])))
    if st["words"] < 60:
        print("WARNING: almost no text. The page may be built with JavaScript or blocked this fetch: open it in a "
              "browser, save the page's HTML, and run read <file> --source <link>.")
    print("Read %s in full next." % os.path.join(run, "page.txt"))
    return 0


# ---------- measuring ----------

def load_checks() -> list:
    return read_json(CHECKS)["checks"]


def line_of(st: dict, word: int) -> int:
    """The 1-based line number holding the word at this position."""
    best = 1
    for i, ln in enumerate(st["lines"], 1):
        if ln["word"] <= word:
            best = i
        else:
            break
    return best


def measure(st: dict) -> dict:
    """Measured facts and the flags they raise, keyed by check id."""
    m = {"facts": {}, "flags": {}}
    facts, flags = m["facts"], m["flags"]
    h1 = [h for h in st["headings"] if h["level"] == 1]
    facts["h1"] = [h["text"] for h in h1]
    headline = h1[0]["text"] if h1 else (st["headings"][0]["text"] if st["headings"] else
                                         (st["lines"][0]["text"] if st["lines"] else ""))
    facts["headline"] = headline
    first_screen = []
    for ln in st["lines"]:
        if ln["word"] >= FIRST_SCREEN_WORDS:
            break
        first_screen.append(ln["text"])
    facts["first_screen"] = first_screen
    if not h1:
        flags["one-headline"] = "No H1 headline on the page."
    elif len(h1) > 1:
        flags["one-headline"] = "%d H1 headlines: %s" % (len(h1), " | ".join(facts["h1"][:4]))
    elif len(headline.split()) > 12:
        flags["one-headline"] = "The headline has %d words: %s" % (len(headline.split()), headline)

    body_ctas = [c for c in st["ctas"] if not c.get("in_nav")]
    texts = []
    for c in body_ctas:
        t = c["text"].strip().lower()
        if t not in texts:
            texts.append(t)
    facts["actions"] = [{"text": c["text"], "line": line_of(st, c["word"]), "word": c["word"]} for c in body_ctas]
    facts["distinct_actions"] = len(texts)
    if len(texts) > 3:
        flags["one-main-action"] = "%d different action texts outside the menu: %s" % (
            len(texts), " | ".join(c["text"] for c in body_ctas[:8]))
    if not body_ctas:
        flags["action-on-first-screen"] = "No button or action link found on the page outside the menu."
    elif body_ctas[0]["word"] > FIRST_SCREEN_WORDS:
        flags["action-on-first-screen"] = "The first action (%s) comes after word %d, below the first screen." % (
            body_ctas[0]["text"], body_ctas[0]["word"])
    generic = sorted({c["text"] for c in st["ctas"] if GENERIC.match(c["text"])})
    if generic:
        flags["button-says-what-happens"] = "Generic button text: %s" % " | ".join(generic)

    facts["forms"] = []
    for i, f in enumerate(st["forms"], 1):
        visible = [x for x in f["fields"] if x["type"] not in ("checkbox", "radio")]
        info = {"form": i, "line": line_of(st, f["word"]), "fields": len(visible),
                "required": sum(1 for x in visible if x["required"]),
                "names": [x["name"] or x["placeholder"] or x["type"] for x in visible],
                "unlabelled": [x["name"] or x["placeholder"] or x["type"] for x in visible if not x["label"]],
                "submit": f["submit"]}
        facts["forms"].append(info)
        search_only = len(visible) == 1 and visible[0]["type"] == "search"
        if info["fields"] > 3 and not search_only:
            flags["few-form-fields"] = "Form %d asks %d fields: %s" % (i, info["fields"], ", ".join(info["names"]))
        if info["fields"] >= 3 and info["required"] == info["fields"]:
            flags["required-only-when-needed"] = "Form %d marks all %d fields required." % (i, info["fields"])
        if info["unlabelled"] and not search_only:
            flags["labels-visible"] = "Form %d has fields with no label: %s" % (i, ", ".join(info["unlabelled"]))

    proof = [{"line": i, "text": ln["text"][:160], "word": ln["word"]}
             for i, ln in enumerate(st["lines"], 1) if PROOF.search(ln["text"])]
    facts["proof"] = proof
    facts["blockquotes"] = st["blockquotes"]
    if not proof and not st["blockquotes"]:
        flags["specific-proof"] = "No customer numbers, reviews, ratings or testimonials found in the text."
        flags["proof-near-the-top"] = "No proof found anywhere on the page."
    elif proof and proof[0]["word"] > FIRST_SCREEN_WORDS * 2:
        flags["proof-near-the-top"] = "The first proof is at line %d (word %d): %s" % (
            proof[0]["line"], proof[0]["word"], proof[0]["text"])

    prices = [{"line": i, "text": ln["text"][:160]} for i, ln in enumerate(st["lines"], 1) if PRICE.search(ln["text"])]
    facts["prices"] = prices
    if not prices:
        flags["price-or-path-to-price"] = "No price, starting price or 'free' anywhere on the page."

    facts["outline"] = ["%s%s (line %d)" % ("  " * (h["level"] - 1), h["text"], line_of(st, h["word"]))
                        for h in st["headings"]]
    vague = [h["text"] for h in st["headings"] if h["text"].strip().lower() in
             ("welcome", "about", "about us", "services", "our services", "features", "home", "introduction")]
    if vague:
        flags["scannable"] = "Headings that say nothing: %s" % " | ".join(vague)
    elif st["words"] > 400 and len(st["headings"]) < 3:
        flags["scannable"] = "%d words with %d headings." % (st["words"], len(st["headings"]))

    facts["links"] = st["links"]
    facts["nav_links"] = st["nav_links"]
    if st["links"] > 40:
        flags["few-exits"] = "%d links on the page (%d in the menu)." % (st["links"], st["nav_links"])

    vp = st["meta"].get("viewport")
    facts["viewport"] = vp
    if not vp:
        flags["mobile-ready"] = "No viewport meta tag: phones may show the desktop layout."
    facts["bytes"] = st["bytes"]
    facts["scripts"] = st["scripts"]
    if st["bytes"] > 1_500_000 or st["scripts"] > 40:
        flags["light-page"] = "%d KB of HTML and %d script tags." % (st["bytes"] // 1024, st["scripts"])
    no_alt = [i["src"] for i in st["images"] if i["alt"] is None]
    facts["images"] = len(st["images"])
    if no_alt:
        flags["images-described"] = "%d of %d images have no alt text." % (len(no_alt), len(st["images"]))
    facts["title"] = st["title"]
    facts["description"] = st["meta"].get("description", "")
    if not facts["description"]:
        flags["search-snippet"] = "No meta description. Title: %s" % (st["title"] or "(none)")
    return m


def cmd_measure(a) -> int:
    st = read_json(os.path.join(a.run, "structure.json"))
    m = measure(st)
    write_json(os.path.join(a.run, "measures.json"), m)
    f = m["facts"]
    print("HEADLINE %s" % (f["headline"] or "(none)"))
    print("FIRST SCREEN: " + " / ".join(f["first_screen"])[:600])
    print("ACTIONS (%d distinct): %s" % (f["distinct_actions"], " | ".join(
        "%s (line %d)" % (x["text"], x["line"]) for x in f["actions"][:12])))
    for fm in f["forms"]:
        print("FORM %d at line %d: %d fields (%s), %d required, submit: %s" % (
            fm["form"], fm["line"], fm["fields"], ", ".join(fm["names"]), fm["required"], " | ".join(fm["submit"])))
    print("PROOF: %s" % (" | ".join("line %d" % p["line"] for p in f["proof"][:10]) or "none found"))
    print("PRICES: %s" % (" | ".join("line %d" % p["line"] for p in f["prices"][:10]) or "none found"))
    print("OUTLINE:")
    for o in f["outline"][:40]:
        print("  " + o)
    print("FLAGS (%d), each to answer in a finding or dismiss with a reason:" % len(m["flags"]))
    for k, v in m["flags"].items():
        print("  FLAG %s: %s" % (k, v))
    return 0


# ---------- the report ----------

def squash(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub("[‐-―−]", "-", text)
    return " ".join(text.lower().split())


NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set:
    text = re.sub(r"<<NEED:.*?>>", " ", text or "", flags=re.S)
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(text)}


def check_findings(run: str, doc: dict) -> list:
    """Problems with a findings file; empty when it passes."""
    problems = []
    checks = {c["id"]: c for c in load_checks()}
    lines = []
    with open(os.path.join(run, "page.txt"), encoding="utf-8") as f:
        for ln in f:
            num, _, text = ln.partition(": ")
            lines.append(text.rstrip("\n"))
    m = read_json(os.path.join(run, "measures.json")) if os.path.exists(os.path.join(run, "measures.json")) else None
    if m is None:
        return ["run measure first"]
    page_all = squash(" ".join(lines))
    known_numbers = numbers_in(" ".join(lines)) | numbers_in(json.dumps(m["facts"]))
    try:
        data = B.load(B.resolve(doc.get("business")))
        known_numbers |= numbers_in(" ".join(str(v) for v in data.values()))
    except B.BusinessError:
        pass

    findings = doc.get("findings") or []
    if not 3 <= len(findings) <= 12:
        problems.append("give 3 to 12 findings (got %d)" % len(findings))
    answered = set()
    prev = None
    for i, fd in enumerate(findings, 1):
        tag = "finding %d" % i
        cid = fd.get("check")
        if cid not in checks and cid != "other":
            problems.append("%s: unknown check %r (see `checks`, or use \"other\" with an area)" % (tag, cid))
        answered.add(cid)
        imp, eff = fd.get("impact"), fd.get("effort")
        if imp not in (1, 2, 3) or eff not in (1, 2, 3):
            problems.append("%s: impact and effort must each be 1, 2 or 3" % tag)
            continue
        if cid in checks and (imp, eff) != (checks[cid]["impact"], checks[cid]["effort"]) and not fd.get("why_rated"):
            problems.append("%s: rated impact %d effort %d, the checklist says %d and %d; give why_rated" % (
                tag, imp, eff, checks[cid]["impact"], checks[cid]["effort"]))
        key = (-imp, eff)
        if prev is not None and key < prev:
            problems.append("%s is out of order: what to change first means highest impact, then least effort" % tag)
        prev = key
        ev = fd.get("evidence") or {}
        if "quote" in ev:
            n = ev.get("line")
            q = squash(ev["quote"])
            if not q:
                problems.append("%s: empty quote" % tag)
            elif isinstance(n, int) and 1 <= n <= len(lines):
                if q not in squash(lines[n - 1]):
                    problems.append("%s: the quote is not on line %d" % (tag, n))
            elif q not in page_all:
                problems.append("%s: the quote is not on the page" % tag)
        elif "measure" in ev:
            if ev["measure"] not in m["flags"] and ev["measure"] not in m["facts"]:
                problems.append("%s: no measure named %r" % (tag, ev["measure"]))
        elif "absent" in ev:
            if not str(ev["absent"]).strip():
                problems.append("%s: say what is absent" % tag)
        else:
            problems.append("%s: needs evidence: a quote with its line, a measure, or what is absent" % tag)
        if not str(fd.get("change", "")).strip():
            problems.append("%s: say the change" % tag)
        if not str(fd.get("why", "")).strip():
            problems.append("%s: say why in one line" % tag)
        extra = numbers_in(fd.get("source", {}).get("quote", "")) if isinstance(fd.get("source"), dict) else set()
        for field in ("change", "after"):
            invented = numbers_in(fd.get(field, "")) - known_numbers - extra
            if invented:
                problems.append("%s: %s has numbers not on the page, the business file or a source: %s (put a "
                                "missing fact inside <<NEED: ...>>)" % (tag, field, ", ".join(sorted(invented))))
    dismissed = {d.get("check"): d.get("reason", "") for d in doc.get("dismissed", [])}
    for flag in m["flags"]:
        if flag in answered:
            continue
        if flag not in dismissed:
            problems.append("measured flag %s is neither a finding nor dismissed with a reason" % flag)
        elif not str(dismissed[flag]).strip():
            problems.append("dismissed flag %s needs a reason" % flag)
    return problems


def render_report(run: str, doc: dict) -> str:
    st = read_json(os.path.join(run, "structure.json"))
    m = read_json(os.path.join(run, "measures.json"))
    checks = {c["id"]: c for c in load_checks()}
    out = ["# Page check: %s" % (doc.get("page") or st.get("source") or "page"), ""]
    if st.get("source"):
        out += ["Page: %s  " % st["source"]]
    out += ["Checked: %s" % os.path.basename(run), ""]
    if doc.get("summary"):
        out += [doc["summary"], ""]
    out += ["## Change these first", ""]
    for i, fd in enumerate(doc["findings"], 1):
        c = checks.get(fd["check"], {})
        out.append("### %d. %s" % (i, fd.get("title") or c.get("what") or fd["check"]))
        out.append("Impact %s, effort %s (%s)  " % (["", "low", "medium", "high"][fd["impact"]],
                                                   ["", "an edit", "moving parts", "new material"][fd["effort"]],
                                                   c.get("area", fd.get("area", ""))))
        ev = fd["evidence"]
        if "quote" in ev:
            out.append("Now: \"%s\"%s  " % (ev["quote"], " (line %d)" % ev["line"] if ev.get("line") else ""))
        elif "measure" in ev:
            out.append("Measured: %s  " % m["flags"].get(ev["measure"], ev["measure"]))
        else:
            out.append("Missing: %s  " % ev["absent"])
        out.append("Change: %s  " % fd["change"])
        if fd.get("after"):
            out.append("New text: \"%s\"  " % fd["after"])
        out += ["Why: %s" % fd["why"], ""]
    if doc.get("dismissed"):
        out += ["## Measured but left alone", ""]
        for d in doc["dismissed"]:
            out.append("- %s: %s" % (d["check"], d["reason"]))
        out.append("")
    f = m["facts"]
    out += ["## What was measured", "",
            "- Headline: %s" % (f["headline"] or "none"),
            "- Actions outside the menu: %d distinct (%s)" % (f["distinct_actions"],
                                                              " | ".join(x["text"] for x in f["actions"][:8])),
            "- Forms: %s" % ("; ".join("%d fields (%s)" % (x["fields"], ", ".join(x["names"])) for x in f["forms"])
                             or "none"),
            "- Proof lines: %d; prices or 'free': %d; links: %d; images: %d" % (
                len(f["proof"]), len(f["prices"]), f["links"], f["images"]),
            "", "For line-by-line rewrites of the words, run marketing-psychology on the same page.", ""]
    return "\n".join(out)


def cmd_report(a) -> int:
    doc = read_json(a.findings)
    problems = check_findings(a.run, doc)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    path = os.path.join(a.run, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(render_report(a.run, doc))
    write_json(os.path.join(a.run, "findings.json"), doc)
    print("PASS %s" % path)
    return 0


def cmd_checks(a) -> int:
    for c in load_checks():
        print("%-28s %-10s impact %d effort %d  %s" % (c["id"], c["area"], c["impact"], c["effort"], c["what"]))
    return 0


def cmd_show(a) -> int:
    for c in load_checks():
        if c["id"] == a.id:
            print(json.dumps(c, indent=1, ensure_ascii=False))
            return 0
    print("ERROR: no check %r" % a.id, file=sys.stderr)
    return 2


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Why a page does not convert, and what to change first.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("read"); s.add_argument("page"); s.add_argument("--business"); s.add_argument("--source")
    s.set_defaults(fn=cmd_read)
    s = sub.add_parser("measure"); s.add_argument("run"); s.set_defaults(fn=cmd_measure)
    s = sub.add_parser("report"); s.add_argument("run"); s.add_argument("--findings", required=True)
    s.set_defaults(fn=cmd_report)
    sub.add_parser("checks").set_defaults(fn=cmd_checks)
    s = sub.add_parser("show"); s.add_argument("id"); s.set_defaults(fn=cmd_show)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (PCError, B.BusinessError, OSError, ValueError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
