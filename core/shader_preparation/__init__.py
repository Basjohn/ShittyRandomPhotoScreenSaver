"""Shaders prepare themselves ahead (``Docs/Tasks/Design/Shader_Preparation.md``): the app's side, no graphics in it.

The core notes every pipeline it asks the driver for (``rendering/native/pipelines.py``). ``notes`` takes the notes in a
running app and keeps them in the lists ``lists`` owns; ``preparer`` is the process that compiles what is on them before
anyone waits for it, in the order ``order`` gives; ``ending`` is how it is told to stop; ``shader_index`` finds a shader's
pack by the name the recipes give it.
"""
