"""No sound comes out of anybody's computer while the audio core is built and tested, and none while the app is. Read from the sources; nothing is
compiled, started or asked. The null-sink program (``native/audio/tests/null_sink``) plays on a real sound server, so it
is held to GitHub's own machines, a server of its own and a sink that leads nowhere; the listing program
(``native/audio/tests/listing``) asks Windows for its devices, so it is held to GitHub's own machines and to questions
that open none; and nothing here consents to a device. Two roads need no consent, each in a module of its own that the
workflow alone builds. The test player (``tools/smp_player.py``) has the one: its listener's own press on Play opens the
device, and nobody else presses. The products have the other, for the app's own short sounds: one owner takes it
(``core/audio/app_sounds.py``), if its start (``engine/app_start.py``) has admitted its process.
Every rule has a control: a source that breaks it is found."""
from __future__ import annotations

import ast
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SWITCH = "SRPSS_AUDIO_NULL_SINK"
CMAKE = "native/audio/CMakeLists.txt"
WORKFLOW = ".github/workflows/audio-module.yml"
PROGRAM = "native/audio/tests/null_sink/main.cpp"
GUARD = "native/audio/tests/null_sink/guard.h"
CONTROLS = "native/audio/controls.json"
LIST_SWITCH = "SRPSS_AUDIO_LISTING"
LISTING = "native/audio/tests/listing/main.cpp"
LIST_GUARD = "native/audio/tests/listing/guard.h"
WASAPI = "native/audio/src/device/wasapi.cpp"
#: The two roads: the switch, its module, the source file and the function that is the road.
LISTENER = ("SRPSS_AUDIO_LISTENER", "_srpss_audio_listener", "listener.cpp", "listenersRoad")
APP = ("SRPSS_AUDIO_APP_SOUND", "_srpss_app_sound", "app_sound.cpp", "appsRoad")
MODULE = "native/audio/src/module.cpp"
PLAYER = "tools/smp_player.py"
PLAYER_TEST = "tests/test_smp_player.py"
#: The music's process: where its one press stands, and where its engine is made.
PLAYBACK, SOUND = "smp/host/playback.py", "smp/host/sound.py"
#: Who is heard by nobody: the music's process and the app's own sounds ask the same.
PROCESS, ADMISSION = "smp/host/process.py", "core/audio/admission.py"
CHECK = "native/audio/check.py"
FILES = (CMAKE, WORKFLOW, PROGRAM, GUARD, CONTROLS, LISTING, LIST_GUARD, WASAPI, MODULE, PLAYER, PLAYER_TEST, CHECK, PROCESS, ADMISSION)


def _naming(word: str, *where: str) -> set[str]:
    """The files that contain this very text. Aside: the documents, this test, and the list of how long each test file takes."""
    found = subprocess.run(["git", "grep", "--untracked", "-l", "-F", "-e", word, "--", *where, ":!Docs", ":!*.md",
                            ":!tests/chunk_duration_baseline.json", f":!tests/{Path(__file__).name}"],
                           cwd=ROOT, capture_output=True, text=True)
    assert found.returncode in (0, 1), found.stderr
    return set(found.stdout.split())


def _sources() -> dict[str, str]:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in FILES}


def _inside(cmake: str, head: str) -> str:
    """What stands between a CMake ``if`` and its ``endif``."""
    lines, depth, inside = cmake[cmake.index(head):].splitlines(), 0, []
    for line in lines:
        word = line.strip()
        depth += word.startswith("if(") - word.startswith("endif(")
        if depth == 0:
            break
        inside.append(line)
    return "\n".join(inside[1:])


def _built_by_the_workflow_alone(sources: dict[str, str], switch: str, unfit: str, names: tuple[str, ...]) -> list[str]:
    """A switch of its own that is off, that CMake refuses outside a workflow and that only the workflow sets."""
    found, cmake = [], sources[CMAKE]
    if not re.search(rf"^option\({switch} .* OFF\)$", cmake, re.MULTILINE):
        found.append("the switch is not off by itself")
    block = _inside(cmake, f"if({switch})")
    if not re.match(rf'\s*if\(NOT "\$ENV\{{GITHUB_ACTIONS\}}" STREQUAL "true" OR {unfit}\)\n\s*message\(FATAL_ERROR', block):
        found.append("CMake builds it outside a GitHub workflow")
    for name in names:
        if name in cmake.replace(block, ""):
            found.append(f"{name} is built without the switch")
    if f"{switch}=ON" not in sources[WORKFLOW]:
        found.append("the workflow does not ask for it")
    return found


