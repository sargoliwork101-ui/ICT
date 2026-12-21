# -*- coding: utf-8 -*-
"""تست تنظیم لاگ فایلی برنامه (applog.py)."""
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "Code")))

import applog  # noqa: E402


class TestApplog(unittest.TestCase):
    def setUp(self):
        self.root = logging.getLogger()
        self.prev_handlers = list(self.root.handlers)
        self.prev_level = self.root.level
        for handler in list(self.root.handlers):
            if isinstance(handler, RotatingFileHandler):
                self.root.removeHandler(handler)

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self.prev_handlers:
                self.root.removeHandler(handler)
                try:
                    handler.close()
                except Exception:
                    pass
        self.root.setLevel(self.prev_level)

    def test_setup_creates_log_file_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            logger_root = applog.setup(log_dir=tmp)
            self.assertIs(logger_root, self.root)
            rotating = [h for h in self.root.handlers if isinstance(h, RotatingFileHandler)]
            self.assertEqual(len(rotating), 1)
            applog.setup(log_dir=tmp)
            rotating_again = [h for h in self.root.handlers if isinstance(h, RotatingFileHandler)]
            self.assertEqual(len(rotating_again), 1)
            logging.getLogger("test_applog").debug("hello")
            rotating[0].flush()
            log_path = os.path.join(tmp, "app.log")
            self.assertTrue(os.path.isfile(log_path))
            with open(log_path, encoding="utf-8") as fh:
                self.assertIn("hello", fh.read())


if __name__ == "__main__":
    unittest.main()
