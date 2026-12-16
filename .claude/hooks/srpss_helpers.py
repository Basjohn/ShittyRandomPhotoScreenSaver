"""SRPSS standing-helper hooks (operator, 11 Dec 2026; lean rules checks 12 Dec). Zero model tokens.

Modes:
  compact  SessionStart(matcher "compact"): rebuilds the rules digest and the plan index, then one line telling
           the lead to spawn a FRESH Haiku reminder that reads them (never a resumed one: its transcript grew).
  check    PreToolUse(Agent|SendMessage|Bash|PowerShell): known slips caught by pattern, no model. A work brief
           (Agent) that omits a costly rule is denied with the fix; the rest get a short reminder. A work brief also
           needs a fresh Haiku rules check of the digest first (marker [rules-checked]); [rules-ok] overrides.
  digest   rebuild srpss_digest.md (the memory files' rules) and srpss_plan_toc.md (the plan's outline).
  push     PostToolUse(Bash|PowerShell), wired only while the doc keeper is on: silent unless the keeper is
           enabled and the command was a git push from the main checkout and the unsynced range on origin/main
           holds a deleted or renamed file, or BATCH counted commits (not "Docs sync", not only the three kept
           docs); then one line naming the range for the doc-keeper helper (Sonnet). A smaller range waits; the
           next compaction line flushes it (only while the keeper is enabled).
  substop  SubagentStop: a helper ending its turn only to wait on a run (a short final text about waiting) is
           blocked once with how to wait in the foreground instead; every helper stop wakes the lead's far larger
           context (operator, 12 Dec: "It is costing us usage. Keep us lean"). stop_hook_active lets the next stop
           through, so it can never loop.
  enable doc_keeper           turn the doc keeper on and arm it at origin/main (then merge the push hook, below).
  disable doc_keeper          turn it off: no push or compaction line names it (operator, 13 Dec: off by default).
  set doc_keeper <agent_id>   record the spawned keeper's id.
  clear doc_keeper            forget it (retired or dead).
  init     set the synced sha to origin/main (arm after setup or a gap).
  show     print the state.

Rules live in Docs/Guides/Orchestrator_Handbook.md section 1b. Wiring: .claude/hooks/hooks.settings.json (merge its
"hooks" into .claude/settings.local.json); the doc keeper's push hook is the separate
.claude/hooks/doc_keeper.hooks.settings.json, merged only while the keeper is enabled. State, digest and plan outline:
~/.claude/hooks/.
"""
import json
import os
import re
import subprocess
import sys
import time

REPO = os.path.normcase(os.path.normpath(r"F:\Programming\Apps\ShittyRandomPhotoScreenSaver"))
SCRIPT = os.path.abspath(__file__).replace("\\", "/")
PY = r"F:/Programming/Apps/ShittyRandomPhotoScreenSaver/.venv/Scripts/python.exe"
HANDBOOK = "Docs/Guides/Orchestrator_Handbook.md section 1b"
ROTATE_AFTER = 8
BATCH = 6  # counted commits that make a push fire the keeper without a structural change
KEPT_DOCS = {"Index.md", "Docs/Contracts.md", "Current_Plan.md"}
PUSH_RE = re.compile(r"\bgit\b(?:\s+-C\s+\S+)?(?:\s+-c\s+\S+)*\s+push\b")
# The doc keeper is off unless explicitly enabled (operator, 13 Dec: switched off, kept ready to turn back on).
DEFAULT = {"doc_keeper": {"agent_id": None, "uses": 0, "enabled": False},
           "synced_sha": None, "last_push_check": None}
