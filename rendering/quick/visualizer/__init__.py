"""Inline visualizer content for the sole per-display Quick scene (drawn by the native route).

Importing the package loads nothing: the engine worker and the Qt-free value helpers read modules in here
(``implementation_values``, the modes' frame values), and the item (``visualizer.item``) would load QtQuick, QtQml and
QtGui with them. Name the module you need. Guard:
``tests/test_visualizer_engine_worker.py::test_the_worker_loads_no_gui_stack_in_a_production_spawn``.
"""
