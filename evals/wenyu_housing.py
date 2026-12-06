"""Four frozen model-free housing evaluation cases.

Synthetic inputs test logic, not actual NYC conditions. Standalone runner until
the team agrees on the shared eval schema. Run python -m evals.wenyu_housing.
"""
import json
from dataclasses import asdict
from rentguard.housing import aggregate_snapshot, resolve_preset_address
from tempfile import TemporaryDirectory
from pathlib import Path

def snapshot():
    return {
      "building":{"buildingid":"42","housenumber":"1","streetname":"TEST ST","boro":"MANHATTAN","zip":"10001"},
      "collected_at":"2026-12-05T12:00:00+00:00","complaint_window_start":"2024-12-05T00:00:00",
      "complaint_window_end":"2026-12-05T12:00:00","complete":True,
      "complaints":[{"building_id":"42","complaint_id":str(i),"received_date":"2025-01-01T00:00:00","major_category":c}
                    for i,c in [(1,"HEAT/HOT WATER"),(1,"HEAT/HOT WATER"),(2,"PLUMBING")]],
      "violations":[{"buildingid":"42","violationid":str(i),"violationstatus":s,"class":c}
                    for i,s,c in [(1,"Open","C"),(1,"Open","C"),(2,"Open","B"),(3,"Close","C")]]
    }

def run():
    s=snapshot()
    result=asdict(aggregate_snapshot(s))
    partial=snapshot(); partial["complete"]=False
    p=asdict(aggregate_snapshot(partial))
    with TemporaryDirectory() as d:
        missing=asdict(resolve_preset_address("not a known address",Path(d)))
    cases=[
      ("wenyu-complaint-dedup",result,{"distinct_complaints":2,"heating_complaints":1}),
      ("wenyu-open-class-c",result,{"open_violations":2,"open_class_c":1}),
      ("wenyu-partial",p,{"distinct_complaints":None,"open_violations":None,"open_class_c":None,"completeness":"partial"}),
      ("wenyu-contract-only",missing,{"building_id":None,"distinct_complaints":None,"open_violations":None,"completeness":"unavailable"})
    ]
    results=[]
    for name,actual,expected in cases:
        checks={k:actual.get(k)==v for k,v in expected.items()}
        results.append({"id":name,"passed":all(checks.values()),"checks":checks,
                        "expected":expected,"actual":{k:actual.get(k) for k in expected}})
    print(json.dumps(results,indent=2))
    return all(x["passed"] for x in results)

if __name__=="__main__":
    raise SystemExit(0 if run() else 1)
