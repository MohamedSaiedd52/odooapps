{
    'name': 'Unit Cost History | Average Cost Tracking for All Products',
    'version': '19.0.1.0.0',
    'summary': 'Inventory > Reporting > Unit Cost History: the average cost history of every product in one searchable, groupable and exportable list.',
    'description': """
Unit Cost History - All Products
================================
Odoo shows the "Unit Cost History" of one product at a time (the Unit Cost
link on the product form). This module adds the same report for all products
at once, under Inventory > Reporting > Unit Cost History.

* one row per valued stock move (AVCO / FIFO products) and per manual cost
  adjustment, with the added quantity, added value, running quantity,
  running value and the unit cost after the row;
* same figures as the per-product report of Odoo;
* search by product, category, reference; filter by date, operation type;
  group by product, category, date; export to Excel from the list;
* a button on each row opens the stock move or the cost adjustment behind it.
""",
    'category': 'Inventory/Inventory',
    'author': 'Mohamed Saied',
    'support': 'MohamedSaiedd53@gmail.com',
    'license': 'LGPL-3',
    'depends': ['stock_account'],
    'data': ['security/ir.model.access.csv', 'security/security.xml', 'views/unit_cost_history_views.xml'],
    'price': 29.0,
    'currency': 'USD',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
}
