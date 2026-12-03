"""Every model call in the build goes through here, once, and is checked.

Claude: `claude -p` with no tools but its structured answer, customizations off, an allow-listed environment and a
fresh empty folder per call. Every call is checked: the tools offered, every tool use, the model reported, and that
the plan's extra usage is switched off. A breach stops the run; it is never counted as a model's mistake.

Codex: `codex exec`, read-only, ephemeral, user config ignored, no web search, its features switched off, from one
throwaway Codex home per run and an empty folder per call. The sign-in must be on a free plan.

Caps from settings.json are counted from the private call log before every call. A usage limit pauses the queue;
nothing is ever paid for. Raw streams stay in local/raw/; the call log is local/calls.jsonl (both private).
"""
import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
SETTINGS = json.loads((HERE / "settings.json").read_text())
LOCAL = HERE / "local"
CALLS = LOCAL / "calls.jsonl"
PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:" + str(pathlib.Path.home() / "bin")
LIMIT_TEXT = re.compile(r"usage limit|rate limit|limit reached|hit your (?:usage )?limit|quota|too many requests|\b429\b|"
                        r"out of (?:usage|credits)|try again (?:in|at|later)", re.I)
WORK_ROOT = pathlib.Path("/private/tmp") / "second-decider-calls"


class Stop(RuntimeError):
    """Something that must stop the whole run (isolation breach, money risk, privacy)."""


class Retry(RuntimeError):
    """A call that failed in a way worth one unchanged retry (no structured output, timeout)."""


class Limit(RuntimeError):
    """A usage limit: the queue pauses; nothing is counted."""


class CapReached(RuntimeError):
    """A cap from settings.json was reached: the run stops. It never becomes a result."""


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ the log and the caps

def _records():
    out = []
    if CALLS.exists():
        for line in CALLS.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def usage(phase=None):
    """Calls so far that count against the caps (usage-limit stops never count)."""
    rs = [r for r in _records() if r.get("outcome") != "limit"]
    if phase:
        ph = [r for r in rs if r.get("phase") == phase]
    else:
        ph = rs
    return {
        "claude": sum(1 for r in rs if r.get("tool") == "claude"),
        "codex": sum(1 for r in rs if r.get("tool") == "codex"),
        "usd": round(sum((r.get("notional_usd") or 0) for r in rs), 4),
        "phase_claude": sum(1 for r in ph if r.get("tool") == "claude"),
        "phase_codex": sum(1 for r in ph if r.get("tool") == "codex"),
        "phase_usd": round(sum((r.get("notional_usd") or 0) for r in ph), 4),
    }


def cap_check(tool, phase):
    caps = SETTINGS["caps"]
    u = usage(phase)
    b, p = caps["build"], caps["phases"].get(phase)
    if p is None:
        raise Stop(f"no caps set for phase {phase!r}")
    if tool == "claude":
        if u["claude"] >= b["claude_calls"] or u["phase_claude"] >= p["claude_calls"]:
            raise CapReached(f"Claude call cap reached ({u['phase_claude']} in {phase}, {u['claude']} in all)")
        if u["usd"] >= b["list_usd"] or u["phase_usd"] >= p["list_usd"]:
            raise CapReached(f"list-price cap reached (${u['phase_usd']:.2f} in {phase}, ${u['usd']:.2f} in all)")
    else:
        if u["codex"] >= b["codex_calls"] or u["phase_codex"] >= p["codex_calls"]:
            raise CapReached(f"Codex call cap reached ({u['phase_codex']} in {phase}, {u['codex']} in all)")
    return u


def log_call(rec):
    LOCAL.mkdir(parents=True, exist_ok=True)
    with CALLS.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def save_raw(name, raw):
    d = LOCAL / "raw"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(raw))


def run(cmd, stdin, env, cwd, timeout):
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                         cwd=cwd)
    try:
        out, err = p.communicate(stdin, timeout=timeout)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        for sig, wait in ((2, 10), (15, 5)):
            try:
                p.send_signal(sig)
                out, err = p.communicate(timeout=wait)
                return p.returncode, out, err, True
            except subprocess.TimeoutExpired:
                continue
        p.kill()
        out, err = p.communicate()
        return -9, out, err, True


