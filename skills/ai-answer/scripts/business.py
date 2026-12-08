#!/usr/bin/env python3
"""The business file every skill in the marketing bundle reads first.

One Markdown file per business holds what the owner told us once: what it sells, to whom, why
them, the offer, real proof, where customers come from, the goal. Each skill reads it before
asking anything and asks only for what is missing, then saves the answer here so the next skill
does not ask again. Python 3.9+, standard library only.

This file is an identical copy in every skill of the bundle; a test fails when a copy drifts.

    python3 business.py init "Inbox Coach" --website https://inboxcoach.example
    python3 business.py show                      # the file, then MISSING: ...
    python3 business.py missing --need product,audience,offer
    python3 business.py set audience -            # the text on stdin
    python3 business.py set audience --text "Solo coaches with 20+ leads a month"
    python3 business.py learn marketing-psychology "Pricing page: the button sits below 4 screens of text."
    python3 business.py list
    python3 business.py path

Files live in $MARKETING_HOME (default ~/marketing-team), one folder per business:
<home>/<slug>/business.md. <home>/current names the business used when --business is left out.
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import sys

HOME_ENV = "MARKETING_HOME"

# (key, heading, what to ask the owner). The order is the order in the file.
FIELDS = [
    ("website", "Website", "The address of the site, if there is one."),
    ("product", "What it sells", "What the business sells, in one or two sentences."),
    ("audience", "Who buys", "Who buys it, as specific as possible (who they are, what they do, where)."),
    ("problem", "The problem it fixes", "The problem it fixes, in the words customers use."),
    ("offer", "The offer", "What a buyer gets, the price, and any free plan, trial or guarantee."),
    ("positioning", "Why them", "Why a buyer picks this over the alternatives."),
    ("competitors", "Alternatives", "What buyers use instead: named competitors, doing it themselves, or nothing."),
    ("proof", "Proof", "Real results, numbers, reviews or testimonials the owner can stand behind."),
    ("channels", "Where customers come from", "Where customers come from today, with rough monthly numbers if known."),
    ("goal", "The goal", "What the owner wants next, with a number and a date if possible."),
    ("voice", "How it sounds", "How the business talks: a few words, or a sentence it would really say."),
]
KEYS = [k for k, _, _ in FIELDS]
HEADING = {k: h for k, h, _ in FIELDS}
ASK = {k: a for k, _, a in FIELDS}
BY_HEADING = {h.lower(): k for k, h, _ in FIELDS}
LEARNED = "What we have learned"
EMPTY = {"", "unknown", "(unknown)", "-", "tbd", "n/a"}


class BusinessError(Exception):
    pass


def home() -> str:
    return os.path.expanduser(os.environ.get(HOME_ENV) or "~/marketing-team")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        raise BusinessError("the business needs a name with a letter or a digit in it")
    return slug


def current() -> str | None:
    try:
        with open(os.path.join(home(), "current")) as f:
            slug = f.read().strip()
    except OSError:
        return None
    return slug or None


def resolve(business: str | None) -> str:
    if business:
        return slugify(business)
    slug = current()
    if slug:
        return slug
    names = businesses()
    if len(names) == 1:
        return names[0]
    if not names:
        raise BusinessError("no business file yet: run init \"<business name>\" first")
    raise BusinessError("several business files (%s): pass --business" % ", ".join(names))


def businesses() -> list:
    root = home()
    if not os.path.isdir(root):
        return []
    return sorted(d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, "business.md")))


def path_for(slug: str) -> str:
    return os.path.join(home(), slug, "business.md")


def parse(text: str) -> dict:
    """Return {"name": ..., fields..., "learned": [lines]} from a business file."""
    out = {"name": "", "learned": []}
    for k in KEYS:
        out[k] = ""
    section = None
    body = []

    def flush():
        if section is None:
            return
        value = "\n".join(body).strip()
        if section == "learned":
            out["learned"] = [ln.strip() for ln in value.splitlines() if ln.strip()]
        else:
            out[section] = value

    for line in text.splitlines():
        m = re.match(r"^#\s+(?:Business:\s*)?(.+?)\s*$", line)
        if m and not line.startswith("##"):
            out["name"] = m.group(1)
            continue
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            flush()
            title = m.group(1).lower()
            section = "learned" if title == LEARNED.lower() else BY_HEADING.get(title, "other")
            body = []
            continue
        if line.strip().startswith("<!--") and line.strip().endswith("-->"):
            continue
        body.append(line)
    flush()
    out.pop("other", None)
    return out


def render(data: dict) -> str:
    lines = ["# Business: %s" % (data.get("name") or "unnamed"), "",
             "<!-- Read first by every skill in the marketing bundle. Only facts the owner gave or confirmed. -->", ""]
    for k in KEYS:
        lines += ["## " + HEADING[k], (data.get(k) or "").strip(), ""]
    lines += ["## " + LEARNED]
    lines += list(data.get("learned") or [])
    return "\n".join(lines).rstrip() + "\n"


def load(slug: str) -> dict:
    p = path_for(slug)
    try:
        with open(p, encoding="utf-8") as f:
            return parse(f.read())
    except OSError:
        raise BusinessError("no business file at %s: run init first" % p)


def save(slug: str, data: dict) -> str:
    p = path_for(slug)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(render(data))
    os.replace(tmp, p)
    return p


def is_empty(value: str) -> bool:
    return value.strip().lower() in EMPTY


def missing(data: dict, need=None) -> list:
    keys = need or KEYS
    unknown = [k for k in keys if k not in HEADING]
    if unknown:
        raise BusinessError("unknown field(s): %s (known: %s)" % (", ".join(unknown), ", ".join(KEYS)))
    return [k for k in keys if is_empty(data.get(k, ""))]


def set_current(slug: str) -> None:
    os.makedirs(home(), exist_ok=True)
    with open(os.path.join(home(), "current"), "w") as f:
        f.write(slug + "\n")


def cmd_init(a) -> int:
    slug = slugify(a.name)
    p = path_for(slug)
    if os.path.exists(p):
        data = load(slug)
        print("EXISTS %s" % p)
    else:
        data = {"name": a.name, "learned": []}
        if a.website:
            data["website"] = a.website
        save(slug, data)
        print("CREATED %s" % p)
    set_current(slug)
    print_missing(data, None)
    return 0


def print_missing(data: dict, need) -> None:
    gaps = missing(data, need)
    if not gaps:
        print("MISSING: none")
        return
    print("MISSING: " + ", ".join(gaps))
    for k in gaps:
        print("  %s: %s" % (k, ASK[k]))


def parse_need(text):
    if not text:
        return None
    if isinstance(text, (list, tuple)):
        text = ",".join(text)
    return [t.strip() for t in re.split(r"[,\s]+", text) if t.strip()]


def cmd_show(a) -> int:
    slug = resolve(a.business)
    data = load(slug)
    with open(path_for(slug), encoding="utf-8") as f:
        sys.stdout.write(f.read())
    print("---")
    print("FILE %s" % path_for(slug))
    print_missing(data, parse_need(a.need))
    return 0


def cmd_missing(a) -> int:
    slug = resolve(a.business)
    print_missing(load(slug), parse_need(a.need))
    return 0


def cmd_set(a) -> int:
    if a.field not in HEADING:
        raise BusinessError("unknown field %r (known: %s)" % (a.field, ", ".join(KEYS)))
    if a.text is not None:
        text = a.text
    elif a.value == "-":
        text = sys.stdin.read()
    elif a.value is not None:
        text = a.value
    else:
        raise BusinessError("give the text with --text, as an argument, or - for stdin")
    slug = resolve(a.business)
    data = load(slug)
    data[a.field] = text.strip()
    save(slug, data)
    print("SET %s in %s" % (a.field, path_for(slug)))
    return 0


def cmd_learn(a) -> int:
    slug = resolve(a.business)
    data = load(slug)
    line = " ".join(a.line.split())
    if not line:
        raise BusinessError("nothing to note")
    day = a.date or datetime.date.today().isoformat()
    data["learned"] = list(data.get("learned") or []) + ["- %s, %s: %s" % (day, a.skill, line)]
    save(slug, data)
    print("NOTED in %s" % path_for(slug))
    return 0


def cmd_list(a) -> int:
    names = businesses()
    cur = current()
    if not names:
        print("no business files in %s" % home())
    for n in names:
        print(("* " if n == cur else "  ") + n)
    return 0


def cmd_path(a) -> int:
    print(path_for(resolve(a.business)))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="The marketing bundle's shared business file.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init"); s.add_argument("name"); s.add_argument("--website"); s.set_defaults(fn=cmd_init)
    for name, fn in (("show", cmd_show), ("missing", cmd_missing)):
        s = sub.add_parser(name); s.add_argument("--business")
        s.add_argument("--need", nargs="+", help="fields, comma- or space-separated")
        s.set_defaults(fn=fn)
    s = sub.add_parser("set"); s.add_argument("field"); s.add_argument("value", nargs="?")
    s.add_argument("--text"); s.add_argument("--business"); s.set_defaults(fn=cmd_set)
    s = sub.add_parser("learn"); s.add_argument("skill"); s.add_argument("line"); s.add_argument("--date")
    s.add_argument("--business"); s.set_defaults(fn=cmd_learn)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    s = sub.add_parser("path"); s.add_argument("--business"); s.set_defaults(fn=cmd_path)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except BusinessError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
