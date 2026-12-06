from datetime import timedelta

from odoo import api, fields, models


class StockInventaireReportMixin(models.AbstractModel):
    """Helpers shared by the report models of this module."""
    _name = 'stock.inventaire.report.mixin'
    _description = 'Stock Inventaire Report Helpers'

    @api.model
    def _day_after(self, date_str):
        """Exclusive upper bound of a period ending on ``date_str`` (the end
        date selected in the wizards is included in the reports)."""
        return fields.Date.to_date(date_str) + timedelta(days=1)

    @api.model
    def _location_categories(self, location_id):
        """Product categories stored in ``location_id`` (or below) according to
        the putaway rules (``stock.fixed.putaway.strat`` in Odoo 12)."""
        if not location_id:
            return self.env['product.category']
        rules = self.env['stock.putaway.rule'].search([
            ('location_out_id', 'child_of', location_id),
            ('category_id', '!=', False),
        ])
        return rules.category_id

    @api.model
    def _location_products(self, location_id, categ_id=False):
        """Products to report for a location.

        With a category: its products.  Otherwise the products of the
        categories put away in the location; when no putaway rule exists for
        it, the products that have at least one done movement from/to it.
        """
        Product = self.env['product.product']
        if categ_id:
            return Product.search([('categ_id', '=', categ_id)])
        categs = self._location_categories(location_id)
        if categs:
            return Product.search([('categ_id', 'in', categs.ids)])
        groups = self.env['stock.move.line']._read_group(
            [('state', '=', 'done'),
             '|', ('location_id', '=', location_id), ('location_dest_id', '=', location_id)],
            groupby=['product_id'])
        return Product.search([('id', 'in', [product.id for (product,) in groups])])

    @api.model
    def _moved_qty(self, location_id, incoming, date_domain=(), product_ids=None, sudo=False):
        """Done quantity per product moved into (``incoming``) or out of
        ``location_id``: ``{product_id: quantity}``."""
        domain = [
            ('state', '=', 'done'),
            ('location_dest_id' if incoming else 'location_id', '=', location_id),
            *date_domain,
        ]
        if product_ids is not None:
            domain.append(('product_id', 'in', list(product_ids)))
        MoveLine = self.env['stock.move.line']
        if sudo:
            MoveLine = MoveLine.sudo()
        return {
            product.id: qty
            for product, qty in MoveLine._read_group(domain, ['product_id'], ['quantity:sum'])
        }
