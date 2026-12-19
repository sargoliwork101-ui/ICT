# -------------------------------------------------------------------
# Project: ICT Printer
# Module: کارگر صف پایش — وصل کردن `watch_job_queue` به پردازش و چاپ
# Version: 1.66.36
# -------------------------------------------------------------------
"""کارگر روش جدید پایش (مورد۱ فایل `ایده ها/کارهای باقی‌مانده ICT Printer.md`).

قرارداد:
- رویداد پوشه فقط **سریع ثبت** می‌شود (`enqueue`)؛ پردازش و چاپ در این کارگر
  جداگانه انجام می‌شود تا پایشگر هرگز چند ثانیه پشتِ چاپ معطل نماند.
- امضا (`size:mtime_ns`) فقط «عوض شده؟» را می‌سنجد؛ **ذخیرهٔ محتوا نیست** —
  بنابراین هنگام `claim` دوباره بررسی می‌شود: فایل عوض شده → همان کار با امضای
  تازه دوباره در صف می‌رود؛ ناپدید شده → خطا دیده می‌شود (پنهان نمی‌شود).
- مالکیت انحصاری با قفل pid است: بازیابی فقط وقتی اجرا می‌شود که هیچ کارگرِ
  زندهٔ دیگری صاحب صف نباشد (هرگز با کارگر فعال صف خراب نمی‌شود).
- سیاست بازیابی `auto` (پیش‌فرض) کارهای ناتمام را دوباره در صف می‌گذارد —
  ممکن است چاپ تکراری بدهد؛ `manual` فقط «نامطمئن» می‌گذارد و بدون تصمیمِ
  اپراتور هیچ چاپی دوباره اجرا نمی‌شود.
"""
import logging
import os
import threading
import time

from watch_job_queue import WatchJobQueue

logger = logging.getLogger(__name__)

# حالت‌هایی که `finish` می‌پذیرد (همان قرارداد صف)
_FINISHED = ("done", "failed")


def signature_of(path):
    """امضای تغییر فایل: «size:mtime_ns» — خالی یعنی فایل قابل‌خواندن نیست."""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    mtime_ns = getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))
    return f"{st.st_size}:{mtime_ns}"