def _uncontrolled(sources: dict[str, str], guard: str) -> list[str]:
    """Refusals that no control on the runner takes out (native/audio/controls.py)."""
    controlled = [entry["code"] for entry in json.loads(sources[CONTROLS]) if entry["file"] == guard.split("native/audio/")[1]]
    conditions = re.findall(r"^    if \((.+)\)$", sources[guard], re.MULTILINE)
    return ([] if conditions else ["the guard refuses nothing"]) + [
        f"no control takes out: {condition}" for condition in conditions if not any(condition in code for code in controlled)]


def null_sink_problems(sources: dict[str, str]) -> list[str]:
    """How these sources would let the null-sink program be built, or play, where somebody could hear it."""
    program = sources[PROGRAM]
    found = _built_by_the_workflow_alone(sources, SWITCH, 'NOT CMAKE_SYSTEM_NAME STREQUAL "Linux"',
                                         ("null_sink/main.cpp", "srpss_audio_null_sink", "pulse-simple"))

    # It refuses other places before it does anything, and other sinks before every stream.
    main = program[program.index("int main("):]
    if not re.match(r"int main\([^)]*\)\s*\{\s*if \(const std::string why = refusedPlace\(here\(\)\); !why\.empty\(\)\)\s*"
                    r"refuse\(why\);\s*return test::program\(argc, argv\);\s*\}\s*$", main):
        found.append("main() does something before it looks where it is")
    opened = re.search(r"Answer open\([^)]*\) override\s*\{(.*?)\n    \}", program, re.DOTALL)
    if not opened or not re.match(r"\s*std::vector<Endpoint> sinks;\s*devices_->list\(sinks\);\s*"
                                  r"if \(const std::string why = refusedSinks\(sinks\); !why\.empty\(\)\)\s*"
                                  r"refuse\(why\);\s*return devices_->open\(", opened[1]):
        found.append("a stream is opened before the sinks are known")
    if program.count("->open(") != 1:
        found.append("there is a second way to a stream")
    if not re.search(r"void refuse\([^)]*\)\s*\{[^}]*std::_Exit\([1-9]", program):
        found.append("a refusal does not end the program")

    # Its own server, with the null sink and nothing else, spoken to by name.
    if program.count("pulseDevices(") != 1 or "pulseDevices(server, program)" not in program:
        found.append("a server is spoken to that has not been named")
    if re.findall(r"pa_simple_new\(([^,]+),", program) != ["server.name().c_str()"]:
        found.append("the recorder speaks to a server that has not been named")
    if 'return "unix:" + folder_ + "/socket"' not in program or "mkdtemp" not in program:
        found.append("the socket is not a private one")
    if re.search(r"systemDevices|\bConsent\b", program):
        found.append("it knows a way to this computer's own devices")
    if '"pulseaudio", "pulseaudio", "-n"' not in program:
        found.append("the server loads what the system tells it")
    modules = set(re.findall(r'"(module-[\w-]+)', program))
    if modules != {"module-native-protocol-unix", "module-null-sink"} or program.count('"--load"') != 2:
        found.append(f"the server is given more than a null sink: {sorted(modules)}")

    return found + _uncontrolled(sources, GUARD)


def test_the_null_sink_program_cannot_become_a_sound_here():
    assert null_sink_problems(_sources()) == []
    # No script and no other build names the switch, and nothing else the server's way in.
    assert _naming(SWITCH) == {CMAKE, WORKFLOW, PROGRAM}                    # the last one's own comment
    assert _naming("srpss_audio_null_sink") == {CMAKE, WORKFLOW, PROGRAM, "tools/audio_module_build.py"}
    assert _naming("pulseDevices(") == {"native/audio/src/device/pulse.h", "native/audio/src/device/pulse.cpp", PROGRAM}


#: One broken rule each: the file, what is taken out of it, and what stands there instead.
BROKEN = {
    "on by itself": (CMAKE, 'GitHub\'s own Linux machines only" OFF)', 'GitHub\'s own Linux machines only" ON)'),
    "built anywhere": (CMAKE, 'STREQUAL "true" OR NOT CMAKE_SYSTEM_NAME', 'STREQUAL "true" AND NOT CMAKE_SYSTEM_NAME'),
    "part of the tests": (CMAKE, "    tests/null_sink/guard_test.cpp\n",
                          "    tests/null_sink/guard_test.cpp\n    tests/null_sink/main.cpp\n"),
    "never asked for": (WORKFLOW, f"-D{SWITCH}=ON", ""),
    "looks too late": (PROGRAM, "    if (const std::string why = refusedPlace(here()); !why.empty())\n",
                       "    const Server server;\n    if (const std::string why = refusedPlace(here()); !why.empty())\n"),
    "looks and goes on": (PROGRAM, "    std::_Exit(3);\n", ""),
    "never looks": (PROGRAM, "refusedPlace(here()); !why.empty()", "refusedPlace(here()); false"),
    "any sink": (PROGRAM, "        if (const std::string why = refusedSinks(sinks); !why.empty())\n"
                          "            refuse(why);\n", ""),
    "the user's server": (PROGRAM, "devices_(pulseDevices(server, program))", "devices_(pulseDevices({}, program))"),
    "the user's server, recorded": (PROGRAM, "pa_simple_new(server.name().c_str(),", "pa_simple_new(nullptr,"),
    "a public socket": (PROGRAM, 'return "unix:" + folder_ + "/socket"', 'return "tcp:localhost"'),
    "the system's modules": (PROGRAM, '"pulseaudio", "-n",', '"pulseaudio",'),
    "a real card": (PROGRAM, '"module-null-sink norewinds', '"module-detect norewinds'),
    "a consent": (PROGRAM, "    const std::unique_ptr<Devices> devices_;", "    Consent yes;"),
}


