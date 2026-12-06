# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2004-2010 Tiny SPRL (<http://tiny.be>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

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
