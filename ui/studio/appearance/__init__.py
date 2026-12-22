"""The Theme Studio: one whole appearance theme edited on the product's own surfaces.

Opened from Settings, Themes, OPEN STUDIO (``settings_link``). The window, its life and its history are the shared Studio
parts (``ui.studio.editor_controller``, ``editor_bridge``, ``surface``); what is shown on its stage is drawn by a second
process (``preview_host``), because a theme is active for a whole process and the Settings window this Studio returns to
must keep the stored one. ``preview_link`` runs that process and takes its frames; ``preview_protocol`` is what the two
say to each other; ``preview_views`` lists what the stage can show; ``preview_settings`` and ``preview_display`` draw it
with the real Settings window and the real display scene.
"""