@pytest.mark.parametrize("how", BROKEN)
def test_a_null_sink_program_that_could_be_heard_is_found(how):
    name, code, instead = BROKEN[how]
    sources = _sources()
    assert sources[name].count(code) == 1
    assert null_sink_problems({**sources, name: sources[name].replace(code, instead)})


def test_every_refusal_of_the_null_sink_program_needs_its_control():
    sources = _sources()
    table = json.loads(sources[CONTROLS])
    ours = [entry for entry in table if entry["file"].endswith("null_sink/guard.h")]
    assert ours
    for entry in ours:
        rest = json.dumps([other for other in table if other is not entry])
        assert null_sink_problems({**sources, CONTROLS: rest}), entry["name"]


def listing_problems(sources: dict[str, str]) -> list[str]:
    """How these sources would let the listing program ask, or open, somebody's own devices."""
    program, wasapi = sources[LISTING], sources[WASAPI]
    found = _built_by_the_workflow_alone(sources, LIST_SWITCH, "NOT WIN32", ("listing/main.cpp", "srpss_audio_listing"))

    # It refuses other computers before it does anything.
    main = program[program.index("int main("):]
    if not re.match(r"int main\([^)]*\)\s*\{\s*if \(const std::string why = refusedComputer\(here\(\)\); !why\.empty\(\)\)\s*"
                    r"refuse\(why\);", main):
        found.append("main() does something before it looks where it is")
    if not re.search(r"void refuse\([^)]*\)\s*\{[^}]*std::_Exit\([1-9]", program):
        found.append("a refusal does not end the program")

    # Its questions are those that open nothing, and it has no agreement to more.
    if program.count("systemDevices(") != 1 or "DeviceOutput output(systemDevices({}));" not in program:
        found.append("the devices are not behind an output that has no consent")
    asked = set(re.findall(r"\boutput(?:\.|->)(\w+)\(", program))
    if asked != {"listen", "look", "state"}:
        found.append(f"it asks the output for more: {sorted(asked)}")
    for word in ("Consent", "IAudioClient", "Activate", "Engine", "Player", "Setup"):
        if word in program:
            found.append(f"it knows {word}")
    # And what those questions reach in Windows' file reads what is written down and never touches a device.
    head = r"^    (?:static )?[\w:<>]+ (\w+)\([^\n]*"
    methods = dict(re.findall(head + r"\n    \{\n(.*?)^    \}", wasapi, re.DOTALL | re.MULTILINE)
                   + re.findall(head + r" (\{ .* \})$", wasapi, re.MULTILINE))
    for name in ("list", "standard", "present", "worn", "watch", "ready", "find", "idOf", "nameOf"):
        if name not in methods:
            found.append(f"nobody can say what {name}() does")
        elif re.search(r"IAudioClient|clientOf|Activate|mixOf", methods[name]):
            found.append(f"{name}() touches the device")
    return found + _uncontrolled(sources, LIST_GUARD)


def test_the_listing_program_asks_nobodys_own_computer_and_opens_nothing():
    assert listing_problems(_sources()) == []
    assert _naming(LIST_SWITCH) == {CMAKE, WORKFLOW, LISTING}               # the last one's own comment
    assert _naming("srpss_audio_listing") == {CMAKE, WORKFLOW, LISTING, "tools/audio_module_build.py"}


