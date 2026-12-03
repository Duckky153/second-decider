"""The fresh run, start to finish, in the order the plan fixed. Every step skips work already done, so it can be run
again after an interruption without redoing or reusing anything it should not.

1. Plan the 30 fresh borrowers from the seed (the before-fresh lock fingerprint plus the public drand round).
2. Write their voices, check them, and have Codex audit them blind; record the endings agreement.
3. Write the ten fresh frozen moments (an isolated writer that never sees the change).
4. Lock "fresh-cards": the seed, cards, audits, moments, and the key's fingerprint, before any fresh call.
5. The frozen moments, both versions, 5 samples each.
6. The whole calls: run 1 of both versions first, then the repeats, then the plain keyword script.
7. The judge reads every call of the four runs.
8. Lock "fresh-runs", then apply the ship rule and export the page data.

    nohup caffeinate -i python3 fresh.py > local/fresh.log 2>&1 &
"""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
PY = sys.executable


def run(*args):
    print("\n$ " + " ".join(args), flush=True)
    r = subprocess.run([PY, *args], cwd=HERE)
    if r.returncode != 0:
        raise SystemExit(f"step failed: {' '.join(args)}")


def endings_agreement():
    import cards
    import score
    key = score.load_key("fresh")
    word = {"transfer": "transfer now", "schedule_callback": "a callback at a later time", "do_not_call": "stop calling",
            "end_call": "end the call"}
    agree, rows = 0, []
    for p in sorted((HERE / "cards" / "fresh").glob("*.audit.json")):
        cid = p.name.split(".")[0]
        a = json.loads(p.read_text())
        k = key[cid]
        ok_types = {word[s["type"]] for s in k["acceptable"]}
        extra = {"end the call"} if k["slot"] == "O1" else set()
        hit = bool(set(a["endings"]) & ok_types) and set(a["endings"]) <= ok_types | extra
        agree += hit
        rows.append({"card": cid, "audit_endings": a["endings"], "key_endings": sorted(ok_types), "agree": hit,
                     "situation_named": cards.SLOT_OF[k["slot"]] in a["situations"], "traits": a["traits"],
                     "contradictions": a["contradictions"]})
    out = {"endings_agree": agree, "of": len(rows),
           "situations_agree": sum(r["situation_named"] for r in rows),
           "traits": sum(bool(r["traits"]) for r in rows), "contradictions": sum(bool(r["contradictions"]) for r in rows),
           "rows": rows}
    (HERE / "runs" / "fresh-audit-agreement.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"audit: endings agree {agree} of {len(rows)}; situations {out['situations_agree']}; traits {out['traits']}; "
          f"contradictions {out['contradictions']}", flush=True)


def main():
    seed = json.loads((HERE / "runs" / "fresh-seed.json").read_text())
    s = seed["fp"] + seed["drand_randomness"]
    lock = json.loads((HERE / "lock.json").read_text())["stages"]
    if not (HERE / "local" / "key" / "fresh.json").exists():
        run("plan_slots.py", "fresh", s)
    run("cards.py", "write", "fresh", "fresh")
    run("cards.py", "audit", "fresh", "fresh")
    endings_agreement()
    if not (HERE / "moments" / "fresh.json").exists():
        run("moments_fresh.py", "fresh")
    if "fresh-cards" not in lock:
        files = (["runs/fresh-seed.json", "runs/fresh-audit-agreement.json", "moments/fresh.json", "local/key/fresh.json"]
                 + sorted(str(p.relative_to(HERE)) for p in (HERE / "cards" / "fresh").glob("*.json")))
        run("lock.py", "add", "fresh-cards", *files)
    run("moments.py", "run", "fresh", "fresh", "before,after", "5")
    run("sim.py", "fresh", "old1", "fresh", "before")
    run("sim.py", "fresh", "new1", "fresh", "after")
    run("sim.py", "fresh", "old2", "fresh", "before")
    run("sim.py", "fresh", "new2", "fresh", "after")
    run("sim.py", "fresh", "script", "fresh", "script")
    for r in ("old1", "new1", "old2", "new2"):
        run("judge.py", "calls", "fresh", r, "fresh")
    lock = json.loads((HERE / "lock.json").read_text())["stages"]
    if "fresh-runs" not in lock:
        files = sorted(str(p.relative_to(HERE)) for p in (HERE / "runs" / "fresh").rglob("*.json"))
        files += sorted(str(p.relative_to(HERE)) for p in (HERE / "runs" / "moments" / "fresh").glob("*.json"))
        run("lock.py", "add", "fresh-runs", *files)
    run("ship.py", "fresh", "fresh")
    run("export.py", "fresh", "fresh")
    print("\nfresh run done", flush=True)


if __name__ == "__main__":
    main()
