# -*- coding: utf-8 -*-
##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<http://www.cybrosys.com>).
#    Author: Cybrosys(<https://www.cybrosys.com>)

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

{'name': 'Product Stock Export to Excel | Stock Summary per Warehouse',
 'version': '19.0.1.0.0',
 'summary': 'One Excel sheet with every product and, per warehouse: available, forecast, incoming, outgoing, '
            'on hand, total sold and total purchased. No cost shown.',
 'category': 'Inventory/Inventory',
 'author': 'Mohamed Saied, Cybrosys Techno Solutions',
 'support': 'MohamedSaiedd53@gmail.com',
 'license': 'AGPL-3',
 'depends': ['base', 'stock', 'sale_stock', 'purchase_stock', 'report_xlsx'],
 'data': ['security/ir.model.access.csv', 'views/wizard_view.xml'],
 'price': 15.0,
 'currency': 'USD',
 'images': ['static/description/banner.gif'],
 'installable': True,
 'auto_install': False}