KEEPER_HOOKS = ".claude/hooks/doc_keeper.hooks.settings.json"
# The script is versioned in the repo (.claude/hooks); its state and generated files stay outside it, per user.
HERE = os.path.join(os.path.expanduser("~"), ".claude", "hooks")
os.makedirs(HERE, exist_ok=True)
STATE = os.path.join(HERE, "srpss_helpers.json")
MEMORY = r"C:\Users\Basjohn\.claude\projects\F--Programming-Apps-ShittyRandomPhotoScreenSaver\memory"
PLAN = r"F:\Programming\Apps\ShittyRandomPhotoScreenSaver\Current_Plan.md"
DIGEST = os.path.join(HERE, "srpss_digest.md")
PLAN_TOC = os.path.join(HERE, "srpss_plan_toc.md")
FWD = lambda p: p.replace("\\", "/")
# A memory line is a rule when it forbids, binds or quotes the operator; the digest keeps those and drops narrative.
RULE_RE = re.compile(r"\b(never|NEVER|always|ALWAYS|must|MUST|only|ONLY|forbidden|off limits|OFF LIMITS|do not|don't|"
                     r"Don't|Never|No |not |operator)\b|^\s*-\s+\*\*|^#")
WAIT_RE = re.compile(r"\b(wait(?:ing)?|still running|running in the background|completion notice|notification|"
                     r"until it (?:ends|finishes|completes|exits))\b", re.I)
WAIT_REASON = (
    "Don't end your turn to wait: every helper stop wakes the lead's much larger context (operator, 12 Dec: "
    "\"It is costing us usage. Keep us lean\"). Wait in the foreground instead: find your run's PID with PowerShell "
    "`Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*<your script>*' } | "
    "Select-Object ProcessId, CommandLine`, then `Wait-Process -Id <PID> -Timeout 590`, repeated until it exits; "
    "then read its output and carry on. If nothing of yours is still running, end with your final report.")
LOOKUP_TYPES = {"Explore", "web-fetch", "claude-code-guide", "statusline-setup"}


def build_digest():
    """Two stages, so a check reads little. srpss_digest.md: per memory file its path, its description and the bold
    labels of its rules (the reader opens only the files that bear on the text); srpss_plan_toc.md: the plan's
    headings with line numbers (the reader greps the plan for the task's terms; ~400 open boxes would
    triple it). Rebuilt when stale."""
    parts = [f"# SRPSS rules digest (generated; never edit). Memory files: {FWD(MEMORY)}/<name>.md\n"]
    for name in sorted(os.listdir(MEMORY)):
        if not name.endswith(".md") or name == "MEMORY.md":
            continue
        with open(os.path.join(MEMORY, name), encoding="utf-8", errors="replace") as f:
            text = f.read()
        body, desc = text, ""
        if text.startswith("---"):
            end = text.find("\n---", 3)
            head, body = text[3:end], text[end + 4:]
            m = re.search(r'^description:\s*"?(.*?)"?\s*$', head, re.M)
            desc = m.group(1) if m else ""
        labels = [m.group(1).strip(" :") for m in re.finditer(r"^\s*(?:- |#+ )?\*\*([^*]{3,90})\*\*", body, re.M)]
        labels += [m.group(1).strip() for m in re.finditer(r"^#+ (.{3,90})$", body, re.M)]
        parts.append(f"- {name[:-3]}: {desc}" + (f" [rules: {'; '.join(dict.fromkeys(labels))}]" if labels else "")
                     + "\n")
    _write(DIGEST, "".join(parts))
    toc = [f"# Current_Plan.md outline (generated {time.strftime('%Y-%m-%d %H:%M')}; grep the plan for detail)\n"]
    try:
        with open(PLAN, encoding="utf-8", errors="replace") as f:
            for number, line in enumerate(f, 1):
                if re.match(r"#{1,3} ", line):
                    toc.append(f"{number}: {line.rstrip()[:90]}\n")
    except OSError:
        toc.append("(plan unreadable)\n")
    _write(PLAN_TOC, "".join(toc))


def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def digest_fresh():
    """Rebuild when a memory file or the plan changed after the digest (a stat per file, no reads)."""
    try:
        built = min(os.path.getmtime(DIGEST), os.path.getmtime(PLAN_TOC))
        newest = max([os.path.getmtime(os.path.join(MEMORY, n)) for n in os.listdir(MEMORY)]
                     + [os.path.getmtime(PLAN)])
        if newest <= built:
            return
    except OSError:
        pass
    build_digest()


