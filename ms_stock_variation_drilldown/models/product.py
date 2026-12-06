from odoo import models

from .stock_move import SKIP_KEY


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _run_average_batch(self, at_date=None, lot=None, force_recompute=False):
        """ Core replays the moves and takes every outgoing move out at the
        running average. Vendor returns valued at the cost of their receipt
        (`stock.move.ms_return_at_receipt_cost`) leave at that value instead:
        the products having such returns are replayed with that rule. """
        std_price, value = super()._run_average_batch(at_date=at_date, lot=lot, force_recompute=force_recompute)
        if lot or (not at_date and not force_recompute) or self.env.context.get(SKIP_KEY):
            return std_price, value
        domain = [
            ('ms_return_at_receipt_cost', '=', True),
            ('product_id', 'in', self.ids),
            ('company_id', '=', self.env.company.id),
            ('is_out', '=', True),
        ]
        if at_date:
            domain.append(('date', '<=', at_date))
        groups = self.env['stock.move'].sudo()._read_group(domain, ['product_id'])
        product_ids = {product.id for (product,) in groups}
        if not product_ids:
            return std_price, value
        Trace = self.env['ms.stock.value.trace.line']
        for product in self:
            if product.id not in product_ids or product.lot_valuated:
                continue
            _qty, product_value, cost = Trace._trace_average(product, at_date, None)
            std_price[product.id] = cost
            value[product.id] = product_value
        return std_price, value