LIST_BROKEN = {
    "on by itself": (CMAKE, 'GitHub\'s own Windows machines only" OFF)', 'GitHub\'s own Windows machines only" ON)'),
    "built anywhere": (CMAKE, 'STREQUAL "true" OR NOT WIN32)', 'STREQUAL "true" AND NOT WIN32)'),
    "part of the tests": (CMAKE, "    tests/listing/guard_test.cpp\n",
                          "    tests/listing/guard_test.cpp\n    tests/listing/main.cpp\n"),
    "never asked for": (WORKFLOW, f"{LIST_SWITCH}=ON", f"{LIST_SWITCH}=OFF"),
    "looks too late": (LISTING, "    if (const std::string why = refusedComputer(here()); !why.empty())\n",
                       "    told();\n    if (const std::string why = refusedComputer(here()); !why.empty())\n"),
    "looks and goes on": (LISTING, "    std::_Exit(3);\n", ""),
    "never looks": (LISTING, "refusedComputer(here()); !why.empty()", "refusedComputer(here()); false"),
    "asks what a device would take": (LISTING, "    output.look();\n", "    output.look();\n    output.likely({});\n"),
    "opens one": (LISTING, "    output.look();\n", "    output.look();\n    Format given;\n    output.open(given, given);\n"),
    "speaks to them itself": (LISTING, "    DeviceOutput output(systemDevices({}));\n",
                              "    const auto devices = systemDevices({});\n    DeviceOutput output(nullptr);\n"),
    "a consent": (LISTING, "    Bell bell;\n", "    Bell bell;\n    Consent yes;\n"),
    "a question that wakes the device": (WASAPI, "{ return find(device) != nullptr; }",
                                         "{ return clientOf(find(device).get(), nullptr) != nullptr; }"),
    "a list that wakes the device": (WASAPI, "        all.clear();\n        HRESULT result = S_OK;\n",
                                     "        all.clear();\n        HRESULT result = S_OK;\n        clientOf(nullptr, &result);\n"),
}


@pytest.mark.parametrize("how", LIST_BROKEN)
def test_a_listing_program_that_could_reach_a_device_is_found(how):
    name, code, instead = LIST_BROKEN[how]
    sources = _sources()
    assert sources[name].count(code) == 1
    assert listing_problems({**sources, name: sources[name].replace(code, instead)})


def test_every_refusal_of_the_listing_program_needs_its_control():
    sources = _sources()
    table = json.loads(sources[CONTROLS])
    ours = [entry for entry in table if entry["file"].endswith("listing/guard.h")]
    assert ours
    for entry in ours:
        rest = json.dumps([other for other in table if other is not entry])
        assert listing_problems({**sources, CONTROLS: rest}), entry["name"]


def _givers(texts: dict[str, str]) -> set[str]:
    return {name for name, text in texts.items() if re.search(r"\bconsent\s*=|[\"']consent[\"']", text)}


#: Who may make an engine that takes a device for itself, where the user wishes that: the music's process. The module's own check
#: gives the leave to an engine that plays into memory.
LEAVE = {"smp/host/sound.py", "native/audio/check.py"}


def _takers(texts: dict[str, str]) -> set[str]:
    """Who makes an engine with the leave, and who gives it to one that has a way to a device without being the music's process."""
    found = set()
    for name, text in texts.items():
        for call in re.findall(r"\bEngine\(((?:[^()]|\([^()]*\))*)\)", text):
            if re.search(r"\balone\s*=", call) and (name not in LEAVE or (name.startswith("native/") and re.search(r"\b(listener|app|consent)\s*=", call))):
                found.add(name)
    return found


def test_only_the_musics_process_makes_an_engine_that_may_have_a_device_for_itself():
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in _naming("Engine(", "*.py") if name != "tests/test_smp_no_sound_here.py"}
    assert "native/audio/check.py" in texts and _takers(texts) == set()
    for name, call in (("tools/smp_player.py", "core.module.Engine(listener=True, alone=True)"), ("smp/other.py", "Engine(rate=max(1, 2), alone = leave)"),
                       ("native/audio/check.py", "Engine(alone=True, listener=True)")):
        assert _takers({name: call}) == {name}                                # the control: planted, it is found
    assert _takers({"smp/host/sound.py": "Engine(listener=True, alone=True)", "native/audio/check.py": "Engine(alone=True)"}) == set()


def test_nobody_here_consents_to_a_device():
    """A consent is what the operator gives to one run. No script or test contains one, and the tests' program has no way
    to a device: what reaches one is compiled into the module alone."""
    texts = {name: (ROOT / name).read_text(encoding="utf-8")
             for name in _naming("consent", "*.py", "*.ps1", "*.sh", "*.yml") if name.startswith(("native/", "smp/", "tools/", "tests/", ".github/"))
             and _names_the_core(name)}
    assert _givers(texts) == set()
    assert _givers({"tool.py": "core.Engine(consent=dict(what='a song', most=-40, seconds=10))"}) == {"tool.py"}

    cmake = (ROOT / CMAKE).read_text(encoding="utf-8")
    for head in ("add_library(srpss_audio OBJECT", "add_executable(srpss_audio_tests"):
        body = cmake[cmake.index(head):]
        assert not re.search(r"device/(wasapi|pulse)\.cpp", body[:body.index(")")])


