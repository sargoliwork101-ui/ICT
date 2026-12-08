# -*- coding: utf-8 -*-
"""ابزار مشترک تست‌های پرینتر — بدون اینترنت، بدون پرینتر واقعی."""
import os
import sys
import tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CODE_DIR = os.path.join(REPO_ROOT, "Code")
sys.path.insert(0, CODE_DIR)

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")


def sample_path(name):
    return os.path.join(SAMPLES, name)


def temp_db_path():
    fd, path = tempfile.mkstemp(prefix="ict_printer_test_", suffix=".db")
    os.close(fd)
    os.unlink(path)  # sqlite خودش ایجاد می‌کند
    return path


class FakePrinter:
    """جایگزین چاپگر واقعی: ثبت چیزهایی که قرار بود چاپ شوند."""

    def __init__(self, fail_with=None):
        self.calls = []          # [(printer, text, box)]
        self.fail_with = fail_with  # خطا برای شبیه‌سازی خرابی پرینتر

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer"):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append((printer_name, text, bool(box)))
        return None
