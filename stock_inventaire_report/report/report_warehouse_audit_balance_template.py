from datetime import datetime

from odoo import api, models


class ReportWarehouseAuditBalance(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_warehouse_audit_wiz'
    _inherit = 'stock.inventaire.report.mixin'
    _description = 'Warehouse Audit Balance Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        location_id = data['location_id']
        domain = []
        if data['categ_id']:
            domain.append(('categ_id', '=', data['categ_id']))
        product_ids = None
        if domain:
            product_ids = self.env['product.product'].search(domain).ids
        date_obj = datetime.strptime(data['date_from'], '%Y-%m-%d')
        before = [('date', '<', date_obj)]
        period = [('date', '>=', data['date_from']), ('date', '<', self._day_after(data['date_to']))]
        in_before = self._moved_qty(location_id, True, before, product_ids)
        out_before = self._moved_qty(location_id, False, before, product_ids)
        in_period = self._moved_qty(location_id, True, period, product_ids)
        out_period = self._moved_qty(location_id, False, period, product_ids)
        # Only the products with an opening balance or a movement are printed.
        moved_ids = set(in_before) | set(out_before) | set(in_period) | set(out_period)
        items = self.env['product.product'].search([('id', 'in', list(moved_ids))])
        lignes = []
        for item in items:
            balance_begin = in_before.get(item.id, 0.0) - out_before.get(item.id, 0.0)
            received = in_period.get(item.id, 0.0)
            outgoing = out_period.get(item.id, 0.0)
            if balance_begin == 0 and received == 0.0 and outgoing == 0.0:
                continue
            balance_end = round(balance_begin + received - outgoing, 2)
            min_qty = round(item.reordering_min_qty, 2)
            max_qty = round(item.reordering_max_qty, 2)
            lignes.append({
                'product_id': item.name,
                'code': item.default_code,
                'unit': item.uom_id.name,
                'Balance_begin': balance_begin,
                'received': received,
                'outgoing': outgoing,
                'Balance_end': balance_end,
                'min': min_qty,
                'max': max_qty,
                'min_end': balance_end - min_qty,
                'max_end': balance_end - max_qty,
            })

        return {
            'doc_ids': docids,
            'doc_model': 'stock.audit.report',
            'data': data,
            'lignes': lignes,
        }