def _workdir():
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    return pathlib.Path(tempfile.mkdtemp(prefix="c-", dir=WORK_ROOT))


# ------------------------------------------------------------------ Claude

def env_claude():
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "CLAUDE_CONFIG_DIR", "TMPDIR") if k in os.environ}
    env.update({"PATH": PATH, "LANG": "en_US.UTF-8", "TERM": "dumb", "TZ": "UTC", "DISABLE_AUTOUPDATER": "1"})
    for k in list(env):
        if "KEY" in k.upper() or "TOKEN" in k.upper():
            del env[k]
    return env


def claude_cmd(model, effort, system, schema):
    return ["claude", "-p", "--model", model, "--effort", effort, "--system-prompt", system,
            "--tools", "", "--permission-mode", "dontAsk", "--permission-prompts", "none",
            "--safe-mode", "--restricted", "--strict-mcp-config", "--disable-slash-commands", "--no-chrome",
            "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--json-schema", schema]


def parse_claude(stream):
    out = {"init": None, "tool_uses": [], "result": None, "rate": []}
    for line in stream.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            out["init"] = ev
        elif t == "assistant":
            for c in ev.get("message", {}).get("content", []) or []:
                if c.get("type") == "tool_use":
                    out["tool_uses"].append({"name": c.get("name"), "input": c.get("input") or {}})
        elif t == "rate_limit_event":
            out["rate"].append(ev.get("rate_limit_info") or ev)
        elif t == "result":
            out["result"] = ev
    return out


def rate_problem(events):
    for ev in events:
        if not isinstance(ev, dict):
            continue
        if ev.get("status") not in (None, "allowed", "allowed_warning"):
            return "limit"
        if ev.get("isUsingOverage"):
            return "overage in use"
        if ev.get("overageStatus") not in (None, "rejected"):
            return "overage not switched off"
    return None


def claude_call(role, system, prompt, schema, phase, name, meta=None):
    """One call for one role. Returns (structured answer, record). Raises Stop, Limit, Retry or CapReached."""
    cfg = SETTINGS["roles"][role]
    if cfg["tool"] != "claude":
        raise Stop(f"role {role} is not a Claude role")
    cap_check("claude", phase)
    wd = _workdir()
    cmd = claude_cmd(cfg["model"], cfg["effort"], system, json.dumps(schema))
    t0 = time.time()
    try:
        code, out, err, timed_out = run(cmd, prompt, env_claude(), wd, cfg["timeout_s"])
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    save_raw(name, {"stdout": out, "stderr": err, "exit": code})
    p = parse_claude(out)
    res = p["result"] or {}
    models = sorted((res.get("modelUsage") or {}).keys())
    rec = {"t": now(), "tool": "claude", "role": role, "phase": phase, "name": name, "ms": int((time.time() - t0) * 1000),
           "models": models, "notional_usd": res.get("total_cost_usd"), "usage": res.get("usage"), "outcome": None,
           "system_sha": sha(system), "prompt_sha": sha(prompt)}
    if meta:
        rec.update(meta)
    init = p["init"] or {}
    tools = sorted(init.get("tools") or [])
    rp = rate_problem(p["rate"])
    try:
        if rp in ("overage in use", "overage not switched off"):
            raise Stop("Claude's plan could charge for extra usage: " + rp)
        if rp == "limit" or LIMIT_TEXT.search((err or "") + " " + str(res.get("result") or "")):
            raise Limit("usage limit")
        if init and tools != ["StructuredOutput"]:
            raise Stop(f"tools offered were {tools}, not only the structured answer")
        if init and (init.get("mcp_servers") or []):
            raise Stop("an MCP server was loaded")
        for u in p["tool_uses"]:
            if u["name"] != "StructuredOutput":
                raise Stop(f"a tool call other than the structured answer: {u['name']}")
        if timed_out:
            raise Retry("timed out")
        if code != 0 or not p["result"] or res.get("is_error"):
            raise Retry(f"error result (exit {code})")
        if not p["rate"]:
            raise Stop("no rate-limit event, so overage can't be checked")
        if cfg["model"] not in models:
            raise Stop(f"reported models {models}, not {cfg['model']}")
        so = res.get("structured_output")
        if not isinstance(so, dict):
            raise Retry("no structured output")
        rec["outcome"] = "ok"
        return so, rec
    except Limit:
        rec["outcome"] = "limit"
        raise
    except Retry as e:
        rec["outcome"] = f"retry: {e}"
        raise
    except Stop as e:
        rec["outcome"] = f"stop: {e}"
        raise
    finally:
        log_call(rec)


