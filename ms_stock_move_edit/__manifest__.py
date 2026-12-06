{
    'name': 'Stock Moves Analysis | PO, Vendor Bill, Exchange Rate & Landed Cost',
    'version': '19.0.1.0.0',
    'summary': 'One list of every done stock move with its purchase order, vendor bill price, bill exchange rate, inventory value and landed cost. List and pivot.',
    'description': """
Stock Moves Analysis
====================
Inventory > Reporting > Stock Moves Analysis.

One row per done stock move with: date, warehouse, purchase order, reference,
vendor, product, quantity, vendor bill(s), bill exchange rate, bill unit price
and total in the bill currency, unit and total inventory value in the company
currency, source / destination location and landed cost.
""",
    'category': 'Inventory/Inventory',
    'author': 'Mohamed Saied',
    'support': 'MohamedSaiedd53@gmail.com',
    'license': 'LGPL-3',
    'depends': ['purchase_stock', 'stock_landed_costs'],
    'data': ['security/ir.model.access.csv', 'security/security.xml', 'views/stock_move_edit_views.xml'],
    'price': 39.0,
    'currency': 'USD',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'application': False,
}
