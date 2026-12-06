from odoo import models
from odoo.tools import float_is_zero


class StockAverageCostReport(models.AbstractModel):
    """ Unit Cost History: core shows every outgoing move at the running
    average. Vendor returns valued at the cost of their receipt
    (`stock.move.ms_return_at_receipt_cost`) are shown at that value, as the
    cost of the product is computed (`product.product._run_average_batch`). """
    _inherit = 'stock.avco.report'

    def _ms_receipt_cost_return_ids(self):
        """ Ids of the vendor returns of the products in self that leave at
        the cost of their receipt. """
        if not self:
            return set()
        return set(self.env['stock.move'].sudo().search([
            ('ms_return_at_receipt_cost', '=', True),
            ('product_id', 'in', self.product_id.ids),
            ('state', '=', 'done'),
        ]).ids)

    def _compute_cumulative_fields(self):
        super()._compute_cumulative_fields()
        return_ids = self._ms_receipt_cost_return_ids()
        if not return_ids:
            return
        precision = self.env['decimal.precision'].precision_get('Product Unit')
        all_rows = self.env['stock.avco.report'].search([
            ('product_id', 'in', self.product_id.ids),
            ('company_id', 'in', self.company_id.ids),
        ]).grouped(lambda r: (r.product_id, r.company_id))
        for key, records in self.grouped(lambda r: (r.product_id, r.company_id)).items():
            rows = all_rows.get(key)
            if not rows or not any(
                    r.res_model_name == 'stock.move' and r.id in return_ids for r in rows):
                continue
            added_value = total_value = total_quantity = avco = 0.0
            for row in rows.sorted('date, id'):
                qty = row.quantity
                if row.res_model_name == 'stock.move':
                    previous_qty = total_quantity
                    total_quantity += qty
                    if qty > 0:
                        added_value = row.value
                        if previous_qty > 0:
                            total_value += added_value
                            if not float_is_zero(total_quantity, precision_digits=precision):
                                avco = total_value / total_quantity
                        else:
                            avco = added_value / qty if qty else avco
                            total_value = avco * total_quantity
                    else:
                        added_value = avco * qty
                        left_value = total_value + row.value
                        if row.id in return_ids and total_quantity > 0 and left_value >= 0:
                            # Leaves at the value of its receipt: the average of what stays changes.
                            added_value = row.value
                            avco = left_value / total_quantity
                        total_value += added_value
                elif row.res_model_name == 'product.value':
                    avco = row.value
                    added_value = (avco * total_quantity) - total_value
                    total_value = avco * total_quantity
                if row in records:
                    row.added_value = added_value
                    row.total_value = total_value
                    row.total_quantity = total_quantity
                    row.avco_value = avco
