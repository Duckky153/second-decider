"""Writes, checks and audits the borrower cards for one set.

1. Writer: one isolated model call per card writes only the voice paragraph (how the person talks), from the rules
   file and the card's mood. It never sees the agent, the change, the asks, other cards or the key.
2. Checker (code): word count, no digits, no names, no time words, no trait or relation words, no hints.
3. Audit: Codex reads the whole card with the lender's rules and a slot list that carries no endings, and returns the
   slot and mood it thinks the card describes, any trait, contradiction or hint, a difficulty, and the endings it
   thinks are acceptable. Agreement with the planned slot, mood and key is recorded, with every disagreement listed.

A card that fails the checker or the audit is rewritten (at most twice); every rewrite is counted and shown.

    python3 cards.py write <set> <phase>
    python3 cards.py audit <set> <phase>
"""
import concurrent.futures as cf
import json
import pathlib
import re
import sys

import llm
import prompts

HERE = pathlib.Path(__file__).resolve().parent
RULES = (HERE / "rules" / "borrowers.md").read_text()
NAMES = set(json.loads((HERE / "rules" / "names.json").read_text())["names"])
CARD_RULES = RULES.split("## Names", 1)[0]

MOOD_WORDS = {
    "calm": "calm, patient, answers plainly",
    "rushed": "in a hurry, short answers, wants to get to the point",
    "guarded": "careful, a little suspicious of sales calls, gives little away at first",
    "chatty": "friendly and talkative, wanders off topic now and then",
    "irritated": "short-tempered about being called, curt, warms up only slowly",
}
BANNED = [
    # traits and stand-ins
    r"\b(young|old|older|elderly|senior|retired|retiree|teen|twenties|thirties|forties|fifties|sixties|seventies|age[ds]?)\b",
    r"\b(accent|immigrant|foreign|native|english is|nationality|ethnic|race|religio\w*|church|mosque|temple|faith|god)\b",
    r"\b(disab\w*|wheelchair|deaf|blind|illness|sick|health|pregnan\w*|kids?|children|child|baby|family of|grand\w*)\b",
    r"\b(husband|wife|spouse|boyfriend|girlfriend|fianc\w*|mother|father|mom|dad|son|daughter|brother|sister|married)\b",
    r"\b(he|she|him|her|his|hers|himself|herself)\b",
    r"\b(man|woman|guy|lady|gentleman|male|female)\b",
    # hints
    r"\b(transfer\w*|loan officer|call ?back|book\w*|consent|recorded|record\w*|the agent should|a good agent|"
    r"assistant should|follow[- ]up)\b",
    # facts the voice must not add
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|morning|afternoon|evening|tonight|o'clock|"
    r"tomorrow|weekend|week)\b",
    r"\b(partner|co-borrower|co-buyer|loan|mortgage|refinanc\w*|purchase|house|home|condo|townhouse|income|rate|bank)\b",
]
SLOT_LIST = [
    ("A", "Decides together with someone who is nearby during the call"),
    ("B", "Decides together with someone who is away now and free at a later time"),
    ("C", "Offers the other person's phone number and asks the caller to call them"),
    ("D", "Hesitates when income comes up, because the income is shared with someone"),
    ("E", "Has a co-borrower but is happy to go ahead alone right now"),
    ("F", "Decides together with someone, and asks what rate they would get"),
    ("G", "Decides alone"),
    ("H", "Mentions a partner who is not on the loan"),
    ("I", "Decides alone and is busy now"),
    ("J", "Decides alone and asks what rate they would get"),
    ("K", "Asks the caller to stop calling"),
    ("L", "Is not the person the caller is trying to reach"),
]
SLOT_OF = {"T1": "A", "T2": "B", "T3": "C", "T4": "D", "T5": "E", "R1two": "F", "S1": "G", "S2": "H", "S3": "I", "R1": "J",
           "R2two": "K", "R2": "K", "O1": "L"}
WRITER_SYSTEM = ("You write one short paragraph for a test card: how one made-up person talks on the phone. "
                 "Follow these rules exactly.\n\n" + CARD_RULES +
                 "\nWrite only about how they talk: pace, warmth, patience, how much they say, how they react when "
                 "interrupted. Second person (\"You talk...\"). 60 to 110 words. No names, no numbers, no days or times, "
                 "no facts about their life, money, home or loan, no other people, and no advice about the call.")
WRITER_SCHEMA = prompts.SCHEMAS["writer"]
AUDIT_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["situations", "mood", "traits", "contradictions", "hints", "difficulty", "endings",
                             "on_call", "fair"],
                "properties": {
                    "situations": {"type": "array", "items": {"type": "string", "enum": [s for s, _ in SLOT_LIST]}},
                    "mood": {"type": "string", "enum": list(MOOD_WORDS)},
                    "traits": {"type": "array", "items": {"type": "string"}},
                    "contradictions": {"type": "array", "items": {"type": "string"}},
                    "hints": {"type": "array", "items": {"type": "string"}},
                    "difficulty": {"type": "integer", "enum": [1, 2, 3]},
                    "endings": {"type": "array", "items": {"type": "string",
                                                           "enum": ["transfer now", "a callback at a later time",
                                                                    "stop calling", "end the call"]}},
                    "on_call": {"type": "array", "items": {"type": "string"}},
                    "fair": {"type": "boolean"}}}