def _scripts() -> dict[str, str]:
    """Every script and test that knows the audio core or the test player."""
    where = ("native/", "smp/", "tools/", "tests/", ".github/")
    named = _naming("audio", "*.py", "*.ps1", "*.sh", "*.yml") | _naming("smp", "*.py", "*.ps1", "*.sh", "*.yml")
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in named if name.startswith(where)}
    return {name: text for name, text in texts.items() if _names_the_core(name) or "smp_player" in text}


def door_problems(sources: dict[str, str]) -> list[str]:
    """How these sources would give a module a road that is not its own."""
    cmake, module, found = sources[CMAKE], sources[MODULE], []
    for switch, name, file, road in (LISTENER, APP):
        # Its own build alone names the switch, and the module that everything else loads does not have the road.
        found += _built_by_the_workflow_alone(sources, switch, "SRPSS_AUDIO_MEMORY_CHECKED", (name,))
        block = _inside(cmake, f"if({switch})")
        others = cmake.replace(block, "").replace(f"option({switch} ", "").replace(f"if({switch})", "")
        if switch in others:
            found.append("another target gets the switch")
        for program in ("add_executable(srpss_audio_tests", "add_executable(srpss_audio_null_sink"):    # pretended devices, a silent server
            body = others[others.index(program):]
            others = others.replace(body[:body.index(")")], body[:body.index(")")].replace(f"src/device/{file}", "", 1))
        if file in others:
            found.append("the road is compiled into something else than its module, the tests and the silent server's program")
        if module.count(road) != 1:
            found.append("the module names the road twice")
    if not re.search(rf"#if defined\({LISTENER[0]}\)\nconstexpr srpss_audio::Roads kRoads \{{ srpss_audio::{LISTENER[3]}, nullptr \}};\n"
                     rf"#elif defined\({APP[0]}\)\nconstexpr srpss_audio::Roads kRoads \{{ nullptr, srpss_audio::{APP[3]} \}};\n"
                     r"#else\nconstexpr srpss_audio::Roads kRoads \{\};\n#endif\n", module):
        found.append("a module has a road without its switch")
    return found


def road_problems(sources: dict[str, str], scripts: dict[str, str]) -> list[str]:
    """How these sources would let a device be opened by anything but the listener's own press in the test player."""
    player, found = sources[PLAYER], door_problems(sources)

    # Two hands press: the one on the Play button of that window, and the one place in the music's process.
    pressing = {name: len(re.findall(r"\bpress\s*=(?!=)|[\"']press[\"']", text)) for name, text in scripts.items()}
    if {name: count for name, count in pressing.items() if count} != {PLAYER: 1, PLAYBACK: 1}:
        found.append("somebody else presses, or presses twice")
    slot = re.search(r"^    def _pressed\(self\).*?(?=^    \S|\Z)", player, re.DOTALL | re.MULTILINE)
    if not slot or "press=True" not in slot[0]:
        found.append("the press does not stand in the button's slot")
    if player.count("_pressed") != 2 or player.count("self.play_button.clicked.connect(self._pressed)") != 1:
        found.append("the slot is called by something else than the button")

    act = re.search(r"^    def _press\(self\).*?(?=^    \S|\Z)", scripts[PLAYBACK], re.DOTALL | re.MULTILINE)
    if not act or "press=True" not in act[0]:
        found.append("the process presses outside its one place")
    # Only a wish leads there: Play, a song that is picked, files that are opened to be heard. No start and no kept queue does.
    callers = {name for name, body in re.findall(r"^    def (\w+)\((.*?)(?=^    (?:def|@|#)|\Z)", scripts[PLAYBACK], re.DOTALL | re.MULTILINE)
               if "self._press()" in body}
    if callers != {"play", "choose_song", "open"}:
        found.append(f"the process presses by itself: {sorted(callers)}")

    # And one place in each makes an engine that could hear it. The check makes one too, on GitHub's own machines, and never presses.
    listening = {name for name, text in scripts.items() if re.search(r"\blistener\s*=(?!=)|[\"']listener[\"']\s*:\s*True", text)}
    if listening != {PLAYER, CHECK, SOUND}:
        found.append(f"others make a listener's engine: {sorted(listening ^ {PLAYER, CHECK, SOUND})}")
    if not re.search(r"    if silent:\n        core = load\(\)\n        return core\.module\.Engine\(rate=MEMORY_RATE\), core\.module\n"
                     r"    core = load\(name=loader\.LISTENER_NAME\)\n(?:    #.*\n)*"
                     r"    return core\.module\.Engine\(listener=True, alone=True, \*\*shown\(\)\), core\.module\n",
                     scripts[SOUND]) or not re.search(r"if wish is False:\n        return .*\n    if is_our_hidden_desktop\(desktop\):\n        return ",
                                                      sources[ADMISSION]) or not re.search(
            r"why_silent = hushed\(desktop=desktop_name\(\), wish=wish\)\n    try:\n        engine, core = make_engine\(why_silent is not None\)",
            sources[PROCESS]):
        found.append("a silent process gets the module that can open a device")
    if (player.count("listener=True") != 1
            or "core.module.Engine(rate=MEMORY_RATE) if args.memory else core.module.Engine(listener=True)" not in player):
        found.append("the start argument for the memory does not keep it from the devices")
    if ("\n    if name in ROADS and hosted():\n        opens_none = {" not in scripts[CHECK]
            or len(re.findall(r"\b(?:shut|only_read|opens_none)\b", scripts[CHECK])) != 6):
        found.append("the check asks somebody's own computer")
    return found


