from odoo import api, fields, models


class StockInventaireWizardMixin(models.AbstractModel):
    """Shared helpers for the report wizards.

    Odoo 12 restricted the category field through an ``onchange`` returning a
    domain, which is no longer supported: the allowed categories are now a
    computed field used as the view domain.
    """
    _name = 'stock.inventaire.wizard.mixin'
    _description = 'Stock Inventaire Report Wizard Mixin'

    allowed_categ_ids = fields.Many2many(
        'product.category', compute='_compute_allowed_categ_ids')

    @api.depends('location_id')
    def _compute_allowed_categ_ids(self):
        Report = self.env['stock.inventaire.report.mixin']
        all_categs = self.env['product.category'].search([])
        for wizard in self:
            categs = Report._location_categories(wizard.location_id.id)
            # No putaway rule for the location: do not restrict.
            wizard.allowed_categ_ids = categs or all_categs

    @api.onchange('location_id')
    def _onchange_location_reset_categ(self):
        for wizard in self:
            if wizard.categ_id and wizard.categ_id not in wizard.allowed_categ_ids:
                wizard.categ_id = False

    def _date_str(self, value):
        return fields.Date.to_string(value) if value else False
