"""What a helper used, and what of it was waking up only to look (``tools/agent_cost.py``)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from tools import agent_cost

NOW = datetime.now(timezone.utc)


def _step(at, name, command, read, seconds):
    call = f"call_{at}"
    said = {"type": "assistant", "timestamp": (NOW + timedelta(seconds=at)).isoformat(), "message": {
        "id": f"msg_{at}", "usage": {"cache_read_input_tokens": read, "output_tokens": 100},
        "content": [{"type": "tool_use", "id": call, "name": name, "input": {"command": command}}]}}
    back = {"type": "user", "timestamp": (NOW + timedelta(seconds=at + seconds)).isoformat(), "message": {
        "content": [{"type": "tool_result", "tool_use_id": call, "content": "ok"}]}}
    return [json.dumps(said), json.dumps(said), json.dumps(back)]       # a step's parts are logged one by one, usage on each


def test_only_a_wake_after_a_real_wait_is_counted(tmp_path):
    log = tmp_path / "agent-a.jsonl"
    log.write_text("\n".join([
        *_step(0, "Bash", "git status", 200_000, 1),
        *_step(10, "Bash", "sleep 300; tail -3 out.txt", 200_000, 300),
        *_step(320, "Bash", "python tools/run_turn.py --until 'ice'", 200_000, 1),       # over already
        *_step(330, "Write", "until the end, sleep 300", 200_000, 60),                    # words, not a wait
    ]), encoding="utf-8")
    found = agent_cost.cost_of(log, NOW - timedelta(hours=1))
    assert (found["steps"], found["wakes"], round(found["minutes"])) == (4, 1, 5)
    assert 0 < found["wake_units"] < found["units"] / 3
    assert agent_cost.cost_of(log, NOW + timedelta(hours=1))["steps"] == 0
