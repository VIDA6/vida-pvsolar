"""Validate a complete unit-equivalence sentence with the existing units engine.

This never grants permission to use an uncited equipment specification, price,
project result or a numeric engineering assumption from a model answer.
"""
import math
import re

from app.platform.units import convert

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_UNITS = {
    "وات": "W", "کیلووات": "kW", "مگاوات": "MW",
    "واتساعت": "Wh", "کیلوواتساعت": "kWh", "مگاواتساعت": "MWh",
    "ولت": "V", "کیلوولت": "kV", "آمپر": "A", "میلیآمپر": "mA",
    "متر": "m", "میلیمتر": "mm", "ثانیه": "s", "دقیقه": "min", "ساعت": "h",
    **{unit: unit for unit in ("W", "kW", "MW", "Wh", "kWh", "MWh", "V", "kV", "A", "mA", "m", "mm", "s", "min", "h")},
}
_ALIAS = r"(?:" + "|".join(re.escape(unit) for unit in sorted(_UNITS, key=len, reverse=True)) + r")"
_NUMBER = r"[+-]?\d+(?:\.\d+)?"
_EQUIVALENCE = re.compile(
    rf"(?:(?P<left>{_NUMBER}|هر|یک)\s*)?(?P<source>{_ALIAS})\s*"
    rf"(?:برابر(?:\s+با)?|معادل|=|equals)\s*(?P<right>{_NUMBER})\s*"
    rf"(?P<target>{_ALIAS})(?:\s*(?:است|می‌شود|می شود))?[.!]?"
)


def verified_unit_equivalence(sentence: str) -> bool:
    text = sentence.translate(_DIGITS).replace("٫", ".").replace("٬", "")
    # Join only known Persian compound units, not arbitrary model prose.
    text = re.sub(r"(میلی|کیلو|مگا)[\s\u200c-]+(آمپر|متر|وات|ولت)", r"\1\2", text)
    text = re.sub(r"(وات)[\s\u200c-]+ساعت", r"\1ساعت", text)
    match = _EQUIVALENCE.fullmatch(text.strip())
    if not match:
        return False
    left = match["left"]
    try:
        value = 1.0 if left in (None, "هر", "یک") else float(left)
        expected = convert(value, _UNITS[match["source"]], _UNITS[match["target"]])
        return math.isclose(expected, float(match["right"]), rel_tol=1e-12, abs_tol=1e-12)
    except (ValueError, OverflowError):
        return False
