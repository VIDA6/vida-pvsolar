"""Build a clean local consolidated source archive. No Git/remote/deploy actions."""
from __future__ import annotations

import argparse
import hashlib
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = [
    '.dockerignore', '.env.example', '.gitignore', 'Dockerfile', 'LICENSE', 'README.md',
    'VERSION', 'fly.toml', 'render.yaml', 'pytest.ini', 'requirements.txt', 'requirements-dev.txt',
    'RENDER_DEPLOY_CHECKLIST.md',
]
ROOT_DIRS = ['app', 'tests', 'docs', 'scripts', 'fixtures', 'release']
EXCLUDED_PARTS = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.git', '.venv'}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo', '.zip'}


def include_file(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDED_PARTS or part.startswith('.venv') for part in rel.parts):
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if path.name.startswith('.env') and path.name != '.env.example':
        return False
    return path.is_file()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', default='/mnt/data')
    parser.add_argument('--name', default='vida-pvsolar-consolidated-upgraded-rc')
    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    stage = output_dir / args.name
    archive = output_dir / f'{args.name}.zip'
    sidecar = output_dir / f'{args.name}.zip.sha256'
    if stage.exists(): shutil.rmtree(stage)
    if archive.exists(): archive.unlink()
    if sidecar.exists(): sidecar.unlink()
    stage.mkdir(parents=True)

    copied = []
    for name in ROOT_FILES:
        src = ROOT / name
        if src.exists() and include_file(src):
            dst = stage / name; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst); copied.append(dst)
    for dirname in ROOT_DIRS:
        base = ROOT / dirname
        if not base.exists(): continue
        for src in sorted(base.rglob('*')):
            if not include_file(src): continue
            rel = src.relative_to(ROOT)
            # release logs can contain transient test output; keep structured evidence and reports only.
            if rel.as_posix() == 'release/test-output.txt' or rel.as_posix() == 'release/test-results.xml':
                continue
            dst = stage / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst); copied.append(dst)

    # Internal checksums cover every staged file except the checksum manifest itself.
    checksum_path = stage / 'CHECKSUMS.sha256'
    lines = []
    for path in sorted(p for p in stage.rglob('*') if p.is_file() and p != checksum_path):
        lines.append(f'{sha(path)}  {path.relative_to(stage).as_posix()}')
    checksum_path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

    # Verify internal checksums before archiving.
    for line in checksum_path.read_text(encoding='utf-8').splitlines():
        expected, rel = line.split('  ', 1)
        if sha(stage / rel) != expected:
            raise RuntimeError(f'checksum verification failed: {rel}')

    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(p for p in stage.rglob('*') if p.is_file()):
            zf.write(path, path.relative_to(stage).as_posix())
    archive_hash = sha(archive)
    sidecar.write_text(f'{archive_hash}  {archive.name}\n', encoding='utf-8', newline='\n')
    print(f'stage={stage}')
    print(f'archive={archive}')
    print(f'files={sum(1 for p in stage.rglob("*") if p.is_file())}')
    print(f'sha256={archive_hash}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
