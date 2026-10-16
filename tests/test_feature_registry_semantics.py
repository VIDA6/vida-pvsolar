import ast
import json
from pathlib import Path

from app.platform.capabilities import CAPABILITY_STATUSES, FEATURES, operational, registry
from app.platform.requirements import requirement_matrix

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = set(CAPABILITY_STATUSES)


def _module_paths(spec: str | None):
    if not spec:
        return []
    return [ROOT / part.strip() for part in spec.split(';')]


def test_feature_registry_is_semantically_grounded():
    names = [feature.feature for feature in FEATURES]
    assert len(names) == len(set(names))
    assert all(feature.status in ALLOWED for feature in FEATURES)
    assert set(operational()) == {feature.feature for feature in FEATURES if feature.status == 'IMPLEMENTED'}
    for feature in FEATURES:
        if feature.status == 'NOT_IMPLEMENTED':
            assert feature.module is None and feature.method is None and feature.tests == []
            continue
        assert feature.module and feature.method and feature.tests
        for path in _module_paths(feature.module):
            assert path.exists(), (feature.feature, path)
        for test_ref in feature.tests:
            assert (ROOT / test_ref).exists(), (feature.feature, test_ref)


def test_generated_feature_matrix_matches_authoritative_registry():
    payload = json.loads((ROOT / 'release/feature-matrix.json').read_text(encoding='utf-8'))
    assert payload['features'] == registry()
    assert payload['requirements'] == requirement_matrix()
    assert len({row['requirement_id'] for row in payload['requirements']}) == len(payload['requirements']) == 317
    assert all(row['status'] in ALLOWED for row in payload['requirements'])


def test_get_capabilities_statically_consumes_registry_instead_of_copying_status_truth():
    tree = ast.parse((ROOT / 'app/mcp_server.py').read_text(encoding='utf-8'))
    fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'get_capabilities')
    calls = {node.func.id for node in ast.walk(fn) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert {'registry', 'operational'} <= calls


def test_documentation_does_not_advertise_deferred_solar_or_storage_features():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'Optional local screening solar-physics chain' in readme
    assert 'There is no local solar-position/transposition model' not in readme
    assert 'AOI/IAM' in readme and 'bifacial' in readme and 'tracker' in readme
    assert 'DC-coupled or multiple-bank dispatch' in readme


def test_rc2_to_v13_required_roadmap_features_remain_explicit():
    by_name = {feature.feature: feature for feature in FEATURES}
    expected = {
        'persistence_provider_abstraction': 'IMPLEMENTED',
        'production_postgres_supabase': 'FOUNDATION_ONLY',
        'oauth_rbac_mcp_security': 'IMPLEMENTED',
        'release_deployment_provenance': 'IMPLEMENTED',
        'plugin_backend_sync': 'IMPLEMENTED',
        'integration_core': 'IMPLEMENTED',
        'pars_energy_integration': 'IMPLEMENTED',
        'direct_3d_shading': 'IMPLEMENTED',
        'layout_3d_shading': 'FOUNDATION_ONLY',
        'tracker_bifacial': 'IMPLEMENTED',
        'automatic_datasheet_ingestion': 'NOT_IMPLEMENTED',
        'advanced_battery_degradation_lcos': 'NOT_IMPLEMENTED',
        'dc_coupled_multiple_banks': 'NOT_IMPLEMENTED',
        'microgrid_ems': 'NOT_IMPLEMENTED',
        'grid_interconnection_studies': 'FOUNDATION_ONLY',
    }
    assert {name: by_name[name].status for name in expected} == expected
