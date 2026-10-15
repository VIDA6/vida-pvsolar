from app.platform.capabilities import FEATURES, operational


def test_enterprise_cad_adobe_capability_truth_is_registered():
    by_name = {feature.feature: feature for feature in FEATURES}

    expected = {
        "digital_project_twin": "IMPLEMENTED",
        "enterprise_asset_registry": "IMPLEMENTED",
        "requirement_traceability": "IMPLEMENTED",
        "controlled_change_impact": "IMPLEMENTED",
        "enterprise_tenant_project_security": "IMPLEMENTED",
        "canonical_cad_model": "IMPLEMENTED",
        "cad_svg_preview": "IMPLEMENTED",
        "dxf_ezdxf_adapter": "IMPLEMENTED",
        "native_dwg_support": "NOT_IMPLEMENTED",
        "autocad_desktop_execution": "HOST_REQUIRED",
        "visual_asset_lineage": "IMPLEMENTED",
        "engineering_visual_annotation": "IMPLEMENTED",
        "adobe_provider_contracts": "FOUNDATION_ONLY",
        "adobe_photoshop_desktop_execution": "HOST_REQUIRED",
        "adobe_acrobat_desktop_execution": "HOST_REQUIRED",
        "adobe_backend_api": "NOT_IMPLEMENTED",
    }

    assert {name: by_name[name].status for name in expected} == expected


def test_only_locally_implemented_capabilities_are_operational():
    local = set(operational())

    for name in {
        "digital_project_twin",
        "enterprise_asset_registry",
        "requirement_traceability",
        "controlled_change_impact",
        "enterprise_tenant_project_security",
        "canonical_cad_model",
        "cad_svg_preview",
        "dxf_ezdxf_adapter",
        "visual_asset_lineage",
        "engineering_visual_annotation",
    }:
        assert name in local

    for name in {
        "native_dwg_support",
        "autocad_desktop_execution",
        "adobe_provider_contracts",
        "adobe_photoshop_desktop_execution",
        "adobe_acrobat_desktop_execution",
        "adobe_backend_api",
    }:
        assert name not in local


def test_adobe_connector_contract_does_not_promote_backend_runtime():
    by_name = {feature.feature: feature for feature in FEATURES}

    assert by_name["adobe_provider_contracts"].status == "FOUNDATION_ONLY"
    assert by_name["adobe_backend_api"].status == "NOT_IMPLEMENTED"
    assert by_name["adobe_photoshop_desktop_execution"].status == "HOST_REQUIRED"
    assert by_name["adobe_acrobat_desktop_execution"].status == "HOST_REQUIRED"


def test_cad_runtime_truth_stays_split_by_actual_execution_boundary():
    by_name = {feature.feature: feature for feature in FEATURES}

    assert by_name["canonical_cad_model"].status == "IMPLEMENTED"
    assert by_name["cad_svg_preview"].status == "IMPLEMENTED"
    assert by_name["dxf_ezdxf_adapter"].status == "IMPLEMENTED"
    assert by_name["native_dwg_support"].status == "NOT_IMPLEMENTED"
    assert by_name["autocad_desktop_execution"].status == "HOST_REQUIRED"