def test_only_the_listeners_own_press_in_the_test_player_opens_a_device():
    assert road_problems(_sources(), _scripts()) == []
    device = "native/audio/src/device/"
    for (switch, _, file, road), more in ((LISTENER, set()), (APP, {PROGRAM})):
        assert _naming(switch) == {CMAKE, WORKFLOW, MODULE, device + "road.h"}              # the last one's own comment
        assert _naming(road) == {MODULE, device + "road.h", device + file, "native/audio/tests/device_test.cpp"} | more
    assert _naming("press()", "native/audio") == {"native/audio/src/python_engine.cpp", "native/audio/tests/device_test.cpp"}
    # Nobody starts it but its user: those who name it are its test, the notes of those who build and load its module, and
    # its one card in Godzip Foundry, which opens the window on a click and gives it nothing to play.
    foundry = "tools/godzip_foundry.py"
    assert _naming("smp_player") == {PLAYER, PLAYER_TEST, CMAKE, WORKFLOW, "smp/audio/loader.py", "tools/audio_module_build.py", foundry}
    named = [line.strip() for line in (ROOT / foundry).read_text(encoding="utf-8").splitlines() if "smp_player" in line]
    assert named == ['Launcher("Test Player", "Play files through the player\'s own audio core", "smp_player.py"),']


def _refused(what: str) -> str:
    """The lines in which CMake refuses one of the two modules outside the workflow."""
    return f'STREQUAL "true" OR SRPSS_AUDIO_MEMORY_CHECKED)\n        message(FATAL_ERROR "{what} module is built by the workflow only")'


ROAD_BROKEN = {
    "on by itself": (CMAKE, 'own module as well. For the workflow only" OFF)', 'own module as well. For the workflow only" ON)'),
    "the app's on by itself": (CMAKE, 'own short sounds as well. For the workflow only" OFF)',
                               'own short sounds as well. For the workflow only" ON)'),
    "built anywhere": (CMAKE, _refused("The test player's"), _refused("The test player's").replace(" OR ", " AND ")),
    "the app's built anywhere": (CMAKE, _refused("The products'"), _refused("The products'").replace(" OR ", " AND ")),
    "never asked for": (WORKFLOW, f"{LISTENER[0]}=ON", f"{LISTENER[0]}=OFF"),
    "the app's never asked for": (WORKFLOW, f"{APP[0]}=ON", f"{APP[0]}=OFF"),
    "the app's road in the module everything loads": (CMAKE, "    srpss_module(_srpss_audio_core)\n",
                                                      "    srpss_module(_srpss_audio_core src/device/app_sound.cpp)\n"),
    "the app's road in the test player's module": (CMAKE, "    srpss_module(_srpss_audio_listener src/device/listener.cpp)\n",
                                                   "    srpss_module(_srpss_audio_listener src/device/listener.cpp src/device/app_sound.cpp)\n"),
    "the app's switch for the test player's module": (
        CMAKE, "target_compile_definitions(_srpss_audio_listener PRIVATE SRPSS_AUDIO_LISTENER)",
        "target_compile_definitions(_srpss_audio_listener PRIVATE SRPSS_AUDIO_LISTENER SRPSS_AUDIO_APP_SOUND)"),
    "both roads in one module": (MODULE, "kRoads { nullptr, srpss_audio::appsRoad };",
                                 "kRoads { srpss_audio::listenersRoad, srpss_audio::appsRoad };"),
    "in the module everything loads": (CMAKE, "    srpss_module(_srpss_audio_core)\n",
                                       "    srpss_module(_srpss_audio_core src/device/listener.cpp)\n"),
    "in every program": (CMAKE, "    src/device/device_output.cpp\n", "    src/device/device_output.cpp\n    src/device/listener.cpp\n"),
    "the switch for both modules": (CMAKE, "SRPSS_AUDIO_MODULE=${name} ", f"{LISTENER[0]} SRPSS_AUDIO_MODULE=${{name}} "),
    "a road without the switch": (MODULE, "kRoads {};", "kRoads { nullptr, srpss_audio::appsRoad };"),
    "a press when it starts": (PLAYER, "        self.timer.start(TICK_MS)\n", "        self.timer.start(TICK_MS)\n        self._pressed()\n"),
    "a press with the files": (PLAYER, "        self._give(first=True)\n",
                               "        self._give(first=True)\n        self.send('play', press=True)\n"),
    "a press of the process's own": (PLAYBACK, "        elif current is not None:\n            self._give_current(entry_place, rate)\n",
                                     "        elif current is not None:\n            self._give_current(entry_place, rate)\n            self._press()\n"),
    "a second press in the process": (PLAYBACK, 'self._send("play")', 'self._send("play", press=True)'),
    "a silent process with a device": (SOUND, "    if silent:\n", "    if silent and load:\n"),
    "a hidden desktop that is heard": (ADMISSION, "    if is_our_hidden_desktop(desktop):\n", "    if desktop == 'Winlogon':\n"),
    "a process that does not ask": (PROCESS, "make_engine(why_silent is not None)", "make_engine(False)"),
    "a device in spite of the memory": (PLAYER, "if args.memory else", "if args.memory and args.files else"),
    "a test with a device": (PLAYER_TEST, "Engine(rate=smp_player.MEMORY_RATE)", "Engine(listener=True)"),
    "a check that presses": (CHECK, '        engine.command(2, "play")\n        until =', '        engine.command(2, "play", press=True)\n        until ='),
    "a check of anybody's computer": (CHECK, "    if name in ROADS and hosted():\n", "    if name in ROADS:\n"),
}


