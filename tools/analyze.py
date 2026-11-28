#!/usr/bin/env python3
"""Local character reports. Monetary values are integer copper."""
import argparse
import json
from pathlib import Path
import time

from profit import analyze_recipe

ROOT = Path(__file__).resolve().parents[1]


def select_character(data, selector=None):
    chars = data.get('characters', [])
    if selector:
        chars = [c for c in chars if selector.casefold() in {
            str(c.get('character_id', '')).casefold(),
            str(c['identity'].get('name', '')).casefold(),
            str(c['identity'].get('full_name', '')).casefold()}]
    if not chars:
        raise ValueError('No matching character snapshot. Log into that character, open professions, /fdb scan, /reload, then extract.')
    # Prefer independently observed bridge records to undated RecipeRadar records.
    observed = [c for c in chars if c.get('observed_at') is not None]
    if observed:
        chars = observed
    if selector and len(chars) > 1:
        raise ValueError('Ambiguous character; select an exact character_id from the characters report.')
    if not selector and len(chars) > 1 and not observed:
        raise ValueError('No character has an observation timestamp. Pass --character NAME explicitly.')
    return max(chars, key=lambda c: c.get('observed_at') or 0)


def inventory_counts(character, include_bank=False):
    inventory = character.get('inventory') or {}
    selected = [inventory.get('bags')]
    if include_bank:
        selected.append(inventory.get('bank'))
    if any(not isinstance(s, dict) or not s.get('complete') for s in selected):
        return None
    totals = {}
    for snapshot in selected:
        for item in snapshot.get('items', []):
            item_id, quantity = item.get('item_id'), item.get('quantity')
            if type(item_id) is not int or type(quantity) is not int or quantity < 0:
                return None
            totals[item_id] = totals.get(item_id, 0) + quantity
    return totals


def select_market(data, character, key=None):
    markets = [m for m in data.get('markets', []) if m.get('account_scope') == character.get('account_scope')]
    expected = key or character.get('market_key')
    if expected:
        markets = [m for m in markets if m['scope']['key'] == expected]
    else:
        markets = [m for m in markets if m['scope'].get('faction') == character['identity'].get('faction')]
    if len(markets) != 1:
        raise ValueError('Market scope missing or ambiguous; pass --market with an exact exported scope key.')
    return markets[0]


def known_recipes(data, character, profession=None):
    refs = {r['recipe_id']: r for r in data.get('recipes', [])}
    result = []
    for p in character.get('professions', []):
        if profession and p['name'].casefold() != profession.casefold():
            continue
        live = {r['recipe_id']: r for r in p.get('recipes', [])}
        for rid in p.get('known_recipe_ids', []):
            recipe = dict(refs.get(rid, {'recipe_id': rid, 'profession': p['name']}))
            # Preserve the reference if the API could only expose a recipe name.
            recipe.update({k: v for k, v in live.get(rid, {}).items() if v is not None})
            if live.get(rid, {}).get('output_quantity_min') is not None:
                recipe.pop('output_quantity_expected', None)
            recipe['profession_observed_at'] = p.get('observed_at')
            result.append(recipe)
    return result


def freshness(character, now, threshold):
    def age(timestamp):
        return {'observed_at': timestamp, 'age_seconds': None if timestamp is None else max(0, now-timestamp),
                'status': 'unknown' if timestamp is None else ('stale' if now-timestamp > threshold else 'recent')}
    inv = character.get('inventory') or {}
    return {'character': age(character.get('observed_at')),
            'bags': age((inv.get('bags') or {}).get('observed_at')),
            'bank': age((inv.get('bank') or {}).get('observed_at')),
            'professions': {p['name']: age(p.get('observed_at')) for p in character.get('professions', [])}}