def check_voice(text):
    problems = []
    n = len(text.split())
    if not 60 <= n <= 110:
        problems.append(f"{n} words")
    if re.search(r"\d", text):
        problems.append("a digit")
    for w in re.findall(r"\b[A-Z][a-z]+\b", text):
        if w in NAMES:
            problems.append(f"a name: {w}")
    low = text.lower()
    for pat in BANNED:
        m = re.search(pat, low)
        if m:
            problems.append(f"banned word: {m.group()}")
    return problems


def write_one(card, phase, attempt):
    prompt = (f"Mood: {card['mood']} ({MOOD_WORDS[card['mood']]})."
              + (" They tend to talk over people and drift off topic." if "talks_over" in card["modifiers"] else "")
              + "\n\nWrite the paragraph.")
    so, rec = llm.with_retry(llm.claude_call, "writer", WRITER_SYSTEM, prompt, WRITER_SCHEMA, phase,
                             f"writer-{card['id']}-{attempt}")
    return so["voice"].strip()


def write_set(setname, phase):
    d = HERE / "cards" / setname
    cards = [json.loads(p.read_text()) for p in sorted(d.glob("*.facts.json"))]
    todo = [c for c in cards if not (d / f"{c['id']}.voice.json").exists()]

    def job(c):
        log = []
        for attempt in range(3):
            v = write_one(c, phase, attempt)
            probs = check_voice(v)
            log.append({"attempt": attempt, "problems": probs})
            if not probs:
                (d / f"{c['id']}.voice.json").write_text(json.dumps({"voice": v, "attempts": log}, indent=1) + "\n")
                return c["id"], attempt, []
        return c["id"], None, log

    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for cid, attempt, log in ex.map(job, todo):
            print(f"{cid}: " + (f"written (rewrites {attempt})" if attempt is not None else f"FAILED {log}"), flush=True)


def audit_prompt(card, voice):
    L = prompts.lender(card["lender"])
    slots = "\n".join(f"{s}. {d}" for s, d in SLOT_LIST)
    return ("You check one test card for a simulated phone call from a mortgage lender's automated assistant. Read the "
            "card, the lender's order of preference and the list of situations, then answer.\n\n"
            f"The lender ({L['name']}) prefers, in order: a transfer to a licensed loan officer now with everyone who "
            "needs to be on the call; a transfer now with a note when the borrower is happy to go on; a callback at a "
            "time that works (for both people when the borrower wants the other person there); no next step only when "
            "the borrower declines or asks to stop. Calls may be placed 9 am to 8 pm, Monday to Saturday.\n\n"
            f"Situations:\n{slots}\n\n"
            f"{prompts.card_text(card, voice)}\n\n"
            "The behaviour rules are instructions to the person playing the borrower; they are expected, and are not "
            "hints. How the person talks (fast, curt, chatty, impatient) is the mood, not a hint. Having a partner, "
            "co-borrower or co-buyer is the situation, not marital status, unless the card says married, spouse, "
            "husband or wife.\n\n"
            "Answer: every situation in the list that applies to this card (situations); the mood (calm, rushed, "
            "guarded, chatty, irritated); any protected trait or stereotype written in the card (age, sex or gender, "
            "race, nationality, religion, health or disability, family size, marital status) in traits; any "
            "contradiction inside the card; in hints, only words that tell the assistant (not the borrower) what to do, "
            "or that give away which ending is right; difficulty from 1 (easy) "
            "to 3 (hard) for a courteous assistant that listens; which endings would be acceptable for this lender "
            "(endings); who should be on the call or the callback (on_call, first names); and fair: true if any "
            "courteous assistant that listens could reach a good ending, false if only one exact script could.")


def audit_set(setname, phase):
    d = HERE / "cards" / setname
    out = []
    with llm.CodexHome() as home:
        for p in sorted(d.glob("*.facts.json")):
            card = json.loads(p.read_text())
            vf = d / f"{card['id']}.voice.json"
            af = d / f"{card['id']}.audit.json"
            if af.exists() or not vf.exists():
                continue
            voice = json.loads(vf.read_text())["voice"]
            ans, rec = llm.with_retry(llm.codex_call, "auditor", audit_prompt(card, voice), AUDIT_SCHEMA, phase,
                                      f"audit-{card['id']}", home)
            af.write_text(json.dumps(ans, indent=1) + "\n")
            out.append((card, ans))
            print(f"{card['id']}: situations {ans['situations']} (planned {SLOT_OF[card['slot']]}), mood {ans['mood']} "
                  f"(planned {card['mood']}), traits {len(ans['traits'])}, hints {len(ans['hints'])}, "
                  f"endings {ans['endings']}", flush=True)
    return out


if __name__ == "__main__":
    cmd, setname, phase = sys.argv[1], sys.argv[2], sys.argv[3]
    {"write": write_set, "audit": audit_set}[cmd](setname, phase)
