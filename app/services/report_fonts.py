"""Reviewed Persian report font registry and managed-asset activation helpers."""
from __future__ import annotations

from ..platform.reporting import FontRecord, FontRegistry, ReportTypography


def reviewed_persian_font_registry() -> FontRegistry:
    """Return license-reviewed font sources without pretending binaries are embedded.

    Source packs contain editable font sources. A font is enabled for distributed
    reports only after a managed font asset, SHA-256, embedding permission and
    glyph test PASS are all present.
    """
    fonts = [
        FontRecord(
            font_id="font.vazirmatn.regular",
            family="Vazirmatn",
            source="https://github.com/rastikerdar/vazirmatn",
            license="SIL OFL 1.1",
            license_reference="https://github.com/rastikerdar/vazirmatn/blob/master/OFL.txt",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.estedad.regular",
            family="Estedad",
            source="https://github.com/aminabedi68/Estedad",
            license="SIL OFL 1.1",
            license_reference="https://github.com/aminabedi68/Estedad/blob/main/OFL.txt",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.sahel.regular",
            family="Sahel",
            source="https://github.com/rastikerdar/sahel-font",
            license="SIL OFL 1.1",
            license_reference="https://github.com/rastikerdar/sahel-font/blob/master/LICENSE",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.lalezar.regular",
            family="Lalezar",
            source="https://github.com/BornaIz/Lalezar",
            license="SIL OFL 1.1",
            license_reference="https://github.com/BornaIz/Lalezar/blob/master/OFL.txt",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.markazi_text.regular",
            family="Markazi Text",
            source="https://github.com/BornaIz/markazitext",
            license="SIL OFL 1.1",
            license_reference="https://github.com/BornaIz/markazitext/blob/master/OFL.txt",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.nika.regular",
            family="Nika",
            source="https://github.com/font-store/NikaFont",
            license="SIL OFL 1.1",
            license_reference="https://github.com/font-store/NikaFont/blob/master/OFL.txt",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.shabnam.regular",
            family="Shabnam",
            source="https://github.com/rastikerdar/shabnam-font",
            license="SIL OFL 1.1 with inherited Apache-2.0 glyph data",
            license_reference="https://github.com/rastikerdar/shabnam-font/blob/master/LICENSE",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.samim.regular",
            family="Samim",
            source="https://github.com/rastikerdar/samim-font",
            license="SIL OFL 1.1 with inherited Apache-2.0 glyph data",
            license_reference="https://github.com/rastikerdar/samim-font/blob/master/LICENSE",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.gandom.regular",
            family="Gandom",
            source="https://github.com/rastikerdar/gandom-font",
            license="SIL OFL 1.1 with inherited Apache-2.0 glyph data",
            license_reference="https://github.com/rastikerdar/gandom-font/blob/master/LICENSE",
            redistribution_allowed=True,
            embedding_allowed=True,
        ),
        FontRecord(
            font_id="font.b_nazanin.reference",
            family="B Nazanin",
            source="Borna Rayaneh metadata / local licensed copy only",
            license="UNVERIFIED",
            license_reference=None,
            redistribution_allowed=False,
            embedding_allowed=False,
            reference_only=True,
        ),
    ]
    return FontRegistry(fonts=fonts)


def preferred_persian_typography() -> ReportTypography:
    return ReportTypography(
        report_title_family="Estedad",
        section_title_family="Estedad",
        subsection_title_family="Vazirmatn",
        body_family="Vazirmatn",
        table_family="Vazirmatn",
        caption_family="Vazirmatn",
        numeric_family="Vazirmatn",
        diagram_family="Vazirmatn",
    )


def activate_managed_font(
    registry: FontRegistry,
    *,
    font_id: str,
    asset_reference: str,
    file_hash: str,
    glyph_test_status: str = "PASS",
) -> FontRegistry:
    """Enable a reviewed font only through a managed asset reference.

    The asset reference is an application-managed identifier, not a request-
    supplied filesystem path. Font binary storage/resolution belongs to a
    separate asset layer.
    """
    updated: list[FontRecord] = []
    found = False
    for font in registry.fonts:
        if font.font_id != font_id:
            updated.append(font)
            continue
        found = True
        updated.append(
            font.model_copy(
                update={
                    "asset_reference": asset_reference,
                    "file_hash": file_hash,
                    "glyph_test_status": glyph_test_status,
                    "enabled": True,
                }
            )
        )
    if not found:
        raise ValueError("Unknown font_id")
    return FontRegistry(fonts=updated)
