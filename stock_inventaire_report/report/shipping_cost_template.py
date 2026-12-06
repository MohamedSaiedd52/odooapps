from odoo import api, models


class ReportShippingCost(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_shipping_cost_wiz'
    _inherit = 'stock.inventaire.report.mixin'
    _description = 'Shipping Cost Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        domain = [
            ('date_done', '>=', data['date_from']),
            ('date_done', '<', self._day_after(data['date_to'])),
            ('state', '=', 'done'),
            ('picking_type_id.code', '=', 'incoming'),
        ]
        if data['location_id']:
            domain.append(('location_dest_id', 'child_of', data['location_id']))
        if data['stock_picking_id']:
            domain.append(('id', '=', data['stock_picking_id']))
        pickings = self.env['stock.picking'].search(domain)
        lignes = []
        for sp in pickings:
            # Odoo 12 recognised the purchase receipts by an origin starting
            # with "PO"; the link to the purchase order is used first now.
            purchase_orders = sp.purchase_id
            if not purchase_orders and sp.origin and sp.origin.startswith('PO'):
                purchase_orders = self.env['purchase.order'].search([('name', '=', sp.origin)])
            from_po = bool(purchase_orders)
            invoice = self.env['account.move']
            line = {
                'date': sp.date_done,
                'picking_id': sp.name,
                'purchase_id': '---',
                'invoice_id': '---',
            }
            if from_po:
                line['purchase_id'] = ', '.join(purchase_orders.mapped('name'))
                line['invoice_id'] = purchase_orders.invoice_ids[:1].name or ''
            elif sp.origin:
                # Receipt created from a vendor bill: the origin is its number
                # (``account.invoice`` in Odoo 12, ``account.move`` now).
                line['invoice_id'] = sp.origin
                invoice = self.env['account.move'].search([
                    ('name', '=', sp.origin),
                    ('move_type', 'in', ('in_invoice', 'in_refund', 'out_invoice', 'out_refund')),
                ], limit=1)
            landed_costs = self.env['stock.landed.cost'].search([
                ('picking_ids', 'in', sp.id), ('state', '=', 'done')])
            sub_ligne = []
            for item in sp.move_ids:
                sub_dict = {
                    'product_id': item.product_id.name,
                    'quantity': item.quantity,
                    'unit': item.product_uom.name,
                    'price': 0.0,
                }
                if from_po:
                    for bill_line in purchase_orders.order_line.invoice_lines:
                        if bill_line.product_id == item.product_id:
                            sub_dict['price'] = bill_line.price_unit
                else:
                    for invoice_line in invoice.invoice_line_ids:
                        if invoice_line.product_id == item.product_id:
                            sub_dict['price'] = invoice_line.price_unit
                lended_cost = []
                cost_total = 0.0
                for stc in landed_costs:
                    for cl in stc.cost_lines:
                        sub_dict2 = {
                            'name': cl.product_id.name,
                            'method': cl.split_method,
                            'cost': 0.0,
                        }
                        for val in stc.valuation_adjustment_lines:
                            if (val.cost_line_id.name == cl.product_id.name
                                    and val.product_id.name == item.product_id.name):
                                sub_dict2['cost'] = val.additional_landed_cost
                                cost_total += sub_dict2['cost']
                        lended_cost.append(sub_dict2)
                sub_dict['cost'] = lended_cost
                sub_dict['total_cost'] = (sub_dict['quantity'] * sub_dict['price']) + cost_total
                if sub_dict['quantity'] == 0:
                    sub_dict['unit_cost'] = 0
                else:
                    sub_dict['unit_cost'] = sub_dict['total_cost'] / sub_dict['quantity']
                sub_ligne.append(sub_dict)
            line['item'] = sub_ligne
            lignes.append(line)
        return {
            'doc_ids': docids,
            'doc_model': 'shipping.cost',
            'data': data,
            'lignes': lignes,
        }
