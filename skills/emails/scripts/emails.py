#!/usr/bin/env python3
"""emails: check a welcome or follow-up email sequence before it goes into the email tool.

    python3 emails.py check sequence.json      # FAIL with every problem, or PASS and write the files
    python3 emails.py example                  # a filled-in sequence.json with invented content

`check` refuses a sequence with fewer than 3 or more than 10 emails, days out of order, an email
with no single job, more than one link to click (an unsubscribe or reply line does not count), a
subject over 60 characters, a fake "Re:" or "Fwd:", a subject in capitals, a merge tag that is not
declared, a number that is not in the business file, the sequence's facts or <<NEED: ...>>, a
first email that does not deliver what the signup promised, and the strong tells of machine writing
found by scripts/tells.py (an identical copy of humanize's). On PASS it writes sequence.md to read
and sequence.csv to paste into the email tool. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import business as B  # noqa: E402
import tells as T  # noqa: E402

SUBJECT_MAX = 60
SUBJECT_SOFT = 45
PREVIEW_MAX = 110
URL = re.compile(r"https?://[^\s)>\]\"']+")
MERGE = re.compile(r"\{\{?\s*([a-z_][a-z0-9_]*)\s*\}?\}")
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
NOT_A_CTA = re.compile(r"unsubscribe|preferences|manage|privacy|mailto:", re.I)


class EmailError(Exception):
    pass


def numbers_in(text: str) -> set:
    text = re.sub(r"<<NEED:.*?>>", " ", text or "", flags=re.S)
    text = MERGE.sub(" ", text)
    text = URL.sub(" ", text)
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(text)}


def sentences(text: str) -> list:
    text = URL.sub("LINK", text)
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", URL.sub(" ", text)))


def tells_in(text: str) -> list:
    """(strength, key, match, hint, sentence) for every tell in the text."""
    out = []
    sents = sentences(text)
    for s in sents:
        for h in T.find_phrases(s):
            out.append((h["strength"], h["key"], h["match"], h["hint"], s))
    for i, hs in T.find_shapes(sents, informal=True).items():
        for h in hs:
            out.append((h["strength"], h["key"], h["match"], h["hint"], sents[i]))
    for _, h in T.find_raw(text):
        out.append((h["strength"], h["key"], h["match"], h["hint"], ""))
    return out


def check(doc: dict) -> tuple:
    """(problems, notes)."""
    problems, notes = [], []
    emails = doc.get("emails") or []
    for k in ("name", "trigger", "goal"):
        if not str(doc.get(k, "")).strip():
            problems.append("sequence.%s is missing" % k)
    if not 3 <= len(emails) <= 10:
        problems.append("a sequence has 3 to 10 emails (got %d)" % len(emails))
    declared = set(doc.get("merge_tags") or [])
    known = set()
    try:
        data = B.load(B.resolve(doc.get("business")))
        known |= numbers_in(" ".join(str(v) for v in data.values()))
    except B.BusinessError:
        notes.append("no business file: numbers can only come from the sequence's facts")
    known |= numbers_in(" ".join(str(f) for f in doc.get("facts") or []))
    prev_day = -1
    for i, e in enumerate(emails, 1):
        tag = "email %d" % i
        day = e.get("day")
        if not isinstance(day, (int, float)) or day < 0:
            problems.append("%s: day must be a number of days after the trigger (0 = at once)" % tag)
        elif day < prev_day:
            problems.append("%s: day %s comes before the email above it (day %s)" % (tag, day, prev_day))
        else:
            prev_day = day
        if not str(e.get("job", "")).strip():
            problems.append("%s: give its one job in a sentence" % tag)
        elif re.search(r"\band also\b|;|\bas well as\b", e["job"]):
            problems.append("%s: one job per email; the job reads as two: %s" % (tag, e["job"]))
        subject = str(e.get("subject", "")).strip()
        if not subject:
            problems.append("%s: subject is missing" % tag)
        else:
            if len(subject) > SUBJECT_MAX:
                problems.append("%s: subject is %d characters, keep it to %d" % (tag, len(subject), SUBJECT_MAX))
            elif len(subject) > SUBJECT_SOFT:
                notes.append("%s: subject is %d characters; phones cut it near %d" % (tag, len(subject), SUBJECT_SOFT))
            if re.match(r"^\s*(re|fwd?)\s*:", subject, re.I):
                problems.append("%s: a fake reply or forward subject misleads; drop the Re:/Fwd:" % tag)
            letters = re.sub(r"[^A-Za-z]", "", subject)
            if len(letters) > 6 and letters.isupper():
                problems.append("%s: subject in capitals" % tag)
            if subject.count("!") > 1:
                problems.append("%s: more than one ! in the subject" % tag)
        preview = str(e.get("preview", "")).strip()
        if not preview:
            problems.append("%s: preview text is missing (the line shown after the subject)" % tag)
        elif len(preview) > PREVIEW_MAX:
            problems.append("%s: preview is %d characters, keep it to %d" % (tag, len(preview), PREVIEW_MAX))
        body = str(e.get("body", ""))
        n = word_count(body)
        if n < 40:
            problems.append("%s: the body has %d words; say something worth opening" % (tag, n))
        elif n > 350:
            problems.append("%s: the body has %d words; cut it under 350 or split it" % (tag, n))
        cta = e.get("cta") or {}
        links = {u.rstrip(".,") for u in URL.findall(body) if not NOT_A_CTA.search(u)}
        if cta.get("url"):
            links.add(cta["url"].rstrip(".,"))
        if len(links) > 1 and not e.get("why_two_links"):
            problems.append("%s: %d different links (%s); one email, one click, or give why_two_links" % (
                tag, len(links), ", ".join(sorted(links))))
        if not links and not e.get("reply_cta"):
            problems.append("%s: no link to click; give a cta, or set reply_cta when the ask is to reply" % tag)
        for field in ("subject", "preview", "body"):
            for m in MERGE.findall(str(e.get(field, ""))):
                if m not in declared:
                    problems.append("%s: merge tag {%s} in the %s is not in merge_tags" % (tag, m, field))
        text = " ".join(str(e.get(k, "")) for k in ("subject", "preview", "body")) + " " + str(cta.get("text", ""))
        invented = sorted(numbers_in(text) - known - {str(int(day))} if isinstance(day, (int, float)) else
                          numbers_in(text) - known)
        if invented:
            problems.append("%s: numbers not in the business file or the facts: %s (use <<NEED: ...>>)" % (
                tag, ", ".join(invented)))
        if "<<NEED:" in text:
            notes.append("%s still has <<NEED: ...>> to fill before it is used" % tag)
        seen = set()
        for strength, key, match, hint, sent in tells_in(body + "\n" + subject + "\n" + preview):
            line = "%s: %s tell %r%s. %s" % (tag, key, match, (" in: " + sent[:90]) if sent else "", hint)
            if line not in seen:
                seen.add(line)
                (problems if strength == "strong" else notes).append(line)
    if emails and re.search(r"guide|download|checklist|template|pdf|freebie|lead magnet|course|sign", str(doc.get("trigger", "")), re.I):
        first = emails[0]
        if first.get("day", 0) != 0:
            problems.append("email 1 must go at once (day 0): the signup was promised something")
        if not (URL.search(str(first.get("body", ""))) or (first.get("cta") or {}).get("url")):
            problems.append("email 1 must deliver what was promised, with its link")
    return problems, notes


def render(doc: dict) -> str:
    L = ["# %s" % doc["name"], "", "Starts when: %s  " % doc["trigger"], "Goal: %s" % doc["goal"], ""]
    for i, e in enumerate(doc["emails"], 1):
        L += ["## %d. Day %s: %s" % (i, "{:g}".format(e["day"]), e["subject"]), "",
              "Job: %s  " % e["job"], "Preview: %s" % e["preview"], "", e["body"].strip(), ""]
        if (e.get("cta") or {}).get("url"):
            L += ["Button: %s (%s)" % (e["cta"].get("text", ""), e["cta"]["url"]), ""]
    return "\n".join(L)


def cmd_check(a) -> int:
    with open(a.sequence, encoding="utf-8") as f:
        doc = json.load(f)
    problems, notes = check(doc)
    for n in notes:
        print("NOTE " + n)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    folder = os.path.dirname(os.path.abspath(a.sequence))
    md = os.path.join(folder, "sequence.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write(render(doc))
    cs = os.path.join(folder, "sequence.csv")
    with open(cs, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["step", "day", "subject", "preview", "body", "button_text", "button_url"])
        for i, e in enumerate(doc["emails"], 1):
            c = e.get("cta") or {}
            w.writerow([i, e["day"], e["subject"], e["preview"], e["body"].strip(), c.get("text", ""), c.get("url", "")])
    print("PASS %s and %s" % (md, cs))
    return 0


EXAMPLE = {
    "name": "Welcome: the setup checklist (invented example)", "trigger": "downloads the setup checklist",
    "goal": "Start a free trial of Inbox Coach", "business": None, "merge_tags": ["first_name"],
    "facts": ["Inbox Coach is $49 a month", "the trial lasts 14 days"],
    "emails": [
        {"day": 0, "job": "Deliver the checklist and say what comes next.",
         "subject": "Your setup checklist", "preview": "Ten minutes, and your inbox answers itself.",
         "body": "Hi {first_name},\n\nHere is the checklist: https://inboxcoach.example/checklist\n\nStart with "
                 "item one. It takes two minutes and saves the most time.\n\nOver the next week I will send three "
                 "short emails, each with one thing that worked for coaches who answer leads fast. Reply any time "
                 "if you get stuck on a step.",
         "cta": {"text": "Open the checklist", "url": "https://inboxcoach.example/checklist"}}]}


def cmd_example(a) -> int:
    print(json.dumps(EXAMPLE, indent=1))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Check an email sequence.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check"); s.add_argument("sequence"); s.set_defaults(fn=cmd_check)
    sub.add_parser("example").set_defaults(fn=cmd_example)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (EmailError, B.BusinessError, OSError, ValueError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
