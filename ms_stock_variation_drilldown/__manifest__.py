{
    'name': 'Stock Variation Drill-down | Explain the Inventory Valuation Closing',
    'version': '19.0.1.6.0',
    'summary': 'Click the Stock Variation line of the Inventory Valuation closing report and see, product by product, where the difference with the stock account comes from.',
    'description': """
Stock Variation Drill-down
==========================
In the Inventory Valuation closing report (odoo/stock-valuation-closing) the
"Stock Variation" line is a computed difference:

    inventory value of the stock - posted balance of the stock valuation account
    - pending location reclassification

and cannot be clicked. This module makes the line (and its stock valuation
account sub-lines) clickable. It opens a breakdown, per stock valuation account:

* one row per product: inventory value, journal items balance, difference;
* one row for the journal items posted on the account without a product
  (closing entries, manual entries...);
* one row for the location reclassification that the closing would post.

The differences of an account add up to the amount the closing entry would post
on it. Each row opens the journal items or the stock moves behind it.

Receipts partly returned to the vendor: the returned quantity is valued at the
bill price instead of the purchase order price, also when the bill is fully
credited, and the vendor return of an average cost product leaves at the unit
value of its receipt instead of the average cost: a receipt returned and
credited leaves the cost of the product as it was before.

Landed costs: the vendor return also takes its share of the landed costs of the
receipt out of the stock. Landed costs validated before the return are given
back to their expense account by a journal entry posted with the return.

Companies with the two landed cost accounts (company form): the landed cost
entry of average cost products follows the weighted average. It credits the
whole cost on its expense account and debits the stock valuation account (what
the inventory value really gains), the manufacturing account (quantity consumed
in manufacturing orders) and the loading differences account (quantity returned
to the vendor or that left otherwise).
""",
    'category': 'Inventory/Inventory',
    'author': 'Mohamed Saied',
    'support': 'MohamedSaiedd53@gmail.com',
    'license': 'LGPL-3',
    'depends': ['purchase_stock', 'stock_landed_costs'],
    'data': [   'security/ir.model.access.csv',
        'views/stock_variation_line_views.xml',
        'views/res_company_views.xml'],
    'assets': {'web.assets_backend': ['ms_stock_variation_drilldown/static/src/**/*']},
    'price': 99.0,
    'currency': 'USD',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
}
