"""Focused source contracts for the shared Media Control Bar and optional curated assets.

Import-free: verifies both profiles and normal/fullscreen QML without Qt or an installer.
Physical material rendering and ISCC compilation remain platform acceptance gates.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_installers_replace_themes_and_presets_only_when_respective_default_checked_task_selected() -> None:
    for path in ("scripts/SRPSS_Screensaver_Installer.iss", "scripts/SRPSS_Dashboard_Installer.iss"):
        installer = source(path)
        tasks = installer.split("[Tasks]", 1)[1].split("[Files]", 1)[0]
        files = installer.split("[Files]", 1)[1].split("[Dirs]", 1)[0]
        deletes = installer.split("[InstallDelete]", 1)[1].split("[", 1)[0]
        for task, folder, cleared in (("replacethemes", r"\SRPSS\themes", False),
                                      ("replacevispresets", r"\SRPSS\presets\visualizer_modes", True)):
            task_line = next(l for l in tasks.splitlines() if f'Name: "{task}"' in l)
            assert "Flags: unchecked" not in task_line
            assert "Description:" in task_line
            assert any(folder in l and f"Tasks: {task}" in l for l in files.splitlines())
            assert any(folder in l and f"Tasks: {task}" in l for l in deletes.splitlines()) is cleared
        # The Appearance Themes are the theme list: always the bundled ones, whatever the task says. The rest of the
        # folder can hold themes the user made, so nothing deletes it.
        documents = [l for l in files.splitlines() if l.startswith("Source:") and r"themes\*.srappearance" in l]
        assert len(documents) == 1 and "Tasks:" not in documents[0]
        # So is the list that tells the user's files from old copies of shipped ones.
        listed = [l for l in files.splitlines() if l.startswith("Source:") and r"themes\shipped-older-themes.txt" in l]
        assert len(listed) == 1 and "Tasks:" not in listed[0] and r"\SRPSS\themes" in listed[0]
        assert [l for l in deletes.splitlines() if l.startswith("Type:") and r"\SRPSS\themes" in l] == [
            r'Type: files; Name: "{commonappdata}\SRPSS\themes\*.srappearance"']
        if path.endswith("SRPSS_Screensaver_Installer.iss"):
            # Frozen executable extraction is independent from asset-preservation tasks.
            assert r'Type: filesandordirs; Name: "{localappdata}\SRPSS\onefile"' in deletes


def test_single_media_owned_material_override_is_persisted_not_fullscreen_specific() -> None:
    from core.settings.default_contract import require_canonical_default
    ui = source("ui/tabs/widgets_tab_defaults.py")
    media_page = source("ui/tabs/widgets_tab_media.py")
    model = source("rendering/quick/widgets/media.py")
    fullscreen_default = source("core/settings/fullscreen_overlays.py")
    fullscreen_ui = source("ui/tabs/visualizers_fullscreen_page.py")
    assert require_canonical_default("widgets.media.controls_surface_material") in {
        "normal", "inherit", "acrylic", "glass", "frosted", "mica", "smoked"
    }
    assert '"controls_surface_material"' in model
    assert "controlsSurfaceMaterial" in model
    assert '"materialMode": self.controlsSurfaceMaterial' in model
    assert 'for material in ("normal", "inherit", "acrylic", "glass", "frosted", "mica", "smoked"):' in ui
    assert 'label = "Theme" if material == "inherit"' in ui
    assert 'addItem("Flat (No Material)", "flat")' not in ui
    assert 'if transport_material == "flat":' in model  # Backward-compatible stored preference.
    assert 'transport_material = "normal"' in model
    assert '"media_controls_surface_mode"' in ui
    assert 'resolve_media_controls_surface_mode(widgets_config)' in ui
    assert 'resolve_media_controls_surface_mode(widgets)' in model
    assert '"Control Bar Surface:"' not in media_page
    assert "tab.media_controls_surface_material" not in media_page
    assert "media_controls_surface" not in fullscreen_default
    assert "now_playing_controls_surface" not in fullscreen_ui


def test_normal_and_fullscreen_bar_share_renderer_but_respect_independent_material_modes() -> None:
    ordinary = source("rendering/quick/qml/MediaPresentation.qml")
    fullscreen = source("rendering/quick/qml/ExpandedVisualizerOverlays.qml")
    bar = source("rendering/quick/qml/MediaTransportBar.qml")
    child = source("rendering/quick/qml/ChildMaterialSurface.qml")
    assert "materialMode: mediaRoot.mediaModel.controlsSurfaceMaterial" in ordinary
    assert "materialBackdrop: mediaRoot.cardSurfaceBackdrop" in ordinary
    assert "inheritedMaterial: mediaRoot.cardSurfaceMaterial" in ordinary
    assert 'materialMode: "normal"' in fullscreen
    assert 'materialBackdrop: null' in fullscreen
    assert "ChildMaterialSurface {" in bar
    assert 'forceFlat: bar.materialMode === "normal"' in bar
    assert 'bar.materialMode : bar.inheritedMaterial' in bar
    assert "sourceComponent: MaterialSurface {" in child
    assert "legibilityPanel: child.legibilityPanel" in child
    assert "floatingGlyphs || material.active ? \"transparent\"" in bar
    # The existing volume child and card surface continue to use their previous binding.
    assert "id: systemMuteMaterial" in ordinary
    assert "card: mediaRoot" in ordinary


def test_transport_material_uses_volume_semantic_colour_and_shared_material_path() -> None:
    model = source("rendering/quick/widgets/media.py")
    bar = source("rendering/quick/qml/MediaTransportBar.qml")
    ordinary = source("rendering/quick/qml/MediaPresentation.qml")
    fullscreen = source("rendering/quick/qml/ExpandedVisualizerOverlays.qml")
    volume = ordinary.split("id: appVolumeTrackMaterial", 1)[1].split("}", 1)[0]
    child = source("rendering/quick/qml/ChildMaterialSurface.qml")
    material = source("rendering/quick/qml/MaterialSurface.qml")

    # Read the same *resolved* semantic RGBA used by the adjustable volume track,
    # not raw defaults. Normal retains its own pre-existing transport colour.
    assert '"media.volume.track"' in model
    assert '"materialFillColor": name(self.appVolumeTrackColor)' in model
    assert '"surfaceColor": name(self.controlsSurfaceColor)' in model
    assert "materialFillColor: mediaRoot.mediaModel.appVolumeTrackColor" in ordinary
    assert 'materialFillColor: overlays.mediaLook("materialFillColor", ' in fullscreen
    assert 'readonly property color authoredBarColor: overlays.mediaLook("surfaceColor", ' in fullscreen
    assert 'surfaceColor: Qt.rgba(authoredBarColor.r, authoredBarColor.g,' in fullscreen
    assert 'materialMode: "normal"' in fullscreen
    assert 'materialMode: mediaRoot.mediaModel.controlsSurfaceMaterial' in ordinary
    assert '"sourceMaterial": str(self.style.card_style.surface_material)' in model
    assert '"sourceOpacityAdjust": float(self.style.card_style.surface_opacity_adjust)' in model
    assert 'inheritedMaterial: overlays.mediaLook("sourceMaterial", overlays.surfaceMaterial)' in fullscreen
    assert 'materialChildOpacityAdjust: Number(nowPlayingSlot.options.barFillOpacityAdjust || 0.0)' in fullscreen
    assert 'materialMode === "normal" ? surfaceColor : materialFillColor' in bar
    assert 'color: floatingGlyphs || material.active ? "transparent" : bar.adjustedFlatSurfaceColor' in bar
    assert 'fillColor: bar.effectiveSurfaceColor' in bar

    # Both transport and volume remain child-material consumers; their
    # independent authored contrast recipes are not frozen by this contract.
    bar_surface = bar.split('ChildMaterialSurface {', 1)[1].split('Row {', 1)[0]
    # These surfaces share the material pipeline. Their authored tint and
    # contrast recipes may intentionally diverge without breaking semantics.
    assert 'sourceMaterial:' in bar_surface and 'card:' in volume
    assert 'property bool legibilityPanel:' in child
    assert 'property bool legibilityPanel:' in material


def test_linux_installers_have_independent_opt_outs_with_replacement_as_default() -> None:
    import shutil
    import subprocess
    from tools.linux_build import install_script

    for executable in ("srpss-dashboard",):
        script = install_script()
        assert f'APP="{executable}"' in script
        assert 'REPLACE_THEMES=1' in script
        assert 'REPLACE_PRESETS=1' in script
        assert '--keep-themes) REPLACE_THEMES=0' in script
        assert '--keep-presets) REPLACE_PRESETS=0' in script
        assert 'if (( REPLACE_PRESETS )); then' in script
        assert 'if (( REPLACE_THEMES )); then' in script
        presets = script.split('if (( REPLACE_PRESETS )); then', 1)[1].split('\nfi', 1)[0]
        themes = script.split('if (( REPLACE_THEMES )); then', 1)[1].split('\nfi', 1)[0]
        # Upgrades are transactional (24037571c): each replaced target is staged beside itself, then swapped in.
        # What an install does to the themes folder is run in tests/test_linux_dashboard_install_migration.py.
        assert 'prepare_target "$DATA/SRPSS/presets/visualizer_modes"' in presets
        assert 'cp -a -- "$HERE/presets/visualizer_modes" "$PREPARED"' in presets
        assert 'cp -a -- "$HERE/themes/." "$PREPARED/"' in themes
        assert 'APP="__APP_BINARY__"' not in script  # The product is substituted.
        assert '[[ -f "$HERE/$APP" && -d "$HERE/themes" && -d "$HERE/presets/visualizer_modes" && -f "$HERE/resources/tutuogg.ogg" && -f "$HERE/resources/jedimodeyall.mp3" ]]' in script
        assert 'Unknown option:' in script
        assert 'cannot be combined with catalogue preservation switches' in script
        if shutil.which("bash"):
            # Bytes, not text mode: Windows text-mode stdin would turn every LF into CRLF before bash reads it.
            syntax = subprocess.run(["bash", "-n"], input=script.encode("utf-8"), capture_output=True, check=False)
            assert syntax.returncode == 0, syntax.stderr.decode("utf-8", "replace")
            # Only option parsing: no install/uninstall and no data mutation. The script goes in on stdin as bytes, so
            # neither a Windows path (WSL's bash cannot open one) nor CRLF translation reaches bash.
            def run(*options: str) -> tuple[int, str, str]:
                done = subprocess.run(["bash", "-s", "--", *options], input=script.encode("utf-8"),
                                      capture_output=True, check=False)
                return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

            code, out, _err = run("--help")
            assert code == 0 and "--keep-themes" in out
            code, _out, err = run("--unknown")
            assert code == 2 and "Unknown option" in err
            code, _out, err = run("--keep-themes", "--uninstall")
            assert code == 2 and "cannot be combined" in err
