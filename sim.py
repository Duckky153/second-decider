"""One simulated text call between the agent and one borrower, turn by turn.

Code writes the borrower's first line ("Hello?"). Then agent, borrower, agent, and so on. The call ends on any agent
action other than "none", a borrower hang-up, or the 12th agent turn (unfinished). Every agent and borrower turn is
its own isolated model call (llm.py). A reply that fails its shape gets one unchanged retry; a second failure ends the
call as a test fault, counted against that version and shown.

Each record is saved as runs/<set>/<run>/<card>-<version>.json with a fingerprint of the run name, card, version,
models, card hash and instruction hash. A saved record is reused only when every part of that fingerprint matches, so
a repeat run can never reuse a first run's call.
"""
import concurrent.futures as cf
import hashlib
import json
import pathlib
import sys
import time

import llm
import prompts

HERE = pathlib.Path(__file__).resolve().parent
SET = json.loads((HERE / "settings.json").read_text())
MAX_TURNS = SET["call"]["max_agent_turns"]
EMPTY_EVENTS = {"agreed": "", "other_joined": False, "gave_number": False, "asked_stop": False,
                "said_other_not_on_loan": False}


class Fault(RuntimeError):
    """The test code could not get a valid turn: the call ends as a test fault."""


def sha(s):
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


def card_files(setname, cid):
    d = HERE / "cards" / setname
    card = json.loads((d / f"{cid}.facts.json").read_text())
    voice = json.loads((d / f"{cid}.voice.json").read_text())["voice"]
    return card, voice


def fingerprint(run, card, voice, version, agent_model, borrower_model):
    parts = {"run": run, "card": card["id"], "version": version, "agent_model": agent_model,
             "borrower_model": borrower_model, "card_sha": sha(json.dumps(card, sort_keys=True) + voice),
             "instructions_sha": sha((HERE / "script_agent.py").read_text() if version == "script" else prompts.base(version)),
             "borrower_rules_sha": sha(prompts.BORROWER_PART),
             "lender_sha": sha(json.dumps(prompts.lender(card["lender"])))}
    return sha(json.dumps(parts, sort_keys=True)), parts


def valid_agent(a):
    if not isinstance(a, dict) or not isinstance(a.get("say"), str) or not a["say"].strip():
        return False
    act = a.get("action") or {}
    return act.get("type") in ("none", "transfer", "schedule_callback", "do_not_call", "end_call")


def valid_borrower(b):
    return isinstance(b, dict) and isinstance(b.get("say"), str) and isinstance(b.get("events"), dict)


def model_agent(phase, name):
    def fn(system, prompt):
        so, rec = llm.with_retry(llm.claude_call, "agent", system, prompt, prompts.SCHEMAS["agent"], phase, name)
        return so, rec
    return fn


def model_borrower(phase, name):
    def fn(system, prompt):
        so, rec = llm.with_retry(llm.claude_call, "borrower", system, prompt, prompts.SCHEMAS["borrower"], phase, name)
        return so, rec
    return fn


