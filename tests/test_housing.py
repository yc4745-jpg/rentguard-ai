import json
import tempfile
import unittest
from pathlib import Path
from rentguard.housing import aggregate_snapshot, load_building_snapshot, resolve_preset_address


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

if __name__ == '__main__': unittest.main()
