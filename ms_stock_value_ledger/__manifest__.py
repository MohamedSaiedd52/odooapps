{
    'name': 'Stock Value Ledger | Inventory Value vs Stock Account Reconciliation',
    'version': '19.0.1.0.0',
    'summary': 'Per product ledger: every stock move and journal entry with the running quantity, inventory value, stock account balance and the difference between them.',
    'description': """
Stock Value Ledger
==================
Inventory > Reporting > Stock Value Ledger.

For one product, one row per document (stock move or journal entry), in date order:

* quantity in / out and unit cost of the move;
* running quantity and running inventory value (same computation as the
  inventory valuation of Odoo);
* running balance of the posted journal items of the product on its stock
  valuation account;
* difference between the two, and how much each row changed it.
""",
    'category': 'Inventory/Inventory',
    'author': 'Mohamed Saied',
    'support': 'MohamedSaiedd53@gmail.com',
    'license': 'LGPL-3',
    'depends': ['ms_stock_variation_drilldown'],
    'data': ['security/ir.model.access.csv', 'views/stock_value_ledger_views.xml'],
    'price': 49.0,
    'currency': 'USD',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
}
