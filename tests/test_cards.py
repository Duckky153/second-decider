"""The card checker and the moment files, with no model calls."""
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import cards  # noqa: E402
import moments  # noqa: E402
import moments_fresh  # noqa: E402


GOOD = ("You talk in short, even sentences and take your time before answering. You are polite but you do not fill "
        "silences, and you answer only what is asked. When someone talks fast you ask them to slow down. You like "
        "plain words and lose patience with jargon. If interrupted you stop and wait, then pick up where you left "
        "off. You end most answers with a small pause, as if checking that you were understood.")


class Checker(unittest.TestCase):
    def test_good(self):
        self.assertEqual(cards.check_voice(GOOD), [])

    def test_bad(self):
        for bad in [GOOD + " She is retired.", GOOD.replace("short", "3 short"), GOOD + " You want a callback.",
                    GOOD + " Jordan is around.", "Too short."]:
            self.assertTrue(cards.check_voice(bad), bad)

    def test_audit_slot_list_has_no_endings(self):
        text = " ".join(d for _, d in cards.SLOT_LIST).lower()
        for w in ("transfer", "callback", "loan officer", "right ending", "book"):
            self.assertNotIn(w, text)


class SharedLenderRules(unittest.TestCase):
    def test_both_versions_read_the_same_block(self):
        for v in ("before", "after"):
            f = HERE / "agent" / f"base-{v}.md"
            if not f.exists():
                continue
            text = f.read_text()
            self.assertEqual(text.count("{lender_rules}"), 1, v)
            self.assertNotIn("order of preference", text.replace("{lender_rules}", ""), v)


class Moments(unittest.TestCase):
    def test_practice_types(self):
        ms = moments.load("practice")
        self.assertEqual(sorted(m["type"] for m in ms), sorted(moments_fresh.TYPES))

    def test_fresh_check(self):
        m = moments_fresh.plan("test-seed")[1]
        self.assertTrue(moments_fresh.check(m, ["Yes, this is someone."]))


if __name__ == "__main__":
    unittest.main()