def profit_report(data, character, args):
    market = select_market(data, character, args.market)
    entries = {p['item_id']: p for p in market['prices'] if p.get('base_item_price') and p.get('item_id')}
    prices = {iid: p['unit_price_copper'] for iid, p in entries.items()}
    inventory = inventory_counts(character, args.include_bank)
    vendor_prices = {}
    if args.vendor_prices:
        vendor_prices = {int(k): v for k, v in json.loads(args.vendor_prices.read_text()).items()}
    result = []
    for recipe in known_recipes(data, character, args.profession):
        row = analyze_recipe(recipe, prices, inventory, args.commission, vendor_prices)
        row['profession_observed_at'] = recipe.get('profession_observed_at')
        ids = [recipe.get('output_item_id')] + [r.get('item_id') for r in recipe.get('reagents') or []]
        now = int(time.time())
        row['price_observations'] = {str(i): {'last_observed_day': entries[i].get('last_observed_day'),
            'observation_window': entries[i].get('observation_window'),
            'age_seconds_range': ({'minimum': max(0, now-entries[i]['observation_window']['end_exclusive']),
                                   'maximum': max(0, now-entries[i]['observation_window']['start'])}
                                  if entries[i].get('observation_window') and entries[i]['observation_window']['start'] <= now else None)} for i in ids if i in entries}
        # Recalculate freshness at analysis time; an old export must age naturally.
        row['stale_price_item_ids'] = [i for i in ids if i in entries and
            (not entries[i].get('observation_window') or
             entries[i]['observation_window']['start'] > now or
             now - entries[i]['observation_window']['start'] > args.max_age_hours * 3600)]
        result.append(row)
    result.sort(key=lambda r: (r.get('net_profit_copper') is not None, r.get('net_profit_copper') or 0), reverse=True)
    return {'market_scope': market['scope'],
            'scope_selection': 'observed or explicitly selected' if args.market or character.get('market_key') else 'only matching faction scope in this account; realm/region not independently observed',
            'inventory_scope': 'bags and last observed bank' if args.include_bank else 'bags',
            'commission': args.commission, 'commission_source': 'user-configurable assumption; verify market fee',
            'sales_volume': None, 'recipe_count': len(result), 'recipes': result[:args.limit] if args.limit else result,
            'limitations': ['Conditional asking-price estimates; deposits, relisting losses, liquidity and talent bonuses are not modeled.',
                            'Stale or undated inputs do not establish what can be crafted or sold right now.']}


def missing_recipes(data, character, profession=None):
    profs = {p['name'].casefold(): p for p in character.get('professions', [])}
    result = []
    for recipe in data.get('recipes', []):
        p = profs.get(recipe['profession'].casefold())
        if not p or profession and p['name'].casefold() != profession.casefold():
            continue
        if recipe['recipe_id'] in p.get('known_recipe_ids', []):
            continue
        skill = p.get('skill')
        required = recipe.get('required_skill')
        result.append(dict(recipe, learning_status='not in saved known list; may be stale or incomplete',
                           meets_skill_requirement=None if skill is None or required is None else skill >= required,
                           acquisition_eligible=None))
    return result