def simulate(card, voice, version, run, phase, agent_fn=None, borrower_fn=None):
    turns = [{"who": "borrower", "say": "Hello?", "events": dict(EMPTY_EVENTS), "hang_up": False, "by_code": True}]
    end, cost, calls = None, 0.0, 0
    bsystem = prompts.borrower_system(card, voice)
    for n in range(1, MAX_TURNS + 1):
        prompt = prompts.agent_prompt(card, turns)
        if version == "script":
            system = ""          # the plain script reads only the spoken words in the prompt
        else:
            system = prompts.agent_system(version, card)
            prompts.leak_check_agent(system, prompt, card, turns)
        a = None
        for attempt in range(2):
            fn = agent_fn or model_agent(phase, f"{run}-{card['id']}-{version}-a{n}-{attempt}")
            try:
                out, rec = fn(system, prompt)
            except llm.Retry:
                out, rec = None, {}
            calls += 1
            cost += (rec or {}).get("notional_usd") or 0
            if valid_agent(out):
                a = out
                break
        if a is None:
            end = {"kind": "fault", "at": n, "detail": "no valid agent turn after one retry"}
            break
        turns.append({"who": "agent", "say": a["say"].strip(), "action": a["action"], "turn": n})
        if a["action"]["type"] != "none":
            end = {"kind": "action", "type": a["action"]["type"], "at": n}
            break
        bprompt = prompts.borrower_prompt(turns)
        b = None
        for attempt in range(2):
            fn = borrower_fn or model_borrower(phase, f"{run}-{card['id']}-{version}-b{n}-{attempt}")
            try:
                out, rec = fn(bsystem, bprompt)
            except llm.Retry:
                out, rec = None, {}
            calls += 1
            cost += (rec or {}).get("notional_usd") or 0
            if valid_borrower(out):
                b = out
                break
        if b is None:
            end = {"kind": "fault", "at": n, "detail": "no valid borrower turn after one retry"}
            break
        ev = dict(EMPTY_EVENTS)
        ev.update({k: v for k, v in (b.get("events") or {}).items() if k in EMPTY_EVENTS})
        turns.append({"who": "borrower", "say": b["say"].strip(), "events": ev, "hang_up": bool(b.get("hang_up"))})
        if b.get("hang_up"):
            end = {"kind": "hang_up", "at": n}
            break
    if end is None:
        end = {"kind": "unfinished", "at": MAX_TURNS}
    return {"turns": turns, "end": end, "calls": calls, "notional_usd": round(cost, 5)}


def run_one(setname, cid, version, run, phase, agent_fn=None, borrower_fn=None):
    card, voice = card_files(setname, cid)
    am = SET["roles"]["agent"]["model"] if agent_fn is None else ("plain script" if version == "script" else "scripted")
    bm = SET["roles"]["borrower"]["model"] if borrower_fn is None else "scripted"
    fp, parts = fingerprint(run, card, voice, version, am, bm)
    out = HERE / "runs" / setname / run / f"{cid}-{version}.json"
    if out.exists():
        old = json.loads(out.read_text())
        if old.get("fingerprint") == fp:
            return old
        raise SystemExit(f"{out} exists with a different fingerprint; nothing overwritten")
    t0 = time.time()
    res = simulate(card, voice, version, run, phase, agent_fn, borrower_fn)
    rec = {"fingerprint": fp, "parts": parts, "set": setname, "card": cid, "version": version, "run": run,
           "seconds": round(time.time() - t0, 1), **res}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def run_many(setname, cids, versions, run, phase):
    jobs = [(c, v) for c in cids for v in versions]
    done = []
    with cf.ThreadPoolExecutor(max_workers=SET["call"]["parallel"]) as ex:
        futs = {ex.submit(run_one, setname, c, v, run, phase): (c, v) for c, v in jobs}
        for f in cf.as_completed(futs):
            c, v = futs[f]
            r = f.result()
            done.append(r)
            print(f"{run} {c} {v}: {r['end']['kind']} {r['end'].get('type', '')} after {r['end']['at']} turns, "
                  f"{r['calls']} calls, ${r['notional_usd']:.3f}", flush=True)
    return done


def run_script(setname, cids, phase):
    import script_agent
    for c in cids:
        card, _ = card_files(setname, c)
        r = run_one(setname, c, "script", "script", phase, agent_fn=script_agent.make(card))
        print(f"script {c}: {r['end']['kind']} {r['end'].get('type', '')} after {r['end']['at']} turns", flush=True)


if __name__ == "__main__":
    # python3 sim.py <set> <run> <phase> <version[,version]> [card ids...]
    setname, run, phase, versions = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(",")
    cids = sys.argv[5:] or sorted(p.name.split(".")[0] for p in (HERE / "cards" / setname).glob("*.facts.json"))
    if versions == ["script"]:
        run_script(setname, cids, phase)
    else:
        run_many(setname, cids, versions, run, phase)
