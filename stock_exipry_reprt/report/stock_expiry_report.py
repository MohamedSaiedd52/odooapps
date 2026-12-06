# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models


class CustomReport(models.AbstractModel):
    _name = "report.stock_exipry_reprt.stock_expiry_reports"
    _description = 'Stock Expiry Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        # Lots expiring in the period (``life_date`` of ``stock.production.lot``
        # in Odoo 12 is ``expiration_date`` of ``stock.lot``) with the
        # locations holding them.
        domain = [
            ('lot_id.expiration_date', '>=', data['date_start']),
            ('lot_id.expiration_date', '<', fields.Date.to_date(data['date_end']) + timedelta(days=1)),
            # only what is really on hand: the counterpart quants of inventory
            # adjustments (virtual locations, negative quantity) carry the lot too
            ('location_id.usage', 'in', ('internal', 'transit')),
            ('quantity', '>', 0),
        ]
        if data['product_id']:
            domain.append(('product_id', '=', data['product_id']))
        quants = self.env['stock.quant'].search(domain)
        seen = set()
        dat = []
        for quant in quants:
            key = (quant.lot_id.id, quant.location_id.id)
            if key in seen:
                continue
            seen.add(key)
            lot = quant.lot_id
            dat.append({
                'name': lot.name,
                'life_date': fields.Datetime.context_timestamp(self, lot.expiration_date),
                'product_id': lot.product_id.id,
                'product_name': lot.product_id.name,
                'product_code': lot.product_id.default_code,
                'location_name': quant.location_id.complete_name,
                'location_id': quant.location_id.id,
            })
        dat.sort(key=lambda line: (line['life_date'], line['name'] or ''))
        # ``count`` is 0 when a location is selected and holds none of the
        # expiring lots: the template prints a notice instead of the table.
        count = 1
        if data['int_location']:
            in_location = [line for line in dat if line['location_id'] == data['int_location']]
            if in_location:
                dat = in_location
            else:
                count = 0
        return {
            'doc_ids': docids,
            'doc_model': 'stockz.expiry',
            'dat': dat,
            'count': count,
            'data': data,
        }
