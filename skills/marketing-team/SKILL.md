---
name: marketing-team
description: >-
  The front door of the marketing bundle: say what the business needs in plain words ("I need more
  traffic to my website", "nobody buys from my site", "what should I charge") and it picks the right
  marketing skill and runs it: why a page doesn't convert and its words, competitors, price, offer,
  marketing plan, the Marketing Council, AI answers, lead magnets or emails. The front door of
  Marketing Crew, a free Claude skill pack of 10 marketing skills. Keeps one business file (what it
  sells, who buys, why them, the offer, proof, goal) that every skill reads first, so the owner is
  asked each thing once. Use when someone asks for help with marketing, more customers, more traffic,
  more sales, growing a business, or says "marketing team", even if they do not name a skill.
argument-hint: "<what you need, in plain words>"
---

# marketing-team

The owner says what they need. You keep the business file, pick the skill that does it, ask only
what that skill needs and the file does not hold, then run it. Nothing here publishes, sends,
posts, buys or edits a live site.

What the user typed after the command: `$ARGUMENTS`. If it is blank, take the request from the
conversation, or ask "What do you need help with?" and list the skills in one line each.

## The tools

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" <command>
python3 "${CLAUDE_SKILL_DIR}/scripts/route.py" <command>
```

If `${CLAUDE_SKILL_DIR}` is not expanded, use this skill's base directory (Claude Code prints it
when the skill loads; in Codex it is the folder this SKILL.md was read from). Python 3.9 or newer,
standard library only. The business file lives in `~/marketing-team/<business>/business.md` (set
`MARKETING_HOME` to put it elsewhere).

## 1. The business file

```bash
python3 .../business.py show
```

- It prints the file and ends with `MISSING: ...`. Read it: it is what the owner already told us.
- `ERROR: no business file yet`: ask for the business name and website (one message), then
  `business.py init "<name>" --website <url>`. If there is a website, read its home page and draft
  what it says about the product, the audience and the offer, show the draft, and save only what
  the owner confirms.
- Several businesses: `business.py list`, and pass `--business "<name>"` to every command.

Every fact in the file comes from the owner or their own pages, confirmed. Never fill a field with
a guess, a typical number or a competitor's claim.

## 2. Pick the skill

```bash
python3 .../route.py pick "<the owner's request, in their words>"
```

- `PICK <skill>`: that skill does it. `RUNNER-UP` is the next best; mention it in one line only if
  it plainly fits too ("then the plan can add AI answers").
- `ASK`: two skills tie or nothing matched. Ask one question that tells them apart, using the
  `does` lines it prints, then run `pick` again on the answer or pick from the answer yourself.
- A request that names a skill ("run the council") goes to that skill.
- A request for Instagram content picks the IG Skills pack: it is not in this bundle. Say so and
  give its link; do not attempt it here.
- Read the request yourself as well. If `pick` plainly misread it, say which skill you are using
  instead and why, in one line.
- A request with two jobs ("check my page and write my emails"): do them in order, one skill at a
  time, and say the order first.

`route.py routes` lists every skill, what it does and what it needs. `route.py team` shows which
skills are installed; a missing one means the bundle was installed in part: say so and stop.

## 3. Ask only what is missing

```bash
python3 .../business.py missing --need <the NEEDS line from pick>
```

Ask for the fields it lists, at most three questions in one message, using the plain questions it
prints. Save each answer as the owner gave it:

```bash
python3 .../business.py set <field> --text "<the owner's answer>"
```

An answer longer than a line goes on stdin: `business.py set <field> -`. If the owner does not
know, leave the field empty and go on: the skill works with less and says what it lacked.

## 4. Run the skill

- **Claude Code**: invoke the skill with the Skill tool (its name, for example `marketing-plan`; under a
  plugin it carries the plugin's prefix, `marketing-crew:marketing-plan`). Pass the owner's request as its argument.
- **Codex**: start it as `$<skill>` with the owner's request.
- If the skill cannot be invoked that way, read `<bundle folder>/<skill>/SKILL.md` (the folder next
  to this one) and follow it.

Each skill reads the same business file in its own first step, so it will not ask again. When the
skill finishes, note what was learned in one line:

```bash
python3 .../business.py learn <skill> "<one line: what was found or decided>"
```

## 5. Hand over

Give the owner the skill's result as that skill says to, then one line on the next skill that would
help, if one plainly would (a page check that found weak proof: the council or the offer; a lead
magnet planned: its emails). Never start the next skill without a yes.

## The bundle: Marketing Crew, 10 skills

| Skill | Does |
|---|---|
| `marketing-psychology` | Why a page does not convert and what to change first, then line-by-line rewrites with 60 principles of buyer psychology |
| `offer` | Competitors, what each offers and charges, checked against their pages |
| `offer-price` | Where the price sits and what to charge |
| `offer-build` | A better offer, tested on simulated buyers |
| `marketing-plan` | A marketing plan for a business that already runs |
| `marketing-council` | The Marketing Council: Hormozi, Godin, Ogilvy and others' playbooks judge, argue, and a chair sums up |
| `ai-answer` | Whether ChatGPT and Google's AI name the business, and the fixes |
| `lead-magnets` | A free guide given for an email, planned or improved |
| `emails` | Welcome and follow-up email sequences, checked |

Instagram content is the separate IG Skills pack: https://github.com/psabbagh/ig-skills
