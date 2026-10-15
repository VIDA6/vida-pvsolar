#!/usr/bin/env python3
"""
Download and zip research repositories for Vida PVSolar.
Usage: python3 scripts/download_repos.py
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPOS = [
    ("pvlib-python", "https://github.com/pvlib/pvlib-python.git"),
    ("solarfactors", "https://github.com/pvlib/solarfactors.git"),
    ("PyPSA", "https://github.com/PyPSA/PyPSA.git"),
    ("sketchup-ruby-api-tutorials", "https://github.com/SketchUp/sketchup-ruby-api-tutorials.git"),
    ("ruby-api-stubs", "https://github.com/SketchUp/ruby-api-stubs.git"),
    ("ruby-api-docs", "https://github.com/SketchUp/ruby-api-docs.git"),
    ("htmldialog-examples", "https://github.com/SketchUp/htmldialog-examples.git"),
    ("solar-north", "https://github.com/SketchUp/solar-north.git"),
    ("pvsyst_tools", "https://github.com/frivollier/pvsyst_tools.git"),
    ("topo-tessellate", "https://github.com/rdudhagra/topo-tessellate.git"),
    ("self-shadowing-analysis", "https://github.com/marcoabreufilho/self-shadowing-analysis.git"),
    ("sketchup-ai-skill", "https://github.com/euphraetes/sketchup-ai-skill.git"),
]


def run_cmd(cmd, cwd=None):
    """Run shell command."""
    print(f"  $ {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
        return result.returncode == 0
    except subprocess.CalledProcessError as e:
        print(f"  ERROR: {e.stderr}", file=sys.stderr)
        return False


def clone_repo(name, url, sources_dir):
    """Clone a repository."""
    repo_path = sources_dir / name

    if repo_path.exists():
        print(f"[skip] {name}")
        return repo_path

    print(f"[clone] {name}")
    if run_cmd(["git", "clone", "--depth", "1", url, str(repo_path)]):
        return repo_path
    return None


def remove_git(repo_path):
    """Remove .git folder to reduce size."""
    git_dir = repo_path / ".git"
    if git_dir.exists():
        shutil.rmtree(git_dir, ignore_errors=True)


def zip_repo(repo_path, output_dir):
    """Zip a repository."""
    output_file = output_dir / f"{repo_path.name}.zip"

    print(f"[zip] {repo_path.name} → {output_file.name}")

    try:
        shutil.make_archive(
            str(output_file.with_suffix("")),  # base name without .zip
            "zip",
            root_dir=repo_path.parent,
            base_dir=repo_path.name
        )

        if output_file.exists():
            size_mb = output_file.stat().st_size / (1024 * 1024)
            print(f"      ✓ {size_mb:.1f} MB")
            return output_file
    except Exception as e:
        print(f"      ERROR: {e}", file=sys.stderr)

    return None


def main():
    print("=" * 50)
    print("Vida PVSolar - Research Repos Downloader")
    print("=" * 50)
    print()

    # Create directories
    output_dir = Path("downloads").resolve()
    sources_dir = output_dir / "_sources"

    print(f"Output directory: {output_dir}")
    print(f"Sources directory: {sources_dir}")
    print()

    output_dir.mkdir(parents=True, exist_ok=True)
    sources_dir.mkdir(parents=True, exist_ok=True)

    # Clone repos
    print("=" * 50)
    print(f"Downloading {len(REPOS)} repositories...")
    print("=" * 50)
    print()

    cloned = []
    for name, url in REPOS:
        repo_path = clone_repo(name, url, sources_dir)
        if repo_path:
            cloned.append(repo_path)

    print()
    print(f"Successfully cloned: {len(cloned)}/{len(REPOS)}")
    print()

    # Remove .git folders
    print("=" * 50)
    print("Removing .git folders (to reduce size)...")
    print("=" * 50)
    print()

    for repo_path in cloned:
        remove_git(repo_path)
        print(f"  [clean] {repo_path.name}")

    print()

    # Create ZIP files
    print("=" * 50)
    print("Creating ZIP archives...")
    print("=" * 50)
    print()

    zipped = []
    for repo_path in cloned:
        zip_file = zip_repo(repo_path, output_dir)
        if zip_file:
            zipped.append(zip_file)

    print()
    print(f"Successfully zipped: {len(zipped)}/{len(cloned)}")
    print()

    # Create master archive
    print("=" * 50)
    print("Creating master archive...")
    print("=" * 50)
    print()

    master_zip = output_dir / "vida-pvsolar-research-repos-ALL.zip"
    print(f"[zip] All repos → {master_zip.name}")

    try:
        shutil.make_archive(
            str(master_zip.with_suffix("")),
            "zip",
            root_dir=sources_dir.parent,
            base_dir=sources_dir.name
        )

        if master_zip.exists():
            size_mb = master_zip.stat().st_size / (1024 * 1024)
            print(f"      ✓ {size_mb:.1f} MB")
    except Exception as e:
        print(f"      ERROR: {e}", file=sys.stderr)

    print()

    # Summary
    print("=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print()

    print("Individual ZIP files:")
    for zip_file in sorted(output_dir.glob("*.zip")):
        if "ALL" not in zip_file.name:
            size_mb = zip_file.stat().st_size / (1024 * 1024)
            print(f"  ✓ {zip_file.name} ({size_mb:.1f} MB)")

    print()
    print("Master archive:")
    if master_zip.exists():
        size_mb = master_zip.stat().st_size / (1024 * 1024)
        print(f"  ✓ {master_zip.name} ({size_mb:.1f} MB)")

    print()
    print("Location:")
    print(f"  {output_dir}")
    print()
    print("Done!")
    print()


if __name__ == "__main__":
    main()
