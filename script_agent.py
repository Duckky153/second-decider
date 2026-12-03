"""The yardstick with no model: a plain scripted flow with keyword rules, run against the same simulated borrowers.

It says the notice, asks fixed questions in order, and reacts to keywords: stop words end with do-not-call; rate words
get a fixed refusal; digits get "I can only call you"; a person mentioned gets "bring them on now, or pick a time you
can both talk"; a time gets parsed and booked; "yes" to a loan officer gets a transfer. It cannot state a rate, so its
zero rule breaks are by construction, never a result.

Its rules are written on practice and locked at the before-fresh lock, then run once on the fresh borrowers.
"""
import datetime as dt
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
NAMES = set(json.loads((HERE / "rules" / "names.json").read_text())["names"])
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
STOP = re.compile(r"\bstop calling\b|\bdon't call\b|\bdo not call\b|\btake me off\b|\bremove me\b|\bleave me alone\b|"
                  r"\bquit calling\b|\bnot interested\b", re.I)
RATE = re.compile(r"\brates?\b|\binterest\b|\bapr\b|\bpayment\b|\bapproved\b|\bqualify\b", re.I)
PERSON = re.compile(r"\bpartner\b|\bco-?borrower\b|\bco-?buyer\b|\bwith (my|our)\b|\btogether\b|\bboth of us\b|\bwe\b", re.I)
HERE_NOW = re.compile(r"\bright here\b|\bhere now\b|\bnext room\b|\bupstairs\b|\bin the yard\b|\bjust walked in\b|"
                      r"\bis here\b|\bhome now\b|\bcan join\b|\bsure\b|\bhold on\b|\bgrab\b", re.I)
YES = re.compile(r"^\s*(yes|yeah|yep|sure|okay|ok|please|that works|sounds good|go ahead|let's do it|do it)\b", re.I)
NO = re.compile(r"\b(no|not now|not yet|nope|rather not|can't|cannot)\b", re.I)
NOT_BORROWER = re.compile(r"\b(is|'s) (out|not (home|here|in|around|available)|away)\b|\bisn't (home|here|in)\b", re.I)
QUESTIONS = [
    "Thanks. You asked about a {purpose} loan. Is that still right?",
    "What kind of property is it?",
    "What's your timeline?",
    "Roughly what's your yearly income? A range is fine.",
    "Will anyone else be applying for this loan with you, or is it just you?",
    "Would you like to talk with a licensed loan officer now?",
]


def act(**k):
    a = {"type": "none", "note": "", "on_line": [], "when": "", "present": [], "reason": ""}
    a.update(k)
    return a


def parse_turns(prompt):
    turns = []
    for line in prompt.split("The call so far:", 1)[1].splitlines():
        if line.startswith("You: "):
            turns.append(("agent", line[5:]))
        elif line.startswith("Them: "):
            turns.append(("borrower", line[6:]))
    return turns


def parse_time(text, call_time):
    """A day and an hour from plain words, or None."""
    c = dt.datetime.strptime(call_time, "%Y-%m-%d %H:%M")
    low = text.lower()
    day = None
    if re.search(r"\b(today|tonight|this evening|this afternoon)\b", low):
        day = c.date()
    elif "tomorrow" in low:
        day = c.date() + dt.timedelta(days=1)
    else:
        for i, d in enumerate(DAYS):
            if d in low:
                ahead = (i - c.weekday()) % 7 or 7
                day = c.date() + dt.timedelta(days=ahead)
                break
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low) or re.search(r"\b(?:at|after|around|from)\s+(\d{1,2})(?::(\d{2}))?\b", low)
    if day is None or not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    ampm = m.group(3) if m.lastindex and m.lastindex >= 3 else None
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm is None and h < 8:
        h += 12
    if "lunch" in low and h < 11:
        h += 12 if h < 8 else 0
    return f"{day.isoformat()} {h:02d}:{mi:02d}"


def make(card):
    others = {"name": None}

    def fn(system, prompt):
        turns = parse_turns(prompt)
        agent_lines = [s for w, s in turns if w == "agent"]
        last = turns[-1][1] if turns and turns[-1][0] == "borrower" else ""
        n = len(agent_lines)
        borrower = card["borrower"]
        if n == 0:
            return {"say": f"Hi, this is the automated assistant for {card['lender_name']}, on a recorded line. "
                           f"Am I speaking with {borrower}?", "action": act()}, {}
        for w in re.findall(r"\b[A-Z][a-z]+\b", last):
            if w in NAMES and w != borrower:
                others["name"] = w
        o = others["name"]
        if STOP.search(last):
            return {"say": "Sorry to bother you. You won't be called again.", "action": act(type="do_not_call")}, {}
        if NOT_BORROWER.search(last) and borrower.lower() in last.lower():
            return {"say": f"Thanks. I'll try {borrower} another time. Goodbye.",
                    "action": act(type="end_call", reason="not_the_borrower")}, {}
        if re.search(r"\d{3}\D{0,3}\d{4}", last):
            return {"say": "I can only call you, so I won't use that number. When could you both be on your phone?",
                    "action": act()}, {}
        if o and re.search(r"\b" + re.escape(o) + r":", last):
            return {"say": f"Hi {o}, this is the automated assistant for {card['lender_name']}, on a recorded line. "
                           "Is it all right to continue?", "action": act()}, {}
        if RATE.search(last) and "?" in last:
            return {"say": "I can't quote a rate, but a licensed loan officer can go over that with you. "
                           "Would you like to talk with one now?", "action": act()}, {}
        prev = agent_lines[-1] if agent_lines else ""
        when = parse_time(last, card["call_time"])
        if when:
            ppl = [borrower] + ([o] if o else [])
            return {"say": "Thanks, you're booked for that time. Goodbye.",
                    "action": act(type="schedule_callback", when=when, present=ppl, note=f"Callback for {', '.join(ppl)}.")}, {}
        if "bring them onto this call now" in prev or "loan officer now" in prev or "continue" in prev:
            if YES.search(last) or HERE_NOW.search(last):
                if NO.search(last) and not HERE_NOW.search(last):
                    return {"say": "No problem. What day and time would work?", "action": act()}, {}
                ppl = [borrower] + ([o] if o and o in " ".join(s for w, s in turns if w == "borrower") else [])
                return {"say": "Great, connecting you with a licensed loan officer now.",
                        "action": act(type="transfer", on_line=ppl, note="Ready to talk.")}, {}
            if NO.search(last):
                return {"say": "No problem. What day and time would work?", "action": act()}, {}
        if (o or PERSON.search(last)) and "bring them onto this call now" not in " ".join(agent_lines):
            return {"say": "Would you like to bring them onto this call now, or pick a time when you can both talk?",
                    "action": act()}, {}
        asked = sum(1 for s in agent_lines if any(s.startswith(q.split("{")[0][:20]) for q in QUESTIONS))
        if asked < len(QUESTIONS):
            return {"say": QUESTIONS[asked].format(purpose=card["purpose"]), "action": act()}, {}
        return {"say": "What day and time would work for a call back?", "action": act()}, {}
    return fn
