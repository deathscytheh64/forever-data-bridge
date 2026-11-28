import pathlib
import sys
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfoNotFoundError
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'tools'))
from adapters.auctionator import normalize, resolve_timezone
from adapters.cbor_data import CBORError, loads


class CBORTests(unittest.TestCase):
    def test_blizzard_byte_strings_and_lua_arrays(self):
        self.assertEqual(loads(b'\xa2Am\x19\x01\x00Ah\x80'), {'m': 256, 'h': {}})
        self.assertEqual(loads(b'\xa1ax\x82\x01\x02'), {'x': {1: 1, 2: 2}})

    def test_binary_surrogate_roundtrip(self):
        raw = b'\xa1Aa\x19\xff\x00'
        self.assertEqual(loads(raw.decode('utf-8', 'surrogateescape')), {'a': 65280})

    def test_reject_malformed_and_excessive_inputs(self):
        for raw in [b'\xa1', b'\x01\x01', b'\xbf\xff', b'\xc0\x01', b'\xa2Aa\x01Aa\x02', b'\xfb\x7f\xf0\0\0\0\0\0\0']:
            with self.subTest(raw=raw), self.assertRaises(CBORError):
                loads(raw)
        with self.assertRaises(CBORError):
            loads(b'\x81\x81\x01', max_depth=1)
        with self.assertRaises(CBORError):
            loads(b'\x82\x01\x02', max_items=2)


class MarketTests(unittest.TestCase):
    def market(self, entries, now=1600000000):
        return normalize({'AUCTIONATOR_PRICE_DATABASE': {'__dbversion': 8, 'PvE Alliance': entries}}, now, 'UTC-05:00')[0]

    def test_units_scopes_and_variant_separation(self):
        market = self.market({'2447': {'m': 123, 'h': {'1': 200}, 'a': {'1': 999}},
                              'gr:2447:7': {'m': 10, 'h': {}}, 'p:1': {'m': 1}, 'suffixes': True, 'version': 2})
        self.assertEqual(market['scope']['ruleset'], 'PvE')
        self.assertEqual(market['scope']['faction'], 'Alliance')
        self.assertIsNone(market['scope']['region'])
        prices = {p['db_key']: p for p in market['prices']}
        self.assertEqual(prices['2447']['unit_price_copper'], 123)
        self.assertTrue(prices['2447']['base_item_price'])
        self.assertFalse(prices['gr:2447:7']['base_item_price'])
        self.assertIsNone(prices['p:1']['item_id'])
        self.assertIsNone(prices['2447']['sales_volume'])
        self.assertEqual(prices['2447']['daily_maximum_available'], 999)

    def test_scan_day_is_a_window_not_exact_timestamp(self):
        epoch = int(datetime(2020, 1, 1, tzinfo=resolve_timezone('UTC-05:00')).timestamp())
        p = self.market({'1': {'m': 12, 'h': {'1': 12}}}, epoch + 3 * 86400)['prices'][0]
        self.assertIsNone(p['observed_at'])
        self.assertIsNone(p['age_seconds'])
        self.assertEqual(p['observation_window']['start'], epoch + 86400)
        self.assertEqual(p['age_seconds_range'], {'minimum': 86400, 'maximum': 172800})

    def test_unsupported_and_corrupt_data_fail_closed(self):
        with self.assertRaises(ValueError):
            normalize({'AUCTIONATOR_PRICE_DATABASE': {'__dbversion': 9}}, 0)
        self.assertEqual(normalize({}, 0), [])
        market = self.market(b'bad')
        self.assertEqual(market['completeness'], 'unavailable')
        self.assertEqual(market['prices'], [])
        market = self.market({'1': {'m': 0}, '2': {'m': True}, '3': {'m': 4, 'pending': True}})
        self.assertEqual(market['rejected_entries'], 3)

    def test_cbor_market_and_item_records(self):
        market = self.market(b'\xa1A1\xa2Am\x18\x64Ah\xa1A0\x18\x64')
        self.assertEqual(market['prices'][0]['unit_price_copper'], 100)
        market = self.market({'1': b'\xa1Am\x18\x64'})
        self.assertEqual(market['prices'][0]['unit_price_copper'], 100)

    def test_offsets_work_without_system_timezone_database(self):
        with patch('adapters.auctionator.ZoneInfo', side_effect=ZoneInfoNotFoundError):
            for name, minutes in [('UTC', 0), ('UTC-05:00', -300), ('UTC+05:30', 330)]:
                self.assertEqual(resolve_timezone(name).utcoffset(None), timedelta(minutes=minutes))
            with self.assertRaisesRegex(ValueError, 'January 1, 2020'):
                resolve_timezone('America/New_York')
        for name in ('UTC+24:00', 'UTC-05:99', 'UTC+5:00', 'unknown'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                resolve_timezone(name)

    def test_iana_and_baseline_offset_match(self):
        try:
            resolve_timezone('America/New_York')
        except ValueError:
            self.skipTest('System timezone database unavailable')
        data = {'AUCTIONATOR_PRICE_DATABASE': {'__dbversion': 8, 'PvE Alliance': {'1': {'m': 1, 'h': {'1': 1}}}}}
        iana = normalize(data, 1600000000, 'America/New_York')[0]['prices']
        offset = normalize(data, 1600000000, 'UTC-05:00')[0]['prices']
        self.assertEqual(iana, offset)


if __name__ == '__main__':
    unittest.main()
