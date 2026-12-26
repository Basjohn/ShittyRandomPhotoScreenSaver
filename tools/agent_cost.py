"""What each helper of a session has used, and how much of it went into waking up only to look whether a run is done.

    python tools/agent_cost.py                 (the newest session of this checkout, its last 24 hours)
    python tools/agent_cost.py --hours 3

Read from the session's own logs. The unit is one fresh input token at the list prices' proportions (read again from the
cache .1, written to it 1.25 or 2, output 5): good for comparing helpers with each other. How the plan's own limits count
is not published. Asked for by the operator, 26 Dec 2026; the rule it watches is in
``Docs/Guardrails/Agent_Worktree_Rules.md`` (Wait once, for the whole run).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGS = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(__file__).resolve().parents[1]))
WAITS = re.compile(r"(?:^|[;&|\n(]\s*|\bdo\s+)(?:sleep|start-sleep(?:\s+-(?:seconds|s))?)\s+\d{2,}|\bwait-(?:process|job)\b|"
                   r"run_turn\.py\"?\s+--until", re.I)
LOOKED_SECONDS = 25.0                   # a call that waits and took less found its run already over


def units(usage: dict) -> float:
    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens", 0)
    return (usage.get("input_tokens", 0) + .1 * usage.get("cache_read_input_tokens", 0) + 2 * hour
            + 1.25 * (usage.get("cache_creation_input_tokens", 0) - hour) + 5 * usage.get("output_tokens", 0))


def cost_of(log: Path, since: datetime) -> dict:
    """Steps, units, wakes that only followed a wait, their units and the minutes waited, from one helper's log."""
    steps: dict[str, dict] = {}
    began: dict[str, datetime] = {}
    took: dict[str, float] = {}
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") or {}
        if not entry.get("timestamp") or not isinstance(message, dict):
            continue
        at = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
        if at < since:
            continue
        parts = message.get("content") if isinstance(message.get("content"), list) else []
        if entry.get("type") == "assistant" and message.get("usage"):
            step = steps.setdefault(message.get("id") or str(len(steps)), {"waits": []})
            step["usage"] = message["usage"]
            for part in parts:
                if part.get("type") == "tool_use":
                    began[part["id"]] = at
                    if part["name"] in ("Bash", "PowerShell") and WAITS.search(str(part["input"].get("command") or "")):
                        step["waits"].append(part["id"])
        for part in parts:
            if part.get("type") == "tool_result" and part.get("tool_use_id") in began:
                took[part["tool_use_id"]] = (at - began[part["tool_use_id"]]).total_seconds()
    order = list(steps.values())
    found = {"steps": len(order), "units": sum(units(step["usage"]) for step in order), "wakes": 0, "wake_units": 0.0, "minutes": 0.0}
    for step, after in zip(order, order[1:]):
        waited = max((took.get(call, 0.0) for call in step["waits"]), default=0.0)
        if waited >= LOOKED_SECONDS:
            found["wakes"] += 1
            found["minutes"] += waited / 60
            found["wake_units"] += .1 * after["usage"].get("cache_read_input_tokens", 0)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--logs", type=Path, default=LOGS, help="the folder of the sessions' logs")
    args = parser.parse_args(argv)
    sessions = [log for log in args.logs.glob("*.jsonl") if (args.logs / log.stem / "subagents").is_dir()]
    if not sessions:
        parser.error(f"no session with helpers in {args.logs}")
    session = max(sessions, key=lambda log: log.stat().st_mtime)
    since, rows = datetime.now(timezone.utc) - timedelta(hours=args.hours), []
    for log in [session, *(args.logs / session.stem / "subagents").glob("*.jsonl")]:
        meta = log.with_name(log.stem + ".meta.json")
        name = "the lead" if log == session else json.loads(meta.read_text(encoding="utf-8")).get("description", log.stem) if meta.exists() else log.stem
        found = cost_of(log, since)
        if found["steps"]:
            rows.append((found["units"], name, found))
    whole = sum(row[0] for row in rows) or 1.0
    print(f"{'':42}{'steps':>6}{'units M':>9}{'of all':>8} | {'woke to look':>12}{'waited min':>11}{'of its own':>11}")
    for used, name, found in sorted(rows, key=lambda row: -row[0]):
        print(f"{name[:41]:42}{found['steps']:>6}{used / 1e6:>9.2f}{100 * used / whole:>7.0f}% | {found['wakes']:>12}"
              f"{found['minutes']:>11.0f}{100 * found['wake_units'] / used:>10.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
