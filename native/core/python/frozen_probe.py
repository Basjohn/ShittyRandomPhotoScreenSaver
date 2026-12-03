"""Native-core build probe entry; canonical implementation lives in rendering.native.probe."""
from pathlib import Path
import sys

if "__compiled__" not in globals():
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from rendering.native.probe import main, probe

if __name__ == "__main__":
    raise SystemExit(main())
