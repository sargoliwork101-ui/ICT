#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اجرای همه تست‌های پرینتر با خروجی فارسی — بدون اینترنت و بدون پرینتر واقعی."""
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = ["test_parser.py", "test_templates.py", "test_storage.py",
         "test_default_templates.py", "test_datetime_text.py", "test_datetime_compact_formats.py", "test_packaging.py", "test_db_setup.py",
         "test_watcher.py", "test_app_core.py", "test_layout.py",
         "test_auth.py",
         "test_users_admin.py",
         "test_users_admin_window.py",
         "test_operators_panel.py",
         "test_login_window.py",
         "test_preview_server.py",
         "test_permissions.py", "test_fine_access.py", "test_db_module.py",
         "test_db_write_paths.py",
         "test_db_data_preservation.py", "test_db_api_contract.py",
         "test_db_crash_safety.py", "test_db_check_tool.py", "test_db_read_api_unchanged.py",
         "test_db_user_links.py", "test_db_printed_keys_pack.py", "test_db_stats_daily.py",
         "test_db_retention_forever.py",
         "test_users_save_persists.py",
         "test_users_password_merge.py",
         "test_dedup.py",
         "test_backup.py",
         "test_jalali.py",
         "test_offsets.py",
         "test_driver.py",
         "test_print_log.py",
         "test_paper_size.py",
         "test_open_folder.py",
         "test_devmode_pywin32.py",
         "test_windows_devmode_objects.py",
         "test_banner.py",
         "test_offset_clamp.py",
         "test_settings.py",
         "test_measure.py",
         "test_theme.py",
         "test_rtl.py",
         "test_theme_api.py",
         "test_ui_bridge.py",
         "test_main_bridge.py",
         "test_session_bridge.py",
         "test_watch_bridge.py",
         "test_history_bridge.py",
         "test_settings_bridge.py",
         "test_position_bridge.py",
         "test_print_shift.py",
         "test_label_elements.py",
         "test_label_style_propagation.py",
         "test_print_consistency_regression.py",
         "test_print_status.py",
         "test_print_readiness.py",
         "test_template_linked_elements.py",
         "test_driver_bridge.py",
         "test_logs_bridge.py",
         "test_desktop_api.py",
         "test_witness_store.py",
         "test_witness_match.py",
         "test_witness_bridge.py",
         "test_ui_look.py",
         "test_print_ui_cleanup.py",
         "test_witness_layout.py",
         "test_witness_designer.py",
         "test_live_preview_regressions.py",
         "test_help_and_position_status.py",
         "test_text_style.py",
         "test_result_labels.py",
         "test_guide_content.py",
         "test_recovery_token.py",
         "test_modern_tk.py",
         "test_gui_smoke.py",
         "test_hidden_about.py",
         "test_offline_delivery.py",
         "test_display_scale.py",
         "test_selected_font_ui.py",
         "test_watch_job_queue.py",
         "test_watch_queue_worker.py",
         "test_watch_queue_tk.py",
         "test_dup_auth.py",
         "test_dup_ui.py",
         "test_dup_conditions.py",
         "test_codes.py",
         "test_user_mgmt_rules.py",
         "test_missing_condition.py",
         "test_incomplete_report.py",
         "test_history_ui_summary.py",
         "test_settings_print_layout.py",
         "test_responsive_layout.py",
         "test_ui_assets_valid.py",
         "test_ui_dom_jsdom.py",
         "test_test_tooling_rule.py",
         "test_settings_backup_buttons.py",
         "test_ui_uniform_controls.py",
         "test_driver_forms.py",
         "test_guide_examples.py",
         "test_preview_fill.py",
         "test_version_badge.py",
         "test_position_axes.py",
         "test_applog.py",
         # ۱.۶۶.۱۴۰–۱۴۲: حالت سبک، نوار انتظار و مقاوم‌سازی پایش
         "test_lite_mode.py",
         "test_watch_resilience.py",
         "test_watch_latency.py"]

def main():
    failed = 0
    total = 0
    for t in TESTS:
        path = os.path.join(HERE, t)
        print(f"\n=== {t} ===")
        res = subprocess.run([sys.executable, "-m", "unittest", t.replace(".py", ""), "-v"],
                             cwd=HERE, capture_output=True, text=True)
        sys.stdout.write(res.stdout)
        sys.stderr.write(res.stderr)
        if res.returncode == 0:
            line = [l for l in res.stderr.splitlines() if l.startswith("Ran ")]
            if line:
                total += int(line[0].split()[1])
        else:
            failed += 1
            print(f"❌ {t} شکست خورد")
    if failed:
        print(f"\n❌ {failed} فایل تست شکست خورد (از {len(TESTS)})")
        return 1
    print(f"\n✅ همه تست‌ها پاس شدند ({total} تست)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