def _pid_alive(pid):
    """زنده بودن فرایند — بدون هیچ سیگنالی که بتواند آن را بکُشد (پیام ویندوز)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            k32.GetExitCodeProcess.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle.restype = wintypes.BOOL
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if handle:
                code = wintypes.DWORD(0)
                got = k32.GetExitCodeProcess(handle, ctypes.byref(code))
                k32.CloseHandle(handle)
                if not got:
                    return True     # دسترسی محدود ← موجود فرض کن (امن‌ترین طرف)
                return code.value == 256   # STILL_ACTIVE
            # هندل نگرفتن: یا اصلاً وجود ندارد یا دسترسی نداریم
            ERROR_ACCESS_DENIED = 5
            return ctypes.GetLastError() == ERROR_ACCESS_DENIED
        except Exception:
            return True             # شک در تشخیص ← مالک را ندزد
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


class QueueOwnership:
    """قفل سادهٔ pid روی فایل کنار دیتابیس صف.

    - فایل نیست ← می‌سازیم (O_EXCL) و بعد دوباره می‌خوانیم تا دزدیِ هم‌زمان
      خودش را لو دهد.
    - هست و pid زندهٔ دیگری است ← مالک نمی‌شویم.
    - هست و pid مرده است ← می‌دزدیم (برنامهٔ قبلی کراش کرده).
    """

    def __init__(self, lock_path):
        self.path = os.fspath(lock_path)
        self._held = False

    @property
    def held(self):
        return self._held

    def _read_pid(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                return int(handle.read().strip() or "0")
        except (OSError, ValueError):
            return None

    def acquire(self):
        mine = os.getpid()
        for _ in range(3):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(str(mine))
            except FileExistsError:
                other = self._read_pid()
                if other == mine:
                    self._held = True
                    return True          # قفل خودِ ماست (بازراه‌اندازی همین پروسه)
                if other and _pid_alive(other):
                    return False         # نمونهٔ زندهٔ دیگری مالک است
                try:
                    os.unlink(self.path)  # مرده/خراب ← جای خالی کن
                except FileNotFoundError:
                    pass
                except OSError:
                    return False
                continue
            except OSError:
                return False
            # راستی‌آزمایی بعد از نوشتن: اگر وسطِ کار کسی جایگزین کرده باشد، ببینیم
            if self._read_pid() == mine:
                self._held = True
                return True
            try:
                os.unlink(self.path)
            except OSError:
                pass
        return False

    def release(self):
        if not self._held:
            return
        if self._read_pid() == os.getpid():
            try:
                os.unlink(self.path)
            except OSError:
                logger.debug("ownership lock not removed", exc_info=True)
        self._held = False


class WatchQueueWorker:
    """حلقهٔ claim → بررسی → پردازش → finish؛ با بیدارشدن هنگام enqueue."""

    def __init__(self, db_path, process, policy="auto",
                 idle_wait=0.25, verify_interval=0.2, verify_timeout=2.0):
        if policy not in ("auto", "manual"):
            raise ValueError("policy must be auto or manual")
        self.db_path = os.fspath(db_path)
        self.queue = WatchJobQueue(self.db_path)
        self._process = process        # path -> (state, detail) با state در done/failed
        self._policy = policy
        self.idle_wait = idle_wait
        self.verify_interval = verify_interval
        self.verify_timeout = verify_timeout
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._ownership = QueueOwnership(self.db_path + ".lock")
        self.owner_error = ""
        self.last_recovery = {"policy": policy, "requeued": 0}

    # ------------------------------------------------------------ چرخهٔ عمر
    def start(self):
        """مالکیت + بازیابیِ امن، بعد شروع کارگر. برگشت: ok/message/requeued."""
        if self._thread and self._thread.is_alive():
            return {"ok": True, "message": "کارگر صف از قبل فعال است.", "requeued": 0}
        if not self._ownership.acquire():
            self.owner_error = ("نمونهٔ دیگری این برنامه صاحب صف است — "
                                "کارهای تازه در صف می‌مانند تا آن نمونه تمام شود")
            return {"ok": False, "message": self.owner_error, "requeued": 0}
        self.owner_error = ""
        try:
            requeued = self.queue.recover_interrupted(self._policy)
        except Exception as exc:
            self._ownership.release()
            self.owner_error = f"بازیابی صف شروع نشد: {exc}"
            return {"ok": False, "message": self.owner_error, "requeued": 0}
        self.last_recovery = {"policy": self._policy, "requeued": int(requeued or 0)}
        self._stop.clear()
        self._wake.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True,
                                        name="watch-queue-worker")
        self._thread.start()
        return {"ok": True, "message": "کارگر صف فعال شد.", "requeued": int(requeued or 0)}

    def stop(self, timeout=10.0):
        """توقف تمیز: کارِ در دست تمام می‌شود؛ فقط بعد از خروج، قفل آزاد می‌شود.

        اگر چاپ طولانی از timeout بیشتر شود، قفل پیش پا می‌ماند (با pid زندهٔ همین
        پروسه) تا کارگرِ دیگری بازیابیِ هم‌زمان نکند — یعنی هیچ‌وقت دو چاپ هم‌زمان.
        """
        self._stop.set()
        self._wake.set()
        thread, self._thread = self._thread, None
        exited = True
        if thread and thread.is_alive():
            thread.join(timeout)
            exited = not thread.is_alive()
        if exited:
            self._ownership.release()
        return exited

    def wake(self):
        """بیدارکردن کارگر بعد از enqueue (معطلِ idle_wait نماند)."""
        self._wake.set()

    # ------------------------------------------------------------ وضعیت
    def status_dict(self):
        try:
            counts = self.queue.counts()
        except Exception as exc:
            return {"error": str(exc), "owner": self._ownership.held,
                    "owner_error": self.owner_error}
        return {
            "pending": counts["pending"],
            "running": counts["running"],
            "uncertain": counts["uncertain"],
            "done": counts["done"],
            "failed": counts["failed"],
            "owner": self._ownership.held,
            "owner_error": self.owner_error,
            "policy": self._policy,
            "last_recovery": dict(self.last_recovery),
        }

    # ------------------------------------------------------------ اجرا
    def _loop(self):
        while not self._stop.is_set():
            try:
                job = self.queue.claim()
            except Exception:
                logger.debug("claim failed", exc_info=True)
                time.sleep(1.0)
                continue
            if job is None:
                self._wake.wait(self.idle_wait)
                self._wake.clear()
                continue
            try:
                self._handle(job)
            except Exception as exc:
                # هیچ خطایی نباید کارگر را بکُشد — کار به‌صورت failed دیده شود
                logger.debug("job handling failed", exc_info=True)
                try:
                    self.queue.finish(job["id"], job.get("claim_token"),
                                      "failed", f"خطای کارگر صف: {exc}")
                except Exception:
                    logger.debug("finish after crash failed", exc_info=True)

    def _stable_signature(self, path):
        """('stable', sig) | ('missing', '') | ('unstable', sig) — فایل کامل نوشته شده؟"""
        first = signature_of(path)
        if not first:
            return "missing", ""
        deadline = time.time() + self.verify_timeout
        while True:
            time.sleep(self.verify_interval)
            current = signature_of(path)
            if not current:
                return "missing", ""
            if current == first:
                return "stable", current
            if time.time() >= deadline:
                return "unstable", current
            first = current

    def _handle(self, job):
        path, sig = job["path"], job["signature"]
        token = job.get("claim_token")
        kind, current = self._stable_signature(path)
        if kind == "missing":
            self.queue.finish(job["id"], token, "failed",
                              "فایل بعد از ثبت در صف حذف یا ناپدید شد")
            return
        if kind == "unstable":
            # ۱.۶۶.۷۸: «در حال نوشتن» یک وضعیت گذرا است، نه شکست دائمی. برگه قفل
            # نمی‌شود و با کامل شدن فایل (امضای تازه) دوباره در صف می‌نشیند.
            self.queue.finish(job["id"], token, "failed",
                              "فایل گزارش هنوز کامل نوشته نشده است — با کامل شدن فایل، "
                              "خودکار دوباره بررسی می‌شود")
            return
        if current != sig:
            # تغییرِ بعد از ثبت: کار قدیمی تمام می‌شود، محتوای تازه دوباره صف می‌شود
            self.queue.finish(job["id"], token, "done",
                              "فایل بعد از ثبت تغییر کرد — با امضای تازه دوباره در صف رفت")
            self.queue.enqueue(job["watch_root"], path, current)
            self.wake()
            return
        state, detail = self._process(path)
        if state not in _FINISHED:
            state, detail = "failed", f"وضعیت ناشناخته از پردازش: {state}"
        self.queue.finish(job["id"], token, state, detail)
