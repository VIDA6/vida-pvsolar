
"""Standards source registry for Vida installation compliance.

A registry entry is a bibliographic reference, not an approved rule.
No source in this registry grants compliance or certification.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class RegistryModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StandardSource(RegistryModel):
    identifier: str = Field(min_length=1)
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    official_url: HttpUrl
    status: str = Field(min_length=1)
    license_access: str = Field(min_length=1)

    # Reference metadata never constitutes engineering approval.
    registry_status: str = "REFERENCE_ONLY"
    engineering_approved: bool = False


class StandardsRegistry(RegistryModel):
    sources: list[StandardSource]

    def get(self, identifier: str) -> StandardSource | None:
        return next(
            (source for source in self.sources if source.identifier == identifier),
            None,
        )


def load_standards_registry(path: str | Path) -> StandardsRegistry:
    """Load source metadata without promoting it to verified rules."""
    source_path = Path(path)

    with source_path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("INVALID_SOURCE_REGISTER")

    raw_sources = data.get("standards_and_guidance")
    if not isinstance(raw_sources, list):
        raise ValueError("STANDARDS_LIST_MISSING")

    sources = []
    identifiers = set()

    for item in raw_sources:
        if not isinstance(item, dict):
            raise ValueError("INVALID_STANDARD_SOURCE")

        identifier = item.get("identifier")
        if identifier in identifiers:
            raise ValueError("DUPLICATE_STANDARD_IDENTIFIER")

        source = StandardSource(
            identifier=identifier,
            title=item.get("title"),
            publisher=item.get("publisher"),
            official_url=item.get("official_url"),
            status=item.get("status"),
            license_access=item.get("license_access"),
        )

        identifiers.add(source.identifier)
        sources.append(source)

    return StandardsRegistry(sources=sources)
