---
name: emails
description: >-
  Write welcome and follow-up email sequences (after someone downloads a free guide, signs up,
  starts a trial or buys), one job per email, then check them before they go into the email tool:
  3 to 10 emails in day order, one link to click per email, subjects under 60 characters with no
  fake Re: or Fwd:, preview text, declared merge tags, no number the owner did not give, a first
  email that delivers what the signup was promised, and none of the strong tells of machine-written
  text. Writes a version to read and a CSV to paste. Never sends anything. Use when someone asks for
  a welcome email or sequence, follow-up or nurture emails, what to send new subscribers or people
  who downloaded their guide, a drip or autoresponder, or onboarding emails, even if they do not
  say "sequence".
argument-hint: "[what starts the sequence, e.g. downloads my free guide]"
---

# emails

A sequence earns its place when each email does one job and the reader is glad to get the next.
`scripts/emails.py` checks the sequence; you plan and write it. Nothing is sent, scheduled or
loaded into an email tool.

What the user typed after the command: `$ARGUMENTS`.

Run commands as `python3 "${CLAUDE_SKILL_DIR}/scripts/emails.py" ...` (if the variable is not
expanded, use this skill's base directory). Python 3.9+, standard library only.

## 0. The business file

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" show --need product,audience,offer,voice
```

Read it first, including what earlier skills learned (a lead magnet planned by `lead-magnets` is
the usual reason for a sequence). Ask only for the fields under `MISSING:` (at most three
questions in one message), and save each answer with `business.py set <field> --text "<answer>"`.
With no business file, run `business.py init "<name>"` first. Work in
`<business folder>/emails/<today>/`.

Also find out, if nobody said: **what starts the sequence** (downloads a guide, signs up, starts a
trial, buys), **what it should lead to** (a call, a trial, a purchase, a reply), the links it
needs, and **how the owner writes**: ask for two or three emails they sent before, or a few lines
in their voice. Their words beat any template.

## 1. Plan the sequence

Decide how many emails (3 to 10; most welcome sequences are 4 to 6) and what each one does. One job
per email, for example:

1. At once: deliver what was promised, say what comes next.
2. A quick win: one thing they can do today with what they downloaded.
3. A story or proof: a real result (the owner's, never invented) or a mistake and what fixed it.
4. Answer the main objection.
5. The offer: what it is, who it is for, the one step.
6. A last nudge or a question to reply to.

Spacing: day 0, then every one to three days, slowing down after the offer. A sequence after a
purchase helps them use what they bought before asking for anything.

## 2. Write it

Write `sequence.json` (`emails.py example` shows the shape):

```json
{"name": "Welcome: the setup checklist", "trigger": "downloads the setup checklist",
 "goal": "Start a free trial", "merge_tags": ["first_name"],
 "facts": ["Every number or claim the emails may use, as the owner gave it"],
 "emails": [{"day": 0, "job": "Deliver the checklist and say what comes next.",
   "subject": "Your setup checklist", "preview": "...",
   "body": "Hi {first_name}, ...", "cta": {"text": "Open the checklist", "url": "https://..."}}]}
```

- Write as the owner talks: their words, their length of sentence. Short paragraphs. Plain text
  reads like a person; a newsletter look reads like a company.
- Subject: what is inside, specific, under 45 characters when possible. Preview text adds to it.
- One link to click per email (an unsubscribe line does not count). An email whose ask is "reply"
  sets `"reply_cta": true`.
- Only real facts: every number and claim is in the business file or `facts`. A missing one goes
  inside `<<NEED: ...>>` and the owner fills it.
- Merge tags (`{first_name}`) only if the owner's email tool has them; declare each.

```bash
python3 .../emails.py check sequence.json
```

On `FAIL`, fix every line it lists, including machine-writing tells: rewrite the sentence the way
the owner would say it, never just swap a word. `NOTE` lines are softer: read each and fix it unless
there is a reason. On `PASS` it writes `sequence.md` and `sequence.csv`.

## 3. Hand over

Show the plan (day, subject, job, one line each), the first email in full, and the paths to both
files. Say what is still `<<NEED: ...>>`. Note it:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business.py" learn emails "<the sequence, its trigger and goal>"
```

The owner loads the emails into their own tool. Never send, schedule or import them yourself.
