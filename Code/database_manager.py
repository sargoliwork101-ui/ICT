# -------------------------------------------------------------------
# Project: ICT Analyzer Pro (Web Edition)
# Version: 17.0 (Modular Database)
# Description: Facade Class combining all DB Modules
# -------------------------------------------------------------------

# ایمپورت ماژول‌های خرد شده
from database_modules.core import DatabaseCore
from database_modules.writer import DatabaseWriter
from database_modules.reader import DatabaseReader
from database_modules.analytics import DatabaseAnalytics
from database_modules.optimizer import DatabaseOptimizer # ماژول جدید اضافه شد

# ارث‌بری چندگانه برای ترکیب تمام قابلیت‌ها در یک کلاس واحد
class ICTDatabase(DatabaseCore, DatabaseWriter, DatabaseReader, DatabaseAnalytics, DatabaseOptimizer):
    """
    این کلاس به عنوان رابط اصلی دیتابیس عمل می‌کند.
    تمام توابع موجود در فایل‌های Core, Writer, Reader, Analytics, Optimizer
    از طریق این کلاس در دسترس هستند.
    """
    pass