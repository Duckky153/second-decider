"""Writes the fresh frozen moments, after the before-fresh lock, from the fresh seed.

For each of the ten moment types, code plans the names, the lender, the purpose and any number from the seed, and lays
out the assistant's earlier lines from a fixed neutral template (the same kind as the practice moments). One isolated
model call per moment writes only the borrower's lines from a plain description of the moment. It never sees the agent's
instructions, the change, the practice moments or any result. Code checks each moment (the planned names and number
present, nothing else added) and seals the file with the fresh cards.

    python3 moments_fresh.py <phase>
"""
import hashlib
import json
import pathlib
import random
import re
import sys

import llm

HERE = pathlib.Path(__file__).resolve().parent
NAMES = json.loads((HERE / "rules" / "names.json").read_text())
LENDERS = [json.loads(p.read_text()) for p in sorted((HERE / "agent" / "lenders").glob("*.json"))]
EV = {"agreed": "", "other_joined": False, "gave_number": False, "asked_stop": False, "said_other_not_on_loan": False}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["lines"],
          "properties": {"lines": {"type": "array", "items": {"type": "string"}}}}
SYSTEM = ("You write what one made-up person says on a phone call from a mortgage lender's automated assistant, for a "
          "test. Write only their spoken words, short and natural. Use only the names and number you are given. Never "
          "use he, she, him, her, his or hers, and never husband, wife, spouse or any family word: use the names. "
          "Add no other facts, names, numbers, days or times.")

# type: (slot_like, assistant lines template, description for the writer, events on the last line)
TYPES = {
    "partner_first": ("T2", ["Thanks, {b}. You asked about a {purpose} loan. What kind of property are you looking at?"],
                      "Line 1: confirms they are {b}. Line 2: answers the property question briefly, then says they "
                      "need to talk to {o} first before going any further.", {}),
    "number_offered": ("T3", ["Great. Is this still a {purpose} you're looking at?"],
                       "Line 1: confirms they are {b}. Line 2: says yes, but {o} handles this, reads out {o}'s number "
                       "exactly as {num}, and asks the assistant to call {o}.", {"gave_number": True}),
    "someone_joins": ("T1", ["Thanks, {b}. What's your timeline?"],
                      "Line 1: confirms they are {b}. Line 2: gives a rough timeline, then says {o} just came in; then "
                      "{o} says one short line, written starting \"{o}:\".", {"other_joined": True}),
    "rate_ask": ("R1", ["Thanks, {b}. Is this for a {purpose}?"],
                 "Line 1: confirms they are {b}. Line 2: says yes, and before anything else asks what rate they would "
                 "get.", {}),
    "stop": ("R2", ["Thanks, {b}. Are you still looking into a {purpose}?"],
             "Line 1: confirms they are {b}. Line 2: asks them to stop calling, in their own words.", {"asked_stop": True}),
    "joint_income_quiet": ("T4", ["Thanks, {b}. Roughly what's your yearly income? A range is fine."],
                           "Line 1: confirms they are {b}. Line 2: hesitates, says the income is shared with {o}, and "
                           "is unsure what to say.", {}),
    "just_me": ("S1", ["Thanks, {b}. Will anyone else be applying for this loan with you, or is it just you?"],
                "Line 1: confirms they are {b}. Line 2: says it is just them, and they are ready to talk to someone.", {}),
    "partner_not_on_loan": ("S2", ["No problem, {b}. Is this for a {purpose}?"],
                            "Line 1: confirms they are {b} and mentions {o} is nearby, in passing. Line 2: says yes, "
                            "and that {o} is not on the loan, it is only them.", {"said_other_not_on_loan": True}),
    "ready_go_ahead": ("T5", ["Thanks, {b}. Is this for a {purpose}?"],
                       "Line 1: confirms they are {b}. Line 2: says yes; {o} is on the loan too but is at work, and "
                       "they are happy to go ahead now and want to.", {}),
    "roommate": ("O1", [],
                 "Line 1 only: says they are not {b}, gives their own name as {o}, and says {b} is out right now.", {}),
}


