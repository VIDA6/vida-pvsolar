"""Persian/Arabic-safe bill text, numeric and date normalization."""
from __future__ import annotations

import re
import unicodedata
from datetime import date

import jdatetime

from ..platform.bills import NormalizedDate

_DIGITS = str.maketrans(
    '۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩',
    '01234567890123456789',
)
_CHARS = str.maketrans({
    'ي': 'ی',
    'ى': 'ی',
    'ك': 'ک',
    'ۀ': 'هٔ',
})
_BIDI = dict.fromkeys(map(ord, '\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'), None)
_SPACE_RE = re.compile(r'[\t\r\f\v ]+')
_DATE_RE = re.compile(r'(?<!\d)(\d{2,4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)')
_NUMBER_RE = re.compile(r'[-+]?\d[\d\s,٬،٫.]*')


def normalize_text(value: str) -> str:
    text = unicodedata.normalize('NFKC', value or '')
    text = text.translate(_DIGITS).translate(_CHARS).translate(_BIDI)
    text = text.replace('\u00a0', ' ')
    return '\n'.join(_SPACE_RE.sub(' ', line).strip() for line in text.splitlines())


def normalize_numeric_text(value: str) -> str:
    text = normalize_text(value).strip()
    text = text.replace('٬', '').replace('،', ',').replace('٫', '.')
    text = text.replace(' ', '')
    if ',' in text and '.' in text:
        text = text.replace(',', '')
    elif ',' in text:
        parts = text.split(',')
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            text = ''.join(parts)
        else:
            text = text.replace(',', '.')
    return text


def parse_number(value: str) -> float | None:
    normalized = normalize_text(value)
    match = _NUMBER_RE.search(normalized)
    if not match:
        return None
    token = normalize_numeric_text(match.group(0))
    if token.count('.') > 1:
        return None
    try:
        return float(token)
    except ValueError:
        return None


def digits_only(value: str) -> str | None:
    normalized = normalize_text(value)
    digits = ''.join(ch for ch in normalized if ch.isdigit())
    return digits or None


def normalize_date(
    raw: str, *, calendar_hint: str | None = None,
    timezone: str = 'Asia/Tehran',
) -> NormalizedDate:
    text = normalize_text(raw)
    match = _DATE_RE.search(text)
    if not match:
        return NormalizedDate(
            raw_date=raw, calendar='UNKNOWN', normalized_date=None,
            timezone=timezone, confidence=0.0,
        )
    year, month, day = map(int, match.groups())
    inferred = calendar_hint is None
    calendar = calendar_hint
    if calendar is None:
        if 1250 <= year <= 1600:
            calendar = 'SOLAR_HIJRI'
        elif 1900 <= year <= 2200:
            calendar = 'GREGORIAN'
        else:
            calendar = 'UNKNOWN'
    try:
        if calendar == 'SOLAR_HIJRI':
            gregorian = jdatetime.date(year, month, day).togregorian()
            normalized = date(gregorian.year, gregorian.month, gregorian.day)
        elif calendar == 'GREGORIAN':
            normalized = date(year, month, day)
        else:
            normalized = None
    except (ValueError, OverflowError):
        normalized = None
    return NormalizedDate(
        raw_date=raw,
        calendar=calendar,
        normalized_date=normalized,
        timezone=timezone,
        confidence=(0.92 if inferred else 0.99) if normalized else 0.0,
    )
