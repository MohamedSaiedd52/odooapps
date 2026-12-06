from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from .stock_move import SKIP_KEY

MARKER = '[RETURN-COST]'


class MsStockReturnRevaluation(models.TransientModel):
    """ Receipts with vendor returns valued before the valuation rule.

    The rule itself is in `stock.move` (see stock_move.py): the returned part
    of a receipt follows the bill price, so new receipts never show a gap.
    Receipts valued before the rule keep their stored value until Odoo values
    them again; this wizard lists them and brings them to the rule:

    * stored value = what Odoo computes without the rule: the standard
      valuation is run again (`_set_value`). Nothing is frozen, later bills,
      credit notes and landed costs keep updating the receipt;
    * stored value different from Odoo's own computation (migrated data):
      only the return difference is added, as a manual value of the move, so
      that no unrelated difference enters the cost.

    Vendor returns done before the rule left at the average cost: for average
    cost products they are valued at the unit value of their receipt, like
    the new returns (`stock.move._ms_apply_return_cost`). """
    _name = 'ms.stock.return.revaluation'
    _description = 'Revaluation of Receipts with Vendor Returns'

    product_id = fields.Many2one('product.product', readonly=True, required=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    cost_method = fields.Selection(related='product_id.cost_method')
    qty_on_hand = fields.Float(string='On Hand', digits='Product Unit', readonly=True)
    current_cost = fields.Float(string='Current Cost', digits='Product Price', readonly=True)
    replay_cost = fields.Float(
        string='Recalculated Cost (no correction)', digits='Product Price', readonly=True,
        help="Cost Odoo obtains today when it recalculates the average from the stock moves. "
             "If it differs from the current cost, part of the change below is not due to the returns.")
    new_cost = fields.Float(string='Cost After Correction', digits='Product Price', readonly=True)
    current_value = fields.Monetary(string='Current Inventory Value', readonly=True)
    new_value = fields.Monetary(string='Inventory Value After Correction', readonly=True)
    value_delta = fields.Monetary(string='Change in Inventory Value', readonly=True)
    line_ids = fields.One2many('ms.stock.return.revaluation.line', 'wizard_id', readonly=True)
    has_lines = fields.Boolean(readonly=True)

    # -------------------------------------------------------------------------
    # Detection
    # -------------------------------------------------------------------------
    @api.model
    def _return_issues(self, products=None):
        """ Return {product: [vals of receipt moves to correct]} for the current company. """
        company = self.env.company
        domain = Domain([
            ('origin_returned_move_id', '!=', False),
            ('origin_returned_move_id.purchase_line_id', '!=', False),
            ('state', '=', 'done'),
            ('is_out', '=', True),
            ('company_id', '=', company.id),
        ])
        if products is not None:
            domain &= Domain([('product_id', 'in', products.ids)])
        Move = self.env['stock.move'].sudo().with_company(company)
        receipts = Move.search(domain).origin_returned_move_id.filtered(
            lambda m: m.is_in and m.state == 'done' and m.product_id.cost_method in ('average', 'fifo'))
        adjusted_ids = {move.id for (move,) in self.env['product.value'].sudo()._read_group(
            [('move_id', 'in', receipts.ids)], ['move_id'])} if receipts else set()

        issues = defaultdict(list)
        for move in receipts.sorted(lambda m: (m.date, m.id)):
            vals = self._receipt_issue(move) if move.id not in adjusted_ids else None
            # Returns not valued at the cost of this receipt (as it will be once corrected).
            prorata = move.id in adjusted_ids or bool(vals and vals['method'] == 'manual')
            new_unit = move._ms_return_unit_cost(receipt_value=vals['new_value'] if vals else None, prorata=prorata)
            returns = move._ms_returns_to_align(receipt_value=vals['new_value'] if vals else None, prorata=prorata)
            if not vals and not returns:
                continue
            valued_qty = move._get_valued_qty()
            if not vals:
                bill_unit = move._ms_bill_unit_price()
                vals = {
                    'move_id': move.id,
                    'received_qty': valued_qty,
                    'returned_qty': move._ms_returned_qty(),
                    'billed_qty': move._get_value_from_account_move(valued_qty).get('quantity') or 0.0,
                    'corrected_qty': 0.0,
                    'bill_unit_price': bill_unit,
                    'po_unit_price': bill_unit,
                    'current_value': move.value,
                    'new_value': move.value,
                    'delta': 0.0,
                    'method': 'standard',
                }
            vals['return_current_value'] = sum(returns.mapped('value'))
            vals['return_new_value'] = sum(r._get_valued_qty() * new_unit for r in returns)
            issues[move.product_id].append(vals)
        return issues

    @api.model
    def _receipt_issue(self, move):
        """ Vals of the receipt when its stored value is not the one of the rule, else None. """
        currency = move.company_currency_id
        rule_value = move._get_value()
        core_value = move.with_context(**{SKIP_KEY: True})._get_value()
        delta = currency.round(rule_value - core_value)
        if currency.is_zero(delta) or currency.is_zero(move.value - rule_value):
            return None
        valued_qty = move._get_valued_qty()
        returned_qty = move._ms_returned_qty()
        billed_qty = move._get_value_from_account_move(valued_qty).get('quantity') or 0.0
        corrected_qty = max(min(valued_qty - billed_qty, returned_qty), 0.0)
        bill_unit = move._ms_bill_unit_price()
        if not bill_unit or not corrected_qty:
            return None
        return {
            'move_id': move.id,
            'received_qty': valued_qty,
            'returned_qty': returned_qty,
            'billed_qty': billed_qty,
            'corrected_qty': corrected_qty,
            'bill_unit_price': bill_unit,
            'po_unit_price': bill_unit - delta / corrected_qty,
            'current_value': move.value,
            'new_value': move.value + delta,
            'delta': delta,
            'method': 'standard' if currency.is_zero(move.value - core_value) else 'manual',
        }

    @api.model
    def _return_overrides(self, lines):
        """ {vendor return move id: value it takes once the lines are applied}. """
        overrides = {}
        for line in lines:
            receipt = self.env['stock.move'].sudo().browse(line['move_id'])
            prorata = line['method'] == 'manual' or bool(
                self.env['product.value'].sudo().search_count([('move_id', '=', receipt.id)], limit=1))
            unit = receipt._ms_return_unit_cost(receipt_value=line['new_value'], prorata=prorata)
            for move in receipt.returned_move_ids.filtered(
                    lambda m: m.state == 'done' and m._ms_vendor_return_applies()):
                overrides[move.id] = unit * move._get_valued_qty()
        return overrides

    @api.model
    def action_open_for_product(self, product_id):
        company = self.env.company
        self = self.with_context(allowed_company_ids=company.ids)
        product = self.env['product.product'].sudo().with_company(company).browse(product_id)
        valued = product._with_valuation_context()
        lines = self._return_issues(product).get(product, [])

        qty = valued.qty_available
        current_value = product.total_value
        current_cost = product.standard_price
        replay_cost = new_cost = current_cost
        new_value = current_value
        if product.cost_method == 'average':
            Trace = self.env['ms.stock.value.trace.line']
            _q, _v, replay_cost = Trace._trace_average(product, False, None)
            overrides = {line['move_id']: line['new_value'] for line in lines}
            _q, new_value, new_cost = Trace._trace_average(
                product, False, None, value_overrides=overrides, return_overrides=self._return_overrides(lines))
            if not lines:
                new_value, new_cost = current_value, current_cost
        elif lines:
            # FIFO: the value follows the receipts still in stock; shown after applying.
            new_value = current_value + sum(
                line['delta'] for line in lines
                if self.env['stock.move'].sudo().browse(line['move_id']).remaining_qty)
            new_cost = new_value / qty if qty else current_cost

        wizard = self.create({
            'product_id': product.id,
            'currency_id': company.currency_id.id,
            'qty_on_hand': qty,
            'current_cost': current_cost,
            'replay_cost': replay_cost,
            'new_cost': new_cost,
            'current_value': current_value,
            'new_value': new_value,
            'value_delta': new_value - current_value,
            'line_ids': [(0, 0, line) for line in lines],
            'has_lines': bool(lines),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _("Revalue Receipts with Returns"),
            'res_model': self._name,
            'res_id': wizard.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    # -------------------------------------------------------------------------
    # Apply / undo
    # -------------------------------------------------------------------------
    def _check_rights(self):
        if not (self.env.user.has_group('account.group_account_user')
                or self.env.user.has_group('stock.group_stock_manager')):
            raise UserError(_("Only an accountant or an inventory administrator can revalue a product."))

    def action_apply(self):
        self.ensure_one()
        self._check_rights()
        company = self.env.company
        product = self.product_id.with_company(company)
        # Recompute now: never act on figures that changed since the wizard was opened.
        issues = self._return_issues(product).get(self.product_id, [])
        if not issues:
            raise UserError(_("Nothing to correct for this product."))
        old_cost = product.standard_price
        Move = self.env['stock.move'].sudo().with_company(company)
        standard = Move.browse([vals['move_id'] for vals in issues if vals['method'] == 'standard' and vals['delta']])
        if standard:
            # Standard valuation of the receipts: Odoo recomputes the cost of the product.
            standard._set_value()
        manual = [{
            'move_id': vals['move_id'],
            'value': vals['new_value'],
            'company_id': company.id,
            'description': _(
                "%(marker)s %(qty)s returned units valued at the bill price %(bill)s instead of the "
                "purchase order price %(po)s (%(old)s -> %(new)s)",
                marker=MARKER, qty=vals['corrected_qty'], bill=round(vals['bill_unit_price'], 4),
                po=round(vals['po_unit_price'], 4), old=vals['current_value'], new=vals['new_value']),
        } for vals in issues if vals['method'] == 'manual' and vals['delta']]
        if manual:
            self.env['product.value'].sudo().create(manual)
        # Returns done before the rule: valued at the cost of their receipt, the cost is recomputed.
        receipts = Move.browse([vals['move_id'] for vals in issues])
        returns = Move
        for receipt in receipts:
            returns |= receipt.returned_move_ids.filtered(lambda m: m.state == 'done')
        returns._ms_apply_return_cost()
        product.invalidate_recordset()
        product.product_tmpl_id.sudo().message_post(body=_(
            "Receipts with vendor returns revalued (%(count)s move(s)). Cost %(old)s -> %(new)s.",
            count=len(issues), old=round(old_cost, 4), new=round(product.standard_price, 4)))
        return self.env['ms.stock.value.trace.line'].action_open_trace(product.id)


class MsStockReturnRevaluationLine(models.TransientModel):
    _name = 'ms.stock.return.revaluation.line'
    _description = 'Receipt to Revalue'

    wizard_id = fields.Many2one('ms.stock.return.revaluation', ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    move_id = fields.Many2one('stock.move', string='Receipt Move', readonly=True)
    reference = fields.Char(related='move_id.reference', string='Receipt')
    received_qty = fields.Float(string='Received', digits='Product Unit', readonly=True)
    returned_qty = fields.Float(string='Returned', digits='Product Unit', readonly=True)
    billed_qty = fields.Float(string='Billed (net)', digits='Product Unit', readonly=True)
    corrected_qty = fields.Float(
        string='Qty to Correct', digits='Product Unit', readonly=True,
        help="Returned quantity that Odoo still values at the purchase order price as 'not billed'.")
    po_unit_price = fields.Float(string='PO Price', digits='Product Price', readonly=True)
    bill_unit_price = fields.Float(string='Bill Price', digits='Product Price', readonly=True)
    current_value = fields.Monetary(string='Receipt Value Now', readonly=True)
    new_value = fields.Monetary(string='Receipt Value After', readonly=True)
    delta = fields.Monetary(string='Difference', readonly=True)
    return_current_value = fields.Monetary(
        string='Returns Value Now', readonly=True,
        help="Value of the vendor returns of this receipt still counted at the average cost.")
    return_new_value = fields.Monetary(
        string='Returns Value After', readonly=True,
        help="Value of the same returns at the unit value of the receipt: what the receipt brought in "
             "for the returned quantity goes out.")
    method = fields.Selection([
        ('standard', 'Standard revaluation'),
        ('manual', 'Manual value'),
    ], string='Correction', readonly=True,
        help="Standard revaluation: Odoo values the receipt again, nothing is frozen.\n"
             "Manual value: the stored value of the receipt differs from what Odoo computes today "
             "(migrated data), so only the return difference is added as a manual value of the move.")
