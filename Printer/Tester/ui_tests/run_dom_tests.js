#!/usr/bin/env node
/* -------------------------------------------------------------------
 * Project: ICT Printer
 * Module: تست واقعیِ DOM رابط (jsdom) — بدون مرورگر، بدون اینترنت
 * Version: 1.66.98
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

  // ---- ۰) ۱.۶۶.۱۳۵: ورود با کد گوشی — پیش‌فرض خاموش، پس دکمه دیده نمی‌شود ----
  const tokenButton = document.getElementById("btn-token-login");
  const tokenPanel = document.getElementById("login-token");
  check("دکمهٔ «ورود با کد گوشی» با تنظیمِ پیش‌فرض (خاموش) پنهان است",
        !!tokenButton && tokenButton.hidden === true,
        tokenButton ? String(tokenButton.hidden) : "نبود");
  check("پنلِ کد گوشی در ابتدا بسته است و عناصر لازم را دارد",
        !!tokenPanel && tokenPanel.hidden === true
        && !!document.getElementById("token-challenge")
        && !!document.getElementById("token-code")
        && !!document.getElementById("btn-token-ok"));
  check("ورودیِ کد گوشی فقط ۴ رقم می‌پذیرد",
        document.getElementById("token-code").getAttribute("maxlength") === "4"
        && document.getElementById("token-code").getAttribute("inputmode") === "numeric");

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
  /* ۱.۶۶.۱۳۷: دستهٔ «ورود ادمین با کد گوشی» از این صفحه به تبِ جدا رفت (۵ → ۴) */
  check("صفحهٔ چاپ و ابعاد چهار دسته دارد", groups.length === 4, groups.length + " دسته");
  /* ۱.۶۶.۱۳۷: تبِ «ورود ادمین» در نوارِ تنظیمات، و کنترلش همان‌جا دیده می‌شود */
  const securityTab = document.querySelector('#set-tabs .subtab[data-sub="security"]');
  check("تبِ «ورود ادمین» در تنظیمات هست",
        !!securityTab && /ورود ادمین/.test(securityTab.textContent), securityTab ? "هست" : "نبود");
  if (securityTab) {
    securityTab.click();
    await sleep(80);
  }
  const security = document.getElementById("set-security");
  check("تبِ «ورود ادمین» باز می‌شود و بقیه بسته می‌شوند",
        !!security && security.hidden === false && document.getElementById("set-print").hidden === true);
  const tokenMode = document.getElementById("set-admin-token-mode");
  const visibleInSecurity = !!tokenMode && !!security && security.contains(tokenMode);
  check("انتخاب روش ورود ادمین داخل همین تب دیده می‌شود",
        visibleInSecurity && tokenMode.value === "off" && tokenMode.options.length === 3,
        tokenMode ? tokenMode.options.length + " گزینه: " + tokenMode.value : "نبود");
  const tokenHint = document.getElementById("admin-token-hint");
  check("راهنمای کد گوشی: ۶۰ ثانیه و قفل بعد از ۳ خطا نوشته شده",
        !!tokenHint && /۶۰ ثانیه/.test(tokenHint.textContent) && /۳ خطا/.test(tokenHint.textContent),
        tokenHint ? tokenHint.textContent.trim().slice(0, 40) : "نبود");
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

  // ---- ۱۱) ۱.۶۶.۹۲: یکسان‌سازی اندازه‌ها و ردیف دکمه‌های هم‌اندازه ----
  const app = document.getElementById("app");
  const heightsOf = (selector) => {
    const out = new Set();
    app.querySelectorAll(selector).forEach((el) => {
      const h = window.getComputedStyle(el).height;
      if (h !== "auto" && h !== "100%") out.add(h);
    });
    return out;
  };
  const buttonHeights = heightsOf(".btn, .btn-sm, .btn-icon, .subtab");
  check("همهٔ دکمه‌ها و تب‌ها یک ارتفاع دارند", buttonHeights.size === 1,
        [...buttonHeights].join("، "));
  const fieldHeights = heightsOf("input:not([type=checkbox]):not([type=radio]), select, .unit-field, .select-wrap");
  check("همهٔ کادرها و منوها یک ارتفاع دارند", fieldHeights.size === 1,
        [...fieldHeights].join("، "));
  const iconSizes = [...app.querySelectorAll(".btn-icon")].map((el) => {
    const style = window.getComputedStyle(el);
    return style.width + "x" + style.height;
  });
  check("همهٔ آیکون‌دکمه‌ها مربع و هم‌اندازه‌اند",
        new Set(iconSizes).size === 1 && /^(\d+)pxx\1px$/.test(iconSizes[0]),
        [...new Set(iconSizes)].join("، "));

  // ردیف هم‌اندازه: یا ستون‌های خودکارِ مساوی (grid-auto-flow:column) یا
  // قالب صریحِ repeat(N, minmax(0,1fr)) — هر دو یعنی همهٔ دکمه‌ها یک‌اندازه.
  const equalRowInfo = (row) => {
    if (!row) return { ok: false, note: "ردیف نیست" };
    const style = window.getComputedStyle(row);
    if (style.display !== "grid") return { ok: false, note: "display=" + style.display };
    const raw = style.gridTemplateColumns.replace(/\s+/g, " ").trim();
    const repeated = raw.match(/^repeat\((\d+), minmax\(0px, 1fr\)\)$/);
    if (repeated) return { ok: true, count: parseInt(repeated[1], 10), note: raw };
    if (style.gridAutoFlow === "column" && /minmax\(0px, 1fr\)/.test(style.gridAutoColumns)) {
      return { ok: true, count: row.children.length, note: "auto-column" };
    }
    return { ok: false, note: raw || "بدون ستون" };
  };
  const isEqualRow = (row, count) => {
    const info = equalRowInfo(row);
    return info.ok && (count === undefined || info.count === count);
  };
  document.querySelector('[data-sub="db"]').click();
  await sleep(80);
  const dbPanel = document.getElementById("set-db");
  check("ردیف سه دکمهٔ دیتابیس هم‌اندازه است (هر کدام یک‌سوم)",
        isEqualRow(dbPanel.querySelector(".row-inline"), 3),
        JSON.stringify(equalRowInfo(dbPanel.querySelector(".row-inline"))));
  check("شش فیلد دیتابیس در شبکهٔ یکسان‌اند",
        dbPanel.querySelectorAll(".field-grid .field").length === dbPanel.querySelectorAll(".field").length
        && dbPanel.querySelectorAll(".field").length === 6);

  document.querySelector('[data-sub="driver"]').click();
  await sleep(80);
  const driverRow = document.querySelector("#set-driver .row-inline");
  check("ردیف سه دکمهٔ درایور هم‌اندازه است (هر کدام یک‌سوم)",
        isEqualRow(driverRow, 3), JSON.stringify(equalRowInfo(driverRow)));
  check("ردیف دکمه‌های درایور تمام‌عرض کارت است",
        !!driverRow && window.getComputedStyle(driverRow).width === "100%"
        && window.getComputedStyle(document.querySelector("#set-driver .panel-foot")).display === "block",
        driverRow ? window.getComputedStyle(driverRow).width : "—");

  document.querySelector('[data-sub="theme"]').click();
  await sleep(80);
  const zoomBox = document.querySelector("#set-theme .display-zoom-controls");
  check("بزرگ‌نمایی‌های «ظاهر برنامه» در شبکهٔ یکسان‌اند",
        !!zoomBox && window.getComputedStyle(zoomBox).display === "grid"
        && zoomBox.querySelectorAll(".field").length === 2,
        zoomBox ? window.getComputedStyle(zoomBox).display : "بدون جعبه");

  check("ردیف دکمه‌های کاربران و شاهد هم‌اندازه است",
        isEqualRow(document.querySelector("#view-users .form-actions"))
        && isEqualRow(document.querySelector("#view-witness .form-actions")));
  check("ردیف دکمه‌های پنجرهٔ پوشه هم‌اندازه است",
        isEqualRow(document.querySelector("#modal-folder .form-actions")));

  // ---- ۱۲) ۱.۶۶.۹۳: راهنما با مثال‌های واضح ----
  document.querySelector('[data-view="guide"]').click();
  await sleep(120);
  const exampleTab = document.querySelector('#guide-tabs [data-guide="examples"]');
  check("تب «مثال‌های کامل» در راهنما هست", !!exampleTab,
        exampleTab ? exampleTab.textContent.trim() : "پیدا نشد");
  if (exampleTab) {
    exampleTab.click();
    await sleep(80);
  }
  const examplePane = document.getElementById("guide-examples");
  const exampleItems = examplePane ? examplePane.querySelectorAll(".guide-list li") : [];
  check("بخش مثال‌ها باز می‌شود و بندهایش را نشان می‌دهد",
        !!examplePane && examplePane.hidden === false && exampleItems.length >= 12,
        exampleItems.length + " بند");
  check("متن مثال‌ها روی صفحه دیده می‌شود",
        exampleItems.length > 0 && exampleItems[0].textContent.indexOf("مثال") !== -1,
        exampleItems.length ? exampleItems[0].textContent.slice(0, 40) : "");

  // ---- ۱۳) ۱.۶۶.۹۶: سرصفحهٔ تاریخچه فقط آیکون + تولتیپ، و هیچ دکمه‌ای «…» ندارد ----
  document.querySelector('[data-view="history"]').click();
  await sleep(120);
  const histActions = document.querySelector("#view-history .page-actions");
  const histButtons = histActions ? Array.from(histActions.querySelectorAll("button")) : [];
  check("سه دکمهٔ سرصفحهٔ تاریخچه فقط آیکون‌اند",
        histButtons.length === 3 && histButtons.every((btn) =>
          btn.classList.contains("btn-icon") && btn.textContent.trim() === ""));
  check("متن دکمه‌های تاریخچه در تولتیپ (title) است",
        histButtons.length === 3 && histButtons.every((btn) => (btn.getAttribute("title") || "").length > 4
          && (btn.getAttribute("aria-label") || "").length > 3),
        histButtons.map((btn) => btn.getAttribute("title")).join(" | "));
  check("ردیف سرصفحه یک‌خطی است (تازه‌سازی زیر دکمه‌ها نمی‌افتد)",
        histButtons.length === 3 && histButtons[2].id === "btn-hist-refresh");

  // ---- ۱۴) ۱.۶۶.۹۹: شمارهٔ نسخه در گوشهٔ بالا-راست، زیر متن‌های عنوان برنامه ----
  const versionBadge = document.getElementById("app-version");
  check("شمارهٔ نسخه زیر متن‌های عنوان برنامه است",
        !!versionBadge && versionBadge.parentElement.classList.contains("brand-text")
        && versionBadge === versionBadge.parentElement.lastElementChild,
        versionBadge ? versionBadge.parentElement.className : "پیدا نشد");
  check("مقدار نسخه همان لحظهٔ ورود نوشته می‌شود",
        !!versionBadge && /^نسخه\s+\S+/.test(versionBadge.textContent.trim()),
        versionBadge ? versionBadge.textContent.trim() : "");
  check("نسخه در سرصفحهٔ تنظیمات و کنار دکمه‌ها نیست",
        document.getElementById("settings-version") === null
        && document.querySelectorAll("#view-settings .page-actions button").length === 1);
  check("نسخه روی همهٔ صفحه‌ها دیده می‌شود",
        !!versionBadge && !versionBadge.closest("[hidden]"));

  // ---- ۱۵) ۱.۶۶.۱۰۰: پنجرهٔ پیش‌نمایش = ۷۰٪ عرض پنجرهٔ برنامه (سقف ۵۶۰px برداشته شد) ----
  const posModal = document.querySelector("#modal-position .pos-modal");
  check("پنجرهٔ پیش‌نمایش دکمهٔ قاب مودال را دارد",
        !!posModal && posModal.classList.contains("modal-card"));
  // قاعده‌های سطح‌بالا (قواعد @media جدا می‌مانند تا با قاعدهٔ اصلی قاطی نشوند)
  const cssRules = [];
  for (const sheet of Array.from(document.styleSheets)) {
    for (const rule of Array.from(sheet.cssRules || [])) {
      if (!rule.selectorText) continue;
      cssRules.push(rule);
    }
  }
  const pick = (selector) => cssRules.filter((rule) => rule.selectorText === selector).pop();
  const posModalRule = pick("#modal-position .pos-modal");
  check("عرض پنجرهٔ پیش‌نمایش ۷۰٪ پنجرهٔ برنامه است",
        !!posModalRule && posModalRule.style.width === "70vw",
        posModalRule ? posModalRule.style.width : "قاعده پیدا نشد");
  check("سقف ۵۶۰ پیکسلی مودال روی پیش‌نمایش نمی‌ماند",
        !!posModalRule && posModalRule.style.maxWidth === "70vw",
        posModalRule ? posModalRule.style.maxWidth : "قاعده پیدا نشد");
  const canvasRule = pick(".pos-canvas");
  check("کادر پیش‌نمایش کشسان است و ارتفاع ثابت قبلی را ندارد",
        !!canvasRule && /1 1 auto/.test(canvasRule.style.flex || "")
        && canvasRule.style.minHeight !== "340px",
        canvasRule
          ? "flex=" + canvasRule.style.flex + " min-height=" + canvasRule.style.minHeight
          : "قاعده پیدا نشد: " + cssRules.filter((r) => /pos-canvas/.test(r.selectorText))
              .map((r) => r.selectorText).join(","));

  // ---- ۱۶) ۱.۶۶.۱۰۱: همهٔ گزینه‌ها در ستون چپ، دسته‌بندی‌شده، و پیش‌نمایش تمام‌قد ----
  const posBodyRule = pick("#modal-position .pos-body");
  check("پنجرهٔ پیش‌نمایش دو ستون دارد و پیش‌نمایش تمام‌قد است",
        !!posBodyRule && /canvas/.test(posBodyRule.style.gridTemplateAreas || ""),
        posBodyRule ? posBodyRule.style.gridTemplateAreas : "قاعده پیدا نشد");
  const posSideRule = pick("#modal-position .pos-side");
  check("ستون چپ گزینه‌ها قاعدهٔ چیدمان خودش را دارد",
        !!posSideRule && posSideRule.style.gridArea === "side",
        posSideRule ? posSideRule.style.gridArea : "قاعده پیدا نشد");
  const posSide = document.querySelector("#modal-position .pos-side");
  const controlsInSide = ["#pos-font", "#pos-copies", "#style-pos", "#pos-designer",
                          "#pos-readout", "#btn-pos-save", "#btn-pos-close"];
  check("همهٔ گزینه‌ها (فونت، تعداد، سبک متن، جایگاه، چیدمان) در ستون چپ‌اند",
        !!posSide && controlsInSide.every((sel) => !!posSide.querySelector(sel)),
        posSide ? controlsInSide.filter((sel) => !posSide.querySelector(sel)).join(", ") : "ستون پیدا نشد");
  check("هیچ گزینه‌ای در سرصفحهٔ پنجره نمانده است",
        document.querySelectorAll(
          "#modal-position .card-head .field, #modal-position .card-head .style-group, " +
          "#modal-position .card-head input").length === 0);
  const posGroups = posSide ? Array.from(posSide.querySelectorAll(".pos-group")) : [];
  const posTitles = posSide ? Array.from(posSide.querySelectorAll(".pos-group-title")) : [];
  check("گزینه‌ها در گروه‌های عنوان‌دار دسته‌بندی شده‌اند",
        posGroups.length >= 3 && posTitles.length === posGroups.length,
        "گروه‌ها: " + posGroups.length + " / عنوان‌ها: " + posTitles.length);
  check("هیچ توضیح یا پاراگراف اضافه‌ای در پنجرهٔ پیش‌نمایش نیست",
        !document.getElementById("pos-note")
        && !document.querySelector("#modal-position .pos-hint")
        && document.querySelectorAll("#modal-position .pos-body > p").length === 0);
  const pairsRule = pick(".pos-group-grid");
  check("کادرهای «اندازه و تعداد» دو ستونِ مساوی دارند",
        !!pairsRule && /repeat\(2,\s*minmax\(0(px)?,\s*1fr\)\)/.test(pairsRule.style.gridTemplateColumns || ""),
        pairsRule ? pairsRule.style.gridTemplateColumns : "قاعده پیدا نشد");
  const styleRule = pick(".pos-group .style-group");
  check("چهار کلید سبک متن یک ردیفِ مساوی‌اند",
        !!styleRule && /repeat\(4/.test(styleRule.style.gridTemplateColumns || ""),
        styleRule ? styleRule.style.gridTemplateColumns : "قاعده پیدا نشد");
  const sideTitles = Array.from(document.querySelectorAll("#modal-position .pos-side .pos-group-title"))
    .map((node) => node.textContent.trim());
  check("عنوان گروه‌ها به‌ترتیب «اندازه و تعداد»، «جایگاه فعلی»، «چیدمان» است",
        sideTitles.slice(0, 2).join(" | ") === "اندازه و تعداد | جایگاه فعلی"
        && sideTitles.length >= 3,
        sideTitles.join(" | "));
  const targetChip = document.getElementById("pos-target");
  check("نشانِ کادر (PASS/FAIL) گوشهٔ بالا-چپِ پنجره است",
        !!targetChip && !!targetChip.closest(".pos-head-tools")
        && targetChip.closest(".pos-head-tools").lastElementChild.id === "btn-pos-x");
  check("خطِ «بازهٔ پیشنهادی» از پنجره حذف شده است",
        !document.getElementById("pos-room"));
  const sideActions = document.querySelector("#modal-position .pos-side .pos-actions");
  check("چهار دکمهٔ عملیات در ستون چپ و در دو ردیف‌اند",
        !!sideActions && sideActions.querySelectorAll("button").length === 4);
  const sideActionsRule = pick(".pos-side .pos-actions");
  check("ردیف دکمه‌ها دو ستونِ مساوی است",
        !!sideActionsRule && /repeat\(2,\s*minmax\(0(px)?,\s*1fr\)\)/.test(sideActionsRule.style.gridTemplateColumns || ""),
        sideActionsRule ? sideActionsRule.style.gridTemplateColumns : "قاعده پیدا نشد");
  check("ویرایشگر المان کادرهای X و Y دارد",
        !!document.getElementById("el-x") && !!document.getElementById("el-y")
        && document.getElementById("el-x").type === "number"
        && document.getElementById("el-y").type === "number");
  check("کادرهای X/Y داخل ویرایشگر المان در ستون چپ‌اند",
        !!posSide && !!posSide.querySelector("#el-x") && !!posSide.querySelector("#el-y"));
  check("کادر پیش‌نمایش هنوز مرحلهٔ خودش را دارد",
        !!document.getElementById("pos-canvas") && !!document.getElementById("pos-stage")
        && !document.getElementById("pos-canvas").closest(".pos-side"));

  // ---- ۱۷) ۱.۶۶.۱۰۵: خواندن جایگاه «راست‌به‌چپ» و بدون قاطی‌شدن عدد و برچسب ----
  dom.window.eval(`
    POS.data = { ok: true, kind: 'pass', render_mode: 'text', offset: [0, 0], print_shift: [0, 0],
      elements: [{ id: 'probe', type: 'text', x_mm: -5.49, y_mm: 0.13, text: 'a', rotation: 0 }] };
    POS.elements = POS.data.elements; POS.selectedEl = 'probe'; POS.groupMode = true;
    updateReadout();
  `);
  const readoutText = document.getElementById("pos-readout").textContent;
  check("برچسب «مرجع گروه» اولِ خط می‌آید (راست‌به‌چپ)",
        readoutText.startsWith("مرجع گروه:"), readoutText);
  check("بخش عددی X/Y داخل ایزولهٔ LTR بسته شده است",
        readoutText.indexOf("\u2066X = ") > 0 && readoutText.endsWith("mm\u2069"),
        readoutText);
  const readoutRule = pick(".pos-readout");
  check("خواندن جایگاه راست‌به‌چپ نمایش داده می‌شود",
        !!readoutRule && readoutRule.style.direction === "rtl"
        && readoutRule.style.unicodeBidi === "plaintext",
        readoutRule ? "direction=" + readoutRule.style.direction + " bidi=" + readoutRule.style.unicodeBidi : "قاعده پیدا نشد");
  dom.window.eval(`
    POS.data.elements = []; POS.elements = []; POS.selectedEl = ''; POS.x = 1.5; POS.y = -2;
    updateReadout();
  `);
  const plainReadout = document.getElementById("pos-readout").textContent;
  check("بدون المان هم ترتیب «X بعد Y» به‌هم نمی‌ریزد",
        plainReadout.indexOf("\u2066X = +1.50 mm") === 0 && plainReadout.endsWith("Y = -2.00 mm\u2069"),
        plainReadout);

  // ---- ۱.۶۶.۱۱۶) پنجرهٔ «پروندهٔ کاربر» ۷۰٪ عرض کل تصویر ----
  // خواستهٔ صاحب پروژه: «عرض این صفحه پروندهٔ هر کاربر رو بزرگ‌تر کن، باید ۷۰
  // درصد عرض کل تصویر بشه». این‌جا آبشار واقعیِ CSS سنجیده می‌شود (نه متن):
  // قاعدهٔ برندهٔ `width`/`max-width` همین کارت باید ۷۰vw باشد و قاعدهٔ عمومیِ
  // پایین‌ترِ فایل (که عرضِ مودال‌ها را به ۵۶۰ پیکسل می‌بُرد) نباید ببرد.
  const profileCard = document.querySelector("#modal-profile .profile-card");
  const profileStyle = profileCard ? window.getComputedStyle(profileCard) : null;
  // jsdom مقدار vw را به پیکسل تبدیل می‌کند؛ پس با ۷۰٪ عرضِ پنجره مقایسه می‌شود.
  const wanted70 = Math.round(window.innerWidth * 0.7 * 10) / 10;
  const near = (value) => Math.abs(parseFloat(value) - wanted70) <= 1.5;
  check("پنجرهٔ پروندهٔ کاربر ۷۰٪ عرض تصویر است",
        !!profileStyle && near(profileStyle.width) && near(profileStyle.maxWidth),
        profileStyle
          ? "width=" + profileStyle.width + " max-width=" + profileStyle.maxWidth
            + " (باید ≈" + wanted70 + "px باشد)"
          : "کارتِ پرونده پیدا نشد");
  const uiCss = fs.readFileSync(path.join(UI_DIR, "style.css"), "utf8");
  check("پنجرهٔ پرونده در صفحهٔ باریک از پنجره بیرون نمی‌زند",
        /#modal-profile \.profile-card\{width:calc\(100vw - 16px\)/.test(uiCss),
        "قاعدهٔ صفحهٔ باریک پیدا نشد");

  // ---- ۱.۶۶.۱۱۸) «ذخیره» و «تغییر رمز» یکی شده‌اند ----
  // خواستهٔ صاحب پروژه: دکمهٔ جداگانهٔ «تغییر رمز» در صفحهٔ کاربران حذف شود و
  // رمز با همان «ذخیره» نوشته شود. این‌جا رفتار واقعی سنجیده می‌شود: پلِ
  // pywebview را جایگزین می‌کنیم، فرمِ کاربر را پر می‌کنیم، «ذخیره» را
  // می‌زنیم و می‌بینیم چه چیزی به پایتون فرستاده می‌شود.
  check("دکمهٔ جداگانهٔ «تغییر رمز» در صفحهٔ کاربران نیست",
        !document.getElementById("btn-password"),
        "btn-password حذف نشده است");
  const sent = [];
  window.pywebview = {
    api: new Proxy({}, {
      get: (_target, name) => (...args) => {
        sent.push({ method: String(name), args });
        if (String(name) === "list_users" || String(name) === "snapshot") {
          return Promise.resolve({ ok: true, users: [], roles: ["admin", "operator"],
            users_ready: true, message: "" });
        }
        return Promise.resolve({ ok: true, message: "ذخیره شد", users: [] });
      },
    }),
  };
  document.getElementById("tab-users")?.click?.();
  window.showView?.("users");
  await sleep(60);
  // ---- ۱.۶۶.۱۲۲) «رمز» و «تکرار رمز» روبروی هم ----
  // خواستهٔ صاحب پروژه: «توی تب کاربران رمز و تکرار رمز رو بزار روبروی هم باشه
  // کادر هاش». در RTL، فرزندِ اولِ هر ردیف سمتِ راست می‌نشیند؛ پس اگر این دو
  // کادر دو فرزندِ **پشت‌سرهم** و با اندیسِ زوج (شروعِ ردیف) در همان شبکهٔ
  // دوستونی باشند، قطعاً در یک ردیف و روبروی هم‌اند.
  const passField = document.getElementById("f-password").closest(".field");
  const confirmField = document.getElementById("f-confirm").closest(".field");
  const passGrid = passField && passField.parentElement;
  const gridStyle = passGrid ? window.getComputedStyle(passGrid) : null;
  const gridColumns = gridStyle ? gridStyle.gridTemplateColumns.split(" ").filter(Boolean) : [];
  const gridKids = passGrid ? [...passGrid.children] : [];
  const passIndex = gridKids.indexOf(passField);
  check("کادر «رمز» و «تکرار رمز» در یک ردیف و روبروی هم‌اند",
        Boolean(passField) && passGrid === (confirmField && confirmField.parentElement)
        && gridKids.indexOf(confirmField) === passIndex + 1 && passIndex >= 0
        && passIndex % 2 === 0 && gridColumns.length === 2,
        "index=" + passIndex + " · ستون‌ها=" + gridColumns.length);
  check("کادر «رمز» بلافاصله پس از نقش و پیش از «کد کاربر» است",
        gridKids.indexOf(passField) === 2
        && gridKids.indexOf(document.getElementById("f-code").closest(".field")) > passIndex + 1,
        "index=" + passIndex);

  // مسیرِ «ویرایش کاربرِ موجود» (همان چیزی که ادمین انجام می‌دهد)
  window.eval("STATE.selected = 'operator';");
  document.getElementById("f-username").value = "operator";
  document.getElementById("f-password").value = "New1234!";
  document.getElementById("f-confirm").value = "New1234!";
  document.getElementById("f-role").value = "operator";
  document.getElementById("btn-save").click();
  await sleep(160);
  const saveCall = sent.find((item) => item.method === "update_user" || item.method === "create_user");
  const payload = saveCall && saveCall.args && saveCall.args[0] ? saveCall.args[0] : {};
  check("«ذخیره» رمزِ تایپ‌شده را همراهِ تنظیمات می‌فرستد",
        Boolean(saveCall) && saveCall.method === "update_user"
        && payload.password === "New1234!" && payload.confirm === "New1234!",
        saveCall ? JSON.stringify({ method: saveCall.method, password: payload.password }) : "درخواستی فرستاده نشد");
  check("پس از ذخیرهٔ موفق، کادرهای رمز خالی می‌شوند",
        document.getElementById("f-password").value === ""
        && document.getElementById("f-confirm").value === "",
        "value=" + document.getElementById("f-password").value);

  // ---- ۱.۶۶.۱۱۹) ویرایشِ بعدی باید «ذخیره‌نشده» بماند ----
  // ریشهٔ گزارش «جایگاه را تنظیم می‌کنم ولی بعداً همان قدیمی می‌شود»: پرچم
  // `savedNow` پس از یک‌بار «ثبت جایگاه» روشن می‌ماند و ویرایش‌های بعدیِ همان
  // نشست «ذخیره‌شده» حساب می‌شدند؛ پس هنگام بستن هم هشداری نمی‌آمد و آخرین
  // تغییر هرگز به پایتون نمی‌رسید. این‌جا رفتار واقعی سنجیده می‌شود.
  const previewPayload = { ok: true, kind: "witness", label: "برگهٔ شاهد 123111",
    offset: [0, 0], print_shift: [0, 0], room: [[-10, 10], [-10, 10], [-10, 10], [-10, 10]],
    lines: [], render_mode: "text", code_svg: "", code_warn: "", elements: [],
    font_mm: 3.2, font_px: 32, style: "", style_flags: {}, style_css: {}, style_text: "ساده",
    line_step_mm: 4, off_page: false, paper_w_mm: 40, paper_h_mm: 20,
    canvas_w_mm: 60, canvas_h_mm: 40, page_w_mm: 40, page_h_mm: 20,
    dev_w: 320, dev_h: 160, using_driver_area: false, physical: null };
  const posCalls = [];
  window.pywebview = {
    api: new Proxy({}, {
      get: (_target, name) => (...args) => {
        const method = String(name);
        posCalls.push(method);
        if (method === "position_preview") return Promise.resolve(Object.assign({}, previewPayload));
        if (method === "position_commit") {
          return Promise.resolve(Object.assign({}, previewPayload, {
            offset: [Number(args[1]) || 0, Number(args[2]) || 0],
            saved: true, message: "جایگاه ثبت شد." }));
        }
        if (method === "position_save_elements") {
          return Promise.resolve({ ok: true, message: "چیدمان ذخیره شد." });
        }
        if (method === "position_preview_elements") {
          return Promise.resolve({ ok: true, elements: [] });
        }
        return Promise.resolve({ ok: true, message: "" });
      },
    }),
  };
  window.eval("WITNESS.rows = [{ id: 7, code: '123111', title: 'نمونه', template: '{serial}',"
    + " render_mode: 'text', copies: 1, offset_x_mm: '0', offset_y_mm: '0', elements: '' }];"
    + " WITNESS.selected = witnessKey(WITNESS.rows[0]);");
  await window.eval("openPosition('witness')");
  await sleep(120);
  check("پنجرهٔ «پیش‌نمایش و جایگاه» برای کد شاهد باز شد",
        document.getElementById("modal-position").hidden === false,
        "hidden=" + document.getElementById("modal-position").hidden);
  await window.eval("commitPosition().catch(() => {})");
  await sleep(80);
  check("«ثبت جایگاه» جایگاه را به پایتون می‌فرستد",
        posCalls.includes("position_commit"), posCalls.join(","));
  check("پس از ثبتِ موفق، وضعیت «ذخیره‌شده» است",
        window.eval("POS.savedNow") === true, String(window.eval("POS.savedNow")));
  window.eval("POS.x = 3.5; rememberPositionEdit();");
  check("ویرایشِ بعد از ثبت دوباره «ذخیره‌نشده» حساب می‌شود",
        window.eval("POS.savedNow") === false, String(window.eval("POS.savedNow")));
  window.eval("(() => { const original = toast; window.__posToasts = [];"
    + " window.toast = (m, k) => { window.__posToasts.push(String(m)); return original(m, k); }; })()");
  window.eval("closePosition()");
  await sleep(60);
  check("بستنِ پنجره با تغییرِ ثبت‌نشده هشدار می‌دهد",
        window.eval("window.__posToasts.join(' | ')").includes("ثبت نشد"),
        window.eval("window.__posToasts.join(' | ')"));

  // ---- ۲۰) ۱.۶۶.۱۳۸: تبِ «ورود ادمین» فقط برای حساب ادمین ----
  const adminTokenTab = document.querySelector('#set-tabs .subtab[data-sub="security"]');
  check("تبِ «ورود ادمین» نشانهٔ «فقط ادمین» دارد",
        !!adminTokenTab && adminTokenTab.dataset.role === "admin",
        adminTokenTab ? String(adminTokenTab.dataset.role) : "نبود");
  check("در نشستِ ادمین تبِ «ورود ادمین» دیده می‌شود",
        !!adminTokenTab && adminTokenTab.hidden === false);

  // همان صفحه با کاربرِ غیرادمین (operator) از نو بالا می‌آید
  const opDom = new JSDOM(readHtmlWithInlineScripts(), {
    url: "http://localhost/index.html",
    runScripts: "dangerously",
    pretendToBeVisual: true,
    virtualConsole,
  });
  const opWindow = opDom.window;
  const opDoc = opWindow.document;
  await sleep(800);
  opDoc.getElementById("login-user").value = "operator";
  opDoc.getElementById("login-pass").value = "operator";
  opDoc.getElementById("login-form").dispatchEvent(
    new opWindow.Event("submit", { bubbles: true, cancelable: true }));
  await sleep(250);
  opDoc.querySelector('[data-view="settings"]').click();
  await sleep(150);
  const opTab = opDoc.querySelector('#set-tabs .subtab[data-sub="security"]');
  check("کاربرِ غیرادمین تبِ «ورود ادمین» را نمی‌بیند",
        !!opTab && opTab.hidden === true, opTab ? "hidden=" + opTab.hidden : "نبود");
  if (opTab) opTab.click();
  await sleep(80);
  check("کاربرِ غیرادمین با کلیکِ برنامه‌ای هم پنلِ کد ورود را باز نمی‌کند",
        opDoc.getElementById("set-security").hidden === true
        && opDoc.getElementById("set-theme").hidden === false);
  opDom.window.close();

  // ---- ۲۱) ۱.۶۶.۱۴۰: حالت سبک، پایشِ باهوش و تاریخچهٔ تدریجی ----
  const liteSelect = document.getElementById("set-ui-lite");
  check("در «ظاهر برنامه» گزینهٔ «حالت سبک» با سه حالت هست",
        !!liteSelect && liteSelect.options.length === 3,
        liteSelect ? String(liteSelect.options.length) : "نبود");
  window.eval("applyLite('on')");
  check("حالت سبک کلاس lite را روی <html> می‌گذارد",
        document.documentElement.classList.contains("lite"));
  window.eval("applyLite('off')");
  check("خاموش‌کردن حالت سبک کلاس را برمی‌دارد",
        !document.documentElement.classList.contains("lite"));

  check("نمای دیگر فقط رندر را سبک می‌کند (نه قطعِ پایش)",
        /function watchHiddenOrOtherView\(\) \{\s*return document\.hidden \|\| currentView !== 'print';/.test(
          fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8")));

  // تاریخچهٔ ساختگیِ ۴۰۰ ردیفی: فقط ۱۵۰ تا ساخته می‌شود و بقیه با «نمایش بیشتر»
  const fakeRows = Array.from({ length: 400 }, (_, index) => ({
    created_at_text: "1405/09/28 10:" + String(index).padStart(2, "0"),
    test_date: "1405/09/28", test_time: "10:00", result: "pass", result_label: "PASS",
    status: "PASS", serial: "S-" + index, printed: 1, print_status: "printed",
  }));
  window.eval("renderHistory(" + JSON.stringify({ rows: fakeRows, stats: {} }) + ")");
  const histBody = document.getElementById("hist-rows");
  const firstDraw = histBody.querySelectorAll("tr:not(.hist-more-row)").length;
  check("تاریخچه اول فقط ۱۵۰ ردیف می‌سازد", firstDraw === 150, String(firstDraw));
  const moreButton = histBody.querySelector(".hist-more");
  check("دکمهٔ «نمایش بیشتر» با تعداد باقی‌مانده ساخته می‌شود",
        !!moreButton && /۲۵۰/.test(moreButton.textContent),
        moreButton ? moreButton.textContent : "نبود");
  if (moreButton) moreButton.click();
  const secondDraw = histBody.querySelectorAll("tr:not(.hist-more-row)").length;
  check("«نمایش بیشتر» بقیهٔ ردیف‌ها را اضافه می‌کند", secondDraw === 300, String(secondDraw));

  // ---- ۲۲) ۱.۶۶.۱۴۱: «لطفاً منتظر بمانید» برای کارِ پشت‌صحنه ----
  const busyNote = document.getElementById("busy-note");
  check("نوار «لطفاً منتظر بمانید…» در کارت پایش هست و در حالت عادی پنهان است",
        !!busyNote && busyNote.hidden === true && !!document.getElementById("busy-text"));
  window.eval("renderBusy({active:true, kind:'preparing', label:'در حال آماده‌سازی پوشهٔ گزارش‌ها — لطفاً منتظر بمانید…'})");
  check("کارِ پشت‌صحنه نوار انتظار را نشان می‌دهد",
        !!busyNote && busyNote.hidden === false
        && document.getElementById("busy-text").textContent.includes("لطفاً منتظر بمانید"),
        busyNote ? document.getElementById("busy-text").textContent : "نبود");
  window.eval("renderBusy({active:false, kind:'', label:''})");
  check("پایان کار، نوار انتظار را برمی‌دارد", !!busyNote && busyNote.hidden === true);
  window.eval("showWait('در حال چاپ — لطفاً منتظر بمانید…')");
  check("چاپ دستی هم نوار انتظار می‌گذارد",
        busyNote.hidden === false && document.getElementById("busy-text").textContent.includes("در حال چاپ"));
  window.eval("clearWait()");
  check("پس از پاسخ سرور نوار انتظار پاک می‌شود", busyNote.hidden === true);

  const normalInterval = window.eval("currentView = 'print'; watchIntervalMs()");
  const otherViewInterval = window.eval("currentView = 'history'; watchIntervalMs()");
  check("پایش در پس‌زمینه قطع نمی‌شود و کند هم نمی‌شود (همیشه ۲ ثانیه)",
        normalInterval === 2000 && otherViewInterval === 2000,
        normalInterval + " / " + otherViewInterval);
  window.eval("currentView = 'print'");

  // ---- ۲۳) ۱.۶۶.۱۴۲: «دو چاپ، بعد هنگ» — پایشِ بدون همپوشانی و اولویت نوار انتظار ----
  const appSource = fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8");
  check("پایش با setTimeout زنجیره‌ای است (درخواست‌ها روی هم تلنبار نمی‌شوند)",
        appSource.includes("watchTimer = setTimeout(tick, watchIntervalMs())")
        && !appSource.includes("setInterval(refreshWatch"));
  check("نوار انتظار اولویت سرور را رعایت می‌کند",
        appSource.includes("const server = BUSY.server && BUSY.server.active ? BUSY.server : null;"));
  window.eval("showWait('کارِ محلی')");
  window.eval("renderBusy({active:true, kind:'printing', label:'در حال چاپ (r1.txt) — ۱۲ ثانیه؛ لطفاً منتظر بمانید…'})");
  check("پیام چاپِ در جریان، نوار محلی را کنار می‌زند",
        busyNote.hidden === false
        && document.getElementById("busy-text").textContent.includes("در حال چاپ"),
        document.getElementById("busy-text").textContent);
  window.eval("renderBusy({active:false, kind:'', label:''})");
  check("پس از پایان چاپ، کارِ محلیِ در جریان دوباره دیده می‌شود",
        busyNote.hidden === false
        && document.getElementById("busy-text").textContent === "کارِ محلی");
  window.eval("clearWait()");
  check("پایان کارِ محلی، نوار را پاک می‌کند", busyNote.hidden === true);

  // ---- ۲۴) ۱.۶۶.۱۴۳: آمادگیِ فوری فایل + نمایش تأخیر ----
  window.eval("applyWatch({ok:true, watching:true, stats:{}, seq:9, events:[], latency_ms:180, busy:{active:false,kind:'',label:''}})",
    "x");
  const latencyEl = document.getElementById("watch-latency");
  check("تأخیر آخرین رویداد نمایش داده می‌شود",
        !!latencyEl && latencyEl.hidden === false && /ثانیه/.test(latencyEl.textContent),
        latencyEl ? latencyEl.textContent : "نبود");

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