def checker_prompt(what):
    return (f"spawn a FRESH Haiku (subagent_type Explore, model haiku; never resume one) with the prompt "
            f"\"[rules-checker] Read {FWD(DIGEST)}, then only the memory files it lists that bear on the text below. "
            f"{what} Reply in at most 6 lines: each rule from those files the work will meet that the text does not "
            f"state, quoted with its memory name; or 'none'. Nothing else.\"")


# Known slips (12 Dec: two agents ran the whole suite at once for over an hour; saver runs took the operator's focus).
# Each: (applies to the text, satisfied by the text, message, denies an Agent work brief).
def _named_tests(t):
    return re.search(r"tests[/\\][\w./\\*-]+", t) is not None


CHECKS = [
    (lambda t: re.search(r"run_chunked|\b(whole|full|chunked|wide) (test )?suite\b|pytest tests\b", t),
     _named_tests,
     "Tests: name the paths. An agent runs the relevant set (`tests/run_chunked.py --chunks 8 --jobs 2 --log "
     "<paths>`), never the whole suite; the lead's wide gate is once per milestone (srpss-tests; operator 12 Dec).",
     True),
    (lambda t: "--isolated" in t,
     lambda t: re.search(r"(no|not|never|don't|do not)\W[^.\n]{0,25}--isolated|--isolated[^.\n]{0,60}hang", t),
     "`--isolated` only to find a hang, never with the whole suite (operator 29 Nov, 12 Dec: it takes hours).",
     True),
    (lambda t: re.search(r"studio_harness|d1_run|live_check|run the saver|saver run|main_dashboard", t),
     lambda t: "hidden" in t,
     "Saver runs: hidden routes only (`--hidden`), no visible window, never D0; console children with "
     "CREATE_NO_WINDOW (srpss-probes-and-saver-measurement; the operator lost focus to a run, 12 Dec).",
     True),
    (lambda t: re.search(r"run_chunked|suite|build_runner|studio_harness|d1_run|capture|soak", t),
     lambda t: "background" in t,
     "Long runs: run_in_background, wait for the completion notice; no polling loop, no short timeout.",
     False),
    (lambda t: re.search(r"qt_qpa_platform\s*=", t),
     lambda t: re.search(r"(no|never|not)\W[^.\n]{0,20}qt_qpa_platform", t),
     "Never force QT_QPA_PLATFORM (srpss-tests).", False),
    (lambda t: re.search(r"\bpreset", t) and re.search(r"\btest_|\bassert\b|pytest", t),
     lambda t: re.search(r"never test (the )?presets|presets are mutable", t),
     "Presets are mutable authored content: never test, list or build around them (srpss-tests).", False),
    (lambda t: re.search(r"vsync|pacer|refresh rate|90 ?hz|swap ?interval|\bcadence\b", t),
     lambda t: re.search(r"off limits|do not touch|never (touch|change)", t),
     "Cadence, vsync, pacer and presentation are off limits (core rule).", False),
    (lambda t: re.search(r"reactiv|\bagc\b", t),
     lambda t: re.search(r"(never|do not|don't) (change|touch)[^.\n]{0,30}reactiv", t),
     "Never change or touch reactivity unless the operator asks (srpss-reactivity-judging).", False),
]


def _runs_saver(command):
    """A segment that executes a saver harness script (python ... tools/<harness>.py), not one naming it (grep, sed)."""
    for segment in re.split(r"&&|\|\||;|\||\n", command):
        words = re.sub(r"^\s*(\w+=\S+\s+)*(timeout\s+\d+\s+)?", "", segment).split()
        if words and re.search(r"python[w3]?(\.exe)?\"?$", words[0].strip("'\"")) and \
                re.search(r"(studio_harness|d1_run|live_check)\w*\.py", segment) and "pytest" not in segment:
            return True
    return False


CRLF_NOTE = ("Doc edit: normalise \\r\\n to \\n first; match each anchor word by word with \\s+ between words "
             "(doc_wrap reflows lines); check every anchor before writing anything; doc_wrap only the .md you touched.")


