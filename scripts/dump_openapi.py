"""把当前应用的 OpenAPI 文档落盘为 docs/openapi.json（排序后写入，便于 diff）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


def main() -> int:
    document = app.openapi()
    target = ROOT / "docs" / "openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    target.write_text(payload, encoding="utf-8", newline="\n")
    schemas = document.get("components", {}).get("schemas", {})
    print(f"openapi_paths={len(document['paths'])}")
    print(f"openapi_schemas={len(schemas)}")
    print(f"openapi_bytes={target.stat().st_size}")
    print(f"openapi_title={document['info']['title']}")
    print(f"openapi_version={document['info']['version']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
