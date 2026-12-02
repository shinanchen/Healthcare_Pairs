"""Download and cache the Ken French daily and monthly files; print date ranges.

Usage: python scripts/fetch_french.py [key ...]   (no keys = every file in french.ALL_FILES)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qmim import DATA  # noqa: E402
from qmim.data import french  # noqa: E402
from qmim.data.store import write_json  # noqa: E402

out = {}
for key in sys.argv[1:] or french.ALL_FILES:
    try:
        info = french.fetch(key)
        out[key] = {k: info[k] for k in ("status", "first", "last", "rows")} | {"n_cols": len(info["columns"]),
                                                                                "columns": info["columns"][:8]}
    except Exception as exc:  # noqa: BLE001
        out[key] = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    print(key, json.dumps(out[key]))
write_json(DATA / "_probes" / "french_summary.json", out)