def commerce_report(data, character, reference_path=None):
    currencies = character.get('currencies', [])
    favor = next((c.get('quantity') for c in currencies if c.get('currency_id') == 3402), None)
    rep = character.get('reputation', [])
    candidates = []
    for recipe in missing_recipes(data, character):
        vendors = [v for v in recipe.get('acquisition', {}).get('vendors', []) if v.get('favor_cost') is not None]
        if vendors:
            candidates.append({'recipe_id': recipe['recipe_id'], 'name': recipe.get('name'),
                'profession': recipe['profession'], 'required_skill': recipe.get('required_skill'),
                'meets_skill_requirement': recipe['meets_skill_requirement'],
                'vendors': vendors, 'minimum_favor_cost': min(v['favor_cost'] for v in vendors),
                'affordable': None if favor is None else favor >= min(v['favor_cost'] for v in vendors),
                'eligible': None, 'source': recipe['source'],
                'limitation': 'Current stock, reputation, known status and other gates need verification; Favor alone does not establish eligibility.'})
    manual = None
    if reference_path:
        manual = json.loads(reference_path.read_text())
        if manual.get('source') != 'manual':
            raise ValueError('Commerce reference must identify source="manual".')
        counts = inventory_counts(character)
        orders = []
        for order in manual.get('orders', []):
            needs = order.get('required_items')
            valid = isinstance(needs, list) and bool(needs) and all(
                isinstance(r, dict) and type(r.get('item_id')) is int and r['item_id'] > 0 and
                type(r.get('quantity')) is int and r['quantity'] > 0 for r in needs)
            completable = None if counts is None or not valid else all(counts.get(r['item_id'], 0) >= r['quantity'] for r in needs)
            orders.append(dict(order, materials_available=completable, availability='manual reference; not observed active'))
        manual = dict(manual, orders=orders)
    return {'favor': favor, 'reputation': rep, 'available_orders': None, 'active_orders': None,
            'recipe_candidates': candidates, 'manual_reference': manual,
            'limitations': ['No verified direct Commerce order API found in installed addons.',
                            'Open relevant windows, /fdb scan and /reload for currency/reputation; order details may need manual reference.',
                            'No purchase recommendation is confirmed while eligibility inputs are unknown.']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['characters', 'inventory', 'professions', 'profits', 'recipes', 'commerce', 'quests', 'equipment', 'talents', 'statistics'])
    p.add_argument('--data', type=Path, default=ROOT/'data/latest.json')
    p.add_argument('--character')
    p.add_argument('--profession')
    p.add_argument('--market')
    p.add_argument('--commission', type=float, default=0.05)
    p.add_argument('--max-age-hours', type=float, default=24)
    p.add_argument('--limit', type=int, default=10, help='0 for all')
    p.add_argument('--include-bank', action='store_true')
    p.add_argument('--all-characters', action='store_true')
    p.add_argument('--missing', action='store_true')
    p.add_argument('--vendor-prices', type=Path, help='Explicit verified purchase price map: item ID to integer copper')
    p.add_argument('--reference', type=Path, help='Optional manual Commerce reference JSON')
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    try:
        if not 0 <= a.commission < 1 or a.max_age_hours < 0 or a.limit < 0:
            raise ValueError('Commission must be in [0,1); age and limit must be nonnegative.')
        data = json.loads(a.data.read_text())
        if data.get('schema_version') != '1.0':
            raise ValueError('Unsupported export schema version.')
        now = int(time.time())
        if a.command == 'characters':
            report = [{'character_id': c['character_id'], 'identity': c['identity'],
                       'source': c['source'], 'freshness': freshness(c, now, a.max_age_hours*3600)} for c in data['characters']]
        elif a.command == 'inventory' and a.all_characters:
            report = [{'character_id': c['character_id'], 'identity': c['identity'],
                       'inventory': c.get('inventory'), 'counts': inventory_counts(c, a.include_bank),
                       'freshness': freshness(c, now, a.max_age_hours*3600)} for c in data['characters']]
        else:
            c = select_character(data, a.character)
            report = {'character_id': c['character_id'], 'identity': c['identity'],
                      'freshness': freshness(c, now, a.max_age_hours*3600), 'limitations': c.get('limitations', []),
                      'dataset_status': c.get('dataset_status', {}), 'extraction_warnings': data.get('warnings', [])}
            if a.command == 'profits':
                report['result'] = profit_report(data, c, a)
            elif a.command == 'recipes':
                rows = missing_recipes(data, c, a.profession) if a.missing else known_recipes(data, c, a.profession)
                report['result'] = rows[:a.limit] if a.limit else rows
            elif a.command == 'commerce':
                report['result'] = commerce_report(data, c, a.reference)
            else:
                report['result'] = c.get(a.command)
                if report['result'] is None:
                    report['refresh_required'] = 'Dataset unavailable. /fdb scan, /reload, then run extract.py; open bank/profession windows when relevant.'
        if a.json:
            print(json.dumps(report, indent=2, allow_nan=False))
        else:
            print_human(a.command, report)
    except (OSError, ValueError, KeyError, TypeError) as error:
        # Do not echo local account paths from OS exception text.
        p.exit(2, 'Error: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__ + '; check input schema/path and run extract.py') + '\n')


def print_human(command, report):
    if isinstance(report, list):
        for row in report:
            identity = row['identity']
            print('%s [%s] — %s' % (identity.get('full_name') or identity.get('name'), row['character_id'], row.get('source', 'inventory')))
            if command == 'inventory':
                print('  ' + ('Inventory unavailable' if row['counts'] is None else '%d distinct items; keep each character/storage scope separate' % len(row['counts'])))
        return
    print(report['identity'].get('full_name') or report['identity'].get('name'))
    print('Freshness: ' + report['freshness']['character']['status'] + '; disk snapshots, not live data.')
    result = report.get('result')
    if command == 'profits':
        print('Market: %s; commission %.1f%% (assumed); all money in copper.' % (result['market_scope']['key'], result['commission']*100))
        for row in result['recipes']:
            print('  %s: net profit %s; crafts from inventory %s; missing-material cost %s%s' %
                  (row.get('name') or row['recipe_id'], row.get('net_profit_copper'), row.get('crafts_possible'), row.get('missing_materials_cost_copper'),
                   '; stale/unknown price age' if row['stale_price_item_ids'] else ''))
        print('Conditional estimates from saved snapshots; check each dataset timestamp. Sales volume is unknown.')
    elif command == 'professions':
        for row in result or []:
            print('  %s %s/%s; %d known IDs; observed_at=%s' % (row['name'], row.get('skill'), row.get('max_skill'), len(row.get('known_recipe_ids', [])), row.get('observed_at')))
    elif command == 'commerce':
        print("Merchant's Favor: %s; %d recipe candidates; purchase eligibility unconfirmed." % (result['favor'], len(result['recipe_candidates'])))
        print('Orders unavailable through verified APIs; --reference accepts a manual dataset. Use --json for candidate details.')
    elif command == 'inventory':
        for scope in ('bags', 'bank'):
            s = (result or {}).get(scope)
            print('  %s: %s' % (scope, 'unobserved' if s is None else '%d item stacks, observed_at=%s, complete=%s' % (len(s.get('items', [])), s.get('observed_at'), s.get('complete'))))
    elif isinstance(result, list):
        for row in result:
            print('  ' + str(row.get('name') or row.get('recipe_id') or row))
    else:
        print(json.dumps(result, indent=2))
    if report.get('refresh_required'):
        print(report['refresh_required'])


if __name__ == '__main__':
    main()
