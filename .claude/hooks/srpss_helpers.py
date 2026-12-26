"""SRPSS standing-helper hooks (operator, 11 Dec 2026; lean rules checks 12 Dec). Zero model tokens.

Modes:
  compact  SessionStart(matcher "compact"): rebuilds the plan outline, then one line telling the lead what to reread.
  check    PreToolUse(Agent|SendMessage|Bash|PowerShell|SendUserFile): no model, no denial (operator, 20 Dec: "minimal and
           helpful"; a check by a small model cost 50-70k tokens and a resend per brief). A work brief (Agent) gets the standing
           rules that bear on it appended (``BRIEF_RULES``); a command or a message gets a one-line reminder of a slip
           it commits. [rules-ok] skips it.
           The first denial (operator, 21 Dec: agreed after a push whose tests had failed, and a batch that never ran behind
           a pipe): a git push while tests of this checkout stand failed, or one in the same command as pytest with
           nothing between them that stops it on a failure. [tests-ok] lets a push through, the reason said beside it.
           The second (operator, 26 Dec: "two 'eyes' catch more"): a picture sent to the operator (SendUserFile) that the
           Visual Auditor has not judged: no AUDIT.md in its folder, or one older than the picture.
           The third (operator, 26 Dec: "how do I ensure you don't go on a confusing rampage again? ... I don't want to nanny
           you"): a brief or a message to a builder that asks for what the operator has ruled out (``RULED_OUT``), and a
           builder's brief that does not say what the operator asked for or what a shape is drawn with
           (``brief_refusal``). "[operator-ok: <what they allowed>]" in the text lets it through.
           The fourth (operator, 25 Dec and again 26 Dec): a commit whose pages quote the operator. They are retold with
           every detail; "[quote-ok]" where the wording itself decides (a limit, an approval, a verdict on a picture).
  tested   PostToolUse(Bash|PowerShell): notes the test files a pytest run left failed, and clears those that pass.
  digest   rebuild srpss_plan_toc.md (the plan's outline).
  push     PostToolUse(Bash|PowerShell), wired only while the doc keeper is on: silent unless the keeper is
           enabled and the command was a git push from the main checkout and the unsynced range on origin/main
           holds a deleted or renamed file, or BATCH counted commits (not "Docs sync", not only the three kept
           docs); then one line naming the range for the doc-keeper helper. A smaller range waits; the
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
PLAN = r"F:\Programming\Apps\ShittyRandomPhotoScreenSaver\Current_Plan.md"
PLAN_TOC = os.path.join(HERE, "srpss_plan_toc.md")
FWD = lambda p: p.replace("\\", "/")
WAIT_RE = re.compile(r"\b(wait(?:ing)?|still running|running in the background|completion notice|notification|"
                     r"until it (?:ends|finishes|completes|exits))\b", re.I)
#: The same in a longer report: it says that a notice will wake it (26 Dec 2026: two interim reports in five minutes).
WAKES_RE = re.compile(r"\b(?:notice|completion|notification)\b[^.\n]{0,40}\bwakes? me\b|\bending my turn\b|"
                      r"\bwaiting (?:for|on) (?:it|(?:its|the|that|this|their|my)\b[^.\n]{0,40}\b(?:notice|run|runs|result|results))\b", re.I)
#: What waiting costs (measured 26 Dec 2026): nothing while it lasts, one reading of the whole context at each wake. A
#: helper's stop wakes the lead too, whose context is the larger; a look every few minutes wakes the helper each time.
HOW_TO_WAIT = (
    "`F:/Programming/Apps/ShittyRandomPhotoScreenSaver/tools/run_turn.py --until \"<the run's --what>\"` (timeout 600000), "
    "three to six calls of it in ONE message, enough for the run's whole length: they go one after another and return as "
    "soon as it is over, so you wake once")
WAIT_REASON = (
    "Don't end your turn to wait: every helper stop wakes the lead's larger context (operator, 12 Dec: \"It is costing us "
    f"usage. Keep us lean\"). First do what needs no run. Then wait with {HOW_TO_WAIT}. If nothing of yours is still "
    "running, end with your final report.")
LOOKUP_TYPES = {"Explore", "web-fetch", "claude-code-guide", "statusline-setup"}


def build_digest():
    """srpss_plan_toc.md: the plan's headings with line numbers, for whoever looks for a section of it."""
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
    """Rebuild when the plan changed after its outline."""
    try:
        if os.path.getmtime(PLAN) <= os.path.getmtime(PLAN_TOC):
            return
    except OSError:
        pass
    build_digest()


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
     "CREATE_NO_WINDOW (srpss-verification-and-saver-runs; the operator lost focus to a run, 12 Dec).",
     True),
    (lambda t: re.search(r"run_chunked|suite|build_runner|studio_harness|d1_run|capture|soak", t),
     lambda t: "background" in t,
     "Long runs: run_in_background, no polling loop, no short timeout.",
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


STANDING_HEADER = "Standing rules (appended by the lead's hook; they bind unless the brief above says otherwise):"
#: Every work brief (operator rules that every helper meets). Keep it short: each line is read on every turn the
#: helper takes.
CORE_RULES = (
    "No commits, git stash, checkout or reset unless the brief says so; a negative control copies the file aside, "
    "breaks it, runs, copies it back and checks with cmp.",
    "In a worktree of your own, never end a turn without a commit on its branch (allowed for this, `git commit --allow-empty` if "
    "nothing tracked changed): a worktree without one is deleted when you stop, .artifacts/handover with it.",
    "If this brief goes against Docs/Guardrails.md or against what it says the operator asked for, stop before any work and say "
    "which line: that is worth more than a finished wrong thing.",
    "Run only named test files (`.venv/Scripts/python.exe -m pytest <files> -q -p no:cacheprovider`), never the whole "
    "suite; long runs in the background; no polling loops, no sleeps. With test changes add "
    "tests/unit/test_policy_compliance.py tests/test_lifecycle_hygiene_guards.py tests/test_plan_index.py "
    "tests/test_doc_wrap.py tests/test_no_visible_test_windows.py.",
    "The operator is using this machine: start every test, capture, bake and measuring run through "
    "`F:/Programming/Apps/ShittyRandomPhotoScreenSaver/tools/run_turn.py -- <command>`, one of yours at a time; narrow a "
    "search instead of widening it. One slow test file: `tests/run_chunked.py --split 4 --jobs 2 <file>`. A hung "
    "process is a finding: dump it before you stop it.",
    f"Waiting: first do what needs no run, then {HOW_TO_WAIT}. Never end your turn to wait: that wakes the lead.",
    "No QT_QPA_PLATFORM and no environment flags for product configuration; tests judge behaviour, not exact values; "
    "never loosen an assertion to pass.",
    "Shell: call Python by its absolute path (F:/Programming/Apps/ShittyRandomPhotoScreenSaver/.venv/Scripts/python.exe, "
    "or your worktree's); write any multi-line script with the Write tool and run the file, never a heredoc.",
    "Product defects: report file:line, the mechanism and a proposed fix; the lead fixes product code unless the brief "
    "hands you the fix. Never degrade Windows behaviour. Scratch under D:/Temp/Scratch/SRPSS/scratch, deleted before "
    "you finish.",
)
#: (words in the brief, the rule it then gets). Patterns match the lower-cased brief.
TOPIC_RULES = (
    (r"core/settings|settingsmanager|\bsettings (key|write|store|architecture|section|migration)|new (control|setting|mode)\b|"
     r"visualizer_mode_settings|default_settings",
     "Settings: read Docs/Architecture/Settings_Architecture.md first (rules, recipes, \"Refuse on sight\"). A change pays "
     "for its own mode's keys; stored values are read-only (`thaw` to edit); one declaration and one default per key; "
     "migrate only at load. Never raise a cost contract or loosen a guard to land a change."),
    (r"\bpreset", "Presets are mutable authored content: never test, list or build around their names or contents."),
    (r"vsync|pacer|refresh rate|90 ?hz|swap ?interval|\bcadence\b",
     "Cadence, vsync, pacer and presentation are off limits; never a cause or a candidate."),
    (r"reactiv|\bagc\b", "Never change or touch reactivity."),
    (r"studio_harness|d1_run|live_check|saver run|run the saver|main_dashboard",
     "Saver and Dashboard runs: hidden routes only (`--hidden`), never D0, console children with CREATE_NO_WINDOW."),
    (r"\bshow\(|showpopup|window", "A test that shows a window goes through tests/_invisible_windows; nothing visible."),
    (r"render|pixel|picture|mock|contact sheet|screenshot|visual|\blook\b",
     "Judge pictures yourself on 3x nearest-neighbour sheets, area by area against the goal picture and the last "
     "accepted version; mocks are the bar; never claim a match the crops do not show."),
    (r"proof preset|uplift",
     "Be very critical: a new proof preset or an older preset's uplift stays open below the mock's detail; only the "
     "operator closes it below the bar."),
    (r"shader|glsl|primitive|geometry|\bmesh|vulkan|opengl",
     "Vulkan only and one version of everything: no OpenGL version, proof or run, no thought for cards that lack something, "
     "and nothing that works today is taken away. A body with edges is mesh shader geometry, never a height map."),
    (r"extruded bubble|\beb\b", "Judge Extruded Bubble on Night Water or Kelp, never the outdated frozen EB."),
    (r"\.md\b|\bdocs?\b",
     "Doc edits: normalise CRLF first, match anchors word by word, run tools/doc_wrap.py --fix on the .md you touched. "
      "Name roles (lead, builder, auditor), never a model, a version or a provider."),
    (r"webp|showcase|animat|transition media",
     "No animated media unless the operator asks; transition media uses a dark and a bright Usu scene "
     "(tools/usu_scenes.py)."),
    (r"worktree", "Never remove a worktree that holds a junction."),
    (r"\bwsl|linux|debian", "WSL2 runs are the lead's call and few: none unless the brief asks for it; rerun only the files that failed."),
    (r"--isolated", "`--isolated` only to find a hang, never with a wide set."),
)


def brief_rules(text):
    """The standing rules for a brief: the core, then each topic rule whose words the brief uses."""
    return list(CORE_RULES) + [rule for pattern, rule in TOPIC_RULES if re.search(pattern, text)]


#: What the operator has ruled out and the lead's briefs asked for all the same (26 Dec 2026: the rule on OpenGL and lesser
#: cards had stood in Docs/Guardrails.md since 17 Dec, and the ice went eight rounds without mesh shaders). (what is asked for,
#: the rule). One sentence is judged at a time, and one that says no to it is no request.
RULED_OUT = (
    (re.compile(r"\bboth (?:graphics )?(?:apis|backends)\b|\bopengl (?:twin|version|form|parity|proof|run|port)\b|"
                r"\b(?:prove|proof|proved|run|test|tests|check|measure|port|build|draw)\b[^.;\n]{0,50}\bopengl\b|"
                r"\bopengl\b[^.;\n]{0,20}\b(?:too|as well|also)\b"),
     "New work is Vulkan only: no OpenGL version, proof or run. OpenGL is a static fallback that must not get worse."),
    (re.compile(r"\b(?:cards|gpus?|devices?|hardware)\b[^.;,\n]{0,20}\b(?:without|lack|lacks|lacking|with no)\b|"
                r"\b(?:an?|any|every|graphics) card (?:without|that lacks|lacking|with no)\b|"
                r"\b(?:older|old|weaker|lesser) (?:cards?|gpus?|hardware)\b|"
                r"\b(?:vertex|simpler|second|lesser|cheaper) (?:form|version)\b"),
     "One version of everything: nothing is designed, proved or doubled for cards that lack something."),
)
#: A shape made as if it were ground. Fine beside mesh shader bodies, never in their place.
AS_GROUND = re.compile(r"\bheight[ -]?(?:maps?|fields?)\b|\bheight by cells\b|\braymarch\w*|\bray[ -]march\w*|\bmarched\b")
SAYS_NO = re.compile(r"\b(?:no|not|never|nor|none|neither|nothing|don't|doesn't|without|instead|drop|dropped|cancel\w*|static)\b")
OPERATOR_OK = re.compile(r"\[operator-ok:[^\]]{8,}\]", re.I)
AUDITS = re.compile(r"\byou audit\b|\byou judge\b|\byou are (?:the|an?) [\w ]{0,20}(?:auditor|judge)\b|\bmerge as it is\b", re.I)
DRAWS = re.compile(r"\b(?:shaders?|glsl|primitives?|geometry|preset's picture|whole scene|new mode|ice)\b", re.I)
ASKED = re.compile(r"^[^\w\n]*asked for\W*?:[\s*]*(.+)$", re.I | re.M)
#: A third round, or a later one: by then the way is in question and not only its last result (26 Dec: the ice went eight
#: rounds on a height map, and the rule to stop after two stood in the handbook all the while).
LATER_ROUND = re.compile(r"\bround (?:three|four|five|six|seven|eight|nine|ten|eleven|twelve|[3-9]|1\d)\b", re.I)
#: A page that quotes the operator: the word, then an opening quotation mark close behind it.
QUOTES_OPERATOR = re.compile(r"\boperator\b[^\"\u201c\n]{0,60}[\"\u201c]\w", re.I)


def quoted_pages(payload):
    """The lines a commit would add to pages (.md) that quote the operator, against the last commit."""
    cwd = str(payload.get("cwd") or REPO)
    try:
        out = subprocess.run(["git", "-C", cwd, "diff", "HEAD", "-U0", "--", "*.md"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=6).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    gone = {line[1:].strip() for line in out.splitlines() if line.startswith("-")}
    return [line[1:].strip() for line in out.splitlines() if line.startswith("+") and not line.startswith("+++")
            and QUOTES_OPERATOR.search(line) and line[1:].strip() not in gone]


def brief_refusal(raw, tool, title=""):
    """Why a brief (Agent) or a message (SendMessage) may not go out, or None."""
    if OPERATOR_OK.search(raw):
        return None
    text = raw.lower()
    for sentence in re.split(r"(?<=[.;!?])\s|\n", text):
        for asked, rule in RULED_OUT:
            found = asked.search(sentence)
            if found and not SAYS_NO.search(sentence.replace(found.group(0), " ")):
                return f"The operator has ruled this out: \"{sentence.strip()[:200]}\". {rule} (Docs/Guardrails.md, Non-negotiable boundaries.)"
    if AS_GROUND.search(text) and "mesh shader" not in text and not AUDITS.search(raw):
        return ("This has a shape drawn from a height map or by marching and says nothing of mesh shaders. A body with edges is mesh "
                "shader geometry (Docs/Reference/Primitives.md, \"First: draw it as what it is\"). Say which it is.")
    if AUDITS.search(raw):
        return None
    if LATER_ROUND.search(title + "\n" + raw[:300]) and not re.search(r"^[^\w\n]*(?:new way|same way because)\W*:\W*\w", raw, re.I | re.M):
        return ("A third round or a later one: is the way itself wrong? Say \"New way: ...\", or \"Same way because: ...\" with what the last "
                "two rounds gained against the goal (Orchestrator_Handbook.md, section 1b).")
    if tool != "Agent":
        return None
    asked = ASKED.search(raw)
    if not asked or len(asked.group(1)) < 20:
        return ("A builder's brief begins with a line \"Asked for: ...\": what the operator wants, in our own words with every detail "
                "they gave, or \"none\" and why the work is done (Orchestrator_Handbook.md, section 1b).")
    if DRAWS.search(raw) and not re.search(r"^[^\w\n]*drawn with\W*:\W*\w", raw, re.I | re.M):
        return ("This work draws something: a line \"Drawn with: ...\" names the primitive (mesh shaders for a body with edges), or says "
                "\"nothing new is drawn\".")
    return None


CRLF_NOTE = ("Doc edit: normalise \\r\\n to \\n first; match each anchor word by word with \\s+ between words "
             "(doc_wrap reflows lines); check every anchor before writing anything; doc_wrap only the .md you touched.")


def _anchored_doc_edit(command):
    """A script that edits a doc by anchored replacement (the heredoc body included) without normalising CRLF."""
    if not re.search(r"\.md\b", command) or not re.search(r"read_bytes|read_text|open\(", command):
        return False
    if not re.search(r"\.index\(|\.count\(|\.replace\(", command):
        return False
    return "\\r\\n" not in command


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


PYTEST_RE = re.compile(r"\bpytest\b|run_chunked\.py")
_COUNT = lambda word, out: any(int(n) for n in re.findall(rf"\b(\d+) {word}\b", out))


def _failed_path():
    return os.path.join(HERE, "srpss_failed_tests.json")


def _failed_tests():
    try:
        with open(_failed_path(), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def _checkout(payload):
    return os.path.normcase(os.path.normpath(str(payload.get("cwd") or REPO)))


def _without_prose(command):
    """A command without its prose (a heredoc's body, a commit message, an echo): what it runs."""
    command = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n\1\b", " ", command, flags=re.S)
    command = re.sub(r"@'.*?\n'@", " ", command, flags=re.S)
    return re.sub(r"(-m|--message|echo|printf|Write-Output)\s+(\"(?:[^\"\\]|\\.)*\"|'[^']*')", " ", command, flags=re.S)


def push_unguarded(command):
    """Whether ``command`` pushes after tests whose failure would not stop it: anything but ``&&`` (or ``if ...; then``)
    between them, or a pipe that hides pytest's exit code."""
    for push in PUSH_RE.finditer(command):
        tests = [m for m in PYTEST_RE.finditer(command, 0, push.start())]
        if not tests:
            continue
        between = command[tests[-1].end():push.start()]
        start = max(command.rfind(mark, 0, tests[-1].start()) for mark in ("\n", ";", "&&", "(")) + 1
        if re.match(r"&?\s*if\s+", command[start:]) and "then" in between:
            tested, _then, inside = between.partition("then")
            guarded = "|" not in tested and tested.count(";") <= 1 and not re.search(r"\b(else|elif|fi)\b", inside)
        else:
            plain = re.sub(r"\d?>&\d|&>+", " ", between)
            piped = re.search(r"(?<!\|)\|(?!\|)", plain) and "pipefail" not in command
            guarded = "&&" in plain and not piped and not re.search(r";|\n|\|\||(?<!&)&(?!&)", plain.replace("\\\n", " "))
        if not guarded:
            return True
    return False


def mode_tested(payload):
    command = _without_prose(str((payload.get("tool_input") or {}).get("command") or ""))
    command = re.sub(r"\bpytest\b[^\n;&|]*--help", " ", command)      # pytest's own help runs nothing; another tool's says nothing
    if not PYTEST_RE.search(command):
        return
    answer = payload.get("tool_response")
    out = "\n".join(str(answer.get(k) or "") for k in ("stdout", "stderr")) if isinstance(answer, dict) else str(answer or "")
    failed = {FWD(f) for f in re.findall(r"^(?:FAILED|ERROR) (tests[/\\][\w./\\-]+?\.py)", out, flags=re.M)}
    if not failed and (_COUNT("failed", out) or _COUNT("errors?", out) or "no tests ran" in out):
        failed = {"*"}
    passed = _COUNT("passed", out)
    if not failed and not passed:
        return                                  # in the background, or its result went to a file: nothing known
    everything = _failed_tests()
    here = set(everything.get(_checkout(payload), []))
    named = {FWD(f) for f in re.findall(r"tests[/\\][\w./\\-]+?\.py", command)}
    if passed:
        here -= (named - failed) | {"*"}
    here |= failed
    everything[_checkout(payload)] = sorted(here)
    _write(_failed_path(), json.dumps({k: v for k, v in everything.items() if v}, indent=1))


def push_refusal(payload, command):
    """Why this push may not go, or None."""
    if not PUSH_RE.search(command):
        return None
    if push_unguarded(command):
        return ("Push refused: tests run in the same command and their failure would not stop the push. Join them with "
                "`&&` and no pipe (`pytest ... > log 2>&1 && git push`), or push in the next call once you have read them.")
    standing = _failed_tests().get(_checkout(payload))
    if standing and not PYTEST_RE.search(command):
        named = "a run that failed or ran nothing" if standing == ["*"] else ", ".join(standing[:6])
        return (f"Push refused: tests stand failed in this checkout ({named}). Fix and rerun them; if they are not this "
                "push's, say why and add [tests-ok] to the command.")
    return None


WAIT_NOTE = ("Refused: a sleep of a guessed length wakes you too early or too late, and each wake reads your whole context "
             f"again. First do what needs no run. Then wait with {HOW_TO_WAIT}. Do not end your turn to wait.")
_SLEEP_RE = re.compile(r"\b(?:sleep|start-sleep(?:\s+-(?:seconds|s))?)\s+(\d+)", re.I)
_POLL_RE = re.compile(r"\b(?:until|while)\b[^\n]*\bsleep\b", re.I)
_STARTS_RE = re.compile(r"(?:^|[;&|\n(]\s*)[\"']|\bpython(?:\.exe)?\b|\bpytest\b|\S\.exe\b|\bstart-process\b|\b(?:bash|sh|cmake|"
                        r"ninja|gh|ffmpeg)\s", re.I)


def only_waits(command):
    """Whether ``command`` sleeps half a minute or more, or polls, and has started nothing that it could be waiting for:
    what a helper does while its own run goes on elsewhere (26 Dec 2026)."""
    long_sleep = next((m for m in _SLEEP_RE.finditer(command) if int(m.group(1)) >= 30), None)
    waits = [m.start() for m in (long_sleep, _POLL_RE.search(command)) if m]
    if not waits:
        return False
    before = command[:min(waits)]
    return not _STARTS_RE.search(re.sub(r"(?<=[\w\s(=])(\"[^\"]*\"|'[^']*')", " ", before))


PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif")


def unjudged_pictures(files):
    """The pictures among ``files`` that nobody but the lead has judged: no AUDIT.md beside them, or one older than they are."""
    left = []
    for name in files or ():
        path = str(name)
        if path.lower().endswith(PICTURES) and os.path.isfile(path):
            audit = os.path.join(os.path.dirname(os.path.abspath(path)), "AUDIT.md")
            if not os.path.isfile(audit) or os.path.getmtime(audit) < os.path.getmtime(path):
                left.append(os.path.basename(path))
    return left


def _deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def mode_check(payload):
    tool = payload.get("tool_name") or ""
    inp = payload.get("tool_input") or {}
    if tool == "SendUserFile":
        left = unjudged_pictures(inp.get("files"))
        if left:
            _deny(f"Not judged yet: {', '.join(left)}. The Visual Auditor sees every picture before the operator does "
                  "(Orchestrator_Handbook.md, section 3, step 5). Its verdict and yours go into AUDIT.md beside the picture; then send it. "
                  "A picture the operator asked to see as it is gets an AUDIT.md that says so.")
        return
    full = ""
    if tool in ("Bash", "PowerShell"):
        raw = full = str(inp.get("command") or "")
        raw = _without_prose(full)      # what it runs, not what it says
    elif tool == "SendMessage":
        raw = str(inp.get("message") or "")
    elif tool == "Agent":
        raw = str(inp.get("prompt") or "")
    else:
        return
    text = raw.lower()
    if tool in ("Bash", "PowerShell") and "[tests-ok]" not in full:
        refusal = push_refusal(payload, raw)
        if refusal:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": refusal}}))
            return
    if tool in ("Bash", "PowerShell") and re.search(r"\bgit\b[^\n;&|]*\bcommit\b", raw) and "[quote-ok]" not in full:
        lines = quoted_pages(payload)
        if lines:
            _deny(f"This commit quotes the operator: \"{lines[0][:160]}\". Retell it in our own words with every detail (their order of "
                  "25 Dec; Orchestrator_Handbook.md, section 1). [quote-ok] only where the wording itself decides.")
            return
    if tool in ("Bash", "PowerShell") and payload.get("agent_id") and only_waits(raw):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": WAIT_NOTE}}))
        return
    if tool in ("Agent", "SendMessage") and inp.get("subagent_type") not in LOOKUP_TYPES:
        refusal = brief_refusal(raw, tool, str(inp.get("description") or inp.get("summary") or ""))
        if refusal:
            _deny(refusal)
            return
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
    if tool == "Agent":
        if inp.get("subagent_type") in LOOKUP_TYPES or STANDING_HEADER in raw:
            return
        rules = brief_rules(text)
        amended = dict(inp)
        amended["prompt"] = raw.rstrip() + "\n\n" + STANDING_HEADER + "\n" + "\n".join(f"- {r}" for r in rules)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                 "updatedInput": amended}}))
        return
    notes = [message for applies, satisfied, message, _denies in CHECKS if applies(text) and not satisfied(text)]
    if notes:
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
    text = (f"After compaction (lead session only; a subagent ignores this): reread only the sections the task in hand "
            f"needs: the plan's order entry and its box ({FWD(PLAN_TOC)} has the outline with line numbers), "
            f"handoff.md if present, and the memory files whose index lines bear on it. No helper agent.")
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
        how = f"spawn it with the range {rng} (the Workhorse's model, worktree"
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
    if text and (len(text) <= 400 and WAIT_RE.search(text) or WAKES_RE.search(text)):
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
    elif mode == "tested":
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        mode_tested(payload)
    elif mode == "substop":
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        mode_substop(payload)
    elif mode == "digest":
        build_digest()
        print(f"{os.path.getsize(PLAN_TOC)} bytes {PLAN_TOC}")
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
