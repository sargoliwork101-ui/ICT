# -------------------------------------------------------------------
# Module: API CSV Export
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

import csv
import io

from flask import Response

from . import api_bp, db
from .filters import get_filters_from_req


# --- خروجی CSV ---

def _csv_cell(value):
    """جلوگیری از تزریق فرمول در Excel/Calc هنگام باز کردن CSV."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return value


@api_bp.route('/export_csv')
def export_csv():
    filters = get_filters_from_req()
    def generate():
        data_iter = db.get_reports_rows(filters)
        yield '\ufeff'.encode('utf8')
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['ID', 'Filename', 'Date Time', 'Status', 'Error Count'])
        yield output.getvalue().encode('utf8')
        output.seek(0); output.truncate(0)
        for row in data_iter:
            dt_str = f"{row['report_date']} {row['report_time']}"
            writer.writerow([_csv_cell(row['id']), _csv_cell(row['filename']),
                             _csv_cell(dt_str), _csv_cell(row['status']),
                             _csv_cell(row['count'])])
            yield output.getvalue().encode('utf8')
            output.seek(0); output.truncate(0)
    return Response(generate(), mimetype='text/csv', headers={"Content-Disposition": "attachment;filename=ict_export.csv"})