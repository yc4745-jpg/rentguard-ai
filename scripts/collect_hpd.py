"""Collect reproducible, privacy-minimized HPD snapshots using NYC Open Data.

Run: python scripts/collect_hpd.py BUILDING_ID [BUILDING_ID ...]
Choose IDs from the official Buildings dataset and verify demo suitability. No API token is required for small requests.
"""
import argparse
import json
import os
import time
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://data.cityofnewyork.us"
SOURCES = {"building": "kj4p-ruqc", "complaints": "ygpa-z7cr", "violations": "wvxf-dwi5"}
PAGE = 1000
MAX_ROWS = 50000

def get_json(path, params=None):
    url = BASE + path + ("?" + urlencode(params) if params else "")
    headers = {"Accept": "application/json"}
    if os.environ.get("SOCRATA_APP_TOKEN"):
        headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=headers), timeout=30) as response:
                return json.load(response)
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 3:
                raise
            print(f"Retryable HTTP {exc.code} on {path}; attempt {attempt + 1}/4", flush=True)
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(2 ** (attempt + 1))

def fields(dataset):
    meta = get_json("/api/views/" + dataset)
    return {c["fieldName"] for c in meta["columns"]}

def query(dataset, where, select, order):
    available = fields(dataset)
    missing = set(select + [order]) - available
    if missing:
        raise ValueError(f"{dataset}: missing required fields {sorted(missing)}")
    params = {"$where": where, "$select": ",".join(select), "$order": order}
    rows = []
    while True:
        page = get_json("/resource/" + dataset + ".json",
                        dict(params, **{"$limit": PAGE, "$offset": len(rows)}))
        if not isinstance(page, list):
            raise ValueError("Unexpected API response")
        rows.extend(page)
        if len(page) < PAGE:
            break
        if len(rows) >= MAX_ROWS:
            raise ValueError("Pagination cap reached; snapshot not complete")
    return rows, {"dataset": dataset, "params": params, "row_count": len(rows)}

def collect(building_id, now):
    bid = str(int(building_id))
    try:
        cutoff = now.replace(year=now.year - 2)
    except ValueError:
        cutoff = now.replace(year=now.year - 2, day=28)
    start = cutoff.strftime("%Y-%m-%dT00:00:00")
    end = now.strftime("%Y-%m-%dT%H:%M:%S")
    building, bq = query(SOURCES["building"], "buildingid=" + bid,
                         ["buildingid", "boro", "housenumber", "streetname", "zip"], "buildingid")
    if len(building) != 1 or str(building[0]["buildingid"]) != bid:
        raise ValueError("Building identity not unique")
    cf = fields(SOURCES["complaints"])
    vf = fields(SOURCES["violations"])
    c_extra = [x for x in ("major_category", "minor_category", "problem_code", "type", "problem_status") if x in cf]
    v_extra = [x for x in ("novdescription", "currentstatus", "inspectiondate") if x in vf]
    complaints, cq = query(SOURCES["complaints"],
        f"building_id={bid} AND received_date >= '{start}' AND received_date <= '{end}'",
        ["building_id", "complaint_id", "problem_id", "received_date"] + c_extra, "problem_id")
    violations, vq = query(SOURCES["violations"], "buildingid=" + bid,
        ["buildingid", "violationid", "class", "violationstatus"] + v_extra, "violationid")
    return {"snapshot_version": 1, "collected_at": now.isoformat(),
            "complaint_window_start": start, "complaint_window_end": end,
            "building": building[0], "complaints": complaints, "violations": violations,
            "complete": True, "queries": [bq, cq, vq]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int)
    parser.add_argument("--output", type=Path, default=Path("data/snapshots"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for bid in args.ids:
        snapshot = collect(bid, datetime.now(timezone.utc))
        target = args.output / f"hpd_{bid}.json"
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(target)
        print(target)

if __name__ == "__main__":
    main()
