# Copyright 2019 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.tools.safe_eval import safe_eval


class StockCardReportWizard(models.TransientModel):
    _name = "stock.card.report.wizard"
    _description = "Stock Card Report Wizard"

    date_from = fields.Date(string="Start Date")
    date_to = fields.Date(string="End Date")
    location_ids = fields.Many2many(
        comodel_name="stock.location",
        string="Locations",
        required=True,
        domain="[('usage', 'in', ('internal', 'transit'))]",
        help="Child locations of the selected locations are included.",
    )
    product_ids = fields.Many2many(
        comodel_name="product.product", string="Products", required=True
    )

    def button_export_html(self):
        self.ensure_one()
        vals = self.env["ir.actions.actions"]._for_xml_id(
            "stock_card_report_aa.action_report_stock_card_report_aa_html"
        )
        context = vals.get("context") or {}
        if isinstance(context, str):
            context = safe_eval(context)
        model = self.env["report.stock.card.report"]
        report = model.create(self._prepare_stock_card_report_aa())
        context["active_id"] = report.id
        context["active_ids"] = report.ids
        vals["context"] = context
        return vals

    def button_export_pdf(self):
        self.ensure_one()
        report_type = "qweb-pdf"
        return self._export(report_type)

    def button_export_xlsx(self):
        self.ensure_one()
        report_type = "xlsx"
        return self._export(report_type)

    def _prepare_stock_card_report_aa(self):
        self.ensure_one()
        return {
            "date_from": self.date_from,
            "date_to": self.date_to or fields.Date.context_today(self),
            "product_ids": [(6, 0, self.product_ids.ids)],
            "location_ids": [(6, 0, self.location_ids.ids)],
        }

    def _export(self, report_type):
        model = self.env["report.stock.card.report"]
        report = model.create(self._prepare_stock_card_report_aa())
        return report.print_report(report_type)