# ------------------------------------------------------------------ Codex

class CodexHome:
    """One throwaway Codex home for a run, holding only a copy of the existing sign-in. If Codex refreshes the copy,
    the new file is copied back atomically (the old one kept beside it). Removed on exit."""

    def __init__(self):
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="codex-", dir=WORK_ROOT))
        self.home = self.root / "home"
        self.codex_home = self.root / "codex-home"
        self.real = pathlib.Path.home() / ".codex" / "auth.json"

    def __enter__(self):
        if codex_plan() != "free":
            raise Stop("Codex's sign-in isn't on a free plan; a run could use paid credits")
        for d in (self.home, self.codex_home):
            d.mkdir(parents=True, exist_ok=True)
        self.copy = self.codex_home / "auth.json"
        shutil.copyfile(self.real, self.copy)
        os.chmod(self.copy, 0o600)
        self.fp = sha(self.copy.read_bytes())
        self.real_fp = sha(self.real.read_bytes())
        return self

    def after_call(self):
        if (self.codex_home / "cache" / "codex_apps_tools").exists():
            raise Stop("Codex fetched the account's apps tool list")
        new = sha(self.copy.read_bytes())
        if new != self.fp:
            if sha(self.real.read_bytes()) != self.real_fp:
                raise Stop("both the Codex sign-in and the run's copy changed; nothing copied back")
            backup = self.real.with_name("auth.json.before-second-decider")
            if not backup.exists():
                shutil.copyfile(self.real, backup)
                os.chmod(backup, 0o600)
            tmp = self.real.with_name("auth.json.second-decider-tmp")
            shutil.copyfile(self.copy, tmp)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.real)
            self.fp = new
            self.real_fp = sha(self.real.read_bytes())

    def __exit__(self, *exc):
        try:
            if self.copy.exists():
                self.copy.unlink()
        finally:
            shutil.rmtree(self.root, ignore_errors=True)
        return False


def parse_codex(log):
    out = {"items": [], "answer": None, "usage": None, "failed": False, "messages": []}
    for line in log.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        t = ev.get("type")
        if t in ("turn.failed", "error"):
            out["failed"] = True
            e = ev.get("error") if isinstance(ev.get("error"), dict) else {}
            out["messages"].append(str(ev.get("message") or e.get("message") or ""))
        elif t == "turn.completed":
            out["usage"] = ev.get("usage")
        elif t == "item.completed":
            item = ev.get("item") or {}
            out["items"].append(item.get("type"))
            if item.get("type") == "agent_message":
                out["answer"] = item.get("text")
            elif item.get("type") == "error":
                out["messages"].append(str(item.get("message") or ""))
    return out


PERSONAL = None


def _personal_strings():
    """Strings that must never appear in what Codex receives or logs (read from the private list at run time)."""
    global PERSONAL
    if PERSONAL is None:
        f = LOCAL / "private-words.json"
        if not f.exists():
            raise Stop("local/private-words.json is missing, so nothing goes to Codex")
        PERSONAL = json.loads(f.read_text()).get("personal", [])
        if not PERSONAL:
            raise Stop("the private list has no personal strings, so nothing goes to Codex")
    return PERSONAL


