# -*- coding: utf-8 -*-

from odoo import models, fields


class StockReport(models.TransientModel):
    _name = "wizard.stock.history"
    _description = "Current Stock History"

    warehouse = fields.Many2many('stock.warehouse', 'wh_wiz_rel', 'wh', 'wiz', string='Warehouse', required=True)
    category = fields.Many2many('product.category', 'categ_wiz_rel', 'categ', 'wiz', string='Category')

    def export_xls(self):
        self.ensure_one()
        datas = {
            'ids': self.ids,
            'model': 'wizard.stock.history',
        }
        return self.env.ref('export_stockinfo_with_out_cost_xls.stock_xlsx').report_action(self, data=datas, config=False)
