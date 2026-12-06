# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2004-2010 Tiny SPRL (<http://tiny.be>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
{'name': 'Warehouse Reports Pack | 7 Inventory PDF Reports',
 'version': '19.0.1.0.0',
 'summary': 'Seven warehouse PDF reports: items, stock movements, trial balance, receipts follow-up, weekly '
            'movement and coverage, inventory cost and shipment cost.',
 'category': 'Inventory/Inventory',
 'author': 'Mohamed Saied, Managys',
 'support': 'MohamedSaiedd53@gmail.com',
 'license': 'AGPL-3',
 'depends': ['stock_account', 'stock_landed_costs', 'purchase_stock', 'purchase_requisition', 'report_xlsx'],
 'data': ['security/ir.model.access.csv',
          'data/paperformat.xml',
          'wizard/stock_inventaire_wizard.xml',
          'wizard/report_warehouse_receipts.xml',
          'wizard/warehouse_audit_balance_report.xml',
          'wizard/report_weekly_movement.xml',
          'wizard/menu_costing.xml',
          'wizard/report_inventory_cost_wizz.xml',
          'wizard/report_menu_shipping_cost.xml',
          'report/stock_report.xml',
          'report/report_common_templates.xml',
          'report/report_warhouse_receipt.xml',
          'report/inventaire_report.xml',
          'report/report_warehouse_audit_balance_template.xml',
          'report/report_weekly_movement_template.xml',
          'report/report_inventory_cost_template.xml',
          'report/shipping_cost_template.xml'],
 'price': 49.0,
 'currency': 'USD',
 'images': ['static/description/banner.gif'],
 'installable': True,
 'auto_install': False}
