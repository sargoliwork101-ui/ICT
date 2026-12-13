# -------------------------------------------------------------------
# Project: ICT Analyzer Pro (Web Edition)
# Version: 27.24
# Description: Main Entry Point
# -------------------------------------------------------------------

from flask import Flask, render_template
import threading
import webbrowser
import multiprocessing

from app_logging import setup_logging
from web_security import CSRF_TOKEN, init_app

# --- راه‌اندازی فایل لاگ (A13): به‌جای print خام، logging در فایل ---
setup_logging()

# --- ایمپورت ماژول‌ها (حالت استاندارد) ---
# بلوک try-except حذف شد تا اگر خطایی هست، نمایش داده شود
from api_routes import api_bp
from system_routes import system_bp, monitor_shutdown

app = Flask(__name__, template_folder='templates')

# --- محافظ CSRF: لایه‌های ۱ و ۲ به web_security.py رفت (ماژولارسازی ۲۰۲۶-۱۲-۱۳) ---
init_app(app)

# ثبت مسیرهای API جدا شده
app.register_blueprint(api_bp, url_prefix='/api')

# ثبت مسیرهای سیستمی (جداشده از app.py)
app.register_blueprint(system_bp, url_prefix='/api')



# --------------------------------------------------------------
# System Routes
# --------------------------------------------------------------

# نسخهٔ برنامه — هماهنگ با هِدر «# Version:» همین فایل و همهٔ فایل‌های نسخه‌دار (قانون ۱۰)
APP_VERSION = "27.24"

@app.route('/')
def index():
    return render_template('index.html', csrf_token=CSRF_TOKEN, app_version=APP_VERSION)

# --- مسیرهای ابزار مقایسه ---
@app.route('/compare')
def compare_page():
    return render_template('compare.html', app_version=APP_VERSION)

if __name__ == '__main__':
    multiprocessing.freeze_support()
    threading.Thread(target=monitor_shutdown, daemon=True).start()
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=False, use_reloader=False)