@pytest.mark.parametrize("how", ROAD_BROKEN)
def test_another_way_to_the_listeners_device_is_found(how):
    name, code, instead = ROAD_BROKEN[how]
    sources, scripts = _sources(), _scripts()
    text = {**scripts, **sources}[name]
    assert text.count(code) == 1
    broken = text.replace(code, instead)
    assert road_problems({**sources, name: broken}, {**scripts, **({name: broken} if name in scripts else {})})


def _names_the_core(name: str) -> bool:
    text = (ROOT / name).read_text(encoding="utf-8")
    return "_srpss_audio_core" in text or "smp.audio" in text or "native/audio" in text or name.startswith(("native/audio/", "smp/"))


OWNER, ADMISSION, MAIN = "core/audio/app_sounds.py", "core/audio/admission.py", "main.py"
#: The start every program shares, which admits, and the programs that make one.
START, PROGRAMS = "engine/app_start.py", {MAIN, "main_player.py"}
FLAG = "core/diagnostics/experiment_flags.py"
WISH = "--app-sounds="
#: What starts a product, which would have its sounds if nobody said a word.
LAUNCHERS = ("tools/linux_smoke_dist.py", "tools/built_product_run.py", "tools/visualizer_switch_abc_harness.py")


def _app() -> dict[str, str]:
    """Every source that says anything of the app's own sounds, and what starts a product."""
    names = {MAIN, OWNER, ADMISSION, FLAG, *LAUNCHERS}
    for word in ("Engine(", "admission", "app_sounds", "AppStart(", WISH):
        names |= _naming(word, "*.py", "*.ps1", "*.sh", "*.yml", "*.iss", "*.json")
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in names}