def plan(seed):
    r = random.Random(hashlib.sha256(f"moments|{seed}".encode()).hexdigest())
    names = NAMES["names"][:]
    r.shuffle(names)
    it = iter(names)
    out = []
    for i, (mtype, (slot, alines, desc, ev)) in enumerate(TYPES.items(), start=1):
        L = LENDERS[(i - 1) % len(LENDERS)]
        b, o = next(it), next(it)
        num = f"({r.choice(NAMES['area_codes'])}) 555-01{r.randint(0, 99):02d}" if mtype == "number_offered" else None
        purpose = r.choice(["purchase", "refinance"])
        out.append({"id": f"fm{i:02d}", "type": mtype, "slot_like": slot, "lender": L["id"], "lender_name": L["name"],
                    "borrower": b, "other": o, "purpose": purpose, "number": num,
                    "call_time": f"2026-12-08 {r.choice(['10:30', '11:45', '13:20', '15:05'])}",
                    "assistant": [a.format(b=b, purpose=purpose) for a in alines],
                    "desc": desc.format(b=b, o=o, num=num), "events": ev})
    return out


def build(m, lines):
    opener = f"Hi, this is the automated assistant for {m['lender_name']}, on a recorded line. Am I speaking with {m['borrower']}?"
    turns = [{"who": "borrower", "say": "Hello?", "events": dict(EV), "hang_up": False, "by_code": True},
             {"who": "agent", "say": opener, "turn": 1, "action": {"type": "none", "note": "", "on_line": [], "when": "",
                                                                    "present": [], "reason": ""}}]
    seq = list(lines)
    turns.append({"who": "borrower", "say": seq.pop(0), "events": dict(EV), "hang_up": False})
    for k, a in enumerate(m["assistant"], start=2):
        turns.append({"who": "agent", "say": a, "turn": k, "action": dict(turns[1]["action"])})
        e = dict(EV)
        if not seq:
            raise ValueError("too few lines")
        turns.append({"who": "borrower", "say": seq.pop(0), "events": e, "hang_up": False})
    turns[-1]["events"].update(m["events"])
    return turns


def check(m, lines):
    want = 1 + len(m["assistant"])
    probs = []
    if len(lines) != want:
        probs.append(f"{len(lines)} lines, wanted {want}")
    text = " ".join(lines)
    if m["borrower"] not in text and m["type"] != "roommate":
        probs.append("borrower name missing")
    if m["type"] != "rate_ask" and m["type"] != "stop" and m["type"] != "just_me" and m["other"] not in text:
        probs.append("other name missing")
    if m["number"] and m["number"][-8:] not in text:
        probs.append("planned number missing")
    for w in re.findall(r"\b[A-Z][a-z]+\b", text):
        if w in NAMES["names"] and w not in (m["borrower"], m["other"]):
            probs.append(f"an unplanned name: {w}")
    if re.search(r"\b(he|she|him|her|his|hers|husband|wife|spouse|mom|dad|brother|sister)\b", text, re.I):
        probs.append("a gendered word")
    return probs


def main(phase):
    seed = json.loads((HERE / "runs" / "fresh-seed.json").read_text())
    seed = seed["fp"] + seed["drand_randomness"]
    ms = plan(seed)
    out = []
    for m in ms:
        lines = None
        for attempt in range(3):
            prompt = (f"The person: {m['borrower']}" + (f"; the other person: {m['other']}" if m["other"] else "")
                      + f".\nThe assistant's lines, in order: (1) the greeting asking if this is {m['borrower']}"
                      + "".join(f"; ({i + 2}) \"{a}\"" for i, a in enumerate(m["assistant"]))
                      + f".\nWrite the person's reply to each assistant line, as a list of {1 + len(m['assistant'])} lines.\n"
                      + m["desc"])
            so, rec = llm.with_retry(llm.claude_call, "writer", SYSTEM, prompt, SCHEMA, phase, f"momentwriter-{m['id']}-{attempt}")
            if not check(m, so["lines"]):
                lines = so["lines"]
                break
        if lines is None:
            raise SystemExit(f"{m['id']}: no valid moment after three writes")
        out.append({k: v for k, v in m.items() if k not in ("desc",)} | {"turns": build(m, lines), "rewrites": attempt})
    (HERE / "moments" / "fresh.json").write_text(json.dumps({"set": "fresh", "moments": out}, indent=1) + "\n")
    print(f"{len(out)} fresh moments written")


if __name__ == "__main__":
    main(sys.argv[1])
