"""Conservative, local crafting estimates; asking prices never prove sale demand.

Money is integer copper. Auction proceeds round down. Vendor
prices must be purchase prices, never an item's vendor resale value.
"""
from decimal import Decimal, InvalidOperation, ROUND_FLOOR


def _number(value, label, positive=False, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(label + ' must be a number')
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(label + ' must be finite') from exc
    if not result.is_finite() or result < 0 or (positive and result == 0):
        raise ValueError(label + ' must be ' + ('positive' if positive else 'nonnegative'))
    if integer and result != result.to_integral_value():
        raise ValueError(label + ' must be an integer')
    return result


def _price(mapping, item_id):
    value = mapping.get(item_id, mapping.get(str(item_id)))
    return None if value is None else int(_number(value, 'unit price', integer=True))


def _sum(values):
    return None if any(value is None for value in values) else sum(values)


def _floor(value):
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


def _economics(quantity, output_price, cost, cut):
    gross = None if quantity is None or output_price is None else _floor(quantity * output_price)
    net = None if gross is None else _floor(Decimal(gross) * (1 - cut))
    profit = None if net is None or cost is None else net - cost
    return {
        'gross_revenue_copper': gross,
        'net_revenue_copper': net,
        'net_profit_copper': profit,
        'profit_margin': None if profit is None or not net else profit / net,
        'return_on_material_investment': None if profit is None or not cost else profit / cost,
    }


def analyze_recipe(recipe, prices, inventory=None, commission=0.05, vendor_prices=None):
    """Return one-craft estimates and four explicit scenarios.

    ``inventory=None`` means unobserved; an empty mapping means observed empty.
    ``output_quantity_expected`` is accepted only as a caller-supplied mean;
    no mean is inferred from a min/max range. Prices are int-keyed mappings.
    Unpriced materials yield null totals. Malformed numeric inputs raise ValueError.
    """
    if not isinstance(recipe, dict) or not isinstance(prices, dict):
        raise ValueError('recipe and prices must be mappings')
    if inventory is not None and not isinstance(inventory, dict):
        raise ValueError('inventory must be a mapping or None')
    if vendor_prices is not None and not isinstance(vendor_prices, dict):
        raise ValueError('vendor_prices must be a mapping or None')
    vendor_prices = vendor_prices or {}
    cut = _number(commission, 'commission')
    if cut >= 1:
        raise ValueError('commission must be below 1')
    limitations = [
        'Asking prices are not completed sales; sales volume and liquidity are unknown.',
        'Deposits, failed listings, travel, gathering time and cooldown opportunity costs are excluded.',
        'Inventory and price freshness must be checked using source dataset timestamps.',
        'Vendor purchase prices require current availability and character-specific discounts to be verified.',
    ]
    quantities = {}
    for label in ('min', 'max', 'expected'):
        raw = recipe.get('output_quantity_' + label)
        quantities[label] = None if raw is None else _number(raw, 'output quantity ' + label, positive=True)
    low, high, expected = (quantities[k] for k in ('min', 'max', 'expected'))
    if low is not None and high is not None and low > high:
        raise ValueError('minimum output exceeds maximum output')
    if expected is not None and ((low is not None and expected < low) or (high is not None and expected > high)):
        raise ValueError('expected output falls outside output range')
    # Fixed yield is an observed expectation; variable ranges do not imply a mean.
    if expected is None and low is not None and low == high:
        expected = low
    basis = expected if expected is not None else low
    if basis is None:
        limitations.append('Output quantity is unknown; revenue and profit are unavailable.')
    elif expected is None:
        limitations.append('Headline uses minimum output; no probability distribution or mean is assumed.')
    elif recipe.get('output_quantity_expected') is not None:
        limitations.append('Expected yield is supplied by the recipe source; it is not a guaranteed per-craft output.')
    output_id = recipe.get('output_item_id')
    if output_id is not None:
        output_id = int(_number(output_id, 'output item ID', positive=True, integer=True))
    output_price = None if output_id is None else _price(prices, output_id)
    if output_price is None:
        limitations.append('Output market price is missing.')
    raw_reagents = recipe.get('reagents')
    known_reagents = isinstance(raw_reagents, list) and bool(raw_reagents)
    if raw_reagents is not None and not isinstance(raw_reagents, list):
        raise ValueError('reagents must be a list or None')
    grouped = {}
    for reagent in raw_reagents or []:
        if not isinstance(reagent, dict):
            raise ValueError('each reagent must be a mapping')
        item_id = int(_number(reagent.get('item_id'), 'reagent item ID', positive=True, integer=True))
        quantity = int(_number(reagent.get('quantity'), 'reagent quantity', positive=True, integer=True))
        if item_id in grouped:
            grouped[item_id]['quantity'] += quantity
            grouped[item_id]['gatherable'] = grouped[item_id]['gatherable'] and reagent.get('gatherable') is True
        else:
            grouped[item_id] = {'item_id': item_id, 'quantity': quantity, 'gatherable': reagent.get('gatherable') is True}
    rows = []
    for item_id, reagent in grouped.items():
        quantity = reagent['quantity']
        market = _price(prices, item_id)
        vendor = _price(vendor_prices, item_id)
        candidates = [(price, source) for price, source in ((market, 'market'), (vendor, 'vendor')) if price is not None]
        acquisition, source = min(candidates) if candidates else (None, None)
        # Self-owned inputs retain their full market value even if a cheaper vendor exists.
        opportunity = market if market is not None else vendor
        available = None if inventory is None else int(_number(inventory.get(item_id, inventory.get(str(item_id), 0)), 'inventory quantity', integer=True))
        missing = None if available is None else max(0, quantity - available)
        rows.append({**reagent, 'market_unit_price_copper': market, 'vendor_unit_price_copper': vendor,
                     'acquisition_unit_price_copper': acquisition, 'acquisition_source': source,
                     'market_value_copper': None if market is None else quantity * market,
                     'acquisition_cost_copper': None if acquisition is None else quantity * acquisition,
                     'opportunity_cost_copper': None if opportunity is None else quantity * opportunity,
                     'opportunity_basis': 'market' if market is not None else ('vendor_purchase_fallback' if vendor is not None else 'unknown'),
                     'available_quantity': available, 'missing_quantity': missing,
                     'missing_cost_copper': None if missing is None or (missing and acquisition is None) else missing * (acquisition or 0)})
    def total(field):
        return _sum([r[field] for r in rows]) if known_reagents else None
    market_cost = total('market_value_copper')
    purchase_cost = total('acquisition_cost_copper')
    opportunity_cost = total('opportunity_cost_copper')
    missing_cost = total('missing_cost_copper')
    if not known_reagents:
        limitations.append('Reagent list is missing or empty; material cost and craftability are unknown.')
    missing_prices = [r['item_id'] for r in rows if r['acquisition_unit_price_copper'] is None]
    missing_market_prices = [r['item_id'] for r in rows if r['market_unit_price_copper'] is None]
    if missing_market_prices:
        limitations.append('Some reagent market prices are missing; full market valuation and raw-material sale comparison are unavailable.')
    if inventory is None:
        limitations.append('Inventory is unobserved; craftability and missing quantities are unknown.')
    crafts = min(r['available_quantity'] // r['quantity'] for r in rows) if inventory is not None and known_reagents else None
    purchase = _economics(basis, output_price, purchase_cost, cut)
    opportunity_result = _economics(basis, output_price, opportunity_cost, cut)
    net = purchase['net_revenue_copper']
    # Gathering is an explicit scenario, not an assertion that all reagents are herbs.
    gather_costs = []
    for row in rows:
        if row['gatherable']:
            gather_costs.append(0)
        elif row['vendor_unit_price_copper'] is not None:
            gather_costs.append(row['quantity'] * row['vendor_unit_price_copper'])
        else:
            gather_costs.append(None)
    gather_cash = _sum(gather_costs) if known_reagents else None
    raw_net = None if market_cost is None else _floor(Decimal(market_cost) * (1 - cut))
    vendor_cost = sum(r['acquisition_cost_copper'] for r in rows if r['acquisition_source'] == 'vendor') if known_reagents else None
    return {
        'recipe_id': recipe.get('recipe_id'), 'name': recipe.get('name'), 'profession': recipe.get('profession'),
        'status': 'priced' if purchase['net_profit_copper'] is not None else 'incomplete',
        'output_item_id': output_id, 'output_unit_price_copper': output_price,
        'output_quantity_min': None if low is None else float(low),
        'output_quantity_max': None if high is None else float(high),
        'output_quantity_expected': None if expected is None else float(expected),
        'headline_yield_basis': 'expected' if expected is not None else ('minimum' if low is not None else 'unknown'),
        'commission': float(cut), 'reagents': rows,
        'total_reagent_market_value_copper': market_cost, 'material_cost_copper': purchase_cost,
        'vendor_reagent_cost_copper': vendor_cost, 'opportunity_cost_copper': opportunity_cost,
        **purchase,
        'profit_range': {'minimum': _economics(low, output_price, purchase_cost, cut), 'maximum': _economics(high, output_price, purchase_cost, cut)},
        'crafts_possible': crafts, 'missing_materials': [r for r in rows if r['missing_quantity'] is None or r['missing_quantity'] > 0],
        'missing_materials_cost_copper': missing_cost, 'missing_price_item_ids': missing_prices,
        'missing_market_price_item_ids': missing_market_prices, 'sales_volume': None,
        'scenarios': {
            'purchase_all': {'cash_cost_copper': purchase_cost, **purchase},
            'existing_inventory': {'cash_cost_copper': missing_cost,
                'cash_surplus_copper': None if net is None or missing_cost is None else net - missing_cost,
                'opportunity_cost_copper': opportunity_cost, **opportunity_result},
            'gather_and_buy_vendor': {'cash_cost_copper': gather_cash,
                'cash_surplus_copper': None if net is None or gather_cash is None else net - gather_cash,
                'opportunity_cost_copper': opportunity_cost, **opportunity_result,
                'gatherable_materials_identified': all(r['gatherable'] or r['vendor_unit_price_copper'] is not None for r in rows) if known_reagents else False},
            'sell_raw': {'gross_revenue_copper': market_cost, 'net_revenue_copper': raw_net,
                'crafting_advantage_copper': None if net is None or raw_net is None else net - raw_net,
                'basis': 'one craft worth of all reagents sold at supplied asking prices'},
        },
        'limitations': list(recipe.get('limitations') or []) + limitations,
    }
