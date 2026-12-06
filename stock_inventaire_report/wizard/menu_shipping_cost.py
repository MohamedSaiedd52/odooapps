from odoo import api, fields, models


class ShippingCostReport(models.TransientModel):
    _name = 'shipping.cost'
    _description = 'Shipping Cost Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', required=True)
    location_id = fields.Many2one('stock.location', string="Location", required=True,
                                  domain=[('usage', '=', 'internal')])
    stock_picking_id = fields.Many2one('stock.picking', string="Shipment No.")

    @api.onchange('location_id')
    def onchange_location_id(self):
        self.stock_picking_id = False

    def print_report(self):
        self.ensure_one()
        data = {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'location_name': self.location_id.name,
                'stock_picking_id': self.stock_picking_id.id,
                'stock_picking_name': self.stock_picking_id.name, }
        return self.env.ref('stock_inventaire_report.report_shipping_cost').report_action(self, data=data)
