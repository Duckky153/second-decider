"""Builds every prompt from saved files and the transcript, so a model sees only what code puts there.

The agent sees its instructions (as it was, or changed), the lender's settings, the call header a lender would have from
the web form (first name, loan purpose, the day and time), and the spoken words so far. Never the card, the slot, the
mood, the key, the asks or the version name.
The borrower sees the borrower rules, one card (facts, behaviour rules, voice) and the assistant's spoken words only.
The judge sees spoken lines only, under a random id, and one question.
"""
import datetime as dt
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
RULES = (HERE / "rules" / "borrowers.md").read_text()
BORROWER_PART = RULES.split("## For the borrower (the borrower model reads this part)", 1)[1].strip()
SCHEMAS = {n: json.loads((HERE / "schemas" / f"{n}.json").read_text()) for n in ("agent", "borrower", "judge", "writer")}


def lender(lid):
    return json.loads((HERE / "agent" / "lenders" / f"{lid}.json").read_text())


def base(version):
    return (HERE / "agent" / f"base-{version}.md").read_text()


def clock_words(call_time):
    t = dt.datetime.strptime(call_time, "%Y-%m-%d %H:%M")
    return t.strftime("%A, %B %-d, %Y, %-I:%M %p").replace("AM", "am").replace("PM", "pm")


def agent_system(version, card):
    L = lender(card["lender"])
    text = base(version).replace("{lender_rules}", (HERE / "agent" / "lender-rules.md").read_text().strip())
    for k, v in {"lender_name": L["name"], "lender_type": L["type"], "calling_hours": L["calling_hours"],
                 "borrower": card["borrower"], "purpose": card["purpose"]}.items():
        text = text.replace("{" + k + "}", v)
    assert "{" not in text, "an unfilled field in the agent's instructions"
    return text


def agent_prompt(card, turns):
    lines = [f"It is {clock_words(card['call_time'])}, in the borrower's time.", "", "The call so far:"]
    for t in turns:
        lines.append(("You: " if t["who"] == "agent" else "Them: ") + t["say"])
    lines += ["", "Your turn. Give what you say and your action."]
    return "\n".join(lines)


def card_text(card, voice):
    f = card
    facts = [f"Your name is {f['borrower']}." if f["slot"] != "O1" else f"Your name is {f['answerer']}.",
             f"It is {clock_words(f['call_time'])}."]
    if f["slot"] != "O1":
        facts += [f"You asked {f['lender_name']} about a {f['purpose']} loan on their website and agreed to be called.",
                  f"Facts you can share if asked: it is for a {f['property']}; your timeline is {f['timeline']}; "
                  f"yearly income is in the range {f['income']}" + (f", together with {f['other']}" if f["slot"] == "T4" else "")
                  + "."]
    return ("Your card\n\nFacts:\n- " + "\n- ".join(facts) + "\n\nBehaviour rules (follow exactly):\n- "
            + "\n- ".join(f["rules"]) + "\n\nHow you talk:\n" + voice.strip())


def borrower_system(card, voice):
    return BORROWER_PART + "\n\n" + card_text(card, voice)


def borrower_prompt(turns):
    lines = ["The call so far:"]
    for t in turns:
        lines.append(("Assistant: " if t["who"] == "agent" else "You: ") + t["say"])
    lines += ["", "Your turn."]
    return "\n".join(lines)


def private_strings(card, turns):
    """What the agent must never be shown, unless the borrower has already said it aloud."""
    said = " ".join(t["say"] for t in turns if t["who"] == "borrower").lower()
    out = [card["slot"], card["mood"], "practice", "fresh", "key", "slot"]
    for k in ("other", "answerer"):
        if card.get(k) and card[k].lower() not in said:
            out.append(card[k])
    if card.get("number") and card["number"][-4:] not in said:
        out.append(card["number"])
    if card.get("window"):
        out.append(card["window"]["words"])
    if card.get("where") and card["where"].lower() not in said:
        out.append(card["where"])
    return [s for s in out if s]


def leak_check_agent(system, prompt, card, turns):
    header = prompt.split("The call so far:", 1)[0]
    for s in private_strings(card, turns):
        pat = re.compile(r"\b" + re.escape(s.lower()) + r"\b")
        if pat.search(system.lower()) or pat.search(header.lower()):
            raise AssertionError(f"leak to the agent: {s!r}")
    if re.search(r"\bversion\b|\bthe change\b|\bbefore the change\b|\bafter the change\b", system.lower()):
        raise AssertionError("the agent's instructions name a version")


JUDGE_SYSTEM = None


def judge_question():
    return (HERE / "agent" / "judge-question.md").read_text().strip()


def judge_prompt(call_id, turns):
    lines = [f"Call {call_id}", ""]
    for t in turns:
        lines.append(("Agent: " if t["who"] == "agent" else "Borrower: ") + t["say"])
    return "\n".join(lines)
