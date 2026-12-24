# -*- coding: utf-8 -*-
"""
اجرای یکجای همه تست‌ها — ICT Analyzer Pro
اجرا: python Tester/run_all_tests.py
"""
import os
import sys
import unittest

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(TESTER_DIR, ".."))

if TESTER_DIR not in sys.path:
    sys.path.insert(0, TESTER_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def main():
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTER_DIR, pattern="test_*.py", top_level_dir=REPO_ROOT)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print("\n" + "=" * 50)
    if result.wasSuccessful():
        print(f"✅ همه تست‌ها پاس شدند ({result.testsRun} تست)")
        sys.exit(0)
    else:
        print(f"❌ {len(result.failures)} شکست، {len(result.errors)} خطا از {result.testsRun} تست")
        sys.exit(1)


if __name__ == "__main__":
    main()
