# Copyright 2019 Eficent Business and IT Consulting Services, S.L.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests.common import TransactionCase


class TestStockReportQuantityByLocation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stock_loc = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id

    def test_wizard(self):
        self.wizard = self.env[
            'stock.report.quantity.by.location.prepare'].create(
            {'location_ids': [(4, self.stock_loc.id)]})
        wiz_creator = self.wizard.open()
        wizard_lines = self.env['stock.report.quantity.by.location'].search(
            wiz_creator['domain'])
        self.assertFalse(
            any(wiz.location_id != self.stock_loc for wiz in wizard_lines))