def codex_call(role, prompt, schema, phase, name, home, meta=None):
    cfg = SETTINGS["roles"][role]
    if cfg["tool"] != "codex":
        raise Stop(f"role {role} is not a Codex role")
    for s in _personal_strings():
        if s and s.lower() in prompt.lower():
            raise Stop("a personal string was about to go to Codex")
    cap_check("codex", phase)
    wd = _workdir()
    sch = wd.parent / f"{wd.name}-schema.json"
    sch.write_text(json.dumps(schema))
    last = wd.parent / f"{wd.name}-last.txt"
    cmd = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
           "-s", "read-only", "-C", str(wd), "-m", cfg["model"], "-c", f"model_reasoning_effort={cfg['effort']}",
           "--color", "never", "--output-schema", str(sch), "-o", str(last)]
    for f in SETTINGS["codex"]["disable"]:
        cmd += ["--disable", f]
    for c in SETTINGS["codex"].get("config", []):
        cmd += ["-c", c]
    cmd += ["-"]
    env = {"PATH": PATH, "HOME": str(home.home), "CODEX_HOME": str(home.codex_home), "LANG": "en_US.UTF-8",
           "TERM": "dumb", "TZ": "UTC"}
    t0 = time.time()
    try:
        code, out, err, timed_out = run(cmd, prompt, env, wd, cfg["timeout_s"])
        lastmsg = last.read_text() if last.exists() else None
    finally:
        for f in (last, sch):
            if f.exists():
                f.unlink()
        shutil.rmtree(wd, ignore_errors=True)
    home.after_call()
    for s in _personal_strings():
        if s and (s.lower() in (out or "").lower() or s.lower() in (err or "").lower()):
            raise Stop("a personal string appeared in Codex's log")
    save_raw(name, {"stdout": out, "stderr": err, "exit": code, "last": lastmsg})
    p = parse_codex(out)
    rec = {"t": now(), "tool": "codex", "role": role, "phase": phase, "name": name, "ms": int((time.time() - t0) * 1000),
           "usage": p["usage"], "model_requested": cfg["model"], "outcome": None, "prompt_sha": sha(prompt)}
    if meta:
        rec.update(meta)
    try:
        extra = [i for i in p["items"] if i not in SETTINGS["codex"]["allowed_items"]]
        if extra:
            raise Stop(f"Codex used an item outside the allowed set: {sorted(set(extra))}")
        if p["failed"] or code != 0:
            if LIMIT_TEXT.search((err or "") + " " + " ".join(p["messages"])):
                raise Limit("usage limit")
            raise Retry(f"tool error (exit {code}): {' '.join(p['messages'])[:200]}")
        if timed_out:
            raise Retry("timed out")
        if (p["usage"] or {}).get("input_tokens", 0) > SETTINGS["codex"]["max_input_tokens"]:
            raise Stop("Codex read more input tokens than the ceiling")
        try:
            ans = json.loads(p["answer"] or "")
        except ValueError:
            raise Retry("no structured answer")
        rec["outcome"] = "ok"
        return ans, rec
    except Limit:
        rec["outcome"] = "limit"
        raise
    except Retry as e:
        rec["outcome"] = f"retry: {e}"
        raise
    except Stop as e:
        rec["outcome"] = f"stop: {e}"
        raise
    finally:
        log_call(rec)


def codex_plan():
    """The plan type in the existing Codex sign-in, read in code and never printed."""
    d = json.loads((pathlib.Path.home() / ".codex" / "auth.json").read_text())
    tok = ((d.get("tokens") or {}).get("id_token") or "").split(".")
    if len(tok) < 2:
        return None
    pad = tok[1] + "=" * (-len(tok[1]) % 4)
    claims = json.loads(base64.urlsafe_b64decode(pad))
    return (claims.get("https://api.openai.com/auth") or {}).get("chatgpt_plan_type")


def with_retry(fn, *a, **kw):
    """One unchanged retry on Retry; a usage limit waits and tries again without counting."""
    tries = 0
    while True:
        try:
            return fn(*a, **kw)
        except Retry:
            tries += 1
            if tries >= 2:
                raise
        except Limit:
            wait = SETTINGS.get("limit_wait_s", 900)
            print(f"usage limit: waiting {wait // 60} minutes; nothing counted", flush=True)
            time.sleep(wait)
