#!/usr/bin/env node
/* -------------------------------------------------------------------
 * Project: ICT Printer
 * Module: تست واقعیِ DOM رابط (jsdom) — بدون مرورگر، بدون اینترنت
 * Version: 1.66.91
 * -------------------------------------------------------------------
 * app.js را داخل یک DOM واقعی اجرا می‌کند (حالت DEMO خودش) و رفتار را
 * می‌سنجد، نه متن را: ورود، رفتن به تاریخچه، رندر ردیف‌ها، خلاصهٔ ۵ کلمه‌ای،
 * تولتیپ، پنجرهٔ «توضیح رویداد» و نبودِ نام فایل در جدول.
 *
 * خروجی: JSONبا {ok, checks:[{name, ok, note}], errors} و کد خروج ۰/۱.
 * ------------------------------------------------------------------- */
"use strict";

const fs = require("fs");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

const UI_DIR = path.resolve(__dirname, "..", "..", "ui");
const checks = [];
function check(name, ok, note) {
  checks.push({ name, ok: !!ok, note: note === undefined ? "" : String(note) });
}

function readHtmlWithInlineScripts() {
  let html = fs.readFileSync(path.join(UI_DIR, "index.html"), "utf8");
  const appJs = fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8");
  const appCss = fs.readFileSync(path.join(UI_DIR, "style.css"), "utf8");
  html = html.replace('<script src="app.js"></script>',
                      "<script>\n" + appJs + "\n</script>");
  // ۱.۶۶.۹۱: استایل هم درون صفحه گذاشته می‌شود تا jsdom بتواند واقعاً آبشار CSS
  // (display/grid-template-columns/gap) را محاسبه کند — نه فقط کلاس‌ها را.
  html = html.replace('<link rel="stylesheet" href="style.css">',
                      "<style>\n" + appCss + "\n</style>");
  return html;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function main() {
  const virtualConsole = new VirtualConsole();
  const consoleErrors = [];
  virtualConsole.on("jsdomError", (error) => consoleErrors.push(String(error && error.message)));
  virtualConsole.on("error", (...args) => consoleErrors.push(args.join(" ")));

  const dom = new JSDOM(readHtmlWithInlineScripts(), {
    url: "http://localhost/index.html",
    runScripts: "dangerously",
    pretendToBeVisual: true,
    virtualConsole,
  });
  const { window } = dom;
  const { document } = window;
  await sleep(800);   // boot() در app.js با ۴۰۰ میلی‌ثانیه تأخیر اجرا می‌شود

  // ---- ۱) ورود (حالت DEMO هر نام کاربری/رمزی را می‌پذیرد) ----
  document.getElementById("login-user").value = "admin";
  document.getElementById("login-pass").value = "admin";
  document.getElementById("login-form").dispatchEvent(
    new window.Event("submit", { bubbles: true, cancelable: true }));
  await sleep(250);
  check("ورود انجام شد و برنامه باز شد", document.getElementById("app").hidden === false);

  // ---- ۲) رفتن به تاریخچه ----
  const historyTab = document.querySelector('[data-view="history"]');
  historyTab.click();
  await sleep(300);
  const rows = document.querySelectorAll("#hist-rows tr");
  check("جدول تاریخچه ردیف دارد", rows.length >= 2, rows.length + " ردیف");

  // ---- ۳) نام فایل هیچ‌جا در ردیف‌ها نیست ----
  const bodyText = Array.from(rows).map((tr) => tr.textContent).join(" | ");
  check("نام فایل در ردیف‌ها دیده نمی‌شود",
        !/Board\s*\d|\.txt/.test(bodyText), bodyText.slice(0, 120));

  // ---- ۴) سرستون «فایل» وجود ندارد ----
  const headers = Array.from(document.querySelectorAll("#hist-rows"))
    .map((node) => node.closest("table").querySelectorAll("thead th"));
  const headerTexts = headers.length ? Array.from(headers[0]).map((th) => th.textContent.trim()) : [];
  check("ستون «فایل» در سرستون‌ها نیست", headerTexts.length > 0 && !headerTexts.includes("فایل"),
        headerTexts.join("،"));

  // ---- ۵) توضیح رویداد: ۵ کلمه + تولتیپ ----
  const detailButtons = Array.from(document.querySelectorAll("#hist-rows .detail-short"));
  check("دکمهٔ خلاصهٔ توضیح رویداد ساخته شد", detailButtons.length >= 1,
        detailButtons.length + " دکمه");
  if (detailButtons.length) {
    const button = detailButtons[0];
    const words = button.textContent.replace("…", "").trim().split(/\s+/).filter(Boolean);
    check("خلاصه بیش از ۵ کلمه نیست", words.length <= 5, words.length + " کلمه: " + button.textContent);
    check("متن کامل در تولتیپ است", (button.title || "").length > button.textContent.length,
          button.title);

    // ---- ۶) کلیک ← پنجرهٔ کامل ----
    button.click();
    await sleep(60);
    const modal = document.getElementById("modal-event-detail");
    check("پنجرهٔ «توضیح رویداد» باز شد", modal.hidden === false);
    const text = document.getElementById("event-detail-text").textContent.trim();
    check("پنجره متن کامل را نشان می‌دهد", text === button.title.trim(), text);
    document.getElementById("btn-event-detail-ok").click();
    await sleep(60);
    check("پنجره با دکمهٔ بستن بسته شد", modal.hidden === true);
  }

  // ---- ۷) برچسب وضعیت چاپ بدون دایرهٔ رنگی ----
  const badges = Array.from(document.querySelectorAll("#hist-rows .print-status"))
    .map((node) => node.textContent.trim());
  check("برچسب وضعیت چاپ فقط متن است",
        badges.length >= 1 && badges.every((text) => /^(چاپ شد|چاپ نشد)$/.test(text)),
        badges.join(" | "));
  check("برچسب وضعیت چاپ کلاس رنگی دارد",
        document.querySelectorAll("#hist-rows .print-status.ok, #hist-rows .print-status.bad").length >= 1);

  // ---- ۸) تنظیمات ← چاپ و ابعاد: همهٔ ورودی‌ها در دسته‌ها هستند ----
  document.querySelector('[data-view="settings"]').click();
  await sleep(120);
  const printSub = document.querySelector('[data-sub="print"]');
  printSub.click();
  await sleep(80);
  const panel = document.getElementById("set-print");
  check("تب «چاپ و ابعاد» باز شد", panel.hidden === false);
  const groups = panel.querySelectorAll(".settings-group");
  check("صفحهٔ چاپ و ابعاد چهار دسته دارد", groups.length === 4, groups.length + " دسته");
  const inputs = Array.from(panel.querySelectorAll("input"));
  const allSized = inputs.every((input) =>
    input.closest(".unit-field") || input.classList.contains("num") || input.closest(".stepper"));
  check("همهٔ ورودی‌های عددی هم‌اندازه‌اند", allSized,
        inputs.map((i) => i.id).join("،"));

  // ---- ۹) تنظیمات ← پشتیبان: دو دسته ----
  document.querySelector('[data-sub="backup"]').click();
  await sleep(80);
  const backup = document.getElementById("set-backup");
  check("تب پشتیبان باز شد", backup.hidden === false);
  check("صفحهٔ پشتیبان دو دسته دارد",
        backup.querySelectorAll(".settings-group").length === 2);

  // ---- ۱۰) ۱.۶۶.۹۱: دو دکمهٔ پشتیبان دقیقاً نصفِ عرض، هم‌اندازه، با فاصله ----
  const row = backup.querySelector(".form-actions");
  const rowStyle = row ? window.getComputedStyle(row) : null;
  const rawCols = rowStyle ? rowStyle.gridTemplateColumns.replace(/\s+/g, " ").trim() : "";
  const repeated = rawCols.match(/repeat\((\d+),/);
  const trackCount = repeated ? parseInt(repeated[1], 10)
                              : rawCols.split(" ").filter(Boolean).length;
  check("ردیف دو دکمهٔ پشتیبان شبکه‌ای (grid) است",
        !!rowStyle && rowStyle.display === "grid", rowStyle ? rowStyle.display : "بدون ردیف");
  check("عرض دو دکمهٔ پشتیبان ۵۰/۵۰ است",
        trackCount === 2 && /1fr/.test(rawCols) && !/auto/.test(rawCols), rawCols);
  const rowButtons = row ? Array.from(row.children) : [];
  const sameWidth = rowButtons.length === 2 && rowButtons.every((btn) => {
    const style = window.getComputedStyle(btn);
    return style.width === "100%" && parseFloat(style.minWidth) === 0;
  });
  check("هر دو دکمهٔ پشتیبان تمام‌عرضِ خانهٔ خودشان‌اند (هم‌اندازه)",
        sameWidth, rowButtons.map((btn) => btn.id).join("،"));
  check("دکمه‌های پشتیبان به هم نمی‌چسبند",
        !!rowStyle && parseFloat(rowStyle.columnGap) >= 8,
        rowStyle ? rowStyle.columnGap : "");

  check("هیچ خطای جاوااسکریپت رخ نداد", consoleErrors.length === 0, consoleErrors.join(" / "));

  dom.window.close();
  const failed = checks.filter((item) => !item.ok);
  process.stdout.write(JSON.stringify({ ok: failed.length === 0, checks }, null, 1) + "\n");
  process.exit(failed.length === 0 ? 0 : 1);
}

main().catch((error) => {
  process.stdout.write(JSON.stringify(
    { ok: false, checks, errors: String(error && error.stack || error) }, null, 1) + "\n");
  process.exit(1);
});
