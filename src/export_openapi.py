"""Write the OpenAPI schema to frontend/openapi.json for `npm run gen:types`."""

import json
from pathlib import Path

from src.main import app

if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "frontend" / "openapi.json"
    out.write_text(json.dumps(app.openapi(), indent=1), encoding="utf-8")
    print(f"wrote {out}")
