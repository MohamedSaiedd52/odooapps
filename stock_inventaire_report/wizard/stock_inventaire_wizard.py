
from odoo import api, fields, models


class StockInventaireReport(models.TransientModel):
    _name = 'stock.inventaire.report'
    _inherit = 'stock.inventaire.wizard.mixin'
    _description = 'Items Report Wizard'

    date_from = fields.Date('Start Date')
    date_to = fields.Date('End Date', default=fields.Date.context_today)
    location_id = fields.Many2one('stock.location', required=True,
                                  string="Location", domain=[('usage', '=', 'internal')])
    categ_id = fields.Many2one('product.category', 'Category')
    article = fields.Many2one('product.product', 'Product')

    @api.onchange('categ_id')
    def _onchange_categ_id(self):
        if self.article and self.categ_id and self.article.categ_id != self.categ_id:
            self.article = False

    def print_report(self):
        self.ensure_one()
        data = {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'categ_id': self.categ_id.id,
                'categ_name': self.categ_id.name,
                'article': self.article.id,
                'article_name': self.article.name,
                'location_id': self.location_id.id,
                'location_name': self.location_id.name}
        return self.env.ref('stock_inventaire_report.action_report_inventaire').report_action(self, data=data)


class StockMoveReport(models.TransientModel):
    _name = 'stock.move.report'
    _description = 'Stock Movements Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', default=fields.Date.context_today, required=True)
    categ_id = fields.Many2one('product.category', 'Product Category')
    article = fields.Many2one('product.product', 'Product')
    location_id = fields.Many2one('stock.location', required=True, string="Location")

    @api.onchange('categ_id')
    def _onchange_categ_id(self):
        self.article = False

    def print_move_report(self):
        self.ensure_one()
        data = {'categ_id': self.categ_id.id,
                'categ_name': self.categ_id.name,
                'article': self.article.id,
                'article_name': self.article.name,
                'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'location_name': self.location_id.name}
        return self.env.ref('stock_inventaire_report.action_report_move').report_action(self, data=data)
