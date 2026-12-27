"""SRPSS hooks: local scripts, no model tokens. Rules: Docs/Guides/Orchestrator_Handbook.md section 1b.

Modes:
  compact  SessionStart(matcher "compact"): rebuilds the plan's outline, then one line telling the lead what to reread.
  check    PreToolUse(Agent|SendMessage|Bash|PowerShell|SendUserFile):
           - refuses a git push while tests of this checkout stand failed, or in one command with pytest whose failure would not
             stop it ([tests-ok] with a reason lets it through);
           - refuses a brief or a message that asks for what the operator has ruled out (``RULED_OUT``), and a builder's brief that
             does not say what was asked for or what a shape is drawn with (``brief_refusal``; "[operator-ok: <what they allowed>]"
             lets it through);
           - refuses a helper's sleep of a guessed length;
           - appends the standing rules that bear on a work brief (``brief_rules``; [rules-ok] skips it);
           - reminds of a slip that a command itself commits, each reminder once for a context.
           - says at each sending which picture goes out without a note of what was seen (``unjudged_pictures``);
           - tells a helper past ``HANDOVER_AT`` tokens to hand over, and the lead that messages one (``handover_note``).
  tested   PostToolUse(Bash|PowerShell): notes the test files a pytest run left failed, and clears those that pass.
  substop  SubagentStop: a helper that ends its turn only to wait on a run is sent back once with how to wait (every stop wakes the
           lead's larger context). stop_hook_active lets the next stop through, so it can never loop.
  digest   rebuilds the plan's outline (srpss_plan_toc.md) by hand.
  show     prints the state.

Counted on 27 Dec 2026 over two weeks: 42 pushes and 6 briefs refused, 22 stops sent back, and some 1,300 reminders, most of them the same
one again; since then a reminder comes once, and none hangs on a message that has already gone out. Wiring:
.claude/hooks/hooks.settings.json (merge its "hooks" into .claude/settings.local.json). State and outline: ~/.claude/hooks/.
"""
import json
import os
import re
import sys
import time

REPO = os.path.normcase(os.path.normpath(r"F:\Programming\Apps\ShittyRandomPhotoScreenSaver"))
PUSH_RE = re.compile(r"\bgit\b(?:\s+-C\s+\S+)?(?:\s+-c\s+\S+)*\s+push\b")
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

def _named_tests(t):
    """Whether a run_chunked command names what it runs: a test file or a folder of tests, not only the runner itself."""
    return re.search(r"\btests[/\\](?!run_chunked\b)[\w./\\*-]+", t) is not None

#: The slips a command can commit by itself: (name, whether it does, what to say). Each is said once for a context.
SLIPS = (
    ("poll", lambda t: re.search(r"\b(until|while)\b[^;\n]*;\s*do\b[^\n]*\bsleep\b", t),
     "No polling loop: run the long command itself in the background and wait for its notice."),
    ("saver", lambda t: _runs_saver(t) and "--hidden" not in t and "--help" not in t,
     "Saver runs: hidden routes only (`--hidden`), no visible window, never D0; console children with CREATE_NO_WINDOW."),
    ("suite", lambda t: re.search(r"python[\w.]*\"?\s[^;|&\n]*run_chunked\.py", t) and not _named_tests(t) and "--help" not in t,
     "That is the whole suite: name the test files the change touches."),
    ("isolated", lambda t: "--isolated" in t, "`--isolated` only to find a hang: it takes hours."),
    ("qpa", lambda t: re.search(r"qt_qpa_platform\s*=", t), "Never force QT_QPA_PLATFORM."),
)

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
    "In a worktree of your own commit on its branch at every working stage and before every stop (`--allow-empty` if nothing tracked "
    "changed): a worktree without a commit is deleted when you stop, .artifacts/handover with it. Never commit in the main checkout, never "
    "git stash, checkout or reset; a negative control copies the file aside, breaks it, runs, copies it back and checks with cmp.",
    "One task, then you are done: report, and a successor takes the next. Past about 200k tokens of context hand over at the next "
    "working stage (.artifacts/handover/REPORT.md). If you have tried the same thing twice, stop and say so.",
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
    "A defect outside your task: report file:line, the mechanism and a proposed fix, and leave it. What you replace goes with your change: no "
    "dead code, stale comment or debris. Never degrade Windows behaviour. Scratch under D:/Temp/Scratch/SRPSS/scratch, deleted before "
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
    (r"render|pixel|picture|mock|contact sheet|screenshot|visual|\blook\b|\baudit",
     "In a look the operator has accepted, a fault you find is a finding for the lead, never work: do not mend it and do not "
     "write it on any list (Docs/Guardrails.md, accepted looks). Say whether it shows at normal size and in motion, and "
     "whether it may be only light, water or a reflection."),
    (r"proof preset|uplift",
     "Be very critical: a new proof preset or an older preset's uplift stays open below the mock's detail."),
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

def _has_lookup(payload):
    """Whether the checkout this runs in has the lookup tool."""
    here = os.path.abspath(str(payload.get("cwd") or REPO))
    while not os.path.exists(os.path.join(here, "tools", "code_lookup.py")):
        if os.path.dirname(here) == here:
            return False
        here = os.path.dirname(here)
    return True

def _not_yet_told(payload, notes):
    """The texts of ``notes`` (name, text) that this context has not had yet; a context is told each one once in two days."""
    if not notes:
        return []
    scope = f"{payload.get('session_id') or ''}:{payload.get('agent_id') or 'lead'}"
    state = load()
    told = {k: t for k, t in (state.get("told") or {}).items() if time.time() - t < 2 * 86400}
    fresh = [(name, text) for name, text in notes if f"{scope}:{name}" not in told]
    if fresh:
        told.update({f"{scope}:{name}": int(time.time()) for name, _text in fresh})
        state["told"] = told
        save(state)
    return [text for _name, text in fresh]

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
    # a checkout that is gone, or a test file that is, can never pass again
    standing = {k: [f for f in v if f == "*" or os.path.exists(os.path.join(k, f))] for k, v in everything.items() if os.path.isdir(k)}
    _write(_failed_path(), json.dumps({k: v for k, v in standing.items() if v}, indent=1))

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

