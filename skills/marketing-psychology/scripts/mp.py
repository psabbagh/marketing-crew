#!/usr/bin/env python3
"""marketing-psychology: points a library of buyer-psychology principles at an offer or landing page.

Python 3.9+, standard library only. The only network use is `read <url>`, which has a stated fallback.

    principles [--group G]             list the principles (data/principles.json)
    show ID                            one principle in full
    read SOURCE [--name N] [--source URL]
                                       a link, an HTML or text file, or - for stdin; saves the page's text
                                       as numbered lines in a run folder and prints its path
    scan RUN                           which principles the page seems to use already (hints to check)
    context BUSINESS [--run RUN]       competitor prices, free plans and guarantees from the newest
                                       ~/offer-library run for that business, if there is one
    report RUN --markup MARKUP.json    check the markup against the page and the library, then write
                                       report.md, most important change first

Run folders: $MARKETING_PSYCHOLOGY_DIR (default ~/marketing-psychology)/<name>/<date>/
The offer library: $OFFER_LIBRARY (default ~/offer-library), written by the offer skill.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sys
import unicodedata
import urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "principles.json")
IMPACT = {"high": 3, "medium": 2, "low": 1}
RUN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(-\d+)?$")


class MPError(Exception):
    pass


# ---------------------------------------------------------------- basics

def principles() -> list:
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)["principles"]


def by_id() -> dict:
    return {p["id"]: p for p in principles()}


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    text = re.sub(r"^https?://(www\.)?", "", text)
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")
    if not slug:
        raise MPError("cannot make a folder name from %r" % text)
    return slug


def squash(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.lower().split())


def home() -> str:
    return os.path.abspath(os.path.expanduser(os.environ.get("MARKETING_PSYCHOLOGY_DIR") or "~/marketing-psychology"))


def read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


# ---------------------------------------------------------------- reading a page

class TextOf(HTMLParser):
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header", "footer",
             "br", "tr", "td", "th", "button", "a", "label", "blockquote", "figcaption", "summary", "dt", "dd"}
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")
        if tag == "img":
            alt = dict(attrs).get("alt")
            if alt and not self.skip:
                self.out.append("\n[image: %s]\n" % alt)

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def text_lines(raw: str) -> list:
    if re.search(r"<\s*(html|body|div|p|h1|section)\b", raw, re.I):
        p = TextOf()
        p.feed(raw)
        raw = "".join(p.out)
    lines = []
    for line in raw.splitlines():
        line = " ".join(html.unescape(line).split())
        if line:
            lines.append(line)
    return lines


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; page-reader/1.0)",
                                               "Accept": "text/html,text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            charset = r.headers.get_content_charset() or "utf-8"
            return r.read(3_000_000).decode(charset, "replace")
    except Exception as e:  # urllib raises many kinds; all mean the same here
        raise MPError("could not fetch %s (%s). Fetch the page with your own web tool, save its text, and run: "
                      "mp.py read page.txt --source %s" % (url, e, url))


def new_run(name: str) -> str:
    base = os.path.join(home(), slugify(name))
    os.makedirs(base, exist_ok=True)
    today, i = datetime.date.today().isoformat(), 1
    run = today
    while os.path.exists(os.path.join(base, run)):
        i += 1
        run = "%s-%d" % (today, i)
    os.makedirs(os.path.join(base, run))
    return os.path.join(base, run)


def cmd_read(a) -> None:
    src = a.source_arg
    if re.match(r"^https?://", src):
        raw, origin = fetch(src), src
    elif src == "-":
        raw, origin = sys.stdin.read(), a.source or "pasted text"
    else:
        with open(os.path.expanduser(src), encoding="utf-8", errors="replace") as f:
            raw = f.read()
        origin = a.source or os.path.abspath(src)
    lines = text_lines(raw)
    if len(" ".join(lines).split()) < 30:
        raise MPError("only %d words of text came out of %s; the page may need JavaScript. Copy its text from a "
                      "browser and run: mp.py read page.txt --source <link>" % (len(" ".join(lines).split()), origin))
    run = new_run(a.name or (origin if origin != "pasted text" else "pasted-offer"))
    write_json(os.path.join(run, "page.json"), {"source": origin, "read": datetime.date.today().isoformat(),
                                                 "lines": lines})
    with open(os.path.join(run, "page.txt"), "w", encoding="utf-8") as f:
        f.write("".join("%d: %s\n" % (i, l) for i, l in enumerate(lines, 1)))
    print("Read %d lines (%d words) from %s" % (len(lines), len(" ".join(lines).split()), origin))
    print("RUN %s" % run)
    print("Numbered text: %s" % os.path.join(run, "page.txt"))


def page_of(run: str) -> dict:
    path = os.path.join(os.path.expanduser(run), "page.json")
    if not os.path.exists(path):
        raise MPError("no page.json in %s; start with: mp.py read <link or file>" % run)
    return read_json(path)


# ---------------------------------------------------------------- scan

def scan(lines: list) -> dict:
    hits = {}
    for p in principles():
        found = []
        for i, line in enumerate(lines, 1):
            low = " %s " % squash(line)
            for s in p["signals"]:
                if s.lower() in low:
                    found.append({"line": i, "signal": s.strip(), "text": line[:140]})
                    break
        if found:
            hits[p["id"]] = found
    return hits


def cmd_scan(a) -> None:
    page = page_of(a.run)
    hits = scan(page["lines"])
    write_json(os.path.join(os.path.expanduser(a.run), "scan.json"), hits)
    lib = by_id()
    print("Hints: %d of %d principles have a matching word on the page. Check each before calling it used;"
          " a word match is not proof.\n" % (len(hits), len(lib)))
    for pid, found in sorted(hits.items(), key=lambda kv: -len(kv[1])):
        print("%s (%s): %s" % (lib[pid]["name"], pid, "; ".join("line %d \"%s\"" % (h["line"], h["signal"])
                                                              for h in found[:4])))
    quiet = [p["id"] for p in principles() if p["id"] not in hits and p["signals"]]
    print("\nNo matching words for: " + ", ".join(quiet))


# ---------------------------------------------------------------- the offer library

def offer_library() -> str:
    return os.path.abspath(os.path.expanduser(os.environ.get("OFFER_LIBRARY") or "~/offer-library"))


def newest_offer_run(business: str):
    d = os.path.join(offer_library(), slugify(business))
    if not os.path.isdir(d):
        return None
    runs = sorted((n for n in os.listdir(d) if RUN_RE.match(n) and os.path.exists(os.path.join(d, n, "table.json"))),
                  key=lambda n: (n[:10], int(n[11:]) if len(n) > 10 else 0))
    return os.path.join(d, runs[-1]) if runs else None


def context(business: str) -> dict | None:
    run = newest_offer_run(business)
    if not run:
        return None
    table = read_json(os.path.join(run, "table.json"))
    rows = table.get("rows", [])
    comp = [r for r in rows if r.get("competitor") != "you"]
    priced = [r for r in comp if r.get("status") == "checked" and r.get("amount") is not None]
    own = [r for r in rows if r.get("competitor") == "you" and r.get("amount") is not None]
    by_period = {}
    for r in priced:
        by_period.setdefault((r.get("currency") or "", r.get("period") or "one-off"), []).append(r)
    return {
        "run": run,
        "date": table.get("date") or os.path.basename(run),
        "competitors": len({r["competitor"] for r in comp}),
        "own_prices": [{"service": r.get("service"), "price": r.get("price_text"), "amount": r["amount"],
                        "currency": r.get("currency"), "period": r.get("period")} for r in own],
        "prices": [{"competitor": r.get("name") or r["competitor"], "service": r.get("service"),
                    "price": r.get("price_text"), "amount": r["amount"], "currency": r.get("currency"),
                    "period": r.get("period") or "one-off", "source": r.get("source_url")}
                   for r in sorted(priced, key=lambda r: -r["amount"])],
        "highest_by_period": {"%s %s" % k: max(v, key=lambda r: r["amount"])["price_text"] for k, v in by_period.items()},
        "free_plans": sorted({r.get("name") or r["competitor"] for r in comp if r.get("amount") == 0.0}),
        "guarantees": sorted({"%s: %s" % (r.get("name") or r["competitor"], r["guarantee"]) for r in comp if r.get("guarantee")}),
    }


def cmd_context(a) -> None:
    c = context(a.business)
    if c is None:
        print("No offer-library run for %r in %s. Working without it: anchoring uses the buyer's cost of the "
              "problem or a done-for-you price the owner confirms, never invented competitor prices." %
              (a.business, offer_library()))
        return
    if a.run:
        write_json(os.path.join(os.path.expanduser(a.run), "context.json"), c)
    print("From the offer library (%s, %d competitors): %s" % (c["date"], c["competitors"], c["run"]))
    if c["own_prices"]:
        print("Your prices: " + "; ".join("%s %s" % (p["service"], p["price"]) for p in c["own_prices"]))
    print("Published competitor prices, highest first (checked word for word by the offer skill):")
    for p in c["prices"][:12]:
        print("- %s, %s: %s (%s)" % (p["competitor"], p["service"], p["price"], p["source"] or "no link"))
    if c["highest_by_period"]:
        print("Highest per currency and period (candidate anchors): " +
              "; ".join("%s: %s" % kv for kv in c["highest_by_period"].items()))
    print("Free plans or trials: %s" % (", ".join(c["free_plans"]) or "none"))
    print("Guarantees: %s" % ("; ".join(c["guarantees"]) or "none"))


# ---------------------------------------------------------------- report

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
NEED_RE = re.compile(r"<<NEED:.*?>>", re.S)


def numbers_in(text: str) -> set:
    return {n.replace(",", "") for n in NUMBER_RE.findall(text)}


def check_markup(markup: dict, lines: list, context_text: str = "") -> list:
    lib = by_id()
    text = squash(" ".join(lines))
    known = numbers_in(" ".join(lines) + " " + context_text)
    problems = []
    used = markup.get("used") or []
    findings = markup.get("findings") or []
    for i, u in enumerate(used, 1):
        if u.get("principle") not in lib:
            problems.append("used #%d: unknown principle %r" % (i, u.get("principle")))
        q = u.get("quote", "")
        if not q.strip() or squash(q) not in text:
            problems.append("used #%d (%s): the quote is not on the page word for word: %r" % (i, u.get("principle"), q[:80]))
    if not findings:
        problems.append("no findings: every page gets at least one change")
    last = 4
    for i, f in enumerate(findings, 1):
        where = "finding #%d (%s)" % (i, f.get("principle"))
        if f.get("principle") not in lib:
            problems.append("%s: unknown principle" % where)
        imp = IMPACT.get(f.get("impact"))
        if imp is None:
            problems.append("%s: impact must be high, medium or low" % where)
        elif imp > last:
            problems.append("%s: listed after a less important finding; order findings most important first" % where)
        else:
            last = imp
        before, after = f.get("before", "") or "", f.get("after", "") or ""
        if not after.strip():
            problems.append("%s: no rewrite; give the exact new line" % where)
        elif squash(after) == squash(before):
            problems.append("%s: the rewrite is the same as the original" % where)
        if before.strip() and squash(before) not in text:
            problems.append("%s: the original line is not on the page word for word: %r" % (where, before[:80]))
        if not before.strip() and not f.get("place"):
            problems.append("%s: a new line needs 'place' (where it goes on the page)" % where)
        if not (f.get("why") or "").strip():
            problems.append("%s: say why, in one line" % where)
        src = f.get("source") or {}
        if src and not (str(src.get("url", "")).strip() and str(src.get("quote", "")).strip()):
            problems.append("%s: a source needs both 'url' and 'quote' (the words on that page)" % where)
        allowed = known | numbers_in(str(src.get("quote", "")))
        new = sorted(numbers_in(NEED_RE.sub("", after)) - allowed)
        if new:
            problems.append("%s: the rewrite has numbers that are not on the page, in the offer library or in a "
                            "source quote: %s. Use the owner's real figure with a 'source', or write <<NEED: ...>>"
                            % (where, ", ".join(new)))
    return problems


def render(markup: dict, page: dict) -> str:
    lib = by_id()
    used_ids = {u["principle"] for u in markup.get("used", [])}
    found_ids = {f["principle"] for f in markup["findings"]}
    out = ["# Buyer-psychology markup: %s" % (markup.get("page") or page["source"]), "",
           "Source: %s (read %s). %d of %d principles already used, %d changes suggested." %
           (page["source"], page["read"], len(used_ids), len(lib), len(markup["findings"])), ""]
    out += ["## What to change, most important first", ""]
    for i, f in enumerate(markup["findings"], 1):
        p = lib[f["principle"]]
        tag = "improves" if f["principle"] in used_ids else "adds"
        out.append("### %d. %s (%s, %s impact)" % (i, p["name"], tag, f["impact"]))
        out.append("")
        if f.get("before"):
            out.append("- Now%s: \"%s\"" % (" (line %s)" % f["line"] if f.get("line") else "", f["before"]))
        else:
            out.append("- New line, %s" % f["place"])
        out.append("- Write: \"%s\"" % f["after"])
        out.append("- Why: %s" % f["why"])
        if f.get("source"):
            out.append("- Source: %s (\"%s\")" % (f["source"]["url"], f["source"]["quote"]))
        out.append("")
    out += ["## What it already uses", ""]
    for u in markup.get("used", []):
        out.append("- %s: \"%s\"%s" % (lib[u["principle"]]["name"], u["quote"],
                                       " (line %s)" % u["line"] if u.get("line") else ""))
    if not markup.get("used"):
        out.append("- None found.")
    rest = [p["name"] for p in principles() if p["id"] not in used_ids | found_ids]
    out += ["", "## Not used and not suggested (%d)" % len(rest), "", ", ".join(rest), ""]
    return "\n".join(out)


def cmd_report(a) -> int:
    page = page_of(a.run)
    markup = read_json(a.markup)
    ctx_path = os.path.join(os.path.expanduser(a.run), "context.json")
    ctx = json.dumps(read_json(ctx_path), ensure_ascii=False) if os.path.exists(ctx_path) else ""
    problems = check_markup(markup, page["lines"], ctx)
    if problems:
        print("FAIL: fix the markup and run report again")
        for p in problems:
            print("- " + p)
        return 1
    path = os.path.join(os.path.expanduser(a.run), "report.md")
    write_json(os.path.join(os.path.expanduser(a.run), "markup.json"), markup)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(markup, page))
    print("PASS %d changes, %d principles already used" % (len(markup["findings"]), len(markup.get("used", []))))
    print("REPORT %s" % path)
    return 0


# ---------------------------------------------------------------- listing

def cmd_principles(a) -> None:
    ps = [p for p in principles() if not a.group or p["group"] == a.group]
    print("%d principles%s" % (len(ps), " in " + a.group if a.group else ""))
    for p in ps:
        print("- %s [%s] %s: %s" % (p["id"], p["group"], p["name"], p["use"]))


def cmd_show(a) -> None:
    p = by_id().get(a.id)
    if not p:
        raise MPError("no principle %r; list them with: mp.py principles" % a.id)
    print("%s (%s, %s)\nWhat: %s\nUse: %s\nSignals: %s" % (p["name"], p["id"], p["group"], p["what"], p["use"],
                                                           ", ".join(p["signals"]) or "-"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Point buyer-psychology principles at an offer or landing page.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("principles").add_argument("--group")
    sub.add_parser("show").add_argument("id")
    r = sub.add_parser("read"); r.add_argument("source_arg"); r.add_argument("--name"); r.add_argument("--source")
    sub.add_parser("scan").add_argument("run")
    c = sub.add_parser("context"); c.add_argument("business"); c.add_argument("--run")
    r = sub.add_parser("report"); r.add_argument("run"); r.add_argument("--markup", required=True)
    a = ap.parse_args(argv)
    try:
        rc = globals()["cmd_" + a.cmd](a)
    except (MPError, OSError, ValueError) as e:
        print("marketing-psychology: %s" % e, file=sys.stderr)
        return 2
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
