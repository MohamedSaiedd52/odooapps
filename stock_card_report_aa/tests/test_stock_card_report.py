# Copyright 2019 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockCardReport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.uom_dozen = cls.env.ref("uom.product_uom_dozen")
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.supplier_location = cls.env.ref("stock.stock_location_suppliers")
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.product_A = cls.env["product.product"].create(
            {"name": "Product A", "is_storable": True, "uom_id": cls.uom_unit.id}
        )
        cls.product_B = cls.env["product.product"].create(
            {"name": "Product B", "is_storable": True, "uom_id": cls.uom_unit.id}
        )
        # Product A: +50 Units, +2 Dozens, -10 Units => 64 Units on hand
        cls._do_picking(cls.warehouse.in_type_id, cls.product_A, 50.0)
        cls._do_picking(cls.warehouse.in_type_id, cls.product_A, 2.0, cls.uom_dozen)
        cls._do_picking(cls.warehouse.out_type_id, cls.product_A, 10.0)
        # Product B: +100 Units
        cls._do_picking(cls.warehouse.in_type_id, cls.product_B, 100.0)

    @classmethod
    def _do_picking(cls, picking_type, product, qty, uom=None):
        incoming = picking_type.code == "incoming"
        location = cls.supplier_location if incoming else cls.stock_location
        location_dest = cls.stock_location if incoming else cls.customer_location
        picking = cls.env["stock.picking"].create(
            {
                "location_id": location.id,
                "location_dest_id": location_dest.id,
                "picking_type_id": picking_type.id,
            }
        )
        move = cls.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": (uom or product.uom_id).id,
                "picking_id": picking.id,
                "location_id": location.id,
                "location_dest_id": location_dest.id,
            }
        )
        picking.action_confirm()
        move.quantity = qty
        move.picked = True
        picking.button_validate()
        assert move.state == "done", move.state
        return picking

    def _create_report(self, products=None, **kwargs):
        products = products or self.product_A + self.product_B
        vals = {
            "product_ids": [(6, 0, products.ids)],
            "location_ids": [(6, 0, self.stock_location.ids)],
        }
        vals.update(kwargs)
        return self.env["report.stock.card.report"].create(vals)

    def test_results(self):
        report = self._create_report()
        lines_a = report.results.filtered(lambda r: r.product_id == self.product_A)
        self.assertEqual(len(lines_a), 3)
        self.assertFalse(any(lines_a.mapped("is_initial")))
        # Quantities are expressed in the product unit of measure
        self.assertEqual(sorted(lines_a.mapped("product_in")), [0.0, 24.0, 50.0])
        self.assertEqual(sorted(lines_a.mapped("product_out")), [0.0, 0.0, 10.0])
        self.assertEqual(report._get_initial(lines_a), self.product_A.qty_available)
        self.assertEqual(self.product_A.qty_available, 64.0)
        lines_b = report.results - lines_a
        self.assertEqual(lines_b.mapped("product_in"), [100.0])
        self.assertTrue(all(report.results.mapped("source_type")))
        self.assertTrue(all(report.results.mapped("display_name")))

    def test_initial_balance(self):
        tomorrow = fields.Date.context_today(self.env.user) + timedelta(days=1)
        report = self._create_report(
            products=self.product_A, date_from=tomorrow, date_to=tomorrow
        )
        self.assertTrue(report.results)
        self.assertTrue(all(report.results.mapped("is_initial")))
        self.assertEqual(report._get_initial(report.results), 64.0)

    def test_qweb(self):
        report = self._create_report()
        html = self.env["ir.actions.report"]._render_qweb_html(
            "stock_card_report_aa.report_stock_card_report_aa_pdf", report.ids
        )[0]
        html = html.decode() if isinstance(html, bytes) else html
        self.assertIn("Product A", html)
        self.assertIn("64.000", html)

    def test_xlsx(self):
        report = self._create_report()
        content, report_type = self.env["ir.actions.report"]._render(
            "stock_card_report_aa.report_stock_card_report_aa_xlsx", report.ids
        )
        self.assertEqual(report_type, "xlsx")
        self.assertEqual(content[:2], b"PK")

    def test_print(self):
        report = self._create_report()
        self.assertEqual(report.print_report("qweb-pdf")["report_type"], "qweb-pdf")
        self.assertEqual(report.print_report("xlsx")["report_type"], "xlsx")

    def test_get_report_html(self):
        report = self._create_report()
        result = report.get_html(given_context={"active_id": report.id})
        self.assertIn("Product B", result["html"])
        self.assertIn("o_stock_card_report_aas_print", result["html"])

    def test_wizard(self):
        wizard = self.env["stock.card.report.wizard"].create(
            {
                "product_ids": [(6, 0, self.product_A.ids)],
                "location_ids": [(6, 0, self.stock_location.ids)],
            }
        )
        action = wizard.button_export_html()
        self.assertEqual(action["tag"], "stock_card_report_aa_backend")
        self.assertEqual(action["context"]["active_model"], "report.stock.card.report")
        self.assertTrue(action["context"]["active_id"])
        self.assertEqual(wizard.button_export_pdf()["report_type"], "qweb-pdf")
        self.assertEqual(wizard.button_export_xlsx()["report_type"], "xlsx")
