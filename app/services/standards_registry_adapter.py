
"""Fail-closed adapter between source registry and compliance models."""

from __future__ import annotations

from app.platform.installation_standards import InstallationStandard
from app.platform.standards_registry import (
    StandardSource,
    StandardsRegistry,
)


def source_to_installation_standard(
    source: StandardSource,
) -> InstallationStandard:
    """Convert bibliographic metadata without granting approval."""

    return InstallationStandard(
        standard_id=source.identifier,
        identifier=source.identifier,
        title=source.title,
        publisher=source.publisher,
        edition="UNVERIFIED",
        official_url=str(source.official_url),
        jurisdictions=[],
        source_verified=False,
        authorized_text_access=False,
    )


def registry_to_installation_standards(
    registry: StandardsRegistry,
) -> dict[str, InstallationStandard]:
    """Build a non-approved standards catalog."""

    standards = {}

    for source in registry.sources:
        if source.identifier in standards:
            raise ValueError("DUPLICATE_STANDARD_IDENTIFIER")

        standards[source.identifier] = source_to_installation_standard(source)

    return standards
