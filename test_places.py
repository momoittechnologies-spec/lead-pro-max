import io
import json
from pathlib import Path
import tempfile
import unittest

import identity
from office import connect, seed
import places


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


class _FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.last_req = None
    def open(self, req, timeout=15):
        self.last_req = req
        return _FakeResp(json.dumps(self.payload).encode('utf-8'))


class PlacesConnectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = self.root / 'places.json'
        self.db = connect(':memory:')
        self.addCleanup(self.db.close)
        seed(self.db)
        with self.db:
            identity.add_member(self.db, 'demo', 'ceo', 'CEO User', 'CEO', 'StrongPass1234!')
            identity.add_member(self.db, 'demo', 'exec1', 'Exec User', 'EXECUTIVE', 'StrongPass1234!')
            self.db.execute("UPDATE lead SET permission='BLOCKED' WHERE id='1'")  # Orchid Retail
        self.ceo = dict(self.db.execute("SELECT * FROM member WHERE username='ceo'").fetchone())
        self.exec = dict(self.db.execute("SELECT * FROM member WHERE username='exec1'").fetchone())

    def test_config_masks_key_and_enforces_validation(self):
        self.assertFalse(places.public_status(self.cfg)['configured'])
        with self.assertRaises(ValueError):
            places.save_config('short', 10, self.cfg)
        with self.assertRaises(ValueError):
            places.save_config('AIzaSyTestKey1234567890abcd', 0, self.cfg)
        st = places.save_config('AIzaSyTestKey1234567890abcd', 5, self.cfg)
        self.assertTrue(st['configured'])
        self.assertEqual(st['masked_key'], '••••abcd')
        self.assertNotIn('AIzaSyTestKey1234567890abcd', json.dumps(st))
        self.assertEqual(st['daily_cap'], 5)
        st2 = places.clear_config(self.cfg)
        self.assertFalse(st2['configured'])

    def test_search_respects_roles_budget_and_flags_dupes_dnc(self):
        places.save_config('AIzaSyTestKey1234567890abcd', 2, self.cfg)
        payload = {'places': [
            {
                'id': 'ChIJabc12345',
                'displayName': {'text': 'Sunrise Hospital'},
                'primaryTypeDisplayName': {'text': 'Hospital'},
                'formattedAddress': 'MG Road, Vijayawada',
                'websiteUri': 'https://sunrise.example.org',
                'googleMapsUri': 'https://maps.google.com/?cid=123',
                'rating': 4.5,
                'userRatingCount': 180,
                'businessStatus': 'OPERATIONAL',
            },
            {
                'id': 'ChIJdnc99999',
                'displayName': {'text': 'Orchid Retails Pvt Ltd'},
                'formattedAddress': 'Main Rd',
            },
            {
                'id': 'ChIJdup88888',
                'displayName': {'text': 'Lakeview Clinic'},
                'formattedAddress': 'Park Rd',
            },
        ]}
        op = _FakeOpener(payload)
        with self.assertRaises(PermissionError):
            places.search_places(self.db, self.exec, 'hospitals', cfg_path=self.cfg, opener=op)
        res = places.search_places(self.db, self.ceo, 'hospitals in Vijayawada', 5, cfg_path=self.cfg, opener=op)
        self.assertEqual(op.last_req.get_header('X-goog-api-key'), 'AIzaSyTestKey1234567890abcd')
        self.assertEqual(len(res['results']), 3)
        self.assertEqual(res['results'][0]['rating'], 4.5)
        self.assertEqual(res['results'][1]['dnc_match'], 'Orchid Retail')
        self.assertEqual(res['results'][2]['duplicate_of'], 'Lakeview Clinic')
        self.assertEqual(res['used_today'], 1)
        # Second search hits cap of 2 on third attempt.
        places.search_places(self.db, self.ceo, 'banks in Vijayawada', 5, cfg_path=self.cfg, opener=op)
        with self.assertRaises(ValueError) as ctx:
            places.search_places(self.db, self.ceo, 'hotels in Vijayawada', 5, cfg_path=self.cfg, opener=op)
        self.assertIn('cap reached', str(ctx.exception))

        # Import skips DNC and duplicate, adds Sunrise Hospital as real ORG record.
        imp = places.import_selected(self.db, self.ceo, res['results'])
        self.assertEqual(imp['added'], 1)
        self.assertEqual(imp['skipped_dnc'], ['Orchid Retails Pvt Ltd'])
        self.assertEqual(imp['skipped_dup'], ['Lakeview Clinic'])
        row = self.db.execute("SELECT name,source FROM lead WHERE id='gplaces:ChIJabc12345'").fetchone()
        self.assertEqual((row['name'], row['source']), ('Sunrise Hospital', 'Google Places'))


if __name__ == '__main__':
    unittest.main()