def _anchored_doc_edit(command):
    """A script that edits a doc by anchored replacement (the heredoc body included) without normalising CRLF."""
    if not re.search(r"\.md\b", command) or not re.search(r"read_bytes|read_text|open\(", command):
        return False
    if not re.search(r"\.index\(|\.count\(|\.replace\(", command):
        return False
    return "\\r\\n" not in command or "\\s+" not in command


LOOKUP_NOTE = ("Looking for a code name? `python tools/code_lookup.py NAME [NAME ...]` gives each one's source, what it "
               "calls, its uses, tests and docs in one call (a PATH gives its outline). Put several questions in one "
               "call: every turn re-reads the whole context.")


def _searches_a_code_name(command):
    """A grep or rg whose pattern is a code name (snake_case or camelCase), not aimed only at docs."""
    if re.search(r"code_lookup\.py|git\s+grep|--include=\S*\.md", command):
        return False
    for m in re.finditer(r"\b(?:grep|rg)\s+(?:-\S+\s+)*(?:\"([^\"]+)\"|'([^']+)'|(\S+))([^|;&\n]*)", command):
        pattern, aimed = next(g for g in m.groups()[:3] if g), m.group(4)
        if re.search(r"\.(py|cpp|h|qml|frag|vert|comp)\b|\s(core|rendering|widgets|ui|tools|tests|native|engine)\b|\s\.", aimed):
            if re.search(r"\b[a-z]{3,}(?:_[a-z0-9]+)+\b|\b[a-zA-Z]+[a-z][A-Z]\w+", pattern):
                return True
    return False


def _lookup_told(payload, command):
    """True the first time a context searches for a code name in a checkout that has the tool (told once, 16 Dec)."""
    if not _searches_a_code_name(command):
        return False
    here = os.path.abspath(str(payload.get("cwd") or REPO))
    while not os.path.exists(os.path.join(here, "tools", "code_lookup.py")):
        if os.path.dirname(here) == here:
            return False
        here = os.path.dirname(here)
    scope = f"{payload.get('session_id') or ''}:{payload.get('agent_id') or 'lead'}"
    state = load()
    told = {k: t for k, t in (state.get("lookup_told") or {}).items() if time.time() - t < 2 * 86400}
    if scope in told:
        return False
    told[scope] = int(time.time())
    state["lookup_told"] = told
    save(state)
    return True


def mode_check(payload):
    tool = payload.get("tool_name") or ""
    inp = payload.get("tool_input") or {}
    full = ""
    if tool in ("Bash", "PowerShell"):
        raw = full = str(inp.get("command") or "")
        # Prose inside a command (a heredoc's body, a commit message, an echo) is not what it runs.
        raw = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n\1\b", " ", raw, flags=re.S)
        raw = re.sub(r"@'.*?\n'@", " ", raw, flags=re.S)
        raw = re.sub(r"(-m|--message|echo|printf|Write-Output)\s+(\"(?:[^\"\\]|\\.)*\"|'[^']*')", " ", raw, flags=re.S)
    elif tool == "SendMessage":
        raw = str(inp.get("message") or "")
    elif tool == "Agent":
        raw = str(inp.get("prompt") or "")
    else:
        return
    text = raw.lower()
    if "[rules-ok]" in text or "[rules-checker]" in text:
        return
    if tool in ("Bash", "PowerShell"):
        # A command is not a brief: only the slips it can commit itself, and never a denial (the lead's own call).
        notes = []
        if re.search(r"\b(until|while)\b[^;\n]*;\s*do\b[^\n]*\bsleep\b", text):
            notes.append("No polling loop: run the long command itself in the background and wait for its notice.")
        if _runs_saver(text) and "--hidden" not in text:
            notes.append(CHECKS[2][2])
        if re.search(r"run_chunked", text) and not _named_tests(text):
            notes.append("Whole suite: the lead's wide gate, once per milestone, in the background (srpss-tests).")
        if "--isolated" in text:
            notes.append(CHECKS[1][2])
        if re.search(r"qt_qpa_platform\s*=", text):
            notes.append(CHECKS[4][2])
        if _anchored_doc_edit(full):
            notes.append(CRLF_NOTE)
        if _lookup_told(payload, raw):
            notes.append(LOOKUP_NOTE)
        if notes:
            emit("PreToolUse", "Rules check: " + " ".join(notes))
        return
    deny, notes = [], []
    for applies, satisfied, message, denies in CHECKS:
        if applies(text) and not satisfied(text):
            (deny if denies and tool == "Agent" else notes).append(message)
    work = tool == "Agent" and inp.get("subagent_type") not in LOOKUP_TYPES and "[rules-checked]" not in text
    if work:
        digest_fresh()
        deny.append("Rules check first (handbook 1b): " + checker_prompt("The lead is about to send the brief that "
                    "follows.") + " followed by the brief. Fold in what it names, add [rules-checked], send again.")
    if deny:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": " ".join(deny + notes)}}))
    elif notes:
        emit("PreToolUse", "Rules check: " + " ".join(notes))


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    out = json.loads(json.dumps(DEFAULT))
    for k, v in data.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def save(state):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, STATE)


