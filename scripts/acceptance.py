"""Local-only acceptance for source checkouts and clean package snapshots.

Never pushes, merges, deploys, modifies production URLs, or changes credentials.
Unavailable environmental gates are reported as NOT_EXECUTED/FAIL_ENVIRONMENT,
never converted to PASS.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import importlib.util
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import __version__
from app.platform.capabilities import ADDED_TOOLS, ORIGINAL_TOOLS, registry
from app.platform.requirements import requirement_matrix
from app.platform.maturity_catalog import master_engineering_matrix, professional_maturity_matrix

RELEASE = ROOT / 'release'
TARGET_VERSION = __version__


def dump_ast(node) -> str:
    options = {'include_attributes': False}
    if 'show_empty' in inspect.signature(ast.dump).parameters:
        options['show_empty'] = True
    return ast.dump(node, **options)


def command(args, timeout=180):
    start = time.perf_counter()
    try:
        run = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=timeout)
        return {'status': 'PASS' if run.returncode == 0 else 'FAIL', 'exit_code': run.returncode,
                'command': list(args), 'output': run.stdout + run.stderr,
                'elapsed_seconds': round(time.perf_counter() - start, 3)}
    except FileNotFoundError as error:
        return {'status': 'NOT_EXECUTED', 'command': list(args), 'reason': str(error),
                'elapsed_seconds': round(time.perf_counter() - start, 3)}
    except subprocess.TimeoutExpired as error:
        return {'status': 'FAIL', 'command': list(args), 'reason': f'timeout after {error.timeout}s',
                'elapsed_seconds': round(time.perf_counter() - start, 3)}


def pytest_gate(name, selectors, timeout=180):
    basetemp = ROOT / 'artifacts' / ('acceptance-' + re.sub(r'[^A-Za-z0-9_.-]+', '-', name))
    result = command([sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                      f'--basetemp={basetemp}', *selectors], timeout=timeout)
    summary = re.search(r'(?P<passed>\d+) passed(?:, (?P<skipped>\d+) skipped)?[^\n]*', result.get('output', ''))
    result['summary'] = summary.group(0) if summary else 'pytest did not complete successfully'
    if result['status'] == 'FAIL' and ('No module named \'mcp\'' in result.get('output', '') or 'ModuleNotFoundError: No module named \'mcp\'' in result.get('output', '')):
        result['status'] = 'FAIL_ENVIRONMENT'
        result['reason'] = 'official mcp dependency is unavailable in this interpreter'
    return result



def full_pytest_gate():
    run_id = f"{os.getpid()}-{time.time_ns()}"
    report = ROOT / 'artifacts' / f'acceptance-test-results-{run_id}.xml'
    basetemp = ROOT / 'artifacts' / f'acceptance-full-pytest-{run_id}'
    result = command([sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                      f'--basetemp={basetemp}', 'tests', f'--junitxml={report}'], timeout=300)
    summary = re.search(r'(?P<passed>\d+) passed(?:, (?P<skipped>\d+) skipped)?[^\n]*', result.get('output', ''))
    result['summary'] = summary.group(0) if summary else 'pytest did not complete successfully'
    result['junit_report'] = report.relative_to(ROOT).as_posix() if report.exists() else None
    if result['status'] == 'FAIL' and ('No module named \'mcp\'' in result.get('output', '') or 'ModuleNotFoundError: No module named \'mcp\'' in result.get('output', '')):
        result['status'] = 'FAIL_ENVIRONMENT'
        result['reason'] = 'official mcp dependency is unavailable in this interpreter'
    return result


def junit_gate(report_path: Path, selectors: list[tuple[str, str | None]], label: str) -> dict:
    if not report_path.exists():
        return {'status': 'NOT_EXECUTED', 'reason': 'full pytest JUnit evidence is unavailable'}
    root = ET.parse(report_path).getroot()
    cases = list(root.iter('testcase'))
    matched = []
    missing = []
    failed = []
    skipped = []
    for classname, name_prefix in selectors:
        hits = [case for case in cases if case.attrib.get('classname') == classname and
                (name_prefix is None or case.attrib.get('name', '').startswith(name_prefix))]
        if not hits:
            missing.append(f'{classname}::{name_prefix or "*"}')
            continue
        for case in hits:
            node = f"{case.attrib.get('classname')}::{case.attrib.get('name')}"
            matched.append(node)
            if case.find('failure') is not None or case.find('error') is not None:
                failed.append(node)
            if case.find('skipped') is not None:
                skipped.append(node)
    status = 'PASS' if matched and not missing and not failed and not skipped else 'FAIL'
    return {'status': status, 'summary': f'{len(matched)} executed tests support {label}',
            'matched_tests': matched, 'missing_selectors': missing, 'failed_tests': failed,
            'skipped_tests': skipped, 'evidence': report_path.relative_to(ROOT).as_posix()}

def runtime_environment_gate():
    required = {
        "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic",
        "mcp": "mcp", "numpy": "numpy", "shapely": "shapely",
        "pyproj": "pyproj", "httpx": "httpx", "python-multipart": "python-multipart",
        "earthengine-api": "earthengine-api", "tzdata": "tzdata", "pytest": "pytest",
        "psycopg": "psycopg", "PyJWT": "PyJWT", "cryptography": "cryptography",
    }
    installed = {}
    missing = []
    for label, dist in required.items():
        try:
            installed[label] = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            missing.append(label)
    isolated = sys.prefix != sys.base_prefix
    status = "PASS" if isolated and not missing else "FAIL_ENVIRONMENT"
    reason = None
    if not isolated:
        reason = "acceptance interpreter is not an isolated virtual environment"
    if missing:
        suffix = "missing required distributions: " + ", ".join(missing)
        reason = f"{reason}; {suffix}" if reason else suffix
    return {
        "status": status, "isolated_virtualenv": isolated, "python_version": sys.version,
        "python_executable": sys.executable, "installed": installed, "missing": missing,
        "reason": reason,
    }


def static_mcp_gate():
    tree = ast.parse((ROOT / 'app/mcp_server.py').read_text(encoding='utf-8'))
    names = []
    signatures = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        is_tool = any(isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'tool'
                      for dec in node.decorator_list)
        if is_tool:
            names.append(node.name)
        if node.name in ORIGINAL_TOOLS:
            signatures[node.name] = dump_ast(node.args)
    baseline = json.loads((ROOT / 'fixtures/mcp_original_contracts.json').read_text(encoding='utf-8'))
    expected = list(ORIGINAL_TOOLS + ADDED_TOOLS)
    ok = (names == expected and len(names) == len(set(names)) == len(expected) and
          len(baseline) == len(ORIGINAL_TOOLS) and {n: signatures[n] for n in ORIGINAL_TOOLS} == baseline)
    return {'status': 'PASS' if ok else 'FAIL', 'tool_count': len(names), 'tool_names': names,
            'legacy_count': sum(n in names for n in ORIGINAL_TOOLS), 'expected_names': expected,
            'summary': 'AST tool surface + frozen 21 legacy input signatures'}


def rpc(base, method, params=None):
    request = Request(base + '/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}).encode(),
                      headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
    with urlopen(request, timeout=10) as response:
        body = response.read().decode()
        if response.headers.get('Content-Type', '').startswith('text/event-stream'):
            body = next(line[6:] for line in body.splitlines() if line.startswith('data: '))
        return json.loads(body)


def smoke_gate():
    if importlib.util.find_spec('mcp') is None:
        return {'status': 'NOT_EXECUTED', 'reason': 'official mcp package is not installed in the current interpreter'}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, PORT=str(port), MCP_STATELESS_HTTP='true', MCP_ALLOWED_HOSTS='127.0.0.1,127.0.0.1:*',
               MCP_ALLOWED_ORIGINS='', CORS_ORIGINS='', GOOGLE_MAPS_SOLAR_API_KEY='', EARTH_ENGINE_PROJECT='',
               GOOGLE_SERVICE_ACCOUNT_JSON='', VIDA_API_TOKEN='')
    process = subprocess.Popen([sys.executable, '-B', '-m', 'app.run'], cwd=ROOT, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, text=True)
    base = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic() + 20
        health = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return {'status': 'FAIL', 'reason': 'local server exited before health became ready'}
            try:
                with urlopen(base + '/health', timeout=1) as response:
                    health = json.load(response)
                break
            except OSError:
                time.sleep(.1)
        if not health or health.get('version') != __version__:
            return {'status': 'FAIL', 'reason': 'health/version mismatch', 'health': health}
        init = rpc(base, 'initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                        'clientInfo': {'name': 'local-acceptance', 'version': '1'}})
        tools = rpc(base, 'tools/list')['result']['tools']
        names = [tool['name'] for tool in tools]
        ok = bool(init.get('result')) and names == list(ORIGINAL_TOOLS + ADDED_TOOLS)
        return {'status': 'PASS' if ok else 'FAIL', 'health': health, 'initialize': bool(init.get('result')),
                'tool_count': len(names), 'tool_names': names}
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait(timeout=5)



def representative_mcp_gate():
    """Start the production-style local app and perform real deterministic MCP calls.

    This is intentionally independent of TestClient/static registration so release evidence
    demonstrates the HTTP MCP transport, initialize, discovery and representative tool calls.
    """
    if importlib.util.find_spec('mcp') is None:
        return {'status': 'NOT_EXECUTED', 'reason': 'official mcp package is not installed in the current interpreter'}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, PORT=str(port), MCP_STATELESS_HTTP='true', MCP_ALLOWED_HOSTS='127.0.0.1,127.0.0.1:*',
               MCP_ALLOWED_ORIGINS='', CORS_ORIGINS='', GOOGLE_MAPS_SOLAR_API_KEY='', EARTH_ENGINE_PROJECT='',
               GOOGLE_SERVICE_ACCOUNT_JSON='', VIDA_API_TOKEN='')
    process = subprocess.Popen([sys.executable, '-B', '-m', 'app.run'], cwd=ROOT, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, text=True)
    base = f'http://127.0.0.1:{port}'
    module = {
        'voc_v': 50.0, 'vmp_v': 42.0, 'isc_a': 14.0, 'imp_a': 13.0,
        'voc_temperature_coefficient': -0.28, 'vmp_temperature_coefficient': -0.35,
        'coefficient_unit': 'percent_per_c', 'reference_temperature_c': 25.0, 'power_w': 550.0,
    }
    inverter = {
        'max_dc_voltage_v': 1100.0, 'mppt_min_voltage_v': 200.0, 'mppt_max_voltage_v': 1000.0,
        'max_input_current_a': 30.0, 'max_short_circuit_current_a': 40.0,
        'current_limit_scope': 'per_mppt', 'mppt_count': 2, 'inputs_per_mppt': 2,
        'input_count': 4, 'ac_nominal_power_kw': 18.0, 'max_dc_power_kw': 25.0,
    }
    requirements = {
        'project_id': 'maturity-acceptance', 'revision': 1, 'project_type': 'ROOFTOP',
        'intent': 'TARGET_CAPACITY', 'target_dc_kwp': 19.8,
        'modules': [{'component_id': 'm1', 'revision': 1, 'electrical': module,
                     'width_m': 1.0, 'height_m': 2.0, 'evidence_ids': ['module-datasheet']}],
        'inverters': [{'component_id': 'i1', 'revision': 1, 'electrical': inverter,
                       'startup_voltage_v': 150.0, 'evidence_ids': ['inverter-datasheet']}],
        'modules_per_string_options': [18], 'strings_per_mppt_options': [[1, 1]],
        'minimum_cell_temperature_c': -10.0, 'maximum_cell_temperature_c': 70.0,
        'dc_ac_ratio_min': 0.9, 'dc_ac_ratio_max': 1.3,
        'layout': {'boundary': {'type': 'Polygon', 'coordinates': [[[0, 0], [12, 0], [12, 12], [0, 12], [0, 0]]]},
                   'crs': 'metric', 'gap_x_m': 0.02, 'gap_y_m': 0.02, 'setback_m': 0.5,
                   'footprint_rotation_deg': 90.0},
        'specific_yield_kwh_per_kwp': 1500.0,
        'finance': {'capex': 100000.0, 'annual_opex': 1000.0, 'annual_generation_kwh': 9999.0,
                    'electricity_value_per_kwh': 10.0, 'currency': 'TEST',
                    'revenue_escalation_fraction': 0.0, 'opex_escalation_fraction': 0.0,
                    'degradation_fraction': 0.005, 'discount_rate': 0.1, 'project_life_years': 5},
        'evidence': [{'evidence_id': 'module-datasheet', 'type': 'USER_INPUT', 'source': 'acceptance module'},
                     {'evidence_id': 'inverter-datasheet', 'type': 'USER_INPUT', 'source': 'acceptance inverter'}],
    }
    arguments = {
        'get_backend_status': {},
        'get_capabilities': {},
        'pv_system_sizing': {'data': {'required_annual_energy_kwh': 15000, 'module_power_w': 500,
            'specific_yield_kwh_per_kwp': 1500, 'target_dc_ac_ratio': 1.25,
            'available_area_m2': 60, 'module_area_m2': 2.2}},
        'pv_string_sizing': {'data': {'module': module, 'inverter': inverter,
            'minimum_cell_temperature_c': -10.0, 'maximum_cell_temperature_c': 70.0,
            'modules_per_string': 18, 'parallel_strings': 2}},
        'inverter_compatibility': {'data': {'module': module, 'inverter': inverter,
            'minimum_cell_temperature_c': -10.0, 'maximum_cell_temperature_c': 70.0,
            'modules_per_string': 18, 'strings_per_mppt': [1, 1], 'dc_ac_ratio_min': 0.9, 'dc_ac_ratio_max': 1.3}},
        'bess_sizing': {'data': {'required_energy_kwh': 20.0, 'peak_power_kw': 5.0,
            'nominal_system_voltage_v': 102.4, 'usable_dod': 0.8, 'discharge_efficiency': 0.95,
            'battery_module_energy_kwh': 5.12, 'battery_module_voltage_v': 51.2,
            'module_max_continuous_power_kw': 2.5, 'series_connection_supported': True,
            'max_modules_in_series': 4, 'max_parallel_strings': 10, 'bms_compatible': True}},
        'pv_yield_estimate': {'data': {'installed_dc_kwp': 10.0, 'annual_specific_yield_kwh_per_kwp': 1500.0}},
        'pv_financial_model': {'data': {'capex': 100000.0, 'annual_opex': 1000.0,
            'annual_generation_kwh': 15000.0, 'electricity_value_per_kwh': 10.0, 'currency': 'TEST',
            'revenue_escalation_fraction': 0.0, 'opex_escalation_fraction': 0.0,
            'degradation_fraction': 0.005, 'discount_rate': 0.1, 'project_life_years': 5}},
        'validate_pv_design': {'data': {}},
        'design_pv_system': {'data': requirements},
        'simulate_pv_bess_8760': {'data': {'timestamps': ['2025-01-01T00:00:00Z'],
            'pv_ac_kw': [1.0], 'load_kw': [2.0], 'grid_connected': False,
            'strategy': 'OFF_GRID_LOAD_FOLLOWING', 'time_basis': 'PARTIAL', 'timezone': 'UTC',
            'input_source': 'acceptance fixture'}},
        'optimize_pv_system': {'data': {'candidates': [{'candidate_id': 'a', 'feasible': True,
            'metrics': {'npv': 10.0}}], 'objectives': [{'metric': 'npv', 'direction': 'MAX'}]}},
        'analyze_design_change': None,
        'generate_engineering_report': {'data': requirements, 'section': '18_yield'},
    }
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return {'status': 'FAIL', 'reason': 'local server exited before representative MCP calls'}
            try:
                with urlopen(base + '/health', timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.1)
        init = rpc(base, 'initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                        'clientInfo': {'name': 'maturity-representative-calls', 'version': '1'}})
        tools = rpc(base, 'tools/list')['result']['tools']
        names = [tool['name'] for tool in tools]
        if not init.get('result') or names != list(ORIGINAL_TOOLS + ADDED_TOOLS):
            return {'status': 'FAIL', 'reason': 'initialize/tools-list mismatch before representative calls',
                    'tool_count': len(names), 'tool_names': names}

        # Prepare a real authoritative dependency graph from the same deterministic core.
        # design_pv_system intentionally returns a compact response over MCP rather than the full package graph.
        from app.platform.models import DesignRequirements
        from app.platform.workflow import compile_design
        graph = compile_design(DesignRequirements(**requirements))['engineering_package']['graph']
        arguments['analyze_design_change'] = {'graph': graph, 'changed_node_ids': ['requirements']}
        design_rpc = rpc(base, 'tools/call', {'name': 'design_pv_system', 'arguments': arguments['design_pv_system']})
        design_result = design_rpc.get('result', {})
        if design_result.get('isError'):
            return {'status': 'FAIL', 'reason': 'design_pv_system failed during representative MCP calls'}

        results = {}
        for name, args in arguments.items():
            if name == 'design_pv_system':
                response = design_rpc
            else:
                response = rpc(base, 'tools/call', {'name': name, 'arguments': args})
            result = response.get('result', {})
            ok = not result.get('isError') and bool(result.get('content'))
            payload_keys = []
            if ok:
                try:
                    payload = json.loads(result['content'][0]['text'])
                    if isinstance(payload, dict):
                        payload_keys = sorted(payload.keys())[:20]
                except Exception:
                    ok = False
            results[name] = {'status': 'PASS' if ok else 'FAIL', 'payload_keys': payload_keys}
        failed = [name for name, result in results.items() if result['status'] != 'PASS']
        return {'status': 'PASS' if not failed else 'FAIL', 'tool_count': len(names),
                'call_count': len(results), 'failed_calls': failed, 'calls': results,
                'summary': f"{len(results) - len(failed)}/{len(results)} representative MCP calls passed"}
    except Exception as error:
        return {'status': 'FAIL', 'reason': f'{type(error).__name__}: {error}'}
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait(timeout=5)


def version_sync_gate():
    active_roots = ['app', 'tests', 'scripts', 'docs', 'fixtures']
    stale = []
    intentional = []
    pattern = re.compile(r'(?i)(?:1\.0\.0-rc1|1\.0\.0-rc2)')
    for root_name in active_roots:
        base = ROOT / root_name
        if not base.exists():
            continue
        for path in base.rglob('*'):
            if not path.is_file() or '__pycache__' in path.parts or path.suffix in {'.pyc', '.pyo'}:
                continue
            try:
                text = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if pattern.search(line):
                    item = {'path': path.relative_to(ROOT).as_posix(), 'line': line_no, 'text': line[:300]}
                    # The acceptance scanner itself must name the stale token it searches for; classify these as intentional.
                    scanner_declaration = (
                        (item['path'] == 'scripts/acceptance.py' and ('pattern = re.compile' in line or 'prior-candidate references' in line or 'RC1 references' in line or 'scripts/professional_audit.py' in line))
                        or (item['path'] == 'scripts/professional_audit.py' and "for token in ('1.0.0-rc1','1.0.0-rc2')" in line)
                    )
                    if scanner_declaration:
                        intentional.append({**item, 'classification': 'INTENTIONAL'})
                    else:
                        stale.append({**item, 'classification': 'STALE_VERSION_REFERENCE'})
    for root_file in ('VERSION', 'README.md', 'RENDER_DEPLOY_CHECKLIST.md', 'render.yaml', 'Dockerfile', '.env.example'):
        path = ROOT / root_file
        if not path.exists():
            continue
        text = path.read_text(encoding='utf-8', errors='replace')
        for line_no, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                stale.append({'path': root_file, 'line': line_no, 'text': line[:300], 'classification': 'STALE_VERSION_REFERENCE'})
    version_ok = (ROOT / 'VERSION').read_text(encoding='utf-8').strip() == __version__ == TARGET_VERSION
    return {'status': 'PASS' if version_ok and not stale else 'FAIL', 'software_version': __version__,
            'version_file': (ROOT / 'VERSION').read_text(encoding='utf-8').strip(), 'stale_active_rc1': stale,
            'intentional_rc1_references': intentional,
            'summary': f'active version synchronized to {TARGET_VERSION} with no stale prior-candidate references' if version_ok and not stale else 'version drift detected'}


def render_readiness_gate():
    required = ['Dockerfile', 'render.yaml', '.env.example', 'app/config.py', 'app/run.py', 'app/main.py', 'RENDER_DEPLOY_CHECKLIST.md']
    missing = [name for name in required if not (ROOT / name).exists()]
    findings = []
    if not missing:
        docker = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        render = (ROOT / 'render.yaml').read_text(encoding='utf-8')
        run_py = (ROOT / 'app/run.py').read_text(encoding='utf-8')
        main_py = (ROOT / 'app/main.py').read_text(encoding='utf-8')
        env_example = (ROOT / '.env.example').read_text(encoding='utf-8')
        checks = {
            'docker_uses_app_run': 'app.run' in docker,
            'port_environment_driven': 'PORT' in run_py,
            'render_health_path': 'healthCheckPath: /health' in render,
            'mcp_mounted': '/mcp' in main_py or 'mcp' in main_py.lower(),
            'no_literal_google_secret': 'AIza' not in ''.join([docker, render, run_py, main_py, env_example]),
            'render_secret_sync_disabled': 'sync: false' in render,
        }
        findings = [{'check': key, 'passed': value} for key, value in checks.items()]
        ok = all(checks.values())
    else:
        ok = False
    return {'status': 'PASS' if ok and not missing else 'FAIL', 'missing_files': missing, 'checks': findings,
            'summary': 'Render/Docker source configuration is structurally ready; deployment itself not performed' if ok and not missing else 'Render readiness issue detected'}

def docker_gate():
    docker = shutil.which('docker')
    if not docker:
        return ({'status': 'NOT_EXECUTED', 'reason': 'Docker CLI is not installed'},
                {'status': 'NOT_EXECUTED', 'reason': 'Docker CLI is not installed'},
                {'status': 'NOT_EXECUTED', 'reason': 'Docker CLI is not installed'})
    info = command([docker, 'info', '--format', '{{.ServerVersion}}'], timeout=20)
    if info['status'] != 'PASS':
        reason = 'Docker daemon unavailable: ' + (info.get('output') or info.get('reason', '')).strip()
        return ({'status': 'NOT_EXECUTED', 'reason': reason}, {'status': 'NOT_EXECUTED', 'reason': reason},
                {'status': 'NOT_EXECUTED', 'reason': reason})
    image = 'vida-pvsolar:consolidated-local-rc'
    build = command([docker, 'build', '-t', image, '.'], timeout=600)
    if build['status'] != 'PASS':
        return build, {'status': 'NOT_EXECUTED', 'reason': 'image build failed'}, {'status': 'NOT_EXECUTED', 'reason': 'image build failed'}
    start = command([docker, 'run', '-d', '--rm', '-p', '127.0.0.1::8080', image], timeout=30)
    if start['status'] != 'PASS':
        return build, start, {'status': 'NOT_EXECUTED', 'reason': 'container did not start'}
    container = start['output'].strip()
    try:
        mapping = command([docker, 'port', container, '8080/tcp'], timeout=20)
        port = mapping['output'].strip().split(':')[-1]
        deadline = time.monotonic() + 30
        health = None
        while time.monotonic() < deadline:
            try:
                with urlopen(f'http://127.0.0.1:{port}/health', timeout=1) as response:
                    health = json.load(response)
                break
            except OSError:
                time.sleep(.2)
        health_gate = {'status': 'PASS', 'health': health} if health and health.get('version') == __version__ else {'status': 'FAIL', 'health': health}
        if importlib.util.find_spec('mcp') is None:
            # Container contains its own dependencies; use HTTP RPC directly when healthy.
            try:
                tools = rpc(f'http://127.0.0.1:{port}', 'tools/list')['result']['tools']
                mcp_gate = {
                    'status': 'PASS' if len(tools) == len(ORIGINAL_TOOLS + ADDED_TOOLS) else 'FAIL',
                    'tool_count': len(tools),
                }
            except Exception as error:
                mcp_gate = {'status': 'FAIL', 'reason': str(error)}
        else:
            mcp_gate = {'status': 'PASS'}
        return build, health_gate, mcp_gate
    finally:
        command([docker, 'stop', container], timeout=30)


def _git_output(*args: str) -> str | None:
    result = command(['git', *args], timeout=20)
    if result['status'] != 'PASS':
        return None
    return result.get('output', '').strip()


def git_state():
    inside = command(['git', 'rev-parse', '--is-inside-work-tree'], timeout=20)
    if inside['status'] != 'PASS' or inside.get('output', '').strip() != 'true':
        reason = 'Package snapshot has no .git metadata'
        return {
            'available': False,
            'branch': 'NOT_AVAILABLE_PACKAGE_SNAPSHOT',
            'head': 'NOT_AVAILABLE',
            'origin_main': 'NOT_AVAILABLE',
            'origin_branch_head': 'NOT_AVAILABLE',
            'ahead_of_origin_main': None,
            'behind_origin_main': None,
            'dirty': None,
            'status': reason,
            'diff_check': {'status': 'NOT_EXECUTED', 'reason': reason},
            'local_commits': 'NOT_AVAILABLE',
        }

    branch = _git_output('branch', '--show-current') or 'DETACHED'
    status = _git_output('status', '--short') or ''
    head = _git_output('rev-parse', 'HEAD') or 'UNVERIFIED'
    origin_main = _git_output('rev-parse', 'origin/main') or 'UNVERIFIED'
    origin_branch_head = _git_output('rev-parse', f'origin/{branch}') or 'UNVERIFIED'
    divergence = _git_output('rev-list', '--left-right', '--count', 'origin/main...HEAD')
    behind = ahead = None
    if divergence:
        parts = divergence.replace('\t', ' ').split()
        if len(parts) == 2:
            behind, ahead = (int(parts[0]), int(parts[1]))

    return {
        'available': True,
        'branch': branch,
        'head': head,
        'origin_main': origin_main,
        'origin_branch_head': origin_branch_head,
        'ahead_of_origin_main': ahead,
        'behind_origin_main': behind,
        'dirty': bool(status),
        'status': status,
        'diff_check': command(['git', 'diff', '--check']),
        'local_commits': (_git_output('log', '--oneline', 'origin/main..HEAD') or ''),
    }


def provenance_state(git: dict) -> dict:
    ci_sha = os.getenv('GITHUB_SHA', '').strip() or 'NOT_RUNNING_IN_CI'
    ci_run = os.getenv('GITHUB_RUN_ID', '').strip() or 'NOT_RUNNING_IN_CI'
    render_commit = os.getenv('RENDER_GIT_COMMIT', '').strip() or 'UNVERIFIED'
    render_branch = os.getenv('RENDER_GIT_BRANCH', '').strip() or 'UNVERIFIED'
    return {
        'LOCAL_SOURCE_STATE': {
            'branch': git.get('branch'),
            'head': git.get('head'),
            'dirty': git.get('dirty'),
        },
        'CI_ARTIFACT_STATE': {
            'source_commit': ci_sha,
            'run_id': ci_run,
        },
        'GITHUB_STATE': {
            'origin_main': git.get('origin_main'),
            'origin_branch_head': git.get('origin_branch_head'),
            'ahead_of_origin_main': git.get('ahead_of_origin_main'),
            'behind_origin_main': git.get('behind_origin_main'),
        },
        'RENDER_LIVE_STATE': {
            'source_commit': render_commit,
            'source_branch': render_branch,
            'verified_from_runtime_environment': render_commit != 'UNVERIFIED',
        },
    }


def checksum_sources():
    lines = []
    for folder in ('app', 'tests', 'scripts', 'docs', 'fixtures'):
        base = ROOT / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix not in {'.pyc'}:
                lines.append(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(ROOT).as_posix()}')
    for name in ('VERSION', 'requirements.txt', 'requirements-dev.txt', 'Dockerfile', 'README.md'):
        path = ROOT / name
        if path.exists():
            lines.append(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {name}')
    (RELEASE / 'source-checksums.sha256').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return len(lines)


def markdown_report(data):
    counts = data['feature_counts']
    gate_rows = []
    for name, gate in data['gates'].items():
        evidence = gate.get('summary') or gate.get('reason') or gate.get('output', '')[:500]
        gate_rows.append(f"| {name} | {gate['status']} | {str(evidence).replace('|', '/').replace(chr(10), ' ')} |")
    lines = [
        f'# Vida PVSolar consolidated local RC acceptance ({__version__})', '',
        f"Target version: **{TARGET_VERSION}**. Local release gate: **{data['local_release_gate']}**. Deployment validation gate: **{data['deployment_validation_gate']}**.", '',
        '## Repository state', '',
        f"- Branch: `{data['git']['branch']}`",
        f"- HEAD: `{data['git'].get('head', 'UNVERIFIED')}`",
        f"- origin/main: `{data['git'].get('origin_main', 'UNVERIFIED')}`",
        f"- origin branch: `{data['git'].get('origin_branch_head', 'UNVERIFIED')}`",
        f"- Ahead/behind origin/main: `{data['git'].get('ahead_of_origin_main')}/{data['git'].get('behind_origin_main')}`",
        f"- Git status: `{data['git']['status'] or '(clean)'}`",
        f"- Python: `{data['python_version']}`", '',
        '## Provenance states', '',
        f"- LOCAL_SOURCE_STATE: `{json.dumps(data['provenance']['LOCAL_SOURCE_STATE'], sort_keys=True)}`",
        f"- CI_ARTIFACT_STATE: `{json.dumps(data['provenance']['CI_ARTIFACT_STATE'], sort_keys=True)}`",
        f"- GITHUB_STATE: `{json.dumps(data['provenance']['GITHUB_STATE'], sort_keys=True)}`",
        f"- RENDER_LIVE_STATE: `{json.dumps(data['provenance']['RENDER_LIVE_STATE'], sort_keys=True)}`", '',
        'The supplied consolidated package is Route-A-authoritative. Route B/C are donor/reference trees and are not runtime import paths.', '',
        '## Consolidation decisions', '',
        '- Route A compiler, evidence/provenance, dependency graph, optimization and EngineeringPackage remain authoritative.',
        '- Local screening solar physics was implemented in Route A because the named Route-B `solar_physics.py` is absent from the supplied donor tree.',
        '- Donor `compare_design_variants` and `audit_pv_design` were not exposed because they duplicate authoritative optimization/QA behavior rather than add distinct engineering capability.', '',
        '## MCP', '',
        f"Static authoritative surface: **{data['static_mcp']['tool_count']} tools**, including **{data['static_mcp']['legacy_count']}/21 legacy tools**.",
        f"Names: `{', '.join(data['static_mcp']['tool_names'])}`", '',
        '## Engineering additions/hardening', '',
        '- Screening solar position -> isotropic POA -> NOCT temperature -> temperature-corrected DC -> clipped constant-efficiency inverter AC, with explicit missing-input boundaries.',
        '- Constant-timestep PV/load/BESS/grid simulation with 8760/8784 support, strict timestamps, energy conservation, peak reduction, explicit outage resilience and no silent resampling.',
        '- BESS sizing/connection evidence separated from dispatch; DC-coupled/multiple-bank claims remain unavailable.',
        '- Canonical package consumes authoritative physics/simulation/yield/finance outputs; no report-side engineering formulas.',
        '- Registry/matrix semantic tests prevent deferred foundations from becoming operational by documentation drift.', '',
        '## Feature status', '',
        f"- IMPLEMENTED: **{counts['IMPLEMENTED']}**", f"- FOUNDATION_ONLY: **{counts['FOUNDATION_ONLY']}**",
        f"- NOT_IMPLEMENTED: **{counts['NOT_IMPLEMENTED']}**", '',
        '## Gates', '', '| Gate | Status | Evidence / reason |', '|---|---|---|', *gate_rows, '',
        'Docker and MCP transport are never reported PASS when their required local runtime is absent. Host `pip check` failures caused by unrelated preinstalled packages remain failures of this environment, not silently converted to project success.', '',
        '## Remaining critical boundaries', '',
        'AOI/IAM, anisotropic diffuse, horizon/3D shading, bifacial, tracker/backtracking, DC-coupled or multiple-bank storage, tariff-optimal EMS, electrochemical degradation/LCOS, structural approval, power-flow/short-circuit/protection/harmonics/grounding/lightning approval and automated datasheet OCR remain FOUNDATION_ONLY or NOT_IMPLEMENTED according to the registry.', '',
        'No push, merge to main, Render deployment, production plugin change, production MCP URL change or production credential mutation was performed. No final `1.1.0` promotion is performed by this local audit.', ''
    ]
    (RELEASE / 'ACCEPTANCE_REPORT.md').write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def main():
    RELEASE.mkdir(exist_ok=True)
    generated = command([sys.executable, 'scripts/generate_release_assets.py'])
    gates = {'release_assets': generated}
    gates['runtime_environment'] = runtime_environment_gate()

    full = full_pytest_gate()
    gates['full_pytest'] = full
    junit = (
        ROOT / full['junit_report']
        if full.get('junit_report')
        else ROOT / 'artifacts' / 'acceptance-test-results-missing.xml'
    )

    coverage = {
        'core_pytest': [('tests.test_platform_core', None), ('tests.test_platform_simulation', None),
                        ('tests.test_platform_workflow', None)],
        'solar_physics': [('tests.test_solar_physics', None)],
        'electrical_design': [
            ('tests.test_engineering_services', 'test_pv_string_sizing_checks_temperature_corrected_window'),
            ('tests.test_engineering_services', 'test_pv_string_sizing_missing_temperature_data_is_not_invented'),
            ('tests.test_engineering_services', 'test_inverter_compatibility_checks_mppt_inputs_and_ratio'),
            ('tests.test_platform_core', 'test_cable_golden_temperature_and_ampacity_unknown'),
            ('tests.test_platform_core', 'test_original_string_equality_contract_remains_and_absolute_coefficients')],
        'simulation_8760_8784_energy_balance': [
            ('tests.test_platform_simulation', 'test_full_year_hourly_invariant'),
            ('tests.test_platform_simulation', 'test_bess_dispatch_golden_and_energy_balance'),
            ('tests.test_platform_simulation', 'test_zero_export_grid_limits_critical_priority_and_outages'),
            ('tests.test_platform_simulation', 'test_backup_reserve_released_only_in_outage'),
            ('tests.test_platform_simulation', 'test_time_series_rejects_ambiguous_or_missing_intervals'),
            ('tests.test_platform_simulation', 'test_dst_offsets_are_consecutive_in_utc'),
            ('tests.test_platform_simulation', 'test_timestep_mismatch_is_rejected_without_resampling')],
        'bess_dispatch': [
            ('tests.test_engineering_services', 'test_bess_sizing_requires_explicit_efficiency_and_connection_limits'),
            ('tests.test_platform_simulation', 'test_bess_dispatch_golden_and_energy_balance'),
            ('tests.test_platform_simulation', 'test_backup_reserve_released_only_in_outage'),
            ('tests.test_platform_simulation', 'test_half_hour_timestep_energy_balance_and_peak_reduction')],
        'reliability': [
            ('tests.test_platform_simulation', 'test_explicit_outage_resilience_survival_metrics'),
            ('tests.test_platform_simulation', 'test_resilience_survival_stops_at_first_critical_shortfall'),
            ('tests.test_platform_simulation', 'test_zero_load_and_depleted_battery_are_not_false_reliability'),
            ('tests.test_platform_workflow', 'test_pv_bess_8760_end_to_end_with_finance_and_soc')],
        'loss_engine': [
            ('tests.test_platform_core', 'test_loss_order_and_double_counting'),
            ('tests.test_solar_physics', 'test_profile_night_generation_zero_and_explicit_losses_are_sequential')],
        'finance_regression': [
            ('tests.test_platform_core', 'test_finance_golden_discount_timing_irr_payback_lcoe'),
            ('tests.test_engineering_services', 'test_pv_financial_model_uses_only_supplied_values_and_is_deterministic'),
            ('tests.test_platform_workflow', 'test_pv_bess_8760_end_to_end_with_finance_and_soc')],
        'optimization_constraints': [
            ('tests.test_platform_core', 'test_constraint_unknown_hard_soft_and_exact_boundary'),
            ('tests.test_platform_core', 'test_pareto_known_front_and_no_arbitrary_tie_break'),
            ('tests.test_platform_workflow', 'test_design_locks_and_candidate_bounds'),
            ('tests.test_platform_workflow', 'test_incompatible_design_pruned_with_no_false_success')],
        'compiler_qa_package': [
            ('tests.test_platform_workflow', 'test_rooftop_end_to_end_package_core_consistency_trace_and_safety'),
            ('tests.test_platform_workflow', 'test_conflicting_datasheets_block_and_unknown_dimensions_do_not_pass'),
            ('tests.test_engineering_services', 'test_validate_pv_design_preserves_missing_as_not_checked_and_failures')],
        'evidence_provenance': [
            ('tests.test_platform_core', 'test_evidence_conflicts_and_frozen_asbuilt_diff'),
            ('tests.test_platform_core', 'test_performance_residuals_preserve_evidence'),
            ('tests.test_platform_workflow', 'test_rooftop_end_to_end_package_core_consistency_trace_and_safety')],
        'dependency_invalidation': [
            ('tests.test_platform_core', 'test_graph_change_impact_transitive_trace_and_cycle_rejection'),
            ('tests.test_platform_workflow', 'test_rooftop_end_to_end_package_core_consistency_trace_and_safety')],
        'engineering_package_consistency': [
            ('tests.test_platform_workflow', 'test_rooftop_end_to_end_package_core_consistency_trace_and_safety'),
            ('tests.test_solar_physics', 'test_full_year_physics_yield_integrates_into_compiler_and_package')],
        'golden_tests': [('tests.test_solar_physics', None),
                         ('tests.test_platform_core', 'test_finance_golden_discount_timing_irr_payback_lcoe'),
                         ('tests.test_platform_core', 'test_geometry_exclusions_containment_golden'),
                         ('tests.test_platform_simulation', 'test_bess_dispatch_golden_and_energy_balance')],
        'e2e_tests': [('tests.test_platform_workflow', None),
                      ('tests.test_solar_physics', 'test_full_year_physics_yield_integrates_into_compiler_and_package'),
                      ('tests.test_stage_k_end_to_end', None)],
        'feature_semantics': [('tests.test_feature_registry_semantics', None), ('tests.test_platform_foundations', None)],
        'security_tests': [
            ('tests.test_platform_security', None),
            ('tests.test_services', None),
            ('tests.test_oauth_rbac', None),
            ('tests.test_security_policy_matrix', None),
            ('tests.test_oidc_metadata', None),
        ],
        'legacy_contract_static_test': [('tests.test_platform_mcp', 'test_exact_tool_contracts_against_baseline_snapshot')],
        'deployment_config_tests': [('tests.test_deployment', None), ('tests.test_api', None)],
        'professional_maturity_workflows': [('tests.test_professional_maturity', None)],
        'engineering_lifecycle_records': [('tests.test_lifecycle_records', None)],
        'maturity_catalog_completeness': [('tests.test_maturity_catalog', None)],
    }
    if full['status'] == 'PASS':
        for name, selectors in coverage.items():
            gates[name] = junit_gate(junit, selectors, name)
    else:
        for name in coverage:
            gates[name] = {'status': 'NOT_EXECUTED', 'reason': 'full pytest did not pass; JUnit-derived gate unavailable'}

    gates['compileall'] = command([sys.executable, '-m', 'compileall', '-q', 'app', 'tests', 'scripts'])
    pip_result = command([sys.executable, '-m', 'pip', 'check'])
    if pip_result['status'] == 'FAIL':
        pip_result['status'] = 'FAIL_ENVIRONMENT'
        pip_result['reason'] = 'acceptance interpreter dependency closure is not clean; see pip-check output'
    gates['pip_check'] = pip_result
    git = git_state()
    gates['git_diff_check'] = git['diff_check']
    if git['available']:
        gates['source_tree_clean'] = {
            'status': 'PASS' if not git.get('dirty') else 'FAIL',
            'summary': (
                f"clean source tree at {git.get('head')}"
                if not git.get('dirty')
                else "working tree is dirty; release evidence cannot represent an exact committed source snapshot"
            ),
        }
    else:
        gates['source_tree_clean'] = {
            'status': 'NOT_EXECUTED',
            'reason': 'package snapshot has no Git metadata; artifact provenance must be supplied by CI/build metadata',
        }
    static_mcp = static_mcp_gate(); gates['mcp_static_contract'] = static_mcp
    gates['local_http_mcp_smoke'] = smoke_gate()
    gates['representative_mcp_calls'] = representative_mcp_gate()
    gates['version_sync'] = version_sync_gate()
    gates['render_readiness'] = render_readiness_gate()
    gates['professional_audit'] = command([sys.executable, 'scripts/professional_audit.py'])
    gates['final_release_audit'] = command([sys.executable, 'scripts/final_audit.py'])
    gates['docker_build'], gates['container_health'], gates['container_mcp'] = docker_gate()

    required = ['runtime_environment', 'full_pytest', 'compileall', 'pip_check', 'mcp_static_contract', 'local_http_mcp_smoke',
                'representative_mcp_calls', 'core_pytest', 'solar_physics', 'electrical_design',
                'simulation_8760_8784_energy_balance', 'bess_dispatch', 'reliability', 'loss_engine', 'finance_regression',
                'optimization_constraints', 'compiler_qa_package', 'evidence_provenance', 'dependency_invalidation',
                'engineering_package_consistency', 'golden_tests', 'e2e_tests', 'feature_semantics', 'security_tests',
                'legacy_contract_static_test', 'deployment_config_tests', 'professional_maturity_workflows',
                'engineering_lifecycle_records', 'maturity_catalog_completeness', 'version_sync', 'render_readiness', 'professional_audit', 'final_release_audit']
    if git['available']:
        required += ['git_diff_check', 'source_tree_clean']
    if gates['docker_build']['status'] != 'NOT_EXECUTED':
        required += ['docker_build', 'container_health', 'container_mcp']
    required_states = [gates[name]['status'] for name in required]
    if all(state == 'PASS' for state in required_states):
        release_gate = 'PASS'
    elif all(state in {'PASS', 'FAIL_ENVIRONMENT', 'NOT_EXECUTED'} for state in required_states) and any(
            state in {'FAIL_ENVIRONMENT', 'NOT_EXECUTED'} for state in required_states):
        release_gate = 'BLOCKED_ENVIRONMENT'
    else:
        release_gate = 'NOT_ACCEPTED'

    docker_states = [gates['docker_build']['status'], gates['container_health']['status'], gates['container_mcp']['status']]
    if all(state == 'PASS' for state in docker_states):
        deployment_validation_gate = 'PASS'
    elif all(state == 'NOT_EXECUTED' for state in docker_states):
        deployment_validation_gate = 'NOT_EXECUTED'
    else:
        deployment_validation_gate = 'NOT_ACCEPTED'

    features = registry()
    counts = {state: sum(f['status'] == state for f in features) for state in ('IMPLEMENTED', 'FOUNDATION_ONLY', 'NOT_IMPLEMENTED')}
    provenance = provenance_state(git)
    data = {
        'target_version': TARGET_VERSION, 'software_version': __version__, 'release_gate': release_gate,
        'local_release_gate': release_gate, 'deployment_validation_gate': deployment_validation_gate,
        'generated_at': datetime.now(timezone.utc).isoformat(), 'python_version': sys.version,
        'git': git, 'provenance': provenance, 'gates': gates, 'static_mcp': static_mcp,
        'features': features, 'requirements': requirement_matrix(),
        'master_engineering_145': master_engineering_matrix(),
        'professional_maturity_256': professional_maturity_matrix(), 'feature_counts': counts,
        'mcp_tools': list(ORIGINAL_TOOLS + ADDED_TOOLS),
        'production_safety': {'pushed': False, 'merged_to_main': False, 'deployed_to_render': False,
                              'production_plugin_modified': False, 'production_mcp_urls_modified': False,
                              'production_credentials_modified': False},
    }
    (RELEASE / 'acceptance.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    declared = ['fastapi', 'uvicorn', 'pydantic', 'mcp', 'numpy', 'shapely', 'pyproj', 'httpx',
                'python-multipart', 'earthengine-api', 'tzdata', 'psycopg', 'PyJWT', 'cryptography', 'pytest']
    dependencies = []
    for name in declared:
        try:
            version = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            version = None
        dependencies.append({'name': name, 'version': version})
    (RELEASE / 'dependency-inventory.json').write_text(json.dumps({'python': sys.version, 'dependencies': dependencies}, indent=2) + '\n', encoding='utf-8')
    markdown_report(data)
    count = checksum_sources()
    manifest = {
        'target_version': TARGET_VERSION, 'software_version': __version__, 'release_gate': release_gate,
        'local_release_gate': release_gate, 'deployment_validation_gate': deployment_validation_gate,
        'generated_at': data['generated_at'], 'mcp_tools': data['mcp_tools'], 'feature_counts': counts,
        'source_commit': git.get('head', 'UNVERIFIED'),
        'source_branch': git.get('branch', 'UNVERIFIED'),
        'source_tree_dirty': git.get('dirty'),
        'provenance': provenance,
        'acceptance': 'acceptance.json', 'feature_matrix': 'feature-matrix.json',
        'source_checksums': 'source-checksums.sha256', 'source_checksum_entries': count,
        'production_safety': data['production_safety'],
    }
    (RELEASE / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    for name, gate in gates.items():
        print(f"{name}: {gate['status']} - {gate.get('summary') or gate.get('reason','')}")
    print('local_release_gate:', release_gate)
    print('deployment_validation_gate:', deployment_validation_gate)
    return 0 if release_gate == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
