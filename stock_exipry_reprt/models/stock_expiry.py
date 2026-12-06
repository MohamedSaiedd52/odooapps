# -*- coding: utf-8 -*-
from odoo import fields, models


class StockExpiry(models.TransientModel):
    _name = 'stockz.expiry'
    _description = 'Stock Expiry Report Wizard'

    date_start = fields.Date(string='Date Start', required=True)
    date_end = fields.Date(string="End Date", required=True)
    product_id = fields.Many2one('product.product', string="Product")
    int_location = fields.Many2one('stock.location', string='Location')

    current_user = fields.Many2one('res.users', compute='_get_current_user')

    def _get_current_user(self):
        for rec in self:
            rec.current_user = self.env.user

    def print_report(self):
        self.ensure_one()
        data = {
            'date_start': fields.Date.to_string(self.date_start),
            'date_end': fields.Date.to_string(self.date_end),
            'product_id': self.product_id.id,
            'product_name': self.product_id.display_name,
            'int_location': self.int_location.id,
            'location_name': self.int_location.complete_name,
        }
        return self.env.ref('stock_exipry_reprt.stock_expiry_pdf').report_action(self, data=data)
