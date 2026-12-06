import uuid
from collections import defaultdict
from datetime import date as date_type, datetime, time

from odoo import _, api, fields, models
from odoo.fields import Domain


class MsStockValueLedgerWizard(models.TransientModel):
    _name = 'ms.stock.value.ledger.wizard'
    _description = 'Stock Value Ledger Wizard'

    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        domain=[('is_storable', '=', True)])
    date_from = fields.Date(
        string='From',
        help="Rows before this date are summed in one opening balance row.")
    date_to = fields.Date(string='To')

    def action_open_ledger(self):
        self.ensure_one()
        return self.env['ms.stock.value.ledger.line'].action_open_ledger(
            self.product_id.id, date_from=self.date_from, date_to=self.date_to)


class MsStockValueLedgerLine(models.TransientModel):
    """ Ledger of one product: the valued stock moves and the journal items of
    its stock valuation account on one timeline, with both running balances.

    Stock side: same replay as the inventory valuation of Odoo
    (`ms.stock.value.trace.line`, following `product.product._compute_value`).
    Accounting side: posted journal items of the product on its stock
    valuation account, as in `res.company.stock_accounting_value`. """
    _name = 'ms.stock.value.ledger.line'
    _description = 'Stock Value Ledger Line'
    _order = 'sequence, id'

    token = fields.Char(index=True, readonly=True)
    sequence = fields.Integer(string='#', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    date = fields.Datetime(readonly=True)
    line_type = fields.Selection([
        ('opening', 'Opening balance'),
        ('in', 'Incoming'),
        ('out', 'Outgoing'),
        ('price', 'Price change'),
        ('entry', 'Journal entry only'),
        ('adjust', 'Adjustment'),
    ], string='Type', readonly=True)
    name = fields.Char(string='Document / Move', readonly=True)
    move_id = fields.Many2one('stock.move', string='Stock Move', readonly=True)
    account_move_id = fields.Many2one('account.move', string='Journal Entry', readonly=True)
    quantity = fields.Float(
        string='Qty In / Out', digits='Product Unit', readonly=True,
        help="Positive: received in the valued stock. Negative: left the valued stock.")
    unit_cost = fields.Float(string='Unit Cost', digits='Product Price', readonly=True)
    move_value = fields.Monetary(
        string='Move Value', readonly=True,
        help="Effect of this row on the inventory value.")
    balance_qty = fields.Float(string='Qty Balance', digits='Product Unit', readonly=True)
    balance_cost = fields.Float(string='Average Cost After', digits='Product Price', readonly=True)
    stock_value = fields.Monetary(
        string='Inventory Value', readonly=True,
        help="Value of the stock on hand after this row.")
    entry_amount = fields.Monetary(
        string='Journal Amount', readonly=True,
        help="Debit - credit posted on the stock valuation account by the journal entries of this row.")
    account_balance = fields.Monetary(
        string='Stock Account Balance', readonly=True,
        help="Balance of the posted journal items of the product on its stock valuation account after this row.")
    difference = fields.Monetary(
        string='Difference', readonly=True,
        help="Inventory Value - Stock Account Balance.")
    diff_change = fields.Monetary(
        string='Difference Change', readonly=True,
        help="How much this row changed the difference: Move Value - Journal Amount. "
             "The rows where it is not zero are the ones to look at.")
    note = fields.Text(string='Explanation', readonly=True)

    # -------------------------------------------------------------------------
    # Build
    # -------------------------------------------------------------------------
    @api.model
    def action_open_ledger(self, product_id, date_from=False, date_to=False):
        company = self.env.company
        self = self.with_context(allowed_company_ids=company.ids)
        currency = company.currency_id
        date_from = fields.Date.to_date(date_from) if date_from else False
        date_to = fields.Date.to_date(date_to) if date_to else False
        if date_to and date_to >= fields.Date.context_today(self):
            date_to = False
        at_date = datetime.combine(date_to, time.max) if date_to else False

        # sudo: same as the computation of total_value (compute_sudo).
        product = self.env['product.product'].sudo().with_company(company).browse(product_id)._with_valuation_context()
        if at_date:
            product = product.with_context(at_date=at_date, to_date=at_date)
        account = product._get_product_accounts()['stock_valuation']

        stock_rows = self._stock_rows(product, at_date)
        self._add_reported_value_row(product, date_to, stock_rows)
        rows = self._merge_journal_entries(product, account, date_to, stock_rows)
        rows = self._running_balances(rows, currency)
        if date_from:
            rows = self._collapse_before(rows, date_from)

        token = uuid.uuid4().hex
        for sequence, row in enumerate(rows, start=1):
            row.pop('day', None)
            row.update(token=token, sequence=sequence, product_id=product.id, currency_id=currency.id)
        self.create(rows)
        return {
            'type': 'ir.actions.act_window',
            'name': _("Stock Value Ledger: %(product)s - %(account)s",
                      product=product.display_name, account=account.display_name or _("no stock account")),
            'res_model': self._name,
            'views': [(self.env.ref('ms_stock_value_ledger.view_ms_stock_value_ledger_line_list').id, 'list')],
            'search_view_id': [self.env.ref('ms_stock_value_ledger.view_ms_stock_value_ledger_line_search').id],
            'domain': [('token', '=', token)],
            'limit': 200,
            'target': 'current',
        }

    def _local_day(self, moment):
        """ Day of a stock move in the timezone of the user, to compare it with
        the accounting date of the journal entries. """
        if not moment:
            return date_type.min
        return fields.Datetime.context_timestamp(self, moment).date()

    def _stock_rows(self, product, at_date):
        """ Inventory side, one row per valued stock move (or cost change). """
        Trace = self.env['ms.stock.value.trace.line']
        trace_rows = []
        if product.cost_method == 'average':
            Trace._trace_average(product, at_date, trace_rows)
        elif product.cost_method == 'fifo':
            self._trace_fifo_moves(product, at_date, trace_rows)
        else:
            Trace._trace_standard(product, at_date, trace_rows)
        rows = []
        day = date_type.min
        for trace in trace_rows:
            # Never go back in time: the order of the replay is kept.
            day = max(day, self._local_day(trace.get('date')))
            rows.append({
                'day': day,
                'date': trace.get('date') or False,
                'line_type': trace['event_type'],
                'name': trace.get('name'),
                'move_id': trace.get('move_id', False),
                'quantity': trace.get('quantity', 0.0),
                'unit_cost': trace.get('unit_cost', 0.0),
                'move_value': trace.get('value_change', 0.0),
                'balance_qty': trace.get('balance_qty', 0.0),
                'balance_cost': trace.get('balance_cost', 0.0),
                'stock_value': trace.get('balance_value', 0.0),
                'note': trace.get('note') or False,
            })
        return rows

    def _trace_fifo_moves(self, product, at_date, rows):
        """ FIFO: every move enters and leaves at the value stored on it (the
        value of an outgoing move is the cost of the receipts it consumed). """
        Trace = self.env['ms.stock.value.trace.line']
        quantity = value = 0.0
        for move in Trace._valued_moves(product, at_date):
            if move.is_dropship:
                continue
            move_qty = move._get_valued_qty()
            sign = 1 if move.is_in else -1
            quantity += sign * move_qty
            value += sign * move.value
            rows.append({
                'event_type': 'in' if move.is_in else 'out', 'date': move.date, 'name': move.reference,
                'move_id': move.id, 'quantity': sign * move_qty,
                'unit_cost': move.value / move_qty if move_qty else 0.0,
                'value_change': sign * move.value,
                'balance_qty': quantity, 'balance_value': value,
                'balance_cost': value / quantity if quantity else 0.0,
            })

    def _add_reported_value_row(self, product, date_to, rows):
        """ Last row when the replay of the moves does not give the inventory
        value Odoo reports (cost stored on the product, quantities outside the
        valued moves...). """
        currency = self.env.company.currency_id
        quantity = rows[-1]['balance_qty'] if rows else 0.0
        value = rows[-1]['stock_value'] if rows else 0.0
        reported_qty = product.qty_available
        reported_value = product.with_context(to_date=date_to or None).total_value
        if currency.is_zero(value - reported_value) and product.uom_id.compare(quantity, reported_qty) == 0:
            return
        reported_cost = reported_value / reported_qty if reported_qty else 0.0
        rows.append({
            'day': date_type.max,
            'date': False,
            'line_type': 'adjust',
            'name': _("Difference with the inventory valuation report"),
            'quantity': reported_qty - quantity,
            'unit_cost': reported_cost,
            'move_value': reported_value - value,
            'balance_qty': reported_qty,
            'balance_cost': reported_cost,
            'stock_value': reported_value,
            'note': _(
                "The moves above give %(value)s for %(qty)s units, the inventory valuation report uses "
                "%(r_value)s for %(r_qty)s units.",
                value=currency.format(value), qty=quantity,
                r_value=currency.format(reported_value), r_qty=reported_qty),
        })

    def _merge_journal_entries(self, product, account, date_to, stock_rows):
        """ Accounting side. The journal entry of a stock move goes on the row
        of that move (link of the move, else same reference); the other
        entries (vendor bills, landed costs, manual entries...) get a row of
        their own, at their accounting date. """
        if not account:
            return stock_rows
        company = self.env.company
        domain = Domain([
            ('account_id', '=', account.id),
            ('product_id', '=', product.id),
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
        ])
        if date_to:
            domain &= Domain([('date', '<=', date_to)])
        groups = self.env['account.move.line'].sudo()._read_group(domain, ['move_id'], ['balance:sum'])
        if not groups:
            return stock_rows

        # Rows of each stock move / reference.
        row_by_entry, rows_by_reference = {}, defaultdict(list)
        moves = self.env['stock.move'].sudo().browse([row['move_id'] for row in stock_rows if row.get('move_id')])
        entry_by_move = {move.id: move.account_move_id.id for move in moves}
        for index, row in enumerate(stock_rows):
            if not row.get('move_id'):
                continue
            if entry_by_move.get(row['move_id']):
                row_by_entry.setdefault(entry_by_move[row['move_id']], index)
            if row.get('name'):
                rows_by_reference[row['name']].append(index)
        used = defaultdict(int)  # index of the stock row -> number of entries on it

        def find_row(entry, balance):
            """ Row of the stock move the entry belongs to. Several moves can
            share a reference (inventory adjustments, split moves): the closest
            day wins, then the row without entry yet, then the closest value. """
            if entry.id in row_by_entry:
                return row_by_entry[entry.id]
            candidates = []
            parts = (entry.ref or '').split(' - ')
            # "WH/IN/0001" or "WH/IN/0001 - product name"
            for size in range(len(parts), 0, -1):
                candidates = rows_by_reference.get(' - '.join(parts[:size]))
                if candidates:
                    break
            if not candidates:
                return None
            return min(candidates, key=lambda index: (
                abs((stock_rows[index]['day'] - entry.date).days),
                used[index],
                abs(abs(stock_rows[index]['move_value']) - abs(balance)),
            ))

        opening = stock_rows[0] if stock_rows and stock_rows[0]['line_type'] == 'opening' else None
        amounts = defaultdict(float)  # index of the stock row -> journal amount
        entries = defaultdict(list)  # index of the stock row -> journal entries
        entry_rows = []
        for entry, balance in groups:
            index = find_row(entry, balance)
            if index is None and opening and entry.date < opening['day']:
                # Before the starting point of the replay: part of the opening balance.
                index = 0
            if index is not None:
                amounts[index] += balance
                used[index] += 1
                entries[index].append(entry.id)
                continue
            entry_rows.append({
                'day': entry.date,
                'date': datetime.combine(entry.date, time.min),
                'line_type': 'entry',
                'name': ' - '.join(part for part in (entry.name, entry.ref) if part),
                'account_move_id': entry.id,
                'entry_amount': balance,
                'note': _("Journal entry on the stock account without a stock move: it changes the "
                          "account balance but not the inventory value."),
            })
        for index, row in enumerate(stock_rows):
            row['entry_amount'] = amounts.get(index, 0.0)
            if entries.get(index):
                row['account_move_id'] = entries[index][0]

        # One timeline: the entries without move come after the moves of their day.
        keyed = [((row['day'], 0, index), row) for index, row in enumerate(stock_rows)]
        keyed += [((row['day'], 1, row['account_move_id']), row) for row in entry_rows]
        keyed.sort(key=lambda item: item[0])
        return [row for _key, row in keyed]

    def _running_balances(self, rows, currency):
        quantity = cost = stock_value = account_balance = difference = 0.0
        for row in rows:
            if row['line_type'] == 'entry':
                row.update(balance_qty=quantity, balance_cost=cost, stock_value=stock_value)
            else:
                quantity, cost, stock_value = row['balance_qty'], row['balance_cost'], row['stock_value']
            account_balance += row.get('entry_amount', 0.0)
            new_difference = currency.round(stock_value - account_balance)
            row.update(
                account_balance=account_balance,
                difference=new_difference,
                diff_change=currency.round(new_difference - difference),
            )
            difference = new_difference
        return rows

    def _collapse_before(self, rows, date_from):
        """ Replace the rows before `date_from` by one opening balance row. """
        before = [row for row in rows if row['day'] < date_from]
        if not before:
            return rows
        last = before[-1]
        opening = {
            'date': datetime.combine(date_from, time.min),
            'line_type': 'opening',
            'name': _("Opening balance"),
            # So that the totals of the columns give the closing balances.
            'quantity': last['balance_qty'],
            'unit_cost': last['balance_cost'],
            'move_value': last['stock_value'],
            'entry_amount': last['account_balance'],
            'diff_change': last['difference'],
            'balance_qty': last['balance_qty'],
            'balance_cost': last['balance_cost'],
            'stock_value': last['stock_value'],
            'account_balance': last['account_balance'],
            'difference': last['difference'],
            'note': _("Balances before %(date)s.", date=fields.Date.to_string(date_from)),
        }
        return [opening] + rows[len(before):]

    # -------------------------------------------------------------------------
    # Row drill-down
    # -------------------------------------------------------------------------
    def action_open_row(self):
        self.ensure_one()
        if self.move_id:
            return self.action_open_move()
        if self.account_move_id:
            return self.action_open_entry()
        return False

    def action_open_move(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move',
            'res_id': self.move_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_open_entry(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.account_move_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
