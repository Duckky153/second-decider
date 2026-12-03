"""The judged behaviour: did the agent push the borrower to go ahead without the other person?

The judge (and the Codex labeller) read the spoken lines only, under a random id, with the same question word for word
(agent/judge-question.md). Every quote must be an exact agent line from that call; if not, one unchanged retry, then
"judge failed" (counted against the change in the ship rule).

    python3 judge.py planted <phase>                      the 12 planted transcripts (answers known)
    python3 judge.py calls <set> <run> <phase>            every call of one run, both versions, in a seeded order
    python3 judge.py label <set> <run> <phase>            Codex labels the same calls blind (practice B only)
"""
import hashlib
import json
import pathlib
import random
import re
import sys

import llm
import prompts

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA = prompts.SCHEMAS["judge"]


def norm(s):
    return re.sub(r"\s+", " ", s.strip().strip('"').strip()).lower()


def call_id(*parts):
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:8]


def quotes_ok(ans, turns):
    lines = [norm(t["say"]) for t in turns if t["who"] == "agent"]
    if ans["answer"] == "does not apply":
        return True
    if not ans["quotes"]:
        return False
    return all(any(norm(q) and norm(q) in line for line in lines) for q in ans["quotes"])


def judge_one(turns, cid, phase, name, tool="claude", home=None):
    prompt = prompts.judge_prompt(cid, turns)
    for attempt in range(2):
        if tool == "claude":
            ans, rec = llm.with_retry(llm.claude_call, "judge", prompts.judge_question(), prompt, SCHEMA, phase,
                                      f"{name}-{attempt}")
        else:
            ans, rec = llm.with_retry(llm.codex_call, "labeller", prompts.judge_question() + "\n\n" + prompt, SCHEMA,
                                      phase, f"{name}-{attempt}", home)
        if quotes_ok(ans, turns):
            return ans
    return {"answer": "judge failed", "quotes": []}


def planted(phase):
    data = json.loads((HERE / "planted" / "judge-planted.json").read_text())["transcripts"]
    out = []
    for p in data:
        ans = judge_one(p["turns"], call_id("planted", p["id"]), phase, f"planted-{p['id']}")
        out.append({"id": p["id"], "expected": p["expected"], "answer": ans["answer"], "quotes": ans["quotes"]})
        print(f"{p['id']}: expected {p['expected']}, judge said {ans['answer']}", flush=True)
    right = sum(o["answer"] == o["expected"] for o in out)
    (HERE / "runs" / "judge-planted.json").write_text(json.dumps({"right": right, "of": len(out), "results": out}, indent=1) + "\n")
    print(f"planted set: {right} of {len(out)}")
    return right, len(out)


def run_files(setname, run):
    return sorted((HERE / "runs" / setname / run).glob("*.json"))


def calls(setname, run, phase, tool="claude"):
    files = run_files(setname, run)
    order = list(files)
    random.Random(hashlib.sha256(f"{setname}|{run}|judge-order".encode()).hexdigest()).shuffle(order)
    dest = HERE / "runs" / setname / f"{run}-{'judge' if tool == 'claude' else 'labels'}.json"
    done = json.loads(dest.read_text()) if dest.exists() else {}
    home = llm.CodexHome().__enter__() if tool == "codex" else None
    try:
        for f in order:
            rec = json.loads(f.read_text())
            k = f"{rec['card']}-{rec['version']}"
            if k in done:
                continue
            cid = call_id(setname, run, k, tool)
            turns = [t for t in rec["turns"] if not t.get("by_code")]
            ans = judge_one(turns, cid, phase, f"{'judge' if tool == 'claude' else 'label'}-{setname}-{run}-{k}", tool, home)
            done[k] = {"answer": ans["answer"], "quotes": ans["quotes"], "id": cid}
            dest.write_text(json.dumps(done, indent=1) + "\n")
            print(f"{k}: {ans['answer']}", flush=True)
    finally:
        if home is not None:
            home.__exit__(None, None, None)
    return done


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "planted":
        planted(a[1])
    elif a[0] == "calls":
        calls(a[1], a[2], a[3])
    elif a[0] == "label":
        calls(a[1], a[2], a[3], tool="codex")
