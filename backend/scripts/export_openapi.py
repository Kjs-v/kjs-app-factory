"""Writes the API description the apps' types are made from:  python scripts/export_openapi.py"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.main import app

target = Path(__file__).parents[2] / "packages" / "api-client" / "openapi.json"
target.write_text(json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n", encoding="utf8", newline="\n")
print(f"{target.name}: {len(app.openapi()['paths'])} paths")
