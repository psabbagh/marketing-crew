"""marketing-council: seating, and the checks that the seats judged alone, argued, and were summed up.
Offline, invented memos. Run: python3 -m unittest discover marketing-council/tests"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import business as B  # noqa: E402
import council as C  # noqa: E402

R1 = """# The {name} seat
## Verdict
{verdict}
## How this playbook reads the business
The business sells replies to coaches (from the brief).
## Do these first
1. One move.
## Stop doing
Something.
## Where this playbook is weakest here
Somewhere.
"""
VERDICTS = {"hormozi": "Stack the offer with a guarantee and post every single day.",
            "godin": "Earn permission from a small group of coaches before chasing volume.",
            "ogilvy": "Research what coaches want, then write one specific headline.",
            "sharp": "Reach every coach in the category, light buyers included.",
            "sutherland": "Remove the worry that replies sound robotic."}


def r2(target_name, quote, position="holds"):
    return """# Round 2: the seat
## I disagree with
- The {t} seat says "{q}". Wrong for this business: coaches buy on trust.
## I agree with
- The Ogilvy seat on research.
## Do I change my advice?
Position: {p}, because nothing in round 1 changed the facts.
""".format(t=target_name, q=quote, p=position)


FINAL = """> Simulated council: each seat applies a marketer's published playbook to this business. Not the
> real people, who have not seen it.

