#!/usr/bin/env python3
"""Create an additive-safe SQLite backup of the VIDA AI panel database."""
from __future__ import annotations

import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    source = Path(os.getenv("VIDA_PANEL_DB_PATH", "data/vida_panel.sqlite3"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(os.getenv("VIDA_PANEL_BACKUP_DIR", "data/backups"))
    out_dir.mkdir(parents=True, exist_ok=True)
    if not source.is_file():
        schema_note = out_dir / f"panel-schema-note-{stamp}.txt"
        schema_note.write_text(
            "No panel SQLite file present at backup time. "
            "Schema is created additively by app.panel.db on first connect.\n",
            encoding="utf-8",
        )
        print(f"no-db:{schema_note}")
        return 0
    target = out_dir / f"vida_panel-{stamp}.sqlite3"
    # Consistent snapshot via SQLite backup API when possible.
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    shutil.copy2(target, out_dir / "vida_panel-latest.sqlite3")
    print(f"backup:{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