def git(*args):
    r = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=20)
    return r.stdout.strip() if r.returncode == 0 else None


def emit(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def record_cmd(role):
    return f'"{PY}" -I "{SCRIPT}" set {role} <agent_id>'


def mode_compact(state):
    build_digest()
    text = (f"Plan reminder (lead session only; a subagent ignores this): before other work, "
            + checker_prompt(f"Also read {FWD(PLAN_TOC)} and grep {FWD(PLAN)} for the task's terms. The task in "
                             f"hand: <one line>. Also name, with line numbers, the plan boxes and sections that "
                             f"bear on it.").replace("at most 6 lines", "at most 12 lines")
            + f" Reread what it names yourself ({HANDBOOK}).")
    if not keeper_enabled(state):  # keeper off: no flush, and the synced sha is left alone until `enable`
        save(state)
        emit("SessionStart", text)
        return
    got = pending(state)  # a compaction flushes whatever range is still below the batch size
    if got is not None and got[2]:
        old, new, counted, _ = got
        text += " " + keeper_line(state, old, new, counted, "flushed at compaction")
    elif got is not None:
        state["synced_sha"] = got[1]
    save(state)
    emit("SessionStart", text)


def pending(state):
    """The unsynced range on origin/main: (old, new, counted commits, structural?) or None.

    Counted: non-merge commits that are not "Docs sync" and touch something besides the three kept docs (the lead's
    own upkeep of those docs cannot leave them stale against the code). Structural: a commit deletes or renames a
    tracked file, the commonest source of dangling pointers.
    """
    new = git("rev-parse", "refs/remotes/origin/main")
    old = state.get("synced_sha")
    if not new or not old or new == old:
        if new and not old:
            state["synced_sha"] = new
        return None
    log = git("log", "--no-merges", "--name-status", "--format=%x01%h %s", f"{old}..{new}")
    if log is None:
        return old, new, [f"{old[:9]}..{new[:9]} (log unreadable)"], True
    counted, structural = [], False
    for block in log.split("\x01")[1:]:
        lines = [l for l in block.splitlines() if l.strip()]
        if not lines or lines[0].split(" ", 1)[-1].startswith("Docs sync"):
            continue
        entries = [l.split("\t") for l in lines[1:]]
        paths = {e[-1].replace("\\", "/") for e in entries}
        if any(e[0][:1] in ("D", "R") for e in entries):
            structural = True
        if paths - KEPT_DOCS:
            counted.append(lines[0])
    return old, new, counted, structural


def keeper_line(state, old, new, counted, why):
    h = state["doc_keeper"]
    rng = f"{old[:9]}..{new[:9]}"
    if h["agent_id"]:
        how = f"SendMessage to agent {h['agent_id']}: \"sync {rng}\" (if the send fails, clear doc_keeper and spawn anew"
    else:
        how = f"spawn it with the range {rng} (Sonnet, effort medium, worktree"
    text = (f"Doc-keeper helper (lead session only; a subagent ignores this): {len(counted)} commit(s) in {rng} to "
            f"check ({why}). {how} per {HANDBOOK}; record a new id with {record_cmd('doc_keeper')}). Don't wait on "
            f"it; merge its Docs sync commit with --no-ff when its notice comes, push with your next batch.")
    if h["agent_id"]:
        h["uses"] += 1
        if h["uses"] >= ROTATE_AFTER:
            text += (f" It has synced {h['uses']} times: after this sync retire it (tools/agent_handover.py --retire, "
                     f"never a worktree holding a junction) and clear doc_keeper.")
    state["synced_sha"] = new
    return text


def keeper_enabled(state):
    return bool(state["doc_keeper"].get("enabled"))


def mode_push(state, payload):
    if not keeper_enabled(state):
        return
    cmd = str((payload.get("tool_input") or {}).get("command") or "")
    if not PUSH_RE.search(cmd):
        return
    cwd = os.path.normcase(os.path.normpath(payload.get("cwd") or os.getcwd()))
    if cwd != REPO:
        return
    state["last_push_check"] = time.strftime("%Y-%m-%d %H:%M:%S")
    got = pending(state)
    if got is None:
        save(state)
        return
    old, new, counted, structural = got
    if not counted:
        state["synced_sha"] = new  # only Docs sync or doc upkeep: nothing to check
    elif structural or len(counted) >= BATCH:
        why = "a file was deleted or renamed" if structural else f"{BATCH}+ commits batched"
        text = keeper_line(state, old, new, counted, why)
        save(state)
        emit("PostToolUse", text)
        return
    save(state)  # below the batch size: the range waits for more pushes or the next compaction


def _last_assistant_text(payload):
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = payload.get("agent_transcript_path") or payload.get("transcript_path")
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - 200_000))
        tail = handle.read().decode("utf-8", "replace")
    for line in reversed(tail.splitlines()):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        message = record.get("message") or {}
        if message.get("role") != "assistant":
            continue
        content = message.get("content")
        if isinstance(content, list):
            found = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        else:
            found = str(content or "")
        if found.strip():
            return found
    return ""


