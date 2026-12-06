from datetime import timedelta

from odoo import api, fields, models, _


class WeeklyMouvmentReport(models.TransientModel):
    _name = 'week.move.report'
    _inherit = 'stock.inventaire.wizard.mixin'
    _description = 'Weekly Movement Report Wizard'

    date_from = fields.Date('Start Date', required=True)
    date_to = fields.Date('End Date', compute='_compute_date_to', store=True, readonly=True)
    location_id = fields.Many2one('stock.location', required=True,
                                  domain=[('usage', '=', 'internal')], string="Location")
    categ_id = fields.Many2one('product.category', 'Category')

    @api.depends('date_from')
    def _compute_date_to(self):
        for wizard in self:
            wizard.date_to = wizard.date_from and wizard.date_from + timedelta(days=5)

    @api.onchange('date_from')
    def on_change_date(self):
        # The week of the report starts on a Saturday.
        if self.date_from and self.date_from.weekday() != 5:
            self.date_from = False
            return {'warning': {
                'title': _('Warning'),
                'message': _('Please select a Saturday as the start date.'),
            }}

    def _report_data(self):
        self.ensure_one()
        return {'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to),
                'location_id': self.location_id.id,
                'categ_id': self.categ_id.id,
                'location_name': self.location_id.name,
                'categ_name': self.categ_id.name}

    def print_pro_order_report(self):
        return self.env.ref('stock_inventaire_report.report_move_week').report_action(
            self, data=self._report_data(), config=False)

    def print_execl_report(self):
        return self.env.ref('stock_inventaire_report.report_move_week_xlsx').report_action(
            self, data=self._report_data(), config=False)
