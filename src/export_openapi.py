"""Write the OpenAPI schema to frontend/openapi.json for `npm run gen:types`, or to another file
with `--out` (v2 WP21: `python -m src.export_openapi --out docs/openapi.json` for the UI team)."""

import argparse
import json
from pathlib import Path

from src.main import app

if __name__ == "__main__":
    default = Path(__file__).resolve().parent.parent / "frontend" / "openapi.json"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=default)
    out = parser.parse_args().out
    out.write_text(json.dumps(app.openapi(), indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out}")
