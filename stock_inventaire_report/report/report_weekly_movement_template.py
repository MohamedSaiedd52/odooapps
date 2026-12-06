from datetime import datetime, timedelta

from odoo import api, models

# Offsets from the first day of the week (a Saturday) and the weekday number
# used in the keys of the report lines: Saturday=5, Sunday=6, Monday=0, ...
WEEK_DAYS = [(0, 5), (1, 6), (2, 0), (3, 1), (4, 2), (5, 3)]


class ReportWeeklyMovement(models.AbstractModel):
    _name = 'report.stock_inventaire_report.report_move_week_wiz'
    _inherit = ['report.report_xlsx.abstract', 'stock.inventaire.report.mixin']
    _description = 'Weekly Movement Report'

    def process(self, data):
        location_id = data['location_id']
        date_obj = datetime.strptime(data['date_from'], '%Y-%m-%d')
        products = self._location_products(location_id, data['categ_id'])
        before = [('date', '<', date_obj)]
        stock_in = self._moved_qty(location_id, True, before, sudo=True)
        stock_out = self._moved_qty(location_id, False, before, sudo=True)
        received = {}
        outgoing = {}
        for offset, weekday in WEEK_DAYS:
            day = [('date', '>=', date_obj + timedelta(days=offset)),
                   ('date', '<', date_obj + timedelta(days=offset + 1))]
            received[weekday] = self._moved_qty(location_id, True, day, sudo=True)
            outgoing[weekday] = self._moved_qty(location_id, False, day, sudo=True)
        lignes = []
        for product in products:
            dic = {
                'product_id': product.name,
                'code': product.default_code,
                'Balance_begin': stock_in.get(product.id, 0.0) - stock_out.get(product.id, 0.0),
            }
            for _offset, weekday in WEEK_DAYS:
                dic['received_day_%s' % weekday] = received[weekday].get(product.id, 0.0)
                dic['outgoing_day_%s' % weekday] = outgoing[weekday].get(product.id, 0.0)
            dic['Balance_end'] = (
                dic['Balance_begin']
                + sum(dic['received_day_%s' % weekday] for _offset, weekday in WEEK_DAYS)
                - sum(dic['outgoing_day_%s' % weekday] for _offset, weekday in WEEK_DAYS))
            dic['week_received'] = (dic['received_day_5'] + dic['received_day_6'] + dic['received_day_0']
                                    + dic['received_day_1'] + dic['received_day_2'])
            dic['moy_week_received'] = 0.0
            if dic['week_received'] != 0:
                dic['moy_week_received'] = dic['week_received'] / 6
            dic['week_outgoing'] = (dic['outgoing_day_5'] + dic['outgoing_day_6'] + dic['outgoing_day_0']
                                    + dic['outgoing_day_1'] + dic['outgoing_day_2'] + dic['outgoing_day_3'])
            dic['moy_week_outgoing'] = 0.0
            if dic['week_outgoing'] != 0:
                dic['moy_week_outgoing'] = dic['week_outgoing'] / 6
            dic['last'] = 0.0
            if dic['week_outgoing'] != 0:
                dic['last'] = dic['Balance_end'] / dic['week_outgoing']
            lignes.append(dic)
        return lignes

    @api.model
    def _get_report_values(self, docids, data=None):
        lignes = self.process(data)
        return {
            'doc_ids': docids,
            'doc_model': 'week.move.report',
            'data': data,
            'lignes': lignes,
        }

    def generate_xlsx_report(self, workbook, data, partners):
        _ = self.env._
        worksheet = workbook.add_worksheet()
        # Style
        if self.env['res.lang']._get_data(code=self.env.lang or self.env.user.lang).direction == 'rtl':
            worksheet.right_to_left()
        worksheet.set_column('A:Z', 20)
        worksheet.set_column('B:B', 45)
        Header_format = workbook.add_format({
            'font_name': 'Arial',
            'bold': True,
            'font_size': 22,
            'align': 'center',
            'valign': 'vcenter',
        })
        table_header_style = workbook.add_format({
            'font_name': 'Arial',
            'font_size': 14,
            'bold': True,
            'font_color': '#ffffff',
            'align': 'center',
            'valign': 'vcenter',
            'bg_color': '#4B6587',
            'border': 2,
            'text_wrap': True,
        })
        table_line_style = workbook.add_format({
            'font_name': 'Arial',
            'font_size': 12,
            'align': 'center',
            'valign': 'vcenter',
            'border': 2,
            'num_format': '0.000',
        })
        table_line_style_date = workbook.add_format({
            'font_name': 'Arial',
            'font_size': 12,
            'align': 'center',
            'valign': 'vcenter',
            'border': 2,
            'num_format': 'YYYY-MM-dd',
        })
        ligne_style = workbook.add_format({
            # 'border': 2,
            'top': 2,
            'border_color': '#4B6587',
        })
        filter_style = workbook.add_format({
            'border': 2,
            'align': 'center',
            'valign': 'vcenter',
        })
        # Title
        worksheet.merge_range('A2:H3', _('Weekly Movement and Stock Coverage Report'), Header_format)
        # Ligne
        worksheet.merge_range('A6:H6', '', ligne_style)
        # Filter
        worksheet.set_row(6, 15)
        worksheet.set_row(7, 15)
        worksheet.set_row(8, 15)
        worksheet.set_row(9, 15)
        worksheet.merge_range('A7:B8', _('Start Date'), filter_style)
        worksheet.merge_range('C7:D8', data['date_from'], table_line_style_date)
        worksheet.merge_range('E7:F8', _('End Date'), filter_style)
        worksheet.merge_range('G7:H8', data['date_to'], table_line_style_date)
        worksheet.merge_range('A9:B10', _('Location'), filter_style)
        worksheet.merge_range('C9:D10', data['location_name'], filter_style)
        worksheet.merge_range('E9:F10', _('Category'), filter_style)
        worksheet.merge_range('G9:H10', data['categ_name'] or _('All categories'), filter_style)

        # Ligne
        worksheet.merge_range('A12:H12', '', ligne_style)
        lignes = self.process(data)
        # Table HEADER
        worksheet.set_row(14, 45)
        headers = [
            _('Item Code'), _('Item Name'), _('Saturday Opening Balance'),
            _('Saturday In'), _('Saturday Out'), _('Sunday In'), _('Sunday Out'),
            _('Monday In'), _('Monday Out'), _('Tuesday In'), _('Tuesday Out'),
            _('Wednesday In'), _('Wednesday Out'), _('Thursday In'), _('Thursday Out'),
            _('Thursday Closing Balance'), _('Weekly Received Total'), _('Weekly Received Average'),
            _('Weekly Issued Total'), _('Weekly Issued Average'), _('Stock Coverage (Days)'),
        ]
        for col, header in enumerate(headers):
            worksheet.write(14, col, header, table_header_style)
        # Table BODY
        row = 14
        for ligne in lignes:
            row += 1
            worksheet.set_row(row, 30)
            worksheet.write(row, 0, ligne['code'] or '', table_line_style)
            worksheet.write(row, 1, ligne['product_id'], table_line_style)
            worksheet.write(row, 2, ligne['Balance_begin'], table_line_style)
            worksheet.write(row, 3, ligne['received_day_5'], table_line_style)
            worksheet.write(row, 4, ligne['outgoing_day_5'], table_line_style)
            worksheet.write(row, 5, ligne['received_day_6'], table_line_style)
            worksheet.write(row, 6, ligne['outgoing_day_6'], table_line_style)
            worksheet.write(row, 7, ligne['received_day_0'], table_line_style)
            worksheet.write(row, 8, ligne['outgoing_day_0'], table_line_style)
            worksheet.write(row, 9, ligne['received_day_1'], table_line_style)
            worksheet.write(row, 10, ligne['outgoing_day_1'], table_line_style)
            worksheet.write(row, 11, ligne['received_day_2'], table_line_style)
            worksheet.write(row, 12, ligne['outgoing_day_2'], table_line_style)
            worksheet.write(row, 13, ligne['received_day_3'], table_line_style)
            worksheet.write(row, 14, ligne['outgoing_day_3'], table_line_style)
            worksheet.write(row, 15, ligne['Balance_end'], table_line_style)
            worksheet.write(row, 16, ligne['week_received'], table_line_style)
            worksheet.write(row, 17, ligne['moy_week_received'], table_line_style)
            worksheet.write(row, 18, ligne['week_outgoing'], table_line_style)
            worksheet.write(row, 19, ligne['moy_week_outgoing'], table_line_style)
            worksheet.write(row, 20, ligne['last'], table_line_style)
