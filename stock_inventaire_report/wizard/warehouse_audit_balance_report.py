from odoo import fields, models


class StockAuditReport(models.TransientModel):
    _name = 'stock.audit.report'
    _inherit = 'stock.inventaire.wizard.mixin'
    _description = 'Warehouse Audit Balance Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', default=fields.Date.context_today, required=True)
    location_id = fields.Many2one('stock.location', domain=[('usage', '=', 'internal')],
                                  required=True, string="Location")
    categ_id = fields.Many2one('product.category', 'Category')

    def print_pro_order_report(self):
        self.ensure_one()
        data = {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'categ_id': self.categ_id.id,
                'location_name': self.location_id.name,
                'categ_name': self.categ_id.name}
        return self.env.ref('stock_inventaire_report.report_warehouse_audit_balance').report_action(self, data=data)
