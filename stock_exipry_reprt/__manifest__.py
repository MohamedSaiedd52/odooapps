# -*- coding: utf-8 -*-

##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#    Copyright (C) 2019-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Sayooj A O (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify
#    it under the terms of the GNU Affero General Public License (AGPL) as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
###################################################################################
{'name': 'Stock Expiry Report | Expiring Lots & Serial Numbers PDF',
 'version': '19.0.1.0.0',
 'summary': 'PDF list of the lots and serial numbers that expire in a period, with product, location and '
            'expiry date. Filter by location and product.',
 'category': 'Inventory/Inventory',
 'author': 'Mohamed Saied, Cybrosys Techno Solutions',
 'support': 'MohamedSaiedd53@gmail.com',
 'license': 'AGPL-3',
 'depends': ['stock', 'product_expiry'],
 'data': ['security/ir.model.access.csv',
          'data/paperformat.xml',
          'views/stock_expiry_views.xml',
          'report/stock_expiry_report.xml',
          'report/stock_report_template.xml'],
 'price': 19.0,
 'currency': 'USD',
 'images': ['static/description/banner.gif'],
 'installable': True}
