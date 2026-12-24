# -------------------------------------------------------------------
# Module: API Charts
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

from flask import jsonify, request

from . import api_bp, db
from .filters import get_filters_from_req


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

