"""A QML file that fills a Qt Quick window of its own, with the engine it runs on: every Studio's shell and the player's.

The engine is this window's alone and ends after it (``release_engine``), since the bindings of what the window shows are
the engine's. Every connection made here is recorded and undone in ``retire``: Qt keeps a connected Python slot alive past
its sender, where the garbage collector cannot see it, so a slot that reaches the shell kept a whole closed Studio (shell,
bridge, controller, edit session, surface) for the life of the process.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow

#: The window chrome and the controls every window of ours draws itself with.
CHROME_QML_DIR = Path(__file__).resolve().parent / "studio" / "qml"


class QuickShellHost:
    """``qml``, a file of ``qml_dir``, as the root item of ``window``. It talks to ``bridge``, which it knows as
    ``bridge_name``."""

    qml_dir = CHROME_QML_DIR
    qml = ""
    bridge_name = "studio"

    @classmethod
    def build(cls, *args, **kwargs):
        """The shell, or nothing of it: one that fails half built ends the engine it made (R-318)."""
        host = cls.__new__(cls)
        try:
            host.__init__(*args, **kwargs)
        except BaseException:
            host._abandon()
            raise
        return host

    def _abandon(self) -> None:
        import shiboken6
        root, engine = getattr(self, "root", None), getattr(self, "engine", None)
        if root is not None:
            QuickShellHost.retire(self)
            if shiboken6.isValid(root):
                root.setParentItem(None)
                root.deleteLater()                  # before its engine
        if engine is not None:
            self.release_engine()

    def __init__(self, window: QQuickWindow, bridge: QObject) -> None:
        from ui.studio.chrome import register_chrome_types
        register_chrome_types()
        self.window = window
        # Set before the component loads, and held here for as long as the engine whose bindings read it (see
        # ``release_engine``). The context does not own it.
        self.bridge = bridge
        self.engine = QQmlEngine()
        self.engine.addImportPath(str(CHROME_QML_DIR))
        self.engine.rootContext().setContextProperty(self.bridge_name, bridge)
        self._engine_made(self.engine)
        component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(self.qml_dir / self.qml)), self.engine)
        if component.status() != QQmlComponent.Status.Ready:
            errors = "; ".join(error.toString() for error in component.errors())
            raise RuntimeError(f"{self.qml} failed to load: {errors}")
        root = component.create(self.engine.rootContext())
        if not isinstance(root, QQuickItem):
            errors = "; ".join(error.toString() for error in component.errors())
            raise RuntimeError(f"{self.qml} did not create a Quick item: {errors}")
        self._component = component
        content = window.contentItem()
        root.setParent(content)
        root.setParentItem(content)
        self.root = root
        links: list[tuple[QObject, str, object]] = []
        self._links = links                 # the slots below reach this list, never the shell itself

        def link(sender, signal: str, slot_function) -> None:
            getattr(sender, signal).connect(slot_function)
            links.append((sender, signal, slot_function))

        def fit(*_args) -> None:
            root.setWidth(window.width())
            root.setHeight(window.height())

        self._link = link
        # Follow the window, not its content item: an unshown render-control window never resizes the latter.
        link(window, "widthChanged", fit)
        link(window, "heightChanged", fit)
        fit()

    def _engine_made(self, engine: QQmlEngine) -> None:
        """What a shell of its own needs in the engine before it loads."""

    def retire(self) -> None:
        """Stop presenting frames. Call ``release_engine`` after the window's deferred deletion is queued."""
        import shiboken6
        links = list(self._links)
        self._links.clear()
        for sender, signal, slot_function in links:
            if shiboken6.isValid(sender):
                getattr(sender, signal).disconnect(slot_function)

    def release_engine(self) -> None:
        """Queue the engine's destruction after the window's. The bridge lives until the engine is gone: a Studio's mode
        switch replaces its bridge while this window and engine still wait for the event loop, and a bridge deleted under
        them re-evaluated every binding of the retiring shell with the bridge null. So the bridge becomes the engine's
        child: Qt destroys it after every context and binding of the engine is gone."""
        import shiboken6
        engine, bridge = self.engine, self.bridge
        self.bridge = None                  # from here the engine's lifetime alone holds it
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.setParent(engine)
        engine.deleteLater()


__all__ = ["CHROME_QML_DIR", "QuickShellHost"]
