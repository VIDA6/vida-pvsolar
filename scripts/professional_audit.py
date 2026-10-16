"""Deterministic professional-maturity audit. No external calls or production actions."""
from __future__ import annotations
import json
import re
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import __version__
from app.platform.capabilities import registry, operational, ORIGINAL_TOOLS, ADDED_TOOLS
from app.platform.maturity_catalog import master_engineering_matrix, professional_maturity_matrix


def main() -> int:
    features=registry(); by={f['feature']:f for f in features}
    findings=[]
    def check(name, ok, detail): findings.append({'check':name,'status':'PASS' if ok else 'FAIL','detail':detail})

    check('master_145_complete', [r['requirement_id'] for r in master_engineering_matrix()]==list(range(1,146)), 'exact IDs 1..145')
    check('professional_256_complete', [r['requirement_id'] for r in professional_maturity_matrix()]==list(range(1,257)), 'exact IDs 1..256')
    bad_proof=[f['feature'] for f in features if f['status']=='IMPLEMENTED' and not (f['module'] and f['method'] and f['tests'] and f['limitations'])]
    check('implemented_burden_of_proof', not bad_proof, {'missing_proof':bad_proof})
    impl=sorted(f['feature'] for f in features if f['status']=='IMPLEMENTED')
    check('operational_only_implemented', sorted(operational())==impl, {'operational_count':len(operational()),'implemented_count':len(impl)})
    expected_foundations=['grid_interconnection_studies','scada_monitoring_architecture','ot_cybersecurity_architecture','ram_fmea_spares','contract_guarantee_engineering']
    wrong=[name for name in expected_foundations if by.get(name,{}).get('status')!='FOUNDATION_ONLY']
    check('advanced_boundaries_not_overclaimed', not wrong, {'wrong_status':wrong})
    check('mcp_surface_frozen', len(ORIGINAL_TOOLS)==21 and len(ADDED_TOOLS)==32 and len(set(ORIGINAL_TOOLS+ADDED_TOOLS))==53, '21 frozen legacy + 32 added = 53 current tools')
    version_file=(ROOT/'VERSION').read_text().strip()
    check('version_consistency', version_file==__version__, {'VERSION':version_file,'runtime':__version__})

    secret_patterns=[re.compile(r'AIza[0-9A-Za-z_-]{20,}'), re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')]
    hits=[]
    for base in ['app','scripts','docs']:
        for path in (ROOT/base).rglob('*'):
            if not path.is_file() or path.suffix in {'.pyc','.pyo'}: continue
            try: text=path.read_text(encoding='utf-8')
            except Exception: continue
            for pat in secret_patterns:
                if pat.search(text): hits.append(path.relative_to(ROOT).as_posix())
    check('secret_material_scan', not hits, {'hits':sorted(set(hits))})

    old=[]
    for token in ('1.0.0-rc1','1.0.0-rc2'):
        for path in [ROOT/'VERSION',ROOT/'README.md',ROOT/'RENDER_DEPLOY_CHECKLIST.md',ROOT/'app/__init__.py']:
            if path.exists() and token in path.read_text(encoding='utf-8',errors='ignore'): old.append({'token':token,'path':path.name})
    check('active_version_no_old_candidate', not old, {'old_refs':old})

    status='PASS' if all(x['status']=='PASS' for x in findings) else 'FAIL'
    payload={'software_version':__version__,'status':status,'principle':'Every IMPLEMENTED capability carries a burden of proof.','findings':findings}
    out=ROOT/'release/professional-audit.json'; out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(payload,indent=2)+'\n')
    md=['# Professional maturity audit','',f'Version: **{__version__}**',f'Status: **{status}**','', '| Check | Status | Detail |','|---|---|---|']
    for x in findings: md.append(f"| {x['check']} | {x['status']} | {str(x['detail']).replace('|','/')} |")
    (ROOT/'release/PROFESSIONAL_AUDIT.md').write_text('\n'.join(md)+'\n')
    print(json.dumps(payload,indent=2))
    return 0 if status=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
