# Copyright 2019 Eficent Business and IT Consulting Services, S.L.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import fields, models, _


class StockReportByLocationPrepare(models.TransientModel):
    _name = 'stock.report.quantity.by.location.prepare'
    _description = 'Stock Report Quantity By Location Prepare'

    location_ids = fields.Many2many(comodel_name='stock.location',
                                    string='Locations',
                                    required=True)

    def open(self):
        self.ensure_one()
        self._compute_stock_report_by_location()
        action = {
            'type': 'ir.actions.act_window',
            'view_mode': 'pivot,list',
            'name': _('Stock Report by Location'),
            'context': {'search_default_quantity_gt_zero': 1},
            'res_model': 'stock.report.quantity.by.location',
            'domain': [('wiz_id', '=', self.id)],
        }
        return action

    def _compute_stock_report_by_location(self):
        self.ensure_one()
        products = self.env['product.product'].search(
            [('is_storable', '=', True)])
        vals_list = []
        for loc in self.location_ids:
            quant_groups = self.env['stock.quant']._read_group(
                [('location_id', 'child_of', [loc.id])],
                ['product_id'],
                ['quantity:sum'])
            mapping = {
                product.id: quantity for product, quantity in quant_groups
            }
            for product in products:
                vals_list.append({
                    'product_id': product.id,
                    'product_category_id': product.categ_id.id,
                    'uom_id': product.uom_id.id,
                    'quantity': mapping.get(product.id, 0.0),
                    'location_id': loc.id,
                    'wiz_id': self.id,
                    'default_code': product.default_code,
                })
        return self.env['stock.report.quantity.by.location'].create(
            vals_list).ids


class StockReportQuantityByLocation(models.TransientModel):
    _name = 'stock.report.quantity.by.location'
    _description = 'Stock Report By Location'

    wiz_id = fields.Many2one(
        comodel_name='stock.report.quantity.by.location.prepare')
    product_id = fields.Many2one(
        comodel_name='product.product',
        required=True,
    )
    product_category_id = fields.Many2one(
        comodel_name='product.category',
        string='Product Category',
    )
    location_id = fields.Many2one(
        comodel_name='stock.location',
        required=True,
    )
    quantity = fields.Float()
    uom_id = fields.Many2one(comodel_name='uom.uom', string='Product UoM',)
    default_code = fields.Char('Internal Reference',)
