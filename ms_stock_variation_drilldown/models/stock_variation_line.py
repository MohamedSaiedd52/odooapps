import uuid
from collections import defaultdict
from datetime import datetime, time

from odoo import _, api, fields, models
from odoo.fields import Domain


class MsStockVariationLine(models.TransientModel):
    """ Breakdown of the "Stock Variation" line of the Inventory Valuation
    closing report. The rows of one stock valuation account add up to the
    amount the closing entry would post on that account. """
    _name = 'ms.stock.variation.line'
    _description = 'Stock Variation Breakdown Line'
    _order = 'account_id, abs_difference desc, id'

    token = fields.Char(index=True, readonly=True)
    date = fields.Date(readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    account_id = fields.Many2one('account.account', string='Stock Valuation Account', readonly=True)
    line_type = fields.Selection([
        ('product', 'Product'),
        ('no_product', 'Journal items without product'),
        ('location', 'Location reclassification'),
    ], string='Source', readonly=True)
    name = fields.Char(string='Description', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    categ_id = fields.Many2one('product.category', string='Product Category', readonly=True)
    quantity = fields.Float(string='On Hand', digits='Product Unit', readonly=True)
    inventory_value = fields.Monetary(
        string='Inventory Value', readonly=True,
        help="Value of the stock on hand, as shown in the Ending Stock line of the report.")
    accounting_value = fields.Monetary(
        string='Journal Items', readonly=True,
        help="Balance of the posted journal items on the stock valuation account, "
             "as shown in the Initial Balance line of the report.")
    difference = fields.Monetary(
        string='Variation', readonly=True,
        help="Inventory Value - Journal Items. Positive: the closing debits the stock valuation account.")
    abs_difference = fields.Float(readonly=True)
    return_cost_gap = fields.Monetary(
        string='Return Cost Gap', readonly=True,
        help="Receipts partly returned to the vendor and valued before the return rule: value missing "
             "(or in excess) because their returned quantity still carries the purchase order price "
             "instead of the bill price, or because their returns left at the average cost instead of "
             "the cost of the receipt. New receipts and returns never show a gap. "
             "Use Revalue to correct the cost of the product.")

    # -------------------------------------------------------------------------
    # Build
    # -------------------------------------------------------------------------
    @api.model
    def action_open_breakdown(self, date=False, account_ids=False):
        """ Compute the breakdown the same way the report computes its totals
        (see stock_account `_get_report_data` and `_get_stock_valuation_account_vals`)
        and open it. """
        company = self.env.company
        self = self.with_context(allowed_company_ids=company.ids)
        company = company.with_context(allowed_company_ids=company.ids)
        currency = company.currency_id

        if isinstance(date, str):
            date = fields.Date.from_string(date)
        if date == fields.Date.context_today(self):
            date = False

        # Same products as the report. sudo: see the report (kit BoMs).
        products = self.env['product.product'].sudo().with_company(company)._with_valuation_context()
        if date:
            products = products.with_context(at_date=date, to_date=date)
        valued_products = products.search([
            ('is_storable', '=', True),
            '|', ('qty_available', '!=', 0), ('lot_valuated', '=', True),
        ])
        accounts_by_product = company._get_accounts_by_product(products=valued_products)
        valuation_accounts = self.env['account.account']
        for accounts in accounts_by_product.values():
            valuation_accounts |= accounts['valuation']

        # (account id, product id | False | 'location') -> amounts
        rows = defaultdict(lambda: {'quantity': 0.0, 'inventory_value': 0.0, 'accounting_value': 0.0})

        # Inventory side: same value as `res.company.stock_value`.
        end_of_day = datetime.combine(date, time.max) if date else False
        qty_products = valued_products.with_context(at_date=end_of_day, to_date=end_of_day) if date else valued_products
        quantities = {product.id: product.qty_available for product in qty_products}
        for product, accounts in accounts_by_product.items():
            row = rows[accounts['valuation'].id, product.id]
            row['inventory_value'] += product.with_context(to_date=date or None).total_value
            row['quantity'] += quantities.get(product.id, 0.0)

        # Accounting side: same domain as `res.company.stock_accounting_value`.
        aml_domain = Domain([
            ('account_id', 'in', valuation_accounts.ids),
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
        ])
        if date:
            aml_domain &= Domain([('date', '<=', date)])
        for account, product, balance in self.env['account.move.line']._read_group(
                aml_domain, ['account_id', 'product_id'], ['balance:sum']):
            rows[account.id, product.id or False]['accounting_value'] += balance

        # Location reclassification the closing posts before the variation.
        extra_balance = company._get_extra_balance(company._get_location_valuation_vals(date or None))
        for account in valuation_accounts:
            if extra_balance.get(account.id):
                rows[account.id, 'location']['accounting_value'] += extra_balance[account.id]

        # Receipts partly returned to the vendor and valued at the PO price (see the revaluation wizard).
        return_gap = {
            product.id: sum(
                vals['delta'] - (vals['return_new_value'] - vals['return_current_value'])
                for vals in issue_vals)
            for product, issue_vals in self.env['ms.stock.return.revaluation']._return_issues().items()
        }

        token = uuid.uuid4().hex
        product_ids = [key[1] for key in rows if isinstance(key[1], int) and key[1]]
        product_by_id = {p.id: p for p in self.env['product.product'].sudo().with_context(active_test=False).browse(product_ids)}
        vals_list = []
        for (account_id, key), row in rows.items():
            if currency.is_zero(row['inventory_value']) and currency.is_zero(row['accounting_value']):
                continue
            difference = currency.round(row['inventory_value'] - row['accounting_value'])
            vals = {
                'token': token,
                'date': date or fields.Date.context_today(self),
                'company_id': company.id,
                'currency_id': currency.id,
                'account_id': account_id,
                'quantity': row['quantity'],
                'inventory_value': row['inventory_value'],
                'accounting_value': row['accounting_value'],
                'difference': difference,
                'abs_difference': abs(difference),
            }
            if key == 'location':
                vals.update(line_type='location', name=_("Location reclassification (not posted yet)"))
            elif not key:
                vals.update(line_type='no_product', name=_("Journal items without product"))
            else:
                product = product_by_id[key]
                vals.update(
                    line_type='product',
                    name=product.display_name,
                    product_id=product.id,
                    categ_id=product.categ_id.id,
                    return_cost_gap=return_gap.get(product.id, 0.0),
                )
            vals_list.append(vals)
        self.create(vals_list)

        domain = [('token', '=', token)]
        if account_ids:
            domain.append(('account_id', 'in', list(account_ids)))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Stock Variation Breakdown"),
            'res_model': self._name,
            'views': [(self.env.ref('ms_stock_variation_drilldown.view_ms_stock_variation_line_list').id, 'list')],
            'search_view_id': [self.env.ref('ms_stock_variation_drilldown.view_ms_stock_variation_line_search').id],
            'domain': domain,
            'context': {
                'search_default_with_variation': 1,
                'search_default_group_account': 1,
            },
            'target': 'current',
        }

    # -------------------------------------------------------------------------
    # Row drill-down
    # -------------------------------------------------------------------------
    def action_open_row(self):
        """ Row click: explain the inventory value of a product row, or open
        what is behind the other rows. """
        self.ensure_one()
        if self.line_type == 'product':
            return self.action_open_value_trace()
        if self.line_type == 'location':
            return self.action_open_stock_moves()
        return self.action_open_journal_items()

    def action_open_value_trace(self):
        self.ensure_one()
        return self.env['ms.stock.value.trace.line'].action_open_trace(self.product_id.id, date=self.date)

    def action_open_return_revaluation(self):
        self.ensure_one()
        return self.env['ms.stock.return.revaluation'].action_open_for_product(self.product_id.id)

    def action_open_journal_items(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_account_moves_all')
        domain = [
            ('account_id', '=', self.account_id.id),
            ('company_id', '=', self.company_id.id),
            ('parent_state', '=', 'posted'),
            ('date', '<=', self.date),
        ]
        if self.line_type == 'product':
            domain.append(('product_id', '=', self.product_id.id))
        elif self.line_type == 'no_product':
            domain.append(('product_id', '=', False))
        action.update(
            name=_("Journal Items - %(name)s", name=self.name),
            domain=domain,
            context={'search_default_groupby_date': 'month'},
        )
        return action

    def action_open_stock_moves(self):
        self.ensure_one()
        end_of_day = datetime.combine(self.date, time.max)
        domain = [
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'done'),
            ('date', '<=', end_of_day),
        ]
        if self.line_type == 'location':
            # Same moves as `res.company._get_location_valuation_vals`.
            locations = self.env['stock.location'].search([
                ('valuation_account_id', '!=', False),
                ('company_id', '=', self.company_id.id),
            ])
            last_closing_date = self.company_id._get_last_closing_date()
            if last_closing_date:
                domain.append(('date', '>', last_closing_date))
            domain += [
                ('product_id.is_storable', '=', True),
                ('product_id.valuation', '=', 'periodic'),
                '|',
                '&', ('is_out', '=', True), ('location_dest_id', 'in', locations.ids),
                '&', ('is_in', '=', True), ('location_id', 'in', locations.ids),
            ]
        else:
            domain += [
                ('product_id', '=', self.product_id.id),
                '|', ('is_in', '=', True), ('is_out', '=', True),
            ]
        return {
            'type': 'ir.actions.act_window',
            'name': _("Stock Moves - %(name)s", name=self.name),
            'res_model': 'stock.move',
            'views': [(False, 'list'), (False, 'form')],
            'domain': domain,
            'target': 'current',
        }
