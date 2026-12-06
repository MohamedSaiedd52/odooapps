# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict
from datetime import datetime, time

from odoo import api, fields, models


class ReportStockInventaire(models.AbstractModel):
    _name = 'report.stock_inventaire_report.reportinventaire'
    _inherit = 'stock.inventaire.report.mixin'
    _description = 'Items Report'

    @api.model
    def _last_purchase_prices(self, products):
        """Unit price of the most recent confirmed purchase line per product
        (``last_purchase_price`` no longer exists on products)."""
        groups = self.env['purchase.order.line']._read_group(
            [('product_id', 'in', products.ids), ('state', 'in', ('purchase', 'done'))],
            ['product_id'], ['id:max'])
        lines = self.env['purchase.order.line'].browse([line_id for _product, line_id in groups])
        return {line.product_id.id: line.price_unit for line in lines}

    @api.model
    def _get_report_values(self, docids, data=None):
        Product = self.env['product.product']
        if data['article']:
            products = Product.browse(data['article'])
        elif data['categ_id']:
            products = Product.search([('categ_id', '=', data['categ_id'])])
        else:
            products = self._location_products(data['location_id'])
        day_to = datetime.combine(
            fields.Date.to_date(data['date_to']) or fields.Date.context_today(self), time.max)
        date_domain = [('state', '=', 'done'), ('date', '<=', day_to),
                       ('product_id', 'in', products.ids)]
        if data['date_from']:
            date_from = datetime.combine(fields.Date.to_date(data['date_from']), time.min)
            date_domain.append(('date', '>=', date_from))
        _quant_loc, domain_move_in_loc, domain_move_out_loc = Product._get_domain_locations()
        Move = self.env['stock.move']
        stock_in = {
            product.id: qty for product, qty in Move._read_group(
                date_domain + list(domain_move_in_loc), ['product_id'], ['product_qty:sum'])
        }
        stock_out = {
            product.id: qty for product, qty in Move._read_group(
                date_domain + list(domain_move_out_loc), ['product_id'], ['product_qty:sum'])
        }
        purchase_prices = self._last_purchase_prices(products)
        qty_at_date = {
            product.id: product.qty_available
            for product in products.with_context(to_date=day_to)
        }
        lignes = []
        for product in products:
            lignes.append({
                'product_id': product.name,
                'code': product.default_code,
                'total_stock_in': stock_in.get(product.id, 0.0),
                'total_stock_out': stock_out.get(product.id, 0.0),
                'qty_in_stock_date_to': qty_at_date.get(product.id, 0.0),
                'qty_in_stock': product.qty_available,
                'purchase_price': purchase_prices.get(product.id, 0.0),
                # ``stock_value`` in Odoo 12
                'stock_value': product.total_value,
            })

        return {
            'doc_ids': docids,
            'doc_model': 'stock.inventaire.report',
            'data': data,
            'lignes': lignes,
        }


class ReportStockMove(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_mouvements_stock'
    _inherit = 'stock.inventaire.report.mixin'
    _description = 'Stock Movements Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        location_id = data['location_id']
        domain = []
        if data['categ_id']:
            domain.append(('categ_id', '=', data['categ_id']))
        if data['article']:
            domain.append(('id', '=', data['article']))
        items = self.env['product.product'].search(domain)
        product_ids = items.ids if domain else None
        before = [('date', '<', data['date_from'])]
        in_before = self._moved_qty(location_id, True, before, product_ids)
        out_before = self._moved_qty(location_id, False, before, product_ids)
        move_domain = [
            ('state', '=', 'done'),
            ('date', '>=', data['date_from']),
            ('date', '<', self._day_after(data['date_to'])),
            '|', ('location_id', '=', location_id), ('location_dest_id', '=', location_id),
        ]
        if product_ids is not None:
            move_domain.append(('product_id', 'in', product_ids))
        moves_by_product = defaultdict(list)
        for move in self.env['stock.move.line'].search(move_domain):
            moves_by_product[move.product_id.id].append(move)
        pages = []
        for item in items:
            balance_begin = in_before.get(item.id, 0.0) - out_before.get(item.id, 0.0)
            received = outgoing = 0.0
            transactions = moves_by_product.get(item.id, [])
            for move in transactions:
                if move.location_dest_id.id == location_id:
                    received += move.quantity
                else:
                    outgoing += move.quantity
            if not data['article'] and not transactions and not balance_begin:
                # nothing to print for this product
                continue
            pages.append({
                'code': item.default_code,
                'name': item.name,
                'Balance_begin': balance_begin,
                'received': received,
                'outgoing': outgoing,
                'trasaction': transactions,
                'Balance_end': round(balance_begin + received - outgoing, 2),
            })
        return {
            'doc_ids': docids,
            'doc_model': 'stock.move.report',
            'data': data,
            'pages': pages,
        }