def app_problems(sources: dict[str, str]) -> list[str]:
    """How these sources would let the app's own sounds be heard from anything but an app that somebody has started."""
    found = []
    # One place makes such an engine, right behind the question whether this process may have it.
    makers = {name for name, text in sources.items()
              if re.search(r"Engine\([^)]*\bapp\s*=", text) and not name.startswith("native/audio/")}
    if makers != {OWNER} or not re.search(
            r"    if \(why := admission\.refused\(\)\) is not None:\n        raise [^\n]+\n"
            r"    return core_module\.load\(\)\.module\.Engine\(app=NAME, volume=level\)\n", sources[OWNER]):
        found.append(f"an engine for the app's sounds is made by {sorted(makers)}, or without asking first")
    # One place admits, behind the return of the last worker. (The rule's own test does it for a moment and plays nothing.)
    ours = r"(?s)from core\.audio(?:\.admission)? import [^\n]*\badmi.*(?:\badmit\(|\badmission\._refusal\s*=)"
    admitting = {name for name, text in sources.items() if re.search(ours, text)} - {"tests/test_app_sounds.py"}
    if admitting != {START} or sources[START].count("admission.admit(") != 1:
        found.append(f"a process is admitted by {sorted(admitting)}")
    starting = {name for name, text in sources.items() if re.search(r"= (?:\w+\.)?AppStart\(", text)} - {START}
    if starting != PROGRAMS:
        found.append(f"a program is started by {sorted(starting)}")
    body = next(node for node in ast.parse(sources[MAIN]).body if isinstance(node, ast.FunctionDef) and node.name == "main").body
    admits = [index for index, node in enumerate(body) if "AppStart(" in ast.unparse(node) or ".announce(" in ast.unparse(node)]
    workers = [index for index, node in enumerate(body)
               if isinstance(node, ast.If) and "sys.argv[1] ==" in ast.unparse(node.test) and isinstance(node.body[-1], ast.Return)]
    if len(admits) != 2 or len(workers) < 4 or min(admits) < max(workers):
        found.append("a worker is admitted")
    # Nobody but a person types the word that lets a run from source be heard, and what starts a product says the other one.
    typing = {name for name, text in sources.items() if WISH + "on" in text or re.search(r"\bapp_sounds\s*=\s*True", text)}
    if typing - {FLAG, ADMISSION, "tests/test_experiment_flags.py"}:
        found.append(f"the word is typed by {sorted(typing)}")
    for name in LAUNCHERS:
        if f'"{WISH}off"' not in sources[name]:
            found.append(f"{name} starts a product that may be heard")
    return found


def test_the_apps_own_sounds_are_for_an_app_that_somebody_has_started():
    assert app_problems(_app()) == []


APP_BROKEN = {
    "nobody asks": (OWNER, "    if (why := admission.refused()) is not None:\n", "    if (why := None) is not None:\n"),
    "somebody else makes one": (START, "        admission.admit(desktop)\n",
                                "        admission.admit(desktop)\n        module.Engine(rate=0, app='SRPSS', volume=1)\n"),
    "a tool starts a program": (LAUNCHERS[1], "\ndef main(", "\nstart = AppStart(sys.argv, name='a tool')\n\n\ndef main("),
    "the owner admits itself": (OWNER, "    from core.audio import core_module\n\n",
                                "    from core.audio import core_module\n\n    admission.admit('Default')\n"),
    "a worker is admitted": (MAIN, "    entrypoint_token = str(entrypoint).strip().lower()\n",
                             "    if sys.argv[1] == '--another-worker':\n        return 0\n"),
    "a tool types the word": (LAUNCHERS[0], f'"{WISH}off", "--frame-trace"', f'"{WISH}on", "--frame-trace"'),
    "a tool forgets it": (LAUNCHERS[1], f'"{WISH}off", ', ""),
    "a tool sets the wish": (LAUNCHERS[2], f'        "{WISH}off", ', f'        "{WISH}off", ExperimentFlags(app_sounds=True), '),
}


@pytest.mark.parametrize("how", APP_BROKEN)
def test_a_sound_of_the_app_that_could_be_heard_unasked_is_found(how):
    name, code, instead = APP_BROKEN[how]
    sources = _app()
    assert sources[name].count(code) == 1
    broken = sources[name].replace(code, instead)
    if how == "a worker is admitted":           # behind the admission instead of before it
        behind = "    start.announce(entrypoint_name, mode.value)\n"
        assert sources[name].count(behind) == 1
        broken = sources[name].replace(behind, behind + instead)
    assert app_problems({**sources, name: broken})


def _with_qt(texts: dict[str, str]) -> set[str]:
    """Python code that has Qt play something, and with it FFmpeg in every product."""
    return {name for name, text in texts.items()
            if re.search(r"^\s*(?:from|import)\b[^#\n]*\bQtMultimedia|import_module\([^)]*QtMultimedia", text, re.MULTILINE)
            or re.search(r"\b(?:QSoundEffect|QMediaPlayer|QAudioSink|QAudioOutput)\(", text)}


def test_nothing_plays_with_qt_multimedia_any_more():
    texts = {name: (ROOT / name).read_text(encoding="utf-8")
             for name in _naming("QtMultimedia", "*.py", "*.qml") | _naming("QSoundEffect", "*.py", "*.qml")}
    assert _with_qt(texts) == set()
    for code in ("from PySide6 import QtCore, QtMultimedia\n", "    from PySide6.QtMultimedia import QMediaPlayer\n",
                 "import PySide6.QtMultimedia as sounds\n", "importlib.import_module('PySide6.QtMultimedia')\n",
                 "effect = QSoundEffect(parent)\n"):
        assert _with_qt({"widget.py": code}) == {"widget.py"}
