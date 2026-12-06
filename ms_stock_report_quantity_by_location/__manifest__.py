# Copyright 2019 Eficent Business and IT Consulting Services, S.L.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
{'name': 'Stock Quantity by Location | Inventory Pivot Report per Location',
 'version': '19.0.1.0.0',
 'summary': 'Pick the locations and get the on-hand quantity of every product per location, side by side, in '
            'a pivot and a list. Child locations included.',
 'category': 'Inventory/Inventory',
 'author': 'Mohamed Saied, Eficent, Odoo Community Association (OCA)',
 'support': 'MohamedSaiedd53@gmail.com',
 'license': 'AGPL-3',
 'depends': ['product', 'stock'],
 'data': ['security/ir.model.access.csv', 'wizards/ms_stock_report_quantity_by_location_views.xml'],
 'price': 15.0,
 'currency': 'USD',
 'images': ['static/description/banner.gif'],
 'installable': True}
