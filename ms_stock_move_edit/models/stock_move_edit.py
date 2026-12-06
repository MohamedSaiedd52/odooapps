from odoo import fields, models, tools


class MsStockMoveEdit(models.Model):
    """ One row per done stock move, with the purchase, vendor bill and landed
    cost figures next to its inventory value. Read only (SQL view). """
    _name = 'ms.stock.move.edit'
    _description = 'Stock Moves Analysis'
    _auto = False
    _rec_name = 'reference'
    _order = 'date desc, id desc'

    move_id = fields.Many2one('stock.move', string='Stock Move', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    date = fields.Datetime(string='Created on', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', string='Receipt WH', readonly=True)
    picking_type_id = fields.Many2one('stock.picking.type', string='Operation Type', readonly=True)
    purchase_id = fields.Many2one('purchase.order', string='Po', readonly=True)
    picking_id = fields.Many2one('stock.picking', string='Transfer', readonly=True)
    reference = fields.Char(string='Reference', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Vendor', readonly=True)
    default_code = fields.Char(string='Code', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    product_categ_id = fields.Many2one('product.category', string='Product Category', readonly=True)
    quantity = fields.Float(
        string='Quantity', digits='Product Unit', readonly=True,
        help="In the unit of measure of the product. Negative when the move leaves the valued stock.")
    uom_id = fields.Many2one('uom.uom', string='Unit of Measure', readonly=True)
    bill_names = fields.Char(
        string='Invoice Line', readonly=True,
        help="Posted vendor bills of the purchase order line of the move.")
    has_bill = fields.Boolean(string='Billed', readonly=True)
    bill_rate = fields.Float(
        string='System Exchange Rate', digits=(16, 6), readonly=True, aggregator='avg',
        help="Company currency for one unit of the bill currency, as posted on the vendor bill "
             "(rate of the purchase order while there is no bill).")
    bill_price_unit = fields.Float(
        string='Bill unit price', digits='Product Price', readonly=True, aggregator='avg',
        help="Untaxed bill amount / billed quantity, in the bill currency and the unit of measure "
             "of the product. Average of the bills when the purchase line has several.")
    bill_currency_id = fields.Many2one('res.currency', string='Bill Currency', readonly=True)
    bill_total = fields.Monetary(
        string='Bill Total Value', currency_field='bill_currency_id', readonly=True,
        help="Bill unit price x quantity of the move, in the bill currency.")
    unit_value = fields.Float(
        string='Unit Value', digits='Product Price', readonly=True, aggregator='avg',
        help="Total Value / Quantity, in the company currency.")
    value = fields.Monetary(
        string='Total Value', currency_field='currency_id', readonly=True,
        help="Inventory value of the move in the company currency, landed costs included.")
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    location_id = fields.Many2one('stock.location', string='Source Location', readonly=True)
    location_dest_id = fields.Many2one('stock.location', string='Destination Location', readonly=True)
    landed_cost = fields.Monetary(
        string='Landed Cost', currency_field='currency_id', readonly=True,
        help="Validated landed costs applied on the move (already included in Total Value).")
    move_type = fields.Selection([
        ('in', 'Incoming'),
        ('out', 'Outgoing'),
        ('other', 'Internal / Other'),
    ], string='Move Type', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT sm.id AS id,
                       sm.id AS move_id,
                       sm.company_id,
                       sm.date,
                       spt.warehouse_id,
                       sm.picking_type_id,
                       pol.order_id AS purchase_id,
                       sm.picking_id,
                       sm.reference,
                       COALESCE(po.partner_id, sp.partner_id, sm.partner_id) AS partner_id,
                       pp.default_code,
                       sm.product_id,
                       pt.categ_id AS product_categ_id,
                       sm.product_qty * sgn.s AS quantity,
                       pt.uom_id,
                       bill.bill_names,
                       bill.purchase_line_id IS NOT NULL AS has_bill,
                       CASE WHEN bill.purchase_line_id IS NOT NULL THEN bill.rate
                            WHEN po.id IS NOT NULL AND po.currency_rate <> 0 THEN 1.0 / po.currency_rate
                       END AS bill_rate,
                       bill.ref_price * pu.factor AS bill_price_unit,
                       COALESCE(bill.currency_id, po.currency_id) AS bill_currency_id,
                       bill.ref_price * pu.factor * sm.product_qty * sgn.s AS bill_total,
                       CASE WHEN sm.product_qty <> 0 THEN sm.value / sm.product_qty END AS unit_value,
                       sm.value * sgn.s AS value,
                       rc.currency_id,
                       sm.location_id,
                       sm.location_dest_id,
                       lc.landed_cost,
                       CASE WHEN sm.is_in THEN 'in' WHEN sm.is_out THEN 'out' ELSE 'other' END AS move_type
                  FROM stock_move sm
                  JOIN res_company rc ON rc.id = sm.company_id
                  JOIN product_product pp ON pp.id = sm.product_id
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
                  JOIN uom_uom pu ON pu.id = pt.uom_id
                 CROSS JOIN LATERAL (SELECT CASE WHEN sm.is_out THEN -1 ELSE 1 END AS s) sgn
             LEFT JOIN stock_picking sp ON sp.id = sm.picking_id
             LEFT JOIN stock_picking_type spt ON spt.id = sm.picking_type_id
             LEFT JOIN purchase_order_line pol ON pol.id = sm.purchase_line_id
             LEFT JOIN purchase_order po ON po.id = pol.order_id
             LEFT JOIN (
                    SELECT aml.purchase_line_id,
                           STRING_AGG(DISTINCT am.name, ', ') AS bill_names,
                           MAX(am.currency_id) AS currency_id,
                           SUM(aml.price_subtotal) / NULLIF(SUM(aml.quantity * bu.factor), 0) AS ref_price,
                           SUM(ABS(aml.balance)) / NULLIF(SUM(ABS(aml.amount_currency)), 0) AS rate
                      FROM account_move_line aml
                      JOIN account_move am ON am.id = aml.move_id
                      JOIN uom_uom bu ON bu.id = aml.product_uom_id
                     WHERE aml.purchase_line_id IS NOT NULL
                       AND aml.display_type = 'product'
                       AND am.state = 'posted'
                       AND am.move_type = 'in_invoice'
                  GROUP BY aml.purchase_line_id
                       ) bill ON bill.purchase_line_id = sm.purchase_line_id
             LEFT JOIN (
                    SELECT sval.move_id, SUM(sval.additional_landed_cost) AS landed_cost
                      FROM stock_valuation_adjustment_lines sval
                      JOIN stock_landed_cost slc ON slc.id = sval.cost_id
                     WHERE slc.state = 'done' AND sval.move_id IS NOT NULL
                  GROUP BY sval.move_id
                       ) lc ON lc.move_id = sm.id
                 WHERE sm.state = 'done'
            )
        """ % self._table)

    def action_open_move(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'res_id': self.move_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
