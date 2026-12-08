#!/usr/bin/env python3
"""marketing-plan: a marketing plan for a business that already runs, built on its own numbers.

    python3 plan.py now now.json          # where customers come from today, the leaks, the gap to the goal
    python3 plan.py check plan.json --now now.json   # the 90-day plan: fits budget and hours, forecast
    python3 plan.py example               # a filled-in now.json and plan.json with invented numbers

now.json holds what happened in a recent month (or week: say so in "period"; "result" names the last
step when it is not paying customers, such as "email signups"), channel by channel, as counts at each step
(1,200 visitors, 60 signups, 3 customers), with what the channel cost in money and hours. `now`
turns them into rates, customers, cost and hours per customer, the weakest step of each channel,
and what closing the gap to the goal would take from each channel at today's rates.

plan.json lists the channels for the next 90 days in the shape funnel.py reads (an identical copy
of startup-marketing's), each with its weekly actions and the number to watch. `check` refuses a
plan that spends more than the budget or takes more hours than the owner has, a rate said to come
from today's numbers that does not match them, or a channel with no weekly action; then it
forecasts the months with funnel.py and says plainly whether the plan reaches the goal.
Python 3.9+, standard library only, no network.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import funnel  # noqa: E402

CHANGES = ("push", "keep", "start", "fix", "stop")


class PlanError(Exception):
    pass


def num(v, what, minimum=0.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise PlanError("%s is not a number: %r" % (what, v))
    if x < minimum:
        raise PlanError("%s must be at least %s" % (what, minimum))
    return x


def money(cur: str, v: float) -> str:
    if v is None or (isinstance(v, float) and math.isinf(v)):
        return "none won"
    return "%s%s" % (cur, "{:,.0f}".format(round(v)))


def pct(v: float) -> str:
    return "%.1f%%" % (v * 100) if v * 100 < 10 else "%.0f%%" % (v * 100)


# ---------- now ----------

def analyse_now(spec: dict) -> dict:
    cur = spec.get("currency", "$")
    chans = spec.get("channels") or []
    if not chans:
        raise PlanError("now.json needs at least one channel with its counts")
    out = []
    for i, ch in enumerate(chans):
        name = ch.get("name") or "channel %d" % (i + 1)
        steps = ch.get("steps") or []
        if len(steps) < 2:
            raise PlanError("%s: give at least two steps with counts, from reached to customer" % name)
        for s in steps:
            if s.get("count") is None:
                raise PlanError("%s: the count for %r is unknown. Leave the step out, end the channel at the last "
                                "step that was counted, and name that step in \"result\" (for example \"email "
                                "signups\"); never fill it in with a guess" % (name, s.get("name", "a step")))
        counts = [num(s.get("count"), "%s: %s count" % (name, s.get("name", "step"))) for s in steps]
        for a, b in zip(counts, counts[1:]):
            if b > a:
                raise PlanError("%s: a later step has more people than the one before (%g > %g)" % (name, b, a))
        rates = []
        for j in range(1, len(steps)):
            rates.append({"from": steps[j - 1]["name"], "to": steps[j]["name"],
                          "rate": (counts[j] / counts[j - 1]) if counts[j - 1] else 0.0,
                          "lost": counts[j - 1] - counts[j]})
        customers = counts[-1]
        spend = num(ch.get("spend_per_month", 0), "%s: spend_per_month" % name)
        hours = num(ch.get("hours_per_month", 0), "%s: hours_per_month" % name)
        weakest = min(rates, key=lambda r: r["rate"])
        out.append({"name": name, "reach": counts[0], "reach_unit": steps[0]["name"], "counts": counts,
                    "rates": rates, "customers": customers, "spend": spend, "hours": hours,
                    "cost_per_customer": spend / customers if customers else math.inf,
                    "hours_per_customer": hours / customers if customers else math.inf,
                    "weakest": weakest, "source": ch.get("source", "")})
    total = sum(c["customers"] for c in out)
    for c in out:
        c["share"] = c["customers"] / total if total else 0.0
    goal = spec.get("goal") or {}
    target = num(goal.get("customers_per_month"), "goal.customers_per_month") if goal.get(
        "customers_per_month") is not None else None
    gap = (target - total) if target is not None else None
    budget = num(spec["budget_per_month"], "budget_per_month") if spec.get("budget_per_month") is not None else None
    hours_avail = num(spec["hours_per_month"], "hours_per_month") if spec.get("hours_per_month") is not None else None
    spent = sum(c["spend"] for c in out)
    used = sum(c["hours"] for c in out)
    closing = []
    if gap and gap > 0:
        for c in out:
            if not c["customers"]:
                closing.append({"name": c["name"], "possible": False,
                                "why": "won no customers last period, so today's rates say nothing"})
                continue
            factor = (c["customers"] + gap) / c["customers"]
            extra_spend = c["spend"] * (factor - 1)
            extra_hours = c["hours"] * (factor - 1)
            closing.append({"name": c["name"], "possible": True, "factor": factor,
                            "reach": c["reach"] * factor, "extra_spend": extra_spend, "extra_hours": extra_hours,
                            "fits_budget": True if budget is None else spent + extra_spend <= budget + 1e-9,
                            "fits_hours": True if hours_avail is None else used + extra_hours <= hours_avail + 1e-9})
    return {"business": spec.get("business", ""), "currency": cur, "period": spec.get("period", "last month"),
            "result": spec.get("result") or "customers",
            "channels": out, "customers": total, "spend": spent, "hours": used, "budget": budget,
            "hours_available": hours_avail, "goal": goal, "target": target, "gap": gap, "closing": closing,
            "value_per_customer": spec.get("value_per_customer")}


def render_now(a: dict) -> str:
    cur = a["currency"]
    res = a["result"]
    L = ["# Where %s come from now: %s" % (res, a["business"]), "",
         "Period: %s. %s %s, %s spent, %s hours." % (a["period"], "{:g}".format(a["customers"]), res,
                                                             money(cur, a["spend"]), "{:g}".format(a["hours"])), ""]
    one = res[:-1] if res.endswith("s") else res
    L += ["| Channel | Reached | %s | Share | Cost per %s | Hours per %s | Weakest step |" % (res.capitalize(), one, one),
          "|---|---|---|---|---|---|---|"]
    for c in sorted(a["channels"], key=lambda c: -c["customers"]):
        w = c["weakest"]
        hpc = "none won" if math.isinf(c["hours_per_customer"]) else "%.1f" % c["hours_per_customer"]
        L.append("| %s | %s %s | %s | %s | %s | %s | %s to %s: %s |" % (
            c["name"], "{:,.0f}".format(c["reach"]), c["reach_unit"], "{:g}".format(c["customers"]), pct(c["share"]),
            money(cur, c["cost_per_customer"]), hpc, w["from"], w["to"], pct(w["rate"])))
    L += ["", "## Every step", ""]
    for c in a["channels"]:
        L.append("- %s: " % c["name"] + "; ".join("%s to %s %s (%s lost)" % (
            r["from"], r["to"], pct(r["rate"]), "{:,.0f}".format(r["lost"])) for r in c["rates"]))
    L.append("")
    if a["target"] is not None:
        L += ["## The goal", "",
              "%s %s a month%s. Now: %s. Gap: %s." % (
                  "{:g}".format(a["target"]), res, (" by " + a["goal"]["by"]) if a["goal"].get("by") else "",
                  "{:g}".format(a["customers"]), "{:g}".format(a["gap"])), ""]
        if a["closing"]:
            L.append("Closing the whole gap from one channel at today's rates would take:")
            L.append("")
            for c in a["closing"]:
                if not c["possible"]:
                    L.append("- %s: unknown, it %s." % (c["name"], c["why"]))
                    continue
                L.append("- %s: %.1f times today's reach (%s), %s more a month and %s more hours%s." % (
                    c["name"], c["factor"], "{:,.0f}".format(c["reach"]), money(cur, c["extra_spend"]),
                    "{:,.0f}".format(c["extra_hours"]),
                    "" if c["fits_budget"] and c["fits_hours"] else ": over the %s" % " and the ".join(
                        x for x, ok in (("budget", c["fits_budget"]), ("hours", c["fits_hours"])) if not ok)))
            L.append("")
    L += ["Budget: %s. Hours: %s." % (
        "not given" if a["budget"] is None else money(cur, a["budget"]) + " a month",
        "not given" if a["hours_available"] is None else "{:g} a month".format(a["hours_available"])), ""]
    return "\n".join(L)


def cmd_now(args) -> int:
    with open(args.now, encoding="utf-8") as f:
        spec = json.load(f)
    a = analyse_now(spec)
    out_dir = os.path.dirname(os.path.abspath(args.now))
    with open(os.path.join(out_dir, "now.md"), "w", encoding="utf-8") as f:
        f.write(render_now(a))
    with open(os.path.join(out_dir, "now.out.json"), "w", encoding="utf-8") as f:
        json.dump(a, f, indent=1, default=lambda o: None)
    print(render_now(a))
    print("WROTE %s" % os.path.join(out_dir, "now.md"))
    return 0


# ---------- the plan ----------

def measured_rates(a: dict) -> dict:
    """{channel name lower: [rates]} from analyse_now."""
    return {c["name"].lower(): [r["rate"] for r in c["rates"]] for c in a["channels"]}


def pad(value):
    """A list shorter than 12 months (the plan's months) is held at its last value; funnel.py wants 1 or 12."""
    if isinstance(value, list) and 0 < len(value) < funnel.MONTHS:
        return list(value) + [value[-1]] * (funnel.MONTHS - len(value))
    return value


def pad_channel(ch: dict) -> dict:
    c = dict(ch)
    for k in ("reach", "cost_per_month", "founder_hours_per_month"):
        if k in c:
            c[k] = pad(c[k])
    c["steps"] = [dict(st, rate=pad(st.get("rate"))) for st in c.get("steps") or []]
    return c


def check_plan(plan: dict, now_spec: dict) -> tuple:
    """(problems, forecast) for a plan against today's numbers."""
    a = analyse_now(now_spec)
    problems = []
    measured = measured_rates(a)
    months = int(num(plan.get("months", 3), "months", 1))
    if months > 12:
        problems.append("plan at most 12 months; 3 is usual")
    chans = plan.get("channels") or []
    if not chans:
        return ["the plan needs at least one channel"], None
    active = []
    for ch in chans:
        name = ch.get("name") or "a channel"
        change = ch.get("change")
        if change not in CHANGES:
            problems.append("%s: 'change' must be one of %s" % (name, ", ".join(CHANGES)))
        if change == "stop":
            if not str(ch.get("why", "")).strip():
                problems.append("%s: say why it stops" % name)
            continue
        active.append(ch)
        if not ch.get("actions"):
            problems.append("%s: list the weekly actions (what is done each week, by whom)" % name)
        if not str(ch.get("metric", "")).strip():
            problems.append("%s: name the one number to watch" % name)
        if not str(ch.get("why", "")).strip():
            problems.append("%s: say why, from today's numbers" % name)
        rates = measured.get(name.lower())
        for j, st in enumerate(ch.get("steps") or []):
            src = str(st.get("source", ch.get("source", ""))).strip().lower()
            if src == "now":
                if rates is None or j >= len(rates):
                    problems.append("%s, step %d: source 'now' but now.json has no such channel or step" % (name, j + 1))
                    continue
                r = st.get("rate")
                rr = r[0] if isinstance(r, list) and r else r
                if rr is None or abs(float(rr) - rates[j]) > 0.0005:
                    problems.append("%s, step %d: rate %s is not today's %.4f; use today's or mark it 'estimate: ...'"
                                    % (name, j + 1, rr, rates[j]))
            elif not src.startswith("estimate"):
                problems.append("%s, step %d: each rate's source is 'now' or starts with 'estimate:'" % (name, j + 1))
    if not active:
        return problems + ["every channel stops: nothing would bring customers"], None
    try:
        f = funnel.forecast({"business": a["business"], "currency": a["currency"],
                             "channels": [pad_channel(c) for c in active]})
    except funnel.FunnelError as e:
        return problems + [str(e)], None
    budget, hours = a["budget"], a["hours_available"]
    for m in range(months if budget is not None else 0):
        if f["spend"][m] > budget + 1e-6:
            problems.append("month %d spends %s, over the budget of %s" % (
                m + 1, money(a["currency"], f["spend"][m]), money(a["currency"], budget)))
            break
    for m in range(months if hours is not None else 0):
        if f["founder_hours_by_month"][m] > hours + 1e-6:
            problems.append("month %d takes %.0f hours, over the %.0f available" % (
                m + 1, f["founder_hours_by_month"][m], hours))
            break
    if not plan.get("review"):
        problems.append("give a review date (when the numbers are read again)")
    return problems, {"forecast": f, "now": a, "months": months}


def render_plan(plan: dict, res: dict) -> str:
    f, a, months = res["forecast"], res["now"], res["months"]
    cur = a["currency"]
    L = ["# Marketing plan: %s" % a["business"], "", "Next %d months, from %s's numbers." % (months, a["period"]), ""]
    if plan.get("summary"):
        L += [plan["summary"], ""]
    res = a["result"]
    L += ["## Today", "", "%s %s, %s spent, %s hours. Goal: %s." % (
        "{:g}".format(a["customers"]), res, money(cur, a["spend"]), "{:g}".format(a["hours"]),
        ("%s %s a month%s" % ("{:g}".format(a["target"]), res, (" by " + a["goal"]["by"]) if a["goal"].get("by") else ""))
        if a["target"] is not None else "none given"), ""]
    L += ["## The channels", "", "| Channel | Move | Watch | Why |", "|---|---|---|---|"]
    for ch in plan["channels"]:
        L.append("| %s | %s | %s | %s |" % (ch.get("name"), ch.get("change"), ch.get("metric", "-"), ch.get("why", "")))
    L += ["", "## Every week", ""]
    for ch in plan["channels"]:
        if ch.get("change") == "stop":
            continue
        L.append("**%s**" % ch["name"])
        L += ["- %s" % x for x in ch.get("actions", [])]
        L.append("")
    if plan.get("fixes"):
        L += ["## Fix the leaks first", ""]
        L += ["- %s (%s)" % (x.get("change"), x.get("skill", "")) for x in plan["fixes"]]
        L.append("")
    L += ["## Forecast", "", "| Month | New %s | Spend | Hours |" % res, "|---|---|---|---|"]
    for m in range(months):
        L.append("| %d | %.1f | %s | %.0f |" % (m + 1, f["customers"][m], money(cur, f["spend"][m]),
                                               f["founder_hours_by_month"][m]))
    last = f["customers"][months - 1]
    L.append("")
    if a["target"] is not None:
        if last + 1e-9 >= a["target"]:
            L.append("By month %d the plan reaches the goal of %s %s a month (%.1f)." % (
                months, "{:g}".format(a["target"]), res, last))
        else:
            L.append("By month %d the plan reaches %.1f %s a month, short of the goal of %s. Said plainly: this plan "
                     "alone does not get there." % (months, last, res, "{:g}".format(a["target"])))
    if f["estimated"]:
        L.append("Some rates are estimates, not today's numbers: " + "; ".join(
            "%s (%s)" % (c["name"], c["source"] or ", ".join(c["step_sources"])) for c in f["channels"]
            if any(s.lower().startswith("estimate") for s in [c["source"]] + c["step_sources"])) + ".")
    L.append("")
    unchecked = [x for x, v in (("budget", a["budget"]), ("hours", a["hours_available"])) if v is None]
    if unchecked:
        L += ["Not checked against the %s: the owner has not given %s." % (
            " or the ".join(unchecked), "them" if len(unchecked) > 1 else "it"), ""]
    if plan.get("stop"):
        L += ["## Stop", ""] + ["- %s" % s for s in plan["stop"]] + [""]
    L += ["## Review", "", "Read the numbers again on %s, fill in now.json with that month, and run the plan again." %
          plan["review"], ""]
    return "\n".join(L)


def cmd_check(args) -> int:
    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    with open(args.now, encoding="utf-8") as f:
        now_spec = json.load(f)
    problems, res = check_plan(plan, now_spec)
    if problems:
        print("FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    out = os.path.join(os.path.dirname(os.path.abspath(args.plan)), "plan.md")
    text = render_plan(plan, res)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    print("PASS %s" % out)
    return 0


EXAMPLE_NOW = {
    "business": "Inbox Coach (invented example)", "currency": "$", "period": "November",
    "value_per_customer": 49, "budget_per_month": 600, "hours_per_month": 40,
    "goal": {"customers_per_month": 20, "by": "end of March"},
    "channels": [
        {"name": "Instagram posts", "steps": [{"name": "profile visits", "count": 2000},
                                             {"name": "site visits", "count": 300},
                                             {"name": "trials", "count": 24}, {"name": "customers", "count": 6}],
         "spend_per_month": 0, "hours_per_month": 20, "source": "Instagram insights and Stripe, November"},
        {"name": "Google search", "steps": [{"name": "site visits", "count": 400}, {"name": "trials", "count": 8},
                                            {"name": "customers", "count": 2}],
         "spend_per_month": 0, "hours_per_month": 2, "source": "analytics and Stripe, November"}]}

EXAMPLE_PLAN = {
    "months": 3, "review": "the first Monday of next month",
    "summary": "Instagram brings three customers in four; fix its weakest step, post more, keep search ticking.",
    "channels": [
        {"name": "Instagram posts", "change": "push", "metric": "site visits from Instagram",
         "why": "6 of 8 customers; only 15% of profile visits reach the site",
         "reach": [2000, 2600, 3200], "reach_unit": "profile visits",
         "steps": [{"name": "site visits", "rate": 0.15, "source": "now"},
                   {"name": "trials", "rate": 0.08, "source": "now"},
                   {"name": "customers", "rate": 0.25, "source": "now"}],
         "founder_hours_per_month": 24, "actions": ["5 Reels a week", "one link in bio to the trial page"]},
        {"name": "Google search", "change": "keep", "metric": "trials from search",
         "why": "2 customers for 2 hours a month", "reach": 400,
         "steps": [{"name": "trials", "rate": 0.02, "source": "now"},
                   {"name": "customers", "rate": 0.25, "source": "now"}],
         "founder_hours_per_month": 2, "actions": ["one answer page a month"]}],
    "stop": ["Posting the same video to every platform without changes"]}


def cmd_example(args) -> int:
    print("now.json:")
    print(json.dumps(EXAMPLE_NOW, indent=1))
    print("plan.json:")
    print(json.dumps(EXAMPLE_PLAN, indent=1))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="A marketing plan for a business that already runs.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("now"); s.add_argument("now"); s.set_defaults(fn=cmd_now)
    s = sub.add_parser("check"); s.add_argument("plan"); s.add_argument("--now", required=True)
    s.set_defaults(fn=cmd_check)
    sub.add_parser("example").set_defaults(fn=cmd_example)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (PlanError, OSError, ValueError, KeyError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
