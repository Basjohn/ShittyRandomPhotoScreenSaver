"""No sound comes out of anybody's computer while the audio core is built and tested. Read from the sources; nothing is
compiled, started or asked. The null-sink program (``native/audio/tests/null_sink``) plays on a real sound server, so it
is held to GitHub's own machines, a server of its own and a sink that leads nowhere; and nothing here consents to a
device. Every rule has a control: a source that breaks it is found."""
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
FILES = (CMAKE, WORKFLOW, PROGRAM, GUARD, CONTROLS)


def _naming(word: str, *where: str) -> set[str]:
    """The files that contain this very text, the documents and this test aside."""
    found = subprocess.run(["git", "grep", "--untracked", "-l", "-F", word, "--", *where, ":!Docs", ":!*.md",
                            f":!tests/{Path(__file__).name}"], cwd=ROOT, capture_output=True, text=True)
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


def null_sink_problems(sources: dict[str, str]) -> list[str]:
    """How these sources would let the null-sink program be built, or play, where somebody could hear it."""
    found = []
    cmake, program = sources[CMAKE], sources[PROGRAM]

    # Built by the workflow alone, with a switch of its own.
    if not re.search(rf"^option\({SWITCH} .* OFF\)$", cmake, re.MULTILINE):
        found.append("the switch is not off by itself")
    block = _inside(cmake, f"if({SWITCH})")
    if not re.match(r'\s*if\(NOT "\$ENV\{GITHUB_ACTIONS\}" STREQUAL "true" [^\n]*\n\s*message\(FATAL_ERROR', block):
        found.append("CMake builds it outside a GitHub workflow")
    for name in ("null_sink/main.cpp", "srpss_audio_null_sink", "pulse-simple"):
        if name in cmake.replace(block, ""):
            found.append(f"{name} is built without the switch")
    if f"-D{SWITCH}=ON" not in sources[WORKFLOW]:
        found.append("the workflow does not ask for it")

    # It refuses other places before it does anything, and other sinks before every stream.
    main = program[program.index("int main("):]
    if not re.match(r"int main\([^)]*\)\s*\{\s*if \(const std::string why = refusedPlace\(here\(\)\); !why\.empty\(\)\)\s*"
                    r"refuse\(why\);\s*return test::program\(argc, argv\);\s*\}\s*$", main):
        found.append("main() does something before it looks where it is")
    opened = re.search(r"Answer open\([^)]*\) override\s*\{(.*?)\n    \}", program, re.DOTALL)
    if not opened or not re.match(r"\s*if \(const std::string why = refusedSinks\(devices_->list\(\)\); !why\.empty\(\)\)\s*"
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
    if "systemDevices" in program or "Consent" in program:
        found.append("it knows a way to this computer's own devices")
    if '"pulseaudio", "pulseaudio", "-n"' not in program:
        found.append("the server loads what the system tells it")
    modules = set(re.findall(r'"(module-[\w-]+)', program))
    if modules != {"module-native-protocol-unix", "module-null-sink"} or program.count('"--load"') != 2:
        found.append(f"the server is given more than a null sink: {sorted(modules)}")

    # Every refusal has a control on the runner that takes it out (native/audio/controls.py).
    controlled = [entry["code"] for entry in json.loads(sources[CONTROLS]) if entry["file"] == GUARD.split("native/audio/")[1]]
    for condition in re.findall(r"^    if \((.+)\)$", sources[GUARD], re.MULTILINE):
        if not any(condition in code for code in controlled):
            found.append(f"no control takes out: {condition}")
    return found


def test_the_null_sink_program_cannot_become_a_sound_here():
    assert null_sink_problems(_sources()) == []
    # No script and no other build names the switch, and nothing else the server's way in.
    assert _naming(SWITCH) == {CMAKE, WORKFLOW, PROGRAM}                    # the last one's own comment
    assert _naming("srpss_audio_null_sink") == {CMAKE, WORKFLOW, PROGRAM, "tools/audio_module_build.py"}
    assert _naming("pulseDevices(") == {"native/audio/src/device/pulse.h", "native/audio/src/device/pulse.cpp", PROGRAM}


#: One broken rule each: the file, what is taken out of it, and what stands there instead.
BROKEN = {
    "on by itself": (CMAKE, 'GitHub\'s own Linux machines only" OFF)', 'GitHub\'s own Linux machines only" ON)'),
    "built anywhere": (CMAKE, 'if(NOT "$ENV{GITHUB_ACTIONS}" STREQUAL "true" OR', 'if(NOT TRUE OR'),
    "part of the tests": (CMAKE, "    tests/null_sink/guard_test.cpp\n",
                          "    tests/null_sink/guard_test.cpp\n    tests/null_sink/main.cpp\n"),
    "never asked for": (WORKFLOW, f"-D{SWITCH}=ON", ""),
    "looks too late": (PROGRAM, "    if (const std::string why = refusedPlace(here()); !why.empty())\n",
                       "    const Server server;\n    if (const std::string why = refusedPlace(here()); !why.empty())\n"),
    "looks and goes on": (PROGRAM, "    std::_Exit(3);\n", ""),
    "never looks": (PROGRAM, "refusedPlace(here()); !why.empty()", "refusedPlace(here()); false"),
    "any sink": (PROGRAM, "        if (const std::string why = refusedSinks(devices_->list()); !why.empty())\n"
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


def _names_the_core(name: str) -> bool:
    text = (ROOT / name).read_text(encoding="utf-8")
    return "_srpss_audio_core" in text or "smp.audio" in text or "native/audio" in text or name.startswith(("native/audio/", "smp/"))
