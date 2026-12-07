import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from rentguard.housing import (
    BUILDINGS_DATASET,
    COMPLAINTS_DATASET,
    VIOLATIONS_DATASET,
    aggregate_snapshot,
    load_building_report,
    load_building_snapshot,
    load_live_building_report,
    resolve_preset_address,
)
from rentguard.schemas import AddressInput, MatchStatus, SourceType


def fixture():
    # Synthetic unit-test records only; never presented as government data.
    return dict(building=dict(buildingid='42', housenumber='1', streetname='TEST ST', boro='MANHATTAN', zip='10001'),
                collected_at='2026-12-05T12:00:00+00:00', complaint_window_start='2024-12-05T00:00:00',
                complaint_window_end='2026-12-05T12:00:00', complete=True,
                complaints=[dict(building_id='42', complaint_id=str(i), received_date='2025-01-01T00:00:00', major_category=c)
                            for i,c in [(1,'HEAT/HOT WATER'),(1,'HEAT/HOT WATER'),(2,'PLUMBING')]],
                violations=[dict(buildingid='42', violationid=str(i), violationstatus=s, **{'class':c})
                            for i,s,c in [(1,'Open','C'),(1,'Open','C'),(2,'Open','B'),(3,'Close','C')]])

class HousingTests(unittest.TestCase):
    def test_distinct_complaints(self):
        r = aggregate_snapshot(fixture())
        self.assertEqual((r.distinct_complaints, r.heating_complaints), (2,1))
    def test_open_violations(self):
        r = aggregate_snapshot(fixture())
        self.assertEqual((r.open_violations,r.open_class_c,r.completeness),(2,1,'complete'))
    def test_partial(self):
        s = fixture(); s['complete'] = False
        r = aggregate_snapshot(s)
        self.assertIsNone(r.distinct_complaints)
        self.assertEqual(r.completeness,'partial')
    def test_wrong_building(self):
        s = fixture(); s['complaints'][0]['building_id'] = '43'
        r = aggregate_snapshot(s)
        self.assertIsNone(r.distinct_complaints)
        self.assertEqual(r.open_violations,2)
    def test_unknown_status(self):
        s = fixture(); s['violations'][0]['violationstatus'] = 'unknown'
        self.assertIsNone(aggregate_snapshot(s).open_violations)
    def test_missing_category(self):
        s = fixture(); del s['complaints'][0]['major_category']
        r = aggregate_snapshot(s)
        self.assertEqual(r.distinct_complaints,2)
        self.assertIsNone(r.heating_complaints)
    def test_zero_is_valid(self):
        s = fixture(); s['complaints']=[]; s['violations']=[]
        self.assertEqual(aggregate_snapshot(s).open_violations,0)
    def test_local_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root/'hpd_42.json').write_text(json.dumps(fixture()),encoding='utf-8')
            self.assertEqual(load_building_snapshot('42',root).building_id,'42')
            self.assertEqual(resolve_preset_address('1 test st, Manhattan 10001',root).building_id,'42')
            self.assertEqual(resolve_preset_address('unknown',root).completeness,'unavailable')
            self.assertEqual(load_building_snapshot('../secret',root).completeness,'unavailable')
    def test_conflicting_duplicate(self):
        s=fixture(); s['violations'][1]['violationstatus']='Close'
        self.assertIsNone(aggregate_snapshot(s).open_violations)

class FrozenPublicSnapshotTests(unittest.TestCase):
    """Regression checks against frozen public records, not live conditions."""
    def test_frozen_counts(self):
        expected = {
            '421713': (5081, 63, 36, 93),
            '510711': (0, 0, 0, 0),
            '510865': (0, 0, 0, 0),
        }
        for bid, counts in expected.items():
            with self.subTest(building=bid):
                s = load_building_snapshot(bid)
                self.assertEqual(s.building_id, bid)
                self.assertEqual(s.snapshot_date, '2026-12-05')
                self.assertEqual(s.completeness, 'complete')
                self.assertEqual((s.distinct_complaints, s.open_violations, s.open_class_c, s.heating_complaints), counts)

    def test_query_manifest_counts(self):
        root = Path(__file__).resolve().parents[1] / 'data' / 'snapshots'
        for bid in ('421713', '510711', '510865'):
            with self.subTest(building=bid):
                data = json.loads((root / f'hpd_{bid}.json').read_text(encoding='utf-8'))
                counts = {q['dataset']: q['row_count'] for q in data['queries']}
                self.assertEqual(counts['kj4p-ruqc'], 1)
                self.assertEqual(counts['ygpa-z7cr'], len(data['complaints']))
                self.assertEqual(counts['wvxf-dwi5'], len(data['violations']))
                self.assertTrue(all(str(r['building_id']) == bid for r in data['complaints']))
                self.assertTrue(all(str(r['buildingid']) == bid for r in data['violations']))

    def test_shared_report_preserves_snapshot_date_and_evidence(self):
        report, evidence = load_building_report('421713')
        self.assertEqual(report.status, MatchStatus.MATCHED)
        self.assertEqual(report.snapshot_id, 'hpd_421713')
        self.assertEqual(report.as_of.isoformat(), '2026-12-05')
        self.assertEqual(report.window_start.isoformat(), '2024-12-05')
        self.assertEqual(report.complaint_count, 5081)
        self.assertEqual(report.open_violation_count, 63)
        self.assertEqual(report.open_class_c_count, 36)
        self.assertEqual(report.category_counts['heating_complaints'], 93)
        self.assertEqual(report.evidence_ids, [evidence[0].id])
        self.assertEqual(evidence[0].source_type, SourceType.HPD)
        self.assertIn('not a current safety assessment', evidence[0].text)

    def test_shared_report_fails_closed_for_unknown_snapshot(self):
        report, evidence = load_building_report('../secret')
        self.assertEqual(report.status, MatchStatus.UNAVAILABLE)
        self.assertFalse(report.data_complete)
        self.assertIsNone(report.complaint_count)
        self.assertEqual(evidence, [])


