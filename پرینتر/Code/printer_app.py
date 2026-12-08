# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط گرافیکی (tkinter) — پایش پوشه، انتخاب پرینتر ویندوز، متن PASS/FAIL
# Version: 1.1.0
# -------------------------------------------------------------------

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import printing
import app_core
from watcher import FolderWatcher
from storage import PrintHistory


class PrinterApp:
    def __init__(self, root):
        self.root = root
        root.title(f"{config.APP_NAME} v{config.APP_VERSION}")
        root.geometry("860x640")
        root.minsize(720, 560)

        self.history = PrintHistory(config.DB_PATH)
        self.watcher = None
        self.watching = False
        self._print_lock = threading.Lock()
        # نسخه‌های سادهٔ متن/پرینتر برای استفاده از تردهای پس‌زمینه
        # (tkinter thread-safe نیست؛ هر ترد فقط همین رشته‌ها را می‌خواند)
        self._tmpl_pass = config.DEFAULT_PASS_TEMPLATE
        self._tmpl_fail = config.DEFAULT_FAIL_TEMPLATE
        self._printer_name = ""
        self._folder = ""


        self._build_ui()
        self._load_settings()
        self._refresh_stats()

    # ------------------------------------------------ UI --------------
    def _build_ui(self):
        pad = {"padx": 10, "pady": 4}

        # پوشهٔ گزارش‌ها
        frm_folder = tk.LabelFrame(self.root, text=" پوشهٔ گزارش‌های تست ")
        frm_folder.pack(fill="x", **pad)
        self.var_folder = tk.StringVar()
        tk.Entry(frm_folder, textvariable=self.var_folder).pack(side="right", fill="x",
                                                                expand=True, padx=6, pady=6)
        tk.Button(frm_folder, text="انتخاب پوشه…", command=self.choose_folder).pack(side="right",
                                                                                    padx=6, pady=6)

        # پرینتر
        frm_printer = tk.LabelFrame(self.root, text=" پرینتر ویندوز ")
        frm_printer.pack(fill="x", **pad)
        self.var_printer = tk.StringVar()
        self.cmb_printer = ttk.Combobox(frm_printer, textvariable=self.var_printer, state="readonly")
        self.cmb_printer.bind("<<ComboboxSelected>>", lambda e: self._sync_state_from_widgets())
        self.cmb_printer.pack(side="right", fill="x", expand=True, padx=6, pady=6)
        tk.Button(frm_printer, text="تازه‌سازی لیست", command=self.refresh_printers).pack(side="right",
                                                                                         padx=6, pady=6)
        tk.Button(frm_printer, text="چاپ آزمایشی", command=self.test_print).pack(side="right",
                                                                                  padx=6, pady=6)

        # متن‌های PASS / FAIL
        frm_texts = tk.Frame(self.root)
        frm_texts.pack(fill="both", expand=False, **pad)
        self.txt_pass = self._text_panel(frm_texts, "متن چاپ PASS (داخل کادر)", right=False)
        self.txt_fail = self._text_panel(frm_texts, "متن چاپ FAIL (بدون کادر)", right=True)

        tk.Label(self.root,
                 text="متغیرها: {serial}  {date}  {time}  {status}  {filename}  — در متن بنویسید تا در لحظهٔ چاپ جایگزین شوند",
                 fg="gray").pack(anchor="e", padx=14)

        # پایش
        frm_watch = tk.Frame(self.root)
        frm_watch.pack(fill="x", **pad)
        self.btn_watch = tk.Button(frm_watch, text="▶ شروع پایش پوشه", command=self.toggle_watch,
                                   bg="#0f766e", fg="white", font=("Tahoma", 12, "bold"))
        self.btn_watch.pack(side="right", padx=6, pady=6)
        tk.Button(frm_watch, text="پردازش فایل‌های موجود (چاپ‌نشده‌ها)",
                  command=self.process_existing).pack(side="right", padx=6, pady=6)

        self.var_status = tk.StringVar(value="آماده به‌کار — پایش متوقف است")
        tk.Label(self.root, textvariable=self.var_status, font=("Tahoma", 11, "bold"),
                 fg="#0f766e").pack(anchor="e", padx=14)

        # آمار و تاریخچه
        frm_stats = tk.Frame(self.root)
        frm_stats.pack(fill="x", **pad)
        self.var_stats = tk.StringVar(value="")
        tk.Label(frm_stats, textvariable=self.var_stats, fg="gray").pack(side="right", padx=6)
        tk.Button(frm_stats, text="تاریخچهٔ چاپ…", command=self.show_history).pack(side="right", padx=6)
        tk.Button(frm_stats, text="خروجی CSV تاریخچه", command=self.export_csv).pack(side="right", padx=6)

    def _text_panel(self, parent, title, right):
        frame = tk.LabelFrame(parent, text=" " + title + " ")
        frame.pack(side="right" if right else "left", fill="both", expand=True, padx=6)
        txt = tk.Text(frame, height=6, width=40, font=("Tahoma", 11))
        txt.pack(fill="both", expand=True, padx=6, pady=6)
        txt.bind("<KeyRelease>", lambda e: self._sync_state_from_widgets())
        return txt

    def _sync_state_from_widgets(self):
        # فقط روی ترد اصلی صدا زده می‌شود
        try:
            self._tmpl_pass = self.txt_pass.get("1.0", "end-1c")
            self._tmpl_fail = self.txt_fail.get("1.0", "end-1c")
            self._printer_name = self.var_printer.get().strip()
            self._folder = self.var_folder.get().strip()
        except tk.TclError:
            pass

    # ------------------------------------------------ تنظیمات ----------
    def _load_settings(self):
        self.var_folder.set(self.history.get_kv("folder", ""))
        saved_printer = self.history.get_kv("printer", "")
        self.refresh_printers(select=saved_printer)
        self.txt_pass.insert("1.0", self.history.get_kv("pass_template", config.DEFAULT_PASS_TEMPLATE))
        self.txt_fail.insert("1.0", self.history.get_kv("fail_template", config.DEFAULT_FAIL_TEMPLATE))
        self._sync_state_from_widgets()
        # ذخیرهٔ خودکار هنگام بستن برنامه
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _save_settings(self):
        self._sync_state_from_widgets()
        self.history.set_kv("folder", self.var_folder.get())
        self.history.set_kv("printer", self.var_printer.get())
        self.history.set_kv("pass_template", self.txt_pass.get("1.0", "end-1c"))
        self.history.set_kv("fail_template", self.txt_fail.get("1.0", "end-1c"))

    def on_close(self):
        self.stop_watch()
        try:
            self._save_settings()
        finally:
            self.root.destroy()

    # ------------------------------------------------ پرینتر ------------
    def refresh_printers(self, select=None):
        names = printing.list_windows_printers()
        default = printing.get_default_printer()
        if default and default not in names:
            names.append(default)
        self.cmb_printer["values"] = names
        chosen = select or self.var_printer.get() or default or (names[0] if names else "")
        if chosen in names:
            self.var_printer.set(chosen)
        elif names:
            self.var_printer.set(names[0])
        self._sync_state_from_widgets()

    def test_print(self):
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("چاپ آزمایشی", "پرینتری انتخاب نشده است.")
            return
        try:
            printing.print_label(printer, "ICT Printer\nچاپ آزمایشی موفق بود", box=True)
            messagebox.showinfo("چاپ آزمایشی", "دستور چاپ ارسال شد؛ کاغذ را بررسی کنید.")
        except Exception as exc:
            messagebox.showerror("چاپ آزمایشی", f"چاپ با خطا مواجه شد:\n{exc}")

    # ------------------------------------------------ پوشه و پایش ------
    def choose_folder(self):
        path = filedialog.askdirectory(title="انتخاب پوشهٔ گزارش‌های تست")
        if path:
            self.var_folder.set(path)
            self._save_settings()

    def toggle_watch(self):
        if self.watching:
            self.stop_watch()
        else:
            self.start_watch()

    def start_watch(self):
        folder = self.var_folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("پایش پوشه", "ابتدا پوشهٔ معتبر گزارش‌ها را انتخاب کنید.")
            return
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("پایش پوشه", "ابتدا پرینتر را انتخاب کنید.")
            return
        self._save_settings()
        self.watcher = FolderWatcher(folder, interval=config.WATCH_INTERVAL_SEC,
                                     stable_polls=config.STABLE_POLLS_BEFORE_READY,
                                     on_ready=self._on_new_file)
        self.watcher.mark_existing()   # فایل‌های قدیمی چاپ نشوند؛ فقط فایل‌های جدید بعد از شروع
        self.watcher.start()
        self.watching = True
        self.btn_watch.config(text="■ توقف پایش", bg="#991b1b")
        self._set_status(f"در حال پایش پوشه: {folder}", ok=True)

    def stop_watch(self):
        if self.watcher:
            self.watcher.stop()
        self.watching = False
        self.btn_watch.config(text="▶ شروع پایش پوشه", bg="#0f766e")
        self._set_status("پایش متوقف است", ok=None)

    def _on_new_file(self, path):
        printer = self._printer_name
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        with self._print_lock:
            result, parsed = app_core.process_report(
                path, self.history, printer, pass_tmpl, fail_tmpl)
        self.root.after(0, self._after_process, result, parsed)

    def _after_process(self, result, parsed):
        filename = (parsed or {}).get("filename", "")
        if result == "printed":
            self._set_status(f"چاپ شد: {filename}", ok=True)
        elif result == "duplicate":
            self._set_status(f"تکراری — چاپ نشد: {filename}", ok=None)
        elif result == "failed":
            self._set_status(f"چاپ ناموفق: {filename} — دوباره تلاش کنید", ok=False)
        elif result == "skipped_empty":
            self._set_status(f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}", ok=None)
        else:
            self._set_status(f"فایل خوانا نبود: {filename}", ok=False)
        self._refresh_stats()

    def process_existing(self):
        folder = self.var_folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("پردازش فایل‌های موجود", "پوشهٔ معتبر نیست.")
            return
        self._save_settings()
        printer = self.var_printer.get().strip()
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        if not printer:
            messagebox.showwarning("پردازش فایل‌های موجود", "پرینتری انتخاب نشده است.")
            return
        ok = messagebox.askyesno(
            "پردازش فایل‌های موجود",
            "فایل‌های PASS که قبلاً چاپ نشده‌اند چاپ می‌شوند؛ فایل‌های FAIL همیشه (هر بار) چاپ می‌شوند.\n"
            "متن چاپ خالی برای یک وضعیت یعنی آن فایل‌ها اصلاً چاپ نمی‌شوند.\nادامه می‌دهید؟")
        if not ok:
            return

        def work():
            counts = {"printed": 0, "duplicate": 0, "failed": 0, "error": 0, "skipped_empty": 0}
            for entry in sorted(os.listdir(folder)):
                if not entry.lower().endswith(".txt"):
                    continue
                result, _ = app_core.process_report(
                    os.path.join(folder, entry), self.history, printer,
                    pass_tmpl, fail_tmpl)
                counts[result] = counts.get(result, 0) + 1
            self.root.after(0, lambda: (
                self._set_status(f"پردازش پایان یافت — چاپ‌شده: {counts['printed']} | تکراری: {counts['duplicate']} | ناموفق: {counts['failed']} | خطا: {counts['error']} | متن خالی (رد‌شده): {counts['skipped_empty']}", ok=counts["failed"] == 0),
                self._refresh_stats()))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------ آمار و تاریخچه -----
    def _refresh_stats(self):
        s = self.history.stats()
        self.var_stats.set(f"چاپ‌شده تاکنون: {s['printed']}  |  ناموفق: {s['failed']}  |  تکراری ردشده: {s['duplicates']}")

    def _set_status(self, text, ok=None):
        self.var_status.set(text)

    def show_history(self):
        win = tk.Toplevel(self.root)
        win.title("تاریخچهٔ چاپ — نگهداری تا ابد")
        win.geometry("980x480")
        cols = ("created_at", "result", "status", "unique_id", "filename", "printer")
        headers = {"created_at": "زمان", "result": "نتیجه", "status": "وضعیت",
                   "unique_id": "شناسه", "filename": "فایل", "printer": "پرینتر"}
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for c in cols:
            tree.heading(c, text=headers[c])
            tree.column(c, width=150 if c in ("filename", "unique_id") else 110, anchor="center")
        tree.pack(fill="both", expand=True, padx=8, pady=8)

        search_var = tk.StringVar()

        def reload_tree():
            tree.delete(*tree.get_children())
            for r in self.history.history(search=search_var.get().strip()):
                tree.insert("", "end", values=(r["created_at"], r["result"], r["status"],
                                               r["unique_id"], r["filename"], r["printer"]))

        bar = tk.Frame(win)
        bar.pack(fill="x", padx=8, pady=(0, 8))
        tk.Label(bar, text="جستجو:").pack(side="right")
        tk.Entry(bar, textvariable=search_var).pack(side="right", fill="x", expand=True, padx=6)
        tk.Button(bar, text="نمایش", command=reload_tree).pack(side="right")
        reload_tree()

    def export_csv(self):
        path = filedialog.asksaveasfilename(title="خروجی CSV تاریخچه",
                                            defaultextension=".csv",
                                            initialfile=f"print_history_{datetime.now():%Y%m%d_%H%M%S}.csv")
        if path:
            self.history.export_csv(path)
            messagebox.showinfo("خروجی", f"تاریخچه در فایل زیر ذخیره شد:\n{path}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--version":
        print(f"{config.APP_NAME} v{config.APP_VERSION}")
        return
    root = tk.Tk()
    PrinterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
