# Copyright 2019 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from odoo import models
from .report_xlsx_format import FORMATS, XLS_HEADERS
_logger = logging.getLogger(__name__)


class ReportStockCardReportXlsx(models.AbstractModel):
    _name = "report.stock_card_report_aa.report_stock_card_report_aa_xlsx"
    _description = "Stock Card Report XLSX"
    _inherit = "report.report_xlsx.abstract"

    def generate_xlsx_report(self, workbook, data, objects):
        self._define_formats(workbook)
        # All selected products go into a single worksheet, one section
        # (product header + initial + lines) per product.
        ws_params = self._get_ws_params(workbook, data, objects)
        ws_name = self._check_ws_name(ws_params.get("ws_name"))
        ws = workbook.add_worksheet(ws_name)
        generate_ws_method = getattr(self, ws_params["generate_ws_method"])
        generate_ws_method(workbook, ws, ws_params, data, objects)

    def _get_ws_params(self, wb, data, objects):
        filter_template = {
            "1_date_from": {
                "header": {"value": "Date from"},
                "data": {
                    "value": self._render("date_from"),
                    "format": FORMATS["format_tcell_date_center"],
                },
            },
            "2_date_to": {
                "header": {"value": "Date to"},
                "data": {
                    "value": self._render("date_to"),
                    "format": FORMATS["format_tcell_date_center"],
                },
            },
            "3_location": {
                "header": {"value": "Location"},
                "data": {
                    "value": self._render("location"),
                    "format": FORMATS["format_tcell_center"],
                },
            },
        }
        product_template = {
            "1_product": {
                "data": {
                    "value": self._render("product"),
                    "format": FORMATS["format_theader_blue_left"],
                },
                "colspan": 13,
            },
        }
        initial_template = {
            "1_ref": {
                "data": {"value": "Initial", "format": FORMATS["format_tcell_center"]},
                "colspan": 12,
            },
            "2_balance": {
                "data": {
                    "value": self._render("balance"),
                    "format": FORMATS["format_tcell_amount_right"],
                }
            },
        }
        stock_card_template = {
            "01_date": {
                "header": {"value": "Date"},
                "data": {
                    "value": self._render("date"),
                    "format": FORMATS["format_tcell_date_left"],
                },
                "width": 20,
            },
            "02_reference": {
                "header": {"value": "Reference"},
                "data": {
                    "value": self._render("reference"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 25,
            },
            "03_from": {
                "header": {"value": "From"},
                "data": {
                    "value": self._render("location_from"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 25,
            },
            "04_to": {
                "header": {"value": "To"},
                "data": {
                    "value": self._render("location_to"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 25,
            },
            "05_source_type": {
                "header": {"value": "Source Type"},
                "data": {
                    "value": self._render("source_type"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 20,
            },
            "06_po": {
                "header": {"value": "PO"},
                "data": {
                    "value": self._render("purchase_order"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 15,
            },
            "07_vendor": {
                "header": {"value": "Vendor"},
                "data": {
                    "value": self._render("vendor_name"),
                    "format": FORMATS["format_tcell_left"],
                },
                "width": 25,
            },
            "08_demand": {
                "header": {"value": "Demand"},
                "data": {"value": self._render("demand")},
                "width": 15,
            },
            "09_quantity": {
                "header": {"value": "Quantity"},
                "data": {"value": self._render("quantity")},
                "width": 15,
            },
            "10_input": {
                "header": {"value": "In"},
                "data": {"value": self._render("input")},
                "width": 15,
            },
            "11_output": {
                "header": {"value": "Out"},
                "data": {"value": self._render("output")},
                "width": 15,
            },
            "12_consume": {
                "header": {"value": "Consume"},
                "data": {"value": self._render("consume")},
                "width": 15,
            },
            "13_balance": {
                "header": {"value": "Balance"},
                "data": {"value": self._render("balance")},
                "width": 15,
            },
        }

        ws_params = {
            "ws_name": "Stock Card",
            "generate_ws_method": "_stock_card_report_aa",
            "title": "Stock Card",
            "wanted_list_filter": [k for k in sorted(filter_template.keys())],
            "col_specs_filter": filter_template,
            "wanted_list_product": [k for k in sorted(product_template.keys())],
            "col_specs_product": product_template,
            "wanted_list_initial": [k for k in sorted(initial_template.keys())],
            "col_specs_initial": initial_template,
            "wanted_list": [k for k in sorted(stock_card_template.keys())],
            "col_specs": stock_card_template,
        }
        return ws_params

    def _stock_card_report_aa(self, wb, ws, ws_params, data, objects):
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
        ws.set_header(XLS_HEADERS["xls_headers"]["standard"])
        ws.set_footer(XLS_HEADERS["xls_footers"]["standard"])
        self._set_column_width(ws, ws_params)
        # Title
        row_pos = 0
        row_pos = self._write_ws_title(ws, row_pos, ws_params, True)
        # Filter Table
        row_pos = self._write_line(
            ws,
            row_pos,
            ws_params,
            col_specs_section="header",
            default_format=FORMATS["format_theader_blue_center"],
            col_specs="col_specs_filter",
            wanted_list="wanted_list_filter",
        )
        row_pos = self._write_line(
            ws,
            row_pos,
            ws_params,
            col_specs_section="data",
            render_space={
                "date_from": objects.date_from or "",
                "date_to": objects.date_to or "",
                "location": objects.location_display or "",
            },
            col_specs="col_specs_filter",
            wanted_list="wanted_list_filter",
        )
        row_pos += 1
        # Column header (once), then one section per product
        row_pos = self._write_line(
            ws,
            row_pos,
            ws_params,
            col_specs_section="header",
            default_format=FORMATS["format_theader_blue_center"],
        )
        ws.freeze_panes(row_pos, 0)
        for product in objects.product_ids:
            row_pos = self._write_product_section(
                ws, row_pos, ws_params, objects, product
            )

    def _write_product_section(self, ws, row_pos, ws_params, objects, product):
        # Product header row spanning all columns
        row_pos = self._write_line(
            ws,
            row_pos,
            ws_params,
            col_specs_section="data",
            render_space={"product": product.display_name or ""},
            col_specs="col_specs_product",
            wanted_list="wanted_list_product",
        )
        balance = objects._get_initial(
            objects.results.filtered(lambda l: l.product_id == product and l.is_initial)
        )
        row_pos = self._write_line(
            ws,
            row_pos,
            ws_params,
            col_specs_section="data",
            render_space={"balance": balance},
            col_specs="col_specs_initial",
            wanted_list="wanted_list_initial",
        )
        product_lines = objects.results.filtered(
            lambda l: l.product_id == product and not l.is_initial
        )
        for line in product_lines:
            balance += line.product_in - line.product_out
            is_finished = line.source_type == "Manufacturing Finished"
            row_pos = self._write_line(
                ws,
                row_pos,
                ws_params,
                col_specs_section="data",
                render_space={
                    "date": line.date or "",
                    "reference": line.display_name or "",
                    "location_from": line.location_from or "",
                    "location_to": line.location_to or "",
                    "source_type": line.source_type or "",
                    "purchase_order": line.purchase_order or "",
                    "vendor_name": line.vendor_name or "",
                    "demand": line.demand_qty if is_finished else "",
                    "quantity": line.done_qty if is_finished else "",
                    "input": line.product_in or 0,
                    "output": line.product_out or 0,
                    "consume": line.product_consume or 0,
                    "balance": balance,
                },
                default_format=FORMATS["format_tcell_amount_right"],
            )
        # Blank row between products
        return row_pos + 1
