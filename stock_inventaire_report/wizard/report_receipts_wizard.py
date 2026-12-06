from odoo import fields, models


class StockReceiptsReport(models.TransientModel):
    _name = 'stock.receipts.report'
    _description = 'Warehouse Receipts Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', default=fields.Date.context_today, required=True)
    location_id = fields.Many2one('stock.location', required=True,
                                  domain=[('usage', '=', 'internal')], string="Location")

    def print_pro_order_report(self):
        self.ensure_one()
        data = {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'location_name': self.location_id.name}
        return self.env.ref('stock_inventaire_report.report_warhouse_receipt').report_action(self, data=data)
