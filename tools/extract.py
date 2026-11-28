#!/usr/bin/env python3
"""Read allowlisted SavedVariables and installed reference tables, never Lua code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

from lua_data import load, LuaDataError
from adapters import auctionator, reciperadar

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INSTALL = Path('/Applications/World of Warcraft/_forever_')
LIST_FIELDS = {'professions', 'known_recipe_ids', 'recipes', 'equipment', 'reputation',
               'currencies', 'items', 'containers', 'reagents', 'limitations', 'active',
               'completed', 'completed_ids', 'objectives', 'trees', 'talents', 'nodes', 'unsupported', 'unavailable'}


def plain(value, field=None):
    if isinstance(value, dict):
        if field in LIST_FIELDS and (not value or all(isinstance(k, int) for k in value)):
            return [plain(v) for _, v in sorted(value.items())]
        if field == 'limitations':
            return [str(k) for k, v in value.items() if v]
        return {str(k): plain(v, str(k)) for k, v in value.items()}
    return value


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.fdb-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, ensure_ascii=True, indent=2, allow_nan=False)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_saved(path, warnings):
    if not path.is_file():
        return {}
    try:
        before = path.stat()
        result = load(path)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('file changed during extraction; retry after /reload')
        return result
    except (OSError, ValueError) as error:
        # Do not print paths containing account identifiers or source excerpts.
        warnings.append('%s could not be read (%s)' % (path.name, type(error).__name__))
        return {}


def merge_characters(existing, bridge, account_label):
    result = list(existing)
    for snapshot in bridge.values():
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get('identity'), dict):
            continue
        char = plain(snapshot)
        identity = char['identity']
        matches = [c for c in result if c['identity'].get('name') == identity.get('name')
                   and c['identity'].get('realm')
                   and c['identity'].get('realm') == identity.get('realm')]
        if len(matches) == 1:
            old = matches[0]
            by_name = {p['name']: p for p in old.get('professions', [])}
            for prof in char.get('professions', []):
                prior = by_name.get(prof['name'], {})
                # A skill-only bridge update must not erase RecipeRadar's known list.
                if prof.get('observed_at') is None:
                    merged = dict(prior)
                    merged.update({k: v for k, v in prof.items()
                                   if k not in ('known_recipe_ids', 'recipes', 'observed_at')})
                    by_name[prof['name']] = merged
                else:
                    by_name[prof['name']] = prof
            char['professions'] = list(by_name.values())
            result.remove(old)
        result.append(char)
    for char in result:
        char['account_scope'] = account_label
        char.setdefault('schema_version', '1.0')
        char.setdefault('inventory', {'bags': None, 'bank': None})
        char.setdefault('limitations', [])
        char.setdefault('observed_at', None)
        char.setdefault('completeness', 'partial')
        ident = char['identity']
        # A folder identifier is neither a client realm name nor a scan timestamp.
        identity_key = '|'.join(str(ident.get(k) or '') for k in ('name', 'full_name', 'realm'))
        char['character_id'] = hashlib.sha256((account_label + identity_key).encode()).hexdigest()[:16]
    return result


def extract(install, extracted_at, region='US', scan_timezone='America/New_York'):
    warnings, characters, markets = [], [], []
    account_root = install / 'WTF' / 'Account'
    accounts = sorted(p for p in account_root.iterdir() if p.is_dir()
                      and (p / 'SavedVariables').is_dir()) if account_root.is_dir() else []
    for index, account in enumerate(accounts, 1):
        label = 'local-account-%d' % index
        saved = account / 'SavedVariables'
        rr_path = saved / 'RecipeRadar.lua'
        try:
            rr = reciperadar.normalize_characters(
                read_saved(rr_path, warnings), extracted_at,
                int(rr_path.stat().st_mtime) if rr_path.exists() else None)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            rr = []
            warnings.append('RecipeRadar character layout is unsupported or incomplete.')
        bridge = read_saved(saved / 'ForeverDataBridge.lua', warnings).get('ForeverDataBridgeDB', {})
        if not isinstance(bridge, dict) or not isinstance(bridge.get('characters', {}), dict):
            warnings.append('ForeverDataBridge layout is unsupported.')
            bridge = {}
        if bridge and bridge.get('schema_version') != '1.0':
            warnings.append('ForeverDataBridge schema version is unsupported.')
            bridge = {}
        merged = merge_characters(rr, bridge.get('characters', {}), label)
        for char in merged:
            char['extracted_at'] = extracted_at
            char.setdefault('region_context', {'value': region, 'source': 'local configuration'})
            if char.get('source') != 'ForeverDataBridge':
                char['limitations'].append('Inventory, bank, currency, reputation and exact scan time need ForeverDataBridge.')
        characters.extend(merged)
        raw = read_saved(saved / 'Auctionator.lua', warnings)
        if raw:
            try:
                account_markets = auctionator.normalize(raw, extracted_at, scan_timezone)
                for market in account_markets:
                    market['account_scope'] = label
                    market['region_context'] = {'value': region, 'source': 'local configuration'}
                markets.extend(account_markets)
            except ValueError as error:
                warnings.append('Auctionator normalization failed (%s)' % type(error).__name__)
    addons = install / 'Interface' / 'AddOns'
    try:
        recipes = reciperadar.load_reference(addons)
    except (OSError, ValueError) as error:
        recipes = []
        warnings.append('Recipe references unavailable (%s)' % type(error).__name__)
    return {'schema_version': '1.0', 'source': 'local persisted SavedVariables and installed addon references',
            'extracted_at': extracted_at, 'observed_at': None, 'completeness': 'partial',
            'limitations': ['Disk snapshots are not live. /reload or normal logout flushes SavedVariables.',
                            'Asking prices do not establish sales, available quantity at minimum price, or sales volume.'],
            'characters': characters, 'markets': markets, 'recipes': recipes, 'warnings': warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', type=Path, default=DEFAULT_INSTALL)
    parser.add_argument('--output', type=Path, default=ROOT / 'data')
    parser.add_argument('--region', default='US', help='User-supplied context, not inferred from account credentials')
    parser.add_argument('--scan-timezone', default='America/New_York')
    parser.add_argument('--json', action='store_true', help='Print concise extraction manifest as JSON')
    args = parser.parse_args()
    if not (args.install / 'Interface' / 'AddOns').is_dir():
        parser.error('Installation not found; pass --install pointing to the _forever_ directory')
    now = int(time.time())
    result = extract(args.install, now, args.region, args.scan_timezone)
    # Immutable normalized snapshots preserve evidence; latest.json is an atomic pointer copy.
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(now))
    digest = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()[:10]
    archive = args.output / 'snapshots' / (stamp + '-' + digest + '.json')
    if not archive.exists():
        atomic_json(archive, result)
    atomic_json(args.output / 'latest.json', result)
    for char in result['characters']:
        atomic_json(args.output / 'characters' / (char['character_id'] + '.json'), char)
    for i, market in enumerate(result['markets']):
        atomic_json(args.output / 'market' / ('market-%d.json' % i), market)
    summary = {'characters': len(result['characters']), 'markets': len(result['markets']),
               'prices': sum(len(m['prices']) for m in result['markets']), 'recipes': len(result['recipes']),
               'output': str(args.output / 'latest.json'), 'warnings': result['warnings']}
    print(json.dumps(summary, indent=2) if args.json else
          'Exported {characters} characters, {prices} prices, {recipes} recipe references to {output}'.format(**summary))
    if not args.json:
        for warning in summary['warnings']:
            print('Warning: ' + warning)


if __name__ == '__main__':
    main()
