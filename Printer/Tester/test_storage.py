# -*- coding: utf-8 -*-
import csv
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers

from storage import PrintHistory


class TestPrintHistory(unittest.TestCase):
    def setUp(self):
        self.db = helpers.temp_db_path()
        self.history = PrintHistory(self.db)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def test_record_and_dedup(self):
        uid = "01/05/26 07:28:43"
        self.assertFalse(self.history.is_printed(uid))
        self.history.record_printed(uid, "f.txt", "PASS", "PRN1")
        self.assertTrue(self.history.is_printed(uid))

    def test_failed_is_not_printed(self):
        uid = "01/05/26 08:00:00"
        self.history.record_event(uid, "f.txt", "FAIL", "failed", "PRN1", "كاغذ تمام شد")
        self.assertFalse(self.history.is_printed(uid))

    def test_history_search(self):
        self.history.record_printed("ID1", "Board_A.txt", "PASS", "PRN1")
        self.history.record_event("ID2", "Board_B.txt", "FAIL", "failed", "PRN1", "error")
        rows = self.history.history(search="Board_B")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["unique_id"], "ID2")

    def test_export_csv(self):
        self.history.record_printed("ID9", "Board_X.txt", "PASS", "PRN1")
        out = self.db + ".csv"
        self.history.export_csv(out)
        with open(out, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertTrue(any(r["unique_id"] == "ID9" for r in rows))
        os.unlink(out)

    def test_kv_roundtrip(self):
        self.history.set_kv("folder", r"D:\ICT\Incoming")
        self.assertEqual(self.history.get_kv("folder"), r"D:\ICT\Incoming")
        self.history.set_kv("folder", r"C:\new")
        self.assertEqual(self.history.get_kv("folder"), r"C:\new")

    def test_stats(self):
        self.history.record_printed("ID1", "a.txt", "PASS", "P")
        self.history.record_event("ID1", "a.txt", "PASS", "duplicate", "P", "")
        self.history.record_event("ID2", "b.txt", "FAIL", "failed", "P", "x")
        s = self.history.stats()
        self.assertEqual(s["printed"], 1)
        self.assertEqual(s["failed"], 1)
        self.assertEqual(s["duplicates"], 1)


if __name__ == "__main__":
    unittest.main()
