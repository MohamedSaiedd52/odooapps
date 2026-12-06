from datetime import datetime, timedelta

from odoo import api, models


class ReportWarehouseReceipt(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_warhouse_receipt_wiz'
    _description = 'Warehouse Receipts Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        date_obj_from = datetime.strptime(data['date_from'], '%Y-%m-%d')
        date_obj_to = datetime.strptime(data['date_to'], '%Y-%m-%d')
        pickings = self.env['stock.picking'].search([
            ('state', '=', 'done'),
            ('location_dest_id', 'child_of', data['location_id']),
            ('date_done', '>=', date_obj_from),
            ('date_done', '<', date_obj_to + timedelta(days=1)),
            ('picking_type_id.code', '=', 'incoming'),
        ], order="date_done DESC")
        PurchaseOrder = self.env['purchase.order']
        Requisition = self.env['purchase.requisition']
        # Quality columns are optional: they are printed when the receipts carry
        # quality checks with a released quantity (quality add-on installed).
        Check = self.env['quality.check'] if 'quality.check' in self.env else None
        has_quality = bool(
            Check is not None and 'check_ids' in self.env['stock.picking']._fields
            and all(f in Check._fields for f in ('accepted_qty', 'date_decis', 'decision_act')))
        lignes = []
        for sp in pickings:
            # Odoo 12 recognised the purchase receipts by an origin starting
            # with "PO"; the link to the purchase order is used first now.
            po = sp.purchase_id
            if not po and sp.origin and sp.origin.startswith('PO'):
                po = PurchaseOrder.search([('name', '=', sp.origin)], limit=1)
            te = Requisition
            po_name = te_name = ''
            if po:
                po_name = po.name
                te_name = po.requisition_id.name or po.origin or ''
                if te_name:
                    te = Requisition.search([('name', '=', te_name)], limit=1)
            for sm in sp.move_ids:
                line = {
                    'picking_name': sp.name,
                    'date_stock': sp.date_done,
                    'code': sm.product_id.default_code,
                    'name': sm.product_id.name,
                    'quantity_done': sm.quantity,
                    'unit': sm.product_uom.name,
                    'quality_quantity': '',
                    'date_quality': '',
                    'quality_req': '',
                    'po': po_name,
                    'te': te_name,
                    'diff_po': '',
                    'diff_quality': '',
                }
                # Quality figures are only printed when the product has a
                # single quality check on the receipt.
                product_check = False
                if has_quality:
                    product_check = sp.check_ids.filtered(lambda t: t.product_id == sm.product_id)
                    if len(product_check) != 1:
                        product_check = False
                if product_check:
                    line['quality_quantity'] = product_check.accepted_qty
                    line['date_quality'] = product_check.date_decis
                    line['quality_req'] = product_check.decision_act
                qty_in_po = 0.0
                qty_in_te = 0.0
                if po and te:
                    for pol in po.order_line:
                        if pol.product_id == sm.product_id:
                            qty_in_po = pol.product_qty
                    for tel in te.line_ids:
                        if tel.product_id == sm.product_id:
                            qty_in_te = tel.product_qty
                line['diff_po'] = qty_in_te - qty_in_po
                if product_check and product_check.accepted_qty:
                    line['diff_quality'] = qty_in_po - product_check.accepted_qty
                lignes.append(line)
        return {
            'doc_ids': docids,
            'doc_model': 'stock.receipts.report',
            'data': data,
            'lignes': lignes,
            'has_quality': has_quality,
        }
