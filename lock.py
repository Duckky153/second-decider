"""Locks: fingerprints of the files that must not change after a point in the build.

    python3 lock.py add <stage> <file> [<file> ...]      record the files' SHA-256 under a stage (once per stage);
                                                         refuses unless the build gates pass
    python3 lock.py keep <file> [<file> ...]             copy locked files to superseded/ before changing them
    python3 lock.py amend <stage> "<reason>" <file> ...  a new version of locked files, with its reason; each
                                                         superseded file must have been kept first
    python3 lock.py check [<stage>]                      exit 1 if any locked file changed
    python3 lock.py fp <stage>                           the stage's fingerprint (sha256 of its sorted path:sha lines)

Stages: "rules" (the lender rules, the old agent, the borrower rules, the planner, schemas, checks, scorer, practice
moments, planted judge set, settings), "before-fresh" (the changed agent, the judge question, the ship rule, the
script's rules, the fresh moment writer), "fresh-cards" (the seed, the fresh cards, moments, audits and the key's
fingerprint, before any fresh call), "fresh-runs" (every fresh transcript and reading, before scoring).
"""
import datetime as dt
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
LOCK = HERE / "lock.json"
KEPT = HERE / "superseded"
GATES = ["tests.test_checks", "tests.test_dryrun", "tests.test_cards", "tests.test_reachability"]


def sha(path):
    return hashlib.sha256((HERE / path).read_bytes()).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.loads(LOCK.read_text()) if LOCK.exists() else {
        "note": "Fingerprints of locked files; tests fail if one changes. Times are UTC, recorded by the same machine.",
        "stages": {}}


def gates():
    r = subprocess.run([sys.executable, "-m", "unittest", "-q", *GATES], cwd=HERE, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise SystemExit("refusing to lock: the build gates fail")


def fingerprint(stage):
    files = load()["stages"][stage]["files"]
    return hashlib.sha256("\n".join(f"{p}:{h}" for p, h in sorted(files.items())).encode()).hexdigest()


def add(stage, files):
    lock = load()
    if stage in lock["stages"]:
        raise SystemExit(f"stage {stage!r} is already locked; a lock is never rewritten")
    gates()
    lock["stages"][stage] = {"locked_at": now(), "files": {f: sha(f) for f in files}}
    LOCK.write_text(json.dumps(lock, indent=1) + "\n")
    print(f"locked {len(files)} files under {stage!r}; fingerprint {fingerprint(stage)}")


def latest():
    """Each file's fingerprint from the last stage that names it."""
    out = {}
    for name, s in load()["stages"].items():
        for f, h in s["files"].items():
            out[f] = (name, h)
    return out


def keep(files):
    new = latest()
    for f in files:
        if f not in new:
            raise SystemExit(f"{f} is not locked")
        stage, h = new[f]
        if sha(f) != h:
            raise SystemExit(f"{f} already differs from its lock; keep it before changing it")
        dest = KEPT / stage / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / f, dest)
        print(f"kept {f} as superseded/{stage}/{f}")


def amend(stage, files, reason):
    """A new version of already-locked files: a later stage that supersedes them, with its reason. The earlier
    fingerprints stay in lock.json and the earlier files stay in superseded/, so the history can be checked."""
    lock = load()
    if stage in lock["stages"]:
        raise SystemExit(f"stage {stage!r} is already locked; a lock is never rewritten")
    new = latest()
    for f in files:
        if f in new:
            old_stage, h = new[f]
            kept = KEPT / old_stage / f
            if not kept.exists() or hashlib.sha256(kept.read_bytes()).hexdigest() != h:
                raise SystemExit(f"{f}: keep the superseded version first (python3 lock.py keep {f})")
    gates()
    lock["stages"][stage] = {"locked_at": now(), "files": {f: sha(f) for f in files}, "supersedes": list(files),
                             "reason": reason}
    LOCK.write_text(json.dumps(lock, indent=1) + "\n")
    print(f"amended {len(files)} files under {stage!r}")


def check(stage=None):
    lock = load()
    bad = []
    newest = latest()
    for name, s in lock["stages"].items():
        if stage and name != stage:
            continue
        for f, h in s["files"].items():
            if newest[f][0] != name:
                kept = KEPT / name / f
                if not kept.exists() or hashlib.sha256(kept.read_bytes()).hexdigest() != h:
                    bad.append(f"{f} (superseded version not kept)")
                continue
            if not (HERE / f).exists():
                bad.append(f"{f} (missing)")
            elif sha(f) != h:
                bad.append(f)
    if bad:
        print("lock broken:", ", ".join(bad))
        return 1
    print("lock holds:", ", ".join(f"{n} ({len(s['files'])} files)" for n, s in lock["stages"].items() if not stage or n == stage) or "nothing locked yet")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["add"] and len(a) >= 3:
        add(a[1], a[2:])
    elif a[:1] == ["keep"] and len(a) >= 2:
        keep(a[1:])
    elif a[:1] == ["amend"] and len(a) >= 4:
        amend(a[1], a[3:], a[2])
    elif a[:1] == ["check"]:
        sys.exit(check(a[1] if len(a) > 1 else None))
    elif a[:1] == ["fp"] and len(a) == 2:
        print(fingerprint(a[1]))
    else:
        print(__doc__)
        sys.exit(2)
