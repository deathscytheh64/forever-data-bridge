import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from adapters import foreverrecipes, reciperadar


class CharacterTests(unittest.TestCase):
    def test_empty_and_missing_are_not_invented(self):
        self.assertEqual(reciperadar.normalize_characters({}, 100, 90), [])
        data = {'RecipeRadarDB': {'characters': {'': {'Test': {
            'faction': 'Alliance', 'professions': {'Alchemy': {
                'current': 174, 'max': 225, 'known': {123: True, 'Potion': True, 124: False}}}}}}}}
        char = reciperadar.normalize_characters(data, 100, 90)[0]
        self.assertIsNone(char['identity']['realm'])
        self.assertIsNone(char['observed_at'])
        self.assertEqual(char['source_file_modified_at'], 90)
        self.assertEqual(char['professions'][0]['known_recipe_ids'], [123])
        self.assertEqual(char['professions'][0]['known_recipe_names'], ['Potion'])
        self.assertEqual(char['professions'][0]['skill'], 174)
        self.assertNotIn('inventory', char)

    def test_duplicate_profession_aliases(self):
        record = {'current': 10, 'max': 75, 'known': {1: True}}
        data = {'RecipeRadarDB': {'characters': {'R': {'C': {'professions': {
            'FirstAid': record, 'First Aid': record}}}}}}
        char = reciperadar.normalize_characters(data, 100, 90)[0]
        self.assertEqual(len(char['professions']), 1)
        self.assertEqual(char['professions'][0]['name'], 'First Aid')


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        data = self.root / 'ForeverRecipes/Data'
        data.mkdir(parents=True)
        (data / 'Recipes.lua').write_text('''local _, ns = ...
ns.Recipes = {
[100]={171,{10,20,30,40},{5,2,6,1},{7,2.0},8,0},
[101]={171,{0,0,0,0},{},false,false,0},
}
ns.RecipeMeta = {
[100]={requirementKnown=true,thresholdsKnown=true},
}
ns.RecipeNames = {
[100]="Test potion",
}
ns.ItemNames = {
[5]="Herb",
}
ns.RecipeItems = {
[100]={8},
}
for k in pairs(ns.Recipes) do error("must never execute") end
''')
        (data / 'Sources.lua').write_text('''local _, ns = ...
ns.Sellers = {
[8]={200},
}
ns.RecipeVendorCosts = {
[8]={[200]="45 Merchant's Favor"},
}
ns.VendorSellers = {
[6]={{npc=200,price=25,stack=5,faction="A",repFactionID=72}},
}
''')
        (data / 'Npcs.lua').write_text('''local _, ns = ...
ns.Npcs = {
[200]={"Vendor","A",{"Zone",1,20,30}},
}
''')

    def tearDown(self):
        self.temp.cleanup()

    def test_reference_recipe_and_unknowns(self):
        first, second = foreverrecipes.load_reference(self.root)
        self.assertEqual(first['reagents'][0], {'item_id': 5, 'quantity': 2, 'name': 'Herb'})
        self.assertEqual(first['output_quantity_expected'], 2.0)
        self.assertIsNone(first['output_quantity_min'])
        self.assertEqual(first['required_skill'], 10)
        self.assertIsNone(second['required_skill'])
        self.assertIsNone(second['output_item_id'])
        vendor = first['acquisition']['vendors'][0]
        self.assertEqual(vendor['favor_cost'], 45)
        self.assertEqual(vendor['faction'], 'Alliance')
        self.assertIsNone(vendor['reputation_requirement'])

    def test_vendor_bundle_not_sell_price_or_discount(self):
        item = foreverrecipes.load_vendor_reference(self.root)[0]
        self.assertEqual(item['item_id'], 6)
        self.assertEqual(item['sellers'][0]['bundle_price_copper'], 25)
        self.assertEqual(item['sellers'][0]['bundle_quantity'], 5)
        self.assertNotIn('unit_price_copper', item['sellers'][0])

    def test_expressions_rejected(self):
        path = self.root / 'bad.lua'
        path.write_text('ns.Recipes = {\n[1]=os.execute("bad"),\n}\n')
        with self.assertRaises(ValueError):
            foreverrecipes.literal_tables(path)

    def test_absent_addons(self):
        self.assertEqual(reciperadar.load_reference(self.root / 'missing'), [])

    def test_forever_acquisition_supplement(self):
        path = self.root / 'RecipeRadar/Database/Forever/Alchemy'
        path.mkdir(parents=True)
        (path / 'skills.lua').write_text('''RR_DATA["skills"]["Alchemy"] = {
{id=100,item_id=7,min_skill=10,items={8},name={English="Potion"}},
{id=102,item_id=9,min_skill=20,name={English="Other"}},
}
''')
        (path / 'items.lua').write_text('''RR_DATA["items"]["Alchemy"] = {
{id=8,vendors={sources={200}},drops={range={min_xp_level=10}}},
}
''')
        recipes = {r['recipe_id']: r for r in reciperadar.load_reference(self.root)}
        self.assertEqual(recipes[100]['output_quantity_expected'], 2.0)
        self.assertEqual(recipes[100]['acquisition']['reciperadar']['recipe_items'][0]['vendors'], {'sources': [200]})
        self.assertIsNone(recipes[102]['reagents'])
        self.assertEqual(recipes[102]['name'], 'Other')


if __name__ == '__main__':
    unittest.main()
