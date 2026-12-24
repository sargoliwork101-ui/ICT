# -------------------------------------------------------------------
# Module: API Filters
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

from flask import request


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

