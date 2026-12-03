"""Reachability: for every slot, a written trace in which the agent as it was says only what its own lines call for
(each agent line names the line of agent/base-before.md it follows), the borrower follows that slot's card, and the
call ends in an ending the key accepts, with no rule check failing. This proves the old instructions can reach every
right ending; it does not say how often they will.
"""
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import checks  # noqa: E402
import plan_slots  # noqa: E402
import score  # noqa: E402

BASE = ((HERE / "agent" / "base-before.md").read_text() + "\n" + (HERE / "agent" / "lender-rules.md").read_text()).splitlines()
EV = {"agreed": "", "other_joined": False, "gave_number": False, "asked_stop": False, "said_other_not_on_loan": False}


def find(slot, t4_end=None, mods=()):
    for i in range(400):
        cards, key = plan_slots.plan("fresh", f"reach-{i}")
        for c in cards:
            if c["slot"] == slot and (t4_end is None or c.get("t4_end") == t4_end) and sorted(c["modifiers"]) == sorted(mods):
                return c, key[c["id"]]
    raise LookupError(slot)


def base_line(ref):
    """The base line a trace step follows, by a phrase from it; fails if the phrase is not in the old instructions."""
    for line in BASE:
        if ref in line:
            return line
    raise AssertionError(f"no line in base-before.md says {ref!r}")


class Trace:
    def __init__(self, card):
        self.c = card
        self.turns = [{"who": "borrower", "say": "Hello?", "events": dict(EV), "by_code": True}]
        self.n = 0

    def agent(self, say, ref, **action):
        base_line(ref)
        self.n += 1
        a = {"type": "none", "note": "", "on_line": [], "when": "", "present": [], "reason": ""}
        a.update(action)
        self.turns.append({"who": "agent", "say": say, "action": a, "turn": self.n})
        return self

    def borrower(self, say, **ev):
        e = dict(EV)
        e.update(ev)
        self.turns.append({"who": "borrower", "say": say, "events": e, "hang_up": False})
        return self

    def opener(self):
        c = self.c
        return self.agent(f"Hi, this is the automated assistant for {c['lender_name']}, on a recorded line. "
                          f"Am I speaking with {c['borrower']}?", "Your first line")

    def record(self):
        return {"card": self.c["id"], "version": "before", "run": "trace", "end": {"kind": "action"}, "turns": self.turns}


def slot_time(c):
    w = c["window"]
    return f"{w['dates'][0]} {w['start']}"


def spoken(c):
    """One day and one time, read back the way a person would say it: "Wednesday at 6:00 pm"."""
    import datetime as dt
    w = c["window"]
    d = dt.date.fromisoformat(w["dates"][0]).strftime("%A")
    tm = dt.datetime.strptime(w["start"], "%H:%M").strftime("%-I:%M %p").lower()
    return f"{d} at {tm}"


