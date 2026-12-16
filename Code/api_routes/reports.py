# -------------------------------------------------------------------
# Module: API Reports & Stats
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

from flask import jsonify, request

from . import api_bp, db
from .filters import get_filters_from_req


# --- آمار و گزارش‌ها ---

@api_bp.route('/stats')
def get_stats():
    filters = get_filters_from_req()
    stats = db.get_dashboard_stats(filters)
    total = stats['total']
    passed = stats['passed']
    failed = stats['failed']
    yield_pct = (passed / total * 100) if total > 0 else 0
    fail_rate = (failed / total * 100) if total > 0 else 0
    
    stats['yield'] = f"{yield_pct:.1f}%"
    stats['fail_rate'] = f"{fail_rate:.1f}%"
    return jsonify(stats)

@api_bp.route('/reports')
def get_reports():
    filters = get_filters_from_req()
    try:
        start_row = max(0, int(request.args.get('start', 0)))
        end_row = int(request.args.get('end', start_row + 100))
        limit = max(1, min(end_row - start_row, 1000))
    except ValueError:
        start_row = 0
        limit = 100

    sort_col = request.args.get('sort')
    sort_order = request.args.get('order')

    total_count = db.get_reports_count(filters)
    rows = db.get_reports_for_api(filters, limit=limit, offset=start_row, sort_col=sort_col, sort_order=sort_order)
    
    return jsonify({
        'rows': rows,
        'total_count': total_count
    })

@api_bp.route('/details/<int:report_id>')
def get_details(report_id):
    data = db.get_tests_for_report(report_id)
    return jsonify(data)

