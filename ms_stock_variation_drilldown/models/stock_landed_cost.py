from odoo import models


class StockLandedCost(models.Model):
    """ Landed cost entry following the weighted average.

    Core capitalises a landed cost on the quantity of the receipt still in
    stock, found with a first in first out stack, and leaves the rest on the
    expense account of the landed cost. The inventory value of an average cost
    product is a weighted average: with several receipts of the product both
    figures differ.

    When the company has its two landed cost accounts (`res.company`), the
    entry of the average cost products credits the whole landed cost on its
    expense account and debits:

    * the stock valuation account: what the landed cost really adds to the
      inventory value (replay of the average before and after);
    * the loading differences account: the share of the quantity returned to
      the vendor, and of the quantity that left otherwise (adjustment, sale);
    * the manufacturing account: the share of the quantity consumed in
      manufacturing orders. """
    _inherit = 'stock.landed.cost'

    def _ms_split_lines(self):
        self.ensure_one()
        company = self.company_id
        Lines = self.env['stock.valuation.adjustment.lines']
        if not (company.ms_lc_wip_account_id and company.ms_lc_difference_account_id):
            return Lines
        return self.valuation_adjustment_lines.filtered(
            lambda l: l.move_id and l.move_id.state == 'done'
            and l.product_id.valuation == 'real_time'
            and l.product_id.cost_method == 'average'
            and not l.product_id.lot_valuated)

    def button_validate(self):
        res = True
        for cost in self:
            cost = cost.with_company(cost.company_id)
            lines = before = None
            if cost.state == 'draft' and cost._get_targeted_move_ids():
                if not cost.valuation_adjustment_lines:
                    cost.compute_landed_cost()
                lines = cost._ms_split_lines()
            if lines:
                # Receipts valued as Odoo values them today, so that the replay
                # before/after only differs by this landed cost.
                lines.move_id.filtered('is_in')._set_value()
                before = lines.product_id._run_average_batch(force_recompute=True)[1]
                cost = cost.with_context(ms_lc_split_line_ids=frozenset(lines.ids))
            res = super(StockLandedCost, cost).button_validate()
            if lines:
                cost.with_context(ms_lc_split_line_ids=False)._ms_post_split_entry(lines, before)
        return res

    def _ms_manufacturing_ratio(self, receipt):
        """ Share of the quantity that left the stock since the receipt (vendor
        returns aside) that was consumed in manufacturing orders. """
        Move = self.env['stock.move'].sudo()
        moves = Move.search([
            ('product_id', '=', receipt.product_id.id),
            ('company_id', '=', receipt.company_id.id),
            ('state', '=', 'done'),
            ('is_out', '=', True),
            ('date', '>=', receipt.date),
            ('ms_return_at_receipt_cost', '=', False),
        ])
        manufacturing = other = 0.0
        has_mo = 'raw_material_production_id' in Move._fields
        for move in moves:
            qty = move._get_valued_qty()
            if has_mo and move.raw_material_production_id:
                manufacturing += qty
            else:
                other += qty
        total = manufacturing + other
        return manufacturing / total if total > 0 else 0.0

    def _ms_post_split_entry(self, lines, before):
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        wip_account = company.ms_lc_wip_account_id
        diff_account = company.ms_lc_difference_account_id
        after = lines.product_id._run_average_batch(force_recompute=True)[1]
        aml_vals = []

        def add(line, account, amount):
            amount = currency.round(amount)
            if currency.is_zero(amount):
                return
            aml_vals.append(dict(
                line._prepare_account_move_line_values(), account_id=account.id,
                debit=amount if amount > 0 else 0.0, credit=-amount if amount < 0 else 0.0))

        def expense_account(line):
            cost_product = line.cost_line_id.product_id
            return line.cost_line_id.account_id or cost_product._get_product_accounts()['expense']

        for product in lines.product_id:
            product_lines = lines.filtered(lambda l: l.product_id == product)
            stock_account = product.product_tmpl_id.get_product_accounts()['stock_valuation']
            # Landed cost put on a move leaving the stock (a return selected in
            # the landed cost): nothing reaches the inventory.
            for line in product_lines.filtered(lambda l: not l.move_id.is_in):
                add(line, diff_account, line.additional_landed_cost)
                add(line, expense_account(line), -line.additional_landed_cost)

            in_lines = product_lines.filtered(lambda l: l.move_id.is_in)
            if not in_lines:
                continue
            delta = currency.round(after.get(product.id, 0.0) - before.get(product.id, 0.0))
            returned = {}
            for line in in_lines:
                receipt = line.move_id
                receipt_qty = receipt._get_valued_qty()
                returned_qty = sum(
                    move._get_valued_qty() for move in receipt.returned_move_ids
                    if move.state == 'done' and move._ms_vendor_return_applies())
                share = min(returned_qty, receipt_qty) / receipt_qty if receipt_qty > 0 else 0.0
                returned[line.id] = currency.round(line.additional_landed_cost * share)
            kept_total = sum(line.additional_landed_cost - returned[line.id] for line in in_lines)
            delta_left = delta
            for index, line in enumerate(in_lines):
                amount = line.additional_landed_cost
                kept = amount - returned[line.id]
                if index == len(in_lines) - 1:
                    stock_amount = delta_left
                else:
                    stock_amount = currency.round(delta * kept / kept_total) if kept_total else 0.0
                delta_left -= stock_amount
                consumed = amount - returned[line.id] - stock_amount
                wip_amount = currency.round(consumed * self._ms_manufacturing_ratio(line.move_id))
                add(line, stock_account, stock_amount)
                add(line, wip_account, wip_amount)
                add(line, diff_account, amount - stock_amount - wip_amount)
                add(line, expense_account(line), -amount)

        if not aml_vals:
            return
        commands = [(0, 0, vals) for vals in aml_vals]
        entry = self.account_move_id
        if entry:
            # Entry of the other products of the landed cost (core): same entry.
            entry.button_draft()
            entry.write({'line_ids': commands})
        else:
            entry = self.env['account.move'].create({
                'journal_id': self.account_journal_id.id,
                'date': self.date,
                'ref': self.name,
                'move_type': 'entry',
                'line_ids': commands,
            })
            self.account_move_id = entry.id
        entry._post()


class StockValuationAdjustmentLines(models.Model):
    """ Landed cost validated after a vendor return of the receipt.

    Core capitalises the landed cost on the quantity of the receipt still in
    stock, found with a first in first out stack of the product: when older
    stock of the product exists, the stack still counts the receipt as fully in
    stock although part of it went back to the vendor, and the whole landed
    cost is capitalised. The quantity returned to the vendor is taken out of
    the quantity to capitalise: its share stays in the expense account, like
    the inventory value (`stock.move._ms_return_unit_cost`).

    Companies with the landed cost accounts: the entry is built by
    `stock.landed.cost._ms_post_split_entry` instead. """
    _inherit = 'stock.valuation.adjustment.lines'

    def _create_accounting_entries(self, remaining_qty):
        if self.id in (self.env.context.get('ms_lc_split_line_ids') or ()):
            return []
        receipt = self.move_id
        if receipt and remaining_qty > 0 and receipt.is_in:
            returned_qty = sum(
                move._get_valued_qty() for move in receipt.returned_move_ids
                if move.state == 'done' and move._ms_vendor_return_applies())
            if returned_qty:
                remaining_qty = max(min(remaining_qty, receipt._get_valued_qty() - returned_qty), 0)
        return super()._create_accounting_entries(remaining_qty)
