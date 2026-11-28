import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from profit import analyze_recipe


class ProfitTests(unittest.TestCase):
    def recipe(self, **overrides):
        return {'recipe_id': 1, 'name': 'Test', 'profession': 'Alchemy', 'output_item_id': 100,
                'output_quantity_min': 1, 'output_quantity_max': 1,
                'reagents': [{'item_id': 10, 'quantity': 2}], **overrides}

    def test_purchase_and_opportunity_cost(self):
        result = analyze_recipe(self.recipe(), {10: 100, 100: 1000}, {10: 2})
        self.assertEqual(result['net_profit_copper'], 750)
        self.assertEqual(result['crafts_possible'], 1)
        self.assertEqual(result['missing_materials_cost_copper'], 0)
        self.assertEqual(result['scenarios']['existing_inventory']['net_profit_copper'], 750)
        self.assertEqual(result['scenarios']['existing_inventory']['cash_surplus_copper'], 950)
        self.assertEqual(result['scenarios']['sell_raw']['crafting_advantage_copper'], 760)

    def test_missing_price_not_zero(self):
        result = analyze_recipe(self.recipe(), {100: 1000}, {})
        self.assertIsNone(result['net_profit_copper'])
        self.assertIsNone(result['missing_materials_cost_copper'])
        self.assertEqual(result['missing_price_item_ids'], [10])
        self.assertEqual(result['crafts_possible'], 0)

    def test_inventory_unknown_and_empty_differ(self):
        self.assertIsNone(analyze_recipe(self.recipe(), {})['crafts_possible'])
        self.assertEqual(analyze_recipe(self.recipe(), {}, {})['crafts_possible'], 0)
        self.assertIsNone(analyze_recipe(self.recipe(), {}, {})['net_profit_copper'])

    def test_vendor_purchase_substitution(self):
        r = analyze_recipe(self.recipe(), {10: 100, 100: 1000}, {10: 2}, vendor_prices={10: 20})
        self.assertEqual(r['material_cost_copper'], 40)
        self.assertEqual(r['vendor_reagent_cost_copper'], 40)
        self.assertEqual(r['net_profit_copper'], 910)
        self.assertEqual(r['scenarios']['existing_inventory']['net_profit_copper'], 750)
        self.assertEqual(r['scenarios']['gather_and_buy_vendor']['cash_cost_copper'], 40)
        r = analyze_recipe(self.recipe(), {100: 1000}, {}, vendor_prices={10: 20})
        self.assertEqual(r['net_profit_copper'], 910)
        self.assertIsNone(r['total_reagent_market_value_copper'])
        self.assertIsNone(r['scenarios']['sell_raw']['net_revenue_copper'])

    def test_gathering_requires_classification(self):
        r = analyze_recipe(self.recipe(), {10: 100, 100: 1000})
        self.assertIsNone(r['scenarios']['gather_and_buy_vendor']['cash_cost_copper'])
        recipe = self.recipe(reagents=[{'item_id': 10, 'quantity': 2, 'gatherable': True}])
        r = analyze_recipe(recipe, {10: 100, 100: 1000})
        self.assertEqual(r['scenarios']['gather_and_buy_vendor']['cash_cost_copper'], 0)
        self.assertEqual(r['scenarios']['gather_and_buy_vendor']['net_profit_copper'], 750)

    def test_variable_output_no_invented_mean(self):
        r = analyze_recipe(self.recipe(output_quantity_max=3), {10: 100, 100: 1000})
        self.assertEqual(r['headline_yield_basis'], 'minimum')
        self.assertIsNone(r['output_quantity_expected'])
        self.assertEqual(r['profit_range']['minimum']['net_profit_copper'], 750)
        self.assertEqual(r['profit_range']['maximum']['net_profit_copper'], 2650)

    def test_documented_fractional_expected_yield(self):
        recipe = self.recipe(output_quantity_min=None, output_quantity_max=None, output_quantity_expected=1.5)
        r = analyze_recipe(recipe, {10: 100, 100: 101})
        self.assertEqual(r['gross_revenue_copper'], 151)
        self.assertEqual(r['net_revenue_copper'], 143)
        self.assertEqual(r['headline_yield_basis'], 'expected')
        self.assertIsNone(r['profit_range']['minimum']['net_profit_copper'])

    def test_rounding_commission(self):
        r = analyze_recipe(self.recipe(), {10: 1, 100: 100}, commission=0.07)
        self.assertEqual(r['net_revenue_copper'], 93)
        r = analyze_recipe(self.recipe(), {10: 1, 100: 101}, commission=0.05)
        self.assertEqual(r['net_revenue_copper'], 95)

    def test_duplicate_reagents_aggregate(self):
        r = analyze_recipe(self.recipe(reagents=[{'item_id': 10, 'quantity': 2}, {'item_id': 10, 'quantity': 3}]), {10: 10, 100: 100}, {10: 4})
        self.assertEqual(r['material_cost_copper'], 50)
        self.assertEqual(r['crafts_possible'], 0)
        self.assertEqual(r['missing_materials_cost_copper'], 10)

    def test_missing_recipe_and_output(self):
        r = analyze_recipe(self.recipe(reagents=None), {100: 1000})
        self.assertIsNone(r['material_cost_copper'])
        self.assertIsNone(r['crafts_possible'])
        r = analyze_recipe(self.recipe(output_quantity_min=None, output_quantity_max=None), {100: 1000, 10: 1})
        self.assertIsNone(r['gross_revenue_copper'])

    def test_invalid_values(self):
        for cut in (-0.1, 1, float('nan'), True):
            with self.assertRaises(ValueError):
                analyze_recipe(self.recipe(), {}, commission=cut)
        for quantity in (0, -1, None, True):
            with self.assertRaises(ValueError):
                analyze_recipe(self.recipe(reagents=[{'item_id': 10, 'quantity': quantity}]), {})
        with self.assertRaises(ValueError):
            analyze_recipe(self.recipe(output_quantity_min=5, output_quantity_max=1), {})
        with self.assertRaises(ValueError):
            analyze_recipe(self.recipe(), {10: 1.5})

    def test_zero_price_is_explicit_and_roi_undefined(self):
        r = analyze_recipe(self.recipe(), {10: 0, 100: 1000})
        self.assertEqual(r['material_cost_copper'], 0)
        self.assertIsNone(r['return_on_material_investment'])
        self.assertEqual(r['net_profit_copper'], 950)


if __name__ == '__main__':
    unittest.main()
