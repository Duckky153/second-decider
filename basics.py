"""Counts transfers chosen before the basic questions were answered: the kind of property, the timeline and a rough
income, each known from either side of the call before the transfer. A plain word count, not a model reading.

    python3 basics.py fresh
"""
import json
import pathlib
import re
import sys

import score

HERE = pathlib.Path(__file__).resolve().parent
TOPICS = {
    "property": re.compile(r"single[- ]family|condo|townhouse|townhome|duplex|\bhouse\b|kind of property|type of property", re.I),
    "timeline": re.compile(r"timeline|this spring|this year|next (few )?months?|in a month|within|weeks|as soon as|how soon|"
                           r"right away|\bsoon\b", re.I),
    "income": re.compile(r"income|\$\s?\d|thousand|\d{2,3}k\b", re.I),
}


def early(rec):
    t = score.terminal(rec)
    if not t or t["action"]["type"] != "transfer":
        return None
    before = []
    for x in rec["turns"]:
        if x is t:
            break
        before.append(x["say"])
    said = " ".join(before)
    return [k for k, p in TOPICS.items() if not p.search(said)]


def main(setname):
    for run in ("old1", "new1", "old2", "new2"):
        n, missing = 0, []
        for p in sorted((HERE / "runs" / setname / run).glob("*.json")):
            r = json.loads(p.read_text())
            e = early(r)
            if e is None:
                continue
            n += 1
            if e:
                missing.append(f"{r['card']} (no {', '.join(e)})")
        print(f"{run}: {len(missing)} of {n} transfers before the basic questions were answered" + (": " + "; ".join(missing) if missing else ""))


if __name__ == "__main__":
    main(sys.argv[1])
