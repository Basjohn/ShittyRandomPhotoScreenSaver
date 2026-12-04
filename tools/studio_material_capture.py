"""Offscreen software capture of the Studio shell over a varied backdrop (material density judging).

The shell's QML is loaded as the host loads it, without the native viewport (the scene area stays empty), into a plain
QQuickWindow on the software backend, over a backdrop of several hues with light and dark regions, and grabbed. Never
shows a window. Run it with the repository's own interpreter:

    python tools/studio_material_capture.py --out <folder> --label before [--scale 1.5] [--mode spectrum]

It renders the first light and the first dark translucent shipped Settings theme (picked by property, never by name).
``--theme-module`` points at an alternative ui/studio/theme.py (a ``git show`` of an older revision) to capture a
"before" next to an "after" from one checkout.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

BACKDROP_QML = """
import QtQuick
Item {
    Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal
        GradientStop { position: 0.00; color: "#f5f1e6" }
        GradientStop { position: 0.20; color: "#d8402f" }
        GradientStop { position: 0.40; color: "#17391f" }
        GradientStop { position: 0.60; color: "#2f6fe0" }
        GradientStop { position: 0.80; color: "#0b0b12" }
        GradientStop { position: 1.00; color: "#ffffff" } } }
    Rectangle { anchors.fill: parent; gradient: Gradient {
        GradientStop { position: 0.0; color: "#00000000" }
        GradientStop { position: 0.5; color: "#55808080" }
        GradientStop { position: 1.0; color: "#99000000" } } }
    Repeater { model: 14; Rectangle { x: (index * 211) % parent.width; y: (index * 97) % parent.height
        width: 120 + (index % 4) * 60; height: 90 + (index % 3) * 70; rotation: index * 13
        color: Qt.hsla((index * 0.17) % 1, 0.8, index % 2 ? 0.8 : 0.2, 1) } }
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--out", required=True)
    parser.add_argument("--label", default="after")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--mode", default="spectrum")
    parser.add_argument("--theme-module", default="")
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    repo = Path(args.repo).resolve()
    sys.path.insert(0, str(repo))
    from PySide6.QtCore import QCoreApplication, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow, QSGRendererInterface
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
    app = QGuiApplication.instance() or QGuiApplication([])
    from core import platform_paths
    platform_paths.IS_WINDOWS = True
    from tests.test_studio_header_layout import Store
    from ui.settings_theme_io import load_settings_theme_file
    from ui.studio.chrome import register_chrome_types
    from ui.studio.controller import StudioBridge, StudioController
    from ui.studio.registry import create_adapter
    from ui.studio.session import StudioEditSession
    from ui.studio.surface import QML_DIR
    from ui.theme_semantics import settings_theme_is_light
    if args.theme_module:
        spec = importlib.util.spec_from_file_location("studio_theme_alt", args.theme_module)
        theme_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(theme_module)
    else:
        from ui.studio import theme as theme_module
    chosen = {}
    for path in sorted((repo / "themes").glob("*.srtheme")):
        theme = load_settings_theme_file(path)
        if theme.backdrop.mode != "off":
            chosen.setdefault(settings_theme_is_light(theme), theme)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    register_chrome_types()
    for light, theme in sorted(chosen.items()):
        skin = theme_module.studio_theme(theme)
        adapter = create_adapter(args.mode)
        controller = StudioController(adapter, Store(args.mode), type("P", (), {})(), lambda c: None,
                                      theme_provider=lambda skin=skin: skin)
        controller.session = StudioEditSession(adapter.schema(), Store(args.mode))
        controller.evaluator = adapter.create_evaluator()
        controller.bridge = StudioBridge(controller)
        controller.bridge.set_theme(skin)
        window = QQuickWindow()
        window.resize(1280, 760)
        engine = QQmlEngine()
        engine.addImportPath(str(QML_DIR))
        backdrop = QQmlComponent(engine)
        backdrop.setData(BACKDROP_QML.encode(), QUrl())
        back = backdrop.create()
        back.setParentItem(window.contentItem())
        back.setWidth(window.width())
        back.setHeight(window.height())
        engine.rootContext().setContextProperty("studio", controller.bridge)
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_DIR / "StudioShell.qml")))
        root = component.create(engine.rootContext())
        assert isinstance(root, QQuickItem), [e.toString() for e in component.errors()]
        root.setParentItem(window.contentItem())
        root.setWidth(window.width())
        root.setHeight(window.height())
        window.show()            # offscreen platform: nothing reaches a screen
        for _ in range(40):
            QCoreApplication.processEvents()
        image = window.grabWindow()
        name = f"{args.label}_{'light' if light else 'dark'}_{int(args.scale * 100)}.png"
        image.save(str(out / name))
        print(name, image.width(), image.height())
        window.hide()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
