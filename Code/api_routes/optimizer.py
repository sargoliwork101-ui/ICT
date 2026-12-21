# -------------------------------------------------------------------
# Module: API Optimizer
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

import logging

from flask import jsonify

from . import api_bp, db
from .filters import get_filters_from_req

logger = logging.getLogger(__name__)


# --- Optimizer Routes (NEW) ---
@api_bp.route('/optimizer/analyze')
def optimizer_analyze():
    filters = get_filters_from_req()
    try:
        results = db.get_optimization_data(filters)
        return jsonify(results)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except Exception:
        logger.exception("optimizer analyze failed")
        return jsonify({'error': 'خطای غیرمنتظره در تحلیل بهینه‌ساز'}), 500


