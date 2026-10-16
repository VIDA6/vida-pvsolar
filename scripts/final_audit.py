"""Reproducible final release audits for Vida PVSolar.

This is release-hardening tooling, not an engineering feature. It audits:
- code structure/safety,
- formula boundaries and independent golden identities,
- test evidence and proof obligations,
- cross-discipline claim boundaries,
- red-team release hygiene.

It never changes engineering calculations or capability statuses.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
RELEASE = ROOT / "release"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DANGEROUS_CALLS = {
    "eval", "exec", "os.system", "subprocess.call", "subprocess.Popen",
    "pickle.loads", "yaml.load",
}
SECRET_ASSIGNMENT = re.compile(
    r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"]([^'\"]+)['\"]"
)
TEST_SECRET_ALLOW = {"test-secret", "release-test", "SENSITIVE"}
ADVANCED_BOUNDARIES = {
    "production_postgres_supabase": "FOUNDATION_ONLY",
    "oauth_rbac_mcp_security": "IMPLEMENTED",
    "release_deployment_provenance": "IMPLEMENTED",
    "plugin_backend_sync": "IMPLEMENTED",
    "network_studies": "FOUNDATION_ONLY",
    "grid_interconnection_studies": "FOUNDATION_ONLY",
    "structural": "FOUNDATION_ONLY",
    "direct_3d_shading": "IMPLEMENTED",
    "layout_3d_shading": "FOUNDATION_ONLY",
    "tracker_bifacial": "IMPLEMENTED",
    "scada_monitoring_architecture": "FOUNDATION_ONLY",
    "ot_cybersecurity_architecture": "FOUNDATION_ONLY",
    "ram_fmea_spares": "FOUNDATION_ONLY",
    "contract_guarantee_engineering": "FOUNDATION_ONLY",
    "bankability": "FOUNDATION_ONLY",
    "automatic_datasheet_ingestion": "NOT_IMPLEMENTED",
    "advanced_battery_degradation_lcos": "NOT_IMPLEMENTED",
    "dc_coupled_multiple_banks": "NOT_IMPLEMENTED",
    "microgrid_ems": "NOT_IMPLEMENTED",
    "advanced_weather_loss_models": "NOT_IMPLEMENTED",
    "reinforcement_learning_surrogates": "NOT_IMPLEMENTED",
}


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(path: Path) -> list[dict]:
    value = _json(path)
    if isinstance(value, list):
        return value
    for key in ("features", "items", "requirements"):
        if isinstance(value.get(key), list):
            return value[key]
    raise ValueError(f"No row list found in {path}")


def _source_files() -> list[Path]:
    return sorted(APP.rglob("*.py"))


def _module_name(path: Path) -> str:
    return ".".join(path.relative_to(ROOT).with_suffix("").parts)


def _import_cycles(files: list[Path]) -> list[list[str]]:
    modules = {_module_name(p): p for p in files}
    graph: dict[str, set[str]] = {m: set() for m in modules}
    for module, path in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        package = module.split(".")[:-1]
        for node in ast.walk(tree):
            target = None
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.level:
                    base = package[: len(package) - node.level + 1] if node.level > 1 else package
                    target = ".".join(base + node.module.split("."))
                else:
                    target = node.module
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in modules:
                        graph[module].add(alias.name)
            if target:
                for candidate in modules:
                    if candidate == target:
                        graph[module].add(candidate)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []
    counter = 0

    def visit(v: str):
        nonlocal counter
        index[v] = low[v] = counter
        counter += 1
        stack.append(v)
        on_stack.add(v)
        for w in graph[v]:
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            component = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                component.append(w)
                if w == v:
                    break
            if len(component) > 1:
                cycles.append(sorted(component))

    for module in graph:
        if module not in index:
            visit(module)
    return sorted(cycles)


def code_audit() -> dict:
    files = _source_files()
    dangerous = []
    hardcoded_secrets = []
    exact_body_hashes: dict[str, list[dict]] = defaultdict(list)
    long_functions = []
    parse_failures = []
    runtime_passes = []
    function_count = 0

    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="utf-8")
        for match in SECRET_ASSIGNMENT.finditer(source):
            if match.group(2) not in TEST_SECRET_ALLOW:
                hardcoded_secrets.append({"file": rel, "line": source[: match.start()].count("\n") + 1, "name": match.group(1)})
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError as exc:
            parse_failures.append({"file": rel, "line": exc.lineno, "error": str(exc)})
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                function_count += 1
                end = getattr(node, "end_lineno", node.lineno)
                length = end - node.lineno + 1
                if length >= 120:
                    long_functions.append({"file": rel, "function": node.name, "lines": length, "line": node.lineno})
                # Ignore Protocol-style ellipsis bodies; they are declarations, not duplicated implementations.
                protocol_stub = (
                    len(node.body) == 1
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and node.body[0].value.value is Ellipsis
                )
                if not protocol_stub:
                    body_dump = ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False)
                    digest = hashlib.sha256(body_dump.encode()).hexdigest()
                    exact_body_hashes[digest].append({"file": rel, "function": node.name, "line": node.lineno})
            elif isinstance(node, ast.Call):
                try:
                    name = ast.unparse(node.func)
                except Exception:
                    name = "<unparse-failed>"
                if name in DANGEROUS_CALLS or (name == "subprocess.run" and any(
                    kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                    for kw in node.keywords
                )):
                    dangerous.append({"file": rel, "line": node.lineno, "call": name})
            elif isinstance(node, ast.Pass):
                runtime_passes.append({"file": rel, "line": node.lineno})

    duplicates = [items for items in exact_body_hashes.values() if len(items) > 1]
    # A pass used only to continue a decode-fallback exception chain is acceptable.
    unexpected_passes = [p for p in runtime_passes if not (p["file"] == "app/services/pvsyst.py" and p["line"] == 23)]
    cycles = _import_cycles(files)
    blockers = parse_failures + dangerous + hardcoded_secrets + duplicates + cycles + unexpected_passes
    return {
        "status": "PASS" if not blockers else "FAIL",
        "python_files": len(files),
        "functions": function_count,
        "syntax_failures": parse_failures,
        "import_cycles": cycles,
        "dangerous_calls": dangerous,
        "hardcoded_secret_assignments": hardcoded_secrets,
        "exact_duplicate_implementation_groups": duplicates,
        "unexpected_pass_statements": unexpected_passes,
        "maintainability_observations": {
            "long_functions_ge_120_lines": long_functions,
            "note": "Long orchestration functions are maintainability debt, not correctness failures; feature freeze avoids risky cosmetic refactors.",
        },
    }


def _approx(actual: float, expected: float, tol: float = 1e-9) -> bool:
    return math.isclose(actual, expected, rel_tol=tol, abs_tol=tol)


def formula_audit() -> dict:
    # Imports are local on purpose: formula audit must execute the authoritative code.
    from app.platform.solar_physics import plane_of_array, cell_temperature_noct, dc_power_kw, inverter_ac_power_kw
    from app.services.pv_electrical import corrected
    from app.platform.analytics import loss_tree, energy_percentiles, UncertaintyInput, UncertaintyContributor
    from app.platform.models import LossInput, LossFactor

    checks = []

    def record(name: str, passed: bool, actual=None, expected=None, note=None):
        checks.append({"check": name, "status": "PASS" if passed else "FAIL", "actual": actual, "expected": expected, "note": note})

    poa = plane_of_array(
        ghi_w_m2=900.0, dni_w_m2=800.0, dhi_w_m2=100.0,
        solar_zenith_deg=0.0, solar_azimuth_deg=180.0,
        surface_tilt_deg=0.0, surface_azimuth_deg=180.0, albedo=0.2,
    )
    record("horizontal_overhead_sun_poa", _approx(poa["poa_total_w_m2"], 900.0), poa["poa_total_w_m2"], 900.0)
    temp = cell_temperature_noct(20.0, 800.0, 45.0)
    record("noct_identity", _approx(temp, 45.0), temp, 45.0)
    dc = dc_power_kw(100.0, 1000.0, 25.0, -0.004)
    record("dc_stc_identity", _approx(dc, 100.0), dc, 100.0)
    ac = inverter_ac_power_kw(100.0, 0.98, 90.0)
    record("inverter_efficiency_and_clipping", _approx(ac["ac_kw"], 90.0) and _approx(ac["clipping_kw"], 8.0), ac, {"ac_kw": 90.0, "clipping_kw": 8.0})
    voc = corrected(40.0, -0.3, "percent_per_c", 25.0, -10.0)
    record("temperature_corrected_voc", _approx(voc, 44.2), voc, 44.2)
    losses = loss_tree(LossInput(
        gross_energy_kwh=1000.0,
        basis="GROSS_BEFORE_LISTED_LOSSES",
        ordered_factors=[
            LossFactor(category="first", fraction=0.10, source="audit"),
            LossFactor(category="second", fraction=0.05, source="audit"),
        ],
    ))
    record("sequential_loss_waterfall", _approx(losses["net_energy_kwh"], 855.0), losses["net_energy_kwh"], 855.0,
           "1000*(1-0.10)*(1-0.05)")
    unc = energy_percentiles(UncertaintyInput(
        p50_energy_kwh=1000.0,
        contributors=[UncertaintyContributor(name="resource", standard_deviation_fraction=0.10, source="audit")],
        independent=True,
        distribution="NORMAL_ENERGY",
    ))
    ordered = unc["p90_energy_kwh"] < unc["p75_energy_kwh"] < unc["p50_energy_kwh"]
    record("exceedance_percentile_order", ordered,
           {k: unc[k] for k in ("p50_energy_kwh", "p75_energy_kwh", "p90_energy_kwh")}, "P90 < P75 < P50")

    mcp_tree = ast.parse((ROOT / "app/mcp_server.py").read_text(encoding="utf-8"))
    package_tree = ast.parse((ROOT / "app/platform/package.py").read_text(encoding="utf-8"))
    mcp_math_import = any(
        isinstance(n, ast.Import) and any(a.name in {"math", "numpy"} for a in n.names)
        or isinstance(n, ast.ImportFrom) and n.module in {"math", "numpy"}
        for n in ast.walk(mcp_tree)
    )
    package_math_import = any(
        isinstance(n, ast.Import) and any(a.name in {"math", "numpy"} for a in n.names)
        or isinstance(n, ast.ImportFrom) and n.module in {"math", "numpy"}
        for n in ast.walk(package_tree)
    )
    record("mcp_is_thin_adapter_no_math_engine", not mcp_math_import, mcp_math_import, False)
    record("engineering_package_no_math_engine", not package_math_import, package_math_import, False,
           "BOM/BOQ quantity aggregation is packaging, not an independent engineering solver.")

    return {
        "status": "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        "checks": checks,
        "authoritative_formula_modules": [
            "app/platform/solar_physics.py", "app/services/pv_electrical.py", "app/platform/simulation.py",
            "app/platform/analytics.py", "app/platform/bos.py", "app/services/bess.py",
            "app/services/pv_finance.py", "app/services/pv_yield.py", "app/platform/optimization.py",
        ],
        "boundary": "MCP/report/package consume or copy core results; bounded direct 3D shading and pvlib tracker/bifacial services are operational, while automated 3D layout plus advanced grid/structural domains remain outside the operational solver boundary.",
    }


def _latest_junit_report() -> Path | None:
    candidates = list((ROOT / "artifacts").glob("acceptance-test-results-*.xml"))
    legacy = RELEASE / "test-results.xml"
    if legacy.exists():
        candidates.append(legacy)
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime_ns)


def test_audit() -> dict:
    junit = _latest_junit_report()
    if junit is None:
        return {"status": "FAIL", "reason": "No acceptance JUnit report is available; run full pytest before final audit"}
    tree = ET.parse(junit)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    counts = Counter()
    executed = set()
    for suite in suites:
        for case in suite.findall(".//testcase"):
            counts["tests"] += 1
            if case.find("failure") is not None:
                counts["failures"] += 1
            elif case.find("error") is not None:
                counts["errors"] += 1
            elif case.find("skipped") is not None:
                counts["skipped"] += 1
            else:
                counts["passed"] += 1
            classname = case.attrib.get("classname", "")
            if classname.startswith("tests."):
                executed.add(classname.replace(".", "/") + ".py")
    features = _rows(RELEASE / "feature-matrix.json")
    missing_test_files = []
    implemented_without_declared_tests = []
    declared_but_not_executed = []
    for feature in features:
        tests = feature.get("tests") or []
        if feature.get("status") == "IMPLEMENTED" and not tests:
            implemented_without_declared_tests.append(feature.get("feature"))
        for test in tests:
            if not (ROOT / test).exists():
                missing_test_files.append({"feature": feature.get("feature"), "test": test})
            # File-level proof: at least one testcase from the declared module appeared in JUnit.
            if test.startswith("tests/") and test not in executed:
                declared_but_not_executed.append({"feature": feature.get("feature"), "test": test})
    proof = _json(RELEASE / "implementation-proof.json")
    incomplete_proof = [
        row.get("feature") for row in proof.get("features", [])
        if row.get("status") == "IMPLEMENTED" and row.get("proof_complete_for_implemented") is not True
    ]
    blockers = []
    if counts["failures"] or counts["errors"] or counts["skipped"]:
        blockers.append("JUnit contains failed/error/skipped tests")
    blockers.extend(missing_test_files)
    blockers.extend(implemented_without_declared_tests)
    blockers.extend(declared_but_not_executed)
    blockers.extend(incomplete_proof)
    return {
        "status": "PASS" if not blockers else "FAIL",
        "junit": {**dict(counts), "source": junit.relative_to(ROOT).as_posix()},
        "declared_test_files_seen_in_junit": sorted(executed),
        "missing_test_files": missing_test_files,
        "implemented_without_declared_tests": implemented_without_declared_tests,
        "declared_but_not_executed": declared_but_not_executed,
        "implemented_with_incomplete_proof": incomplete_proof,
    }


def cross_discipline_audit() -> dict:
    features = _rows(RELEASE / "feature-matrix.json")
    by_name = {row["feature"]: row for row in features}
    checks = []
    for name, expected in ADVANCED_BOUNDARIES.items():
        actual = by_name.get(name, {}).get("status")
        checks.append({"check": name, "status": "PASS" if actual == expected else "FAIL", "actual": actual, "expected": expected})

    master = _rows(RELEASE / "master-engineering-matrix.json")
    professional = _rows(RELEASE / "professional-maturity-matrix.json")
    master_ids = sorted(int(row["requirement_id"]) for row in master)
    professional_ids = sorted(int(row["requirement_id"]) for row in professional)
    checks.append({"check": "master_145_exact", "status": "PASS" if master_ids == list(range(1, 146)) else "FAIL",
                   "actual_count": len(master_ids), "expected_count": 145})
    checks.append({"check": "professional_256_exact", "status": "PASS" if professional_ids == list(range(1, 257)) else "FAIL",
                   "actual_count": len(professional_ids), "expected_count": 256})

    requested_feature_boundaries = {
        "professional_engineering_governance": "IMPLEMENTED",
        "independent_engineering_verification": "IMPLEMENTED",
        "requirements_interface_change_control": "IMPLEMENTED",
        "quality_construction_commissioning_workflows": "IMPLEMENTED",
        "configuration_baseline_management": "IMPLEMENTED",
        "model_validation_registry": "IMPLEMENTED",
        "project_controls_deliverables": "IMPLEMENTED",
        "lifecycle_tco": "IMPLEMENTED",
        "energy_uncertainty_correlated": "IMPLEMENTED",
        "energy_meter_reconciliation": "IMPLEMENTED",
        "portfolio_kpi_benchmarking": "IMPLEMENTED",
        "engineering_document_asset_lifecycle": "IMPLEMENTED",
    }
    for name, expected in requested_feature_boundaries.items():
        actual = by_name.get(name, {}).get("status")
        checks.append({"check": name, "status": "PASS" if actual == expected else "FAIL", "actual": actual, "expected": expected})

    statuses = Counter(row.get("status") for row in features)
    return {
        "status": "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
        "feature_counts": dict(statuses),
        "catalog_counts": {"master": len(master), "professional": len(professional), "total": len(master) + len(professional)},
        "checks": checks,
        "principle": "Workflow/data-control implementations do not imply external engineering approval or unavailable solvers.",
    }


def red_team_audit() -> dict:
    issues = []
    forbidden_tree_parts = {".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    present_forbidden = []
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if any(part in forbidden_tree_parts or part.startswith(".venv") for part in rel.parts):
            present_forbidden.append(rel.as_posix())
    # Work tree may legitimately contain __pycache__ after tests. Packaging script must exclude it.
    package_exclusions_ok = "EXCLUDED_PARTS" in (ROOT / "scripts/package_release.py").read_text(encoding="utf-8")

    donor_imports = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8")
        if "_upgrade_candidates" in text or "donor" in text.lower() and "donor" in path.name.lower():
            donor_imports.append(path.relative_to(ROOT).as_posix())

    tool_text = (ROOT / "app/mcp_server.py").read_text(encoding="utf-8")
    forbidden_control_terms = [term for term in ("set_inverter", "write_register", "plant_control", "open_breaker", "close_breaker") if term in tool_text]
    env_text = (ROOT / ".env.example").read_text(encoding="utf-8")
    real_env_secret = []
    for line_no, line in enumerate(env_text.splitlines(), 1):
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if any(token in key.upper() for token in ("TOKEN", "SECRET", "KEY", "PASSWORD")) and value.strip() not in {"", "change-me", "example", "your-value-here"}:
            real_env_secret.append({"line": line_no, "key": key})

    if donor_imports:
        issues.append({"issue": "runtime donor reference", "files": donor_imports})
    if forbidden_control_terms:
        issues.append({"issue": "unexpected plant-control surface", "terms": forbidden_control_terms})
    if real_env_secret:
        issues.append({"issue": "credential material in .env.example", "entries": real_env_secret})
    if not package_exclusions_ok:
        issues.append({"issue": "package script exclusions not detected"})

    # Primary evidence is the professional audit; no guessed PASS from stale acceptance fields.
    prof = _json(RELEASE / "professional-audit.json")
    prof_checks = {row["check"]: row["status"] for row in prof.get("findings", [])}
    if prof_checks.get("mcp_surface_frozen") != "PASS":
        issues.append({"issue": "MCP surface freeze not proven"})
    if prof_checks.get("secret_material_scan") != "PASS":
        issues.append({"issue": "professional secret scan not proven"})

    return {
        "status": "PASS" if not issues else "FAIL",
        "issues": issues,
        "observations": {
            "worktree_transient_forbidden_paths_count": len(present_forbidden),
            "package_script_excludes_transient_paths": package_exclusions_ok,
            "runtime_donor_references": donor_imports,
            "plant_control_terms": forbidden_control_terms,
            "env_example_secret_entries": real_env_secret,
            "security_regression_evidence": "artifacts/acceptance-test-results-*.xml + tests/test_oauth_rbac.py + tests/test_security_policy_matrix.py + tests/test_platform_security.py + tests/test_deployment.py",
        },
        "limitations": [
            "This is a source/release red-team pass, not a penetration test of a deployed plant network.",
            "Live provider credentials and live Render/container validation are outside this local package audit.",
        ],
    }


def render_markdown(report: dict) -> str:
    lines = [
        f"# Vida PVSolar Final Audit ({report['software_version']})",
        "",
        f"Overall status: **{report['status']}**",
        "",
        "> Feature freeze is active. These audits verify the release candidate; they do not add engineering scope.",
        "",
    ]
    titles = {
        "code_audit": "Code Audit",
        "formula_audit": "Formula Audit",
        "test_audit": "Test Audit",
        "cross_discipline_audit": "Cross-discipline Audit",
        "red_team_audit": "Red-Team Release Audit",
    }
    for key, title in titles.items():
        section = report[key]
        lines += [f"## {title}", "", f"Status: **{section['status']}**", ""]
        if key == "code_audit":
            lines += [f"- Python files: {section['python_files']}", f"- Functions: {section['functions']}",
                      f"- Import cycles: {len(section['import_cycles'])}", f"- Dangerous calls: {len(section['dangerous_calls'])}",
                      f"- Hardcoded runtime secrets: {len(section['hardcoded_secret_assignments'])}",
                      f"- Exact duplicate implementation groups: {len(section['exact_duplicate_implementation_groups'])}", ""]
            longs = section["maintainability_observations"]["long_functions_ge_120_lines"]
            if longs:
                lines.append("Maintainability debt (non-blocking):")
                for item in longs:
                    lines.append(f"- `{item['file']}::{item['function']}` = {item['lines']} lines")
                lines.append("")
        elif key == "formula_audit":
            lines.append("Independent golden identities:")
            for c in section["checks"]:
                lines.append(f"- {c['check']}: **{c['status']}**")
            lines += ["", "Bounded direct 3D shading and pvlib tracker/bifacial services are operational; automated 3D layout plus advanced grid/structural domains remain outside the operational solver boundary.", ""]
        elif key == "test_audit":
            j = section.get("junit", {})
            lines += [f"- JUnit tests: {j.get('tests', 0)}", f"- Passed: {j.get('passed', 0)}",
                      f"- Failures: {j.get('failures', 0)}", f"- Errors: {j.get('errors', 0)}", f"- Skipped: {j.get('skipped', 0)}",
                      f"- Missing declared test files: {len(section.get('missing_test_files', []))}",
                      f"- IMPLEMENTED features without complete proof: {len(section.get('implemented_with_incomplete_proof', []))}", ""]
        elif key == "cross_discipline_audit":
            lines += [f"- Feature registry: {section['feature_counts']}",
                      f"- Master engineering requirements: {section['catalog_counts']['master']}/145",
                      f"- Professional maturity requirements: {section['catalog_counts']['professional']}/256",
                      f"- Total catalog: {section['catalog_counts']['total']}/401", ""]
            for c in section["checks"]:
                lines.append(f"- {c['check']}: **{c['status']}**")
            lines.append("")
        else:
            lines += [f"- Issues: {len(section['issues'])}",
                      f"- Runtime donor references: {len(section['observations']['runtime_donor_references'])}",
                      f"- Unexpected plant-control terms: {len(section['observations']['plant_control_terms'])}",
                      f"- Secrets in `.env.example`: {len(section['observations']['env_example_secret_entries'])}", ""]
    lines += [
        "## Residual release boundaries",
        "",
        "- `pip check`/fresh dependency installation remains an environment gate when the execution environment cannot install the declared pinned dependencies cleanly.",
        "- Docker/container validation remains `NOT_EXECUTED` where Docker CLI/daemon is unavailable.",
        "- No Git push, Render deploy, production plugin mutation, credential change, or final `1.1.0` promotion is performed by this audit.",
        "",
    ]
    return "\n".join(lines)


def run(write: bool = True) -> dict:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    report = {
        "software_version": version,
        "principle": "Every IMPLEMENTED capability carries a burden of proof.",
        "feature_freeze": True,
        "code_audit": code_audit(),
        "formula_audit": formula_audit(),
        "test_audit": test_audit(),
        "cross_discipline_audit": cross_discipline_audit(),
        "red_team_audit": red_team_audit(),
    }
    report["status"] = "PASS" if all(report[k]["status"] == "PASS" for k in (
        "code_audit", "formula_audit", "test_audit", "cross_discipline_audit", "red_team_audit"
    )) else "FAIL"
    if write:
        RELEASE.mkdir(exist_ok=True)
        (RELEASE / "FINAL_AUDIT.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (RELEASE / "FINAL_AUDIT.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Run audits without writing release files")
    args = parser.parse_args()
    report = run(write=not args.check)
    print(json.dumps({
        "software_version": report["software_version"],
        "status": report["status"],
        "audits": {k: report[k]["status"] for k in (
            "code_audit", "formula_audit", "test_audit", "cross_discipline_audit", "red_team_audit"
        )},
    }, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
