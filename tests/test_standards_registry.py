
import json

import pytest
from pydantic import ValidationError

from app.platform.standards_registry import load_standards_registry


def source(identifier="TEST-001"):
    return {
        "identifier": identifier,
        "title": "Synthetic Standard",
        "publisher": "Test Publisher",
        "official_url": "https://example.com/standard",
        "status": "Reference located",
        "license_access": "Test metadata only",
    }


def write_registry(tmp_path, sources):
    path = tmp_path / "sources.json"
    path.write_text(
        json.dumps({"standards_and_guidance": sources}),
        encoding="utf-8",
    )
    return path


def test_valid_registry_loads(tmp_path):
    registry = load_standards_registry(
        write_registry(tmp_path, [source()])
    )
    assert len(registry.sources) == 1
    assert registry.get("TEST-001") is not None


def test_sources_remain_reference_only(tmp_path):
    registry = load_standards_registry(
        write_registry(tmp_path, [source()])
    )
    assert all(
        s.registry_status == "REFERENCE_ONLY"
        and s.engineering_approved is False
        for s in registry.sources
    )


def test_duplicate_identifiers_rejected(tmp_path):
    path = write_registry(
        tmp_path, [source("DUP-001"), source("DUP-001")]
    )
    with pytest.raises(ValueError, match="DUPLICATE_STANDARD_IDENTIFIER"):
        load_standards_registry(path)


def test_missing_required_field_rejected(tmp_path):
    item = source()
    del item["publisher"]

    with pytest.raises(ValidationError):
        load_standards_registry(write_registry(tmp_path, [item]))


def test_invalid_url_rejected(tmp_path):
    item = source()
    item["official_url"] = "not-a-url"

    with pytest.raises(ValidationError):
        load_standards_registry(write_registry(tmp_path, [item]))


def test_missing_standards_list_rejected(tmp_path):
    path = tmp_path / "sources.json"
    path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="STANDARDS_LIST_MISSING"):
        load_standards_registry(path)


def test_get_unknown_standard_returns_none(tmp_path):
    registry = load_standards_registry(
        write_registry(tmp_path, [source()])
    )
    assert registry.get("UNKNOWN") is None
