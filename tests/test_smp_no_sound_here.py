"""No sound comes out of anybody's computer while the audio core is built and tested. Read from the sources; nothing is
compiled, started or asked. The null-sink program (``native/audio/tests/null_sink``) plays on a real sound server, so it
is held to GitHub's own machines, a server of its own and a sink that leads nowhere; the listing program
(``native/audio/tests/listing``) asks Windows for its devices, so it is held to GitHub's own machines and to questions
that open none; and nothing here consents to a device. The test player (``tools/smp_player.py``) needs no consent: its
listener's own press on Play opens the device, so that road is in the player's own module alone and nobody else presses.
Every rule has a control: a source that breaks it is found."""
from __future__ import annotations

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
ROAD_SWITCH = "SRPSS_AUDIO_LISTENER"
MODULE = "native/audio/src/module.cpp"
PLAYER = "tools/smp_player.py"
PLAYER_TEST = "tests/test_smp_player.py"
CHECK = "native/audio/check.py"
FILES = (CMAKE, WORKFLOW, PROGRAM, GUARD, CONTROLS, LISTING, LIST_GUARD, WASAPI, MODULE, PLAYER, PLAYER_TEST, CHECK)


def _naming(word: str, *where: str) -> set[str]:
    """The files that contain this very text. Aside: the documents, this test, and the list of how long each test file takes."""
    found = subprocess.run(["git", "grep", "--untracked", "-l", "-F", word, "--", *where, ":!Docs", ":!*.md",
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
    if program.count("pulseDevices(") != 1 or "pulseDevices(server)" not in program:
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
    "the user's server": (PROGRAM, "devices_(pulseDevices(server))", "devices_(pulseDevices({}))"),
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
    if program.count("systemDevices()") != 1 or "DeviceOutput output(systemDevices());" not in program:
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
    "speaks to them itself": (LISTING, "    DeviceOutput output(systemDevices());\n",
                              "    const auto devices = systemDevices();\n    DeviceOutput output(nullptr);\n"),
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


def road_problems(sources: dict[str, str], scripts: dict[str, str]) -> list[str]:
    """How these sources would let a device be opened by anything but the listener's own press in the test player."""
    cmake, module, player = sources[CMAKE], sources[MODULE], sources[PLAYER]
    # Its own build alone names the switch, and the module that everything else loads does not have the road.
    found = _built_by_the_workflow_alone(sources, ROAD_SWITCH, "SRPSS_AUDIO_MEMORY_CHECKED", ("_srpss_audio_listener",))
    block = _inside(cmake, f"if({ROAD_SWITCH})")
    others = cmake.replace(block, "").replace(f"option({ROAD_SWITCH} ", "").replace(f"if({ROAD_SWITCH})", "")
    if ROAD_SWITCH in others:
        found.append("another target gets the switch")
    tests = others[others.index("add_executable(srpss_audio_tests"):]
    if others.count("listener.cpp") != 1 or "listener.cpp" not in tests[:tests.index(")")]:
        found.append("the road is compiled into something else than the tests")
    if module.count("listenersRoad") != 1 or not re.search(
            rf"#ifdef {ROAD_SWITCH}\nconstexpr srpss_audio::RoadMaker kRoad = srpss_audio::listenersRoad;\n#else\n"
            r"constexpr srpss_audio::RoadMaker kRoad = nullptr;\n#endif\n", module):
        found.append("the module has the road without the switch")

    # One hand presses: the one on the Play button of that window.
    pressing = {name: len(re.findall(r"\bpress\s*=(?!=)|[\"']press[\"']", text)) for name, text in scripts.items()}
    if {name: count for name, count in pressing.items() if count} != {PLAYER: 1}:
        found.append("somebody else presses, or presses twice")
    slot = re.search(r"^    def _pressed\(self\).*?(?=^    \S|\Z)", player, re.DOTALL | re.MULTILINE)
    if not slot or "press=True" not in slot[0]:
        found.append("the press does not stand in the button's slot")
    if player.count("_pressed") != 2 or player.count("self.play_button.clicked.connect(self._pressed)") != 1:
        found.append("the slot is called by something else than the button")

    # And one place makes an engine that could hear it. The check makes one too, on GitHub's own machines, and never presses.
    listening = {name for name, text in scripts.items() if re.search(r"\blistener\s*=(?!=)|[\"']listener[\"']\s*:\s*True", text)}
    if listening != {PLAYER, CHECK}:
        found.append(f"others make a listener's engine: {sorted(listening ^ {PLAYER, CHECK})}")
    if (player.count("listener=True") != 1
            or "core.module.Engine(rate=MEMORY_RATE) if args.memory else core.module.Engine(listener=True)" not in player):
        found.append("the start argument for the memory does not keep it from the devices")
    if not re.search(r"\n    elif hosted\(\):\n        checks\[[^\]]+\] = shut\(core, folder\)\n", scripts[CHECK]) or scripts[CHECK].count("shut(") != 2:
        found.append("the check asks somebody's own computer")
    return found


def test_only_the_listeners_own_press_in_the_test_player_opens_a_device():
    assert road_problems(_sources(), _scripts()) == []
    device = "native/audio/src/device/"
    assert _naming(ROAD_SWITCH) == {CMAKE, WORKFLOW, MODULE, device + "listener.h"}        # the last one's own comment
    assert _naming("listenersRoad") == {MODULE, device + "listener.h", device + "listener.cpp", "native/audio/tests/device_test.cpp"}
    assert _naming("press()", "native/audio") == {"native/audio/src/python_engine.cpp", "native/audio/tests/device_test.cpp"}
    # Nobody starts it but its user: those who name it are its test, the notes of those who build and load its module, and
    # its one card in Godzip Foundry, which opens the window on a click and gives it nothing to play.
    foundry = "tools/godzip_foundry.py"
    assert _naming("smp_player") == {PLAYER, PLAYER_TEST, CMAKE, WORKFLOW, "smp/audio/loader.py", "tools/audio_module_build.py", foundry}
    named = [line.strip() for line in (ROOT / foundry).read_text(encoding="utf-8").splitlines() if "smp_player" in line]
    assert named == ['Launcher("Test Player", "Play files through the player\'s own audio core", "smp_player.py"),']


ROAD_BROKEN = {
    "on by itself": (CMAKE, 'own module as well. For the workflow only" OFF)', 'own module as well. For the workflow only" ON)'),
    "built anywhere": (CMAKE, 'STREQUAL "true" OR SRPSS_AUDIO_MEMORY_CHECKED)', 'STREQUAL "true" AND SRPSS_AUDIO_MEMORY_CHECKED)'),
    "never asked for": (WORKFLOW, f"{ROAD_SWITCH}=ON", f"{ROAD_SWITCH}=OFF"),
    "in the module everything loads": (CMAKE, "    srpss_module(_srpss_audio_core)\n",
                                       "    srpss_module(_srpss_audio_core src/device/listener.cpp)\n"),
    "in every program": (CMAKE, "    src/device/device_output.cpp\n", "    src/device/device_output.cpp\n    src/device/listener.cpp\n"),
    "the switch for both modules": (CMAKE, "SRPSS_AUDIO_MODULE=${name} ", f"{ROAD_SWITCH} SRPSS_AUDIO_MODULE=${{name}} "),
    "a road without the switch": (MODULE, "kRoad = nullptr;", "kRoad = srpss_audio::listenersRoad;"),
    "a press when it starts": (PLAYER, "        self.timer.start(TICK_MS)\n", "        self.timer.start(TICK_MS)\n        self._pressed()\n"),
    "a press with the files": (PLAYER, "        self._give(first=True)\n",
                               "        self._give(first=True)\n        self.send('play', press=True)\n"),
    "a device in spite of the memory": (PLAYER, "if args.memory else", "if args.memory and args.files else"),
    "a test with a device": (PLAYER_TEST, "Engine(rate=smp_player.MEMORY_RATE)", "Engine(listener=True)"),
    "a check that presses": (CHECK, '        engine.command(2, "play")\n        until =', '        engine.command(2, "play", press=True)\n        until ='),
    "a check of anybody's computer": (CHECK, "    elif hosted():\n", "    else:\n"),
}


@pytest.mark.parametrize("how", ROAD_BROKEN)
def test_another_way_to_the_listeners_device_is_found(how):
    name, code, instead = ROAD_BROKEN[how]
    sources, scripts = _sources(), _scripts()
    assert sources[name].count(code) == 1
    broken = sources[name].replace(code, instead)
    assert road_problems({**sources, name: broken}, {**scripts, **({name: broken} if name in scripts else {})})


def _names_the_core(name: str) -> bool:
    text = (ROOT / name).read_text(encoding="utf-8")
    return "_srpss_audio_core" in text or "smp.audio" in text or "native/audio" in text or name.startswith(("native/audio/", "smp/"))
