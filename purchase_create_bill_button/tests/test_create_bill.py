from odoo import Command
from odoo.tests import Form, tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestCreateBillButton(AccountTestInvoicingCommon):

    def test_button_in_view_and_creates_bill(self):
        arch = self.env['purchase.order'].get_view(
            self.env.ref('purchase.purchase_order_form').id, 'form')['arch']
        self.assertIn('name="action_create_invoice"', arch)
        self.assertIn('purchase_file_uploader', arch)

        self.product_a.purchase_method = 'purchase'
        po = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({
                'product_id': self.product_a.id,
                'product_qty': 3,
                'price_unit': 10,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.invoice_status, 'to invoice')
        # same call the header button makes (no attachment)
        action = po.with_context(create_bill=True).action_create_invoice()
        bill = po.invoice_ids
        self.assertEqual(len(bill), 1)
        self.assertEqual(bill.move_type, 'in_invoice')
        self.assertEqual(bill.invoice_line_ids.quantity, 3)
        self.assertEqual(action.get('res_id'), bill.id)
