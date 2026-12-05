"""Deterministic HPD snapshot aggregation; independent of model and shared schemas."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import json
import re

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
