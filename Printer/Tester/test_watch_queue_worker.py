# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست کارگر صف پایش (روش جدید — مورد۱ فایل ایده‌ها)
# Version: 1.66.36
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): رفتار کارگر صف باید قبل از اتکا به آن مشخص باشد.

قرارداد (فایل `ایده ها/کارهای باقی‌مانده ICT Printer.md`، مورد۱):
- رویداد فقط ثبت می‌شود؛ پردازش/چاپ جداگانه انجام می‌شود.
- امضا ذخیرهٔ محتوا نیست: تغییرِ بعد از ثبت ← کارِ قدیمی تمام، محتوای تازه دوباره
  در صف؛ حذفِ بعد از ثبت ← خطا دیده می‌شود (پنهان نمی‌شود).
- بازیابی فقط با مالکیت انحصاری: خودکار (پیش‌فرض) دوباره در صف می‌گذارد؛ دستی
  فقط «نامطمئن» می‌کند و بدون تصمیم کاربر چیزی چاپ نمی‌شود.
- توقف تمیز: کارِ در دست تمام می‌شود، قفل آزاد می‌شود، pendingها می‌مانند.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
sys.path.insert(0, CODE_DIR)

import watch_job_queue      # noqa: E402
import watch_queue_worker   # noqa: E402
from watch_queue_worker import (QueueOwnership, WatchQueueWorker,  # noqa: E402
                                signature_of)


