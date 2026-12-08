"""emails: the sequence check. Offline, invented content. Run: python3 -m unittest discover emails/tests"""
import copy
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
import emails as E  # noqa: E402

BODY = ("Hi {first_name},\n\nYesterday you got the checklist. Today, one thing to try: turn on the first rule. "
        "It sorts new leads into one folder so you see them first. Coaches tell us this is the step they "
        "skip, and the one that saves them the most time once it is on. Reply if it does not work for you.")


def seq():
    d = copy.deepcopy(E.EXAMPLE)
    d["emails"].append({"day": 2, "job": "Get them to switch on the first rule.", "subject": "One rule to switch on",
                        "preview": "Two minutes, then new leads come first.", "body": BODY,
                        "cta": {"text": "Open the rule", "url": "https://inboxcoach.example/rule"}})
    d["emails"].append({"day": 5, "job": "Invite them to the trial.", "subject": "Try it on your own inbox",
                        "preview": "The trial lasts 14 days.", "body": BODY.replace("first rule", "free trial"),
                        "cta": {"text": "Start the trial", "url": "https://inboxcoach.example/trial"}})
    return d


class Emails(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ[B.HOME_ENV] = self.tmp.name

    def tearDown(self):
        os.environ.pop(B.HOME_ENV, None)
        self.tmp.cleanup()

    def probs(self, d):
        return E.check(d)[0]

    def test_a_good_sequence_passes_and_writes_both_files(self):
        self.assertEqual(self.probs(seq()), [])
        p = os.path.join(self.tmp.name, "sequence.json")
        with open(p, "w") as f:
            json.dump(seq(), f)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(E.main(["check", p]), 0)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "sequence.csv")))

    def test_too_few_emails(self):
        d = seq()
        d["emails"] = d["emails"][:2]
        self.assertTrue(any("3 to 10" in p for p in self.probs(d)))

    def test_fake_reply_long_subject_and_caps(self):
        d = seq()
        d["emails"][1]["subject"] = "Re: quick question"
        d["emails"][2]["subject"] = "TRY IT NOW ON YOUR INBOX"
        d["emails"][0]["subject"] = "x" * 70
        p = self.probs(d)
        self.assertTrue(any("fake reply" in x for x in p))
        self.assertTrue(any("capitals" in x for x in p))
        self.assertTrue(any("70 characters" in x for x in p))

    def test_two_links_fail_but_unsubscribe_does_not_count(self):
        d = seq()
        d["emails"][1]["body"] = BODY + " https://inboxcoach.example/other"
        self.assertTrue(any("2 different links" in x for x in self.probs(d)))
        d["emails"][1]["body"] = BODY + " https://inboxcoach.example/unsubscribe"
        self.assertEqual(self.probs(d), [])

    def test_invented_number_and_undeclared_merge_tag(self):
        d = seq()
        d["emails"][1]["body"] = BODY + " Coaches answer 3x faster. Thanks {company}."
        p = self.probs(d)
        self.assertTrue(any("numbers not in" in x and "3" in x for x in p))
        self.assertTrue(any("{company}" in x for x in p))

    def test_first_email_must_deliver_at_once(self):
        d = seq()
        d["emails"][0]["day"] = 1
        self.assertTrue(any("day 0" in x for x in self.probs(d)))

    def test_days_out_of_order(self):
        d = seq()
        d["emails"][2]["day"] = 1
        self.assertTrue(any("comes before" in x for x in self.probs(d)))

    def test_strong_machine_tell_fails(self):
        d = seq()
        d["emails"][1]["body"] = BODY + " It's not about speed, it's about trust."
        self.assertTrue(any("tell" in x for x in self.probs(d)))


if __name__ == "__main__":
    unittest.main()