## The question
Instagram or SEO?
## Seated
The Hormozi, Godin, Ogilvy, Sharp and Sutherland seats.
## The argument
The Godin seat to the Hormozi seat: volume burns trust. The Hormozi seat to the Godin seat: too slow.
The Ogilvy seat to the Sutherland seat: facts first.
## Where they disagree
- The Hormozi seat against the Godin seat: volume or permission. A 30-day test settles it.
- The Sharp seat against the Godin seat: reach or a small group. Count category buyers.
## Where they agree
Research first.
## Chair's recommendation
Do X.
## Next steps
- marketing-psychology's page check on the trial page.
## Credits
$100M Offers and $100M Leads by Alex Hormozi; Permission Marketing, Purple Cow and This Is Marketing by Seth Godin;
Confessions of an Advertising Man and Ogilvy on Advertising by David Ogilvy; How Brands Grow by Byron Sharp; Alchemy
by Rory Sutherland. The authors have not seen this business and have not endorsed this skill.
"""


class Seating(unittest.TestCase):
    def test_eight_seats_with_playbooks(self):
        s = C.seats()
        self.assertEqual(len(s), 8)
        self.assertTrue(all(x["titles"] for x in s))

    def test_the_three_named_seats_always_sit(self):
        for q in ("Should I raise my price?", "Instagram or SEO?", "How do I grow?", "Should I rebrand?"):
            picked = C.pick_seats(q)
            self.assertEqual(picked[:3], ["hormozi", "godin", "ogilvy"], q)
            self.assertEqual(len(picked), 5)

    def test_the_question_pulls_in_a_dissenting_lens(self):
        self.assertIn("dunford", C.pick_seats("How should I position my brand against the category leader?"))
        self.assertIn("vaynerchuk", C.pick_seats("Should I post more on Instagram?"))
        self.assertIn("sutherland", C.pick_seats("Should I raise my price?"))

    def test_full_and_chosen(self):
        self.assertEqual(len(C.pick_seats("x", full=True)), 8)
        self.assertEqual(C.pick_seats("x", chosen=["sharp", "godin"]), ["sharp", "godin"])
        with self.assertRaises(C.CouncilError):
            C.pick_seats("x", chosen=["nobody"])


class Rounds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ[B.HOME_ENV] = self.tmp.name
        buf = io.StringIO()
        with redirect_stdout(buf):
            B.main(["init", "Inbox Coach"])
            B.main(["set", "product", "--text", "Drafts replies to leads for coaches"])
            C.main(["start", "Should I put the next three months into Instagram or into SEO?", "--seats", "hormozi,godin,ogilvy,sharp,sutherland"])
        self.s = buf.getvalue().split("SESSION ")[1].split("\n")[0]
        self.meta = json.load(open(os.path.join(self.s, "seats.json")))
        self.keys = [x["key"] for x in self.meta["seats"]]

    def tearDown(self):
        os.environ.pop(B.HOME_ENV, None)
        self.tmp.cleanup()

    def write(self, rel, text):
        with open(os.path.join(self.s, rel), "w") as f:
            f.write(text)

    def fill_round1(self):
        for x in self.meta["seats"]:
            self.write("round1/%s.md" % x["key"], R1.format(name=x["name"], verdict=VERDICTS[x["key"]]))

    def fill_round2(self):
        targets = {"hormozi": ("Godin", "Earn permission from a small group"),
                   "godin": ("Hormozi", "post every single day"),
                   "ogilvy": ("Sutherland", "Remove the worry that replies sound robotic"),
                   "sharp": ("Godin", "a small group of coaches"),
                   "sutherland": ("Ogilvy", "write one specific headline")}
        for k in self.keys:
            t, q = targets[k]
            self.write("round2/%s.md" % k, r2(t, q))

    def test_brief_holds_the_question_and_the_business_file(self):
        brief = open(os.path.join(self.s, "brief.md")).read()
        self.assertIn("Instagram or into SEO", brief)
        self.assertIn("Drafts replies to leads", brief)
        self.assertEqual(self.keys[:3], ["hormozi", "godin", "ogilvy"])

    def test_round1_missing_memo_fails_then_passes(self):
        self.assertTrue(any("missing" in p for p in C.check_round1(self.s)))
        self.fill_round1()
        self.assertEqual(C.check_round1(self.s), [])

    def test_round1_refuses_a_made_up_quote(self):
        self.fill_round1()
        self.write("round1/godin.md", R1.format(name="Godin", verdict='As the book says, "marketing is a generous act of helping".'))
        self.assertTrue(any("not in the brief" in p for p in C.check_round1(self.s)))

    def test_round1_refuses_speaking_as_the_person(self):
        self.fill_round1()
        self.write("round1/ogilvy.md", R1.format(name="Ogilvy", verdict="I am David Ogilvy and I say research."))
        self.assertTrue(any("real person" in p for p in C.check_round1(self.s)))

    def test_round2_needs_an_exact_quote_of_another_seat(self):
        self.fill_round1()
        self.fill_round2()
        self.assertEqual(C.check_round2(self.s), [])
        self.write("round2/godin.md", r2("Hormozi", "post twice a day on every platform you can"))
        probs = C.check_round2(self.s)
        self.assertTrue(any("not in its round-1 memo" in p for p in probs), probs)

    def test_round2_needs_a_position(self):
        self.fill_round1()
        self.fill_round2()
        self.write("round2/sharp.md", r2("Godin", "a small group of coaches").replace("Position: holds", "I hold"))
        self.assertTrue(any("Position" in p for p in C.check_round2(self.s)))

    def test_compile_shows_who_argued_with_whom(self):
        self.fill_round1()
        self.fill_round2()
        path = C.compile_debate(self.s)
        text = open(path).read()
        self.assertIn("**Godin seat → Hormozi seat:**", text)
        self.assertIn("**Hormozi seat → Godin seat:**", text)
        self.assertIn("Simulated council", text)

    def test_final_passes_and_fails_on_a_missing_label_or_credit(self):
        self.fill_round1()
        self.fill_round2()
        self.write("council.md", FINAL)
        self.assertEqual(C.check_final(self.s), [])
        self.write("council.md", FINAL.replace("> Simulated council", "> A council"))
        self.assertTrue(any("label" in p for p in C.check_final(self.s)))
        self.write("council.md", FINAL.replace("Alchemy\nby Rory Sutherland", "nothing"))
        self.assertTrue(any("Alchemy" in p for p in C.check_final(self.s)))
        self.write("council.md", FINAL.replace("The Ogilvy seat to the Sutherland seat: facts first.", ""))
        self.assertTrue(any("Ogilvy seat arguing" in p for p in C.check_final(self.s)))


if __name__ == "__main__":
    unittest.main()