def wait_until(predicate, timeout=6.0, interval=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_qw_")
        self.db = os.path.join(self.tmp, "queue.db")
        self.folder = os.path.join(self.tmp, "reports")
        os.makedirs(self.folder)
        self.processed = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_report(self, name="r1.txt", content="PASS 1\n"):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return path

    def ok_process(self, path):
        self.processed.append(path)
        return "done", "چاپ شد"

    def worker(self, process=None, policy="auto", **kw):
        return WatchQueueWorker(self.db, process or self.ok_process,
                                policy=policy, **kw)


class TestSignature(Base):
    def test_signature_tracks_size_and_mtime(self):
        path = self.write_report()
        first = signature_of(path)
        self.assertTrue(first)
        self.write_report(content="PASS 1\nextra line\n")
        second = signature_of(path)
        self.assertNotEqual(first, second)

    def test_missing_file_has_empty_signature(self):
        self.assertEqual(signature_of(os.path.join(self.tmp, "nope.txt")), "")


class TestOwnership(Base):
    def test_acquire_and_release(self):
        lock = os.path.join(self.tmp, "q.lock")
        owner = QueueOwnership(lock)
        self.assertTrue(owner.acquire())
        self.assertTrue(os.path.exists(lock))
        owner.release()
        self.assertFalse(os.path.exists(lock))

    def test_foreign_live_pid_blocks_acquire(self):
        lock = os.path.join(self.tmp, "q.lock")
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            with open(lock, "w", encoding="utf-8") as handle:
                handle.write(str(other.pid))
            owner = QueueOwnership(lock)
            self.assertFalse(owner.acquire(), "با پروسهٔ زندهٔ دیگر نباید مالک شد")
            self.assertTrue(os.path.exists(lock), "قفل دیگری نباید برداشته شود")
        finally:
            other.terminate()
            other.wait(timeout=10)

    def test_dead_pid_is_stolen(self):
        lock = os.path.join(self.tmp, "q.lock")
        other = subprocess.Popen([sys.executable, "-c", "pass"])
        other.wait(timeout=10)          # تمام شد ← مرده
        with open(lock, "w", encoding="utf-8") as handle:
            handle.write(str(other.pid))
        owner = QueueOwnership(lock)
        self.assertTrue(owner.acquire(), "مالک مرده باید جایگزین شود")
        owner.release()


class TestWorkerFlow(Base):
    def test_enqueue_claim_finish(self):
        path = self.write_report()
        queue = watch_job_queue.WatchJobQueue(self.db)
        self.assertTrue(queue.enqueue(self.folder, path, signature_of(path)))
        worker = self.worker()
        self.assertTrue(worker.start()["ok"])
        try:
            self.assertTrue(wait_until(
                lambda: queue.counts()["done"] == 1), queue.counts())
            self.assertEqual(self.processed, [path])
            rows = queue._connect()
            with rows as db:
                detail = db.execute("SELECT detail FROM watch_jobs").fetchone()["detail"]
            self.assertIn("چاپ شد", detail)
        finally:
            worker.stop()

    def test_duplicate_enqueue_is_one_job(self):
        path = self.write_report()
        queue = watch_job_queue.WatchJobQueue(self.db)
        sig = signature_of(path)
        self.assertTrue(queue.enqueue(self.folder, path, sig))
        self.assertFalse(queue.enqueue(self.folder, path, sig),
                         "تکرار رویداد نباید کار دوم بسازد")
        self.assertEqual(queue.counts()["pending"], 1)

    def test_file_changed_after_enqueue_requeues_new_content(self):
        path = self.write_report(content="old\n")
        queue = watch_job_queue.WatchJobQueue(self.db)
        old_sig = signature_of(path)
        queue.enqueue(self.folder, path, old_sig)
        self.write_report(content="old\nnew line\n")   # بعد از ثبت عوض شد
        worker = self.worker()
        self.assertTrue(worker.start()["ok"])
        try:
            self.assertTrue(wait_until(
                lambda: queue.counts()["pending"] + queue.counts()["running"] == 0
                and queue.counts()["done"] == 2), queue.counts())
            self.assertEqual(len(self.processed), 1,
                             "فقط محتوای تازه یک بار پردازش شود")
            with queue._connect() as db:
                rows = db.execute(
                    "SELECT detail FROM watch_jobs ORDER BY id").fetchall()
            self.assertIn("دوباره در صف", rows[0]["detail"])
        finally:
            worker.stop()

    def test_file_deleted_after_enqueue_fails_visibly(self):
        queue = watch_job_queue.WatchJobQueue(self.db)
        ghost = os.path.join(self.folder, "ghost.txt")
        queue.enqueue(self.folder, ghost, "0:1")
        worker = self.worker()
        self.assertTrue(worker.start()["ok"])
        try:
            self.assertTrue(wait_until(lambda: queue.counts()["failed"] == 1),
                            queue.counts())
            self.assertEqual(self.processed, [])
            with queue._connect() as db:
                detail = db.execute("SELECT detail FROM watch_jobs").fetchone()["detail"]
            self.assertIn("ناپدید", detail)
        finally:
            worker.stop()

    def test_processor_exception_becomes_failed_and_worker_survives(self):
        first = self.write_report(name="a.txt")
        second = self.write_report(name="b.txt")
        queue = watch_job_queue.WatchJobQueue(self.db)
        for path in (first, second):
            queue.enqueue(self.folder, path, signature_of(path))

        def flaky(path):
            if path == first:
                raise RuntimeError("چاپگر منفجر شد")
            return self.ok_process(path)

        worker = self.worker(process=flaky)
        self.assertTrue(worker.start()["ok"])
        try:
            self.assertTrue(wait_until(
                lambda: queue.counts()["failed"] == 1
                and queue.counts()["done"] == 1), queue.counts())
            self.assertTrue(worker._thread.is_alive(),
                            "خطای پردازش نباید کارگر را بکُشد")
        finally:
            worker.stop()


class TestRecovery(Base):
    def _crash_running_job(self):
        """شبیهٔ برنامه‌ای که وسطِ کار مرد: job در حالت running رها شد."""
        path = self.write_report()
        queue = watch_job_queue.WatchJobQueue(self.db)
        queue.enqueue(self.folder, path, signature_of(path))
        job = queue.claim()
        self.assertIsNotNone(job)
        return queue, path

    def test_auto_policy_requeues_and_processes(self):
        queue, path = self._crash_running_job()
        worker = self.worker(policy="auto")
        result = worker.start()
        try:
            self.assertTrue(result["ok"])
            self.assertEqual(result["requeued"], 1,
                             "خودکار: کار ناتمام باید دوباره در صف برود")
            self.assertTrue(wait_until(lambda: queue.counts()["done"] == 1),
                            queue.counts())
            self.assertEqual(self.processed, [path])
        finally:
            worker.stop()

    def test_manual_policy_marks_uncertain_and_never_reprints(self):
        queue, path = self._crash_running_job()
        worker = self.worker(policy="manual")
        result = worker.start()
        try:
            self.assertTrue(result["ok"])
            self.assertEqual(result["requeued"], 1)
            time.sleep(0.4)              # مجالِ اجرا اگر اشتباه بود، لو برود
            self.assertEqual(queue.counts()["uncertain"], 1, queue.counts())
            self.assertEqual(queue.counts()["done"], 0)
            self.assertEqual(self.processed, [],
                             "دستی: بدون تصمیم کاربر هیچ چاپی دوباره نمی‌شود")
            uncertain = queue.list_uncertain()
            self.assertEqual(len(uncertain), 1)
        finally:
            worker.stop()

    def test_invalid_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            self.worker(policy="sometimes")


class TestLifecycle(Base):
    def test_unclean_stop_keeps_lock_while_worker_alive(self):
        """توقف با timeout سرِ کارِ در دست: قفل نباید آزاد شود — وگرنه نمونهٔ
        دیگری بازیابی می‌کند و همان لحظه دو چاپ هم‌زمان ممکن می‌شود."""
        path = self.write_report()
        queue = watch_job_queue.WatchJobQueue(self.db)
        queue.enqueue(self.folder, path, signature_of(path))
        worker = self.worker(process=lambda _p: time.sleep(30) or ("done", "x"))
        self.assertTrue(worker.start()["ok"])
        lock = self.db + ".lock"
        self.assertTrue(os.path.exists(lock))
        exited = worker.stop(timeout=1.0)
        self.assertFalse(exited, "کارِ در دست نباید با timeout رها شود")
        self.assertTrue(os.path.exists(lock),
                        "تا کارگر زنده است قفل باید بماند")
        with open(lock, encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip(), str(os.getpid()))
        # کارِ در دست نه تمام شده نه گم شده
        self.assertIn(queue.counts()["running"] + queue.counts()["pending"], (1,))

    def test_clean_stop_frees_lock_and_pending_survive(self):
        queue = watch_job_queue.WatchJobQueue(self.db)
        queue.enqueue(self.folder, os.path.join(self.folder, "later.txt"), "9:9")
        worker = self.worker()
        self.assertTrue(worker.start()["ok"])
        time.sleep(0.3)                  # کارِ در صف انجام شود (فایل غایب ← failed)
        worker.stop()
        lock = self.db + ".lock"
        self.assertFalse(os.path.exists(lock), "توقف تمیز باید قفل را آزاد کند")
        with queue._connect() as db:
            total = db.execute("SELECT COUNT(*) AS n FROM watch_jobs").fetchone()["n"]
        self.assertEqual(total, 1, "کارِ ثبت‌شده نباید در توقف گم شود")

    def test_status_is_json_safe(self):
        worker = self.worker()
        worker.start()
        try:
            payload = json.dumps(worker.status_dict(), ensure_ascii=False)
            self.assertIn("pending", payload)
            self.assertTrue(worker.status_dict()["owner"])
        finally:
            worker.stop()

    def test_counts_cover_all_states(self):
        counts = watch_job_queue.WatchJobQueue(self.db).counts()
        for state in ("pending", "running", "done", "failed", "uncertain", "dismissed"):
            self.assertIn(state, counts)
            self.assertEqual(counts[state], 0)


if __name__ == "__main__":
    unittest.main()
