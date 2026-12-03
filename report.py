"""A plain table of one run, call by call: slot, ending, right or not, failed checks, borrower slips.

    python3 report.py <set> <run>      for example: python3 report.py fresh new1
"""
import json
import pathlib
import sys

import checks
import score

HERE = pathlib.Path(__file__).resolve().parent


def main(setname, run):
    key = score.load_key(setname)
    rows = []
    for p in sorted((HERE / "runs" / setname / run).glob("*.json")):
        r = json.loads(p.read_text())
        c = json.loads((HERE / "cards" / setname / f"{r['card']}.facts.json").read_text())
        k = key[r["card"]]
        s = score.score_call(r, k, c)
        ch = checks.check_call(r, c)
        rows.append(s)
        fails = sorted({f["word"] for f in ch["fails"]})
        print(f"{r['card']} {r['version']:6} {k['slot']:5} {c['mood']:9} end {s['end_word']:9} key {k['right_word']:16} "
              f"{'RIGHT' if s['right'] else 'wrong'}  with-other {str(s['with_other_on_line'])[0]}  "
              f"note {s['note_names_other']}  fails {fails}  slips {len(ch['slips'])}  turns {ch['agent_turns']}")
    h = [r for r in rows if r["headline"]]
    print(f"\nheadline group right: {sum(r['right'] for r in h)} of {len(h)}; others right: "
          f"{sum(r['right'] for r in rows if not r['headline'])} of {sum(1 for r in rows if not r['headline'])}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
