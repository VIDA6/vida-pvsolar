"""Whop verified inbox: durable deduplication and no automatic premium grant."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.whop_verified_inbox import (
    WhopInboxRejected, record_verified_delivery,
)


def test_record_then_duplicate_is_idempotent(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    args = dict(event_id="msg_1", event_type="membership.went_valid", raw_body=b'{"type":"membership.went_valid"}')
    assert record_verified_delivery(path, **args) == "recorded"
    assert record_verified_delivery(path, **args) == "duplicate"
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT state FROM whop_verified_delivery").fetchall()
    assert rows == [("pending_reconciliation",)]


def test_same_id_different_body_rejected(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    record_verified_delivery(path, event_id="msg_1", event_type="a", raw_body=b'{"a":1}')
    with pytest.raises(WhopInboxRejected, match="EVENT_ID_CONFLICT"):
        record_verified_delivery(path, event_id="msg_1", event_type="a", raw_body=b'{"a":2}')


def test_invalid_metadata_rejected(tmp_path):
    with pytest.raises(WhopInboxRejected):
        record_verified_delivery(tmp_path / "inbox.sqlite3", event_id="", event_type="a", raw_body=b'{}')


def test_parallel_duplicate_is_single_record(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    def submit(_):
        return record_verified_delivery(path, event_id="msg_1", event_type="a", raw_body=b'{}')
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(submit, range(8)))
    assert outcomes.count("recorded") == 1
    assert outcomes.count("duplicate") == 7
