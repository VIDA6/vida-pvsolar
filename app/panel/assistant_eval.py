"""Optional minimal eval status. Conversation text is never written."""
from __future__ import annotations

import json
import logging
import os
from typing import Any

logger = logging.getLogger("vida.assistant_eval")
_FIELDS = ("mode", "tool_id", "error_code", "source_count", "llm_used", "quota_charged")


def record(status: dict[str, Any]) -> None:
    if os.getenv("VIDA_AI_EVAL_LOG") != "1":
        return
    safe = {key: status.get(key) for key in _FIELDS}
    logger.info("vida eval %s", json.dumps(safe, ensure_ascii=False, default=str))
