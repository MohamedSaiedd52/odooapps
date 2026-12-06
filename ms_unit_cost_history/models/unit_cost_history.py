from odoo import _, fields, models
from odoo.tools import SQL, float_is_zero


class MsUnitCostHistory(models.Model):
    """Unit Cost History of all products.

    Same rows and same figures as the core per-product report
    (``stock.avco.report``), readable for every product at once. The rows come
    from the core SQL view; the running figures are computed here from one SQL
    read per page instead of loading the whole history through the ORM.
    """
    _name = 'ms.unit.cost.history'
    _description = 'Unit Cost History (All Products)'
    _auto = False
    _order = 'date desc, id desc'
    _rec_name = 'reference'

    date = fields.Date(string='Date', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    categ_id = fields.Many2one('product.category', string='Product Category', readonly=True)
    user_id = fields.Many2one('res.users', string='User', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', string='Currency')

    reference = fields.Char(string='Reference', readonly=True)
    description = fields.Text(string='Description', readonly=True)
    res_model_name = fields.Selection([
        ('stock.move', 'Stock Move'),
        ('product.value', 'Cost Adjustment'),
    ], string='Type', readonly=True)

    quantity = fields.Float(string='Added Quantity', digits='Product Unit', readonly=True)
    # stock move: value of the move; cost adjustment: the new unit cost
    value = fields.Float(string='Value', readonly=True, aggregator=None)

    added_value = fields.Float(string='Added Value', compute='_compute_cumulative_fields')
    total_quantity = fields.Float(string='Total Quantity', digits='Product Unit', compute='_compute_cumulative_fields')
    total_value = fields.Float(string='Total Value', compute='_compute_cumulative_fields')
    avco_value = fields.Float(string='Unit Cost', digits='Product Price', compute='_compute_cumulative_fields')

    justification = fields.Text(string='Justification', compute='_compute_justification')

    @property
    def _table_query(self):
        return SQL("""
            SELECT r.id,
                   r.date,
                   r.product_id,
                   pt.categ_id,
                   r.user_id,
                   r.company_id,
                   r.reference,
                   r.description,
                   r.res_model_name,
                   r.quantity,
                   r.value
              FROM stock_avco_report r
              JOIN product_product pp ON pp.id = r.product_id
              JOIN product_template pt ON pt.id = pp.product_tmpl_id
        """)

    def _compute_cumulative_fields(self):
        """Running quantity / value / unit cost, same algorithm as the core
        ``stock.avco.report`` (rows replayed per product in date, id order)."""
        results = {}
        if self.ids:
            self.env['stock.move'].flush_model()
            self.env['product.value'].flush_model()
            self.env.cr.execute("""
                SELECT id, product_id, company_id, quantity, value, res_model_name
                  FROM stock_avco_report
                 WHERE product_id IN %s AND company_id IN %s
              ORDER BY product_id, company_id, date, id
            """, [tuple(self.product_id.ids), tuple(self.company_id.ids)])
            rows = self.env.cr.fetchall()
            # Vendor returns valued at the cost of their receipt
            # (ms_stock_variation_drilldown, when installed) leave at that value.
            return_ids = set()
            if 'ms_return_at_receipt_cost' in self.env['stock.move']._fields:
                return_ids = set(self.env['stock.move'].sudo().search([
                    ('ms_return_at_receipt_cost', '=', True),
                    ('product_id', 'in', self.product_id.ids),
                    ('state', '=', 'done'),
                ]).ids)
            wanted = set(self.ids)
            precision = self.env['decimal.precision'].precision_get('Product Unit')
            current_key = None
            added_value = total_value = total_quantity = avco = 0.0
            for rec_id, product_id, company_id, qty, value, res_model_name in rows:
                if (product_id, company_id) != current_key:
                    current_key = (product_id, company_id)
                    added_value = total_value = total_quantity = avco = 0.0
                qty = qty or 0.0
                value = value or 0.0
                if res_model_name == 'stock.move':
                    previous_qty = total_quantity
                    total_quantity += qty
                    if qty > 0:
                        added_value = value
                        if previous_qty > 0:
                            # regular case: the value accumulates
                            total_value += added_value
                            if not float_is_zero(total_quantity, precision_digits=precision):
                                avco = total_value / total_quantity
                        else:
                            # coming back from a negative stock: cost of the last receipt
                            avco = added_value / qty if qty else avco
                            total_value = avco * total_quantity
                    else:
                        added_value = avco * qty
                        left_value = total_value + value
                        if rec_id in return_ids and total_quantity > 0 and left_value >= 0:
                            # leaves at the value of its receipt: the average of what stays changes
                            added_value = value
                            avco = left_value / total_quantity
                        total_value += added_value
                else:
                    # manual cost adjustment: value is the new unit cost
                    avco = value
                    added_value = (avco * total_quantity) - total_value
                    total_value = avco * total_quantity
                if rec_id in wanted:
                    results[rec_id] = (added_value, total_quantity, total_value, avco)
        for record in self:
            (record.added_value, record.total_quantity,
             record.total_value, record.avco_value) = results.get(record.id, (0.0, 0.0, 0.0, 0.0))

    def _compute_justification(self):
        for record in self:
            if record.res_model_name == 'stock.move':
                record.justification = self.env['stock.move'].browse(record.id).value_justification
            else:
                record.justification = False

    def action_open_source(self):
        """Open the stock move or the cost adjustment behind the row."""
        self.ensure_one()
        if self.res_model_name == 'stock.move':
            res_model, res_id, name = 'stock.move', self.id, _('Stock Move')
        else:
            res_model, res_id, name = 'product.value', -self.id, _('Cost Adjustment')
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': res_model,
            'res_id': res_id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }
