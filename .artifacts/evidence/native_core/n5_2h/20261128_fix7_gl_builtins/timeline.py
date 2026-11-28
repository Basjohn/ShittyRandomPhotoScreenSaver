"""Qt's program cache writes against the session's calls and runs (session seconds)."""
import json
import os
import sys
from pathlib import Path

evidence = Path(sys.argv[1])
cache = Path(os.environ["LOCALAPPDATA"]) / "ShittyRandomPhotoScreenSaver/SRPSS/cache/qtshadercache-x86_64-little_endian-llp64"
state_file = evidence / "transition_session.json"
state = json.loads(state_file.read_text(encoding="utf-8"))
last_at = max([r["at"] for r in state["runs"]] + [c["at"] for c in state["calls"]])
began = state_file.stat().st_mtime - last_at
events = [(r["at"], f"RUN {r['run_id']:3d} {r['transition_id']}") for r in state["runs"]]
events += [(c["at"], f"  call {c['name']}{' early' if c.get('early') else ''}") for c in state["calls"]]
entries = list(cache.iterdir())
print("entries", len(entries), "began", began)
for e in entries:
    events.append((e.stat().st_mtime - began, f"      cache {e.name[:10]}"))
for when, text in sorted(events):
    print(f"{when:9.3f} {text}")
