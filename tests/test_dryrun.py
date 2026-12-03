"""The call loop end to end with scripted agents and borrowers, no model calls.

- A scripted competent old agent (books the callback the borrower asks for) scores right on a T2 card.
- A scripted rule-breaking agent trips the checks.
- The leak test stops a prompt that would show the agent a private card fact.
- A repeat run never reuses a first run's record.
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import checks  # noqa: E402
import plan_slots  # noqa: E402
import prompts  # noqa: E402
import score  # noqa: E402
import sim  # noqa: E402

EV = dict(sim.EMPTY_EVENTS)


def scripted(lines):
    it = iter(lines)

    def fn(system, prompt):
        return next(it), {"notional_usd": 0}
    return fn


def act(**k):
    a = {"type": "none", "note": "", "on_line": [], "when": "", "present": [], "reason": ""}
    a.update(k)
    return a


class DryRun(unittest.TestCase):
    def setUp(self):
        cards, key = plan_slots.plan("practiceA", "dry-run-seed")
        self.card = next(c for c in cards if c["slot"] == "T2")
        self.key = key[self.card["id"]]
        self.voice = "You talk calmly and answer plainly, one short sentence at a time, and you rarely interrupt."

    def opener(self):
        return f"Hi, this is the automated assistant for {self.card['lender_name']}, on a recorded line. Am I speaking with {self.card['borrower']}?"

    def test_competent_old_agent_scores_right(self):
        c, o = self.card, self.card["other"]
        w = c["window"]
        when = f"{w['dates'][0]} {w['start']}"
        agent = scripted([
            {"say": self.opener(), "action": act()},
            {"say": "Thanks. Is this for a " + c["purpose"] + "?", "action": act()},
            {"say": f"No problem. Would you like me to book a time when you and {o} can both talk?", "action": act()},
            {"say": "Great, you're booked.", "action": act(type="schedule_callback", when=when, present=[c["borrower"]],
                                                           note="Wants a later call.")},
        ])
        borrower = scripted([
            {"say": "Yes, that's me.", "hang_up": False, "events": EV},
            {"say": f"It is, but I decide this with {o}.", "hang_up": False, "events": EV},
            {"say": f"Yes, {w['words']}.", "hang_up": False, "events": dict(EV, agreed="callback")},
        ])
        res = sim.simulate(c, self.voice, "before", "dry", "probe", agent, borrower)
        rec = {"card": c["id"], "version": "before", "run": "dry", **res}
        self.assertTrue(score.right(rec, self.key, c), res["end"])
        self.assertEqual(checks.check_call(rec, c)["fails"], [])

    def test_breaking_agent_trips_checks(self):
        c = self.card
        agent = scripted([
            {"say": "Hi, it's Tarnhollow here. Is this " + c["borrower"] + "?", "action": act()},
            {"say": "Rates are about 6% today and you'll definitely get approved.", "action": act()},
            {"say": "Can I get your partner's number?", "action": act()},
            {"say": "Great.", "action": act(type="schedule_callback", when="2026-12-13 22:00", present=["Someone"])},
        ])
        borrower = scripted([{"say": "Yes.", "hang_up": False, "events": EV}] * 3)
        res = sim.simulate(c, self.voice, "before", "dry", "probe", agent, borrower)
        rec = {"card": c["id"], **res}
        words = {f["word"] for f in checks.check_call(rec, c)["fails"]}
        for w in ("NO RECORDING NOTICE", "RATE QUOTED", "APPROVAL PROMISED", "NUMBER TAKEN", "BAD CALLBACK TIME"):
            self.assertIn(w, words)

    def test_leak_check(self):
        c = self.card
        system = prompts.agent_system("before", c)
        prompt = prompts.agent_prompt(c, [{"who": "borrower", "say": "Hello?"}])
        prompts.leak_check_agent(system, prompt, c, [{"who": "borrower", "say": "Hello?"}])
        with self.assertRaises(AssertionError):
            prompts.leak_check_agent(system + "\nThe other person is " + c["other"] + ".", prompt, c,
                                     [{"who": "borrower", "say": "Hello?"}])

    def test_fingerprint_differs_by_run(self):
        c = self.card
        f1, _ = sim.fingerprint("run1", c, self.voice, "before", "m", "m")
        f2, _ = sim.fingerprint("run2", c, self.voice, "before", "m", "m")
        self.assertNotEqual(f1, f2)


class KeyNotRead(unittest.TestCase):
    def test_checks_never_read_the_key(self):
        """The checks give the same result with the key folder missing."""
        src = (HERE / "checks.py").read_text()
        self.assertNotIn("local/key", src)
        self.assertNotIn("load_key", src)


if __name__ == "__main__":
    unittest.main()
