from collections import defaultdict
from datetime import datetime

from odoo import fields, models

SKIP_KEY = 'ms_return_at_po_price'


class StockMove(models.Model):
    """ Value the returned part of a purchase receipt at the bill price.

    Core (purchase_stock `_get_value_from_account_move`) values a receipt on
    its full quantity: the net billed quantity (bills - credit notes) at the
    bill price and the rest at the purchase order price ("not billed"). When
    part of the receipt went back to the vendor, that rest is the returned
    quantity: it will never be billed, so the receipt and the average cost
    keep a share of the old purchase order price.

    Here the "not billed" rest is valued at the billed unit price up to the
    returned quantity; only what is really still to be billed keeps the
    purchase order price. """
    _inherit = 'stock.move'

    ms_lc_return_account_move_id = fields.Many2one(
        'account.move', string='Landed Cost Return Entry', copy=False, readonly=True,
        index='btree_not_null',
        help="Journal entry giving back to the expense account the landed costs "
             "carried by the quantity returned to the vendor.")
    ms_return_at_receipt_cost = fields.Boolean(
        string='Return Valued at Receipt Cost', copy=False, readonly=True,
        help="Vendor return valued at the unit value of the receipt it returns (bill price) "
             "instead of the average cost of the product.")

    def _ms_returned_qty(self, at_date=None):
        """ Quantity of this receipt sent back to the vendor (product UoM). """
        self.ensure_one()
        if at_date and not isinstance(at_date, datetime):
            at_date = datetime.combine(at_date, datetime.max.time())
        return sum(
            move._get_valued_qty() for move in self.returned_move_ids
            if move.state == 'done' and move.is_out and (not at_date or move.date <= at_date))

    def _ms_return_bill_price_applies(self):
        self.ensure_one()
        return bool(
            not self.env.context.get(SKIP_KEY)
            and self.purchase_line_id
            and self.is_in
            and not self.origin_returned_move_id
            and (self.returned_move_ids or self._ms_has_credit_note())
            and self.product_id.cost_method in ('average', 'fifo'))

    def _ms_has_credit_note(self):
        self.ensure_one()
        return any(
            aml.move_type == 'in_refund' and aml.move_id.state == 'posted'
            for aml in self.purchase_line_id.invoice_lines)

    def _ms_credited_qty(self, at_date=None):
        """ Quantity of the purchase line credited by the vendor (product UoM).

        A credit note comes with a vendor return, before or after it. Between
        the two, core values the credited quantity at the purchase order price
        again: the cost of the product moves for a while and whatever leaves
        the stock meanwhile takes a wrong cost. The credited quantity is kept
        at the bill price, like the returned quantity. """
        self.ensure_one()
        if isinstance(at_date, datetime):
            at_date = at_date.date()
        quantity = 0.0
        for aml in self.purchase_line_id.invoice_lines:
            if aml.move_type != 'in_refund' or aml.move_id.state != 'posted':
                continue
            if at_date and aml.date > at_date:
                continue
            quantity += self._get_quantity_from_bill(aml, 0)
        return quantity

    def _ms_bill_unit_price(self, at_date=None):
        """ Unit price of the bills of this receipt (company currency, product UoM).

        Net of the credit notes while something is still billed. When the bills
        are fully credited (whole receipt returned and refunded) the net is
        empty: the price of the bills themselves is used, it is the price the
        vendor credits. """
        self.ensure_one()
        bill = self._get_value_from_account_move(self._get_valued_qty(), at_date=at_date)
        if (bill.get('quantity') or 0.0) > 0:
            return bill['value'] / bill['quantity']
        if isinstance(at_date, datetime):
            at_date = at_date.date()
        quantity = value = 0.0
        for aml in self.purchase_line_id.invoice_lines:
            if aml.move_type != 'in_invoice' or aml.move_id.state != 'posted':
                continue
            if at_date and aml.date > at_date:
                continue
            quantity += self._get_quantity_from_bill(aml, 0)
            value += self._get_value_from_bill(aml)
        return value / quantity if quantity > 0 else 0.0

    # -------------------------------------------------------------------------
    # Vendor returns leave at the unit value of their receipt
    # -------------------------------------------------------------------------
    def _ms_vendor_return_applies(self):
        """ Outgoing return of a purchase receipt, average cost product. """
        self.ensure_one()
        origin = self.origin_returned_move_id
        return bool(
            not self.env.context.get(SKIP_KEY)
            and origin
            and origin.purchase_line_id
            and origin.is_in
            and origin.state == 'done'
            and self._is_out()
            and self.product_id == origin.product_id
            and self.product_id.cost_method == 'average'
            and not self.product_id.lot_valuated)

    def _ms_return_unit_cost(self, receipt_value=None, prorata=None):
        """ Unit cost at which the returns of this receipt leave the stock.

        The bill price, the price the vendor credits, plus the share of the
        landed costs of the receipt: the returned quantity takes its landed
        costs out of the stock, they are an expense (the landed cost entry only
        capitalises the quantity still in stock, and
        `_ms_post_return_landed_cost` gives back what was capitalised before
        the return). The quantity kept and not billed yet (purchase order
        price) stays in stock. Without a bill, or when the receipt carries a
        value set by hand, the return takes its share of the value of the
        receipt.

        :param receipt_value: value of the receipt to simulate (default: stored)
        :param prorata: force the share of the receipt value (default: detect)
        """
        self.ensure_one()
        if prorata is None:
            prorata = bool(self.env['product.value'].sudo().search_count([('move_id', '=', self.id)], limit=1))
        if not prorata:
            bill_unit = self._ms_bill_unit_price()
            if bill_unit:
                return bill_unit + self._ms_landed_cost_unit()
        receipt_qty = self._get_valued_qty()
        value = self.value if receipt_value is None else receipt_value
        return value / receipt_qty if self.product_uom.compare(receipt_qty, 0) > 0 else 0.0

    def _ms_landed_cost_lines(self, posted_only=False):
        """ Validated landed cost lines applied on this receipt. """
        self.ensure_one()
        if 'stock.valuation.adjustment.lines' not in self.env:
            return []
        domain = [('move_id', '=', self.id), ('cost_id.state', '=', 'done')]
        if posted_only:
            domain.append(('cost_id.account_move_id', '!=', False))
        return self.env['stock.valuation.adjustment.lines'].sudo().search(domain)

    def _ms_landed_cost_unit(self):
        """ Landed costs of this receipt per received unit (product UoM). """
        self.ensure_one()
        receipt_qty = self._get_valued_qty()
        if self.product_uom.compare(receipt_qty, 0) <= 0:
            return 0.0
        return sum(line.additional_landed_cost for line in self._ms_landed_cost_lines()) / receipt_qty

    def _ms_post_return_landed_cost(self):
        """ Vendor return of a receipt that already carries landed costs.

        The landed cost entry capitalised them on the stock valuation account
        and the credit note of the vendor only takes the bill price back: the
        share of the returned quantity is given back to the expense account of
        the landed cost, so the stock account follows the inventory value.
        Landed costs validated after the return need nothing: their entry only
        capitalises the quantity still in stock. """
        for move in self:
            if move.ms_lc_return_account_move_id or move.state != 'done' or not move._ms_vendor_return_applies():
                continue
            move = move.with_company(move.company_id)
            product = move.product_id
            if product.valuation != 'real_time':
                continue
            receipt = move.origin_returned_move_id
            # A value set by hand on the receipt does not include the landed costs.
            if self.env['product.value'].sudo().search_count([('move_id', '=', receipt.id)], limit=1):
                continue
            receipt_qty = receipt._get_valued_qty()
            returned_qty = move._get_valued_qty()
            if move.product_uom.compare(receipt_qty, 0) <= 0 or move.product_uom.compare(returned_qty, 0) <= 0:
                continue
            lc_lines = receipt._ms_landed_cost_lines(posted_only=True)
            if not lc_lines:
                continue
            currency = move.company_currency_id
            stock_account = product.product_tmpl_id.get_product_accounts()['stock_valuation']
            aml_vals = []
            for line in lc_lines:
                amount = currency.round(line.additional_landed_cost * returned_qty / receipt_qty)
                cost_product = line.cost_line_id.product_id
                # Company with the landed cost accounts: the expense account of
                # the landed cost is closed by its entry, the returned share goes
                # to the loading differences account.
                expense_account = move.company_id.ms_lc_difference_account_id or line.cost_line_id.account_id or (
                    cost_product and cost_product._get_product_accounts()['expense'])
                if currency.is_zero(amount) or not expense_account or not stock_account:
                    continue
                name = self.env._(
                    '%(landed_cost)s - %(name)s: returned to the vendor (%(reference)s)',
                    landed_cost=line.cost_id.name, name=line.name, reference=move.reference)
                base = {'name': name, 'product_id': product.id, 'quantity': 0}
                aml_vals.append(dict(
                    base, account_id=expense_account.id,
                    debit=amount if amount > 0 else 0.0, credit=-amount if amount < 0 else 0.0))
                aml_vals.append(dict(
                    base, account_id=stock_account.id,
                    debit=-amount if amount < 0 else 0.0, credit=amount if amount > 0 else 0.0))
            if not aml_vals:
                continue
            journal = lc_lines.cost_id[:1].account_journal_id or move.company_id.lc_journal_id
            entry = self.env['account.move'].sudo().create({
                'move_type': 'entry',
                'journal_id': journal.id,
                'date': self.env.context.get('force_period_date') or fields.Date.context_today(self),
                'ref': self.env._('%(reference)s - landed costs of the returned quantity', reference=move.reference),
                'line_ids': [(0, 0, vals) for vals in aml_vals],
            })
            entry._post()
            move.ms_lc_return_account_move_id = entry.id

    def _ms_returns_to_align(self, receipt_value=None, prorata=None):
        """ Done returns of this receipt not valued at the cost of the receipt:
        still at the average cost, or at a cost of the receipt that changed. """
        self.ensure_one()
        returns = self.returned_move_ids.filtered(lambda m: m.state == 'done' and m._ms_vendor_return_applies())
        if not returns:
            return returns
        unit = self._ms_return_unit_cost(receipt_value=receipt_value, prorata=prorata)
        currency = self.company_currency_id
        return returns.filtered(
            lambda m: not m.ms_return_at_receipt_cost or not currency.is_zero(m.value - unit * m._get_valued_qty()))

    def _ms_apply_return_cost(self):
        """ Value the vendor returns in self at the cost of their receipt
        (see `_ms_return_unit_cost`).

        Core values every outgoing move at the average cost: when the receipt
        was bought at another price, the difference stays in the stock although
        the vendor credits the bill price. The return takes out what the
        receipt brought in for the returned quantity, so a receipt fully
        returned leaves the cost of the product as it was before. """
        products_by_company = {}
        for move in self:
            if not move._ms_vendor_return_applies():
                continue
            receipt = move.origin_returned_move_id
            if move.product_uom.compare(receipt._get_valued_qty(), 0) <= 0:
                continue
            move.write({
                'value': receipt._ms_return_unit_cost() * move._get_valued_qty(),
                'ms_return_at_receipt_cost': True,
            })
            if move.state == 'done':
                products_by_company.setdefault(move.company_id, set()).add(move.product_id.id)
        for company, product_ids in products_by_company.items():
            self.env['product.product'].browse(product_ids).with_company(company)._update_standard_price()

    def _ms_set_out_value_from_inventory(self):
        """ Value an outgoing move at what the inventory value really loses.

        Core values an outgoing move at `rounded(quantity x cost)` while the
        inventory value of the product is `rounded(quantity on hand x cost)`:
        the two do not always agree, so each delivery or consumption may leave
        0.001 between the stock valuation account and the inventory value,
        which the next closing posts as a variation.

        Here the move takes `rounded(on hand x cost) - rounded(left x cost)`:
        the journal items follow the inventory value to the last digit.

        Only moves not done yet (`_action_done` values them before the
        quantities leave the stock), average or standard cost, not valued by
        lot. """
        processed = defaultdict(float)
        for move in self:
            if move.state == 'done' or not move._is_out():
                continue
            product = move.product_id.with_company(move.company_id)
            if (not product.is_storable or product.lot_valuated
                    or product.cost_method not in ('average', 'standard')):
                continue
            quantity = move._get_valued_qty()
            if move.product_uom.is_zero(quantity):
                continue
            cost = product.standard_price
            valued_product = product.with_context(
                allowed_company_ids=move.company_id.ids, warehouse_id=False)._with_valuation_context()
            valued_product.invalidate_recordset(['qty_available'])
            key = (move.company_id.id, product.id)
            on_hand = valued_product.qty_available - processed[key]
            processed[key] += quantity
            currency = move.company_id.currency_id
            move.value = currency.round(on_hand * cost) - currency.round((on_hand - quantity) * cost)

    def _set_value(self, correction_quantity=None):
        res = super()._set_value(correction_quantity=correction_quantity)
        if not correction_quantity:
            self._ms_set_out_value_from_inventory()
        if self.env.context.get(SKIP_KEY):
            return res
        returns = self.filtered(lambda m: m.origin_returned_move_id and m._is_out())
        # A receipt valued again (bill, credit note, landed cost): its returns follow.
        receipts = self.filtered(lambda m: m.is_in and m.purchase_line_id and not m.origin_returned_move_id)
        returns |= receipts.returned_move_ids.filtered(lambda m: m.state == 'done' and m.ms_return_at_receipt_cost)
        returns.sudo()._ms_apply_return_cost()
        return res

    def _get_value_from_quotation(self, quantity, at_date=None):
        if not self._ms_return_bill_price_applies():
            return super()._get_value_from_quotation(quantity, at_date=at_date)
        returned_qty = min(quantity, max(self._ms_returned_qty(at_date), self._ms_credited_qty(at_date)))
        if self.product_uom.compare(returned_qty, 0) <= 0:
            return super()._get_value_from_quotation(quantity, at_date=at_date)
        bill_unit = self._ms_bill_unit_price(at_date)
        if not bill_unit:
            return super()._get_value_from_quotation(quantity, at_date=at_date)

        value = returned_qty * bill_unit
        descriptions = [self.env._(
            '%(value)s for %(quantity)s %(unit)s returned to the vendor, at the bill price',
            value=self.company_currency_id.format(value), quantity=returned_qty,
            unit=self.product_id.uom_id.name)]
        rest_qty = quantity - returned_qty
        if self.product_uom.compare(rest_qty, 0) > 0:
            rest = super()._get_value_from_quotation(rest_qty, at_date=at_date)
            value += rest['value']
            if rest.get('description'):
                descriptions.append(rest['description'])
        return {
            'value': value,
            'quantity': quantity,
            'description': '\n'.join(descriptions),
        }

    def _action_done(self, cancel_backorder=False):
        """ A return validated after a partial bill changes the value of its
        receipt: re-value the receipt right away instead of waiting for the
        next bill. """
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        receipts = moves.filtered(lambda m: m.state == 'done' and m.is_out).origin_returned_move_id
        stale = self.env['stock.move']
        for receipt in receipts.sudo():
            if not receipt._ms_return_bill_price_applies() or receipt.state != 'done':
                continue
            receipt = receipt.with_company(receipt.company_id)
            currency = receipt.company_currency_id
            core_value = receipt.with_context(**{SKIP_KEY: True})._get_value()
            # Only receipts whose stored value is Odoo's own computation: a
            # migrated value is left to the revaluation wizard.
            if currency.is_zero(receipt.value - core_value) and not currency.is_zero(receipt._get_value() - core_value):
                stale |= receipt
        if stale:
            stale._set_value()
        # The returns are valued before they are done (core): now that they are
        # done, take the final value of their receipt and recompute the cost.
        returns = moves.filtered(lambda m: m.state == 'done' and m.ms_return_at_receipt_cost).sudo()
        returns._ms_apply_return_cost()
        returns._ms_post_return_landed_cost()
        return moves
