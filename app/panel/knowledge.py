"""Repository passages the assistant may cite.

Excerpts are reference data. They do not authorize a tool call, change access,
or replace an engine result. No other user's project data is read.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_CORPUS = (
    "docs/ENGINEERING_METHODS.md",
)
_SOURCE_REQUESTS = (
    "استاندارد", "مقررات", "دیتاشیت", "datasheet", "iec", "nec",
    "regulation", "code requirement", "کد شبکه",
)
_TOKEN = re.compile(r"[^\W_]{3,}", re.UNICODE)


def asks_for_source(text: str) -> bool:
    lowered = (text or "").lower()
    return any(token in lowered for token in _SOURCE_REQUESTS)


def _version(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest[:12]


def _passages(path: Path) -> list[dict[str, str]]:
    raw = path.read_text(encoding="utf-8")
    version = _version(path)
    source = path.relative_to(_ROOT).as_posix()
    chunks = re.split(r"\n(?=## )", raw)
    rows: list[dict[str, str]] = []
    for chunk in chunks:
        title = chunk.splitlines()[0].lstrip("# ").strip() if chunk.strip() else source
        text = chunk.strip()
        if len(text) > 900:
            text = text[:900].rsplit(" ", 1)[0]
        rows.append({"source": source, "version": version, "title": title, "text": text})
    return rows


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, str], ...]:
    rows: list[dict[str, str]] = []
    for relative in _CORPUS:
        path = _ROOT / relative
        if path.is_file():
            rows.extend(_passages(path))
    return tuple(rows)


def retrieve(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Return matching repository passages. An empty list means no source."""
    tokens = {token.lower() for token in _TOKEN.findall(query or "")}
    if not tokens:
        return []
    scored: list[tuple[int, dict[str, str]]] = []
    for row in _index():
        haystack = f"{row['title']} {row['text']}".lower()
        score = sum(1 for token in tokens if token in haystack)
        if score:
            scored.append((score, row))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [dict(row) for _, row in scored[:limit]]


def source_note(query: str, language: str) -> tuple[str, list[dict[str, Any]]]:
    passages = retrieve(query)
    if passages:
        if language == "fa":
            lines = ["منابع مخزن (مرجع، نه مجوز اجرا):"]
        else:
            lines = ["Repository sources (reference only, not permission to execute):"]
        for row in passages:
            lines.append(f"- {row['source']}@{row['version']} — {row['title']}")
        return "\n".join(lines), passages
    if asks_for_source(query):
        if language == "fa":
            note = "منبع تأییدشده‌ای در مخزن VIDA برای این موضوع نیست. مقررات، دیتاشیت یا استانداردی ساخته نشده است."
        else:
            note = "No verified repository source matches this request. No regulation, datasheet, or standard was created."
        return note, []
    return "", []
