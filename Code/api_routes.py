# -------------------------------------------------------------------
# Module: API Routes (Refactored)
# Description: Handles Charts, Reports, and Data APIs
# -------------------------------------------------------------------

from flask import Blueprint, jsonify, request, Response
from database_manager import ICTDatabase
import csv
import io

# ایجاد Blueprint برای جدا کردن مسیرها
api_bp = Blueprint('api', __name__)
db = ICTDatabase()

def get_filters_from_req():
    """کمکی: استخراج فیلترها از درخواست"""
    return {
        'date_from': request.args.get('date_from'),
        'date_to': request.args.get('date_to'),
        'time_from': request.args.get('time_from'),
        'time_to': request.args.get('time_to'),
        'filename': request.args.get('filename'),
        'status': request.args.get('status'),
        'count': request.args.get('count'),
        'device': request.args.get('device'),
        'type': request.args.get('type'),
        'error': request.args.get('error'),
        'step': request.args.get('step'),
        'ideal': request.args.get('ideal'),
        'meas': request.args.get('meas'),
        'result': request.args.get('result'),
        't_plus': request.args.get('t_plus'),
        't_minus': request.args.get('t_minus'),
        'ch_plus': request.args.get('ch_plus'),
        'ch_minus': request.args.get('ch_minus'),
        'max_samples': request.args.get('max_samples'),
        'iqr_low': request.args.get('iqr_low'),
        'iqr_high': request.args.get('iqr_high'),
        # پارامتر جدید برای تعیین روش نمونه‌گیری
        'sampling_mode': request.args.get('sampling_mode') 
    }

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
        start_row = int(request.args.get('start', 0))
        end_row = int(request.args.get('end', 100))
        limit = end_row - start_row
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

# --- نمودارها (Charts) ---

@api_bp.route('/charts/top-failures')
def chart_top_failures(): return jsonify(db.get_top_failures(get_filters_from_req()))

@api_bp.route('/charts/by-type')
def chart_by_type(): return jsonify(db.get_fail_by_type(get_filters_from_req()))

@api_bp.route('/charts/error-dist')
def chart_error_dist(): return jsonify(db.get_error_dist(get_filters_from_req()))

@api_bp.route('/charts/date-fails')
def chart_date_fails(): return jsonify(db.get_date_fail_counts(get_filters_from_req()))

@api_bp.route('/charts/daily-trend')
def chart_daily_trend():
    return jsonify(db.get_daily_trend(get_filters_from_req()))

@api_bp.route('/charts/error-details')
def chart_error_details():
    filters = get_filters_from_req()
    bin_label = request.args.get('bin')
    if not bin_label: return jsonify([])
    return jsonify(db.get_error_breakdown(filters, bin_label))

@api_bp.route('/charts/pin-stats')
def chart_pin_stats():
    return jsonify(db.get_pin_stats(get_filters_from_req()))

@api_bp.route('/charts/pin-daily-trend')
def chart_pin_daily_trend():
    pin = request.args.get('pin')
    if not pin: return jsonify([])
    return jsonify(db.get_pin_daily_trend(get_filters_from_req(), pin))

# --- Optimizer Routes (NEW) ---
@api_bp.route('/optimizer/analyze')
def optimizer_analyze():
    filters = get_filters_from_req()
    try:
        results = db.get_optimization_data(filters)
        return jsonify(results)
    except Exception as e:
        print(f"Optimizer Error: {e}")
        return jsonify({'error': str(e)})

@api_bp.route('/optimizer/trend')
def optimizer_trend():
    device = request.args.get('device')
    step = request.args.get('step')
    return jsonify(db.get_trend_data(device, step))


# --- خروجی CSV ---

@api_bp.route('/export_csv')
def export_csv():
    filters = get_filters_from_req()
    def generate():
        data_iter = db.get_reports_cursor(filters)
        yield '\ufeff'.encode('utf8')
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['ID', 'Filename', 'Date Time', 'Status', 'Error Count'])
        yield output.getvalue().encode('utf8')
        output.seek(0); output.truncate(0)
        for row in data_iter:
            dt_str = f"{row['report_date']} {row['report_time']}"
            writer.writerow([row['id'], row['filename'], dt_str, row['status'], row['count']])
            yield output.getvalue().encode('utf8')
            output.seek(0); output.truncate(0)
    return Response(generate(), mimetype='text/csv', headers={"Content-Disposition": "attachment;filename=ict_export.csv"})