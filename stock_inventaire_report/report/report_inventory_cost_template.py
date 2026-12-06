from datetime import datetime

from odoo import api, models


class ReportInventoryCost(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_inv_cost_wiz'
    _inherit = 'stock.inventaire.report.mixin'
    _description = 'Inventory Cost Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        location_id = data['location_id']
        products = self._location_products(location_id)
        date_obj = datetime.strptime(data['date_from'], '%Y-%m-%d')
        before = [('date', '<', date_obj)]
        after = [('date', '>=', date_obj), ('date', '<', self._day_after(data['date_to']))]
        in_before = self._moved_qty(location_id, True, before, products.ids)
        out_before = self._moved_qty(location_id, False, before, products.ids)
        in_after = self._moved_qty(location_id, True, after, products.ids)
        out_after = self._moved_qty(location_id, False, after, products.ids)
        lignes = []
        for product in products:
            price_unit = product.standard_price
            balance_begin = in_before.get(product.id, 0.0) - out_before.get(product.id, 0.0)
            received = in_after.get(product.id, 0.0)
            outgoing = out_after.get(product.id, 0.0)
            balance_end = balance_begin + received - outgoing
            lignes.append({
                'product_id': product.name,
                'code': product.default_code,
                'unit': product.uom_id.name,
                'Balance_begin': balance_begin,
                'price_Balance_begin': balance_begin * price_unit,
                'received': received,
                'outgoing': outgoing,
                'price_received': received * price_unit,
                'price_outgoing': outgoing * price_unit,
                'Balance_end': balance_end,
                'price_Balance_end': balance_end * price_unit,
            })
        return {
            'doc_ids': docids,
            'doc_model': 'inventory.cost.report',
            'data': data,
            'lignes': lignes,
        }
