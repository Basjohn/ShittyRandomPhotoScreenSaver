"""``waveform_music_response`` never drops a song silently: a song whose recording had no PCM (no music trace) is
named NOT JUDGED in the report (Backlog side defect, 12 Dec)."""
from __future__ import annotations

import json

import numpy as np

from tools.visualizer_replay import waveform_music_response as wmr


def test_a_song_without_a_music_trace_is_named_not_dropped(tmp_path, capsys):
    t = np.arange(0., 12., 1 / 30)
    music = np.column_stack([np.zeros_like(t), t, -20. + np.sin(t), -10. + np.cos(t), np.abs(np.sin(3 * t)),
                             8. + 4. * np.sin(t / 2), np.ones_like(t)])
    music_path = tmp_path / 'music.npy'
    np.save(music_path, music)
    wmr.songs_path(music_path).write_text(json.dumps([
        {'song': 0, 'recording': 'with_pcm.jsonl', 'frames': len(t), 'without_pcm': 0},
        {'song': 1, 'recording': 'no_pcm.jsonl', 'frames': 0, 'without_pcm': 360}]), encoding='utf-8')
    rows = []
    for song in (0, 1):
        for index, time in enumerate(np.arange(0., 12., 1 / 90)):
            row = np.zeros(len(wmr.RESPONSE_COLUMNS))
            row[:3] = (song * 12. + time, song, time)
            row[4] = 1. + np.sin(time)
            row[14] = 1. + .5 * np.sin(time / 3)
            rows.append(row)
    response_path = tmp_path / 'response.npy'
    np.save(response_path, np.asarray(rows))
    out = tmp_path / 'report'
    wmr.report(music_path, {'branch': response_path}, out)
    text = (out / 'music_vs_response.txt').read_text(encoding='utf-8')
    assert 'song 1 no_pcm.jsonl: NOT JUDGED' in text
    assert 'song 0 branch' in text and 'branch:stream' in text
    assert 'NOT JUDGED' in capsys.readouterr().err
    assert (out / 'song0_music_vs_response.png').exists()
