"""Auctionator 354/v8 adapter verified against the installed Forever sources.

Only reads price database globals. Posting histories, searches and vendor sell
prices are deliberately not exported. A base key can represent a gear aggregate;
base_item_price is not a promise that an exact equipment variant is available.
"""
from datetime import datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .cbor_data import CBORError, loads as decode_cbor


def resolve_timezone(name):
    """Resolve IANA names or explicit UTC offsets without requiring a zone database.

    Fixed offsets describe the January 1, 2020 Auctionator epoch, not today's
    daylight-saving offset. No missing IANA zone silently falls back to UTC.
    """
    if name == 'UTC':
        return timezone.utc
    match = re.fullmatch(r'UTC([+-])(\d{2}):(\d{2})', name)
    if match:
        hours, minutes = int(match[2]), int(match[3])
        if hours > 23 or minutes > 59:
            raise ValueError('UTC offset must have hours 00–23 and minutes 00–59')
        offset = timedelta(hours=hours, minutes=minutes)
        return timezone(offset if match[1] == '+' else -offset)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError('Unknown or unavailable scan timezone. Use an installed IANA '
                         'name, UTC, or UTC-05:00 with your local offset on January 1, 2020.') from None


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _table(value):
    if isinstance(value, (str, bytes)):
        value = decode_cbor(value)
    if not isinstance(value, dict):
        raise ValueError('Expected a price table')
    return value


def _scope(key):
    match = re.fullmatch(r'(PvE|PvP|RPPvP|RP|HC) (Alliance|Horde|Neutral)', key)
    if match:
        ruleset, faction = match.groups()
        return {'key': key, 'region': None, 'ruleset': ruleset,
                'realm_type': {'PvE': 'Normal', 'HC': 'Hardcore'}.get(ruleset, ruleset),
                'faction': faction, 'realm': None, 'neutral_auction_house': None}
    return {'key': key, 'region': None, 'ruleset': None, 'faction': None,
            'realm': None, 'neutral_auction_house': None}


def normalize(globals, extracted_at, timezone_name='America/New_York'):
    """Return one normalized market per saved scope; unsupported data fails closed.

    observed_at remains None: Auctionator stores day buckets, not per-item scan
    timestamps. observation_window is computed using the explicit timezone of
    the machine that wrote the database (not a timezone encoded by Auctionator).
    """
    database = globals.get('AUCTIONATOR_PRICE_DATABASE')
    if database is None:
        return []
    if not isinstance(database, dict):
        raise ValueError('Auctionator database must be a table')
    if database.get('__dbversion') != 8:
        raise ValueError('Unsupported Auctionator database version (expected 8)')
    epoch = int(datetime(2020, 1, 1, tzinfo=resolve_timezone(timezone_name)).timestamp())
    markets = []
    for scope_key, raw in sorted(database.items(), key=lambda kv: str(kv[0])):
        if scope_key == '__dbversion':
            continue
        if not isinstance(scope_key, str):
            raise ValueError('Invalid Auctionator scope key')
        market = {
            'schema_version': '1.0', 'source': 'Auctionator',
            'source_database_version': 8, 'extracted_at': extracted_at,
            'observed_at': None, 'completeness': 'partial', 'scope': _scope(scope_key),
            'prices': [], 'limitations': [
                'Asking prices, not completed sales; sales volume is unknown.',
                'Available is a daily maximum aggregate, not stock at the minimum price.',
                'Exact scan timestamps are unavailable; day windows assume scan_timezone.',
                'Region and neutral auction house identity are not encoded in this database.',
                'Item names are absent; base gear keys may aggregate variants.',
                'Auctionator vendor cache is a sell-price cache, not reagent purchase costs.',
            ], 'scan_timezone': timezone_name, 'rejected_entries': 0,
        }
        try:
            table = _table(raw)
        except (CBORError, ValueError) as exc:
            market['completeness'] = 'unavailable'
            market['limitations'].append('Market decode failed: ' + str(exc))
            markets.append(market)
            continue
        for key, raw_entry in table.items():
            if key in ('version', 'suffixes'):
                continue
            key = str(key)
            try:
                entry = _table(raw_entry)
                if entry.get('pending'):
                    raise ValueError('Pending migration')
                price = entry.get('m')
                if not _integer(price) or price <= 0:
                    raise ValueError('Invalid unit price')
                history = entry.get('h', {})
                if not isinstance(history, dict):
                    raise ValueError('Invalid price history')
                days = [int(day) for day in history if str(day).isdigit()]
                day = max(days) if days else None
                start = epoch + day * 86400 if day is not None else None
                end = start + 86400 if start is not None else None
                base = re.fullmatch(r'[1-9][0-9]*', key)
                variant = re.fullmatch(r'(?:gr|g):([1-9][0-9]*):.+', key)
                item_id = int(key) if base else int(variant.group(1)) if variant else None
                available_history = entry.get('a', {})
                available = available_history.get(str(day), available_history.get(day)) if isinstance(available_history, dict) else None
                market['prices'].append({
                    'item_id': item_id, 'item_name': None, 'db_key': key,
                    'base_item_price': bool(base), 'unit_price_copper': price,
                    'price_kind': 'last_seen_minimum_asking_unit_price',
                    'observed_at': None, 'last_observed_day': day,
                    'observation_window': {'start': start, 'end_exclusive': end} if start is not None else None,
                    'age_seconds': None,
                    'age_seconds_range': {'minimum': max(0, extracted_at - end), 'maximum': max(0, extracted_at - start)} if start is not None and start <= extracted_at else None,
                    'timestamp_in_future': bool(start is not None and start > extracted_at),
                    'daily_maximum_available': available if _integer(available) and available >= 0 else None,
                    'sales_volume': None,
                })
            except (CBORError, ValueError, TypeError):
                market['rejected_entries'] += 1
        market['prices'].sort(key=lambda p: p['db_key'])
        markets.append(market)
    return markets
