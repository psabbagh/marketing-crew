---
name: marketing-plan
description: >-
  Build a marketing plan for a business that already runs, from its own numbers: where customers
  come from today, channel by channel, what each costs in money and hours, where each funnel leaks,
  what closing the gap to the goal would take, then a 90-day plan (push, keep, start, fix or stop
  each channel, the weekly actions, the one number to watch) that a check holds to the budget and the
  hours the owner has, with a month-by-month forecast that says plainly whether it reaches the goal.
  Use when someone asks for a marketing plan, wants more traffic, more customers, more sales or more
  leads, asks how to grow their business, where to spend their marketing budget or time, or what to
  do next in marketing, even if they do not say "plan". For a business that does not exist yet, use
  startup-marketing (in the free Startup Skill pack) instead.
argument-hint: "[the goal, e.g. 20 customers a month by March]"
---

# marketing-plan

A plan for a business that already has customers, built on what actually happened. `scripts/plan.py`
turns the owner's counts into rates and costs, and checks the plan against the budget and hours;
the forecast comes from `scripts/funnel.py` (an identical copy of startup-marketing's). You ask,
judge and write. Nothing is posted, bought or launched.

What the user typed after the command: `$ARGUMENTS`.

Run commands as `python3 "${CLAUDE_SKILL_DIR}/scripts/plan.py" ...` (if the variable is not
expanded, use this skill's base directory). Python 3.9+, standard library only.

## 0. The business file

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" show --need product,audience,offer,channels,goal
```

Read it first. Ask only for the fields under `MISSING:` (at most three questions in one message),
and save each answer with `business.py set <field> --text "<answer>"`. With no business file, run
`business.py init "<name>"` first. Keep every file of this plan in the business's own folder, never
the current directory: `business.py path` prints the business file; work in `plan/<today>/` next to
it (create it with `mkdir -p`).

## 1. Today's numbers

The plan is only as good as these. Ask for one recent month, channel by channel (at most three
questions in a message; one question can cover several channels):

- each way customers arrive (a social account, search, referrals, ads, a newsletter, partners,
  walk-ins), and the counts at each step: people reached, visits, leads or trials, customers;
- what each channel cost that month, in money and in the owner's hours;
- the monthly budget and hours the owner can give marketing, and the goal (customers a month, by
  when), if the business file does not hold them.

Their analytics, payment tool, email tool and social insights hold most of it. If they paste
exports or screenshots, read the numbers from them. A count nobody knows stays out: use fewer
steps rather than inventing one. If the last step counted is not a paying customer (email signups,
calls booked), set `"result"` to its name, so every table says what it really counts. Write `now.json` (`plan.py example` shows the shape, with
invented numbers) and run:

```bash
python3 .../plan.py now <folder>/now.json
```

It writes `now.md`: each channel's customers, share, cost and hours per customer, the weakest step
of each funnel, and what closing the gap from each channel alone would take at today's rates (and
whether it fits the budget and hours). Read it before planning. Show the owner the table: it is
often the most useful page of the plan.

## 2. Decide

From `now.md`, decide for each channel: **push** (it works and can take more), **keep**, **fix** (a
leaky step worth fixing before spending more), **start** (a new channel, with a reason) or **stop**
(costs more than it brings). Rules of thumb, not laws:

- Fix the weakest step before pouring more people into it: a page that loses most visitors is a
  `marketing-psychology` page check; a free guide nobody takes is `lead-magnets`; trials that never pay is the offer
  (`offer-build`) or the emails (`emails`).
- Push the channel with the lowest cost and hours per customer that still has room.
- Start at most one new channel per plan, and only with a reason from the business file (where the
  buyers already are).
- Name what to stop. A plan that only adds work does not fit anyone's week.
- A big strategic choice the numbers cannot settle (two channels close, or a change of audience)
  can go to `marketing-council`; say so and let the owner choose.

## 3. Write the plan

Write `plan.json` in the same folder:

```json
{"months": 3, "review": "2027-01-05", "summary": "One or two sentences.",
 "channels": [
  {"name": "Instagram posts", "change": "push", "metric": "site visits from Instagram",
   "why": "6 of 8 customers; only 15% of profile visits reach the site",
   "reach": [2000, 2600, 3200], "reach_unit": "profile visits",
   "steps": [{"name": "site visits", "rate": 0.15, "source": "now"},
             {"name": "trials", "rate": [0.08, 0.1, 0.12], "source": "estimate: the page check fixes the trial page"},
             {"name": "customers", "rate": 0.25, "source": "now"}],
   "cost_per_month": 0, "founder_hours_per_month": 24,
   "actions": ["5 Reels a week, each ending on the trial page", "Reply to every comment the same day"]},
  {"name": "Paid ads", "change": "stop", "why": "$300 for 0 customers in November"}],
 "fixes": [{"change": "Cut the trial form to name and email", "skill": "marketing-psychology"}],
 "stop": ["Posting the same video everywhere unchanged"]}
```

- Channel names match `now.json` for any channel that ran last month. A rate with `"source":
  "now"` must be today's rate exactly; anything else starts with `"estimate: "` and the reason.
- `reach`, a rate, `cost_per_month` and `founder_hours_per_month` take one number or one per month.
- Weekly actions are things a person does each week, specific enough to tick off.

```bash
python3 .../plan.py check <folder>/plan.json --now <folder>/now.json
```

On `FAIL`, fix what it lists: over budget or over hours means cutting, not stretching. On `PASS` it
writes `plan.md` with the forecast. If the forecast falls short of the goal, say so plainly and
give the owner the choice: a later date, more budget or hours, or the fixes that raise the rates.
Never raise an estimate just to reach the goal.

## 4. Hand over

Show `now.md`'s table, the plan's channels and weekly actions, and the forecast line about the
goal, with the paths to both files. Then note the plan:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" learn marketing-plan "<the plan in one line, and the review date>"
```

Offer the first fix's skill, and start it only on a yes.