def mode_substop(payload):
    if payload.get("stop_hook_active"):
        return
    text = _last_assistant_text(payload)
    if text and len(text) <= 400 and WAIT_RE.search(text):
        print(json.dumps({"decision": "block", "reason": WAIT_REASON}))


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    state = load()
    if mode == "compact":
        mode_compact(state)
    elif mode == "check":
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        mode_check(payload)
    elif mode == "substop":
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        mode_substop(payload)
    elif mode == "digest":
        build_digest()
        print(f"{os.path.getsize(DIGEST)} bytes {DIGEST}\n{os.path.getsize(PLAN_TOC)} bytes {PLAN_TOC}")
    elif mode == "push":
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        mode_push(state, payload)
    elif mode == "set" and len(argv) == 4 and argv[2] == "doc_keeper":
        state[argv[2]].update(agent_id=argv[3], uses=0)  # keeps the on/off switch
        save(state)
        print(f"{argv[2]} = {argv[3]}")
    elif mode == "clear" and len(argv) == 3 and argv[2] == "doc_keeper":
        state[argv[2]].update(agent_id=None, uses=0)
        save(state)
        print(f"{argv[2]} cleared")
    elif mode == "enable" and len(argv) == 3 and argv[2] == "doc_keeper":
        state["doc_keeper"]["enabled"] = True
        state["synced_sha"] = git("rev-parse", "refs/remotes/origin/main")  # start clean, never a stale backlog
        save(state)
        print(f"doc_keeper enabled, armed at {state['synced_sha']}. Merge the \"hooks\" of {KEEPER_HOOKS} into "
              f".claude/settings.local.json so pushes reach it ({HANDBOOK}).")
    elif mode == "disable" and len(argv) == 3 and argv[2] == "doc_keeper":
        state["doc_keeper"]["enabled"] = False
        save(state)
        print(f"doc_keeper disabled. Remove the PostToolUse block of {KEEPER_HOOKS} from "
              f".claude/settings.local.json if it is merged ({HANDBOOK}).")
    elif mode == "init":
        state["synced_sha"] = git("rev-parse", "refs/remotes/origin/main")
        save(state)
        print(f"synced_sha = {state['synced_sha']}")
    elif mode == "show":
        print(json.dumps(state, indent=2))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
