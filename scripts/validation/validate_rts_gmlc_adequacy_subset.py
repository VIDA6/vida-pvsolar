from __future__ import annotations
import csv,itertools,json,math,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(r"D:\vida-pvsolar"); sys.path.insert(0,str(ROOT))
from app.platform.adequacy import AdequacySupplySeries,DeterministicAdequacyRequest,ProbabilisticAdequacyRequest
from app.platform.energy_intelligence import EnergyAsset,EnergyAssetPortfolio,EnergyProvenance
from app.services.adequacy import evaluate_deterministic_adequacy,evaluate_probabilistic_adequacy
RTS=Path(r"D:\vida-pvsolar\downloads\_sources\new\VIDA_PVSOLAR_MASTER_CURATED_LIBRARY_2026-10-04\RTS-GMLC")
GEN=RTS/"RTS_Data"/"SourceData"/"gen.csv"
LOAD=RTS/"RTS_Data"/"timeseries_data_files"/"Load"/"DAY_AHEAD_regional_Load.csv"
OUT=ROOT/"docs"/"source_review"/"RTS_GMLC_ADEQUACY_SUBSET_VALIDATION_2026-10-05.json"
UNITS=["101_CT_1","101_CT_2","101_STEAM_3","101_STEAM_4","102_CT_1","102_CT_2","102_STEAM_3","102_STEAM_4","107_CC_1","113_CT_1","113_CT_2","113_CT_3"]
def read_data():
    g={}
    with GEN.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r["GEN UID"] in UNITS:g[r["GEN UID"]]=(float(r["PMax MW"]),float(r["FOR"]),r["Category"],r["Fuel"])
    loads=[]; stamps=[]
    with LOAD.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if len(loads)==24:break
            stamps.append(datetime(int(r["Year"]),int(r["Month"]),int(r["Day"]),tzinfo=timezone.utc)+timedelta(hours=int(r["Period"])-1))
            loads.append(float(r["1"]))
    assert set(g)==set(UNITS) and len(loads)==24
    return g,loads,stamps
def independent(g,loads):
    states=[]
    for bits in itertools.product((0,1),repeat=len(UNITS)):
        p=1.0;c=0.0
        for bit,uid in zip(bits,UNITS):
            mw,q,*_=g[uid]; p*=1-q if bit else q; c+=mw if bit else 0
        states.append((c,p))
    assert math.isclose(math.fsum(p for _,p in states),1.0,abs_tol=1e-12)
    lolp=[];eue=[]
    for load in loads:
        lolp.append(math.fsum(p for c,p in states if c<load))
        eue.append(math.fsum(max(load-c,0)*p for c,p in states))
    return math.fsum(lolp),math.fsum(eue),max(lolp),max(eue)
def main():
    g,loads,stamps=read_data()
    prov=EnergyProvenance(source="RTS-GMLC commit 3ece0d3725c844056132393ee252b3083dd4eab4",source_quality="PEER_REVIEWED",confidence="HIGH")
    assets=[];supply=[]
    for uid in UNITS:
        mw,q,cat,fuel=g[uid]
        assets.append(EnergyAsset(asset_id=uid,asset_kind="GENERATION",technology=cat,carrier="ELECTRICITY",fuel=fuel,installed_capacity_mw=mw,available_capacity_mw=mw,forced_outage_rate=q,provenance=prov))
        supply.append(AdequacySupplySeries(asset_id=uid,available_mw=[mw]*24,source="RTS-GMLC gen.csv"))
    port=EnergyAssetPortfolio(portfolio_id="rts12",scenario_id="day1",assets=assets)
    base=DeterministicAdequacyRequest(study_id="rts.validation",scenario_id="day1",timestamps=stamps,load_mw=loads,supply=supply,timestep_hours=1,timezone="UTC",portfolio=port,input_source="RTS-GMLC")
    det=evaluate_deterministic_adequacy(base)
    prob=evaluate_probabilistic_adequacy(ProbabilisticAdequacyRequest(base=base,max_stochastic_assets=12))
    lole,eue,maxlolp,maxeue=independent(g,loads)
    vals={"lole":[float(prob.expected_lole_event_periods),lole],"eue":[float(prob.expected_unserved_energy_mwh),eue],"max_lolp":[float(prob.maximum_period_lolp_fraction),maxlolp],"max_eue":[float(prob.maximum_expected_unserved_mw),maxeue]}
    diffs={k:abs(v[0]-v[1]) for k,v in vals.items()}
    ok=max(diffs.values())<=1e-10
    report={"status":"PASS" if ok else "FAIL","source":"RTS-GMLC","commit":"3ece0d3725c844056132393ee252b3083dd4eab4","usage":"VALIDATION_ONLY","license_note":"read in place; not vendored","units":UNITS,"hours":24,"installed_mw":sum(g[u][0] for u in UNITS),"peak_load_mw":max(loads),"deterministic":{"peak_deficit_mw":float(det.peak_deficit_mw),"eue_mwh":float(det.eue_mwh)},"comparisons":vals,"diffs":diffs}
    OUT.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if ok else 1)
if __name__=="__main__":main()