class LiveHPDAdapterTests(unittest.TestCase):
    def transport(self, dataset, params):
        if dataset == BUILDINGS_DATASET:
            return [{
                'buildingid': '421713',
                'boro': 'QUEENS',
                'housenumber': '30-70',
                'streetname': '34 STREET',
                'zip': '11103',
            }]
        if dataset == COMPLAINTS_DATASET and '$group' not in params:
            return [{'complaint_count': '12'}]
        if dataset == COMPLAINTS_DATASET:
            return [
                {'major_category': 'HEAT/HOT WATER', 'complaint_count': '3'},
                {'major_category': 'PLUMBING', 'complaint_count': '4'},
            ]
        if dataset == VIOLATIONS_DATASET:
            return [
                {'violationid': '1', 'class': 'B'},
                {'violationid': '2', 'class': 'C'},
                {'violationid': '2', 'class': 'C'},
            ]
        raise AssertionError(dataset)

    def test_live_address_lookup_builds_cited_report(self):
        report, evidence = load_live_building_report(
            AddressInput(
                house_number='30-70',
                street='34 Street',
                borough='Queens',
                zip_code='11103',
            ),
            transport=self.transport,
            as_of=date(2026, 12, 7),
        )

        self.assertEqual(report.status, MatchStatus.MATCHED)
        self.assertEqual(report.building_id, '421713')
        self.assertEqual(report.complaint_count, 12)
        self.assertEqual(report.category_counts['heating_complaints'], 3)
        self.assertEqual(report.open_violation_count, 2)
        self.assertEqual(report.open_class_c_count, 1)
        self.assertTrue(report.data_complete)
        self.assertEqual(len(evidence), 3)
        self.assertTrue(all(item.url is not None for item in evidence))
        self.assertIn('do not by themselves prove', evidence[1].text)

    def test_live_lookup_fails_closed_when_address_is_not_found(self):
        report, evidence = load_live_building_report(
            AddressInput(
                house_number='1',
                street='UNKNOWN STREET',
                borough='Queens',
                zip_code='11103',
            ),
            transport=lambda _dataset, _params: [],
            as_of=date(2026, 12, 7),
        )

        self.assertEqual(report.status, MatchStatus.NOT_FOUND)
        self.assertFalse(report.data_complete)
        self.assertEqual(evidence, [])

    def test_complaint_outage_preserves_live_violation_result(self):
        def partial_transport(dataset, _params):
            if dataset == BUILDINGS_DATASET:
                return [{
                    'buildingid': '421713',
                    'boro': 'QUEENS',
                    'housenumber': '30-70',
                    'streetname': '34 STREET',
                    'zip': '11103',
                }]
            if dataset == COMPLAINTS_DATASET:
                raise TimeoutError('temporary Socrata outage')
            if dataset == VIOLATIONS_DATASET:
                return [
                    {'violationid': '1', 'class': 'C'},
                    {'violationid': '2', 'class': 'B'},
                ]
            raise AssertionError(dataset)

        report, evidence = load_live_building_report(
            AddressInput(
                house_number='30-70', street='34 Street',
                borough='Queens', zip_code='11103',
            ),
            transport=partial_transport,
            as_of=date(2026, 12, 7),
        )

        self.assertEqual(report.status, MatchStatus.MATCHED)
        self.assertIsNone(report.complaint_count)
        self.assertEqual(report.open_violation_count, 2)
        self.assertEqual(report.open_class_c_count, 1)
        self.assertFalse(report.data_complete)
        self.assertEqual(len(evidence), 2)
        self.assertFalse(any('Complaints live API' in item.source_name for item in evidence))

if __name__ == '__main__': unittest.main()
