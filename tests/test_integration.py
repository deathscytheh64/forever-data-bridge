import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from extract import merge_characters, plain, atomic_json, extract
from analyze import inventory_counts, select_character, select_market, known_recipes, freshness, commerce_report
from install import install


class IntegrationTests(unittest.TestCase):
    def test_unobserved_inventory_is_not_empty(self):
        self.assertIsNone(inventory_counts({}))
        c = {'inventory': {'bags': {'complete': True, 'items': []}}}
        self.assertEqual(inventory_counts(c), {})
        self.assertIsNone(inventory_counts(c, True))
        c['inventory']['bank'] = {'complete': True, 'items': [{'item_id': 1, 'quantity': 2}]}
        self.assertEqual(inventory_counts(c, True), {1: 2})

    def test_missing_realm_does_not_join_by_short_name(self):
        rr = [{'identity': {'name': 'Sample', 'realm': None}, 'source': 'RecipeRadar'}]
        bridge = {'x': {'identity': {'name': 'Sample', 'full_name': 'Sample Stone'}, 'source': 'ForeverDataBridge', 'observed_at': 9}}
        merged = merge_characters(rr, bridge, 'local-account-1')
        self.assertEqual(len(merged), 2)
        self.assertEqual(select_character({'characters': merged}, 'Sample')['observed_at'], 9)

    def test_market_account_and_faction_isolation(self):
        char = {'account_scope': 'a', 'identity': {'faction': 'Alliance'}}
        good = {'account_scope': 'a', 'scope': {'key': 'PvE Alliance', 'faction': 'Alliance'}}
        data = {'markets': [good, {'account_scope': 'b', 'scope': good['scope']}]}
        self.assertIs(select_market(data, char), good)
        data['markets'].append({'account_scope': 'a', 'scope': {'key': 'PvP Alliance', 'faction': 'Alliance'}})
        with self.assertRaises(ValueError):
            select_market(data, char)

    def test_freshness_uses_dataset_time(self):
        c = {'observed_at': 1000, 'inventory': {'bank': {'observed_at': 5}},
             'professions': [{'name': 'Alchemy', 'observed_at': None}]}
        f = freshness(c, 1001, 100)
        self.assertEqual(f['bank']['status'], 'stale')
        self.assertEqual(f['professions']['Alchemy']['status'], 'unknown')
        self.assertEqual(f['character']['status'], 'recent')

    def test_live_recipe_overrides_reference_yield(self):
        data = {'recipes': [{'recipe_id': 1, 'reagents': [{'item_id': 2, 'quantity': 1}], 'output_quantity_expected': 2}]}
        c = {'professions': [{'name': 'Alchemy', 'known_recipe_ids': [1], 'recipes': [{'recipe_id': 1, 'output_quantity_min': 1, 'output_quantity_max': 1}]}]}
        r = known_recipes(data, c)[0]
        self.assertNotIn('output_quantity_expected', r)
        self.assertEqual(r['reagents'][0]['quantity'], 1)

    def test_no_addons_graceful_and_no_credentials_read(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            (game/'WTF/Account/DO-NOT-EXPORT/SavedVariables').mkdir(parents=True)
            (game/'WTF/Config.wtf').write_text('sensitive unrelated content')
            result = extract(game, 100)
            self.assertEqual(result['characters'], [])
            self.assertNotIn('DO-NOT-EXPORT', json.dumps(result))
            self.assertNotIn('sensitive', json.dumps(result))

    def test_install_backup_preserves_savedvariables(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            addons = game/'Interface/AddOns'
            addons.mkdir(parents=True)
            saved = game/'WTF/Account/a/SavedVariables'
            saved.mkdir(parents=True)
            (saved/'ForeverDataBridge.lua').write_text('KEEP')
            result = install(game)
            self.assertFalse(result['saved_variables_modified'])
            self.assertEqual((saved/'ForeverDataBridge.lua').read_text(), 'KEEP')
            self.assertEqual((addons/'ForeverDataBridge/Core.lua').read_bytes(), (Path(__file__).resolve().parents[1]/'addon/ForeverDataBridge/Core.lua').read_bytes())

    def test_literal_conversion_and_atomic_output(self):
        self.assertEqual(plain({1: {'item_id': 1}}, 'items'), [{'item_id': 1}])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'new/file.json'
            atomic_json(path, {'observed_at': None})
            self.assertEqual(json.loads(path.read_text()), {'observed_at': None})

    def test_commerce_unknown_favor_never_affordable(self):
        char = {'professions': [{'name': 'Alchemy', 'skill': 1}]}
        data = {'recipes': [{'recipe_id': 1, 'profession': 'Alchemy', 'source': 'reference', 'acquisition': {'vendors': [{'favor_cost': 5}]}}]}
        report = commerce_report(data, char)
        self.assertIsNone(report['recipe_candidates'][0]['affordable'])
        self.assertIsNone(report['recipe_candidates'][0]['eligible'])


if __name__ == '__main__':
    unittest.main()
