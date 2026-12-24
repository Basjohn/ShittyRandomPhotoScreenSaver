"""What every retained card does alike, once: its editable children, its item, its input state.

A card's module writes its config, its look and its own state; what is here it only names.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from rendering.custom_child_geometry import CustomChildSize, child_role_map, normalize_child_geometry
from rendering.widget_descriptors import get_widget_runtime_descriptor


class CustomChildren:
    """The children of a card that CUSTOM layout can size, move and turn: for a ``QObject`` model to inherit beside it.

    The layout session owns gestures and storage; this only holds the admitted result, and one signal tells QML once
    per payload. The model calls ``_admit_custom_children`` in its ``__init__`` and writes two lines of its own::

        customGeometryChanged = Signal()
        customChildGeometry = Property("QVariantMap", custom_child_geometry, notify=customGeometryChanged)

    They cannot be inherited. PySide drops, without a word, the notify of a Property whose signal belongs to a base
    class: QML then reads that Property once and never again. For the same reason this is no ``QObject`` itself.
    """

    def _admit_custom_children(self, widget_id: str) -> None:
        descriptor = get_widget_runtime_descriptor(widget_id)
        if descriptor is None or not descriptor.custom_child_roles:
            raise RuntimeError(f"No CUSTOM child roles are described for {widget_id!r}")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        #: Only the children that are not as authored.
        self._custom_child_geometry: dict[str, CustomChildSize] = {}

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """The children of one layout payload (none: as authored); whether anything moved."""
        resolved = normalize_child_geometry(child_geometry, tuple(self._custom_child_roles.values()))
        if resolved == self._custom_child_geometry:
            return False
        self._custom_child_geometry = resolved
        self.customGeometryChanged.emit()
        return True

    def _custom_child(self, role_id: str) -> CustomChildSize:
        return self._custom_child_geometry.get(role_id, _AS_AUTHORED)


_AS_AUTHORED = CustomChildSize()


def custom_child_geometry(model: CustomChildren) -> Mapping[str, dict[str, object]]:
    """``customChildGeometry`` of every card."""
    return {role_id: geometry.to_mapping() for role_id, geometry in model._custom_child_geometry.items()}


def child_number(role_id: str, field: str) -> Callable[[CustomChildren], float]:
    """The getter of a float Property that is one number of one child (``width_scale``, ``y_offset`` and so on)."""
    return lambda model: float(getattr(model._custom_child(role_id), field))


def child_alignment(role_id: str) -> Callable[[CustomChildren], str]:
    """The getter of a str Property that is the side a child is drawn from."""
    return lambda model: model._custom_child(role_id).alignment or model._custom_child_roles[role_id].authored_alignment


def child_anchor(role_id: str) -> Callable[[CustomChildren], str]:
    """The getter of a str Property that is the corner a child is held to; empty when it is free."""
    return lambda model: model._custom_child(role_id).anchor or ""
