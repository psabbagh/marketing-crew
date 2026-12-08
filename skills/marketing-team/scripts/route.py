#!/usr/bin/env python3
"""Pick the skill of the marketing bundle that answers a plain request. Python 3.9+, stdlib only.

    python3 route.py pick "I need more traffic to my website"
    python3 route.py pick - < request.txt
    python3 route.py team            # the bundle, and which skills are installed next to this one
    python3 route.py routes          # every skill, what it does and what it needs

`pick` prints PICK <skill> with the words that matched, the runner-up, and NEEDS: the business-file
fields that skill asks for. When two skills tie or nothing matches it prints ASK with the
candidates, so the agent asks the owner one question instead of guessing. A request about
Instagram points to the IG Skills pack, which is installed separately.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
ROUTES = os.path.join(SKILL_DIR, "data", "routes.json")


def load_routes(path: str = ROUTES) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9'\- ]+", " ", text)
    return " " + re.sub(r"\s+", " ", text).strip() + " "


def phrase_hits(request: str, phrases: list) -> list:
    """Phrases found at the start of a word in the request, longest first, without overlaps."""
    text = normalize(request)
    hits = []
    taken = []
    for ph in sorted(phrases, key=len, reverse=True):
        p = ph.lower().strip().lstrip("!")
        for m in re.finditer(r"(?<![a-z0-9])" + re.escape(p), text):
            span = (m.start(), m.start() + len(p))
            if any(s < span[1] and span[0] < e for s, e in taken):
                continue
            taken.append(span)
            hits.append(ph.strip())  # keeps a leading ! so weight() sees it
            break
    return hits


def weight(phrase: str) -> int:
    if phrase.startswith("!"):
        return 4
    return 3 if len(phrase.split()) > 1 else 1


def score(request: str, routes: dict) -> list:
    """[(score, name, hits)] for every skill and linked pack with at least one hit, best first."""
    out = []
    for entry in routes["skills"] + routes.get("linked", []):
        hits = phrase_hits(request, entry["phrases"])
        if hits:
            out.append((sum(weight(h) for h in hits), entry["name"], [h.lstrip("!") for h in hits]))
    out.sort(key=lambda t: (-t[0], t[1]))
    return out


def pick(request: str, routes: dict) -> dict:
    ranked = score(request, routes)
    by_name = {e["name"]: e for e in routes["skills"] + routes.get("linked", [])}
    if not ranked:
        return {"action": "ASK", "candidates": [], "reason": "no skill matched any word of the request"}
    top = ranked[0]
    if len(ranked) > 1 and ranked[1][0] == top[0]:
        tied = [r for r in ranked if r[0] == top[0]]
        return {"action": "ASK", "reason": "tie",
                "candidates": [{"name": n, "hits": h, "does": by_name[n]["does"]} for _, n, h in tied]}
    entry = by_name[top[1]]
    result = {"action": "PICK", "name": top[1], "hits": top[2], "does": entry["does"],
              "needs": entry.get("needs", []), "url": entry.get("url")}
    if len(ranked) > 1:
        result["runner_up"] = {"name": ranked[1][1], "hits": ranked[1][2]}
    return result


def installed(name: str) -> str | None:
    """Where a sibling skill is installed, or None."""
    parent = os.path.dirname(SKILL_DIR)
    for root in (parent, os.path.expanduser("~/.claude/skills"), os.path.expanduser("~/.codex/skills"),
                 os.path.join(os.getcwd(), ".claude", "skills"), os.path.join(os.getcwd(), ".agents", "skills")):
        p = os.path.join(root, name, "SKILL.md")
        if os.path.isfile(p):
            return os.path.dirname(p)
    return None


def cmd_pick(a) -> int:
    request = sys.stdin.read() if a.request == "-" else a.request
    r = pick(request, load_routes())
    if a.json:
        print(json.dumps(r, indent=1))
        return 0
    if r["action"] == "ASK":
        print("ASK (%s)" % r["reason"])
        for c in r["candidates"]:
            print("  %s: %s (matched: %s)" % (c["name"], c["does"], ", ".join(c["hits"])))
        if not r["candidates"]:
            print("  Ask the owner what they want done; `routes` lists every skill.")
        return 0
    print("PICK %s (matched: %s)" % (r["name"], ", ".join(r["hits"])))
    print("  %s" % r["does"])
    if r.get("url"):
        print("  Not part of this bundle: install it from %s" % r["url"])
    else:
        where = installed(r["name"])
        print("  INSTALLED %s" % where if where else "  NOT INSTALLED: install the whole bundle")
    if r.get("runner_up"):
        print("RUNNER-UP %s (matched: %s)" % (r["runner_up"]["name"], ", ".join(r["runner_up"]["hits"])))
    if r.get("needs"):
        print("NEEDS: " + ", ".join(r["needs"]))
    return 0


def cmd_team(a) -> int:
    routes = load_routes()
    names = [e["name"] for e in routes["skills"]]
    print("marketing-team + %d skills:" % len(names))
    for n in ["marketing-team"] + names:
        where = installed(n)
        print("  %-22s %s" % (n, "installed" if where else "MISSING"))
    for e in routes.get("linked", []):
        print("  linked, separate install: %s (%s)" % (e["name"], e["url"]))
    return 0


def cmd_routes(a) -> int:
    for e in load_routes()["skills"]:
        print("%s: %s\n  needs: %s" % (e["name"], e["does"], ", ".join(e.get("needs", []))))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Pick the marketing skill for a plain request.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("pick"); s.add_argument("request"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_pick)
    sub.add_parser("team").set_defaults(fn=cmd_team)
    sub.add_parser("routes").set_defaults(fn=cmd_routes)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
