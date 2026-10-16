# Enterprise Tenant / Persistence / Security Hardening

Date: 2026-10-05
Status: IMPLEMENTATION_WRITTEN / REGRESSION_PENDING

## Canonical authorization

Vida continues to use:
app/auth.py::Principal

No second RBAC subsystem was created.

New shared helper:
app/services/enterprise_security.py

Functions:
- authorize_enterprise_resource
- authorize_enterprise_record
- assert_same_tenant
- assert_same_project

Authorization requires both:
- tenant:<tenant_id>
- project:<project_id>

Existing admin semantics are reused from Principal.has_resource().

## Enterprise records covered

The shared boundary is tested against:
- DigitalProjectTwin
- AssetRegistrySnapshot
- RequirementTraceabilitySnapshot
- ConstructionChangeRecord

Records without tenant/project context fail closed.

## Persistence isolation

Enterprise persistence remains inside the existing project-delivery store.

Read paths for:
- Digital Project Twin
- Asset Registry
- Requirement Traceability
- Construction Change

are tenant_id + project_id scoped below the API layer.

A wrong tenant returns no record.

## Current project-delivery schema

schema_version: 1.4
migration_version: 5

Enterprise tables include:
- digital_project_twin_revision
- digital_project_twin_audit
- asset_registry_revision
- asset_registry_audit
- requirement_traceability_revision
- requirement_traceability_audit
- change_impact_assessment
- construction_change_revision
- change_control_audit

## REST / MCP

No new Enterprise REST or MCP surface has been exposed.

This is intentional.

Public/API/MCP promotion remains blocked until:
- Enterprise security regression is green
- consolidated Enterprise Wave1 regression is green
- capability registry truth is updated with test/runtime evidence

## Tests added

tests/test_enterprise_security.py covers:
- tenant + project dual-resource authorization
- tenant denial
- project denial
- existing admin semantics
- explicit tenant/project mismatch helpers
- record-without-context denial
- persistence isolation below API across all four Enterprise record families

## Next exact step

Run security + change-control + existing OAuth/RBAC/persistence regression.

If green, run consolidated Enterprise Wave1 regression before moving to CAD.
