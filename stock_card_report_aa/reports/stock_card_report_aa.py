# Copyright 2019 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class StockCardView(models.TransientModel):
    _name = "stock.card.view"
    _description = "Stock Card View"
    _order = "date"

    date = fields.Datetime()
    product_id = fields.Many2one(comodel_name="product.product")
    product_qty = fields.Float()
    product_uom_qty = fields.Float()
    product_uom = fields.Many2one(comodel_name="uom.uom")
    reference = fields.Char()
    location_id = fields.Many2one(comodel_name="stock.location")
    location_dest_id = fields.Many2one(comodel_name="stock.location")
    is_initial = fields.Boolean()
    product_in = fields.Float()
    product_out = fields.Float()
    picking_id = fields.Many2one(comodel_name="stock.picking")
    # Additional informational fields populated from raw SQL + Python post-processing
    source_type = fields.Char()
    product_consume = fields.Float()
    purchase_order = fields.Char()
    vendor_name = fields.Char()
    location_from = fields.Char()
    location_to = fields.Char()
    # Manufacturing Finished only: MO demand vs. quantity actually produced
    demand_qty = fields.Float()
    done_qty = fields.Float()

    @api.depends('reference', 'picking_id')
    def _compute_display_name(self):
        for rec in self:
            name = rec.reference
            picking = rec.picking_id.sudo()
            if picking.origin:
                name = "{} ({})".format(name, picking.origin)
            rec.display_name = name


