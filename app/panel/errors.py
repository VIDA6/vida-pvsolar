"""Stable panel errors. Messages are safe to show to the signed-in user."""
from __future__ import annotations


class PanelError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
