# -------------------------------------------------------------------
# Module: API Routes (پکیج — ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# Description: Handles Charts, Reports, and Data APIs
# از `api_routes.py` تک‌فایلی به پکیج تقسیم شد؛ نام import برای app.py
# (`from api_routes import api_bp`) بدون تغییر می‌ماند.
# -------------------------------------------------------------------

from flask import Blueprint
from database_manager import ICTDatabase

# ایجاد Blueprint برای جدا کردن مسیرها
api_bp = Blueprint('api', __name__)
db = ICTDatabase()

# ثبت زیرماژول‌ها (ترتیب مهم است: filters اول، بقیه وابسته‌اند)؛
# import آن‌ها routeها را روی api_bp ثبت می‌کند (side effect عمدی).
from . import filters, reports, charts, optimizer, export, compare

__all__ = ['api_bp', 'db', 'filters', 'reports', 'charts',
           'optimizer', 'export', 'compare']
