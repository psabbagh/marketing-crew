#!/usr/bin/env python3
"""lead-magnets: plan or improve a free guide given for an email.

    python3 lm.py rubric                              # the 7 criteria
    python3 lm.py page <link | file> [--source <link>] # read an opt-in or guide page: promise, form, contents
    python3 lm.py score ideas.json                    # rank candidate guides; every 2 needs evidence
    python3 lm.py numbers --visitors 1200 --signups 60 [--buyers 3] [--target 200]
    python3 lm.py check plan.json [--page <RUN folder>] # the plan, before it is written up

`page` reuses marketing-psychology's page reader (scripts/pc.py, an identical copy). `score` refuses a 2 with no
evidence and ranks by total. `numbers` gives the opt-in rate and what a target needs at today's
rate, from the owner's own counts only. `check` refuses a plan with a missing part, an opt-in form
of more than two fields without a reason, an outline that does not cover what the title promises,
or a number that is not in the business file, the owner's numbers, the page or <<NEED: ...>>.
Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import business as B  # noqa: E402
import pc  # noqa: E402

RUBRIC = os.path.join(os.path.dirname(HERE), "data", "rubric.json")
PLAN_PARTS = ["magnet", "opt_in", "delivery", "bridge", "follow_up", "measure"]


class LMError(Exception):
    pass


def rubric() -> dict:
    with open(RUBRIC, encoding="utf-8") as f:
        return json.load(f)


def cmd_rubric(a) -> int:
    r = rubric()
    for c in r["criteria"]:
        print("%-16s %s\n  2: %s\n  0: %s" % (c["id"], c["name"], c["two"], c["zero"]))
    print("Formats: " + ", ".join(r["formats"]))
    return 0


def cmd_page(a) -> int:
    ns = argparse.Namespace(page=a.page, business=a.business, source=a.source, subfolder="lead-magnets")
    rc = pc.cmd_read(ns)
    if rc:
        return rc
    run = pc.LAST_RUN
    st = pc.read_json(os.path.join(run, "structure.json"))
    m = pc.measure(st)
    pc.write_json(os.path.join(run, "measures.json"), m)
    f = m["facts"]
    text = " ".join(ln["text"] for ln in st["lines"])
    minutes = max(1, round(st["words"] / 230))
    print("PROMISE (headline): %s" % (f["headline"] or "(none)"))
    print("TITLE: %s" % (f["title"] or "(none)"))
    print("FIRST SCREEN: " + " / ".join(f["first_screen"])[:500])
    for fm in f["forms"]:
        print("OPT-IN FORM at line %d: %d fields (%s), button: %s" % (
            fm["line"], fm["fields"], ", ".join(fm["names"]), " | ".join(fm["submit"]) or "(none)"))
    if not f["forms"]:
        print("OPT-IN FORM: none on this page")
    print("CONTENTS (%d words, about %d minutes to read):" % (st["words"], minutes))
    for o in f["outline"][:40]:
        print("  " + o)
    said = {
        "what you get": bool(re.search(r"\b(you'll get|you will get|inside|includes|you get|i'll send|we'll send)\b", text, re.I)),
        "how it arrives": bool(re.search(r"\b(email|inbox|download|instantly|right away|pdf)\b", text, re.I)),
        "how often you email": bool(re.search(r"\b(weekly|every week|once a week|monthly|unsubscribe|no spam)\b", text, re.I)),
        "a next step to the paid offer": bool(f["actions"]),
    }
    print("SAYS: " + "; ".join("%s %s" % (k, "yes" if v else "NOT FOUND") for k, v in said.items()))
    print("RUN %s" % run)
    return 0


def cmd_score(a) -> int:
    with open(a.ideas, encoding="utf-8") as f:
        doc = json.load(f)
    ids = [c["id"] for c in rubric()["criteria"]]
    problems, ranked = [], []
    for i, idea in enumerate(doc.get("ideas") or [], 1):
        title = idea.get("title") or "idea %d" % i
        scores = idea.get("scores") or {}
        total = 0
        for cid in ids:
            s = scores.get(cid)
            if not isinstance(s, dict) or s.get("score") not in (0, 1, 2):
                problems.append("%s: give %s a score of 0, 1 or 2" % (title, cid))
                continue
            if s["score"] == 2 and not str(s.get("evidence", "")).strip():
                problems.append("%s: a 2 on %s needs evidence (the business file, the page, the owner's words)" % (title, cid))
            total += s["score"]
        if not str(idea.get("format", "")).strip():
            problems.append("%s: name the format" % title)
        ranked.append((total, title, idea))
    if not ranked:
        problems.append("no ideas: give at least two to compare")
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    ranked.sort(key=lambda t: -t[0])
    for total, title, idea in ranked:
        low = [cid for cid in ids if idea["scores"][cid]["score"] == 0]
        print("%2d/%d  %s (%s)%s" % (total, 2 * len(ids), title, idea["format"],
                                    "  weak on: " + ", ".join(low) if low else ""))
    return 0


def rate(n, d):
    return (n / d) if d else None


def cmd_numbers(a) -> int:
    v, s = float(a.visitors), float(a.signups)
    if s > v:
        raise LMError("more signups than visitors")
    r = rate(s, v)
    print("Opt-in rate: %.1f%% (%g of %g visitors gave an email)" % (r * 100, s, v))
    if a.buyers is not None:
        b = float(a.buyers)
        print("Signups who bought: %.1f%% (%g of %g)" % (rate(b, s) * 100 if s else 0, b, s))
    if a.target is not None:
        t = float(a.target)
        need = t / r if r else float("inf")
        print("For %g signups a month at today's rate: %s visitors a month (%s more than now)." % (
            t, "{:,.0f}".format(need), "{:,.0f}".format(max(0, need - v))))
        for better in (r * 1.5, r * 2):
            print("  At %.1f%%: %s visitors." % (better * 100, "{:,.0f}".format(t / better)))
    return 0


NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set:
    text = re.sub(r"<<NEED:.*?>>", " ", text or "", flags=re.S)
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(text)}


def words(text: str) -> set:
    stop = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "with", "your", "you", "how", "what",
            "is", "it", "that", "this", "my", "own", "from", "by", "at", "be", "can", "get", "now", "new", "into"}
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in stop and len(w) > 2}


def check_plan(doc: dict, page_run: str | None) -> list:
    problems = []
    for part in PLAN_PARTS:
        if not doc.get(part):
            problems.append("missing part: %s" % part)
    if problems:
        return problems
    mg, oi = doc["magnet"], doc["opt_in"]
    for k in ("title", "problem", "format", "minutes", "outline"):
        if not mg.get(k):
            problems.append("magnet.%s is missing" % k)
    outline = mg.get("outline") or []
    if len(outline) < 3:
        problems.append("magnet.outline: give at least 3 parts, each with what the reader gets")
    try:
        if float(mg.get("minutes", 0)) > 30:
            problems.append("magnet.minutes over 30: a lead magnet gives a result in one sitting")
    except (TypeError, ValueError):
        problems.append("magnet.minutes must be a number")
    promised = words(mg.get("title", "") + " " + str(oi.get("headline", "")))
    covered = words(" ".join(json.dumps(x) for x in outline))
    left = sorted(promised - covered - words(mg.get("problem", "")))
    if len(left) > max(2, len(promised) // 2):
        problems.append("the outline does not cover what the title and headline promise: %s" % ", ".join(left))
    fields = oi.get("fields") or []
    if not fields:
        problems.append("opt_in.fields: list the form fields")
    elif len(fields) > 2 and not str(oi.get("why_fields", "")).strip():
        problems.append("opt_in asks %d fields; keep it to email (and a first name) or give why_fields" % len(fields))
    for k in ("headline", "button", "reassurance"):
        if not str(oi.get(k, "")).strip():
            problems.append("opt_in.%s is missing" % k)
    if re.match(r"^\s*(submit|send|sign up|subscribe)\s*$", str(oi.get("button", "")), re.I):
        problems.append("opt_in.button is generic; say what they get (\"Send me the checklist\")")
    if not str(doc["bridge"].get("next_step", "") if isinstance(doc["bridge"], dict) else doc["bridge"]).strip():
        problems.append("bridge.next_step: say how the guide leads to the paid offer")
    measure = doc["measure"]
    if not isinstance(measure, list) or not all(isinstance(x, dict) and x.get("metric") for x in measure):
        problems.append("measure: a list of {metric, now, target}; 'now' may be 'unknown'")
    known = set()
    try:
        data = B.load(B.resolve(doc.get("business")))
        known |= numbers_in(" ".join(str(v) for v in data.values()))
    except B.BusinessError:
        pass
    known |= numbers_in(json.dumps(doc.get("owner_numbers", {})))
    if page_run:
        with open(os.path.join(page_run, "page.txt"), encoding="utf-8") as f:
            known |= numbers_in(f.read())
    known |= numbers_in(str(mg.get("minutes", "")))
    known |= {str(i) for i in range(0, 11)}
    copy = json.dumps({k: doc[k] for k in ("magnet", "opt_in", "bridge")}, ensure_ascii=False)
    invented = sorted(numbers_in(copy) - known)
    if invented:
        problems.append("numbers not in the business file, owner_numbers or the page: %s (use <<NEED: ...>>)" %
                        ", ".join(invented))
    return problems


def render_plan(doc: dict) -> str:
    mg, oi = doc["magnet"], doc["opt_in"]
    L = ["# Lead magnet: %s" % mg["title"], ""]
    if doc.get("summary"):
        L += [doc["summary"], ""]
    if doc.get("now"):
        L += ["## What is there now", "", doc["now"], ""]
    L += ["## The guide", "", "- Problem it solves: %s" % mg["problem"], "- Format: %s, about %s minutes" % (
        mg["format"], mg["minutes"]), "", "Inside:"]
    for x in mg["outline"]:
        L.append("- %s" % (x if isinstance(x, str) else "%s: %s" % (x.get("part"), x.get("gives"))))
    L += ["", "## The opt-in", "", "- Headline: %s" % oi["headline"]]
    if oi.get("subhead"):
        L.append("- Under it: %s" % oi["subhead"])
    L += ["- Fields: %s" % ", ".join(oi["fields"]), "- Button: %s" % oi["button"],
          "- By the form: %s" % oi["reassurance"], ""]
    d = doc["delivery"]
    L += ["## Delivery", "", d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), ""]
    b = doc["bridge"]
    L += ["## From the guide to the offer", "", b["next_step"] if isinstance(b, dict) else b, ""]
    fu = doc["follow_up"]
    L += ["## Follow-up emails", "", fu if isinstance(fu, str) else json.dumps(fu, ensure_ascii=False),
          "", "Write them with the emails skill.", ""]
    L += ["## Numbers to watch", "", "| Number | Now | Target |", "|---|---|---|"]
    for x in doc["measure"]:
        L.append("| %s | %s | %s |" % (x["metric"], x.get("now", "unknown"), x.get("target", "")))
    L.append("")
    if doc.get("promotion"):
        L += ["## Where people find it", ""] + ["- %s" % p for p in doc["promotion"]] + [""]
    return "\n".join(L)


def cmd_check(a) -> int:
    with open(a.plan, encoding="utf-8") as f:
        doc = json.load(f)
    problems = check_plan(doc, a.page)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    out = os.path.join(os.path.dirname(os.path.abspath(a.plan)), "lead-magnet.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(render_plan(doc))
    print("PASS %s" % out)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Plan or improve a free guide given for an email.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("rubric").set_defaults(fn=cmd_rubric)
    s = sub.add_parser("page"); s.add_argument("page"); s.add_argument("--source"); s.add_argument("--business")
    s.set_defaults(fn=cmd_page)
    s = sub.add_parser("score"); s.add_argument("ideas"); s.set_defaults(fn=cmd_score)
    s = sub.add_parser("numbers"); s.add_argument("--visitors", required=True); s.add_argument("--signups", required=True)
    s.add_argument("--buyers"); s.add_argument("--target"); s.set_defaults(fn=cmd_numbers)
    s = sub.add_parser("check"); s.add_argument("plan"); s.add_argument("--page"); s.set_defaults(fn=cmd_check)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (LMError, B.BusinessError, OSError, ValueError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
