---
name: marketing-council
description: >-
  Put a marketing decision in front of a simulated council of legendary marketers whose playbooks
  conflict: Alex Hormozi, Seth Godin and David Ogilvy always, plus seats such as Byron Sharp, Rory
  Sutherland, April Dunford, Ries and Trout or Gary Vaynerchuk picked so someone disagrees. Each seat
  is a separate sub-agent that judges the business alone first, then every seat reads the others and
  argues back, quoting what they said, then a chair sums up where they disagree, what would settle
  it, and what to do next. Labelled a simulation; the books are credited, never endorsed; no made-up
  quotes. Use when someone asks what Hormozi, Godin or Ogilvy would say, wants legendary marketers or
  a board of advisors to debate or argue about their business, strategy, offer, pricing or channel,
  wants a second opinion on a marketing decision, or says "marketing council".
argument-hint: "<the decision or question> [--full]"
---

# marketing-council

The owner brings one decision. A council of seats, each applying one marketer's published
playbook, judges it alone, then argues, then a chair sums up. The value is the disagreement: the
owner sees the real trade-offs before choosing.

What the user typed after the command: `$ARGUMENTS`.

Run commands as `python3 "${CLAUDE_SKILL_DIR}/scripts/council.py" ...` (if the variable is not
expanded, use this skill's base directory). Python 3.9+, standard library only. The seats are in
`references/advisors.md`.

## Seats, not people

This is a simulation. Each seat applies a summary of a marketer's **published books**, nothing
more. Call it "the Hormozi seat", never "Hormozi says". A seat never claims to be the person, never
quotes them, and never says the real person would approve of anything; the real people have not
seen this business. If the owner asks what the real person thinks, say you can only apply their
published ideas. `check` refuses any memo that quotes words that are not in the brief or a memo,
or that speaks as the person.

## 0. The business file

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" show --need product,audience,offer,positioning,goal
```

Read it first. Ask only for the fields under `MISSING:` (at most three questions in one message)
and save each answer with `business.py set <field> --text "<answer>"`. With no business file, run
`business.py init "<name>"` first. The council judges only what is in the brief: it never invents a
customer number, a result or a competitor.

## 1. The question

The council takes **one decision**, phrased so seats can disagree: "Should I put my next three
months into Instagram or into SEO?", "Should I raise my price from X to Y?", not "help with
marketing". If the owner's request is vague, ask what decision they face. Ask what is at stake and
what they already tried, if they have not said.

```bash
python3 .../council.py start "<the question>" --stakes "<what is at stake, what was tried>"
```

It prints `SESSION <folder>`, writes `brief.md` (the question plus the business file) and seats
five: the Hormozi, Godin and Ogilvy seats, plus two picked so a lens that disagrees is at the table.
`--seats hormozi,godin,...` seats exactly who the owner asks for; `--full` seats all eight (offer it
only for a big decision); `--drop` removes a default seat on request. `council.py seats` lists them.

## 2. Round 1: each seat judges alone

Launch one sub-agent per seat, **all in one message**, so none sees another's answer. In Claude Code
that is the Agent tool, `subagent_type: general-purpose`; in Codex, spawn one agent per seat with
its multi-agent feature and wait for all. Prompt for each:

```
Read <SESSION>/brief.md and the section "## The <Name> seat" of <ADVISORS path>. Apply ONLY that
playbook to the business and the question in the brief. You are the <Name> seat: a way of looking
at the business, not the person. Never claim to be them, never quote them, never say they would
approve of anything. Do not put words in quotation marks unless they are copied from the brief.
Mark a claim "(from the brief)" or "(my assumption)". Be direct and take a side: a seat that hedges
is no use. Write your memo to <SESSION>/round1/<key>.md in exactly this shape:

# The <Name> seat
## Verdict
One or two sentences: the answer to the question, as this playbook sees it.
## How this playbook reads the business
## Do these first
Three moves, most important first, each specific to this business.
## Stop doing
## Where this playbook is weakest here
```

Then:

```bash
python3 .../council.py check <SESSION> --round 1
```

Fix or rerun any seat it lists. With no way to run separate agents at all, write the memos one
after another and tell the owner they were not independent.

## 3. Round 2: the seats argue

Launch one sub-agent per seat again, all in one message:

```
You are the <Name> seat from round 1 (playbook: section "## The <Name> seat" of <ADVISORS path>).
Read <SESSION>/brief.md, your own memo <SESSION>/round1/<key>.md, and every other memo in
<SESSION>/round1/. Argue for this business, from your playbook. Write <SESSION>/round2/<key>.md:

# Round 2: the <Name> seat
## I disagree with
One bullet per seat you disagree with (at least one, the strongest first): name the seat (for
example "the Godin seat"), quote the exact words from its round-1 memo you reject, in quotation
marks, then say why they are wrong for THIS business and what you would do instead.
## I agree with
Name the seats and the point, briefly.
## Do I change my advice?
A line starting "Position: holds" or "Position: shifts", then what changed, if anything.

Quote only words copied exactly from a round-1 memo or the brief. Never claim to be the person.
Disagree in substance: argue against the other seat's strongest point, not a caricature.
```

```bash
python3 .../council.py check <SESSION> --round 2
python3 .../council.py compile <SESSION>          # writes debate.md: who argued what with whom
```

## 4. The chair

Read every memo and `debate.md`, then write `<SESSION>/council.md`:

```markdown
> Simulated council: each seat applies a marketer's published playbook to this business. Not the
> real people, who have not seen it.

## The question
## Seated
Each seat and its lens in one line, and which seat was seated to disagree.
## The argument
The sharpest exchanges from debate.md, seat to seat ("The Godin seat to the Hormozi seat: ..."),
including the Hormozi, Godin and Ogilvy seats.
## Where they disagree
At least two points, each naming the seats on each side, the trade-off underneath, and what
evidence or cheap test would settle it.
## Where they agree
## Chair's recommendation
What fits this business's stage, budget and goal, and which seat's warning to keep as a tripwire
(the signal to watch).
## Next steps
Three or four concrete steps, each with the bundle skill that does it (marketing-psychology for a page, offer,
offer-price, offer-build, marketing-plan, lead-magnets, emails, ai-answer).
## Credits
Every seated playbook with its author, and a line that the authors have not seen this business and
have not endorsed this skill.
```

```bash
python3 .../council.py check <SESSION> --round final
```

On `PASS`, show the owner the argument (three or four exchanges), where they disagree, and the
recommendation, with the path to `council.md`. Note the decision:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" learn marketing-council "<the question, and what the chair recommended>"
```

The council decides direction; it does not do the work. Offer the next step's skill, and start it
only on a yes.
