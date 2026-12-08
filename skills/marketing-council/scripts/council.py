#!/usr/bin/env python3
"""marketing-council: seat a simulated council, then check that it judged alone, argued, and was summed up.

    python3 council.py seats                                  # every seat and its playbook
    python3 council.py start "Should I focus on Instagram or SEO?" [--seats hormozi,godin,...] [--full]
    python3 council.py check <SESSION> --round 1              # every seat wrote its own memo
    python3 council.py check <SESSION> --round 2              # every seat argued with another, quoting it
    python3 council.py compile <SESSION>                      # writes debate.md: who said what to whom
    python3 council.py check <SESSION> --round final          # the chair's council.md

Rules the checks enforce: the Hormozi, Godin and Ogilvy seats sit unless the owner removes them;
no quotation of more than three words unless it is found word for word in the brief or (round 2
and the chair) in a memo; no seat claims to be the real person; every round-2 memo disagrees with
at least one other seated advisor and quotes that seat's round-1 memo exactly; the chair's summary
is labelled a simulation, names where seats disagree, gives next steps and credits the playbooks.
Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import business as B  # noqa: E402

ADVISORS = os.path.join(os.path.dirname(HERE), "references", "advisors.md")
ALWAYS = ["hormozi", "godin", "ogilvy"]
LABEL = "Simulated council"
# Which extra seats a question pulls in, so the bench always has a lens that disagrees.
EXTRA = [
    (r"position|category|differen|stand out|niche|messag|brand name|rebrand", ["dunford", "ries-and-trout"]),
    (r"reach|awareness|brand|grow|scale|more customers|market share|advertis|ads\b", ["sharp", "sutherland"]),
    (r"instagram|tiktok|youtube|content|social|post|reel|video|linkedin|newsletter|seo", ["vaynerchuk", "sharp"]),
    (r"price|pricing|charge|discount|premium|cheap|expensive|value|offer|guarantee", ["sutherland", "dunford"]),
]
DEFAULT_EXTRA = ["sharp", "sutherland"]
ROUND1_SECTIONS = ["Verdict", "How this playbook reads the business", "Do these first",
                   "Stop doing", "Where this playbook is weakest here"]
ROUND2_SECTIONS = ["I disagree with", "I agree with", "Do I change my advice?"]
FINAL_SECTIONS = ["The question", "Seated", "The argument", "Where they disagree", "Where they agree",
                  "Chair's recommendation", "Next steps", "Credits"]


class CouncilError(Exception):
    pass


def seats() -> list:
    """[{key, name, heading, playbook}] from advisors.md."""
    with open(ADVISORS, encoding="utf-8") as f:
        text = f.read()
    out = []
    for m in re.finditer(r"^## The (.+?) seat\s*$(.*?)(?=^## |\Z)", text, re.M | re.S):
        name = m.group(1).strip()
        pb = re.search(r"\*\*Playbook:\*\*\s*(.+?)(?:\n\s*\n|\Z)", m.group(2), re.S)
        playbook = " ".join(pb.group(1).split()) if pb else ""
        out.append({"key": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), "name": name,
                    "heading": "The %s seat" % name, "playbook": playbook,
                    "titles": re.findall(r"\*([^*]+)\*", playbook)})
    return out


def pick_seats(question: str, chosen=None, full=False, drop=None) -> list:
    keys = [s["key"] for s in seats()]
    if full:
        return keys
    if chosen:
        bad = [c for c in chosen if c not in keys]
        if bad:
            raise CouncilError("unknown seat(s): %s (known: %s)" % (", ".join(bad), ", ".join(keys)))
        return list(dict.fromkeys(chosen))
    picked = [k for k in ALWAYS if k not in (drop or [])]
    q = question.lower()
    extra = []
    for pattern, ks in EXTRA:
        if re.search(pattern, q):
            extra += ks
    extra = [k for k in dict.fromkeys(extra + DEFAULT_EXTRA) if k not in picked]
    return picked + extra[:2]


def session_dir(slug: str, today: str | None = None) -> str:
    day = today or datetime.date.today().isoformat()
    root = os.path.join(B.home(), slug, "council")
    os.makedirs(root, exist_ok=True)
    name, n = day, 1
    while os.path.exists(os.path.join(root, name)):
        n += 1
        name = "%s-%d" % (day, n)
    path = os.path.join(root, name)
    os.makedirs(os.path.join(path, "round1"))
    os.makedirs(os.path.join(path, "round2"))
    return path


def cmd_start(a) -> int:
    question = " ".join(a.question.split())
    if len(question) < 10:
        raise CouncilError("give the council one real question or decision")
    keys = pick_seats(question, [s.strip() for s in a.seats.split(",")] if a.seats else None, a.full,
                      [s.strip() for s in a.drop.split(",")] if a.drop else None)
    try:
        slug = B.resolve(a.business)
        biz = B.load(slug)
        with open(B.path_for(slug), encoding="utf-8") as f:
            biz_text = f.read()
    except B.BusinessError:
        slug, biz, biz_text = B.slugify(a.business or "business"), None, ""
    path = session_dir(slug)
    by_key = {s["key"]: s for s in seats()}
    brief = ["# Brief for the council", "", "## The question", question, ""]
    if a.stakes:
        brief += ["## What is at stake, and what was tried", a.stakes.strip(), ""]
    brief += ["## The business (the owner's own business file)", "",
              biz_text.strip() if biz_text else "No business file: the question above is all the council has.", ""]
    with open(os.path.join(path, "brief.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(brief))
    with open(os.path.join(path, "seats.json"), "w", encoding="utf-8") as f:
        json.dump({"question": question, "seats": [by_key[k] for k in keys]}, f, indent=1, ensure_ascii=False)
    print("SESSION %s" % path)
    print("BRIEF %s" % os.path.join(path, "brief.md"))
    print("ADVISORS %s" % ADVISORS)
    print("SEATED (%d):" % len(keys))
    for k in keys:
        s = by_key[k]
        print("  %-15s %s | round1/%s.md round2/%s.md" % (k, s["heading"], k, k))
    if biz is not None:
        gaps = B.missing(biz, ["product", "audience", "offer", "positioning", "goal"])
        if gaps:
            print("NOTE: the business file lacks %s; the council will say what it could not judge." % ", ".join(gaps))
    return 0


# ---------- checks ----------

def squash(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub("[‐-―−]", "-", text)
    text = re.sub(r"[*_`]", "", text)
    return " ".join(text.lower().split())


QUOTE = re.compile(r"[\"“]([^\"“”]+)[\"”]")


def quotes_in(text: str) -> list:
    """Quoted passages of four words or more (shorter ones are names and terms)."""
    return [q.strip() for q in QUOTE.findall(text) if len(q.split()) >= 4]


def sections(text: str) -> dict:
    out = {}
    for m in re.finditer(r"^##\s+(.+?)\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S):
        out[m.group(1).strip().rstrip(":")] = m.group(2).strip()
    return out


def authors(seat: dict) -> list:
    m = re.search(r"\bby\s+(.+?)\.?$", seat.get("playbook", ""))
    return [a.strip() for a in re.split(r",| and ", m.group(1)) if a.strip()] if m else []


def impersonates(text: str, seat) -> bool:
    """True when the text claims to be the real person ("I am David Ogilvy", "As Ogilvy, I ...")."""
    names = [seat["name"]] + authors(seat) if isinstance(seat, dict) else [seat]
    alts = set()
    for n in names:
        alts.add(re.escape(n))
        alts.add(re.escape(n.split()[-1]))
    who = "(" + "|".join(sorted(alts, key=len, reverse=True)) + ")"
    pat = r"\b(i am|i'm|this is)\s+" + who + r"\b(?!\s+seat)|\bas\s+" + who + r",\s+i\b"
    return bool(re.search(pat, text, re.I))


def load_session(session: str):
    with open(os.path.join(session, "seats.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(session, "brief.md"), encoding="utf-8") as f:
        brief = f.read()
    return meta, brief


def read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def check_round1(session: str) -> list:
    meta, brief = load_session(session)
    problems = []
    sbrief = squash(brief)
    for s in meta["seats"]:
        text = read(os.path.join(session, "round1", s["key"] + ".md"))
        tag = "round1/%s.md" % s["key"]
        if text is None:
            problems.append("%s is missing" % tag)
            continue
        if s["heading"].lower() not in text.splitlines()[0].lower() if text.strip() else True:
            problems.append("%s must start with '# %s'" % (tag, s["heading"]))
        secs = sections(text)
        for name in ROUND1_SECTIONS:
            if not secs.get(name):
                problems.append("%s: section '## %s' is missing or empty" % (tag, name))
        if impersonates(text, s):
            problems.append("%s speaks as the real person; speak as the seat applying the playbook" % tag)
        for q in quotes_in(text):
            if squash(q) not in sbrief:
                problems.append("%s quotes words that are not in the brief: \"%s\" (paraphrase instead)" % (tag, q[:80]))
    return problems


def round1_texts(session: str, meta: dict) -> dict:
    return {s["key"]: read(os.path.join(session, "round1", s["key"] + ".md")) or "" for s in meta["seats"]}


def disagreements(text: str, meta: dict, self_key: str) -> list:
    """[(target_key, quote)] from the 'I disagree with' section: a line naming a seat and quoting it."""
    sec = sections(text).get("I disagree with", "")
    out = []
    names = [(s["key"], s["name"]) for s in meta["seats"] if s["key"] != self_key]
    for block in re.split(r"\n\s*(?=[-*]|\d+\.)", sec):
        for key, name in names:
            if re.search(r"\b" + re.escape(name) + r"\b", block, re.I):
                for q in QUOTE.findall(block):
                    out.append((key, q.strip()))
                break
    return out


def check_round2(session: str) -> list:
    meta, brief = load_session(session)
    problems = check_round1(session)
    if problems:
        return ["round 1 must pass first"] + problems
    r1 = round1_texts(session, meta)
    sbrief = squash(brief)
    allr1 = squash(" ".join(r1.values()))
    for s in meta["seats"]:
        tag = "round2/%s.md" % s["key"]
        text = read(os.path.join(session, "round2", s["key"] + ".md"))
        if text is None:
            problems.append("%s is missing" % tag)
            continue
        secs = sections(text)
        for name in ROUND2_SECTIONS:
            if not secs.get(name):
                problems.append("%s: section '## %s' is missing or empty" % (tag, name))
        if not re.search(r"^Position:\s*(holds|shifts)\b", secs.get("Do I change my advice?", ""), re.M | re.I):
            problems.append("%s: 'Do I change my advice?' must start a line with 'Position: holds' or "
                            "'Position: shifts'" % tag)
        dis = disagreements(text, meta, s["key"])
        valid = [(k, q) for k, q in dis if squash(q) and squash(q) in squash(r1[k])]
        if not valid:
            problems.append("%s: disagree with at least one other seat by name, quoting words from its round-1 "
                            "memo exactly" % tag)
        for k, q in dis:
            if squash(q) not in squash(r1[k]) and len(q.split()) >= 4:
                problems.append("%s: the quote attributed to the %s seat is not in its round-1 memo: \"%s\"" % (
                    tag, k, q[:80]))
        if impersonates(text, s):
            problems.append("%s speaks as the real person" % tag)
        for q in quotes_in(text):
            if squash(q) not in sbrief and squash(q) not in allr1:
                problems.append("%s quotes words found in no memo and not in the brief: \"%s\"" % (tag, q[:80]))
    return problems


def compile_debate(session: str) -> str:
    meta, _ = load_session(session)
    by_key = {s["key"]: s for s in meta["seats"]}
    lines = ["# The argument", "", "%s: each seat applies a published playbook; not the real people." % LABEL, "",
             "Question: %s" % meta["question"], ""]
    shifts = []
    for s in meta["seats"]:
        text = read(os.path.join(session, "round2", s["key"] + ".md")) or ""
        secs = sections(text)
        sec = secs.get("I disagree with", "")
        for block in re.split(r"\n\s*(?=[-*]|\d+\.)", sec):
            block = block.strip().lstrip("-*0123456789. ").strip()
            if not block:
                continue
            target = next((t for t in meta["seats"] if t["key"] != s["key"] and
                           re.search(r"\b" + re.escape(t["name"]) + r"\b", block, re.I)), None)
            if target:
                lines.append("**%s seat → %s seat:** %s" % (s["name"], target["name"], " ".join(block.split())))
                lines.append("")
        m = re.search(r"^Position:\s*(holds|shifts)\b(.*)$", secs.get("Do I change my advice?", ""), re.M | re.I)
        if m:
            shifts.append("- %s seat: %s%s" % (s["name"], m.group(1).lower(), m.group(2).rstrip()))
    lines += ["## After the argument", ""] + shifts + [""]
    path = os.path.join(session, "debate.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def check_final(session: str) -> list:
    meta, brief = load_session(session)
    problems = check_round2(session)
    if problems:
        return ["round 2 must pass first"] + problems
    text = read(os.path.join(session, "council.md"))
    if text is None:
        return ["council.md is missing"]
    head = "\n".join(text.strip().splitlines()[:4])
    if LABEL.lower() not in head.lower():
        problems.append("council.md must open with the label '%s' in its first lines" % LABEL)
    secs = sections(text)
    for name in FINAL_SECTIONS:
        if not secs.get(name):
            problems.append("council.md: section '## %s' is missing or empty" % name)
    names = [s["name"] for s in meta["seats"]]
    for n in names:
        if not re.search(r"\b" + re.escape(n) + r"\b", secs.get("Seated", ""), re.I):
            problems.append("council.md: '## Seated' does not name the %s seat" % n)
    for n in [s["name"] for s in meta["seats"] if s["key"] in ALWAYS]:
        if not re.search(r"\b" + re.escape(n) + r"\b", secs.get("The argument", ""), re.I):
            problems.append("council.md: '## The argument' must show the %s seat arguing" % n)
    dis = secs.get("Where they disagree", "")
    items = [b for b in re.split(r"\n\s*(?=[-*]|\d+\.)", dis) if b.strip()]
    good = [b for b in items if sum(1 for n in names if re.search(r"\b" + re.escape(n) + r"\b", b, re.I)) >= 2]
    if len(good) < 2:
        problems.append("council.md: '## Where they disagree' needs at least two points, each naming two seats")
    credits = secs.get("Credits", "")
    for s in meta["seats"]:
        for title in s.get("titles", []):
            if squash(title) not in squash(credits):
                problems.append("council.md: '## Credits' must name the %s seat's book %s" % (s["name"], title))
    if not re.search(r"not endorsed|no endorsement|not affiliated|have not seen", credits, re.I):
        problems.append("council.md: '## Credits' must say the authors did not review or endorse this")
    memos = squash(brief + " ".join(round1_texts(session, meta).values()) + " ".join(
        read(os.path.join(session, "round2", s["key"] + ".md")) or "" for s in meta["seats"]))
    for q in quotes_in(text):
        if squash(q) not in memos:
            problems.append("council.md quotes words found in no memo and not in the brief: \"%s\"" % q[:80])
    for s in meta["seats"]:
        if impersonates(text, s):
            problems.append("council.md speaks as %s" % s["name"])
    return problems


def cmd_check(a) -> int:
    fn = {"1": check_round1, "2": check_round2, "final": check_final}[a.round]
    problems = fn(a.session)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    print("PASS round %s" % a.round)
    return 0


def cmd_compile(a) -> int:
    problems = check_round2(a.session)
    if problems:
        print("FAIL: round 2 must pass first")
        for p in problems:
            print("  - " + p)
        return 1
    print("DEBATE %s" % compile_debate(a.session))
    return 0


def cmd_seats(a) -> int:
    for s in seats():
        print("%-15s %s: %s" % (s["key"], s["heading"], s["playbook"]))
    print("Always seated unless removed: %s" % ", ".join(ALWAYS))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="A simulated marketing council that argues.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seats").set_defaults(fn=cmd_seats)
    s = sub.add_parser("start"); s.add_argument("question"); s.add_argument("--seats"); s.add_argument("--drop")
    s.add_argument("--full", action="store_true"); s.add_argument("--stakes"); s.add_argument("--business")
    s.set_defaults(fn=cmd_start)
    s = sub.add_parser("check"); s.add_argument("session"); s.add_argument("--round", required=True,
                                                                          choices=["1", "2", "final"])
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("compile"); s.add_argument("session"); s.set_defaults(fn=cmd_compile)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (CouncilError, B.BusinessError, OSError, ValueError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