class StockCardReport(models.TransientModel):
    _name = "report.stock.card.report"
    _description = "Stock Card Report"

    # Filters fields, used for data computation
    date_from = fields.Date()
    date_to = fields.Date()
    product_ids = fields.Many2many(comodel_name="product.product")
    location_ids = fields.Many2many(comodel_name="stock.location")
    location_display = fields.Char(compute="_compute_location_display")

    # Data fields, used to browse report data
    results = fields.Many2many(
        comodel_name="stock.card.view",
        compute="_compute_results",
        help="Use compute fields, so there is nothing store in database",
    )

    @api.depends("location_ids")
    def _compute_location_display(self):
        for rec in self:
            rec.location_display = ", ".join(
                rec.location_ids.mapped("complete_name")
            )

    def _get_locations(self):
        """Selected locations and all their children."""
        self.ensure_one()
        Location = self.env["stock.location"]
        if not self.location_ids:
            return Location
        return Location.search([("id", "child_of", self.location_ids.ids)])

    def _compute_results(self):
        self.ensure_one()
        date_from = self.date_from or "0001-01-01"
        self.date_to = self.date_to or fields.Date.context_today(self)
        locations = self._get_locations()
        if not locations or not self.product_ids:
            self.results = False
            return

        # uom.uom.factor is the quantity of the reference unit contained in one
        # unit (qty_reference = qty * factor), hence "* from.factor / to.factor"
        # to convert into the product's unit of measure.
        #
        # Quantities and IN/OUT direction come from the *done* stock move
        # lines, not from the move header. Quants (the "On Hand" quantity in
        # Odoo) are updated from move lines, so a move whose lines point to a
        # different location than the move header (or a done move without
        # lines) must not be counted, otherwise the stock card balance drifts
        # away from the on-hand quantity.
        loc_ids = tuple(locations.ids)
        self.env.cr.execute(
            """
            SELECT move.id as move_id, move.date, move.product_id,
                ml.qty_total as product_qty,
                move.product_uom_qty, move.product_uom, move.reference,
                COALESCE(move.product_uom_qty, 0) * uom_move.factor / uom_prod.factor
                    as move_demand_qty,
                move.location_id, move.location_dest_id,
                ml.qty_in as product_in,
                ml.qty_out as product_out,
                case when move.date < %s then True else False end as is_initial,
                move.picking_id,
                move.is_inventory as is_inventory,
                loc_src.complete_name as location_from,
                loc_dest.complete_name as location_to,
                loc_src.usage as src_usage,
                loc_dest.usage as dest_usage
            FROM stock_move move
            JOIN (
                SELECT ml.move_id,
                    SUM(COALESCE(ml.quantity, 0) * uom_ml.factor / uom_p.factor)
                        as qty_total,
                    SUM(case when ml.location_dest_id in %s
                        then COALESCE(ml.quantity, 0) * uom_ml.factor / uom_p.factor
                        else 0 end) as qty_in,
                    SUM(case when ml.location_id in %s
                        then COALESCE(ml.quantity, 0) * uom_ml.factor / uom_p.factor
                        else 0 end) as qty_out
                FROM stock_move_line ml
                JOIN uom_uom uom_ml ON ml.product_uom_id = uom_ml.id
                JOIN product_product pp_l ON ml.product_id = pp_l.id
                JOIN product_template pt_l ON pp_l.product_tmpl_id = pt_l.id
                JOIN uom_uom uom_p ON pt_l.uom_id = uom_p.id
                WHERE ml.state = 'done' and ml.product_id in %s
                    and (ml.location_id in %s or ml.location_dest_id in %s)
                GROUP BY ml.move_id
            ) ml ON ml.move_id = move.id
            LEFT JOIN stock_location loc_src ON move.location_id = loc_src.id
            LEFT JOIN stock_location loc_dest ON move.location_dest_id = loc_dest.id
            JOIN uom_uom uom_move ON move.product_uom = uom_move.id
            JOIN product_product pp ON move.product_id = pp.id
            JOIN product_template pt ON pp.product_tmpl_id = pt.id
            JOIN uom_uom uom_prod ON pt.uom_id = uom_prod.id
            WHERE move.state = 'done' and move.product_id in %s
                and CAST(move.date AS date) <= %s
            ORDER BY move.date, move.reference
        """,
            (
                date_from,
                loc_ids,
                loc_ids,
                tuple(self.product_ids.ids),
                loc_ids,
                loc_ids,
                tuple(self.product_ids.ids),
                self.date_to,
            ),
        )
        stock_card_results = self.env.cr.dictfetchall()

        # Batch-browse the actual ORM move records so we can trace multi-step
        # warehouse chains (move_orig_ids) and read relational fields safely.
        move_ids = [row["move_id"] for row in stock_card_results if row.get("move_id")]
        moves = self.env["stock.move"].browse(move_ids)
        move_map = {m.id: m for m in moves}
        location_ids = set(locations.ids)

        for row in stock_card_results:
            move = move_map.get(row.get("move_id"))
            self._classify_move(move, row, location_ids)

        ReportLine = self.env["stock.card.view"]
        # Only keep columns that exist on the transient model
        valid_fields = set(ReportLine._fields)
        cleaned = [
            {k: v for k, v in row.items() if k in valid_fields}
            for row in stock_card_results
        ]
        self.results = [ReportLine.new(line).id for line in cleaned]

    def _get_origin_move(self, move):
        """Walk move_orig_ids chain to find the root (source) move.

        In a multi-step warehouse (e.g. Supplier -> Input -> Transit -> Stock),
        only the first move carries purchase_line_id / sale_line_id. Tracing
        back lets downstream moves inherit that classification.
        """
        visited = set()
        current = move
        while current and current.move_orig_ids:
            visited.add(current.id)
            parent = current.move_orig_ids.filtered(
                lambda m: m.id not in visited and m.state == "done"
            )
            if not parent:
                break
            current = parent[0]
        return current

    def _classify_move(self, move, row, location_ids):
        """Classify a move into a source_type and refine IN/OUT direction.

        Uses the actual ORM record so multi-step warehouse chains are traced
        back to the root move that carries purchase_line_id / sale_line_id, and
        treats ``transit`` locations alongside ``internal``. Mutates ``row`` in
        place. The running-balance formula (in - out) is preserved;
        product_consume is purely informational.
        """
        qty = row.get("product_qty") or 0.0
        src_usage = row.get("src_usage")
        dest_usage = row.get("dest_usage")
        internal_usages = ("internal", "transit")
        row.setdefault("product_consume", 0.0)
        row.setdefault("source_type", "")
        row.setdefault("purchase_order", "")
        row.setdefault("vendor_name", "")
        row.setdefault("demand_qty", 0.0)
        row.setdefault("done_qty", 0.0)

        if not move:
            row["source_type"] = "Other"
            return

        # Trace the chain back to the root move, then read links from the
        # origin first, falling back to the move itself.
        origin = self._get_origin_move(move)

        def _link(field):
            if field in origin._fields and origin[field]:
                return origin[field]
            if field in move._fields and move[field]:
                return move[field]
            return False

        po_line = _link("purchase_line_id")
        so_line = _link("sale_line_id")
        raw_prod = _link("raw_material_production_id")
        prod = _link("production_id")

        if po_line:
            if src_usage == "internal" and dest_usage == "supplier":
                row["source_type"] = "Vendor Return"
                row["product_out"] = qty
                row["product_in"] = 0.0
            else:
                row["source_type"] = "Purchase"
                row["purchase_order"] = po_line.order_id.name or ""
                row["vendor_name"] = po_line.order_id.partner_id.name or ""
        elif so_line:
            if src_usage == "customer":
                row["source_type"] = "Customer Return"
                row["product_in"] = qty
                row["product_out"] = 0.0
            elif origin.location_id.usage == "customer":
                # stock.location.return_location no longer exists: a later
                # step of a multi-step return is recognised by its root move
                # coming from a customer location. Quantities already come
                # from the move lines.
                row["source_type"] = "Customer Return"
            else:
                row["source_type"] = "Sale"
        elif raw_prod or dest_usage == "production":
            row["source_type"] = "Manufacturing Consume"
            row["product_consume"] = qty
        elif prod or src_usage == "production":
            row["source_type"] = "Manufacturing Finished"
            row["demand_qty"] = row.get("move_demand_qty") or 0.0
            row["done_qty"] = qty
        elif move.is_inventory:
            row["source_type"] = "Inventory Adjustment"
        elif src_usage in internal_usages and dest_usage in internal_usages:
            row["source_type"] = "Internal Transfer"
        else:
            if (
                move.origin_returned_move_id
                and src_usage == "customer"
                and dest_usage in internal_usages
            ):
                row["source_type"] = "Customer Return"
            elif src_usage in internal_usages and dest_usage == "supplier":
                row["source_type"] = "Vendor Return"
                row["product_out"] = qty
                row["product_in"] = 0.0
            else:
                row["source_type"] = "Other"

    def _get_initial(self, product_line):
        product_input_qty = sum(product_line.mapped("product_in"))
        product_output_qty = sum(product_line.mapped("product_out"))
        return product_input_qty - product_output_qty

    def print_report(self, mode):
        report_type = mode
        self.ensure_one()
        action = (
            report_type == "xlsx"
            and self.env.ref("stock_card_report_aa.action_stock_card_report_aa_xlsx")
            or self.env.ref("stock_card_report_aa.action_stock_card_report_aa_pdf")
        )
        return action.report_action(self, config=False)

    def _get_html(self):
        result = {}
        rcontext = {}
        report = self.browse(self.env.context.get("active_id"))
        if report:
            rcontext["o"] = report
            result["html"] = self.env["ir.qweb"]._render(
                "stock_card_report_aa.report_stock_card_report_aa_html", rcontext
            )
        return result

    @api.model
    def get_html(self, given_context=None):
        return self.with_context(**(given_context or {}))._get_html()
