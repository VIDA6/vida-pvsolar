"""Provider-neutral Adobe adapter contracts and capability declarations."""
from __future__ import annotations

from typing import Literal, Protocol

from pydantic import Field

from ...platform.models import Identifier, Model


ProviderKind = Literal[
    "ADOBE_CONNECTOR",
    "ADOBE_BACKEND_API",
    "HOST_DESKTOP",
    "VIDA_NATIVE",
]
StaticMaturity = Literal[
    "IMPLEMENTED",
    "FOUNDATION_ONLY",
    "HOST_REQUIRED",
    "EXTERNAL_CREDENTIAL_REQUIRED",
    "NOT_IMPLEMENTED",
]
RuntimeReadiness = Literal[
    "AVAILABLE_IN_CHAT_CONNECTOR",
    "BACKEND_UNAVAILABLE",
    "HOST_REQUIRED",
    "CREDENTIAL_REQUIRED",
    "UNKNOWN",
]


class ProviderCapability(Model):
    capability_id: Identifier
    provider: ProviderKind
    action: str
    static_maturity: StaticMaturity
    readiness: RuntimeReadiness
    input_boundary: str
    output_boundary: str
    destructive: bool = False
    limitations: list[str] = Field(default_factory=list, max_length=100)


class ImageEditingProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


class PDFProcessingProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


class DesignCompositionProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


class BrandAssetProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


class DocumentExportProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


class VisualEnhancementProvider(Protocol):
    def capabilities(self) -> list[ProviderCapability]: ...


CURRENT_PROVIDER_BOUNDARIES = [
    ProviderCapability(
        capability_id="adobe.chatgpt.image_processing",
        provider="ADOBE_CONNECTOR",
        action="exact exposed Adobe image actions",
        static_maturity="FOUNDATION_ONLY",
        readiness="AVAILABLE_IN_CHAT_CONNECTOR",
        input_boundary="connector-managed Adobe asset or connector-managed URL",
        output_boundary="derived provider asset requiring Vida lineage registration",
        limitations=[
            "Not a Vida backend runtime dependency.",
            "Does not imply Photoshop desktop automation.",
            "Engineering-evidence outputs must pass Vida visual-evidence policy.",
        ],
    ),
    ProviderCapability(
        capability_id="adobe.photoshop.desktop",
        provider="HOST_DESKTOP",
        action="native Photoshop desktop execution",
        static_maturity="HOST_REQUIRED",
        readiness="HOST_REQUIRED",
        input_boundary="explicit authorized desktop host",
        output_boundary="host-created derived asset requiring Vida lineage registration",
        limitations=[
            "No unattended arbitrary UI scripting is claimed.",
            "Host presence never promotes capability maturity to IMPLEMENTED.",
        ],
    ),
    ProviderCapability(
        capability_id="adobe.chatgpt.acrobat_pdf",
        provider="ADOBE_CONNECTOR",
        action="exact exposed Acrobat PDF actions",
        static_maturity="FOUNDATION_ONLY",
        readiness="AVAILABLE_IN_CHAT_CONNECTOR",
        input_boundary="connector-managed PDF asset or URN",
        output_boundary="derived PDF/document artifact requiring canonical report/document linkage",
        limitations=[
            "Connector capability, not a Vida-native backend API.",
            "PDF transformation cannot manufacture engineering approval/evidence.",
        ],
    ),
    ProviderCapability(
        capability_id="adobe.acrobat.desktop",
        provider="HOST_DESKTOP",
        action="native Acrobat desktop execution",
        static_maturity="HOST_REQUIRED",
        readiness="HOST_REQUIRED",
        input_boundary="explicit authorized desktop host",
        output_boundary="host-created PDF artifact",
    ),
    ProviderCapability(
        capability_id="adobe.chatgpt.express",
        provider="ADOBE_CONNECTOR",
        action="Express template/design workflows",
        static_maturity="FOUNDATION_ONLY",
        readiness="AVAILABLE_IN_CHAT_CONNECTOR",
        input_boundary="connector-managed Express template/document",
        output_boundary="presentation design or PDF",
        limitations=[
            "Presentation/marketing boundary only.",
            "Does not create engineering truth or engineering evidence.",
        ],
    ),
    ProviderCapability(
        capability_id="adobe.vida_backend_api",
        provider="ADOBE_BACKEND_API",
        action="future supported Vida-managed Adobe backend API",
        static_maturity="NOT_IMPLEMENTED",
        readiness="BACKEND_UNAVAILABLE",
        input_boundary="future managed Vida asset ID",
        output_boundary="future derived Vida visual asset",
        limitations=[
            "No backend Adobe credential/API integration is established.",
            "No production provider client is bundled.",
        ],
    ),
]


def capability_snapshot() -> list[dict]:
    return [item.model_dump(mode="json") for item in CURRENT_PROVIDER_BOUNDARIES]
