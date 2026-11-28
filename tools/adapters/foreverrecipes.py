"""Read installed ForeverRecipes literal reference tables; never run addon code."""
from pathlib import Path
import re

from lua_data import loads

PROFESSIONS = {129: 'First Aid', 164: 'Blacksmithing', 165: 'Leatherworking',
               171: 'Alchemy', 182: 'Herbalism', 185: 'Cooking', 186: 'Mining',
               197: 'Tailoring', 202: 'Engineering', 333: 'Enchanting',
               356: 'Fishing', 393: 'Skinning', 40: 'Poisons'}
LIMITATIONS = ['Installed reference data, not a character observation.',
               'Source generated for client 1.60.1.70938; installed client may be newer.',
               'Source includes provisional author observations and CMaNGOS reference facts.',
               'Expected output excludes character talent bonuses; output range and cooldown unknown.']


def sequence(value):
    return [value[k] for k in sorted(value) if type(k) is int] if isinstance(value, dict) else []


def literal_tables(path, prefix='ns.'):
    """Accept only the generated layout: named table with closing brace at column 1.

    Extracted right hand sides still pass through the strict data parser. Any
    functions, expressions, or code within a purported table are rejected.
    """
    path = Path(path)
    if not path.exists():
        return {}
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Reference file exceeds size limit')
    text = path.read_text(encoding='utf-8')
    pattern = r'^' + re.escape(prefix) + r'(\w+)\s*=\s*(\{.*?^\})'
    return {m.group(1): loads('DATA = ' + m.group(2))['DATA']
            for m in re.finditer(pattern, text, re.M | re.S)}


def _root(addon_root):
    root = Path(addon_root)
    return root if root.name == 'ForeverRecipes' else root / 'ForeverRecipes'


def _npc(npc_id, npcs):
    row = npcs.get(npc_id, {})
    return {'npc_id': npc_id, 'name': row.get(1),
            'faction': {'A': 'Alliance', 'H': 'Horde'}.get(row.get(2)),
            'locations': [{'zone': loc.get(1), 'map_id': loc.get(2),
                           'x': loc.get(3), 'y': loc.get(4),
                           'approximate': loc.get('approximate', False)}
                          for loc in sequence(row)[2:] if isinstance(loc, dict)]}


def load_reference(addon_root):
    root = _root(addon_root)
    data = literal_tables(root / 'Data/Recipes.lua')
    sources = literal_tables(root / 'Data/Sources.lua')
    npcs = literal_tables(root / 'Data/Npcs.lua').get('Npcs', {})
    result = []
    for recipe_id, row in data.get('Recipes', {}).items():
        if type(recipe_id) is not int or not isinstance(row, dict):
            continue
        output = row.get(4) if isinstance(row.get(4), dict) else {}
        thresholds = row.get(2) if isinstance(row.get(2), dict) else {}
        ingredients = sequence(row.get(3))
        meta = data.get('RecipeMeta', {}).get(recipe_id, {})
        recipe_items = sequence(data.get('RecipeItems', {}).get(recipe_id))
        if not recipe_items and type(row.get(5)) is int:
            recipe_items = [row[5]]
        vendors = []
        for item_id in recipe_items:
            costs = sources.get('RecipeVendorCosts', {}).get(item_id, {})
            for npc_id in sequence(sources.get('Sellers', {}).get(item_id)):
                cost = costs.get(npc_id)
                favor = re.fullmatch(r"([\d,]+) Merchant's Favor", cost) if isinstance(cost, str) else None
                vendors.append(dict(_npc(npc_id, npcs), recipe_item_id=item_id,
                                    cost_text=cost, favor_cost=int(favor[1].replace(',', '')) if favor else None,
                                    reputation_requirement=None))
        reagents = None
        if isinstance(row.get(3), dict) and len(ingredients) % 2 == 0:
            reagents = [{'item_id': ingredients[i], 'quantity': ingredients[i+1],
                         'name': data.get('ItemNames', {}).get(ingredients[i])}
                        for i in range(0, len(ingredients), 2)]
        result.append({'recipe_id': recipe_id, 'name': data.get('RecipeNames', {}).get(recipe_id),
                       'profession': PROFESSIONS.get(row.get(1), str(row.get(1))),
                       'profession_id': row.get(1),
                       'required_skill': thresholds.get(1) if meta.get('requirementKnown') else None,
                       'skill_thresholds': sequence(thresholds) if meta.get('thresholdsKnown') else None,
                       'minimum_character_level': meta.get('minCharacterLevel'),
                       'output_item_id': output.get(1), 'output_item_name': data.get('ItemNames', {}).get(output.get(1)),
                       'output_quantity_expected': output.get(2),
                       'output_quantity_min': None, 'output_quantity_max': None,
                       'reagents': reagents, 'recipe_item_ids': recipe_items,
                       'acquisition': {'vendors': vendors,
                                       'trainer_npc_ids': [x.get(1) for x in sequence(sources.get('Trainers', {}).get(recipe_id)) if isinstance(x, dict)],
                                       'reputation_requirement': None},
                       'source': 'ForeverRecipes installed reference', 'observed_at': None,
                       'limitations': list(LIMITATIONS)})
    return sorted(result, key=lambda r: r['recipe_id'])


def load_vendor_reference(addon_root):
    """Return bundle prices, not guessed discounted character buy prices."""
    sources = literal_tables(_root(addon_root) / 'Data/Sources.lua')
    result = []
    for item_id, sellers in sources.get('VendorSellers', {}).items():
        result.append({'item_id': item_id, 'source': 'ForeverRecipes installed reference',
                       'observed_at': None, 'sellers': [
                           {'npc_id': s.get('npc', s.get(1)),
                            'bundle_price_copper': s.get('price', s.get(2)),
                            'bundle_quantity': s.get('stack', s.get(3, 1)),
                            'faction': {'A': 'Alliance', 'H': 'Horde'}.get(s.get('faction')),
                            'reputation_faction_id': s.get('repFactionID', s.get(4)),
                            'faction_group': s.get('factionGroup', s.get(5)),
                            'enemy_group': s.get('enemyGroup', s.get(6))}
                           for s in sequence(sellers) if isinstance(s, dict)],
                       'limitations': ['Undiscounted bundle prices; eligibility, stock, reputation and talent discounts require verification.']})
    return result
