from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    ms_lc_wip_account_id = fields.Many2one(
        'account.account', string='Landed Costs: Consumed in Manufacturing',
        check_company=True,
        help="Account debited by the landed cost entry for the share of the received quantity "
             "already consumed in manufacturing orders (work in progress control account).")
    ms_lc_difference_account_id = fields.Many2one(
        'account.account', string='Landed Costs: Loading Differences',
        check_company=True,
        help="Account debited by the landed cost entry for the share of the received quantity "
             "returned to the vendor or that left the stock otherwise (adjustment, scrap, sale).")
