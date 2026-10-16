from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable


_PRIVATE_SLUG = "pars" + "_tida"
_PRIVATE_DOC = "PARS" + "_TIDA"

PRIVATE_RUNTIME_FILES = {
    f"app/adapters/{_PRIVATE_SLUG}.py",
    f"app/services/{_PRIVATE_SLUG}_provider.py",
    f"app/{_PRIVATE_SLUG}_api.py",
    f"app/{_PRIVATE_SLUG}_live_api.py",
    f"scripts/validation/{_PRIVATE_SLUG}_safe_probe.py",
    f"scripts/run_{_PRIVATE_SLUG}_tests.ps1",
    f"docs/integrations/{_PRIVATE_DOC}_API_INTEGRATION.md",
}

EXCLUDED_PREFIXES = (
    "artifacts/",
    "docs/source_review/",
)

EXCLUDED_PUBLIC_DOCS = {
    "docs/PHASES_A_TO_H.md",
}

ROOT_PUBLIC_FILES = (
    ".env.example",
    "README.md",
    "Dockerfile",
    "render.yaml",
    "requirements.txt",
    "requirements-dev.txt",
)

RELEASE_ALLOWLIST = (
    "release/feature-matrix.json",
    "release/implementation-proof.json",
    "release/master-engineering-matrix.json",
    "release/professional-maturity-matrix.json",
)

TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml",
    ".ps1", ".sha256", ".example",
}

_PRIVATE_MARKERS = (
    "pars" + "_tida",
    "pars" + "-tida",
    "pars " + "tida",
    "pars" + "tida",
    "solar" + "ops",
)


def _eligible_relative(path: Path, root: Path) -> bool:
    rel = path.relative_to(root).as_posix()
    if rel in PRIVATE_RUNTIME_FILES:
        return False
    if rel in {"CONTINUE_FROM_HERE.md", "CONTINUE_FROM_HERE.json"}:
        return False
    if rel in EXCLUDED_PUBLIC_DOCS:
        return False
    if any(rel.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
        return False
    return True


def public_files(root: Path) -> list[Path]:
    root = root.resolve()
    files: set[Path] = set()

    for rel in ROOT_PUBLIC_FILES:
        candidate = root / rel
        if candidate.is_file():
            files.add(candidate)

    for base, patterns in (
        (root / "app", ("*.py",)),
        (root / "docs", ("*.md",)),
        (root / "scripts", ("*.py", "*.ps1")),
    ):
        if not base.exists():
            continue
        for pattern in patterns:
            for path in base.rglob(pattern):
                if path.is_file() and _eligible_relative(path, root):
                    files.add(path.resolve())

    for rel in RELEASE_ALLOWLIST:
        candidate = (root / rel).resolve()
        if candidate.is_file():
            files.add(candidate)

    return sorted(files)


def scan_files(root: Path, files: Iterable[Path]) -> list[dict[str, object]]:
    root = root.resolve()
    findings: list[dict[str, object]] = []

    for path in files:
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name != ".env.example":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        lowered = text.lower()
        rel = path.resolve().relative_to(root).as_posix()

        for marker in _PRIVATE_MARKERS:
            if marker in lowered:
                findings.append({
                    "file": rel,
                    "marker": marker,
                })

    return findings


def build_report(root: Path) -> dict[str, object]:
    files = public_files(root)
    findings = scan_files(root, files)
    return {
        "status": "PASS" if not findings else "FAIL",
        "public_file_count": len(files),
        "findings": findings,
        "excluded_private_runtime_files": sorted(PRIVATE_RUNTIME_FILES),
        "excluded_prefixes": list(EXCLUDED_PREFIXES),
        "excluded_public_docs": sorted(EXCLUDED_PUBLIC_DOCS),
        "release_allowlist": list(RELEASE_ALLOWLIST),
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report = build_report(root)
    target = root / "release" / "public-separation-scan.json"
    target.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"PUBLIC_SEPARATION_SCAN={report['status']} "
        f"files={report['public_file_count']} "
        f"findings={len(report['findings'])}"
    )
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