#: Where a successor takes over. As a rule on a page it was passed by 125 of 186 helpers (21 to 27 Dec 2026), so it is said
#: when it happens, and again every ``HANDOVER_AGAIN``.
HANDOVER_AT = 200_000
HANDOVER_AGAIN = 50_000
HANDOVER_HELPER = ("Your context holds {k}k tokens: the handover point is 200k. Take on nothing new. If a step or two are left, finish them; "
                   "otherwise end the stage you are in, commit, write .artifacts/handover/REPORT.md (what is done, what was tried and "
                   "failed, the next action) and end with your report: a successor takes the rest. An auditor reports what it found "
                   "and names what it has not read.")
HANDOVER_LEAD = ("{to} holds {k}k tokens, past the 200k handover point. Only a correction to its own unmerged task still goes to it; "
                 "anything else goes to a successor with its handover page.")

def context_tokens(path):
    """How many tokens the last answer in a transcript was given on, 0 if unknown. Read from the end: a transcript can hold gigabytes."""
    try:
        with open(path, "rb") as handle:
            size = handle.seek(0, 2)
            for reach in (1 << 18, 1 << 22, 1 << 25):
                handle.seek(max(0, size - reach))
                for line in reversed(handle.read().split(b"\n")):
                    if not line.startswith(b'{"parentUuid"') or b'"usage"' not in line:
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    used = (row.get("message") or {}).get("usage") if row.get("type") == "assistant" else None
                    total = sum(used.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens",
                                                           "cache_creation_input_tokens")) if used else 0
                    if total:
                        return total
                if reach >= size:
                    break
    except OSError:
        pass
    return 0

def _helper_transcript(payload, agent):
    """A helper's own transcript: beside the session's, under subagents/."""
    session = str(payload.get("transcript_path") or "")
    name = re.sub(r"^agent-", "", str(agent or ""))
    if not session or not re.fullmatch(r"[\w-]+", name):
        return ""
    if os.path.basename(session) == f"agent-{name}.jsonl":
        return session
    return os.path.join(os.path.splitext(session)[0], "subagents", f"agent-{name}.jsonl")

def handover_note(payload, agent, said):
    """``said`` with the helper's tokens once it is past ``HANDOVER_AT``, again at every ``HANDOVER_AGAIN`` more and after a
    compaction; otherwise None."""
    tokens = context_tokens(_helper_transcript(payload, agent))
    if tokens < HANDOVER_AT:
        return None
    scope = f"{payload.get('session_id') or ''}:{payload.get('agent_id') or 'lead'}:{agent}"
    state = load()
    told = {k: v for k, v in (state.get("handover") or {}).items() if time.time() - v[1] < 2 * 86400}
    last = told.get(scope, [0, 0])[0]
    if abs(tokens - last) < HANDOVER_AGAIN:
        return None
    told[scope] = [tokens, int(time.time())]
    state["handover"] = told
    save(state)
    return said.format(k=tokens // 1000, to=agent)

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
            emit("PreToolUse", f"Going out without a note of what was seen: {', '.join(left)}. A second pair of eyes is good at a milestone; "
                               "say in the message what is weak, and note it in AUDIT.md beside the picture when there is something to keep.")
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
    if tool in ("Bash", "PowerShell") and payload.get("agent_id") and only_waits(raw):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": WAIT_NOTE}}))
        return
    if tool in ("Agent", "SendMessage") and inp.get("subagent_type") not in LOOKUP_TYPES:
        refusal = brief_refusal(raw, tool, str(inp.get("description") or inp.get("summary") or ""))
        if refusal:
            _deny(refusal)
            return
    if "[rules-ok]" in text:
        return
    if tool in ("Bash", "PowerShell"):
        notes = [(name, said) for name, slips, said in SLIPS if slips(text)]
        if _anchored_doc_edit(full):
            notes.append(("crlf", CRLF_NOTE))
        if _searches_a_code_name(raw) and _has_lookup(payload):
            notes.append(("lookup", LOOKUP_NOTE))
        fresh = _not_yet_told(payload, notes)
        said = ["Rules check: " + " ".join(fresh)] if fresh else []
        over = handover_note(payload, payload["agent_id"], HANDOVER_HELPER) if payload.get("agent_id") else None
        if over or said:
            emit("PreToolUse", " ".join(filter(None, [over, *said])))
        return
    if tool == "SendMessage":
        over = handover_note(payload, inp.get("to"), HANDOVER_LEAD)
        if over:
            emit("PreToolUse", over)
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

def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}

def save(state):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, STATE)

def emit(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))

def mode_compact():
    build_digest()
    emit("SessionStart", "After compaction (lead session only; a subagent ignores this): read handoff.md if present, then only the sections the "
                         f"task in hand needs: the plan's order entry and its box ({FWD(PLAN_TOC)} has the outline with line numbers), and the "
                         "memory files whose index lines bear on it. No helper agent.")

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
    reading = {"check": mode_check, "tested": mode_tested, "substop": mode_substop}
    if mode in reading:
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        reading[mode](payload)
    elif mode == "compact":
        mode_compact()
    elif mode == "digest":
        build_digest()
        print(f"{os.path.getsize(PLAN_TOC)} bytes {PLAN_TOC}")
    elif mode == "show":
        print(json.dumps(load(), indent=2))
    else:
        print(__doc__)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
