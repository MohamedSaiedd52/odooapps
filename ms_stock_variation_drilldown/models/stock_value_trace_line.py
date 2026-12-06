import uuid
from datetime import datetime, time

from odoo import _, api, fields, models
from odoo.fields import Domain


class MsStockValueTraceLine(models.TransientModel):
    """ Step by step explanation of the inventory value of one product:
    every valued stock move (and manual price change) with the running
    quantity, value and unit cost, following the computation of
    `product.product._compute_value` (stock_account). """
    _name = 'ms.stock.value.trace.line'
    _description = 'Inventory Value Trace Line'
    _order = 'sequence, id'

    token = fields.Char(index=True, readonly=True)
    sequence = fields.Integer(readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    date = fields.Datetime(readonly=True)
    event_type = fields.Selection([
        ('opening', 'Opening'),
        ('in', 'Incoming'),
        ('out', 'Outgoing'),
        ('price', 'Price change'),
        ('adjust', 'Adjustment'),
        ('result', 'Result'),
    ], string='Event', readonly=True)
    name = fields.Char(string='Reference', readonly=True)
    move_id = fields.Many2one('stock.move', string='Stock Move', readonly=True)
    quantity = fields.Float(string='Quantity', digits='Product Unit', readonly=True)
    unit_cost = fields.Float(string='Unit Cost Used', digits='Product Price', readonly=True)
    value_change = fields.Monetary(
        string='Value Counted', readonly=True,
        help="Effect of this line on the inventory value.")
    stored_value = fields.Monetary(
        string='Value on Move', readonly=True,
        help="Value stored on the stock move. For outgoing moves it can differ from the value counted, "
             "when the cost of an earlier receipt was changed afterwards (vendor bill, landed cost).")
    note = fields.Text(string='Explanation', readonly=True)
    balance_qty = fields.Float(string='Qty After', digits='Product Unit', readonly=True)
    balance_value = fields.Monetary(string='Value After', readonly=True)
    balance_cost = fields.Float(string='Cost After', digits='Product Price', readonly=True)

    # -------------------------------------------------------------------------
    # Build
    # -------------------------------------------------------------------------
    @api.model
    def action_open_trace(self, product_id, date=False):
        company = self.env.company
        self = self.with_context(allowed_company_ids=company.ids)
        currency = company.currency_id
        if isinstance(date, str):
            date = fields.Date.from_string(date)
        if date == fields.Date.context_today(self):
            date = False
        at_date = datetime.combine(date, time.max) if date else False

        # sudo: same as the computation of total_value (compute_sudo).
        product = self.env['product.product'].sudo().with_company(company).browse(product_id)._with_valuation_context()
        if at_date:
            product = product.with_context(at_date=at_date, to_date=at_date)
        reported_qty = product.qty_available
        reported_value = product.with_context(to_date=date or None).total_value

        rows = []
        if product.cost_method == 'average':
            qty, value, cost = self._trace_average(product, at_date, rows)
        elif product.cost_method == 'fifo':
            qty, value, cost = self._trace_fifo(product, at_date, rows)
        else:
            qty, value, cost = self._trace_standard(product, at_date, rows)

        if not currency.is_zero(value - reported_value) or product.uom_id.compare(qty, reported_qty) != 0:
            reported_cost = reported_value / reported_qty if reported_qty else cost
            rows.append({
                'event_type': 'adjust',
                'name': _("Difference with the reported value"),
                'quantity': reported_qty - qty,
                'unit_cost': reported_cost,
                'value_change': reported_value - value,
                'note': _(
                    "The lines above give %(value)s (%(qty)s x %(cost)s) but the report uses %(r_value)s "
                    "(%(r_qty)s x %(r_cost)s): the cost stored on the product differs from the cost recalculated "
                    "from the moves, or some quantity is outside the valued moves.",
                    value=currency.format(value), qty=qty, cost=round(cost, 4),
                    r_value=currency.format(reported_value), r_qty=reported_qty, r_cost=round(reported_cost, 4)),
                'balance_qty': reported_qty,
                'balance_value': reported_value,
                'balance_cost': reported_cost,
            })
        rows.append({
            'event_type': 'result',
            'name': _("Inventory value in the report"),
            'unit_cost': reported_value / reported_qty if reported_qty else 0.0,
            'note': _("%(qty)s x %(cost)s = %(value)s", qty=reported_qty,
                      cost=round(reported_value / reported_qty, 4) if reported_qty else 0.0,
                      value=currency.format(reported_value)),
            'balance_qty': reported_qty,
            'balance_value': reported_value,
            'balance_cost': reported_value / reported_qty if reported_qty else 0.0,
        })

        token = uuid.uuid4().hex
        for sequence, row in enumerate(rows, start=1):
            row.update(token=token, sequence=sequence, product_id=product.id, currency_id=currency.id)
        self.create(rows)
        method = dict(product._fields['cost_method']._description_selection(self.env)).get(product.cost_method, '')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Inventory Value: %(product)s (%(method)s)", product=product.display_name, method=method),
            'res_model': self._name,
            'views': [(self.env.ref('ms_stock_variation_drilldown.view_ms_stock_value_trace_line_list').id, 'list')],
            'domain': [('token', '=', token)],
            'target': 'current',
        }

    def _valued_moves(self, product, at_date, after=False):
        domain = Domain([
            ('product_id', '=', product.id),
            ('company_id', '=', self.env.company.id),
            '|', '|', ('is_in', '=', True), ('is_dropship', '=', True), ('is_out', '=', True),
        ])
        if at_date:
            domain &= Domain([('date', '<=', at_date)])
        if after:
            domain &= Domain([('date', '>', after)])
        return self.env['stock.move'].sudo().search(domain, order='date, id')

    def _manual_values(self, product, at_date):
        domain = Domain([
            ('product_id', '=', product.id), ('move_id', '=', False), ('lot_id', '=', False),
            ('company_id', '=', self.env.company.id),
        ])
        if at_date:
            domain &= Domain([('date', '<=', at_date)])
        return self.env['product.value'].sudo().search(domain, order='date, id')

    def _trace_average(self, product, at_date, rows, value_overrides=None, return_overrides=None):
        """ Same replay as `_run_average_batch`: starts at the last manual cost,
        incoming moves add their current value, outgoing moves leave at the
        average of that moment. Vendor returns valued at the cost of their
        receipt leave at that value and the average is recomputed.

        :param rows: list filled with the explanation lines, None to only compute
        :param value_overrides: {receipt move id: value} to simulate
        :param return_overrides: {vendor return move id: value} to simulate
        """
        value_overrides = value_overrides or {}
        return_overrides = return_overrides or {}
        build = rows is not None
        quantity = value = cost = 0.0
        start = False
        last_manual = self._manual_values(product, at_date)[-1:]
        if last_manual:
            start = last_manual.date
            cost = last_manual.value
            quantity = product.with_context(to_date=start).qty_available
            value = cost * quantity
            if build:
                rows.append({
                    'event_type': 'opening', 'date': start if start.year > 1900 else False,
                    'name': last_manual.description or _("Manual cost"),
                    'quantity': quantity, 'unit_cost': cost, 'value_change': value,
                    'note': _("Starting point: last manual cost of the product and the quantity on hand at that time."),
                    'balance_qty': quantity, 'balance_value': value, 'balance_cost': cost,
                })
        moves = self._valued_moves(product, at_date, after=start)
        if moves and not last_manual:
            first_qty = moves[0]._get_valued_qty()
            cost = value_overrides.get(moves[0].id, moves[0].value) / first_qty if first_qty else 0.0
        for move in moves:
            move_qty = move._get_valued_qty()
            if move.is_in or move.is_dropship:
                in_value = move._get_value(forced_std_price=cost) if move.is_dropship else value_overrides.get(move.id, move.value)
                previous_qty = quantity
                quantity += move_qty
                if previous_qty > 0:
                    value += in_value
                    cost = value / quantity if quantity else cost
                else:
                    cost = in_value / move_qty if move_qty else cost
                    old_value = value
                    value = cost * quantity
                    in_value = value - old_value
                if build:
                    note = move.value_justification or ''
                    if previous_qty < 0:
                        note = (note + '\n' if note else '') + _(
                            "Stock was negative: the whole balance is re-valued at the cost of this receipt.")
                    rows.append({
                        'event_type': 'in', 'date': move.date, 'name': move.reference, 'move_id': move.id,
                        'quantity': move_qty, 'unit_cost': move.value / move_qty if move_qty else 0.0,
                        'value_change': in_value, 'stored_value': move.value, 'note': note,
                        'balance_qty': quantity, 'balance_value': value, 'balance_cost': cost,
                    })
            if move.is_out or move.is_dropship:
                out_value = move_qty * cost
                unit_cost = cost
                note = ''
                receipt_value = False
                if not move.is_dropship:
                    if move.id in return_overrides:
                        receipt_value = return_overrides[move.id]
                    elif move.ms_return_at_receipt_cost:
                        receipt_value = move.value
                if receipt_value is not False:
                    left_qty = quantity - move_qty
                    left_value = value - receipt_value
                    if product.uom_id.compare(left_qty, 0) > 0 and left_value >= 0:
                        # Leaves at the value of its receipt: the average of what stays changes.
                        out_value = receipt_value
                        unit_cost = receipt_value / move_qty if move_qty else cost
                        cost = left_value / left_qty
                        note = _(
                            "Vendor return: leaves at the cost of its receipt %(receipt)s (bill price), "
                            "not at the average cost.",
                            receipt=move.origin_returned_move_id.reference or '')
                    else:
                        note = _(
                            "Vendor return counted at the average cost: the stock left cannot carry the "
                            "difference with the cost of its receipt (%(stored)s).",
                            stored=move.company_currency_id.format(receipt_value))
                elif build and not move.company_currency_id.is_zero(out_value - move.value):
                    note = _(
                        "Leaves at the average cost recalculated today (%(cost)s). The move itself was valued "
                        "%(stored)s when it was done: the cost of an earlier receipt changed afterwards.",
                        cost=round(cost, 4), stored=move.company_currency_id.format(move.value))
                value -= out_value
                quantity -= move_qty
                if build:
                    rows.append({
                        'event_type': 'out', 'date': move.date, 'name': move.reference, 'move_id': move.id,
                        'quantity': -move_qty, 'unit_cost': unit_cost,
                        'value_change': -out_value, 'stored_value': -move.value, 'note': note,
                        'balance_qty': quantity, 'balance_value': value, 'balance_cost': cost,
                    })
        return quantity, value, cost

    def _trace_standard(self, product, at_date, rows):
        """ Standard price: value = quantity on hand x standard price. """
        manual = self._manual_values(product, at_date)
        price = manual[0].value if manual else product.standard_price
        events = [(pv.date, 0, pv) for pv in manual[1:]] + [(m.date, 1, m) for m in self._valued_moves(product, at_date)]
        events.sort(key=lambda ev: (ev[0], ev[1], ev[2].id))
        quantity = 0.0
        if manual:
            rows.append({
                'event_type': 'opening', 'date': manual[0].date if manual[0].date.year > 1900 else False,
                'name': manual[0].description or _("Standard price"), 'unit_cost': price,
                'note': _("Standard price at the start."), 'balance_cost': price,
            })
        for _date, kind, record in events:
            if kind == 0:
                change = quantity * (record.value - price)
                price = record.value
                rows.append({
                    'event_type': 'price', 'date': record.date, 'name': record.description or _("Price change"),
                    'unit_cost': price, 'value_change': change,
                    'note': _("Standard price changed: the quantity on hand is re-valued, no journal entry is posted."),
                    'balance_qty': quantity, 'balance_value': quantity * price, 'balance_cost': price,
                })
                continue
            move_qty = record._get_valued_qty()
            signed = (move_qty if record.is_in or record.is_dropship else 0.0) - (move_qty if record.is_out or record.is_dropship else 0.0)
            quantity += signed
            note = record.value_justification or ''
            if not record.company_currency_id.is_zero(abs(signed) * price - record.value):
                note = (note + '\n' if note else '') + _(
                    "Counted at the standard price (%(price)s); the move itself carries %(stored)s.",
                    price=round(price, 4), stored=record.company_currency_id.format(record.value))
            rows.append({
                'event_type': 'in' if signed >= 0 else 'out', 'date': record.date, 'name': record.reference,
                'move_id': record.id, 'quantity': signed, 'unit_cost': price, 'value_change': signed * price,
                'stored_value': record.value if signed >= 0 else -record.value, 'note': note,
                'balance_qty': quantity, 'balance_value': quantity * price, 'balance_cost': price,
            })
        return quantity, quantity * price, price

    def _trace_fifo(self, product, at_date, rows):
        """ FIFO: the value is the value of the last receipts still in stock. """
        stack, qty_on_first = product._run_fifo_get_stack(at_date=at_date)
        quantity = value = 0.0
        for index, move in enumerate(stack):
            move_qty = move._get_valued_qty()
            kept = qty_on_first if index == 0 and qty_on_first else move_qty
            kept_value = move.value * kept / move_qty if move_qty else 0.0
            quantity += kept
            value += kept_value
            rows.append({
                'event_type': 'in', 'date': move.date, 'name': move.reference, 'move_id': move.id,
                'quantity': kept, 'unit_cost': move.value / move_qty if move_qty else 0.0,
                'value_change': kept_value, 'stored_value': move.value,
                'note': (move.value_justification or '') + (
                    '\n' + _("Only %(kept)s of %(qty)s are still in stock.", kept=kept, qty=move_qty) if kept != move_qty else ''),
                'balance_qty': quantity, 'balance_value': value,
                'balance_cost': value / quantity if quantity else 0.0,
            })
        return quantity, value, value / quantity if quantity else 0.0

    def action_open_move(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'res_id': self.move_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
