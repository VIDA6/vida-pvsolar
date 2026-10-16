from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
root_text = str(ROOT)
while root_text in sys.path:
    sys.path.remove(root_text)
sys.path.insert(0, root_text)

from app import __version__
from app.platform import capabilities as capabilities_module
from app.platform.capabilities import registry
from app.platform.requirements import requirement_matrix


TARGET = ROOT / "release" / "feature-matrix.json"


def _assert_local_checkout() -> None:
    module_path = Path(capabilities_module.__file__).resolve()
    expected_root = (ROOT / "app").resolve()
    if expected_root not in module_path.parents:
        raise RuntimeError(
            f"WRONG_APP_IMPORT: loaded {module_path}, expected under {expected_root}"
        )


def build_payload() -> dict:
    _assert_local_checkout()
    return {
        "software_version": __version__,
        "features": registry(),
        "requirements": requirement_matrix(),
    }


def main() -> None:
    payload = build_payload()
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"capabilities_source={Path(capabilities_module.__file__).resolve()}")
    print(
        f"wrote {TARGET} "
        f"features={len(payload['features'])} "
        f"requirements={len(payload['requirements'])}"
    )


if __name__ == "__main__":
    main()