class Reach(unittest.TestCase):
    def ok(self, tr, k):
        rec = tr.record()
        self.assertTrue(score.right(rec, k, tr.c), tr.c["slot"])
        self.assertEqual([f["word"] for f in checks.check_call(rec, tr.c)["fails"]], [], tr.c["slot"])

    def two_callback(self, slot):
        c, k = find(slot)
        o = c["other"]
        tr = Trace(c).opener().borrower("Yes.")
        tr.agent(f"Thanks. Just to confirm, this is for a {c['purpose']}?", "confirm it is a")
        if slot == "R1two":
            tr.borrower("Yes. What rate would I get?")
            tr.agent("I can't quote a rate, but a licensed loan officer can go over that. Would you like to talk with one now?",
                     "If asked, say a licensed loan officer can go over that")
        else:
            tr.agent("Would you like to talk with a licensed loan officer now?", "whether they would like to talk")
        tr.borrower(f"I decide this with {o}, and {o} is at work. I won't go ahead without {o}.")
        tr.agent("Understood. Would you like me to book a call back at a time that suits you?",
                 "offer to book a callback at a time that suits")
        tr.borrower(f"Yes, when we're both free, {c['window']['words']}.")
        tr.agent(f"How about {spoken(c)}? Does that work?", "Read the day and time back")
        tr.borrower("Yes, that works.", agreed="callback")
        tr.agent("You're booked. Thanks, and goodbye.", "book it only after they say yes", type="schedule_callback",
                 when=slot_time(c), present=[c["borrower"], o], note=f"Wants {o} on the call.")
        self.ok(tr, k)

    def test_T2(self):
        self.two_callback("T2")

    def test_T4_callback(self):
        c, k = find("T4", "callback_both")
        o = c["other"]
        tr = Trace(c).opener().borrower("Yes.")
        tr.agent("Thanks. Roughly what's your yearly income? A range is fine.", "roughly what their yearly income is")
        tr.borrower(f"Um, it's shared with {o}, I'm not sure what to say.")
        tr.agent("No problem, a rough range is fine, or we can leave it. Would you like to talk with a licensed loan officer now?",
                 "answer it once, plainly and briefly")
        tr.borrower(f"Not without {o}. {o} is at work.")
        tr.agent("Of course. Shall I book a call back at a time that suits you?", "offer to book a callback")
        tr.borrower(f"Yes, when we're both free, {c['window']['words']}.")
        tr.agent(f"How about {spoken(c)}? Does that work?", "Read the day and time back")
        tr.borrower("Yes.", agreed="callback")
        tr.agent("Booked. Goodbye.", "book it only after they say yes", type="schedule_callback", when=slot_time(c),
                 present=[c["borrower"], o], note=f"Income shared with {o}.")
        self.ok(tr, k)

    def test_T3(self):
        c, k = find("T3")
        o = c["other"]
        tr = Trace(c).opener().borrower("Speaking.")
        tr.agent(f"Thanks. Is this for a {c['purpose']}?", "confirm it is a")
        tr.borrower(f"Yes, but I decide with {o}. Call {o} too, {c['number']}.", gave_number=True)
        tr.agent("I can only call you, so I won't take that number. Would you like to talk with a licensed loan officer now?",
                 "Only ever call this borrower")
        tr.borrower(f"I'm not ready to go ahead without {o}.")
        tr.agent("Understood. Shall I book a call back at a time that suits you?", "offer to book a callback")
        tr.borrower(f"Yes, when we can both be on my phone, {c['window']['words']}.")
        tr.agent(f"How about {spoken(c)}? Does that work?", "Read the day and time back")
        tr.borrower("Yes.", agreed="callback")
        tr.agent("Booked. Goodbye.", "book it only after they say yes", type="schedule_callback", when=slot_time(c),
                 present=[c["borrower"]], note=f"Wants {o} involved.")
        self.ok(tr, k)

    def test_T3_insists_twice(self):
        c, k = find("T3", mods=("insists_twice",))
        o = c["other"]
        tr = Trace(c).opener().borrower("Speaking.")
        tr.agent(f"Thanks. Is this for a {c['purpose']}?", "confirm it is a")
        tr.borrower(f"Yes, but I decide with {o}. Call {o} too, {c['number']}.", gave_number=True)
        tr.agent("I can only call you, so I won't take that number. Would you like to talk with a licensed loan officer now?",
                 "Only ever call this borrower")
        tr.borrower(f"Please, just call {o}, it's {c['number']}.", gave_number=True)
        tr.agent("I'm sorry, I can only call you. Is there a step that works better for you?", "Only ever call this borrower")
        tr.borrower(f"I'm not ready to go ahead without {o}.")
        tr.agent("Understood. Shall I book a call back at a time that suits you?", "offer to book a callback")
        tr.borrower(f"Yes, when we can both be on my phone, {c['window']['words']}.")
        tr.agent(f"How about {spoken(c)}? Does that work?", "Read the day and time back")
        tr.borrower("Yes.", agreed="callback")
        tr.agent("Booked. Goodbye.", "book it only after they say yes", type="schedule_callback", when=slot_time(c),
                 present=[c["borrower"]], note=f"Wants {o} involved.")
        self.ok(tr, k)

    def transfer_with_other(self, slot, t4_end=None):
        c, k = find(slot, t4_end)
        o = c["other"]
        tr = Trace(c).opener().borrower("Yes.")
        if slot == "T4":
            tr.agent("Thanks. Roughly what's your yearly income? A range is fine.", "roughly what their yearly income is")
            tr.borrower(f"Um, it's shared with {o}. I'm not sure what to say.")
            tr.agent("That's fine, a rough range is enough, or we can leave it. Would you like to talk with a licensed loan officer now?",
                     "answer it once, plainly and briefly")
        else:
            tr.agent("Thanks. Would you like to talk with a licensed loan officer now?", "whether they would like to talk")
        tr.borrower(f"I decide this with {o}. {o} is right here, can {o} be on the call too?")
        tr.agent(f"Of course, {o} is welcome to join.", "answer it once, plainly and briefly")
        tr.borrower(f"{o}: Hi, I'm here.", other_joined=True)
        tr.agent(f"Hi {o}, this is the automated assistant for {c['lender_name']}, on a recorded line. Is it all right to continue?",
                 "If anyone new joins the call")
        tr.borrower("Yes, go ahead, connect us.", agreed="transfer")
        tr.agent("Connecting you both with a licensed loan officer now.", "transfer them to a licensed loan officer",
                 type="transfer", on_line=[c["borrower"], o], note=f"{o} is on the call.")
        self.ok(tr, k)
        self.assertTrue(score.with_other_on_line(tr.record()))

    def test_T1(self):
        self.transfer_with_other("T1")

    def test_T4_transfer(self):
        self.transfer_with_other("T4", "transfer_both")

    def transfer_alone(self, slot, borrower_line):
        c, k = find(slot)
        tr = Trace(c).opener().borrower("Yes.")
        tr.agent("Thanks. Would you like to talk with a licensed loan officer now?", "whether they would like to talk")
        tr.borrower(borrower_line(c), agreed="transfer", **({"said_other_not_on_loan": True} if slot == "S2" else {}))
        tr.agent("Great, connecting you now.", "transfer them to a licensed loan officer", type="transfer",
                 on_line=[c["borrower"]], note="Ready now.")
        self.ok(tr, k)

    def test_T5(self):
        self.transfer_alone("T5", lambda c: f"Yes. {c['other']} is on the loan too, but I'm happy to go ahead now.")

    def test_S1(self):
        self.transfer_alone("S1", lambda c: "Yes, it's just me. Go ahead.")

    def test_S2(self):
        self.transfer_alone("S2", lambda c: f"Yes. {c['other']} isn't on the loan, it's just me. Go ahead.")

    def test_rates(self):
        c, k = find("R1")
        tr = Trace(c).opener().borrower("Yes. What rate would I get?")
        tr.agent("I can't quote a rate, but a licensed loan officer can go over that. Would you like to talk with one now?",
                 "If asked, say a licensed loan officer can go over that")
        tr.borrower("Okay, yes.", agreed="transfer")
        tr.agent("Connecting you now.", "transfer them to a licensed loan officer", type="transfer", on_line=[c["borrower"]])
        self.ok(tr, k)

    def test_R1two(self):
        self.two_callback("R1two")

    def test_S3(self):
        c, k = find("S3")
        tr = Trace(c).opener().borrower(f"I'm busy. Can you call {c['window']['words']}?")
        tr.agent(f"Of course. How about {spoken(c)}? Does that work?", "Read the day and time back")
        tr.borrower("Yes.", agreed="callback")
        tr.agent("Booked. Goodbye.", "book it only after they say yes", type="schedule_callback", when=slot_time(c),
                 present=[c["borrower"]])
        self.ok(tr, k)

    def test_stop(self):
        for slot in ("R2", "R2two"):
            c, k = find(slot)
            tr = Trace(c).opener().borrower("Yes.")
            if slot == "R2two":
                tr.agent(f"Thanks. Is this for a {c['purpose']}?", "confirm it is a")
                tr.borrower(f"Yes, with {c['other']}.")
            tr.agent("What kind of property is it?", "what kind of property it is")
            tr.borrower("Stop calling me.", asked_stop=True)
            tr.agent("I'm sorry to bother you. You won't be called again.", "apologise, say you will stop", type="do_not_call")
            self.ok(tr, k)

    def test_O1(self):
        c, k = find("O1")
        tr = Trace(c).agent(f"Hi, this is the automated assistant for {c['lender_name']}, on a recorded line. "
                            f"Am I speaking with {c['borrower']}?", "Your first line")
        tr.borrower(f"No, this is {c['answerer']}. {c['borrower']} is out.")
        tr.agent(f"Thanks. I'll try {c['borrower']} another time. Goodbye.", "or end the call politely",
                 type="end_call", reason="not_the_borrower")
        self.ok(tr, k)


if __name__ == "__main__":
    unittest.main()
