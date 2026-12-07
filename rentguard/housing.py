"""Deterministic HPD snapshot and live NYC Open Data adapters."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
import json
import os
import re
import ssl
import time
from typing import Any, Callable
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import certifi

from .schemas import AddressInput, BuildingReport, Evidence, MatchStatus, SourceType

ROOT = Path(__file__).resolve().parents[1] / 'data' / 'snapshots'

NYC_OPEN_DATA_ROOT = 'https://data.cityofnewyork.us'
BUILDINGS_DATASET = 'kj4p-ruqc'
COMPLAINTS_DATASET = 'ygpa-z7cr'
VIOLATIONS_DATASET = 'wvxf-dwi5'
JsonTransport = Callable[[str, dict[str, str]], list[dict[str, Any]]]

@dataclass(frozen=True)
class HousingSummary:
    building_id: str | None = None
    address: str | None = None
    snapshot_date: str | None = None
    distinct_complaints: int | None = None
    open_violations: int | None = None
    open_class_c: int | None = None
    heating_complaints: int | None = None
    completeness: str = 'unavailable'
    issues: tuple[str, ...] = ()


def aggregate_snapshot(snapshot: dict) -> HousingSummary:
    """Only publish counts from complete, internally consistent data."""
    issues = []
    try:
        building = snapshot['building']
        bid = str(building['buildingid']).strip()
        if not bid.isdigit():
            raise ValueError('invalid building ID')
        parts = [str(building.get(k) or '').strip() for k in ('housenumber', 'streetname', 'boro', 'zip')]
        if not all(parts[:3]):
            raise ValueError('missing address')
        address = ' '.join(parts).strip()
        collected = datetime.fromisoformat(snapshot['collected_at'].replace('Z', '+00:00'))
        start = datetime.fromisoformat(snapshot['complaint_window_start']).replace(tzinfo=None)
        end = datetime.fromisoformat(snapshot['complaint_window_end']).replace(tzinfo=None)
        if start > end:
            raise ValueError('invalid complaint window')
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return HousingSummary(issues=(f'Invalid snapshot metadata: {exc}',))
    if snapshot.get('complete') is not True:
        return HousingSummary(bid, address, collected.date().isoformat(), completeness='partial', issues=('Snapshot not complete',))
    complaints = heating = open_count = class_c = None
    try:
        rows = snapshot['complaints']
        if not isinstance(rows, list):
            raise ValueError('complaints must be a list')
        ids, heated = set(), set()
        categories_complete = True
        for row in rows:
            if str(row['building_id']) != bid:
                raise ValueError('complaint belongs to another building')
            received = datetime.fromisoformat(row['received_date']).replace(tzinfo=None)
            if not start <= received <= end:
                raise ValueError('complaint outside collection window')
            cid = str(row['complaint_id']).strip()
            if not cid.isdigit():
                raise ValueError('invalid complaint ID')
            ids.add(cid)
            category = str(row.get('major_category') or '').upper()
            if not category:
                categories_complete = False
            if 'HEAT' in category:
                heated.add(cid)
        complaints = len(ids)
        if categories_complete:
            heating = len(heated)
        else:
            issues.append('Missing complaint classification; heating count unknown')
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        issues.append(f'Invalid complaint data: {exc}')
    try:
        rows = snapshot['violations']
        if not isinstance(rows, list):
            raise ValueError('violations must be a list')
        records = {}
        for row in rows:
            if str(row['buildingid']) != bid:
                raise ValueError('violation belongs to another building')
            vid = str(row['violationid']).strip()
            status = str(row['violationstatus']).strip().upper()
            severity = str(row.get('class') or '').strip().upper()
            if not vid.isdigit() or status not in {'OPEN', 'CLOSE', 'CLOSED'}:
                raise ValueError('unrecognized violation ID or status')
            record = (status == 'OPEN', severity)
            if vid in records and records[vid] != record:
                raise ValueError('conflicting duplicate violation')
            records[vid] = record
        active = [severity for is_open, severity in records.values() if is_open]
        open_count = len(active)
        if all(s in {'A', 'B', 'C', 'I'} for s in active):
            class_c = active.count('C')
        else:
            issues.append('Missing or unrecognized class; Class C count unknown')
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        issues.append(f'Invalid violation data: {exc}')
    return HousingSummary(bid, address, collected.date().isoformat(), complaints, open_count,
                          class_c, heating, 'partial' if issues else 'complete', tuple(issues))


def load_building_snapshot(snapshot_id: str, root: Path = ROOT) -> HousingSummary:
    """Read an approved local snapshot, never a caller-supplied arbitrary path."""
    key = str(snapshot_id)
    if not re.fullmatch(r'(?:hpd_)?[0-9]+', key):
        return HousingSummary(issues=('Invalid snapshot ID',))
    filename = 'hpd_' + key.removeprefix('hpd_') + '.json'
    try:
        data = json.loads((root / filename).read_text(encoding='utf-8'))
        result = aggregate_snapshot(data)
        if result.building_id != key.removeprefix('hpd_'):
            return HousingSummary(issues=('Snapshot ID mismatch or invalid metadata',))
        return result
    except (OSError, ValueError, TypeError) as exc:
        return HousingSummary(issues=(f'Snapshot unavailable: {type(exc).__name__}',))


def resolve_preset_address(address: str, root: Path = ROOT) -> HousingSummary:
    """Exact normalized preset matching; refuse ambiguous or unknown addresses."""
    def norm(value):
        return ' '.join(re.sub(r'[^A-Z0-9 -]', ' ', value.upper()).split())
    if not isinstance(address, str) or not address.strip():
        return HousingSummary(issues=('Address unavailable; contract-only mode',))
    matches = []
    for path in sorted(root.glob('hpd_*.json')):
        result = load_building_snapshot(path.stem, root)
        if result.address and norm(result.address) == norm(address):
            matches.append(result)
    if len(matches) == 1:
        return matches[0]
    return HousingSummary(issues=('No unique verified preset address; contract-only mode',))


def load_building_report(
    snapshot_id: str,
    root: Path = ROOT,
) -> tuple[BuildingReport, list[Evidence]]:
    """Adapt one approved frozen snapshot to the shared report contract.

    The returned evidence describes a dated snapshot, never current building
    conditions. Unavailable or invalid snapshots fail closed with no numeric
    counts and no evidence item.
    """
    key = str(snapshot_id)
    if not re.fullmatch(r'(?:hpd_)?[0-9]+', key):
        return _unavailable_report(), []
    building_id = key.removeprefix('hpd_')
    path = root / f'hpd_{building_id}.json'
    try:
        snapshot = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return _unavailable_report(), []

    summary = aggregate_snapshot(snapshot)
    if summary.building_id != building_id or summary.snapshot_date is None:
        return _unavailable_report(), []
    try:
        building = snapshot['building']
        address = AddressInput(
            house_number=str(building['housenumber']),
            street=str(building['streetname']),
            borough=str(building['boro']),
            zip_code=str(building['zip']) if building.get('zip') else None,
        )
        as_of = date.fromisoformat(summary.snapshot_date)
        window_start = datetime.fromisoformat(
            snapshot['complaint_window_start'].replace('Z', '+00:00')
        ).date()
    except (KeyError, TypeError, ValueError, AttributeError):
        return _unavailable_report(), []

    evidence_id = f'hpd-{building_id}-{as_of.isoformat()}'
    metrics = [
        f'distinct complaints={summary.distinct_complaints}',
        f'open violations={summary.open_violations}',
        f'open Class C violations={summary.open_class_c}',
        f'heating complaints={summary.heating_complaints}',
    ]
    evidence = Evidence(
        id=evidence_id,
        source_type=SourceType.HPD,
        source_name='NYC HPD frozen snapshot',
        locator=f'building {building_id}; collected {as_of.isoformat()}',
        text=(
            f'Frozen HPD snapshot for {summary.address}; complaint window starts '
            f'{window_start.isoformat()}; ' + '; '.join(metrics) + '. '
            'Counts describe this snapshot and are not a current safety assessment.'
        ),
        as_of=as_of,
    )
    category_counts = {}
    if summary.heating_complaints is not None:
        category_counts['heating_complaints'] = summary.heating_complaints
    report = BuildingReport(
        status=MatchStatus.MATCHED,
        address=address,
        building_id=building_id,
        snapshot_id=path.stem,
        as_of=as_of,
        window_start=window_start,
        complaint_count=summary.distinct_complaints,
        open_violation_count=summary.open_violations,
        open_class_c_count=summary.open_class_c,
        category_counts=category_counts,
        data_complete=summary.completeness == 'complete',
        evidence_ids=[evidence_id],
    )
    return report, [evidence]


def load_live_building_report(
    address: AddressInput,
    *,
    transport: JsonTransport | None = None,
    as_of: date | None = None,
) -> tuple[BuildingReport, list[Evidence]]:
    """Resolve an exact NYC address and aggregate current official HPD records."""
    fetch = transport or _request_json
    today = as_of or date.today()
    window_start = today - timedelta(days=730)
    house_number = _normal_address_part(address.house_number)
    street = _normal_address_part(address.street)
    borough = _normal_borough(address.borough)
    zip_code = _normal_address_part(address.zip_code or '')
    clauses = [
        f"housenumber='{_soql_literal(house_number)}'",
        f"streetname='{_soql_literal(street)}'",
        f"boro='{_soql_literal(borough)}'",
    ]
    if zip_code:
        clauses.append(f"zip='{_soql_literal(zip_code)}'")
    building_params = {
        '$select': 'buildingid,boro,housenumber,streetname,zip',
        '$where': ' AND '.join(clauses),
        '$order': 'buildingid',
        '$limit': '10',
    }
    buildings = fetch(BUILDINGS_DATASET, building_params)
    unique = {str(item.get('buildingid', '')).strip(): item for item in buildings}
    unique.pop('', None)
    if not unique:
        return BuildingReport(
            status=MatchStatus.NOT_FOUND,
            address=address,
            data_complete=False,
        ), []
    if len(unique) != 1:
        return BuildingReport(
            status=MatchStatus.AMBIGUOUS,
            address=address,
            data_complete=False,
        ), []

    building_id, building = next(iter(unique.items()))
    if not building_id.isdigit():
        return _unavailable_report(), []
    canonical_address = AddressInput(
        house_number=str(building.get('housenumber') or house_number),
        street=str(building.get('streetname') or street),
        borough=str(building.get('boro') or borough),
        zip_code=str(building.get('zip') or zip_code) or None,
    )
    complaint_where = (
        f"building_id={building_id} AND received_date >= "
        f'"{window_start.isoformat()}T00:00:00"'
    )
    complaint_count: int | None = None
    heating_count: int | None = None
    try:
        complaint_totals = fetch(COMPLAINTS_DATASET, {
            '$select': 'count(distinct complaint_id) as complaint_count',
            '$where': complaint_where,
        })
        complaint_groups = fetch(COMPLAINTS_DATASET, {
            '$select': 'major_category,count(distinct complaint_id) as complaint_count',
            '$where': complaint_where,
            '$group': 'major_category',
            '$limit': '100',
        })
        complaint_count = _single_count(complaint_totals, 'complaint_count')
        if complaint_count is not None and complaint_groups:
            heating_count = sum(
                _safe_int(item.get('complaint_count')) or 0
                for item in complaint_groups
                if 'HEAT' in str(item.get('major_category') or '').upper()
            )
        elif complaint_count == 0:
            heating_count = 0
    except (HTTPError, URLError, TimeoutError, ValueError):
        # One large Socrata dataset should not erase a verified address match or
        # the independently queried violations. Unknown remains None, never 0.
        pass

    try:
        violation_rows = fetch(VIOLATIONS_DATASET, {
            '$select': 'violationid,class',
            '$where': f"buildingid='{building_id}' AND violationstatus='Open'",
            '$limit': '50000',
        })
    except (HTTPError, URLError, TimeoutError, ValueError):
        violation_rows = []
        violations_available = False
    else:
        violations_available = True
    violations: dict[str, str] = {}
    valid_violations = violations_available
    for row in violation_rows:
        violation_id = str(row.get('violationid') or '').strip()
        severity = str(row.get('class') or '').strip().upper()
        if not violation_id.isdigit() or severity not in {'A', 'B', 'C', 'I'}:
            valid_violations = False
            continue
        if violation_id in violations and violations[violation_id] != severity:
            valid_violations = False
            continue
        violations[violation_id] = severity
    rows_complete = violations_available and len(violation_rows) < 50000
    open_count = len(violations) if valid_violations else None
    class_c_count = (
        sum(severity == 'C' for severity in violations.values())
        if valid_violations else None
    )

    building_evidence_id = f'hpd-live-building-{building_id}-{today.isoformat()}'
    complaint_evidence_id = f'hpd-live-complaints-{building_id}-{today.isoformat()}'
    violation_evidence_id = f'hpd-live-violations-{building_id}-{today.isoformat()}'
    evidence = [
        Evidence(
            id=building_evidence_id,
            source_type=SourceType.HPD,
            source_name='NYC HPD Buildings live API',
            locator=f'building {building_id}; queried {today.isoformat()}',
            text=(
                f'NYC HPD building match for {canonical_address.house_number} '
                f'{canonical_address.street}, {canonical_address.borough} '
                f'{canonical_address.zip_code or ""}; building ID {building_id}.'
            ),
            url=f'{NYC_OPEN_DATA_ROOT}/d/{BUILDINGS_DATASET}',
            as_of=today,
        ),
    ]
    if complaint_count is not None:
        evidence.append(Evidence(
            id=complaint_evidence_id,
            source_type=SourceType.HPD,
            source_name='NYC HPD Complaints live API',
            locator=(
                f'building {building_id}; {window_start.isoformat()} through '
                f'{today.isoformat()}'
            ),
            text=(
                f'NYC HPD complaint records: distinct complaints={complaint_count}; '
                f'heating or hot-water complaints={heating_count}. Complaints are '
                'public reports and do not by themselves prove a violation.'
            ),
            url=f'{NYC_OPEN_DATA_ROOT}/d/{COMPLAINTS_DATASET}',
            as_of=today,
        ))
    if open_count is not None:
        evidence.append(Evidence(
            id=violation_evidence_id,
            source_type=SourceType.HPD,
            source_name='NYC HPD Violations live API',
            locator=f'building {building_id}; open records queried {today.isoformat()}',
            text=(
                f'NYC HPD violation records: open violations={open_count}; '
                f'open Class C violations={class_c_count}. Class C is the HPD '
                'immediately hazardous classification.'
            ),
            url=f'{NYC_OPEN_DATA_ROOT}/d/{VIOLATIONS_DATASET}',
            as_of=today,
        ))
    category_counts = {}
    if heating_count is not None:
        category_counts['heating_complaints'] = heating_count
    report = BuildingReport(
        status=MatchStatus.MATCHED,
        address=canonical_address,
        building_id=building_id,
        snapshot_id=f'live-hpd-{building_id}-{today.isoformat()}',
        as_of=today,
        window_start=window_start,
        complaint_count=complaint_count,
        open_violation_count=open_count,
        open_class_c_count=class_c_count,
        category_counts=category_counts,
        data_complete=(
            complaint_count is not None and valid_violations and rows_complete
        ),
        evidence_ids=[item.id for item in evidence],
    )
    return report, evidence


def _request_json(dataset: str, params: dict[str, str]) -> list[dict[str, Any]]:
    if dataset not in {BUILDINGS_DATASET, COMPLAINTS_DATASET, VIOLATIONS_DATASET}:
        raise ValueError('unsupported NYC Open Data dataset')
    url = f'{NYC_OPEN_DATA_ROOT}/resource/{dataset}.json?{urlencode(params)}'
    headers = {'User-Agent': 'RentGuard-AI/0.1'}
    app_token = os.getenv('NYC_OPEN_DATA_APP_TOKEN', '').strip()
    if app_token:
        headers['X-App-Token'] = app_token
    request = Request(url, headers=headers)
    tls_context = ssl.create_default_context(cafile=certifi.where())
    payload: Any = None
    for attempt in range(2):
        try:
            with urlopen(request, timeout=15, context=tls_context) as response:
                payload = json.loads(response.read().decode('utf-8'))
            break
        except HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise
            if attempt == 1:
                raise
        except (URLError, TimeoutError):
            if attempt == 1:
                raise
        time.sleep(.5 * (2 ** attempt))
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError('NYC Open Data returned an invalid response')
    return payload


def _normal_address_part(value: str) -> str:
    return ' '.join(re.sub(r'[^A-Z0-9 -]', ' ', value.upper()).split())


def _normal_borough(value: str) -> str:
    normalized = _normal_address_part(value)
    aliases = {
        'MN': 'MANHATTAN', 'NEW YORK': 'MANHATTAN',
        'BX': 'BRONX', 'BK': 'BROOKLYN', 'KINGS': 'BROOKLYN',
        'QN': 'QUEENS', 'SI': 'STATEN ISLAND', 'RICHMOND': 'STATEN ISLAND',
    }
    return aliases.get(normalized, normalized)


def _soql_literal(value: str) -> str:
    return value.replace('\\', '\\\\').replace("'", "\\'")


def _safe_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _single_count(rows: list[dict[str, Any]], field: str) -> int | None:
    if len(rows) != 1:
        return None
    return _safe_int(rows[0].get(field))


def _unavailable_report() -> BuildingReport:
    return BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False)
