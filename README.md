# Marketing Crew

**To set it up, open Claude Code and paste this message:**

```text
Install the Marketing Crew plugin from https://github.com/psabbagh/marketing-crew
```

Claude Code is the **Code** tab in the Claude desktop app, or the `claude` command in your
terminal. The regular Claude chat can't install plugins. Using Codex, or want to type the
commands yourself? See [Set it up](#1-set-it-up).

A free Claude skill pack of **10 skills** for a business that already runs. You don't have to
know which skill to use: type `/marketing-team`, say what you need in plain words ("I need more
traffic to my website"), and it picks the skill, asks only what it is missing, and runs it.
Works in **Claude Code** and **Codex**. No API keys, nothing to sign up for.

## 1. Set it up

**The easy way.** Open Claude Code and paste the message above. Claude runs the two install
commands below for you. When it's done, start a new session so the skills load.

**Or type the two commands yourself.** In your computer's terminal, one at a time:

```bash
claude plugin marketplace add psabbagh/marketing-crew
```

```bash
claude plugin install marketing-crew@marketing-crew
```

**Codex.** In your terminal:

```bash
codex plugin marketplace add psabbagh/marketing-crew
```

```bash
codex plugin add marketing-crew@marketing-crew
```

Start Codex with `codex --search`, so it can search the web. In Codex, type `$marketing-team`
where this page says `/marketing-team`.

## 2. Your first run

In a new session, type:

```text
/marketing-team I need more traffic to my website. My website is https://your-website.example
```

The first time, it reads your website and writes a short file about your business: what you sell,
who buys, your offer, your proof and your channels. It shows you what it found and asks only for
what it could not find. Every skill reads that file first, so you tell it once.

## 3. Run your own Marketing Council

Fill in the brackets and paste this:

```text
/marketing-team Have Hormozi, Godin and Ogilvy argue about my business: [the decision you're stuck on, for example should I raise my price, or where should my next customers come from]
```

Five seats sit: Hormozi, Godin and Ogilvy every time, plus two picked by your question from
Byron Sharp, Rory Sutherland, April Dunford, Ries and Trout, and Gary Vaynerchuk. Each judges
alone first. Then each must disagree with another seat and quote what that seat said. A chair
ends with where they disagree, what would settle it, a recommendation and your next steps. You
can also type `/marketing-council [your question]`.

## The 10 skills

| Skill | What it does |
|---|---|
| `marketing-team` | The front door. Keeps one file about your business, picks the skill from what you say, asks only what is missing, and saves what each skill learned. |
| `marketing-psychology` | Why a page doesn't turn visitors into buyers: reads the page, measures it (headline, buttons, form fields, proof, price) and ranks what to fix first, each with a quote from the page. Then marks up the words line by line against 60 principles of buyer psychology, with the exact rewrite for each line. |
| `offer` | Finds your competitors and puts every plan, feature and published price into one table, each checked word for word against its page. A price nobody publishes stays unknown. |
| `offer-price` | Where your price sits against those published prices, what each sale leaves you, and the price moves the evidence supports, for you to approve. |
| `offer-build` | Rebuilds your offer on the ideas in *$100M Offers*, scores it against your competitors' on seven questions, drafts the offer page and a one-line pitch, and tests old against new on the same simulated buyers. |
| `marketing-plan` | Where your customers come from today, where the funnel leaks, which channels to push, keep, start or stop, and a 90-day plan checked against your budget and hours, with a month-by-month forecast. |
| `marketing-council` | The Marketing Council: simulated advisor seats that argue over one decision, each applying a published playbook. |
| `ai-answer` | Whether Google's AI, ChatGPT, Perplexity and Claude name your business when customers ask, who they name instead, and every fix drafted in plain words. |
| `lead-magnets` | Scores your free guide or download and its signup page, then plans a better one with an email-only form. |
| `emails` | Writes the welcome sequence for people who sign up, 3 to 10 emails, each with one job and one link, checked for subject length, spam habits and invented numbers. Gives you a CSV to load into your email tool. |

Instagram content is a separate free pack: [IG Skills](https://github.com/psabbagh/ig-skills).

## What it needs

- Python 3.9 or newer. The Python that comes with macOS works.
- Web search: built into Claude Code; in Codex, start it with `codex --search`.

Your business file and every result are kept in `~/marketing-team/<your business>/` (change it
with `MARKETING_HOME`). The offer skills keep theirs in `~/offer-library`, the psychology markup in
`~/marketing-psychology` and AI answers in `~/ai-answer`.

## Works in

Tested on 2026-12-07 on a real consulting business.

| Host | What works |
|---|---|
| Claude Code | All 10 skills end to end from `/marketing-team`, including a Marketing Council of 5 seats over two rounds (10 sub-agents) and the offer skills' competitor research. |
| Codex CLI | `/marketing-team` (as `$marketing-team`) picking and running `marketing-plan` end to end, its checks passing. The other skills were not run in Codex. |
| Claude chat (claude.ai), ChatGPT | Not supported. |

## What it does not do

**It does not change anything.** It never publishes, posts, sends an email, edits your website,
changes a price, contacts anyone or signs in anywhere. Every output is a file for you to read.

**It does not invent numbers.** Plans, pages and emails use only numbers from your pages, your
business file or a source it quotes. What is missing is marked for you to fill in.

**The council is a simulation.** Each seat applies a published playbook, summed up in our own
words. No seat claims to be the person or quotes them. This is an independent tool, not made,
reviewed or endorsed by Alex Hormozi, Seth Godin, David Ogilvy's estate, or any author it draws
on. Their books are worth buying.

**Simulated buyers are not customers.** The offer test shows objections and what would change a
mind; it does not predict sales. Test the winner on real people.

**AI answers change.** ChatGPT and Google's AI have to be read on your own screen; the skill tells
you exactly what to ask and records what you see.

## License

MIT.
