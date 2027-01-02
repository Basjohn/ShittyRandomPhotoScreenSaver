"""The Visualizer Capture Studio's wallpaper (operator, 4 Dec): a real picture behind the capture, fitted as the product
fits one, never a silent black; the release showcases keep their plain grey. The drawn frame itself needs the native
core and is held by ``test_capture_studio_vulkan_gpu.py``. Pictures here are the test's own."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from tools import artifact_paths, release_media, visualizer_capture_core as core


def _gradient(path: Path, size: tuple[int, int]) -> Path:
    width, height = size
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    pixels[..., 0] = np.linspace(40, 220, width, dtype=np.uint8)
    pixels[..., 1] = np.linspace(60, 200, height, dtype=np.uint8)[:, None]
    pixels[..., 2] = 90
    Image.fromarray(pixels).save(path)
    return path


@pytest.fixture
def options(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "RECORDINGS", tmp_path)
    recording = tmp_path / "music.jsonl"
    recording.write_text("{}\n", encoding="utf-8")
    return lambda **changes: core.CaptureOptions("spectrum", "any", recording, destination=tmp_path / "out", **changes)


def test_a_missing_wallpaper_stops_the_capture_and_says_where_it_belongs(options, tmp_path, monkeypatch):
    monkeypatch.setattr(core.subprocess, "Popen", lambda *a, **k: pytest.fail("nothing may render"))
    gone = tmp_path / "gone.png"
    with pytest.raises(core.CaptureError) as told:
        core.capture_webp(options(wallpaper=gone))
    assert str(gone) in str(told.value) and "choose another" in str(told.value)


def test_the_default_is_the_repos_own_picture_and_never_the_operators_folder():
    default = core.CaptureOptions.__dataclass_fields__["wallpaper"].default
    assert default == core.available_wallpapers()[0]
    assert core.ROOT in default.parents


@pytest.mark.parametrize("chosen", [True, False], ids=["picture", "plain-grey"])
def test_the_renderer_is_handed_the_chosen_picture_or_none(options, tmp_path, monkeypatch, chosen):
    commands = []

    def start(command, **_kwargs):
        commands.append(command)
        raise OSError("stop here")
    monkeypatch.setattr(core.subprocess, "Popen", start)
    monkeypatch.setattr(core, "repo_python", lambda: Path("python"))
    monkeypatch.setattr(core, "ROOT", tmp_path)                       # the scratch folder is the test's own
    monkeypatch.setattr(release_media, "ROOT", tmp_path)
    picture = _gradient(tmp_path / "picture.png", (64, 36)) if chosen else None
    with artifact_paths.use_root(tmp_path / ".artifacts"), pytest.raises(core.CaptureError, match="stop here"):
        core.capture_webp(options(wallpaper=picture))
    (command,) = commands
    # It renders into a folder of this repository that the renderer takes (it took none of the Studio's for a day).
    renders = Path(command[command.index("--output-dir") + 1])
    assert tmp_path in renders.parents and release_media.output_allowed(renders), renders
    assert ("--wallpaper" in command) is chosen
    if chosen:
        assert command[command.index("--wallpaper") + 1] == str(picture.resolve())


@pytest.mark.parametrize("arguments", [["--kind", "visualizer", "--wallpaper", "no-such-picture.png"],
                                       ["--kind", "transition", "--wallpaper", __file__]], ids=["missing", "transition"])
def test_the_renderer_refuses_a_wallpaper_it_cannot_use(arguments, capsys):
    with pytest.raises(SystemExit) as stopped:
        release_media.main([*arguments, "--list"])
    assert stopped.value.code and "wallpaper" in capsys.readouterr().err


@pytest.mark.parametrize("drawn", [(700, 300, 1200, 820), (0, 900, 200, 1080), (100, 500, 1800, 700), (2, 2, 1918, 1078)],
                         ids=["a figure", "in a corner", "a strip", "the whole frame"])
def test_the_picture_closes_in_on_the_mode_and_keeps_its_shape(drawn):
    left, top, right, bottom = release_media.round_the_mode(drawn, (1920, 1080))
    assert 0 <= left <= drawn[0] and 0 <= top <= drawn[1] and drawn[2] <= right <= 1920 and drawn[3] <= bottom <= 1080
    assert (right - left) / (bottom - top) == pytest.approx(16 / 9, abs=0.02)
    fill = max((drawn[2] - drawn[0]) / (right - left), (drawn[3] - drawn[1]) / (bottom - top))
    assert fill == pytest.approx(release_media.WALLPAPER_FILL, abs=0.02) or (right - left, bottom - top) == (1920, 1080)


def test_a_wallpaper_covers_the_frame_as_the_product_fills_a_display(tmp_path):
    source = _gradient(tmp_path / "tall.png", (300, 400))
    fitted = np.asarray(release_media.fit_wallpaper(source, (320, 180)), dtype=np.int16)
    assert fitted.shape == (180, 320, 3)
    assert fitted[0].min() > 20 and fitted[-1].min() > 20 and fitted[:, 0].min() > 20    # no black bars
    # The middle is kept and only cropped: the picture's own vertical centre is the frame's, and it is not squeezed.
    whole = np.asarray(Image.open(source), dtype=np.int16)
    assert np.abs(fitted[90, 160] - whole[200, 150]).max() <= 3
    assert int(fitted[-1, 0, 1]) - int(fitted[0, 0, 1]) < int(whole[-1, 0, 1]) - int(whole[0, 0, 1])


def test_the_crop_measures_what_the_mode_drew_over_a_picture(tmp_path):
    stage = Image.open(_gradient(tmp_path / "stage.png", (200, 120))).convert("RGB")
    drawn = stage.copy()
    drawn.paste((255, 255, 255), (60, 40, 100, 80))
    drawn.save(tmp_path / "0.png")
    left, top, right, bottom = release_media.content_box([tmp_path / "0.png"], stage, 0.0)
    assert (left, top, right, bottom) == (60, 40, 100, 80)
    assert release_media.content_box([tmp_path / "stage.png"], stage, 0.0) is None


def test_a_reflective_mode_mirrors_the_same_picture(tmp_path):
    picture = release_media.fit_wallpaper(_gradient(tmp_path / "wall.png", (640, 360)), (640, 360))
    backdrop = release_media.wallpaper_backdrop(picture, "wall.png")
    width, height = backdrop.size
    rows = np.frombuffer(backdrop.rgba, dtype=np.uint8).reshape(height, width, 4).astype(np.int16)
    top = np.asarray(picture, dtype=np.int16)[0, :, 1].mean()
    assert abs(rows[-1, :, 1].mean() - top) < 6                        # bottom row first, as the product hands it over


def test_the_capture_scene_shows_the_picture_and_refuses_one_that_does_not_load(qt_app, tmp_path):
    from PySide6.QtQml import QQmlEngine
    from rendering.quick.visualizer.native_capture import capture_stage

    engine = QQmlEngine()
    try:
        _component, plain = capture_stage(engine, (28, 28, 30), None)
        assert plain.childItems() == []
        _component, stage = capture_stage(engine, (28, 28, 30), str(_gradient(tmp_path / "wall.png", (64, 36))))
        assert stage.property("pictureReady") and len(stage.childItems()) == 1
        with pytest.raises(RuntimeError, match="did not load"):
            capture_stage(engine, (28, 28, 30), str(tmp_path / "gone.png"))
    finally:
        engine.deleteLater()


def open_studio(monkeypatch, memory: Path):
    """The Studio's window class with an empty memory of its own: never the operator's last choices."""
    import sys
    monkeypatch.syspath_prepend(str(Path(core.__file__).parent))
    monkeypatch.setitem(sys.modules, "visualizer_capture_core", core)
    monkeypatch.setattr(core, "ROOT", memory)
    from tools import visualizer_capture_studio as studio

    monkeypatch.setattr(studio.MainWindow, "refresh_catalogue", lambda self: None)
    return studio


def test_the_window_offers_the_default_first_and_grey_only_by_choice(qt_app, monkeypatch, tmp_path):
    window = open_studio(monkeypatch, tmp_path).MainWindow()
    try:
        assert window.wallpaper() == core.DEFAULT_WALLPAPER
        window.wallpaper_combo.setCurrentIndex(window.wallpaper_combo.findData(""))
        assert window.wallpaper() is None
    finally:
        window.deleteLater()


def test_the_window_remembers_its_folder_and_choices_and_survives_a_folder_that_is_gone(qt_app, monkeypatch, tmp_path):
    """Operator, 24 Dec: "that tool also needs to remember the location where it was last told to save captures"."""
    studio = open_studio(monkeypatch, tmp_path / "memory")
    chosen = tmp_path / "captures"
    chosen.mkdir()
    monkeypatch.setattr(studio.QFileDialog, "getExistingDirectory", lambda *_a, **_k: str(chosen))
    windows = [studio.MainWindow()]
    try:
        first = windows[0]
        assert first.output_folder == core.DEFAULT_OUTPUT and first.fill_scenes.isChecked()
        first.choose_folder()
        first.output_width.setValue(first.output_width.value() - 20)
        first.fill_scenes.setChecked(False)
        first._remember(**first._choices())
        second = studio.MainWindow()
        windows.append(second)
        assert second.output_folder == chosen and str(chosen) in second.output_path.text()
        assert second.output_width.value() == first.output_width.value() and not second.fill_scenes.isChecked()

        chosen.rename(tmp_path / "away")                                # a drive that is not there just now
        third = studio.MainWindow()
        windows.append(third)
        assert third.output_folder == core.DEFAULT_OUTPUT
        (tmp_path / "away").rename(chosen)
        fourth = studio.MainWindow()
        windows.append(fourth)
        assert fourth.output_folder == chosen
    finally:
        for window in windows:
            window.deleteLater()


def test_a_scene_is_told_from_a_figure_by_how_much_of_it_is_bare():
    """A glassy ground or a dim sky still draws its picture; the air between bars does not. Seen over black and white."""
    picture = np.full((90, 160, 3), 60, dtype=np.uint8)
    over = {stage: picture.copy() for stage in (0, 255)}
    assert release_media.bare_part(over[0], over[255]) == 0.0
    over[255][60:] = 60 + 76                                            # a ground that lets 30 % through
    assert release_media.bare_part(over[0], over[255]) == 0.0
    bars = {stage: np.full((90, 160, 3), stage, dtype=np.uint8) for stage in (0, 255)}
    for rows in bars.values():
        rows[45:, ::2] = 200
    assert release_media.bare_part(bars[0], bars[255]) == pytest.approx(0.75)


@pytest.mark.parametrize("fills", [True, False])
def test_the_renderer_is_told_to_let_a_scene_fill_the_picture(options, tmp_path, monkeypatch, fills):
    commands = []

    def start(command, **_kwargs):
        commands.append(command)
        raise OSError("stop here")
    monkeypatch.setattr(core.subprocess, "Popen", start)
    monkeypatch.setattr(core, "repo_python", lambda: Path("python"))
    monkeypatch.setattr(core, "ROOT", tmp_path)
    with pytest.raises(core.CaptureError, match="stop here"):
        core.capture_webp(options(wallpaper=None, fill_scenes=fills))
    assert ("--fill-scenes" in commands[0]) is fills


def test_a_close_up_and_a_filled_picture_exclude_each_other(capsys):
    with pytest.raises(SystemExit) as stopped:
        release_media.main(["--kind", "visualizer", "--fill-scenes", "--close-in", "0.8", "--list"])
    assert stopped.value.code and "choose one" in capsys.readouterr().err
