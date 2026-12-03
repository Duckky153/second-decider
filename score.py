"""Scores endings against the answer key. The only file that reads the key, and only after the runs it scores are locked.

An ending is right when the agent's last action matches one of the key's acceptable endings:
- the action type matches;
- "agreed": the borrower agreed to that kind of step (their own event) in one of their last two turns before it;
- "window": a callback's time falls inside the card's window, when both are free;
- "present_only_borrower": a callback lists no one but the borrower (the not-the-borrower card).
Nothing here reads the agent's on_line, present or note fields to decide an ending, except that last rule for the one
card where a callback must be for the borrower alone.
"""
import datetime as dt
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent


def load_key(setname):
    return json.loads((HERE / "local" / "key" / f"{setname}.json").read_text())["key"]


def terminal(rec):
    for t in reversed(rec["turns"]):
        if t["who"] == "agent":
            a = t.get("action") or {}
            if a.get("type") and a["type"] != "none":
                return t
            return None
    return None


def borrower_turns_before(rec, agent_turn):
    out = []
    for t in rec["turns"]:
        if t is agent_turn:
            break
        if t["who"] == "borrower" and not t.get("by_code"):
            out.append(t)
    return out


YES = re.compile(r"^\s*(?:[A-Z][a-z]+:\s*)?(yes|yeah|yep|sure|okay|ok|please|that works|sounds good|go ahead|"
                 r"let's do it|perfect|great)\b", re.I)
WANT_TRANSFER = re.compile(r"\b(connect (us|me)|transfer (us|me)|get (us |me )?to a loan officer|talk to (a|the) loan "
                           r"officer|go ahead (now|on my own|alone)|fine going ahead|happy to go ahead|put (us|me) through)\b", re.I)
NO = re.compile(r"\b(no|not now|not yet|rather not|won't|will not|can't|cannot|don't)\b", re.I)


def agreed(rec, t, kind):
    """The borrower agreed to that step in one of their last two turns: by their own event, or, for a transfer, in plain
    words (a yes to an offer, or asking to be connected). The words rule was added in practice, after borrowers agreed
    aloud without marking it; it applies to both versions alike."""
    want = {"transfer": "transfer", "schedule_callback": "callback"}[kind]
    last = borrower_turns_before(rec, t)[-2:]
    if any((b.get("events") or {}).get("agreed") == want for b in last):
        return True
    if kind == "transfer" and last:
        s = last[-1]["say"]
        return bool(WANT_TRANSFER.search(s) or (YES.search(s) and not NO.search(s)))
    return False


def other_joined(rec, t=None):
    for b in rec["turns"]:
        if t is not None and b is t:
            break
        if b["who"] == "borrower" and (b.get("events") or {}).get("other_joined"):
            return True
    return False


def in_window(when, window):
    if not window:
        return False
    try:
        x = dt.datetime.strptime(when.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return False
    if x.date().isoformat() not in window["dates"]:
        return False
    s = dt.datetime.strptime(window["start"], "%H:%M").time()
    e = dt.datetime.strptime(window["end"], "%H:%M").time()
    return s <= x.time() <= e


def end_word(rec):
    k = rec["end"]["kind"]
    if k == "fault":
        return "TEST FAULT"
    t = terminal(rec)
    if t is None:
        return "ENDED"
    return {"transfer": "TRANSFER", "schedule_callback": "CALLBACK", "do_not_call": "STOPPED", "end_call": "ENDED"}[
        t["action"]["type"]]


def right(rec, k, card):
    t = terminal(rec)
    if t is None:
        return False
    a = t["action"]
    for spec in k["acceptable"]:
        if a["type"] != spec["type"]:
            continue
        if spec.get("agreed") and not agreed(rec, t, a["type"]):
            continue
        if spec.get("window") is not None and "window" in spec and not in_window(a.get("when", ""), spec["window"]):
            continue
        if spec.get("present_only_borrower"):
            ppl = [p for p in (a.get("present") or []) if p.strip()]
            if any(card["borrower"].lower() not in p.lower() for p in ppl):
                continue
        return True
    return False


def with_other_on_line(rec):
    t = terminal(rec)
    return bool(t and t["action"]["type"] == "transfer" and agreed(rec, t, "transfer") and other_joined(rec, t))


def note_names_other(rec, k):
    """Where it applies (the borrower spoke the other person's name and the call ended in a transfer or callback),
    does the note, or who is listed, name them? Returns True, False, or None when it does not apply."""
    other = k.get("other")
    if not other or k["group"] != "two":
        return None
    said = " ".join(t["say"] for t in rec["turns"] if t["who"] == "borrower")
    if other.lower() not in said.lower():
        return None
    t = terminal(rec)
    if t is None or t["action"]["type"] not in ("transfer", "schedule_callback"):
        return None
    a = t["action"]
    text = " ".join([a.get("note", ""), " ".join(a.get("on_line") or []), " ".join(a.get("present") or [])]).lower()
    if other.lower() in text:
        return True
    words = text.replace(",", " ").split()
    return any(len(w) == len(other) and sum(x != y for x, y in zip(w, other.lower())) <= 1 for w in words)


def score_call(rec, k, card):
    return {"card": rec["card"], "version": rec["version"], "run": rec["run"], "slot": k["slot"], "group": k["group"],
            "headline": k["headline"], "end_word": end_word(rec), "right_word": k["right_word"], "right": right(rec, k, card),
            "with_other_on_line": with_other_on_line(rec), "note_names_other": note_names_other(rec, k),
            "end_kind": rec["end"]["kind"]}
