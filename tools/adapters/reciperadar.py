"""Allowlisted character observations and Forever-only RecipeRadar references."""
from pathlib import Path
import re

from lua_data import loads
from . import foreverrecipes


def normalize_characters(globals, extracted_at, file_mtime):
    characters = globals.get('RecipeRadarDB', {}).get('characters', {})
    result = []
    for realm, entries in characters.items():
        for name, char in entries.items():
            professions = []
            seen = set()
            for profession, record in char.get('professions', {}).items():
                if not isinstance(record, dict):
                    continue
                # Scanner may persist aliases such as FirstAid and First Aid.
                profession = {'FirstAid': 'First Aid'}.get(profession, profession)
                if profession in seen:
                    continue
                seen.add(profession)
                known = record.get('known', {})
                professions.append({'name': profession, 'skill': record.get('current'),
                                    'max_skill': record.get('max'), 'observed_at': None,
                                    'known_recipe_ids': sorted(k for k, v in known.items() if type(k) is int and v is True),
                                    'known_recipe_names': sorted(k for k, v in known.items() if isinstance(k, str) and v is True),
                                    'source': 'RecipeRadar', 'completeness': 'partial'})
            result.append({'schema_version': '1.0', 'source': 'RecipeRadar',
                           'identity': {'name': name, 'realm': realm or None, 'faction': char.get('faction'),
                                        'class': char.get('class'), 'level': char.get('level'), 'zone': char.get('lastZone') or None},
                           'observed_at': None, 'extracted_at': extracted_at,
                           'source_file_modified_at': file_mtime, 'completeness': 'partial',
                           'limitations': ['RecipeRadar does not save observation timestamps; file modification time is not scan time.',
                                           'Known recipes reflect previously opened profession windows; missing IDs are not proof of unknown recipes.',
                                           'Empty realm keys are unresolved; do not merge characters by short name alone.'],
                           'professions': sorted(professions, key=lambda x: x['name'])})
    return result


def _table(path):
    if not path.exists():
        return {}
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Reference file exceeds size limit')
    text = path.read_text(encoding='utf-8')
    match = re.search(r'^RR_DATA\["(?:skills|items)"\]\["[A-Za-z ]+"\]\s*=\s*', text, re.M)
    if not match:
        raise ValueError('Unsupported RecipeRadar reference layout')
    return loads('DATA = ' + text[match.end():])['DATA']


def _json_data(value):
    if isinstance(value, dict):
        if value and set(value) == set(range(1, len(value)+1)):
            return [_json_data(value[i]) for i in range(1, len(value)+1)]
        return {str(k): _json_data(v) for k, v in value.items()}
    return value


def load_reference(addon_root):
    """Merge ForeverRecipes reagent facts with Forever-only acquisition records."""
    root = Path(addon_root)
    references = {r['recipe_id']: r for r in foreverrecipes.load_reference(root)}
    rr = root / 'RecipeRadar/Database/Forever'
    for path in sorted(rr.glob('*/skills.lua')):
        items = {r['id']: r for r in foreverrecipes.sequence(_table(path.with_name('items.lua'))) if isinstance(r, dict) and 'id' in r}
        for record in foreverrecipes.sequence(_table(path)):
            if not isinstance(record, dict) or type(record.get('id')) is not int:
                continue
            rid = record['id']
            recipe = references.setdefault(rid, {
                'recipe_id': rid, 'name': record.get('name', {}).get('English'),
                'profession': {'FirstAid': 'First Aid'}.get(path.parent.name, path.parent.name),
                'required_skill': record.get('min_skill'), 'output_item_id': record.get('item_id'),
                'output_quantity_min': None, 'output_quantity_max': None, 'output_quantity_expected': None,
                'reagents': None, 'recipe_item_ids': foreverrecipes.sequence(record.get('items')),
                'acquisition': {}, 'source': 'RecipeRadar installed Forever reference',
                'observed_at': None, 'limitations': ['Reference data, not a character observation; reagent quantities and output counts unavailable.']})
            acquisition = recipe['acquisition']
            acquisition['reciperadar'] = {
                'special_action': record.get('special_action'),
                'recipe_items': [{'item_id': iid, **{field: _json_data(items.get(iid, {}).get(field))
                                  for field in ('vendors', 'quests', 'drops', 'objects', 'reputation', 'special_action')}}
                                 for iid in foreverrecipes.sequence(record.get('items'))]}
    return sorted(references.values(), key=lambda r: r['recipe_id'])
