"""Deterministic HPD snapshot aggregation and shared-schema adaptation."""
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
import json
import re

from .schemas import AddressInput, BuildingReport, Evidence, MatchStatus, SourceType

ROOT = Path(__file__).resolve().parents[1] / 'data' / 'snapshots'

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


def _unavailable_report() -> BuildingReport:
    return BuildingReport(status=MatchStatus.UNAVAILABLE, data_complete=False)
