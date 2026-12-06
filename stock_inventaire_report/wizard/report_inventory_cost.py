from odoo import fields, models


class InventoryCostReport(models.TransientModel):
    _name = 'inventory.cost.report'
    _description = 'Inventory Cost Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    location_id = fields.Many2one('stock.location', string="Location", required=True,
                                  domain=[('usage', '=', 'internal')])

    def print_pro_order_report(self):
        self.ensure_one()
        data = {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'location_name': self.location_id.name}
        return self.env.ref('stock_inventaire_report.report_iventory_cost').report_action(self, data=data)
