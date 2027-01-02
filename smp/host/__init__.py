"""The process that holds the player's music: its queue, its engine, what is kept of them, and its end. Nothing else plays, and
it shows nothing (``Docs/Future_Work/ShittyMusicPlayer/Music_Process.md``). ``process.run`` is where it begins.

It loads QtCore, QtNetwork and the audio core. Never QtGui, Qt Quick, numpy, the engine of the displays or ``SettingsManager``
(``tests/test_music_process.py`` holds the list). What goes over its pipe is ``core/music_link``'s.
"""
