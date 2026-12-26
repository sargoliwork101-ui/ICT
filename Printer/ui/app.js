/* -------------------------------------------------------------------
   ICT Printer — منطق رابط (فقط نمایش؛ هیچ منطق تجاری این‌جا بازنویسی نشده)
   داده‌ها از پل pywebview می‌آیند:  window.pywebview.api.<method>(...)
   بدون پل (حالت نمایش طراحی) با داده‌ی نمونه کار می‌کند تا ظاهر قابل بررسی باشد.
   ------------------------------------------------------------------- */
'use strict';

const $ = (id) => document.getElementById(id);
let DEMO = null;                                   // پل نمایشی (فقط وقتی pywebview نیست)
const API = () => (window.pywebview && window.pywebview.api) || DEMO;

/* ۱.۴۵.۰: «تنظیمات درایور» تب جدا نیست — زیرتبِ همان «تنظیمات» است */
const VIEWS = ['print', 'history', 'witness', 'settings', 'logs', 'users', 'guide'];
const SUBS = ['theme', 'security', 'print', 'text', 'backup', 'driver', 'db'];
const FA_DIGITS = '۰۱۲۳۴۵۶۷۸۹';
/* ۱.۴۵.۰: فضای‌نام SVG از خودِ اسپرایت خوانده می‌شود — فایل آفلاین می‌ماند (آزمون
   TestOffline هر نشانی اینترنتی در ui/ را رد می‌کند) */
const SVG_NS = (document.querySelector('symbol') || {}).namespaceURI
  || ['http', '://www.w3.org/2000/svg'].join('');

let SESSION = { authenticated: false, user: null, can: {}, version: '', app_name: '', db_path: '' };
/* ۱.۶۶.۱۳۵: وضعیت «ورود با کد ۴ رقمیِ گوشی» (پیش‌فرض خاموش) */
let TOKEN = { mode: 'off', enabled: false, key_found: false };
let TOKEN_TIMER = null;
let LAST_STATE = null;
let STATE = {
  users: [], visible: null,
  roles: [], roleLabels: {}, defaultsByRole: {}, defaults: [],
  permCatalog: [], dedupCatalog: [], dedupDefault: [],
  current: '', selected: null, query: '',
};
let PRINT = { printers: [], printer: '', folder: '', templates: { pass: '', fail: '' },
              fonts: { pass: '', fail: '' }, offsets: { pass: [0, 0], fail: [0, 0] },
              /* ۱.۴۵.۰: سبک متن هر کادر («bold,italic») — همان رشتهٔ text_style در پایتون */
              styles: { pass: '', fail: '' }, styleLabels: { pass: '', fail: '' },
              recursive: false,          /* ۱.۴۶.۰: زیرپوشه‌ها هم بررسی شوند؟ */
              variables: [], can: {}, user: {} };
/* ۱.۴۲.۴: تعداد رویدادهای نمایش از «⚙ تنظیمات» می‌آید (kv: watch_event_limit)؛
   پیش‌فرض ۱۵ — همان عددی که صاحب پروژه تأیید کرد. */
const WATCH_LIMIT_DEFAULT = 15;
/* ۱.۶۶.۱۴۲: آستانهٔ «کند» برای پایش — بیش از این، کاربر پیام انتظار می‌بیند */
const WATCH_SLOW_MS = 6000;

const WATCH_EVENTS_MAX = 500;      // همان سقف بافر سمت سرور — کش محلی برای تغییر سقف نمایش
let WATCH = { seq: 0, events: [], watching: false, limit: WATCH_LIMIT_DEFAULT, last: null };
/* ۱.۴۳.۰: پیش‌نمایش از منوی کنار برداشته شد و مودالِ هر کادر شد؛ target می‌گوید
   این پنجره برای کدام کادر/کد شاهد باز شده است. */
let POS = { kind: 'pass', data: null, saved: [0, 0], x: 0, y: 0, scale: 1, style: '',
            busy: false, pending: null, drag: null,
            target: { kind: 'pass', key: '', code: '', sampleId: null, template: null,
                      font: '' },
            savedNow: false };
let WITNESS = { rows: [], selected: '', variables: [], defaultTemplate: '',
                enabled: true, query: '',
                /* ۱.۴۵.۰: جایگاه برگهٔ انتخاب‌شده فقط خواندنی است؛ مقدارش این‌جاست
                   (از پنجرهٔ «پیش‌نمایش و جایگاه» ثبت می‌شود) */
                offset: [0, 0], style: '' };
let LOGS = { filters: [] };
let SETTINGS = null;
let PREVIEW_ZOOM = 100;
/* ۱.۴۶.۰: «تغییرات ذخیره نشده» — امضای فرم در لحظهٔ آخرین ذخیره/بارگذاری.
   null یعنی این بخش هنوز بارگذاری نشده؛ در آن حالت هشدار الکی نمی‌دهیم. */
const DIRTY = { settings: null, witness: null };
let unsavedResolver = null;
let currentView = 'print';
let toastTimer = null;
let watchTimer = null;
let watchLooping = false;      // ۱.۶۶.۱۴۲: حلقهٔ پایش با setTimeout (بدون همپوشانی)
let searchTimer = null;
let logTimer = null;
let hintTimer = null;
let booted = false;
let demoMode = false;

/* ------------------------------------------------------------ کمکی */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function fa(value) {
  return String(value === undefined || value === null ? '' : value).replace(/\d/g, (d) => FA_DIGITS[+d]);
}

function signed(value) {
  const num = Number(value) || 0;
  return (num >= 0 ? '+' : '') + num.toFixed(2);
}

function toast(text, kind) {
  const node = $('toast');
  node.textContent = text;
  node.className = 'toast ' + (kind || '');
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, 3200);
}

function say(text, kind) {
  $('status').textContent = text || '';
  const dot = $('status-dot');
  dot.className = 'status-dot' + (kind === 'ok' ? ' ok' : kind === 'err' ? ' err' : kind === 'idle' ? ' idle' : '');
}

function setError(id, text) {
  const node = $(id);
  node.textContent = text || '';
  node.hidden = !text;
}

/* ------------------------------------------------------------ داده */
async function call(method, ...args) {
  const api = API();
  if (!api || typeof api[method] !== 'function') {
    say('پل pywebview در دسترس نیست — این فقط نمایش طراحی است.', 'idle');
    return null;
  }
  try {
    const data = await api[method](...args);
    if (data && data.auth_required) {
      showLogin(LAST_STATE);
      return null;
    }
    return data;
  } catch (err) {
    toast('خطا: ' + (err && err.message ? err.message : err), 'err');
    return null;
  }
}

/* ------------------------------------------------------------ تأییدها */
/* به‌جای window.confirm (که با ظاهر و زبان سیستم می‌آید و دکمه‌هایش انگلیسی است)
   یک پنجرهٔ فارسی و هم‌ظاهر خود برنامه (۱.۴۲.۳). */
let confirmResolver = null;

function askConfirm(message, options) {
  const opts = options || {};
  $('confirm-title-text').textContent = opts.title || 'تأیید';
  $('confirm-message').textContent = message || '';
  $('btn-confirm-ok').textContent = opts.okLabel || 'تأیید';
  $('btn-confirm-cancel').textContent = opts.cancelLabel || 'انصراف';
  $('btn-confirm-ok').classList.toggle('btn-danger', Boolean(opts.danger));
  $('modal-confirm').hidden = false;
  try { $('btn-confirm-cancel').focus(); } catch (err) { /* بی‌اهمیت */ }
  return new Promise((resolve) => { confirmResolver = resolve; });
}

function closeConfirm(result) {
  $('modal-confirm').hidden = true;
  const resolve = confirmResolver;
  confirmResolver = null;
  if (resolve) resolve(Boolean(result));
}

/* -------------------------------------------- ۱.۶۶.۳۸: چاپ تکراریِ تأییدشده */
/* درخواست صاحب پروژه — سناریو فقط برای لیبل تکراریِ PASS:
   ۱) «این لیبل تکراری است — می‌خواهید چاپش کنید؟»  با «بله» / «خیر»
   ۲) «بله» ← نام کاربری + رمز سرپرست + دلیل الزامی ← «تأیید و چاپ»
   ۳) بدون رمز یا «خیر» یا سهمیهٔ تمام ← هیچ چاپی در کار نیست
   (دروازهٔ سرور در `app_core` همین را الزامی می‌کند؛ اینجا فقط رابط است). */
let DUP = { ev: null, pending: [] };

function openDuplicate(ev) {
  DUP.ev = ev;
  $('dup-serial').textContent = ev.serial || '—';
  $('dup-step1').hidden = false;
  $('dup-step2').hidden = true;
  setError('dup-error', '');
  $('f-dup-pass').value = '';
  $('f-dup-reason').value = '';
  $('f-dup-user').value = (SESSION.user && SESSION.user.username) || '';
  $('modal-duplicate').hidden = false;
  $('btn-dup-print').disabled = false;
  $('btn-dup-print').textContent = 'تأیید و چاپ';
  call('set_duplicate_dialog_topmost', true);
  loadDupQuota();
  try { $('btn-dup-yes').focus(); } catch (err) { /* بی‌اهمیت */ }
}

/* ۱.۶۶.۴۱ (درخواست صاحب پروژه): کاربر باید بداند چند تأیید دیگر امروز دارد —
   باقی‌ماندهٔ سهمیه داخلِ خودِ پنجرهٔ تأیید نمایش داده می‌شود. */
function loadDupQuota() {
  const node = $('dup-quota');
  node.hidden = true;
  node.classList.remove('dup-quota--off');
  call('duplicate_quota').then((res) => {
    if (!res || !res.ok) return;
    node.hidden = false;
    if (!res.limit) {
      node.textContent = 'سهمیهٔ تأیید چاپ تکراری برای حساب شما فعال نیست (سهمیهٔ روزانه: ۰).';
      node.classList.add('dup-quota--off');
      return;
    }
    node.textContent = 'باقی‌ماندهٔ تأییدهای امروز: ' + fa(res.remaining) +
      ' از ' + fa(res.limit);
  }).catch(() => { node.hidden = true; });
}

/* پیامِ وسطِ صفحه برای ۱۰ ثانیه (درخواست صاحب پروژه: «وسط صفحه نشون دادنش»). */
let CENTER_NOTE_TIMER = null;
function showCenterNote(text, ms) {
  const node = $('center-note');
  node.textContent = text;
  node.hidden = false;
  if (CENTER_NOTE_TIMER) clearTimeout(CENTER_NOTE_TIMER);
  CENTER_NOTE_TIMER = setTimeout(() => { node.hidden = true; }, ms || 10000);
}

function queueDuplicate(ev) {
  /* درخواست صاحب پروژه (۱.۶۶.۴۰): «هر بار که تکراری میاد باید بپرسه» —
     هیچ حافظه‌ای جلوی پرسیدن را نمی‌گیرد؛ فقط تصمیم در لاگ ثبت می‌شود. */
  if (!$('modal-duplicate').hidden) { DUP.pending.push(ev); return; }
  openDuplicate(ev);
}

function closeDuplicate() {
  $('modal-duplicate').hidden = true;
  DUP.ev = null;
  const next = DUP.pending.shift();
  if (next) openDuplicate(next);
  else call('set_duplicate_dialog_topmost', false);
}

function handleDuplicateKeydown(event) {
  if ($('modal-duplicate').hidden) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    const ev = DUP.ev;
    closeDuplicate();
    markDuplicateDeclined(ev);
    toast('تکراری — رد شد؛ چاپی انجام نشد.', '');
    return;
  }
  if (event.key !== 'Enter') return;
  event.preventDefault();
  event.stopPropagation();
  if (!$('dup-step1').hidden) {
    // مرحلهٔ اول: Enter فقط به فرم تأیید سرپرست می‌رود؛ خودش چاپ نمی‌کند.
    $('btn-dup-yes').click();
  } else if (!$('dup-step2').hidden) {
    // مرحلهٔ دوم: Enter همان اعتبارسنجی رمز و دلیلِ دکمهٔ «تأیید و چاپ» را اجرا می‌کند.
    $('dup-step2').requestSubmit();
  }
}

/* ۱.۶۶.۴۰ (درخواست صاحب پروژه): بعد از «خیر» نوشتهٔ «نیاز به تأیید» نباید
   بماند — «رد شده» می‌شود و تصمیم در لاگِ رویدادهای حساب ثبت می‌شود. */
function markDuplicateDeclined(ev) {
  if (!ev) return;
  const target = WATCH.events.find((item) => item && item.id === ev.id);
  if (target) {
    target.result_label = 'تکراری — رد شده';
    target.message = 'تکراری — رد شده: ' + (target.filename || ev.filename || '');
    renderWatch(WATCH.last || {});
  }
  // ثبت در لاگِ سرور — شکستِ لاگ نباید نمایش را خراب کند (call خودش می‌گیرد)
  if (ev.path) call('duplicate_declined', ev.path);
}

async function confirmDuplicatePrint(event) {
  event.preventDefault();
  const ev = DUP.ev;
  if (!ev || !ev.path) {
    setError('dup-error', 'مسیر فایل در رویداد نیست — گزارش را دوباره در پوشهٔ گزارش‌ها بیندازید.');
    return;
  }
  const user = $('f-dup-user').value.trim();
  const pass = $('f-dup-pass').value;
  const reason = $('f-dup-reason').value.trim();
  if (!user || !pass) {
    setError('dup-error', 'نام کاربری و رمز سرپرست را کامل وارد کنید — بدون رمز چاپی انجام نمی‌شود.');
    return;
  }
  if (!reason) {
    setError('dup-error', 'دلیل چاپ تکراری الزامی است.');
    return;
  }
  setError('dup-error', '');
  $('btn-dup-print').disabled = true;
  const result = await call('duplicate_print', ev.path, user, pass, reason, ev.id);
  if (!result) { $('btn-dup-print').disabled = false; return; } // خطا/اتصال
  if (!result.ok) {
    setError('dup-error', result.message || 'چاپ انجام نشد.');
    $('btn-dup-print').disabled = false;
    if (result.attempts_used !== undefined && result.attempts_used !== null) {
      if (result.retry_allowed) {
        $('btn-dup-print').textContent = 'تلاش دوباره — فقط یک بار';
      } else if (result.attempts_used >= 2 || result.code === 'retry_limit') {
        $('btn-dup-print').disabled = true;
        $('btn-dup-print').textContent = 'تلاش دوباره مجاز نیست';
      }
    }
    return;
  }
  closeDuplicate();
  toast(result.message || 'تکراری چاپ شد.', 'ok');
  say(result.message || 'تکراری چاپ شد.', 'ok');
  // ۱.۶۶.۴۱: باقی‌ماندهٔ سهمیه ۱۰ ثانیه وسطِ صفحه — کاربر بداند چندتا دیگر دارد
  if (result.remaining !== undefined && result.remaining !== null) {
    showCenterNote('تأیید و چاپ انجام شد — باقی‌ماندهٔ تأییدهای امروز: ' +
      fa(result.remaining), 10000);
  }
}

/* ------------------------------------------------- ۱.۴۶.۰: ذخیره‌نشده‌ها */
/* چرا امضا و نه «listener روی هر input»؟ چون مقدار اولیهٔ فرم‌ها از دیتابیس
   می‌آید؛ با مقایسهٔ امضای فعلی با امضای لحظهٔ ذخیره، «تغییر واقعی» فهمیده
   می‌شود و صرفِ بارگذاری/رندر، فرم را «کثیف» نمی‌کند. */
function settingsSignature() {
  return JSON.stringify([
    $('set-font').value.trim(), $('set-test-text').value,
    $('set-default-pass').value, $('set-default-fail').value, $('set-default-witness').value,
    $('set-paper-w').value.trim(), $('set-paper-h').value.trim(),
    $('set-canvas-w').value.trim(), $('set-canvas-h').value.trim(),
    $('set-watch-limit').value.trim(), true,
    $('set-stats-period').value,
    SETTINGS ? SETTINGS.theme : '', $('set-ui-zoom').value, $('set-preview-zoom').value,
  ]);
}

function witnessSignature() {
  return JSON.stringify([
    $('wit-code').value, $('wit-title').value, $('wit-font').value.trim(),
    $('wit-barcode').value, $('wit-template').value, $('mode-witness').value,
    styleString(WITNESS.style), String(WITNESS.offset[0]), String(WITNESS.offset[1]),
    $('wit-print-pass').checked, $('wit-print-fail').checked,
  ]);
}

function printSignature() {
  return JSON.stringify([
    $('tpl-pass').value, $('tpl-fail').value,
    $('font-pass').value.trim(), $('font-fail').value.trim(),
    styleString(PRINT.styles.pass), styleString(PRINT.styles.fail),
    $('mode-pass') ? $('mode-pass').value : 'text',
    $('mode-fail') ? $('mode-fail').value : 'text',
  ]);
}

function markSaved(area) {
  if (area === 'settings') DIRTY.settings = settingsSignature();
  else if (area === 'witness') DIRTY.witness = witnessSignature();
  else if (area === 'print') DIRTY.print = printSignature();
}

function isDirty(area) {
  if (DIRTY[area] === null || DIRTY[area] === undefined) return false;
  const now = area === 'settings' ? settingsSignature()
    : (area === 'witness' ? witnessSignature() : printSignature());
  return DIRTY[area] !== now;
}

function askUnsaved(area) {
  const witness = area === 'witness';
  const printView = area === 'print';
  $('unsaved-title-text').textContent = 'تغییرات ذخیره نشده';
  $('unsaved-message').textContent = witness
    ? 'تغییرهایی که در «نمونه‌های شاهد» انجام داده‌اید ذخیره نشده است. '
      + 'اگر همین‌طور بروید، متن/فونت/بارکد یا نمونهٔ تازه از دست می‌رود.'
    : (printView
      ? 'تغییرهایی که در متن یا فونت کادرهای صفحهٔ «چاپ» انجام داده‌اید ذخیره نشده است. '
        + 'اگر همین‌طور بروید، تغییرات از دست می‌رود.'
      : 'تغییرهایی که در «تنظیمات» انجام داده‌اید ذخیره نشده است. '
        + 'اگر همین‌طور بروید، ابعاد، فونت، تعداد رویدادها یا تم از دست می‌رود.');
  $('unsaved-hint').textContent = 'برای نگه‌داشتن، «ذخیره و ادامه» را بزنید؛ برای ماندن در همین صفحه، «همین‌جا می‌مانم».';
  $('btn-unsaved-save').textContent = witness ? 'ذخیرهٔ نمونه و ادامه'
    : (printView ? 'ذخیرهٔ کادرها و ادامه' : 'ذخیرهٔ تنظیمات و ادامه');
  $('modal-unsaved').hidden = false;
  try { $('btn-unsaved-stay').focus(); } catch (err) { /* بی‌اهمیت */ }
  return new Promise((resolve) => { unsavedResolver = resolve; });
}

function closeUnsaved(answer) {
  $('modal-unsaved').hidden = true;
  const resolve = unsavedResolver;
  unsavedResolver = null;
  if (resolve) resolve(answer || 'stay');
}

/* خروج از بخش جاری: false یعنی «همین‌جا بمان» */
async function allowLeavingCurrent() {
  const area = currentView === 'settings' ? 'settings'
    : (currentView === 'witness' ? 'witness'
      : (currentView === 'print' ? 'print' : ''));
  if (!area || !isDirty(area)) return true;
  const answer = await askUnsaved(area);
  if (answer === 'stay') return false;
  if (answer === 'discard') { DIRTY[area] = null; return true; }
  const saved = area === 'settings'
    ? await saveSettings({ quiet: true })
    : (area === 'witness'
      ? await saveWitness(null, { quiet: true })
      : await saveTemplates());
  if (!saved) return false;             // ذخیره نشد ← در همان صفحه بمان
  DIRTY[area] = null;
  return true;
}

/* ------------------------------------------------------------ تم و نشست */
function applyTheme(css) {
  if (!css) return;
  const root = document.documentElement;
  Object.keys(css).forEach((name) => root.style.setProperty(name, css[name]));
}

/* ------------------------------------------------------- حالت سبک (۱.۶۶.۱۴۰)
   سیستم ضعیف = هستهٔ کم یا حافظهٔ کم؛ آن‌جا افکت‌های سنگین (بلور/سایه/انیمیشن)
   با کلاس `lite` روی <html> خاموش می‌شوند. رنگ و چیدمان دست نمی‌خورد. */
let LITE_ACTIVE = false;

function detectWeakDevice() {
  const cores = Number(navigator.hardwareConcurrency || 0);
  const memory = Number(navigator.deviceMemory || 0);
  const weak = (cores > 0 && cores <= 4) || (memory > 0 && memory <= 4);
  return weak;
}

function resolveLite(mode) {
  const value = String(mode || 'auto').toLowerCase();
  if (value === 'on') return true;
  if (value === 'off') return false;
  return detectWeakDevice();
}

function applyLite(mode) {
  LITE_ACTIVE = resolveLite(mode);
  document.documentElement.classList.toggle('lite', LITE_ACTIVE);
  if (watchTimer) startWatchPolling();          // فاصلهٔ تازه (۲ یا ۴ ثانیه)
  const hint = $('ui-lite-hint');
  if (hint) {
    hint.textContent = LITE_ACTIVE
      ? 'حالت سبک روشن است: سایه/بلور/انیمیشن‌ها کم شده‌اند تا برنامه روی سیستم ضعیف روان بماند.'
      : 'حالت سبک خاموش است (ظاهر کامل). روی سیستم ضعیف، «خودکار» روشنش می‌کند.';
  }
  return LITE_ACTIVE;
}

function applyPermissions() {
  const can = SESSION.can || {};
  const user = SESSION.user || {};
  const canBackup = Boolean(can.settings) && user.role === 'admin';
  // ۱.۶۶.۵۴: هر گرهٔ data-perm (تب‌ها و زیرتب‌ها) با مجوز خودش پنهان می‌شود
  document.querySelectorAll('[data-perm]').forEach((node) => {
    const perm = node.dataset.perm;
    let hidden = Boolean(perm) && !can[perm];
    // ۱.۴۲.۰: صفحهٔ «نمونه‌های شاهد» یک کلید کلی هم دارد (تنظیمات ← چاپ و ابعاد)
    if (node.dataset.view === 'witness' && SESSION.witness_enabled === false) hidden = true;
    node.hidden = hidden;
  });
  /* ۱.۶۶.۱۳۸: «ورود ادمین» فقط برای حساب ادمین دیده می‌شود */
  document.querySelectorAll('[data-role]').forEach((node) => {
    node.hidden = String(node.dataset.role || '') !== String(user.role || '');
  });
  document.querySelectorAll('[data-need]').forEach((node) => {
    const need = node.dataset.need;
    node.disabled = need === 'backup' ? !canBackup : !can[need];
  });
}

function renderMe() {
  const user = SESSION.user || {};
  $('me').textContent = user.username ? (user.code ? `${user.username} (${user.code})` : user.username) : '—';
  $('me-role').textContent = user.role_label || user.role || '';
}

/* ---------------------------------------------------------- ورود با کد گوشی
   ۱.۶۶.۱۳۵: پرینتر چالشِ ۴ رقمی می‌دهد → اپ گوشی پاسخ می‌دهد → پاسخ این‌جا زده
   می‌شود. تا وقتی در تنظیمات روشن نشود، دکمه‌اش هم دیده نمی‌شود. */
async function refreshTokenButton() {
  const api = API();
  const button = $('btn-token-login');
  if (!button) return;
  if (!api || typeof api.token_info !== 'function') { button.hidden = true; return; }
  try {
    const info = await api.token_info();
    TOKEN = (info && info.token) || { mode: 'off', enabled: false };
  } catch (e) {
    TOKEN = { mode: 'off', enabled: false };
  }
  button.hidden = !TOKEN.enabled;
}

function stopTokenTimer() {
  if (TOKEN_TIMER) { clearInterval(TOKEN_TIMER); TOKEN_TIMER = null; }
}

function startTokenTimer(seconds) {
  stopTokenTimer();
  let left = Number(seconds) || 60;
  const tick = () => {
    if (left <= 0) {
      stopTokenTimer();
      $('token-timer').textContent = 'کد منقضی شد — «کد تازه» را بزنید.';
      return;
    }
    $('token-timer').textContent = `اعتبار چالش: ${left} ثانیه`;
    left -= 1;
  };
  tick();
  TOKEN_TIMER = setInterval(tick, 1000);
}

function closeTokenPanel() {
  stopTokenTimer();
  if ($('login-token')) $('login-token').hidden = true;
  if ($('login-form')) $('login-form').hidden = false;
  if ($('token-code')) $('token-code').value = '';
  if ($('token-error')) $('token-error').hidden = true;
}

async function startTokenLogin(event) {
  if (event) event.preventDefault();
  const result = await call('token_challenge');
  if (!result) return;
  if (!result.ok) { setError('login-error', result.message || 'ورود با کد گوشی ممکن نشد.'); return; }
  setError('login-error', '');
  $('login-form').hidden = true;
  $('login-token').hidden = false;
  $('token-challenge').textContent = result.challenge;
  $('token-code').value = '';
  $('token-error').hidden = true;
  startTokenTimer(result.seconds);
  $('token-code').focus();
}

async function submitTokenLogin(event) {
  if (event) event.preventDefault();
  const code = $('token-code').value.trim();
  if (!/^[0-9\u06F0-\u06F9]{4}$/.test(code)) {
    $('token-error').textContent = 'کد باید ۴ رقم باشد.';
    $('token-error').hidden = false;
    return;
  }
  $('btn-token-ok').disabled = true;
  const result = await call('token_login', $('token-challenge').textContent, code);
  $('btn-token-ok').disabled = false;
  if (!result) return;
  if (!result.ok) {
    $('token-error').textContent = result.message || 'کد پذیرفته نشد.';
    $('token-error').hidden = false;
    $('token-code').value = '';
    $('token-code').focus();
    return;
  }
  closeTokenPanel();
  await enterApp(result.state);
  toast(result.message, 'ok');
}

function showLogin(state) {
  stopWatchPolling();
  SESSION = { authenticated: false, user: null, can: {}, version: '', app_name: '', db_path: '' };
  $('app').hidden = true;
  $('modal-password').hidden = true;
  $('login').hidden = false;
  if (state) {
    LAST_STATE = state;
    $('login-version').textContent = `${state.app_name || 'ICT Printer'} · v${state.version || ''}`;
    $('login-user').value = state.remembered || '';
  }
  $('login-pass').value = '';
  setError('login-error', '');
  closeTokenPanel();          /* ۱.۶۶.۱۳۵ */
  refreshTokenButton();
  if ($('login-user').value) $('login-pass').focus(); else $('login-user').focus();
}

function showApp(state) {
  SESSION = state;
  LAST_STATE = state;
  /* ۱.۶۶.۹۹: شمارهٔ نسخه همان لحظهٔ ورود در گوشهٔ بالا-راست نوشته می‌شود
     (قبلاً فقط با باز شدن صفحهٔ تنظیمات پر می‌شد). */
  const versionBadge = $('app-version');
  if (versionBadge) versionBadge.textContent = 'نسخه ' + (state.version || '—');
  /* هر ورود از صفر: رویدادهای نشست قبلی (یا نشستی که پشتیبانش بازگردانی شد) نمی‌مانند */
  WATCH = { seq: 0, events: [], watching: false, limit: WATCH_LIMIT_DEFAULT, last: null };
  /* ۱.۴۶.۰: با هر ورود، «ذخیره‌نشده»ها پاک می‌شوند (فرم‌ها دوباره پر می‌شوند) */
  DIRTY.settings = null;
  DIRTY.witness = null;
  $('login').hidden = true;
  $('app').hidden = false;
  applyPermissions();
  renderMe();
  showView('print');
  startWatchPolling();
  refreshWatch();          // ۱.۶۶.۱۴۱: وضعیت «لطفاً منتظر بمانید» همان لحظه بیاید
}

async function enterApp(state) {
  applyDisplayZoom(state.ui_zoom, state.preview_zoom);
  applyTheme(state.theme_css);
  applyLite(state.ui_lite);
  showApp(state);
  await loadPrint();
  await refreshWatch();
  const user = state.user || {};
  if (user.last_login_text) {
    say(`خوش آمدید ${user.username} — آخرین ورود شما: ${user.last_login_text}`, 'ok');
  } else {
    say(`خوش آمدید ${user.username} — این اولین ورود شماست.`, 'ok');
  }
}

async function submitLogin(event) {
  if (event) event.preventDefault();
  const username = $('login-user').value.trim();
  const password = $('login-pass').value;
  if (!username || !password) {
    setError('login-error', 'نام کاربری و رمز عبور را وارد کنید.');
    return;
  }
  $('btn-login').disabled = true;
  /* ۱.۶۶.۱۴۱: کاربر بداند باید منتظر بماند */
  const loginLabel = $('btn-login').textContent;
  $('btn-login').textContent = 'لطفاً منتظر بمانید…';
  const result = await call('login', username, password);
  $('btn-login').disabled = false;
  $('btn-login').textContent = loginLabel;
  if (!result) return;
  if (!result.ok) {
    setError('login-error', result.message || 'ورود ناموفق بود.');
    $('login-pass').value = '';
    $('login-pass').focus();
    return;
  }
  setError('login-error', '');
  await enterApp(result.state);
  toast(result.message, 'ok');
}

async function logout() {
  const data = await call('logout');
  if (!data || !data.ok) return;
  showLogin(data.state);
  toast(data.message, 'ok');
}

async function recoverAccess() {
  /* ۱.۵۰.۰ (امنیت): کاربران عادی نباید به بازنشانی رمز ادمین دسترسی داشته باشند.
     بازیابی رمز ادمین فقط با توکن امن (admin_recovery.token / Reset-Admin.bat) ممکن است. */
  const msg = 'برای بازیابی رمز عبور با مدیر سیستم (ادمین) تماس بگیرید.';
  say(msg, 'ok');
  toast(msg, 'ok');
}

/* ------------------------------------------------------------ تب‌ها */
async function showView(name) {
  if (!VIEWS.includes(name)) name = 'print';
  const tab = document.querySelector(`#tabs .tab[data-view="${name}"]`);
  if (!tab || tab.hidden) name = 'print';
  if (name === currentView) { switchView(name); return; }
  if (!(await allowLeavingCurrent())) return;   // ۱.۴۶.۰: تغییرات ذخیره نشده؟
  switchView(name);
}

function switchView(name) {
  currentView = name;
  VIEWS.forEach((view) => { $('view-' + view).hidden = view !== name; });
  document.querySelectorAll('#tabs .tab').forEach((tab) => {
    tab.classList.toggle('active', tab.dataset.view === name);
  });
  $('toolbar-users').hidden = name !== 'users';
  $('count').hidden = name !== 'users';
  /* ۱.۶۶.۱۴۱: پایش هیچ‌وقت قطع نمی‌شود؛ فقط در نمای دیگر کندتر می‌شود.
     برگشت به «چاپ» ← همان لحظه یک‌بار کامل تازه می‌شود. */
  if (name === 'print') refreshWatch();
  else if (name === 'history') loadHistory();
  else if (name === 'witness') loadWitness();
  else if (name === 'settings') loadSettings();
  else if (name === 'logs') loadLogs();
  else if (name === 'users' && !STATE.users.length) load('');
  if (watchTimer) startWatchPolling();           // ۱.۶۶.۱۴۱: فاصلهٔ پایش با نما هماهنگ شود
}

/* ۱.۴۵.۰ (مورد ۴): راهنمای کامل — بخش‌های آن با همین دکمه‌ها عوض می‌شوند */
function showGuide(id) {
  const tabs = [...document.querySelectorAll('#guide-tabs .guide-tab')];
  if (!tabs.length) return;
  const wanted = tabs.some((tab) => tab.dataset.guide === id) ? id : tabs[0].dataset.guide;
  tabs.forEach((tab) => {
    const on = tab.dataset.guide === wanted;
    tab.classList.toggle('is-active', on);
    tab.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  document.querySelectorAll('#guide-body .guide-section').forEach((pane) => {
    pane.hidden = pane.dataset.guide !== wanted;
  });
  const body = $('guide-body');
  if (body && body.scrollIntoView) {
    try { body.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (err) { /* بی‌اهمیت */ }
  }
}

function showSub(name) {
  if (!SUBS.includes(name)) name = 'theme';
  /* ۱.۶۶.۱۳۸: تبِ «ورود ادمین» فقط برای ادمین — غیرادمین به «ظاهر برنامه» برمی‌گردد */
  if (name === 'security' && (!(SESSION.user) || SESSION.user.role !== 'admin')) name = 'theme';
  const subTab = document.querySelector(`#set-tabs .subtab[data-sub="${name}"]`);
  if (subTab && subTab.hidden) name = 'theme';   // ۱.۶۶.۵۴: بدون مجوز درایور → تب ظاهر
  document.querySelectorAll('#set-tabs .subtab').forEach((tab) => {
    tab.classList.toggle('active', tab.dataset.sub === name);
  });
  SUBS.forEach((sub) => {
    const pane = $('set-' + sub);
    if (pane) pane.hidden = sub !== name;
  });
  /* ۱.۴۵.۰: اطلاعات درایور تازه خوانده می‌شود (مثل تب قبلی) */
  if (name === 'driver') loadDriver();
  /* ۱.۶۶.۵۵: تب دیتابیس (محلی/سرور) */
  if (name === 'db') loadDb();
}

/* ============================================================ نمای چاپ */
function applyPrint(data, quiet) {
  if (!data) return;
  PRINT = {
    printers: data.printers || PRINT.printers,
    printer: data.printer || '',
    folder: data.folder || '',
    templates: data.templates || PRINT.templates,
    fonts: data.fonts || PRINT.fonts,
    styles: stylesPending ? PRINT.styles : (data.styles || PRINT.styles),
    render_modes: data.render_modes || PRINT.render_modes || { pass: 'text', fail: 'text' },
    copies: data.copies || PRINT.copies || { pass: 1, fail: 1 },
    recursive: data.recursive === undefined ? PRINT.recursive : Boolean(data.recursive),
    datetime_mode: data.datetime_mode || PRINT.datetime_mode,
    datetime_modes: data.datetime_modes || PRINT.datetime_modes,
    datetime_labels: data.datetime_labels || PRINT.datetime_labels,
    datetime_hints: data.datetime_hints || PRINT.datetime_hints,
    styleLabels: data.style_labels || PRINT.styleLabels,
    offsets: data.offsets || PRINT.offsets,
    position_references: data.position_references || PRINT.position_references || {},
    variables: data.variables || PRINT.variables,
    can: data.can || {},
    user: data.user || {},
  };
  renderPrint();
  if (data.message && !quiet) toast(data.message, data.ok ? 'ok' : 'err');
}

/* ---------- «مقدار آفست و سایز فونت هر کادر هم زیرش نوشته شود» (۱.۴۴.۰) ---------- */
function mmNumber(value) {
  const raw = latinDigits(value);
  const num = Number(raw);
  return Number.isFinite(num) ? num : 0;
}

function mmText(value) {
  const num = mmNumber(value);
  const sign = num > 0 ? '+' : (num < 0 ? '−' : '');
  return `${sign}${Math.abs(num).toFixed(2)}mm`;
}

/* ---------- ۱.۴۵.۰: سبک متن (ضخیم/مورب/زیرخط/خط‌خورده) ----------
   همان قالب رشته‌ای پایتون: «bold,italic» با ترتیب ثابت. هر جا آیکون هست،
   همین چهار کلید با data-style صدا زده می‌شوند. */
/* تا وقتی تغییر سبک در دیتابیس ننشسته، پاسخِ state نباید آیکون‌های تازه‌کلیک‌شده را
   برگرداند (باگِ پیدا‌شده در تست سرتاسری: چاپ تست، انتخاب کاربر را می‌پراند) */
let stylesPending = false;
const STYLE_KEYS = ['bold', 'italic', 'underline', 'strike'];
const STYLE_NAMES = { bold: 'ضخیم', italic: 'مورب', underline: 'زیرخط', strike: 'خط‌خورده' };

function styleFlags(value) {
  const flags = { bold: false, italic: false, underline: false, strike: false };
  if (!value) return flags;
  if (typeof value === 'object') {
    STYLE_KEYS.forEach((key) => { flags[key] = Boolean(value[key]); });
    return flags;
  }
  String(value).toLowerCase().split(/[\s,|+]+/).forEach((name) => {
    if (Object.prototype.hasOwnProperty.call(flags, name)) flags[name] = true;
  });
  return flags;
}

function styleString(value) {
  const flags = styleFlags(value);
  return STYLE_KEYS.filter((key) => flags[key]).join(',');
}

/* «ضخیم، زیرخط» یا «ساده» — همان واژه‌ها و همان جداکنندهٔ پایتون (text_style.label) */
function styleLabel(value) {
  const names = STYLE_KEYS.filter((key) => styleFlags(value)[key]).map((key) => STYLE_NAMES[key]);
  return names.length ? names.join('، ') : 'ساده';
}

function styleCss(value) {
  const flags = styleFlags(value);
  const deco = [flags.underline ? 'underline' : '', flags.strike ? 'line-through' : '']
    .filter(Boolean).join(' ');
  return 'font-weight:' + (flags.bold ? '700' : '400')
    + ';font-style:' + (flags.italic ? 'italic' : 'normal')
    + ';text-decoration:' + (deco || 'none');
}

/* منبعِ سبک هر بخش: قاعدهٔ چاپ، برگهٔ شاهد یا مودال پیش‌نمایش */
function styleGet(prefix) {
  if (prefix === 'pass' || prefix === 'fail') return (PRINT.styles && PRINT.styles[prefix]) || '';
  if (prefix === 'witness') return WITNESS.style || '';
  const selected = !POS.groupMode && selectedElement();
  return selected && selected.type === 'text' && selected.style_override ? selected.style : (POS.style || '');
}

function styleSet(prefix, value) {
  const clean = styleString(value);
  if (prefix === 'pass' || prefix === 'fail') {
    if (!PRINT.styles) PRINT.styles = { pass: '', fail: '' };
    PRINT.styles[prefix] = clean;
  } else if (prefix === 'witness') {
    WITNESS.style = clean;
  } else {
    const selected = !POS.groupMode && selectedElement();
    if (selected && selected.type !== 'text') return;
    rememberPositionEdit();
    if (selected && selected.type === 'text') {
      selected.style = clean;
      selected.style_override = true;
      POS.elementsEdited = true;
    } else {
      POS.style = clean;
      (POS.elements || []).forEach((item) => { if (item.type === 'text') item.style_override = false; });
      if (POS.elements && POS.elements.length) POS.elementsEdited = true;
    }
  }
  paintStyleButtons(prefix);
  if (prefix === 'witness') updateWitnessSummary();
  else if (prefix === 'pos') { if (POS.data) { renderPosition(POS.data); queuePreview(POS.x, POS.y); } }
  else { stylesPending = true; updatePanelSummaries(); queueTemplateSave(); }
}

function paintStyleButtons(prefix) {
  const flags = styleFlags(styleGet(prefix));
  document.querySelectorAll(`.style-btn[data-target="${prefix}"]`).forEach((btn) => {
    const on = Boolean(flags[btn.dataset.style]);
    btn.classList.toggle('on', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

/* ۱.۴۸.۰: «دوجا X و Y را می‌نویسی، یکی‌اش کن» — جایگاه فقط در خطِ «جایگاه: …»
   (کنار فونت) نوشته می‌شود و این خط فقط فونت و سبک را می‌گوید. */
function summaryText(font, style) {
  const size = String(font === undefined || font === null ? '' : font).trim();
  const fontText = size ? `${latinDigits(size)}px` : 'خودکار';
  return `فونت: ${fontText} · سبک: ${styleLabel(style)}`;
}

/* زیر هر کادر PASS/FAIL: آفست ثبت‌شده + فونتِ همین لحظهٔ همان کادر */
function updatePanelSummaries() {
  [['pass', 'sum-pass', 'font-pass'], ['fail', 'sum-fail', 'font-fail']]
    .forEach(([kind, sumId, fontId]) => {
      const node = $(sumId);
      if (!node) return;
      const fontInput = $(fontId);
      node.textContent = summaryText(fontInput ? fontInput.value : '', styleGet(kind));
    });
}

/* ---------- ۱.۴۸.۰: حالت تاریخ و ساعت ----------
   صاحب پروژه: «تاریخ و ساعتِ متن‌ها دو حالت داشته باشد: فونت وزیرمتن + شمسی،
   یا مثل الان.» — یک انتخاب، ذخیره در kv، اثر روی چاپ خودکار و چاپ تست. */
function renderDatetimeMode() {
  const mode = PRINT.datetime_mode || 'as_is';
  document.querySelectorAll('#dt-mode-seg .seg-btn').forEach((btn) => {
    const on = btn.dataset.dt === mode;
    btn.classList.toggle('is-on', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  const hint = $('dt-mode-hint');
  if (hint) hint.textContent = (PRINT.datetime_hints || {})[mode] || '';
}

async function setDatetimeMode(mode) {
  if (mode === (PRINT.datetime_mode || 'as_is')) return;
  const data = await call('set_datetime_mode', mode);
  if (!data) return;
  if (data.ok === false) {
    toast(data.message || 'ثبت حالت تاریخ و ساعت ممکن نشد.', 'err');
    say(data.message || 'ثبت حالت تاریخ و ساعت ممکن نشد.', 'err');
    return;
  }
  applyPrint(data);
  toast(data.message, 'ok');
  say(data.message, 'ok');
}

function variableGuideTopic(token) {
  const value = String(token || '').toLowerCase();
  if (value.startsWith('qr{')) return 'qr';
  if (value.startsWith('barcode{') || value.startsWith('bc{')) return 'barcode';
  if (value.startsWith('r{')) return 'rotation';
  if (/^\{(?:serial|barcode)[: ,]/.test(value)) return 'slice';
  if (/^\{(?:date|time)/.test(value)) return 'date';
  if (/^\{user/.test(value)) return 'user';
  return 'basic';
}

async function openGuideSection(sectionId, token) {
  await showView('guide');
  if (currentView !== 'guide') return;
  showGuide(sectionId);
  if (sectionId === 'variables' && token) {
    const topic = variableGuideTopic(token);
    const target = document.querySelector(`#guide-variables [data-guide-topic="${topic}"]`);
    if (target && target.scrollIntoView) target.scrollIntoView({block: 'center', behavior: 'smooth'});
  }
}

// ویرایش‌های ذخیره‌نشده نباید با پاسخ قدیمی پل بازنویسی شوند.
const pendingPrintFields = new Set();
let templateSaveChain = Promise.resolve();
let templateSaveLastOK = true;
function renderPrint() {
  const select = $('printer');
  select.textContent = '';
  const names = PRINT.printers.length ? PRINT.printers : [PRINT.printer].filter(Boolean);
  names.forEach((name) => {
    const option = document.createElement('option');
    option.value = name;
    option.textContent = name;
    if (name === PRINT.printer) option.selected = true;
    select.appendChild(option);
  });
  $('folder').value = PRINT.folder || '';
  /* ۱.۴۶.۰: تیک «زیرپوشه‌ها» از همان state پر می‌شود (نه از حافظهٔ صفحه) */
  const recursive = $('folder-recursive');
  if (recursive) recursive.checked = Boolean(PRINT.recursive);
  updateRecursiveNote();
  /* فیلدی که کاربر همان لحظه دارد تایپ می‌کند بازنویسی نمی‌شود (وگرنه متنش می‌پرید) */
  const rows = [['tpl-pass', PRINT.templates.pass], ['tpl-fail', PRINT.templates.fail],
                ['font-pass', PRINT.fonts.pass], ['font-fail', PRINT.fonts.fail]];
  rows.forEach(([id, value]) => {
    const node = $(id);
    if (node && node !== document.activeElement && !pendingPrintFields.has(id)) node.value = value || '';
  });
  /* سبک هر کادر: آیکون‌ها و خطِ خلاصه از همان مقدار ذخیره‌شده پر می‌شوند */
  paintStyleButtons('pass');
  paintStyleButtons('fail');
  const rmodes = PRINT.render_modes || {};
  if ($('mode-pass') && $('mode-pass') !== document.activeElement) $('mode-pass').value = rmodes.pass || 'text';
  if ($('mode-fail') && $('mode-fail') !== document.activeElement) $('mode-fail').value = rmodes.fail || 'text';
  const pass = PRINT.offsets.pass || [0, 0];
  const fail = PRINT.offsets.fail || [0, 0];
  [['pass', pass], ['fail', fail]].forEach(([kind, offset]) => {
    const ref = (PRINT.position_references || {})[kind];
    const xy = ref ? [ref.x, ref.y] : offset;
    const node = $('off-' + kind);
    node.textContent = `جایگاه${ref ? ' المان انتخاب‌شده' : ' (آفست کلی)'}: X=${xy[0]}mm Y=${xy[1]}mm`;
    node.title = ref ? 'مختصات المان انتخاب‌شده در طراح، بدون آفست کلی' : 'آفست کلی کادر';
  });
  renderDatetimeMode();
  updatePanelSummaries();

  const vars = $('vars');
  vars.textContent = '';
  (PRINT.variables || []).forEach((name) => {
    const chip = document.createElement('span');
    chip.className = 'chip-var';
    chip.textContent = name;
    chip.title = varTooltip(name);
    chip.onclick = (ev) => {
      if (ev && (ev.ctrlKey || ev.metaKey)) {
        openGuideSection('variables', name);
        return;
      }
      if (navigator.clipboard) navigator.clipboard.writeText(name);
      toast('کپی شد: ' + name, 'ok');
    };
    vars.appendChild(chip);
  });
  applyPermissions();
}

/* ۱.۴۹.۰: تولتیپ فارسی برای همهٔ متغیرهای چاپ در کل برنامه */
const VAR_TOOLTIPS = {
  serial: 'شماره سریال برد از فایل گزارش',
  barcode: 'بارکد قطعه (همان سریال گزارش؛ قابل برش مثل {barcode,2,10})',
  date: 'تاریخ تست از گزارش (یا تاریخ شمسی در حالت تاریخ شمسی)',
  time: 'ساعت تست از گزارش',
  status: 'نتیجهٔ تست (PASS یا FAIL)',
  filename: 'نام فایل گزارش ICT',
  id: 'شناسهٔ یکتای گزارش (برای تشخیص تکرار)',
  user: 'نام کاربری اپراتور واردشده ({USER})',
  'user-code': 'کد کاربر تعیین‌شده در صفحهٔ کاربران ({USER-CODE})',
  username: 'نام کاربری اپراتور (معادل {USER})',
  user_code: 'کد کاربر (معادل {USER-CODE})',
  code: 'کد نمونهٔ شاهد',
  title: 'عنوان نمونهٔ شاهد',
};

function varTooltip(name, action) {
  const key = String(name || '').replace(/^\{|\}$/g, '').trim().toLowerCase();
  const desc = VAR_TOOLTIPS[key] || 'متغیر چاپی';
  return action ? `${desc} — ${action}` : desc;
}

async function loadPrint() {
  const data = await call('print_state');
  if (data) {
    applyPrint(data);
    if (!pendingPrintFields.size) markSaved('print');
  }
}

/* «چاپ = آنچه می‌بینی» (۱.۴۲.۱): متن و فونتِ روی صفحه فرستاده می‌شود تا حتی قبل از
   ذخیره هم همان چاپ شود — شکایت «متن/فونت تغییر می‌دهم، چاپ نمی‌شود» این‌جا بسته شد. */
function panelPayload() {
  return {
    pass_template: $('tpl-pass').value,
    fail_template: $('tpl-fail').value,
    pass_font_px: $('font-pass').value.trim(),
    fail_font_px: $('font-fail').value.trim(),
    /* ۱.۴۵.۰: سبک متن هر کادر هم با همان ذخیرهٔ خودکار می‌رود */
    pass_style: styleGet('pass'),
    fail_style: styleGet('fail'),
    /* ۱.۵۸.۰: حالت چاپ هر کادر (متن / QR Code / بارکد 128) */
    pass_render_mode: $('mode-pass') ? $('mode-pass').value : 'text',
    fail_render_mode: $('mode-fail') ? $('mode-fail').value : 'text',
  };
}

/* ارقام فارسی/عربی → لاتین (۱.۴۲.۱) — همان قاعدهٔ `printing.normalize_digits` در پایتون */
function latinDigits(value) {
  return String(value === null || value === undefined ? '' : value)
    .replace(/[۰-۹]/g, (d) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)))
    .replace(/٫/g, '.')
    .trim();
}

function fontIsValid(value) {
  const raw = latinDigits(value);
  if (!raw) return true;                    // خالی = فونت خودکار
  if (!/^\d+$/.test(raw)) return false;
  const size = Number(raw);
  return size >= 6 && size <= 120;
}

function tplState(message, ok) {
  const node = $('tpl-state');
  if (node) {
    node.textContent = message || '';
    node.classList.toggle('is-error', ok === false);
    node.classList.toggle('is-ok', ok === true);
  }
  if (message) say(message, ok === false ? 'err' : 'ok');
}

async function restoreDefaultTemplate(kind) {
  const ids = { pass: 'tpl-pass', fail: 'tpl-fail', witness: 'wit-template' };
  const field = $(ids[kind]);
  if (!field) return;
  const before = field.value;
  const selected = WITNESS.selected;
  const data = await call('default_templates_state');
  if (!data || !data.ok || !data.templates || typeof data.templates[kind] !== 'string') {
    toast('خواندن متن پیش‌فرض ممکن نشد.', 'err');
    return;
  }
  const accepted = await askConfirm('متن فعلی این کادر با متن پیش‌فرض جایگزین شود؟',
    { title: 'بازگردانی متن پیش‌فرض', okLabel: 'جایگزین کن', cancelLabel: 'انصراف' });
  if (!accepted) return;
  if (field.value !== before || (kind === 'witness' && WITNESS.selected !== selected)) {
    toast('متن یا نمونه تغییر کرده است؛ دوباره تلاش کنید.', 'err');
    return;
  }
  field.value = data.templates[kind];
  if (kind !== 'witness') { pendingPrintFields.add(ids[kind]); queueTemplateSave(); }
  else toast('متن پیش‌فرض قرار گرفت؛ برای ثبت نمونه ذخیره را بزنید.', 'ok');
}
/* END DEFAULT TEMPLATE RESTORE */
['pass', 'fail', 'witness'].forEach((kind) => {
  $('btn-default-' + kind).addEventListener('click', () => restoreDefaultTemplate(kind));
});

async function printTest(kind) {
  if (!(await flushTemplateSaves())) return;
  const box = kind === 'pass' ? $('tpl-pass') : $('tpl-fail');
  const font = kind === 'pass' ? $('font-pass') : $('font-fail');
  showWait('در حال چاپ — لطفاً منتظر بمانید…');
  const data = await call('print_test', kind, box.value, font.value.trim(), styleGet(kind));
  clearWait();
  if (data) {
    applyPrint(data);
    tplState(data.message, data.ok !== false);
  }
}

async function printTestText() {
  /* اگر تنظیمات هنوز خوانده نشده، مقدار خالی فرستاده نمی‌شود تا چاپ از دیتابیس بخواند */
  const text = $('set-test-text').value;
  const font = $('set-font').value.trim();
  showWait('در حال چاپ — لطفاً منتظر بمانید…');
  const data = await call('print_test_text', text.trim() ? text : null, font || null);
  clearWait();
  if (data) {
    applyPrint(data);
    tplState(data.message, data.ok !== false);
  }
}

async function saveTemplates(options) {
  const previous = templateSaveChain;
  let release;
  templateSaveChain = new Promise((resolve) => { release = resolve; });
  await previous;
  try {
  const quiet = options && options.quiet;
  const payload = panelPayload();
  ['pass_font_px', 'fail_font_px'].forEach((key) => {
    if (payload[key]) payload[key] = latinDigits(payload[key]);
    // در ذخیرهٔ خودکار، یک فونت نامعتبر نباید جلوی ذخیره‌شدن متن را بگیرد
    if (quiet && !fontIsValid(payload[key])) delete payload[key];
  });
  const data = await call('save_templates', payload);
  templateSaveLastOK = Boolean(data && data.ok !== false);
  if (!data) return false;
  if (data.ok !== false) {
    stylesPending = false;
    [['tpl-pass', 'pass_template'], ['tpl-fail', 'fail_template'],
     ['font-pass', 'pass_font_px'], ['font-fail', 'fail_font_px']].forEach(([id, key]) => {
      if (Object.prototype.hasOwnProperty.call(payload, key)
          && (id.startsWith('font-') ? latinDigits($(id).value) : $(id).value) === payload[key]) {
        pendingPrintFields.delete(id);
      }
    });
    if (!pendingPrintFields.size) markSaved('print');
  }
  applyPrint(data, quiet);
  if (!quiet) tplState(data.message, data.ok !== false);
  else if (data.ok === false) tplState(data.message || 'ذخیرهٔ خودکار ناموفق بود.', false);
  else tplState('', true);
  return data.ok !== false;
  } finally { release(); }
}

async function flushTemplateSaves() {
  if (!SESSION.can || !SESSION.can.templates) return true;
  if (pendingPrintFields.size) {
    clearTimeout(templateTimer);
    return saveTemplates({ quiet: true });
  }
  await templateSaveChain;
  return templateSaveLastOK;
}

/* ذخیرهٔ خودکار: با هر تغییر (۷۰۰ms بعد از آخرین کلید) تا هیچ متنی گم نشود */
let templateTimer = null;
function queueTemplateSave() {
  clearTimeout(templateTimer);
  templateTimer = setTimeout(() => saveTemplates({ quiet: true }), 700);
}

['tpl-pass', 'tpl-fail', 'font-pass', 'font-fail'].forEach((id) => {
  const node = $(id);
  if (node) node.addEventListener('input', () => { pendingPrintFields.add(id); queueTemplateSave(); });
});
['mode-pass', 'mode-fail'].forEach((id) => {
  const node = $(id);
  if (node) node.addEventListener('change', () => {
    const kind = id === 'mode-pass' ? 'pass' : 'fail';
    if (!PRINT.render_modes) PRINT.render_modes = { pass: 'text', fail: 'text' };
    PRINT.render_modes[kind] = node.value;
    saveTemplates({ quiet: true });
  });
});

/* فونت هر کادر: خطِ آفست/فونت زیر همان کادر با هر کلید تازه می‌شود */
['font-pass', 'font-fail'].forEach((id) => {
  const node = $(id);
  if (node) node.addEventListener('input', updatePanelSummaries);
});

/* ۱.۴۶.۰: یک خط توضیح که روشن/خاموش بودن تیک را با کلمات می‌گوید */
function updateRecursiveNote() {
  const box = $('folder-recursive');
  const note = $('folder-recursive-note');
  if (!box || !note) return;
  note.textContent = box.checked
    ? 'روشن است: هر گزارش تازه در هر زیرپوشهٔ این مسیر هم پیدا و چاپ می‌شود.'
    : 'خاموش است: فقط خودِ همین پوشه بررسی می‌شود. روشن کنید تا زیرپوشه‌ها هم بررسی شوند.';
  note.classList.toggle('is-on', box.checked);
}

/* ---------- ۱.۴۸.۰: پنجرهٔ «پوشهٔ گزارش‌ها» ----------
   صاحب پروژه: «این تیک را بگذار توی همان پنجره که می‌خواهیم آدرس مسیر را انتخاب
   کنیم تا صفحه شلوغ نشه.» پس مسیر + انتخاب پوشه + تیک زیرپوشه‌ها یک‌جا هستند. */
function openFolderModal() {
  if (!SESSION || !SESSION.authenticated) return;
  const modal = $('modal-folder');
  if (!modal) return;
  $('folder-path').value = PRINT.folder || '';
  const box = $('folder-recursive');
  if (box) box.checked = Boolean(PRINT.recursive);
  updateRecursiveNote();
  modal.hidden = false;
  try { $('btn-folder-browse').focus(); } catch (err) { /* بی‌اهمیت */ }
}

function closeFolderModal() {
  const modal = $('modal-folder');
  if (modal) modal.hidden = true;
}

async function browseFolder() {
  const data = await call('pick_folder');
  if (!data) return;
  applyPrint(data);
  $('folder-path').value = PRINT.folder || '';
  refreshWatch();
}

async function saveFolderModal() {
  const box = $('folder-recursive');
  const wanted = Boolean(box && box.checked);
  if (wanted !== Boolean(PRINT.recursive)) {
    const data = await call('watch_set_recursive', wanted);
    if (!data) return;
    if (data.ok === false) {
      if (box) box.checked = !wanted;
      updateRecursiveNote();
      toast(data.message || 'ثبت تیک زیرپوشه‌ها ممکن نشد.', 'err');
      return;
    }
    PRINT.recursive = Boolean(data.recursive);
    toast(data.message, 'ok');
    say(data.message, 'ok');
    await refreshWatch();
  }
  closeFolderModal();
  await loadPrint();
}

/* ------------------------------------------------------------ پایش خودکار */
function applyWatch(data, options) {
  const opts = options || {};
  /* ۱.۴۵.۰ (باگ پیدا‌شده در تست سرتاسری): بعد از «بازگردانی پشتیبان» یا ری‌استارت
     سرور، شمارندهٔ رویدادها از صفر شروع می‌شود. اگر با شمارندهٔ قبلی (بزرگ‌تر) درخواست
     بدهیم، سرور هیچ رویدادی برنمی‌گرداند و کارت پایش برای همیشه یخ می‌زند. */
  const previousSeq = WATCH.seq;
  const seq = Number(data.seq) || 0;
  if (seq < WATCH.seq) {
    // شمارنده برگشت (ری‌استارت/بازیابی پشتیبان) ← رویدادها از نو ساخته می‌شوند
    WATCH.events = [];
  }
  WATCH.seq = seq || WATCH.seq;
  if (data.limit) WATCH.limit = data.limit;
  WATCH.last = data;
  WATCH.watching = Boolean(data.watching);
  const fresh = data.events || [];
  if (fresh.length) {
    // ۱.۴۲.۴: کش محلی را به سقف نمایش نبُر — وگرنه با بزرگ‌تر کردن عدد، رویدادها برنمی‌گردند
    WATCH.events = fresh.concat(WATCH.events).slice(0, WATCH_EVENTS_MAX);
    const last = fresh[fresh.length - 1];
    say(last.message, last.ok === true ? 'ok' : (last.ok === false ? 'err' : 'idle'));
    toast(last.message, last.ok === true ? 'ok' : (last.ok === false ? 'err' : ''));
    /* ۱.۶۶.۷۸ (درخواست صاحب پروژه): «پیام رو ۱۰ ثانیه نگه می‌داریم بعدش بره» —
       پیامِ چاپ‌نشدن (با دلیلش) وسط صفحه نشان داده و بعد از ۱۰ ثانیه پاک می‌شود. */
    fresh.filter((ev) => ev && ev.show_note && ev.message)
      .forEach((ev) => showCenterNote(ev.message, 10000));
    /* ۱.۶۶.۳۸ (درخواست صاحب پروژه): رویدادِ تکراریِ PASS ← پنجرهٔ «تأیید چاپ
       تکراری». فقط همین رویداد needs_auth دارد؛ بقیهٔ نتایج دست‌نخورده‌اند. */
    fresh.filter((ev) => ev && ev.needs_auth && ev.path).forEach(queueDuplicate);
  }
  /* ۱.۶۶.۱۴۰: اگر رویداد تازه‌ای نیست، فهرست از نو ساخته نمی‌شود (فقط اعداد)
     ۱.۶۶.۱۴۱: پشت صحنه/نمای دیگر ← فهرست اصلاً ساخته نمی‌شود؛ با برگشت تازه می‌شود */
  renderWatch(data, {
    eventsChanged: Boolean(fresh.length) || seq < previousSeq,
    skipList: Boolean(opts.lightRender),
  });
}

/* ۱.۶۶.۱۴۱ (درخواست صاحب پروژه): «اگر قراره چیزی چاپ نشه یا اجرا نشه باید یک
   «لطفاً منتظر بمانید» بیاد بالا که کاربر بدونه باید منتظر باشه».
   سرور در `busy` می‌گوید مشغول است یا نه (آماده‌سازی پوشه، صف چاپ)؛ این نوار
   همان را نشان می‌دهد. `showWait` برای کارهای کوتاهِ خودِ رابط است. */
/* وضعیتِ نوار انتظار: سرور (آماده‌سازی/صف/چاپ) و کارِ کوتاهِ خود رابط.
   سرور اولویت دارد؛ نوارِ محلی تا رسیدن پاسخِ همان کار می‌ماند. */
const BUSY = { server: null, local: null, timer: null };

function paintBusy() {
  const note = $('busy-note');
  if (!note) return;
  const server = BUSY.server && BUSY.server.active ? BUSY.server : null;
  const shown = server || (BUSY.local ? { kind: 'local', label: BUSY.local } : null);
  if (!shown) {
    note.hidden = true;
    note.dataset.kind = '';
    return;
  }
  note.hidden = false;
  note.dataset.kind = String(shown.kind || '');
  const text = $('busy-text');
  if (text) text.textContent = shown.label || 'لطفاً منتظر بمانید…';
}

function renderBusy(busy) {
  BUSY.server = busy || null;
  paintBusy();
}

function showWait(label) {
  BUSY.local = label || 'لطفاً منتظر بمانید…';
  if (BUSY.timer) clearTimeout(BUSY.timer);
  /* کارِ رابط کوتاه است؛ اگر پاسخ سرور نرسید، نوار خودش کنار می‌رود */
  BUSY.timer = setTimeout(() => {
    BUSY.timer = null;
    BUSY.local = null;
    paintBusy();
  }, 20000);
  paintBusy();
}

function clearWait() {
  if (BUSY.timer) { clearTimeout(BUSY.timer); BUSY.timer = null; }
  BUSY.local = null;
  paintBusy();
}

function renderWatch(data, options) {
  const opts = options || {};
  const pill = $('watch-pill');
  pill.textContent = data.watching ? 'در حال پایش' : 'متوقف';
  pill.className = 'watch-pill ' + (data.watching ? 'on' : 'off');
  $('watch-message').textContent = data.message || '';
  const stats = data.stats || {};
  /* ۱.۴۷.۰: PASS و FAIL و برگهٔ شاهد جدا شمرده می‌شوند و همه در «بازهٔ کارت آمار»
     هستند (پیش‌فرض: از نیمه‌شب امروز ← روزبه‌روز از صفر). */
  const pass = Number(stats.pass_printed || 0);
  const fail = Number(stats.fail_printed || 0);
  const witness = Number(stats.witness || 0);
  $('stat-pass').textContent = fa(pass);
  $('stat-fail').textContent = fa(fail);
  $('stat-witness').textContent = fa(witness);
  $('stat-failed').textContent = fa(stats.failed || 0);
  $('stat-duplicates').textContent = fa(stats.duplicates || 0);
  const period = data.stats_period || { days: 1, label: '۱ روز — از نیمه‌شب امروز' };
  /* ۱.۴۵.۰ (مورد ۳): «ناموفق» فقط یک عدد نباشد — یعنی «خطای پرینتر» */
  $('stats').textContent = `PASS: ${fa(pass)}`
    + `   •   FAIL: ${fa(fail)}`
    + `   •   شاهد: ${fa(witness)}`
    + `   •   ناموفق (خطای پرینتر): ${fa(stats.failed || 0)}`
    + `   •   تکراری: ${fa(stats.duplicates || 0)}`
    + `   •   (${period.label})`;

  const limit = WATCH.limit || WATCH_LIMIT_DEFAULT;
  const shown = WATCH.events.slice(0, limit);

  /* ۱.۶۶.۱۴۱: «لطفاً منتظر بمانید…» — کارِ پشت‌صحنه در جریان است (اسکن پوشه/صف چاپ).
     حتی وقتی فهرست بازسازی نمی‌شود، این نوار باید به‌روز بماند. */
  renderBusy(data.busy);
  /* ۱.۶۶.۱۴۳: «تأخیر آخرین چاپ» — عددی که نشان می‌دهد پایش سریع عمل می‌کند */
  const latency = $('watch-latency');
  if (latency) {
    const ms = Number(data.latency_ms || 0);
    if (ms > 0) {
      latency.hidden = false;
      latency.textContent = `تأخیر آخرین رویداد: ${fa((ms / 1000).toFixed(1))} ثانیه`;
    } else {
      latency.hidden = true;
    }
  }

  /* ۱.۶۶.۱۴۰: بدون رویداد تازه، فقط اعداد به‌روز شدند؛ DOM دست‌نخورده می‌ماند */
  if (opts.skipList) return;
  if (opts.eventsChanged === false && $('watch-events').childElementCount) return;

  const list = $('watch-events');
  list.textContent = '';
  if (!shown.length) {
    list.appendChild(el('li', 'empty-note', 'هنوز رویدادی در این نشست ثبت نشده است.'));
    return;
  }
  shown.forEach((event) => {
    const item = document.createElement('li');
    item.appendChild(el('span', 'ev-time', event.at_text || ''));
    const eventTag = el('span', 'result-tag ' + (event.result_tone || event.result),
      event.result_label || event.result);
    if (event.result_hint) eventTag.title = event.result_hint;
    item.appendChild(eventTag);
    item.appendChild(el('span', 'ev-text', event.message || event.filename || ''));
    list.appendChild(item);
  });
}

/* ۱.۶۶.۱۴۰ (درخواست صاحب پروژه: «روی سیستم‌های ضعیف هنگ می‌کند»):
   هر ۲ ثانیه کلِ فهرست پایش از نو ساخته می‌شد.
   ۱.۶۶.۱۴۱ (درخواست صاحب پروژه): «این برنامه همیشه توی بک‌گراند است و باید پشت
   صحنه کارشو انجام بده» — پایش **هیچ‌وقت قطع نمی‌شود**.
   ۱.۶۶.۱۴۳ (درخواست صاحب پروژه): «تأخیر را زیاد نکن» — پس هیچ کندکردنی در کار
   نیست: پرسش همیشه هر ۲ ثانیه است (در حالت سبک هم همان ۲ ثانیه؛ سبکی از CSS و
   کشِ سمت سرور می‌آید، نه از کندکردنِ کار). چاپ سمت سرور است و به این پرسش
   وابسته نیست؛ تنها چیزی که در پس‌زمینه صرف‌نظر می‌شود، بازسازیِ فهرست روی
   صفحه است (وقتی دیده نمی‌شود) که با برگشت همان لحظه انجام می‌شود. */
function watchHiddenOrOtherView() {
  return document.hidden || currentView !== 'print';
}

async function refreshWatch() {
  if (!SESSION.authenticated) return;            // پیش از ورود، درخواستی نمی‌رود
  const quiet = watchHiddenOrOtherView();
  const data = await call('watch_events', WATCH.seq);
  if (data) applyWatch(data, { lightRender: quiet });
}

function watchIntervalMs() {
  return 2000;                                   // ۱.۶۶.۱۴۳: بدون کندکردن، همیشه ۲ ثانیه
}

/* ۱.۶۶.۱۴۰: پنجره که دوباره دیده شود، فوراً یک‌بار تازه می‌شود (بدون انتظار) */
document.addEventListener('visibilitychange', () => {
  if (!watchTimer) return;
  startWatchPolling();               // ۱.۶۶.۱۴۱: فاصلهٔ تازه (۲ ثانیه دیده‌شده / ۵ پنهان)
  if (!document.hidden) refreshWatch();
});

function startWatchPolling() {
  stopWatchPolling();
  if (!SESSION.authenticated) return;
  watchLooping = true;
  const tick = async () => {
    if (!watchLooping) return;
    const startedAt = Date.now();
    await refreshWatch();
    const took = Date.now() - startedAt;
    WATCH.lastMs = took;
    /* ۱.۶۶.۱۴۲: پاسخِ کند ← کاربر باید بداند باید منتظر بماند (نه «هنگ») */
    if (took >= WATCH_SLOW_MS) showWait('پاسخ سرور کند است — لطفاً منتظر بمانید…');
    else if (took >= 300) clearWait();
    if (!watchLooping) return;
    watchTimer = setTimeout(tick, watchIntervalMs());
  };
  watchTimer = setTimeout(tick, 250);
}

function stopWatchPolling() {
  watchLooping = false;
  if (watchTimer) {
    clearTimeout(watchTimer);
    clearInterval(watchTimer);      // پیش از ۱.۶۶.۱۴۲ شناسهٔ setInterval بود
    watchTimer = null;
  }
}

/* ============================================================ تاریخچه */
let HIST_DATA = null;
let HIST_BARCODE_QUERY = null;
let HIST_REQUEST = 0;

async function loadHistory() {
  const request = ++HIST_REQUEST;
  const data = HIST_BARCODE_QUERY !== null
    ? await call('history_barcode', HIST_BARCODE_QUERY)
    : await call('history_list', $('hist-search').value.trim(), 0);
  if (data && request === HIST_REQUEST) {
    HIST_DATA = data;
    renderHistory(data);
  }
}

/* ۱.۶۶.۸۵ (درخواست صاحب پروژه): «توضیح رویداد خلاصه و کوچک باشه در حد ۵ کلمه و
   بقیه‌اش در تولتیپ یا با کلیک در پنجرهٔ پاپ‌آپ» — نام فایل هم دیگر در جدول
   نشان داده نمی‌شود (ذخیره‌سازی و جستجو مثل قبل می‌ماند). */
const EVENT_DETAIL_WORDS = 5;

function shortText(text, words = EVENT_DETAIL_WORDS) {
  const clean = String(text === undefined || text === null ? '' : text).replace(/\s+/g, ' ').trim();
  if (!clean) return '';
  const parts = clean.split(' ');
  return parts.length > words ? parts.slice(0, words).join(' ') + '…' : clean;
}

function eventDetailText(row) {
  return String((row && (row.detail || row.print_reason || row.print_error)) || '').trim();
}

function eventDetailCell(row) {
  const cell = el('td');
  const full = eventDetailText(row);
  if (!full) {
    cell.textContent = '—';
    return cell;
  }
  const button = el('button', 'detail-short', shortText(full));
  button.type = 'button';
  button.title = full;                       /* تولتیپ: متنِ کامل */
  button.setAttribute('aria-label', 'نمایش کامل توضیح رویداد');
  button.addEventListener('click', () => openEventDetail(row));
  cell.appendChild(button);
  return cell;
}

let eventDetailPreviousFocus = null;

function openEventDetail(row) {
  const full = eventDetailText(row);
  if (!full) return;
  const modal = $('modal-event-detail');
  eventDetailPreviousFocus = document.activeElement;
  const meta = [];
  if (row.created_at_text || row.created_at) meta.push(String(row.created_at_text || row.created_at));
  if (row.result_label || row.result) meta.push(String(row.result_label || row.result));
  if (row.serial) meta.push('شناسه: ' + String(row.serial));
  $('event-detail-meta').textContent = meta.join(' · ') || '—';
  $('event-detail-text').textContent = full;
  modal.hidden = false;
  $('btn-event-detail-close').focus();
}

function closeEventDetail() {
  const modal = $('modal-event-detail');
  if (!modal || modal.hidden) return;
  modal.hidden = true;
  if (eventDetailPreviousFocus && eventDetailPreviousFocus.focus) {
    eventDetailPreviousFocus.focus();
  }
}

/* ۱.۶۶.۱۴۰: تا ۵۰۰ ردیف یک‌جا ساخته می‌شد و روی سیستم ضعیف چند ثانیه هنگ می‌کرد.
   حالا همهٔ ردیف‌ها یک‌بار ساخته می‌شوند ولی فقط ۱۵۰ تای اول به صفحه می‌روند و
   بقیه با دکمهٔ «نمایش بیشتر» — هیچ ردیفی از قلم نمی‌افتد و آمار کامل می‌ماند. */
const HIST_CHUNK = 150;

function renderHistory(data) {
  if (!data) return;
  const body = $('hist-rows');
  body.textContent = '';
  const fromKey = normalizeJalaliKey($('hist-from') ? $('hist-from').value : '', false);
  const toKey = normalizeJalaliKey($('hist-to') ? $('hist-to').value : '', true);
  const rows = (data.rows || []).filter((row) =>
    inProfileTimeRange(row.created_at_text || row.created_at, fromKey, toKey));
  $('hist-empty').hidden = rows.length > 0;
  /* ۱.۶۶.۱۴۰: ردیف‌ها فقط وقتی ساخته می‌شوند که به صفحه برسند (۱۵۰ تایی)  */
  const buildRow = (row) => {
    const tr = document.createElement('tr');
    const printCell = () => {
      /* ۱.۶۶.۷۸: ستون «وضعیت چاپ» — «چاپ شد» / «چاپ نشد» + دلیل روشن
         ۱.۶۶.۸۶ (درخواست صاحب پروژه): دایره‌های رنگی (🟢/🔴) کنار این دو کلمه
         برداشته شدند؛ رنگ خودِ برچسب (سبز/قرمز) کافی است. */
      const cell = el('td');
      const status = String(row.print_status || '').trim();
      const printed = status === 'printed'
        || Number(row.printed || 0) === 1
        || ['printed', 'witness'].includes(String(row.result || ''));
      const badge = el('span', 'print-status ' + (printed ? 'ok' : 'bad'),
        printed ? 'چاپ شد' : 'چاپ نشد');
      const reason = printed ? '' : String(row.print_error || row.print_reason || '').trim();
      if (reason) badge.title = reason;
      cell.appendChild(badge);
      if (reason) cell.appendChild(el('span', 'print-reason', ' — ' + reason));
      return cell;
    };
    tr.className = 'static';
    tr.appendChild(el('td', 'muted', row.created_at_text || row.created_at || '—'));
    tr.appendChild(el('td', 'muted', row.test_date || '—'));
    tr.appendChild(el('td', 'muted', row.test_time || '—'));
    const result = el('td');
    const tag = el('span', 'result-tag ' + (row.result_tone || row.result), row.result_label || row.result);
    /* ۱.۴۵.۰ (مورد ۲): هر برچسب، توضیح خودش را روی نشانگر ماوس دارد
       («چاپ PASS» و «چاپ برگهٔ شاهد» با هم اشتباه نشوند) */
    if (row.result_hint) tag.title = row.result_hint;
    result.appendChild(tag);
    tr.appendChild(result);
    tr.appendChild(printCell());
    tr.appendChild(el('td', '', row.test_status || row.status || '—'));
    const id = el('td');
    const rowStatus = String(row.test_status || row.status || '').trim().toUpperCase();
    if (rowStatus === 'FAIL' && row.serial) {
      const failLink = el('button', 'code-tag history-fail-link', row.serial);
      failLink.type = 'button';
      failLink.title = 'کلیک برای دیدن گزارش خطاهای همین FAIL';
      failLink.setAttribute('aria-label', 'نمایش گزارش خطاهای FAIL برای ' + row.serial);
      failLink.addEventListener('click', () => openFailReport(row.serial));
      id.appendChild(failLink);
    } else {
      id.appendChild(el('span', 'code-tag', row.serial || '—'));
    }
    tr.appendChild(id);
    tr.appendChild(el('td', '', row.user || '—'));
    tr.appendChild(el('td', '', row.confirmer || '—'));
    tr.appendChild(el('td', '', row.approval_reason || '—'));
    tr.appendChild(eventDetailCell(row));
    tr.appendChild(el('td', 'muted', row.printer || '—'));
    return tr;
  };
  let drawn = 0;
  const more = document.createElement('tr');
  more.className = 'hist-more-row';
  const moreCell = el('td', '', '');
  moreCell.colSpan = 12;   // ۱۲ ستونِ جدول تاریخچه
  const moreBtn = el('button', 'btn ghost hist-more', 'نمایش بیشتر');
  moreBtn.type = 'button';
  moreCell.appendChild(moreBtn);
  more.appendChild(moreCell);
  const drawMore = () => {
    const frag = document.createDocumentFragment();
    const next = Math.min(drawn + HIST_CHUNK, rows.length);
    for (let index = drawn; index < next; index += 1) frag.appendChild(buildRow(rows[index]));
    drawn = next;
    body.insertBefore(frag, more);
    if (drawn >= rows.length) {
      if (more.parentNode) more.parentNode.removeChild(more);
    } else {
      moreBtn.textContent = `نمایش بیشتر (${fa(rows.length - drawn)} مورد مانده)`;
      if (!more.parentNode) body.appendChild(more);
    }
  };
  moreBtn.addEventListener('click', drawMore);
  body.appendChild(more);      // پیش از کشیدن، تا insertBefore جای درست داشته باشد
  drawMore();
  $('hist-count').textContent = `${fa(rows.length)} رویداد`;
  const stats = data.stats || {};
  $('hist-pass').textContent = fa(stats.pass_printed || 0);
  $('hist-fail').textContent = fa(stats.fail_printed || 0);
  $('hist-witness').textContent = fa(stats.witness || 0);
  $('hist-failed').textContent = fa(stats.failed || 0);
  $('hist-duplicates').textContent = fa(stats.duplicates || 0);
  const histPeriod = data.stats_period || (data.stats ? {} : null);
  if (histPeriod && histPeriod.label && $('hist-period')) {
    $('hist-period').textContent = `بازهٔ شمارش: ${histPeriod.label}`;
  }
  $('hist-note').textContent = data.barcode_mode ? 'همهٔ رویدادهای بارکد ثبت‌شده' : (data.query ? 'نتیجهٔ جستجو' : '۵۰۰ مورد آخر');
  const summary = $('hist-barcode-summary');
  summary.hidden = !data.barcode_mode;
  if (data.barcode_mode) {
    const pass = rows.filter((row) => row.status === 'PASS').length;
    const fail = rows.filter((row) => row.status === 'FAIL').length;
    summary.textContent = `رویدادهای ثبت‌شده: ${fa(rows.length)} — PASS: ${fa(pass)} — FAIL: ${fa(fail)} (رویداد چاپ، نه الزاماً تعداد تست‌ها) — کلیک برای باز کردن گزارش‌های خطاها`;
    summary.style.cursor = 'pointer';
    summary.title = 'باز کردن پنجرهٔ گزارش‌های خطاها';
    summary.onclick = () => openFailReport(data.query || '');
  } else {
    summary.onclick = null;
    summary.style.cursor = '';
  }
}

async function exportHistory() {
  const data = await call('export_csv');
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
}

/* ============================================================ پیش‌نمایش و جایگاه */
/* ۱.۴۳.۰: هر کادر (PASS / FAIL / هر کد شاهد) آیکون خودش را دارد و همین مودال را
   برای همان کادر باز می‌کند؛ جایگاه هم برای همان کادر ذخیره می‌شود. */
function positionTemplate(target) {
  if (target.kind === 'witness') return $('wit-template').value;
  const box = target.kind === 'pass' ? $('tpl-pass') : $('tpl-fail');
  return box ? box.value : null;
}

/* ۱.۴۳.۱: فونتِ همان کادر، همان‌جا که خودش است (ارقام فارسی هم پذیرفته می‌شود) */
function pageFont(target) {
  const box = target.kind === 'witness' ? $('wit-font')
    : (target.kind === 'pass' ? $('font-pass') : $('font-fail'));
  return box ? box.value.trim() : '';
}

/* فونتِ مؤثر همین حالا: اگر مودال باز است، فیلدِ همان پنجره؛ وگرنه فیلد خود کادر */
/* سبکِ مؤثر همین حالا: اگر مودال باز است، آیکون‌های همان پنجره؛ وگرنه خود کادر */
function positionStyle(target) {
  if ($('modal-position') && !$('modal-position').hidden) return styleString(POS.style);
  if (target.kind === 'witness') {
    return styleString(WITNESS.style);
  }
  return styleGet(target.kind);
}

function positionFont(target) {
  if ($('modal-position') && !$('modal-position').hidden) return POS.labelFont;
  return pageFont(target);
}

function positionDirty() {
  if (!POS.data) return false;
  return Math.abs(POS.x - POS.saved[0]) > 0.049 || Math.abs(POS.y - POS.saved[1]) > 0.049 ||
    Boolean(POS.target && (POS.target.renderMode !== POS.target.savedRenderMode ||
      styleString(POS.style) !== POS.target.savedStyle || POS.labelFont !== POS.target.font ||
      POS.copies !== POS.target.savedCopies));
}

async function openPosition(kind) {
  // ذخیرهٔ نوبتی را پیش از خواندن حالت چاپ تمام می‌کنیم؛ متن از فرم می‌آید.
  if (kind !== 'witness' && !(await flushTemplateSaves())) return;
  const target = { kind: kind, key: '', code: '', sampleId: null, template: null };
  if (kind === 'witness') {
    const row = witnessRowByKey(WITNESS.selected);
    if (!row) {
      toast('اول یک کد شاهد را از فهرست انتخاب کنید.', 'err');
      say('اول یک کد شاهد را انتخاب کنید تا پیش‌نمایش برگهٔ همان کد باز شود.', 'err');
      return;
    }
    target.key = WITNESS.selected;
    target.code = row.code || '';
    target.sampleId = witnessIdOf(row);
    target.copies = String(row.copies || 1);
  } else {
    target.copies = String((PRINT.copies || {})[kind] || 1);
  }
  target.savedCopies = target.copies;
  POS.copies = target.copies;
  $('pos-copies').value = target.copies;
  target.renderMode = $('mode-' + kind).value || 'text';
  target.savedRenderMode = target.renderMode;
  const permission = kind === 'witness' ? 'witness' : 'templates';
  const canEdit = Boolean((SESSION.can || {})[permission]);
  $('pos-font').dataset.need = permission;
  $('pos-font').disabled = !canEdit;
  $('pos-copies').disabled = !canEdit;
  document.querySelectorAll('.style-btn[data-target="pos"]').forEach((button) => { button.disabled = !canEdit; });
  target.template = positionTemplate(target);
  target.font = pageFont(target);
  POS.labelFont = target.font;
  POS.undo = [];
  POS.fontFieldTarget = null;
  POS.editRevision = (POS.editRevision || 0) + 1;
  /* سبک برگه/کادر انتخاب‌شده همان لحظه روی آیکون‌های مودال می‌نشیند */
  POS.style = positionStyle(target);
  target.savedStyle = styleString(POS.style);
  paintStyleButtons('pos');
  POS.target = target;
  POS.savedNow = false;
  if ($('pos-font').value !== target.font && $('pos-font') !== document.activeElement) {
    $('pos-font').value = target.font;
  }
  const data = await call('position_preview', kind, null, null, target.template,
                          target.sampleId, target.code, positionFont(target), POS.style, target.renderMode);
  if (!data || POS.target !== target) return;
  if (!data.ok) {
    toast(data.message || 'پیش‌نمایش ممکن نشد.', 'err');
    say(data.message || 'پیش‌نمایش ممکن نشد.', 'err');
    return;
  }
  POS.kind = kind;
  POS.saved = data.offset.slice();
  $('modal-position').hidden = false;
  $('pos-target').textContent = kind === 'witness'
    ? (data.label || 'کد شاهد')
    : 'کادر ' + (data.label || kind.toUpperCase());
  renderPosition(data);
  try { $('pos-stage').focus({ preventScroll: true }); } catch (err) { /* بی‌اهمیت */ }
}

function updateReadout() {
  const readout = $('pos-readout');
  const isBox = POS.data && (POS.data.kind === 'pass' || POS.data.kind === 'fail' || POS.data.kind === 'witness');
  const element = isBox && (POS.data.render_mode || 'text') === 'text' ? (selectedElement() || (POS.groupMode && POS.elements && POS.elements[0])) : null;
  /* ۱.۶۶.۱۰۵ (درخواست صاحب پروژه: «این متن مرجع گروه رو راست به چپ بنویس»):
     برچسب فارسی اول می‌آید و هر بخش عددی با ایزولهٔ LTR (U+2066…U+2069) بسته
     می‌شود تا «X = … mm  Y = … mm» هرگز با «مرجع گروه» قاطی نشود. کلاس
     `.pos-readout` هم `direction:rtl` + `unicode-bidi:plaintext` دارد. */
  const iso = (px, py) => '\u2066X = ' + signed(px) + ' mm    Y = ' + signed(py) + ' mm\u2069';
  if (element) {
    const label = POS.groupMode ? 'مرجع گروه' : 'المان';
    readout.textContent = label + ': ' + iso(element.x_mm, element.y_mm);
  } else {
    const sh = (POS.data && POS.data.print_shift) || [0, 0];
    readout.textContent = iso((POS.x || 0) + (Number(sh[0]) || 0),
                              (POS.y || 0) + (Number(sh[1]) || 0));
  }
  readout.classList.toggle('off', Boolean(POS.data && POS.data.off_page));
}

function fitPreviewScale(width, height, availableWidth, availableHeight) {
  if (!(width > 0 && height > 0 && availableWidth > 0 && availableHeight > 0)) return 1;
  return Math.min(availableWidth / width, availableHeight / height);
}
/* ۱.۶۶.۹۷ (درخواست صاحب پروژه: «اندازهٔ این پیش‌نمایش باید ۷۰ درصد تصویر باشد»):
   صفحهٔ پیش‌نمایش جایگاه، ۷۰٪ فضای موجود را می‌گیرد — نه چسبیده به لبه‌ها و نه
   ریز. بزرگ‌نمایی پیش‌نمایش (۵۰ تا ۲۰۰٪) روی همین عدد اعمال می‌شود. */
const PREVIEW_FILL = 0.7;
function previewScaleFor(canvasWidth, canvasHeight, availableWidth, availableHeight, zoom) {
  const fit = fitPreviewScale(canvasWidth, canvasHeight, availableWidth, availableHeight);
  const value = Number(zoom);
  const zoomFactor = Number.isFinite(value) && value >= 50 && value <= 200 ? value / 100 : 1;
  return fit * PREVIEW_FILL * zoomFactor;
}
/* ۱.۶۶.۱۰۰: اندازهٔ واقعی کادر پیش‌نمایش (بدون حاشیهٔ داخلی) — با احتساب
   بزرگ‌نمایی رابط کاربری، چون getBoundingClientRect در پیکسلِ بزرگ‌شده است. */
function previewAreaSize(holder) {
  const rect = holder.getBoundingClientRect();
  const ratio = holder.offsetWidth && rect.width ? rect.width / holder.offsetWidth : 1;
  const rawWidth = ratio ? (rect.width || holder.clientWidth) / ratio : holder.clientWidth;
  const rawHeight = ratio ? (rect.height || holder.clientHeight) / ratio : holder.clientHeight;
  const width = rawWidth > 40 ? rawWidth : 320;
  const height = rawHeight > 40 ? rawHeight : Math.min(560, window.innerHeight * 0.6);
  return { width: Math.max(120, width - 36), height: Math.max(120, height - 36) };
}
function previewPointerScale() {
  const stage = $('pos-stage');
  const rectWidth = stage.getBoundingClientRect().width;
  const ratio = stage.offsetWidth && rectWidth ? rectWidth / stage.offsetWidth : 1;
  return POS.scale * ratio;
}
function applyDisplayZoom(uiZoom, previewZoom) {
  const value = Number(uiZoom);
  const preview = Number(previewZoom);
  document.documentElement.style.zoom = (Number.isFinite(value) && value >= 75 && value <= 150 ? value : 100) + '%';
  PREVIEW_ZOOM = Number.isFinite(preview) && preview >= 50 && preview <= 200 ? preview : 100;
  if (POS.data && !$('modal-position').hidden) {
    renderPosition(Object.assign({}, POS.data, { offset: [POS.x, POS.y] }));
  }
}

function renderPosition(data) {
  POS.data = data;
  POS.x = data.offset[0];
  POS.y = data.offset[1];

  const stage = $('pos-stage');
  const holder = $('pos-canvas');
  /* ۱.۶۶.۱۰۰ (درخواست صاحب پروژه: «عرض پیش‌نمایش ۷۰ درصد پنجرهٔ برنامه نیست»):
     فضای واقعیِ همان کادر پیش‌نمایش اندازه گرفته می‌شود. قبلاً ارتفاع با ضریب
     جادوییِ ۰٫۳۸ و سقف ۴۸۰ پیکسل حساب می‌شد و پیش‌نمایش هرگز بزرگ نمی‌شد. */
  const area = previewAreaSize(holder);
  const scale = previewScaleFor(data.canvas_w_mm, data.canvas_h_mm, area.width, area.height, PREVIEW_ZOOM);
  POS.scale = scale;
  const width = data.canvas_w_mm * scale;
  const height = data.canvas_h_mm * scale;
  stage.style.width = width + 'px';
  stage.style.height = height + 'px';

  /* جابه‌جایی کلی چاپ: خطوط از سرور با مقدار مؤثر می‌آیند؛ کد QR/بارکد و
     المان‌ها اینجا جمع می‌شوند — همه یک چیز را نشان می‌دهند که چاپ می‌نشیند. */
  const sh = data.print_shift || [0, 0];
  const pageW = data.page_w_mm * scale;
  const pageH = data.page_h_mm * scale;
  const originX = (width - pageW) / 2;
  const originY = (height - pageH) / 2;
  const label = $('pos-label');
  label.style.left = originX + 'px';
  label.style.top = originY + 'px';
  label.style.width = pageW + 'px';
  label.style.height = pageH + 'px';

  const physical = $('pos-physical');
  physical.hidden = !data.physical;
  if (data.physical) {
    physical.style.left = (originX + data.physical.x_mm * scale) + 'px';
    physical.style.top = (originY + data.physical.y_mm * scale) + 'px';
    physical.style.width = (data.physical.w_mm * scale) + 'px';
    physical.style.height = (data.physical.h_mm * scale) + 'px';
  }

  const lines = $('pos-lines');
  lines.textContent = '';
  const designer = $('pos-designer');
  if (designer) designer.hidden = (data.render_mode || 'text') !== 'text' || !(data.kind === 'pass' || data.kind === 'fail' || data.kind === 'witness');
  if ((data.render_mode || 'text') === 'text' && Array.isArray(data.elements) && !POS.elementsEdited) {
    POS.elements = data.elements;
    if (POS.elements.length && !POS.elements.find((e) => e.id === POS.selectedEl)) {
      POS.selectedEl = POS.elements[0].id;
    }
  }
  if ((data.render_mode || 'text') === 'text' && POS.elements && POS.elements.length && (data.kind === 'pass' || data.kind === 'fail' || data.kind === 'witness')) {
    renderElementsCanvas(lines, originX, originY, pageW, pageH, scale);
    renderDesignerPanel();
  } else {
    renderDesignerPanel();
    const rmode = data.render_mode || 'text';
    if ((rmode === 'qr' || rmode === 'barcode') && data.code_svg) {
      const img = document.createElement('img');
      img.className = 'pos-code-img';
      img.src = data.code_svg;
      img.alt = rmode === 'qr' ? 'QR Code' : 'Code 128';
      const boxW = Math.max(12, pageW * 0.90);
      const boxH = Math.max(12, pageH * 0.90);
      const side = rmode === 'qr' ? Math.min(boxW, boxH) : boxW;
      const drawH = rmode === 'qr' ? side : boxH;
      img.style.position = 'absolute';
      img.style.left = (originX + (pageW - side) / 2 + (data.offset[0] + sh[0]) * scale) + 'px';
      img.style.top = (originY + (pageH - drawH) / 2 - (data.offset[1] + sh[1]) * scale) + 'px';
      img.style.width = side + 'px';
      img.style.height = drawH + 'px';
      img.style.imageRendering = 'pixelated';
      img.style.pointerEvents = 'none';
      lines.appendChild(img);
    } else {
      if ((rmode === 'qr' || rmode === 'barcode') && data.code_warn) {
        toast(data.code_warn, 'err');
      }
      data.lines.forEach((line) => {
        const node = el('div', 'pos-line' + (line.ok ? '' : ' off'), line.text);
        node.style.left = (originX + line.x_mm * scale) + 'px';
        node.style.top = (originY + line.y_mm * scale) + 'px';
        node.style.fontSize = Math.max(7, data.font_mm * scale) + 'px';
        /* ۱.۴۵.۰: همان سبکی که چاپ می‌شود، همان‌جا هم دیده می‌شود */
        node.setAttribute('style', node.getAttribute('style') + ';'
          + styleCss(data.style === undefined ? POS.style : data.style));
        lines.appendChild(node);
      });
    }
  }

  updateReadout();
  const printed = data.kind === 'witness'
    ? (data.sample_code || 'کد شاهد')
    : data.kind.toUpperCase();
  $('btn-pos-print').querySelector('span').textContent = 'چاپ همین (' + printed + ')';
  /* ۱.۶۶.۱۰۳ (درخواست صاحب پروژه: «اون متن پیشنهادیتم پاک کن»): خطِ «بازهٔ
     پیشنهادی» و حاشیهٔ درایور از پنجرهٔ پیش‌نمایش حذف شد؛ جایگاه فقط با X/Y
     خوانده می‌شود و متنِ قرمز (خارج از کادر) همان هشدار زنده را می‌دهد. */
}

/* ---------- ۱.۶۰.۰: طراح لیبل چندالمانی (متن افقی/عمودی + QR + بارکد مستقل) ---------- */
function selectedElement() {
  return (POS.elements || []).find((e) => e.id === POS.selectedEl) || null;
}

function renderElementsCanvas(lines, originX, originY, pageW, pageH, scale) {
  const sh = (POS.data && POS.data.print_shift) || [0, 0];
  (POS.elements || []).forEach((item) => {
    const cx = originX + pageW / 2
      + ((Number(item.x_mm) || 0) + (Number(POS.x) || 0) + (Number(sh[0]) || 0)) * scale;
    const cy = originY + pageH / 2
      - ((Number(item.y_mm) || 0) + (Number(POS.y) || 0) + (Number(sh[1]) || 0)) * scale;
    const rot = Number(item.rotation) || 0;
    const cls = 'pos-el-item' + (POS.groupMode ? ' in-group' : (item.id === POS.selectedEl ? ' active' : ''));
    const wrap = el('div', cls);
    wrap.style.left = cx + 'px';
    wrap.style.top = cy + 'px';
    wrap.style.transform = `translate(-50%, -50%) rotate(${-rot}deg)`;
    if ((item.type === 'qr' || item.type === 'barcode') && item.code_svg) {
      const img = document.createElement('img');
      img.src = item.code_svg;
      img.alt = item.type;
      img.style.width = Math.max(10, (Number(item.w_mm) || 12) * scale) + 'px';
      img.style.height = Math.max(10, (Number(item.h_mm) || 12) * scale) + 'px';
      img.style.display = 'block';
      img.style.imageRendering = 'pixelated';
      img.style.pointerEvents = 'none';
      wrap.appendChild(img);
    } else if ((item.type === 'qr' || item.type === 'barcode') && item.code_warn) {
      wrap.textContent = item.code_warn;
      wrap.title = item.code_warn;
      wrap.style.fontSize = '10px';
      wrap.style.color = '#ff8fb0';
      wrap.style.maxWidth = Math.max(40, (Number(item.w_mm) || 18) * scale) + 'px';
      wrap.style.textAlign = 'center';
    } else {
      wrap.textContent = item.rendered_text || item.text || '';
      const pxPerMm = POS.data && POS.data.page_h_mm ? (POS.data.dev_h || 160) / POS.data.page_h_mm : 8;
      wrap.style.fontSize = Math.max(7, ((Number(item.font_px) || 32) / pxPerMm) * scale) + 'px';
      wrap.setAttribute('style', wrap.getAttribute('style') + ';' + styleCss(item.style_override ? item.style : POS.style));
    }
    wrap.addEventListener('pointerdown', (ev) => {
      ev.stopPropagation();
      POS.selectedEl = item.id;
      const groupOrig = POS.groupMode
        ? (POS.elements || []).map((e) => ({ el: e, x: Number(e.x_mm) || 0, y: Number(e.y_mm) || 0 }))
        : null;
      rememberPositionEdit();
      POS.elDrag = { id: item.id, startX: ev.clientX, startY: ev.clientY,
                     origX: Number(item.x_mm) || 0, origY: Number(item.y_mm) || 0,
                     groupOrig };
      renderDesignerPanel();
      if (POS.data) renderPosition(POS.data);
    });
    lines.appendChild(wrap);
  });
}

/* تاریخچهٔ محلی فقط تا هنگام بستن یا ثبت پیش‌نمایش اعتبار دارد. */
function rememberPositionEdit() {
  if (!POS.data) return;
  /* ۱.۶۶.۱۱۹ (ریشهٔ «جایگاه را تنظیم می‌کنم ولی بعداً همان قدیمی می‌شود»):
     پرچم `savedNow` یک‌بار پس از «ثبت جایگاه» روشن می‌شد و **هیچ‌جا خاموش
     نمی‌شد**؛ پس هر ویرایشِ بعدی در همان نشست «ذخیره‌شده» حساب می‌شد و هنگام
     بستن هم هشدارِ «ثبت نشد» نمی‌آمد — کاربر فکر می‌کرد ذخیره شده، در حالی
     که آخرین تغییرش هرگز به پایتون نرسیده بود. هر ویرایش، پرچم را خاموش
     می‌کند تا وضعیت «ذخیره‌نشده» واقعی بماند. */
  POS.savedNow = false;
  POS.editRevision = (POS.editRevision || 0) + 1;
  const snapshot = JSON.stringify({x: POS.x, y: POS.y, elements: POS.elements || [],
    selectedEl: POS.selectedEl, style: POS.style, labelFont: POS.labelFont, copies: POS.copies,
    elementsEdited: Boolean(POS.elementsEdited)});
  if (!POS.undo) POS.undo = [];
  if (POS.undo[POS.undo.length - 1] !== snapshot) POS.undo.push(snapshot);
  if (POS.undo.length > 100) POS.undo.shift();
}

function undoPositionEdit() {
  if (!POS.undo || !POS.undo.length || !POS.data) return false;
  const state = JSON.parse(POS.undo.pop());
  POS.editRevision = (POS.editRevision || 0) + 1;
  POS.x = state.x; POS.y = state.y;
  POS.elements = state.elements; POS.selectedEl = state.selectedEl;
  POS.style = state.style; POS.labelFont = state.labelFont; POS.copies = state.copies;
  if ($('pos-copies')) $('pos-copies').value = POS.copies;
  POS.elementsEdited = state.elementsEdited;
  POS.savedNow = false;
  POS.data.offset = [POS.x, POS.y];
  POS.data.elements = JSON.parse(JSON.stringify(POS.elements));
  $('pos-font').value = POS.labelFont;
  POS.fontFieldTarget = null;
  renderPosition(POS.data);
  paintStyleButtons('pos');
  queuePreview(POS.x, POS.y);
  return true;
}

function renderDesignerPanel() {
  const list = $('pos-el-list');
  const editor = $('pos-el-editor');
  if (!list || !editor) return;
  const items = POS.elements || [];
  const isEls = items.length > 0;
  const bGrp = $('btn-mode-group');
  const bEls = $('btn-mode-elements');
  const badge = $('pos-mode-badge');
  if (bGrp) bGrp.classList.toggle('is-active', Boolean(POS.groupMode) || !isEls);
  if (bEls) bEls.classList.toggle('is-active', isEls && !POS.groupMode);
  if (badge) {
    badge.classList.toggle('is-elements', isEls && !POS.groupMode);
    if (!isEls) {
      badge.textContent = 'حالت: گروه (یکپارچه با یک لوکیشن)';
    } else if (POS.groupMode) {
      badge.textContent = `حالت گروه: همهٔ ${items.length} المان با هم جابه‌جا می‌شوند`;
    } else {
      badge.textContent = `حالت تکی: ویرایش هر المان جداگانه (${items.length} المان)`;
    }
  }
  list.textContent = '';
  const typeFa = { text: 'متن', qr: 'QR', barcode: 'بارکد' };
  items.forEach((item, idx) => {
    const label = `${idx + 1}. ${typeFa[item.type] || 'متن'}${item.rotation ? ` (${item.rotation}°)` : ''}`;
    const pill = el('button', 'pos-el-pill' + (item.id === POS.selectedEl ? ' active' : ''), label);
    pill.type = 'button';
    pill.addEventListener('click', () => {
      POS.selectedEl = item.id;
      renderDesignerPanel();
      if (POS.data) renderPosition(POS.data);
    });
    list.appendChild(pill);
  });
  const cur = selectedElement();
  // یک رندر عادی نباید ورودیِ در حال تایپ را پاک کند؛ اما انتخاب خط یا
  // تغییر حالت گروه/تکی حتی قبل از خروج فوکوس باید کادرها را همگام کند.
  const fieldTarget = !POS.groupMode && cur ? `element:${cur.id}` : 'group';
  const selectionChanged = POS.fontFieldTarget !== fieldTarget;
  POS.fontFieldTarget = fieldTarget;
  const fontInput = $('pos-font');
  const nonTextSelection = Boolean(!POS.groupMode && cur && cur.type !== 'text');
  const canEdit = Boolean((SESSION.can || {})[POS.kind === 'witness' ? 'witness' : 'templates']);
  if (fontInput) fontInput.disabled = !canEdit || nonTextSelection;
  document.querySelectorAll('.style-btn[data-target="pos"]').forEach((button) => { button.disabled = !canEdit || nonTextSelection; });
  if (fontInput && (selectionChanged || document.activeElement !== fontInput)) {
    fontInput.value = !POS.groupMode && cur && cur.type === 'text' ? String(cur.font_px || 32) : (POS.labelFont || '');
  }
  paintStyleButtons('pos');
  editor.hidden = !cur;
  if (!cur) return;
  if ($('el-type')) $('el-type').value = cur.type || 'text';
  if ($('el-rot')) $('el-rot').value = String(cur.rotation || 0);
  if ($('el-text') && (selectionChanged || $('el-text') !== document.activeElement)) $('el-text').value = cur.text || '';
  const isCode = cur.type === 'qr' || cur.type === 'barcode';
  if ($('el-font')) {
    $('el-font').hidden = isCode;
    if (selectionChanged || $('el-font') !== document.activeElement) $('el-font').value = cur.font_px || 32;
  }
  if ($('el-w')) {
    $('el-w').hidden = !isCode;
    if (selectionChanged || $('el-w') !== document.activeElement) $('el-w').value = cur.w_mm || 12;
  }
  if ($('el-h')) {
    $('el-h').hidden = !isCode;
    if (selectionChanged || $('el-h') !== document.activeElement) $('el-h').value = cur.h_mm || (cur.type === 'qr' ? 12 : 8);
  }
  /* ۱.۶۶.۱۰۴: جایگاه X/Y همان المان انتخاب‌شده، عددی و دقیق (درخواست صاحب
     پروژه: «دارم X Y لوکیشن نوشته‌ها رو عوض می‌کنم»). در حالت گروهی پنهان است
     چون آن‌جا جایگاه کل لیبل با کلیدها/درگ جابه‌جا می‌شود. */
  if ($('el-x')) {
    $('el-x').hidden = Boolean(POS.groupMode);
    if (selectionChanged || $('el-x') !== document.activeElement) {
      $('el-x').value = Math.round((Number(cur.x_mm) || 0) * 100) / 100;
    }
  }
  if ($('el-y')) {
    $('el-y').hidden = Boolean(POS.groupMode);
    if (selectionChanged || $('el-y') !== document.activeElement) {
      $('el-y').value = Math.round((Number(cur.y_mm) || 0) * 100) / 100;
    }
  }
}

async function refreshElementsPreview() {
  if (!POS.target || !['pass', 'fail', 'witness'].includes(POS.target.kind)) return;
  POS.elementsEdited = true;
  const revision = POS.editRevision = (POS.editRevision || 0) + 1;
  const res = await call('position_preview_elements', POS.target.kind, POS.elements || [], POS.target.sampleId, POS.target.code);
  if (revision === POS.editRevision && res && res.ok && Array.isArray(res.elements)) {
    POS.elements = res.elements;
    if (POS.data) renderPosition(POS.data);
  }
}

window.addEventListener('pointermove', (ev) => {
  if (!POS.elDrag || !POS.scale) return;
  const cur = (POS.elements || []).find((e) => e.id === POS.elDrag.id);
  if (!cur) return;
  const dx = (ev.clientX - POS.elDrag.startX) / previewPointerScale();
  const dy = -(ev.clientY - POS.elDrag.startY) / previewPointerScale();
  if (POS.elDrag.groupOrig) {
    POS.elDrag.groupOrig.forEach((g) => {
      g.el.x_mm = Math.round((g.x + dx) * 100) / 100;
      g.el.y_mm = Math.round((g.y + dy) * 100) / 100;
    });
  } else {
    cur.x_mm = Math.round((POS.elDrag.origX + dx) * 100) / 100;
    cur.y_mm = Math.round((POS.elDrag.origY + dy) * 100) / 100;
  }
  POS.elementsEdited = true;
  if (POS.data) renderPosition(POS.data);
});
window.addEventListener('pointerup', () => { POS.elDrag = null; });

function parseLineDirectiveJs(line) {
  let s = String(line || '').trim();
  let rotation = 0;
  const rm = s.match(/\bR\{\s*(-?\d+)\s*\}/i);
  if (rm) {
    const rawRot = ((Number(rm[1]) || 0) % 360 + 360) % 360;
    rotation = [0, 90, 180, 270].reduce((a, b) => (Math.abs(b - rawRot) < Math.abs(a - rawRot) ? b : a));
    s = (s.slice(0, rm.index) + ' ' + s.slice(rm.index + rm[0].length)).trim();
  }
  const cm = s.match(/\b(QR|BARCODE|BC)\{/i);
  if (cm) {
    const start = cm.index + cm[0].length;
    let depth = 1;
    let i = start;
    while (i < s.length && depth > 0) {
      if (s[i] === '{') depth += 1;
      else if (s[i] === '}') depth -= 1;
      i += 1;
    }
    if (depth === 0) {
      const inner = s.slice(start, i - 1).trim();
      const type = cm[1].toUpperCase() === 'QR' ? 'qr' : 'barcode';
      return { type, text: inner, rotation };
    }
  }
  return { type: 'text', text: s, rotation };
}

function splitTemplateUnits(text) {
  const lines = String(text || '').split(/\r?\n/);
  const result = [];
  for (let i = 0; i < lines.length; i += 1) {
    if (!lines[i].trim()) continue;
    let unit = lines[i];
    const match = unit.match(/\b(?:QR|BARCODE|BC)\{/i);
    if (match) {
      let depth = 1;
      let lineIndex = i;
      let charIndex = match.index + match[0].length;
      while (depth > 0 && lineIndex < lines.length) {
        const line = lines[lineIndex];
        while (charIndex < line.length && depth > 0) {
          if (line[charIndex] === '{') depth += 1;
          else if (line[charIndex] === '}') depth -= 1;
          charIndex += 1;
        }
        if (depth > 0) { lineIndex += 1; charIndex = 0; }
      }
      if (depth === 0) {
        unit = lines.slice(i, lineIndex + 1).join('\n');
        i = lineIndex;
      }
    }
    result.push(unit.trim());
  }
  return result;
}

function splitTemplateToElements(kind) {
  const tplNode = kind === 'witness' ? $('wit-template') : (kind === 'pass' ? $('tpl-pass') : $('tpl-fail'));
  const fontNode = kind === 'witness' ? $('wit-font') : (kind === 'pass' ? $('font-pass') : $('font-fail'));
  const raw = tplNode ? tplNode.value : '';
  const rawLines = splitTemplateUnits(raw);
  const items = rawLines.length ? rawLines : ['{serial}'];
  const pageH = (POS.data && POS.data.page_h_mm) ? POS.data.page_h_mm : 20;
  const fontPx = Number(latinDigits(fontNode ? fontNode.value : '')) || 32;
  const style = styleGet(kind) || '';
  const n = items.length;
  const step = n > 1 ? Math.min(pageH * 0.72 / (n - 1), 6) : 0;
  const startY = ((n - 1) * step) / 2;
  const now = Date.now();
  POS.elements = items.map((line, i) => {
    const parsed = parseLineDirectiveJs(line);
    return {
      id: `el_${now}_${i}`,
      type: parsed.type,
      text: parsed.text,
      x_mm: 0,
      y_mm: Math.round((startY - i * step) * 100) / 100,
      w_mm: parsed.type === 'qr' ? 12 : 18,
      h_mm: parsed.type === 'qr' ? 12 : 7,
      font_px: fontPx,
      style,
      rotation: parsed.rotation,
    };
  });
  POS.selectedEl = POS.elements[0].id;
  refreshElementsPreview();
}
if ($('btn-mode-group')) {
  $('btn-mode-group').addEventListener('click', () => {
    POS.groupMode = true;
    if (POS.data) renderPosition(POS.data);
    toast('حالت گروه: همهٔ المان‌ها با حفظ فاصله با هم جابه‌جا می‌شوند', 'ok');
  });
}
if ($('btn-mode-elements')) {
  $('btn-mode-elements').addEventListener('click', () => {
    POS.groupMode = false;
    if (!POS.elements || !POS.elements.length) { rememberPositionEdit(); splitTemplateToElements(POS.kind); }
    else if (POS.data) renderPosition(POS.data);
    toast('حالت تکی: روی هر المان کلیک کنید تا جداگانه جابه‌جا شود', 'ok');
  });
}
['el-type', 'el-rot', 'el-text', 'el-font', 'el-w', 'el-h', 'el-x', 'el-y'].forEach((id) => {
  const node = $(id);
  if (!node) return;
  const evName = node.tagName === 'SELECT' ? 'change' : 'input';
  node.addEventListener(evName, () => {
    const cur = selectedElement();
    if (!cur) return;
    if (id !== 'el-text') rememberPositionEdit();
    const numVal = parseFloat(latinDigits(String(node.value || '').trim()));
    if (id === 'el-type') cur.type = node.value;
    else if (id === 'el-rot') cur.rotation = Number.isFinite(numVal) ? numVal : 0;
    else if (id === 'el-text') cur.text = node.value;
    else if (id === 'el-font') { if (Number.isFinite(numVal) && numVal >= 6) cur.font_px = numVal; }
    else if (id === 'el-w') { if (Number.isFinite(numVal) && numVal >= 2) cur.w_mm = numVal; }
    else if (id === 'el-h') { if (Number.isFinite(numVal) && numVal >= 2) cur.h_mm = numVal; }
    else if (id === 'el-x') { cur.x_mm = Math.max(-100, Math.min(100, Number.isFinite(numVal) ? numVal : 0)); }
    else if (id === 'el-y') { cur.y_mm = Math.max(-100, Math.min(100, Number.isFinite(numVal) ? numVal : 0)); }
    POS.elementsEdited = true;
    if (id === 'el-font' && !POS.groupMode) $('pos-font').value = node.value;
    if (POS.data) renderPosition(POS.data);
    if (id === 'el-type' || id === 'el-text') refreshElementsPreview();
    /* ۱.۶۶.۱۰۴: بعد از انتخاب از منو، فوکوس به صحنه برگردد تا کلیدهای جهت‌دار
       دیگر مقدار منو را عوض نکنند و جایگاه را جابه‌جا کنند. */
    if (evName === 'change') {
      try { $('pos-stage').focus({ preventScroll: true }); } catch (err) { /* بی‌اهمیت */ }
    }
  });
});

/* مورد۲/§۲۰۰: محدودساز جایی حذف شد — کادر خط‌چین فقط راهنماست؛ کشیدن/گام
   آزاد است و فقط سقف سلامت ±۱۰۰mm جلوی مقدار افسانه‌ای را می‌گیرد. */

function queuePreview(x, y) {
  POS.pending = [x, y];
  if (POS.busy) return;
  POS.busy = true;
  (async () => {
    try {
      while (POS.pending) {
        const pending = POS.pending;
        POS.pending = null;
        const target = POS.target;
        const data = await call('position_preview', target.kind, pending[0], pending[1],
                                target.template, target.sampleId, target.code,
                                positionFont(target), styleString(POS.style), target.renderMode);
        if (target !== POS.target || $('modal-position').hidden || POS.pending) continue;
        if (data && data.ok) renderPosition(data);
        else if (data && !data.ok && data.message) say(data.message, 'err');
      }
    } finally {
      POS.busy = false;
    }
  })();
}

function validPositionCopies() {
  const value = latinDigits(String(POS.copies || '').trim());
  if (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > 100) {
    toast('تعداد چاپ باید عدد صحیح بین ۱ تا ۱۰۰ باشد.', 'err');
    return false;
  }
  POS.copies = String(Number(value));
  return true;
}

async function commitPosition() {
  if (!validPositionCopies()) return false;
  const target = POS.target;
  const data = await call('position_commit', target.kind, POS.x, POS.y,
                          target.sampleId, target.code, positionFont(target),
                          styleString(POS.style), target.renderMode, POS.copies);
  if (!data) return false;
  if (!data.ok) {
    toast(data.message || 'ثبت جایگاه ممکن نشد.', 'err');
    say(data.message || 'ثبت جایگاه ممکن نشد.', 'err');
    return false;
  }
  POS.saved = data.offset.slice();
  POS.savedNow = true;
  target.savedRenderMode = target.renderMode;
  target.savedStyle = styleString(POS.style);
  target.savedCopies = POS.copies;
  $('mode-' + target.kind).value = target.renderMode;
  if (target.kind === 'witness') {
    const row = witnessRowByKey(target.key);
    if (row) { row.render_mode = target.renderMode; row.copies = Number(POS.copies); }
  } else {
    if (PRINT.render_modes) PRINT.render_modes[target.kind] = target.renderMode;
    if (!PRINT.copies) PRINT.copies = {};
    PRINT.copies[target.kind] = POS.copies;
  }
  applyFontToBox(target, positionFont(target));
  applyStyleToSheet(target, styleString(POS.style));
  if (target.kind === 'witness') applyWitnessOffsets(data.offset);
  renderPosition(data);
  await loadPrint();
  toast(data.message, 'ok');
  say(data.message, 'ok');
  return true;
}

/* فونت ثبت‌شدهٔ مودال، همان لحظه در فیلد خود کادر صفحه می‌نشیند */
function applyFontToBox(target, font) {
  if (target.kind === 'witness') {
    $('wit-font').value = font;
    updateWitnessSummary();
    const row = witnessRowByKey(WITNESS.selected);
    if (row) {
      row.font_px = font;
      row.font_text = font ? font + 'px' : 'خودکار';
      renderWitness();
    }
    return;
  }
  const box = target.kind === 'pass' ? $('font-pass') : $('font-fail');
  if (box && box.value !== font) box.value = font;
  if (PRINT.fonts) PRINT.fonts[target.kind] = font;
  updatePanelSummaries();
  queueTemplateSave();
}

/* سبک ثبت‌شده در حالت و خلاصهٔ همان کادر به‌روز می‌شود. */
function applyStyleToSheet(target, style) {
  if (target.kind === 'witness') {
    WITNESS.style = styleString(style);
    paintStyleButtons('witness');
    updateWitnessSummary();
    const row = witnessRowByKey(WITNESS.selected);
    if (row) {
      row.style = WITNESS.style;
      row.style_text = styleLabel(WITNESS.style);
      renderWitness();
    }
    return;
  }
  if (!PRINT.styles) PRINT.styles = { pass: '', fail: '' };
  PRINT.styles[target.kind] = styleString(style);
  paintStyleButtons(target.kind);
  updatePanelSummaries();
  queueTemplateSave();
}

/* جایگاه تازهٔ کد شاهد: متنِ خواندنی، سرخط خلاصه و ستون جدول همان لحظه به‌روز می‌شوند */
function applyWitnessOffsets(offset) {
  setWitnessOffset(offset[0], offset[1]);
  const row = witnessRowByKey(WITNESS.selected);
  if (row) {
    row.offset_x_mm = String(offset[0]);
    row.offset_y_mm = String(offset[1]);
    row.offset_text = `X=${offset[0]} · Y=${offset[1]}`;
    renderWitness();
  }
}

function closePosition() {
  const unsaved = (positionDirty() || POS.elementsEdited) && !POS.savedNow;
  $('modal-position').hidden = true;
  POS.data = null;
  POS.pending = null;
  POS.elements = [];
  POS.undo = [];
  POS.editRevision = (POS.editRevision || 0) + 1;
  POS.selectedEl = null;
  POS.elementsEdited = false;
  POS.elDrag = null;
  if (unsaved) toast('تغییرات پیش‌نمایش ثبت نشد — بدون ذخیره بسته شد.', 'err');
}

async function printPositionCurrent() {
  if (!validPositionCopies()) return;
  // «چاپ همین»: همان چیزی که می‌بینید چاپ می‌شود و هیچ چیز ذخیره نمی‌شود
  const target = POS.target;
  const liveEls = (POS.elements && POS.elements.length) ? POS.elements : (POS.elementsEdited ? [] : null);
  showWait('در حال چاپ — لطفاً منتظر بمانید…');
  const data = await call('position_print', target.kind, POS.x, POS.y,
                          positionTemplate(target), target.sampleId, target.code,
                          positionFont(target), styleString(POS.style), liveEls, target.renderMode, POS.copies);
  clearWait();
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
}

/* ۱.۴۳.۱: گامِ کلید/دکمه‌های جهت — مثل درگ، محلی حساب و بعد با پیش‌نمایش تأیید می‌شود.
   درخواست صاحب پروژه: «توی پیش‌نمایش باید بشه با کلیدهای مکان‌نما متن رو جابجا کرد». */
function nudgeLocal(direction, fine) {
  if (!POS.data) return;
  const step = fine ? 0.25 : 0.5;
  const dx = direction === 'left' ? -step : direction === 'right' ? step : 0;
  const dy = direction === 'up' ? step : direction === 'down' ? -step : 0;
  const next = [Math.max(-100, Math.min(100, Math.round((POS.x + dx) * 100) / 100)),
                Math.max(-100, Math.min(100, Math.round((POS.y + dy) * 100) / 100))];
  if (next[0] === POS.x && next[1] === POS.y) return;
  rememberPositionEdit();
  POS.x = next[0];
  POS.y = next[1];
  updateReadout();
  queuePreview(POS.x, POS.y);
}

function endDrag(event) {
  if (!POS.drag) return;
  POS.drag = null;
  try { $('pos-stage').releasePointerCapture(event.pointerId); } catch (err) { /* قبلاً آزاد شده */ }
  queuePreview(POS.x, POS.y);
}

/* ============================================================ نمونه‌های شاهد */
/* ---------- «بارکد قطعه» — همان قاعدهٔ `witness_store.normalize_barcode` در پایتون ---------- */
function cleanBarcode(value) {
  return String(value === undefined || value === null ? '' : value)
    .replace(/[\u0000-\u001f\u007f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function normalizeBarcode(value) {
  return cleanBarcode(value).split(' ').join('').toUpperCase();
}

/* نمایش آفست کلی و فونت و سبک شاهد انتخاب‌شده، بدون تغییر چیدمان. */
function updateWitnessSummary() {
  const off = $('off-wit');
  if (off) {
    const xy = WITNESS.offset || [0, 0];
    off.textContent = `جایگاه (آفست کلی): X=${xy[0]}mm Y=${xy[1]}mm`;
    off.title = 'آفست کلی برگهٔ شاهد';
  }
  const summary = $('sum-wit');
  const font = $('wit-font');
  if (summary) summary.textContent = summaryText(font ? font.value : '', WITNESS.style);
}

function setWitnessOffset(x, y) {
  WITNESS.offset = [Number(x) || 0, Number(y) || 0];
  updateWitnessSummary();
}

/* Enter در فیلد بارکد (یا دکمهٔ بارکدخوان): همان کد شاهد باز می‌شود.
   هم چسباندن (Ctrl+V) و هم بارکدخوانِ کیبوردی همین مسیر را می‌روند. */
async function lookupBarcode() {
  const input = $('wit-barcode');
  if (!input) return;
  const barcode = cleanBarcode(input.value);
  input.value = barcode;
  if (!barcode) {
    toast('بارکد خالی است — بارکد لیبل را بخوانید یا بچسبانید.', 'err');
    return;
  }
  const wanted = normalizeBarcode(barcode);
  const local = WITNESS.rows.find((row) => normalizeBarcode(row.part_barcode) === wanted);
  if (local) {
    selectWitness(witnessKey(local));
    say(`کد «${local.code}» با بارکد «${local.part_barcode || barcode}» پیدا شد.`, 'ok');
    return;
  }
  const data = await call('witness_by_barcode', barcode);
  if (!data) return;
  if (data.ok && data.sample) {
    await loadWitness();
    selectWitness(witnessKey(data.sample));
    toast(data.message, 'ok');
    say(data.message, 'ok');
    return;
  }
  const hint = $('wit-barcode-hint');
  if (hint) {
    hint.textContent = `${data.message} — این بارکد با «ذخیره» برای همین کد ثبت می‌شود.`;
  }
  toast(data.message, 'err');
  say(data.message, 'err');
}

function resetBarcodeHint() {
  const hint = $('wit-barcode-hint');
  if (!hint) return;
  hint.textContent = 'با بارکدخوان (که مثل کیبورد تایپ می‌کند) یا با Ctrl+V کار می‌کند؛ '
    + 'Enter همان کد شاهد را باز می‌کند.';
}

async function loadWitness() {
  const query = $('wit-search').value.trim();
  const data = await call('witness_list', query);
  if (!data) return;
  WITNESS.query = query;
  applyWitness(data);
}

/* ۱.۴۲.۵: هویت ردیف شاهد = «کد» (یکتای دیتابیس)، نه شناسهٔ داخلی.
   چرا؟ اگر شناسه به هر دلیلی نیاید یا تکراری باشد، مقایسهٔ `row.id === selected`
   برای همهٔ ردیف‌ها درست می‌شود: هر دو ردیف «انتخاب‌شده» دیده می‌شوند و کلیک روی
   ردیف دوم همیشه ردیف اول را باز می‌کند (گزارش صاحب پروژه). با کلید کد این حالت
   اصلاً ممکن نیست. */
function witnessKey(row) {
  const code = String((row && row.code) || '').trim().toLowerCase();
  if (code) return 'c:' + code;
  const id = row && row.id;
  return (id === undefined || id === null || id === '') ? '' : 'i:' + String(id);
}

function witnessRowByKey(key) {
  if (!key) return null;
  return WITNESS.rows.find((row) => witnessKey(row) === key) || null;
}

/* شناسهٔ عددی برای پایتون: از ردیفِ خودش؛ اگر نبود null (پایتون با کد پیدا می‌کند). */
function witnessIdOf(row) {
  const id = row ? row.id : null;
  if (id === undefined || id === null || id === '') return null;
  const number = Number(id);
  return Number.isFinite(number) ? number : null;
}

function applyWitness(data) {
  WITNESS.enabled = data.enabled !== false;
  const seen = new Set();
  WITNESS.rows = (data.rows || []).filter((row) => {
    const key = witnessKey(row);
    if (!key || seen.has(key)) return false;   // ردیف بی‌کد یا تکراری قابل ویرایش نیست
    seen.add(key);
    return true;
  });
  if (WITNESS.selected && !seen.has(WITNESS.selected)) WITNESS.selected = '';
  if (data.variables && data.variables.length) WITNESS.variables = data.variables;
  if (Array.isArray(data.commands)) renderWitnessCommands(data.commands);
  if (data.default_template) WITNESS.defaultTemplate = data.default_template;
  if (!$('wit-template').value.trim() && WITNESS.defaultTemplate) {
    $('wit-template').value = WITNESS.defaultTemplate;
  }
  renderWitness();
  if (data.message) {
    toast(data.message, data.ok ? 'ok' : 'err');
    say(data.message, data.ok ? 'ok' : 'err');
  }
}

async function copyWitnessCommand(token) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(token);
    } else {
      const previous = document.activeElement;
      const field = document.createElement('textarea');
      field.value = token;
      field.style.position = 'fixed';
      field.style.opacity = '0';
      document.body.appendChild(field);
      try {
        field.select();
        if (!document.execCommand('copy')) throw new Error('copy failed');
      } finally {
        field.remove();
        if (previous && previous.focus) previous.focus();
      }
    }
    toast('کپی شد: ' + token, 'ok');
  } catch (error) {
    toast('کپی ممکن نشد؛ دستور را دستی انتخاب و کپی کنید.', 'err');
  }
}

function renderWitnessCommands(commands) {
  const container = $('wit-vars');
  if (!container) return;
  container.textContent = '';
  commands.forEach(({token, description}) => {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'chip-var';
    chip.textContent = token;
    chip.title = description + ' — کلیک: کپی · Ctrl + کلیک: راهنما';
    chip.setAttribute('aria-label', token + ' — ' + description);
    chip.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey) {
        openGuideSection(token === '{code}' || token === '{title}' ? 'witness' : 'variables', token);
      } else {
        copyWitnessCommand(token);
      }
    });
    container.appendChild(chip);
  });
}

function renderWitness() {
  const body = $('wit-rows');
  body.textContent = '';
  const rows = WITNESS.rows;
  $('wit-empty').hidden = rows.length > 0;
  rows.forEach((row) => {
    const key = witnessKey(row);
    const isSelected = Boolean(key) && key === WITNESS.selected;
    const tr = document.createElement('tr');
    tr.className = isSelected ? 'selected' : '';
    tr.dataset.witnessKey = key;
    if (isSelected) tr.setAttribute('aria-selected', 'true');
    const code = document.createElement('td');
    code.appendChild(el('span', 'code-tag', row.code || '—'));
    tr.appendChild(code);
    const barcodeCell = el('td', row.part_barcode ? 'barcode-cell' : 'muted',
      row.part_barcode || '—');
    if (row.part_barcode) barcodeCell.title = `بارکد قطعه: ${row.part_barcode}`;
    tr.appendChild(barcodeCell);
    tr.appendChild(el('td', '', row.title || '—'));
    /* ۱.۴۷.۰ و ۱.۵۲.۱: ستون‌های «جایگاه چاپ» و «فونت» در فهرست نوشته نمی‌شوند */
    tr.appendChild(el('td', 'muted', row.updated_text || '—'));
    const action = document.createElement('td');
    action.className = 'row-actions row-actions--icons';
    /* ۱.۴۵.۰ (درخواست صاحب پروژه): دکمه‌های ردیف «کلاً آیکون» شدند — با تولتیپ و
       aria-label، تا هم جا کم شود و هم مثل بقیهٔ صفحه آیکونی باشد. */
    const iconButton = (icon, title, label, handler) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'btn btn-ghost btn-icon btn-sm row-icon';
      button.title = title;
      button.setAttribute('aria-label', label);
      const svg = document.createElementNS(SVG_NS, 'svg');
      svg.setAttribute('class', 'ico');
      const use = document.createElementNS(SVG_NS, 'use');
      use.setAttribute('href', '#i-' + icon);
      svg.appendChild(use);
      button.appendChild(svg);
      button.addEventListener('click', (event) => {
        event.stopPropagation();
        handler();
      });
      return button;
    };
    const edit = iconButton('pencil', 'باز کردن این کد برای ویرایش', 'ویرایش ' + (row.code || ''),
                            () => selectWitness(key));
    const copy = iconButton('copy', 'ساخت یک کد شاهد تازه با همین تنظیمات',
                            'کپی ' + (row.code || ''), () => copyWitness(key));
    const print = iconButton('printer', 'چاپ برگهٔ همین کد', 'چاپ برگهٔ ' + (row.code || ''),
                             () => printWitness(key));
    action.appendChild(edit);
    action.appendChild(copy);
    action.appendChild(print);
    tr.appendChild(action);
    tr.title = `برای ویرایش: ${row.code || ''}`;
    tr.addEventListener('click', () => selectWitness(key));
    body.appendChild(tr);
  });
  $('wit-count').textContent = `${fa(rows.length)} کد شاهد`;
  $('wit-note').textContent = WITNESS.query ? 'نتیجهٔ جستجو' : '';
  $('wit-note-count').textContent = WITNESS.query
    ? `${fa(rows.length)} نتیجه` : `${fa(rows.length)} کد ثبت‌شده`;
  $('wit-hint').textContent = WITNESS.selected
    ? 'این کد ذخیره شده است؛ تغییرها را با «ذخیره» ثبت کنید.'
    : 'کد شاهد یکتاست؛ متن، فونت و جایگاه همین کد فقط برای برگهٔ خودش به کار می‌رود.';
}

function focusWitnessForm() {
  /* فرم ممکن است زیر جدول (پنجرهٔ باریک) یا پایین‌تر از دید باشد؛ بعد از انتخاب،
     کاربر باید ببیند چیزی باز شده است. */
  const card = $('wit-form-card');
  if (card && card.scrollIntoView) {
    try { card.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
    catch (err) { card.scrollIntoView(); }
  }
  const code = $('wit-code');
  if (code && code.focus) {
    try { code.focus({ preventScroll: true }); } catch (err) { code.focus(); }
  }
}

function selectWitness(target) {
  /* target می‌تواند «کلید ردیف» (c:کد)، شناسهٔ عددی، یا خودِ کد باشد — هر سه کار می‌کنند
     تا هیچ کلیکی بی‌اثر نماند. */
  const wanted = String(target === undefined || target === null ? '' : target).trim();
  let row = witnessRowByKey(wanted);
  if (!row && wanted) {
    row = WITNESS.rows.find((item) => String(item.id) === wanted) || null;
  }
  if (!row && wanted) {
    const lowered = wanted.toLowerCase();
    row = WITNESS.rows.find((item) => String(item.code || '').trim().toLowerCase() === lowered) || null;
  }
  if (!row) return false;
  WITNESS.selected = witnessKey(row);
  $('wit-form-title').textContent = `ویرایش برگهٔ چاپ — ${row.code}`;
  $('wit-code').value = row.code || '';
  $('wit-title').value = row.title || '';
  $('wit-font').value = row.font_px || '';
  $('mode-witness').value = row.render_mode || 'text';
  WITNESS.style = styleString(row.style);
  paintStyleButtons('witness');
  WITNESS.offset = [Number(row.offset_x_mm) || 0, Number(row.offset_y_mm) || 0];
  $('wit-barcode').value = row.part_barcode || '';
  $('wit-print-pass').checked = row.print_on_pass === undefined ? true : Boolean(Number(row.print_on_pass));
  $('wit-print-fail').checked = row.print_on_fail === undefined ? true : Boolean(Number(row.print_on_fail));
  resetBarcodeHint();
  updateWitnessSummary();
  /* متن برگه هرگز نباید با مقدار نامعلوم پاک شود (وگرنه ذخیرهٔ بعدی برگه را خالی می‌کرد) */
  if (row.template !== undefined && row.template !== null) {
    $('wit-template').value = row.template;
  }
  renderWitness();
  markSaved('witness');       // ۱.۴۶.۰: ردیفی که باز شد، «ذخیره‌شده» است
  focusWitnessForm();
  say(`کد «${row.code}» برای ویرایش باز شد — تغییرها را با «ذخیره» ثبت کنید.`, 'ok');
  return true;
}

function clearWitnessForm() {
  WITNESS.selected = '';
  $('wit-form-title').textContent = 'برگهٔ چاپ کد شاهد (تازه)';
  $('wit-code').value = '';
  $('wit-title').value = '';
  $('wit-font').value = '';
  $('mode-witness').value = 'text';
  WITNESS.style = '';
  paintStyleButtons('witness');
  WITNESS.offset = [0, 0];
  $('wit-barcode').value = '';
  $('wit-print-pass').checked = true;
  $('wit-print-fail').checked = true;
  resetBarcodeHint();
  $('wit-template').value = WITNESS.defaultTemplate || '';
  updateWitnessSummary();
  renderWitness();
  markSaved('witness');       // فرم تازه ← هشدار الکی ندهد
}

async function saveWitness(event, options) {
  if (event && event.preventDefault) event.preventDefault();
  const opts = (options && options.quiet) ? options : {};
  const current = witnessRowByKey(WITNESS.selected);
  const data = await call('witness_save', {
    id: witnessIdOf(current),
    sample_code: current ? (current.code || '') : '',
    code: $('wit-code').value,
    title: $('wit-title').value,
    font_px: $('wit-font').value.trim(),
    render_mode: $('mode-witness').value,
    style: styleString(WITNESS.style),
    /* جایگاه از پنجرهٔ «پیش‌نمایش و جایگاه» می‌آید؛ همان مقدار ثبت‌شده دوباره فرستاده
       می‌شود تا ذخیرهٔ متن، جایگاه را صفر نکند */
    offset_x_mm: String(WITNESS.offset[0]),
    offset_y_mm: String(WITNESS.offset[1]),
    part_barcode: cleanBarcode($('wit-barcode').value),
    print_on_pass: $('wit-print-pass').checked,
    print_on_fail: $('wit-print-fail').checked,
    template: $('wit-template').value,
  });
  if (!data) return false;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
  if (!data.ok) return false;
  const savedKey = witnessKey(data.sample || current);
  markSaved('witness');      // ۱.۴۶.۰: ذخیره شد
  if (opts.quiet) { await loadWitness(); if (savedKey) selectWitness(savedKey); return true; }
  await loadWitness();
  if (savedKey) selectWitness(savedKey);
  return true;
}

async function printWitness(target) {
  const wanted = (target === undefined || target === null) ? WITNESS.selected : String(target);
  let row = witnessRowByKey(wanted);
  if (!row) row = witnessRowByKey(witnessKey({ code: wanted }));   // اگر «کد خام» داده شده باشد
  if (!row) row = witnessRowByKey(WITNESS.selected);
  if (!row) {
    toast('اول یک کد شاهد را انتخاب کنید.', 'err');
    return;
  }
  const isSelected = row === witnessRowByKey(WITNESS.selected);
  const data = await call('witness_print', witnessIdOf(row), row.code || '',
                          isSelected ? $('wit-template').value : null,
                          isSelected ? $('wit-font').value.trim() : null,
                          styleString(isSelected ? WITNESS.style : row.style),
                          isSelected && $('mode-witness') ? $('mode-witness').value : (row.render_mode || null));
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
}

async function deleteWitness() {
  const row = witnessRowByKey(WITNESS.selected);
  if (!row) {
    toast('اول یک کد شاهد را انتخاب کنید.', 'err');
    return;
  }
  const ok = await askConfirm(`کد شاهد «${row.code}» حذف شود؟`,
    { title: 'حذف کد شاهد', okLabel: 'حذف کن', danger: true });
  if (!ok) return;
  const data = await call('witness_delete', witnessIdOf(row), row.code || '');
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
  if (!data.ok) return;
  clearWitnessForm();
  await loadWitness();
}

async function copyWitness(target) {
  /* ۱.۴۳.۰: کپی کردن یک نمونهٔ تنظیم‌شده (کد تازه، عنوان/متن/فونت/جایگاه یکسان)
     و بعد همان کپی برای ویرایش انتخاب می‌شود؛ نمونهٔ اصلی دست‌نخورده می‌ماند. */
  const wanted = (target === undefined || target === null) ? WITNESS.selected : String(target);
  let row = witnessRowByKey(wanted);
  if (!row) row = witnessRowByKey(witnessKey({ code: wanted }));
  if (!row) row = witnessRowByKey(WITNESS.selected);
  if (!row) {
    toast('اول یک کد شاهد را انتخاب کنید.', 'err');
    say('اول یک کد شاهد را انتخاب کنید تا از رویش کپی ساخته شود.', 'err');
    return;
  }
  const data = await call('witness_copy', witnessIdOf(row), row.code || '');
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
  if (!data.ok) return;
  const newKey = witnessKey(data.sample || { code: data.code });
  await loadWitness();
  if (newKey) selectWitness(newKey);
}

/* ============================================================ تنظیمات درایور */
async function loadDriver() {
  const data = await call('driver_summary');
  if (!data) return;
  $('drv-name').textContent = data.printer ? `«${data.printer}»` : 'پرینتری انتخاب نشده';
  setError('drv-error', data.ok ? (data.rows_error || '') : (data.message || ''));
  const list = $('drv-rows');
  list.textContent = '';
  const rows = data.rows || [];
  rows.forEach((row) => {
    list.appendChild(el('dt', '', row.label + ':'));
    list.appendChild(el('dd', '', row.value));
  });
  $('drv-empty').hidden = !(data.ok && rows.length === 0);
  setError('drv-forms-error', data.forms_error || '');
  $('drv-forms').value = (data.forms && data.forms.length) ? data.forms.join('\n') : '(هیچ فرمی گزارش نشد)';
  $('drv-note').textContent = data.note || '';
  ['btn-drv-prefs', 'btn-drv-props', 'btn-drv-test'].forEach((id) => { $(id).disabled = !data.ok; });
}

async function driverAction(name) {
  const data = await call('driver_action', name);
  if (!data) return;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
}

/* ============================================================ تنظیمات */
/* ============================================================ دیتابیس (۱.۶۶.۵۵)
   تب «دیتابیس»: انتخاب محلی/سرور، تست اتصال، انتقال داده‌ها — فقط ادمین.
   پیش‌فرض همیشه «محلی» است؛ همهٔ فراخوانی‌ها از پل desktop_api می‌آیند. */
let dbWired = false;
let dbMode = 'local';            // حالتِ نمایش‌داده‌شده (برای سؤال بک‌آپ)

function dbCfg() {
  const port = parseInt($('db-port').value, 10);
  return {
    mode: 'server',                     // فیلدهای روی صفحه برای سرورند
    host: ($('db-host').value || '').trim(),
    port: Number.isFinite(port) && port > 0 ? port : 3306,
    user: ($('db-user').value || '').trim(),
    password: $('db-pass').value || '',
    name: ($('db-name').value || '').trim(),
  };
}

function dbStatus(res) {
  const node = $('db-status');
  if (!node) return;
  const parts = [];
  if (res && res.message) parts.push(res.message);
  if (res && res.note) parts.push(res.note);
  if (res && res.safety_path) parts.push('نسخهٔ امن: ' + res.safety_path);
  node.textContent = parts.join(' — ');
  node.hidden = !parts.length;
  node.classList.toggle('error-text', Boolean(res && res.ok === false));
  if (res) toast(res.message || (res.ok ? 'انجام شد.' : 'ناموفق'),
                 res.ok ? 'ok' : 'err');
}

async function loadDb() {
  const data = await call('db_state');
  if (!data) return;
  if (data.ok === false) { dbStatus(data); return; }
  dbMode = data.mode === 'server' ? 'server' : 'local';
  $('db-mode').value = dbMode;
  $('db-host').value = data.host || '';
  $('db-port').value = String(data.port || 3306);
  $('db-user').value = data.user || '';
  $('db-pass').value = '';
  $('db-pass').placeholder = data.has_password ? 'رمز ذخیره‌شده (برای تغییر وارد کنید)' : '';
  $('db-name').value = data.name || '';
  if ($('db-path')) {
    $('db-path').textContent = 'مسیر فایل محلی: ' + (data.db_path || '');
  }
  if (dbWired) return;
  dbWired = true;
  $('db-test').addEventListener('click', async () => {
    dbStatus(await call('db_test', dbCfg()));
  });
  $('db-go-server').addEventListener('click', async () => {
    /* ۱.۶۶.۵۷: بک‌آپ (فقط از سرور) → پیدا کردن محتوای مقصد → تأیید → بازنویسی */
    let backup = true;
    if (dbMode === 'server') {
      backup = await askConfirm(
        'در حال جابجایی از سرور فعلی هستید. قبل از جابجایی، نسخهٔ امن (بک‌آپ) از سرور فعلی گرفته شود؟',
        { title: 'بک‌آپ سرور فعلی', okLabel: 'بله، بگیر',
          cancelLabel: 'نه، بدون بک‌آپ' });
    }
    const probe = await call('db_probe', 'server', dbCfg());
    if (!probe || !probe.ok) {
      dbStatus(probe || { ok: false, message: 'خواندن سرور جدید ناموفق بود.' });
      return;
    }
    const msg = probe.empty
      ? 'سرور جدید خالی است — داده‌ها ساخته شود؟'
      : `سرور جدید ${probe.tables} جدول و ${probe.rows} ردیف دارد — بازنویسی شود؟`;
    const go = await askConfirm(msg,
      { title: 'بازنویسی سرور جدید', okLabel: 'بازنویسی', danger: true });
    if (!go) {
      dbStatus({ ok: false, message: 'انصراف — جابجایی انجام نشد.' });
      return;
    }
    const res = await call('db_migrate', 'server', dbCfg(), backup);
    dbStatus(res);
    if (res && res.ok) loadDb();
  });
  $('db-go-local').addEventListener('click', async () => {
    const go = await askConfirm(
      'برنامه به دیتابیس محلی برگردد؟\n(نسخهٔ امن از دیتابیس فعلی ذخیره می‌شود)',
      { title: 'بازگشت به محلی', okLabel: 'بازگشت' });
    if (!go) return;
    const res = await call('db_migrate', 'local');
    dbStatus(res);
    if (res && res.ok) loadDb();
  });
}

async function loadSettings() {
  const data = await call('settings_state');
  if (data) applySettings(data);
}

function applySettings(data) {
  SETTINGS = data;
  /* ۱.۶۶.۹۹: شمارهٔ نسخه در سرصفحهٔ نوار کناری (گوشهٔ بالا-راست) */
  const versionBadge = $('app-version');
  if (versionBadge) versionBadge.textContent = 'نسخه ' + (data.version || '—');
  $('set-font').value = data.font_px;
  $('set-ui-zoom').value = data.ui_zoom == null ? 100 : data.ui_zoom;
  /* ۱.۶۶.۱۴۰: حالت سبک — گزینه‌ها از سرور می‌آیند و انتخاب فعلی اعمال می‌شود */
  if ($('set-ui-lite')) {
    $('set-ui-lite').value = data.ui_lite || 'auto';
    applyLite(data.ui_lite);
  }
  $('set-preview-zoom').value = data.preview_zoom == null ? 100 : data.preview_zoom;
  applyDisplayZoom(data.ui_zoom, data.preview_zoom);
  $('set-test-text').value = data.test_text || '';
  ['pass', 'fail', 'witness'].forEach((kind) => {
    $('set-default-' + kind).value = (data.default_templates || {})[kind] || '';
  });
  $('set-paper-w').value = data.paper.w;
  $('set-paper-h').value = data.paper.h;
  $('set-canvas-w').value = data.canvas.w;
  $('set-canvas-h').value = data.canvas.h;
  /* جابه‌جایی کلی چاپ (۱.۶۶.۵۳): صفر/خالی = رفتار قبلی — برگشت با صفر کردن */
  const shift = data.print_shift || {};
  $('set-shift-x').value = shift.x == null ? 0 : shift.x;
  $('set-shift-y').value = shift.y == null ? 0 : shift.y;
  $('backup-db').textContent = data.db_path || '';
  $('set-watch-limit').value = data.watch_limit || '';
  /* ۱.۶۶.۳۶ (مورد۱): روش پایش و سیاست بازیابی از سرور می‌آید */
  if ($('set-watch-method')) $('set-watch-method').value = data.watch_method || 'queue';
  /* ۱.۶۶.۱۳۴: ورود ادمین با کد گوشی — پیش‌فرض خاموش */
  const adminToken = data.admin_token || {};
  if ($('set-admin-token-mode')) $('set-admin-token-mode').value = adminToken.mode || 'off';
  if ($('admin-token-key')) $('admin-token-key').textContent = adminToken.key_hint || '';
  if ($('set-watch-recovery')) $('set-watch-recovery').value = data.watch_recovery || 'auto';
  /* ۱.۴۷.۰: گزینه‌های بازهٔ شمارش از خودِ سرور می‌آید (بدون تکرار در JS) */
  const periodSelect = $('set-stats-period');
  if (periodSelect && Array.isArray(data.stats_periods)) {
    periodSelect.textContent = '';
    data.stats_periods.forEach((option) => {
      const node = document.createElement('option');
      node.value = String(option.value);
      node.textContent = option.label;
      periodSelect.appendChild(node);
    });
  }
  if (periodSelect) periodSelect.value = String(data.stats_period == null ? 1 : data.stats_period);
  if (data.watch_limit) WATCH.limit = data.watch_limit;
  SESSION.witness_enabled = true;
  if ($('set-auto-backup')) {
    $('set-auto-backup').checked = data.auto_backup_enabled !== false;
    $('set-auto-backup-interval').value = String(data.auto_backup_interval_hours || 24);
    $('set-auto-backup-interval').disabled = !$('set-auto-backup').checked;
  }
  applyPermissions();
  renderThemes(data.themes || [], data.theme);
  refreshCanvasHint();
  markSaved('settings');      // ۱.۴۶.۰: تازه از دیتابیس آمد ← «ذخیره‌شده»
}

function renderThemes(themes, current) {
  const box = $('theme-list');
  box.textContent = '';
  themes.forEach((item) => {
    const label = el('label', 'theme-item' + (item.name === current ? ' on' : ''));
    const radio = el('input');
    radio.type = 'radio';
    radio.name = 'theme';
    radio.value = item.name;
    radio.checked = item.name === current;
    radio.addEventListener('change', () => {
      applyTheme(item.css);
      SETTINGS.theme = item.name;
      document.querySelectorAll('#theme-list .theme-item').forEach((node) => {
        node.classList.toggle('on', node.querySelector('input').value === item.name);
      });
    });
    label.appendChild(radio);
    const swatches = el('span', 'theme-swatches');
    (item.swatches || []).forEach((color) => {
      const chip = document.createElement('i');
      chip.style.background = color;
      swatches.appendChild(chip);
    });
    label.appendChild(swatches);
    const name = el('span', 'theme-name');
    name.appendChild(el('strong', '', item.label));
    name.appendChild(el('small', '', item.name));
    label.appendChild(name);
    box.appendChild(label);
  });
}

function refreshCanvasHint() {
  clearTimeout(hintTimer);
  hintTimer = setTimeout(async () => {
    const data = await call('settings_canvas_hint', $('set-paper-w').value, $('set-paper-h').value,
                            $('set-canvas-w').value, $('set-canvas-h').value);
    if (data) $('set-canvas-hint').textContent = data.message || '';
  }, 200);
}

function bumpFont(delta) {
  const input = $('set-font');
  let value = parseInt(input.value, 10);
  if (Number.isNaN(value)) value = 34;
  input.value = Math.max(6, Math.min(120, value + delta));
}

async function saveSettings(options) {
  const opts = (options && options.quiet) ? options : {};
  const data = await call('settings_save', {
    ui_zoom: $('set-ui-zoom').value.trim(),
    preview_zoom: $('set-preview-zoom').value.trim(),
    font_px: $('set-font').value.trim(),
    test_text: $('set-test-text').value,
    default_templates: { pass: $('set-default-pass').value, fail: $('set-default-fail').value,
                         witness: $('set-default-witness').value },
    paper_w_mm: $('set-paper-w').value.trim(),
    paper_h_mm: $('set-paper-h').value.trim(),
    canvas_w_mm: $('set-canvas-w').value.trim(),
    canvas_h_mm: $('set-canvas-h').value.trim(),
    print_shift_x_mm: $('set-shift-x').value.trim(),
    print_shift_y_mm: $('set-shift-y').value.trim(),
    watch_limit: $('set-watch-limit').value.trim(),
    /* ۱.۶۶.۳۶ (مورد۱): روش پایش (جدید/فعلی) + سیاست بازیابی (خودکار/دستی) */
    watch_method: $('set-watch-method') ? $('set-watch-method').value : undefined,
    admin_token_mode: $('set-admin-token-mode') ? $('set-admin-token-mode').value : undefined,
    ui_lite: $('set-ui-lite') ? $('set-ui-lite').value : undefined,
    watch_recovery: $('set-watch-recovery') ? $('set-watch-recovery').value : undefined,
    /* ۱.۴۷.۰: بازهٔ شمارش کارت آمار (۱ روز / ۷ روز / ۳۰ روز / همه) */
    stats_period: $('set-stats-period').value,
    theme: SETTINGS ? SETTINGS.theme : null,
    witness_enabled: true,
    auto_backup_enabled: $('set-auto-backup') ? $('set-auto-backup').checked : true,
    auto_backup_interval_hours: $('set-auto-backup-interval') ? Number($('set-auto-backup-interval').value || 24) : 24,
  });
  if (!data) return false;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
  if (!data.ok) return false;
  applySettings(data);
  applyLite(data.ui_lite);
  markSaved('settings');     // ۱.۴۶.۰: از حالا «ذخیره‌شده»
  if (opts.quiet) return true;
  await loadPrint();
  await refreshWatch();
  if (WATCH.last) renderWatch(WATCH.last);   // سقف تازه فوراً روی فهرست اعمال شود
  return true;
}

async function createBackup() {
  const data = await call('backup_create');
  if (!data) return;
  $('backup-info').textContent = data.ok ? `آخرین پشتیبان: ${data.path} — ${data.summary}` : data.message;
  toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message, data.ok ? 'ok' : 'err');
}

async function restoreBackup() {
  const picked = await call('backup_pick');
  if (!picked) return;
  if (!picked.ok) {
    $('backup-info').textContent = picked.message;
    toast(picked.message, 'err');
    return;
  }
  const question = 'همهٔ تنظیمات، کاربران و تاریخچهٔ فعلی با محتوای این فایل عوض می‌شود.\n'
    + 'پیش از بازگردانی، یک نسخهٔ ایمن از وضعیت فعلی خودکار ساخته می‌شود.\n\n'
    + `محتوای فایل انتخابی: ${picked.summary || ''}\n\nادامه می‌دهید؟`;
  const ok = await askConfirm(question, { title: 'بازگردانی پشتیبان', okLabel: 'بازگردانی کن',
    cancelLabel: 'انصراف', danger: true });
  if (!ok) return;
  const data = await call('backup_restore', picked.path);
  if (!data) return;
  if (!data.ok) {
    $('backup-info').textContent = data.message;
    toast(data.message, 'err');
    return;
  }
  showLogin(data.state);
  toast(data.message, data.theme_warning ? 'err' : 'ok');
}

/* ============================================================ لاگ ورود */
function buildLogFilters(filters) {
  LOGS.filters = filters;
  const select = $('log-action');
  select.textContent = '';
  filters.forEach((item) => {
    const option = document.createElement('option');
    option.value = item.value;
    option.textContent = item.label;
    select.appendChild(option);
  });
}

async function loadLogs() {
  const data = await call('login_log', $('log-search').value.trim(), $('log-action').value,
                          $('log-only-me').checked);
  if (!data) return;
  if (!LOGS.filters.length && data.filters) buildLogFilters(data.filters);
  renderLogs(data);
}

function renderLogs(data) {
  const body = $('log-rows');
  body.textContent = '';
  const rows = data.rows || [];
  $('log-empty').hidden = rows.length > 0;
  rows.forEach((row) => {
    const tr = document.createElement('tr');
    tr.className = 'static profile-row';
    /* ۱.۴۷.۰: «روی یک کلیک روی لاگ، همهٔ اطلاعات همان کاربر از سرور خوانده شود» */
    tr.dataset.user = row.username || '';
    tr.title = `پروندهٔ کامل «${row.username || ''}» را ببین`;
    tr.appendChild(el('td', 'muted', row.created_at_text || '—'));
    const who = el('td');
    who.appendChild(el('span', 'user-link', row.username || '—'));
    tr.appendChild(who);
    const action = el('td');
    action.appendChild(el('span', 'role-tag', row.action_label || row.action));
    tr.appendChild(action);
    tr.appendChild(el('td', 'muted', row.actor || '—'));
    tr.appendChild(el('td', 'muted', row.detail || '—'));
    tr.addEventListener('click', () => { openUserProfile(tr.dataset.user); });
    body.appendChild(tr);
  });
  const total = Number(data.total !== undefined ? data.total : rows.length);
  $('log-count').textContent = total > rows.length
    ? `نمایش ${fa(rows.length)} از ${fa(total)} رویداد`
    : `${fa(rows.length)} رویداد`;
}

/* ================================================ ۱.۴۷.۰ و ۱.۵۴.۱: پروندهٔ کاربر */
const PROF_STATE = { username: '', data: null, reqId: 0 };

async function openUserProfile(username) {
  const name = String(username || '').trim();
  if (!name) return;
  const reqId = ++PROF_STATE.reqId;
  const data = await call('log_user_profile', name, 0);
  if (!data || reqId !== PROF_STATE.reqId) return;
  if (!data.ok) {
    toast(data.message || 'پروندهٔ این کاربر خوانده نشد.', 'err');
    return;
  }
  PROF_STATE.username = (data.user && data.user.username) || name;
  PROF_STATE.data = data;
  if ($('prof-search')) $('prof-search').value = '';
  if ($('prof-from')) $('prof-from').value = '';
  if ($('prof-to')) $('prof-to').value = '';
  if ($('prof-result-filter')) $('prof-result-filter').value = '';
  renderUserProfile(data);
  $('modal-profile').hidden = false;
}

function profileStat(label, value, tone) {
  const box = el('div', 'prof-stat' + (tone ? ' stat--' + tone : ''));
  box.appendChild(el('span', 'prof-stat-label', label));
  box.appendChild(el('strong', '', fa(value)));
  return box;
}

function profileResultBucket(row) {
  const rawResult = String(row.result || '').trim().toLowerCase();
  const rawStatus = String(row.status || '').trim().toUpperCase();
  if (rawResult === 'witness') return 'witness';
  if (rawResult === 'duplicate') return 'dup';
  if (rawResult === 'printed') return rawStatus === 'FAIL' ? 'fail' : 'pass';
  if (rawResult === 'skipped_empty') return rawStatus === 'FAIL' ? 'fail' : 'error';
  if (rawResult === 'failed' || rawResult === 'error') return 'error';
  const tone = String(row.result_tone || '').toLowerCase();
  const label = String(row.result_label || '');
  if (tone.includes('witness') || label.includes('شاهد')) return 'witness';
  if (label.includes('FAIL')) return 'fail';
  if (label.includes('PASS')) return 'pass';
  if (tone.includes('dup') || label.includes('تکراری')) return 'dup';
  if (tone.includes('err') || tone.includes('warn') || label.includes('ناموفق') || label.includes('خطا')) return 'error';
  return '';
}

function toAsciiDigits(str) {
  return String(str || '')
    .replace(/[۰-۹]/g, (d) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)));
}

function normalizeJalaliKey(text, isEnd) {
  const s = toAsciiDigits(text).trim();
  const m = s.match(/(\d{4})[\/\-](\d{1,2})[\/\-](\d{1,2})(?:\D+(\d{1,2}):(\d{1,2}))?/);
  if (!m) return '';
  const pad = (v) => String(v).padStart(2, '0');
  const hh = m[4] !== undefined ? pad(m[4]) : (isEnd ? '23' : '00');
  const mm = m[5] !== undefined ? pad(m[5]) : (isEnd ? '59' : '00');
  return `${m[1]}/${pad(m[2])}/${pad(m[3])} ${hh}:${mm}`;
}

function profileTimeBounds() {
  const fromVal = $('prof-from') ? $('prof-from').value : '';
  const toVal = $('prof-to') ? $('prof-to').value : '';
  return [normalizeJalaliKey(fromVal, false), normalizeJalaliKey(toVal, true)];
}

function inProfileTimeRange(jalaliText, fromKey, toKey) {
  if (!fromKey && !toKey) return true;
  const rowKey = normalizeJalaliKey(jalaliText, false);
  if (!rowKey) return false;
  if (fromKey && rowKey < fromKey) return false;
  if (toKey && rowKey > toKey) return false;
  return true;
}

function profileFilterState() {
  const q = toAsciiDigits(($('prof-search') ? $('prof-search').value : '').trim().toLowerCase());
  const resFilter = $('prof-result-filter') ? $('prof-result-filter').value : '';
  const [fromKey, toKey] = profileTimeBounds();
  return { q, resFilter, fromKey, toKey };
}

function filterProfilePrints(data, state) {
  const f = state || profileFilterState();
  return (data.prints_recent || []).filter((row) => {
    if (!inProfileTimeRange(row.created_at_text, f.fromKey, f.toKey)) return false;
    if (f.resFilter && profileResultBucket(row) !== f.resFilter) return false;
    if (!f.q) return true;
    const hay = toAsciiDigits([row.created_at_text, row.result_label, row.result, row.status,
      row.unique_id, row.filename, row.printer, row.detail].join(' ').toLowerCase());
    return hay.includes(f.q);
  });
}

function filterProfileAccount(data, state) {
  const f = state || profileFilterState();
  const account = data.account || {};
  return (account.recent || []).filter((row) => {
    if (!inProfileTimeRange(row.created_at_text, f.fromKey, f.toKey)) return false;
    if (!f.q) return true;
    const hay = toAsciiDigits([row.created_at_text, row.action_label, row.action,
      row.actor, row.detail].join(' ').toLowerCase());
    return hay.includes(f.q);
  });
}

function summarizeProfilePrints(rows) {
  const out = { pass_printed: 0, fail_printed: 0, witness: 0, failed: 0, duplicates: 0, tests: 0, unique_ids: 0 };
  const ids = new Set();
  rows.forEach((row) => {
    const rawResult = String(row.result || '').trim().toLowerCase();
    const rawStatus = String(row.status || '').trim().toUpperCase();
    const uid = String(row.unique_id || '').trim();
    if (uid) ids.add(uid);
    if (rawResult === 'printed') {
      if (rawStatus === 'FAIL') out.fail_printed += 1;
      else out.pass_printed += 1;
    } else if (rawResult === 'witness') out.witness += 1;
    else if (rawResult === 'failed') out.failed += 1;
    else if (rawResult === 'duplicate') out.duplicates += 1;
  });
  out.tests = out.pass_printed + out.fail_printed;
  out.unique_ids = ids.size;
  return out;
}

function summarizeProfileAccount(rows) {
  const out = { logins: 0, failed_logins: 0, logouts: 0, password_changes: 0, total: rows.length };
  rows.forEach((row) => {
    const action = String(row.action || '');
    if (action === 'login_ok') out.logins += 1;
    else if (action === 'login_fail') out.failed_logins += 1;
    else if (action === 'logout') out.logouts += 1;
    else if (action === 'password_change') out.password_changes += 1;
  });
  return out;
}

function renderProfileStats(prints, account, suffix) {
  const stats = $('prof-stats');
  stats.textContent = '';
  const tests = Number(prints.tests || 0);
  const pass = Number(prints.pass_printed || 0);
  const fail = Number(prints.fail_printed || 0);
  const okRate = tests ? Math.round((pass / tests) * 100) : 0;
  [
    ['تست‌ها (PASS+FAIL)', tests, ''],
    ['PASS', pass, 'pass'],
    ['FAIL', fail, 'fail'],
    ['برگهٔ شاهد', Number(prints.witness || 0), 'witness'],
    ['ناموفق (خطای پرینتر)', Number(prints.failed || 0), 'warn'],
    ['تکراری', Number(prints.duplicates || 0), 'muted'],
    ['نرخ موفقیت PASS', okRate + '٪', ''],
    ['شناسهٔ یکتا', Number(prints.unique_ids || 0), ''],
  ].forEach(([label, value, tone]) => stats.appendChild(profileStat(label, value, tone)));
  $('prof-account').textContent =
    `ورود موفق: ${fa(account.logins || 0)}`
    + ` · ورود ناموفق: ${fa(account.failed_logins || 0)}`
    + ` · خروج: ${fa(account.logouts || 0)}`
    + ` · تغییر رمز: ${fa(account.password_changes || 0)}`
    + ` · کل رویدادهای حساب: ${fa(account.total || 0)}`
    + (suffix || '');
}

function renderUserProfileTables() {
  const data = PROF_STATE.data;
  if (!data) return;
  const f = profileFilterState();
  const hasPrintFilter = Boolean(f.q || f.fromKey || f.toKey || f.resFilter);
  const hasAccountFilter = Boolean(f.q || f.fromKey || f.toKey);

  const loadedPrints = data.prints_recent || [];
  const filteredPrints = filterProfilePrints(data, f);
  const totalPrints = Number((data.prints && data.prints.total_events) || loadedPrints.length);
  const printsBody = $('prof-prints');
  printsBody.textContent = '';
  const printsEmpty = $('prof-prints-empty');
  printsEmpty.hidden = filteredPrints.length > 0;
  if (!filteredPrints.length) {
    printsEmpty.textContent = loadedPrints.length
      ? 'چاپی با این فیلتر پیدا نشد.'
      : 'هنوز چاپی برای این کاربر ثبت نشده است.';
  }
  const printsNote = $('prof-prints-note');
  if (printsNote) {
    let note = `نمایش ${fa(filteredPrints.length)} از ${fa(totalPrints)}`;
    if (totalPrints > loadedPrints.length) {
      note += ` (${fa(loadedPrints.length)} مورد اخیر بارگذاری شده)`;
    }
    printsNote.textContent = note;
  }

  const pFrag = document.createDocumentFragment();
  filteredPrints.forEach((row) => {
    const tr = document.createElement('tr');
    tr.className = 'static';
    tr.appendChild(el('td', 'muted', row.created_at_text || '—'));
    const result = el('td');
    result.appendChild(el('span', 'result-tag ' + (row.result_tone || ''), row.result_label || '—'));
    tr.appendChild(result);
    tr.appendChild(el('td', 'code-cell', row.unique_id || '—'));
    tr.appendChild(el('td', 'muted', row.filename || '—'));
    tr.appendChild(el('td', 'muted', row.printer || '—'));
    pFrag.appendChild(tr);
  });
  printsBody.appendChild(pFrag);

  const account = data.account || {};
  const loadedAccount = account.recent || [];
  const filteredAccount = filterProfileAccount(data, f);
  const totalAccount = Number(account.total || loadedAccount.length);
  const accountBody = $('prof-account-rows');
  accountBody.textContent = '';
  const accountEmpty = $('prof-account-empty');
  if (accountEmpty) {
    accountEmpty.hidden = filteredAccount.length > 0;
    if (!filteredAccount.length) {
      accountEmpty.textContent = loadedAccount.length
        ? 'رویدادی با این فیلتر پیدا نشد.'
        : 'رویدادی برای این کاربر ثبت نشده است.';
    }
  }
  const accountNote = $('prof-account-note');
  if (accountNote) {
    let note = `نمایش ${fa(filteredAccount.length)} از ${fa(totalAccount)}`;
    if (totalAccount > loadedAccount.length) {
      note += ` (${fa(loadedAccount.length)} مورد اخیر بارگذاری شده)`;
    }
    accountNote.textContent = note;
  }
  const aFrag = document.createDocumentFragment();
  filteredAccount.forEach((row) => {
    const tr = document.createElement('tr');
    tr.className = 'static';
    tr.appendChild(el('td', 'muted', row.created_at_text || '—'));
    const action = el('td');
    action.appendChild(el('span', 'role-tag', row.action_label || row.action || '—'));
    tr.appendChild(action);
    tr.appendChild(el('td', 'muted', row.actor || '—'));
    tr.appendChild(el('td', 'muted', row.detail || '—'));
    aFrag.appendChild(tr);
  });
  accountBody.appendChild(aFrag);

  const shownPrintStats = hasPrintFilter ? summarizeProfilePrints(filteredPrints) : (data.prints || {});
  const shownAccountStats = hasAccountFilter ? summarizeProfileAccount(filteredAccount) : account;
  const suffix = (hasPrintFilter || hasAccountFilter)
    ? (totalPrints > loadedPrints.length ? ' · (فیلترشده از موارد اخیر)' : ' · (فیلترشده)')
    : '';
  renderProfileStats(shownPrintStats, shownAccountStats, suffix);
}

function exportUserProfileCsv() {
  const data = PROF_STATE.data;
  if (!data) return;
  const rows = filterProfilePrints(data);
  const esc = (v) => {
    const text = String(v == null ? '' : v);
    const safe = (text && '=+-@\t\r'.includes(text[0])) ? "'" + text : text;
    return '"' + safe.replace(/"/g, '""') + '"';
  };
  const lines = [['تاریخ و ساعت', 'نتیجه', 'شناسه', 'فایل', 'پرینتر'].map(esc).join(',')];
  rows.forEach((r) => lines.push([r.created_at_text, r.result_label, r.unique_id, r.filename, r.printer].map(esc).join(',')));
  const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `profile_${PROF_STATE.username || 'user'}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

function renderUserProfile(data) {
  const user = data.user || {};
  const period = data.period || {};
  $('prof-title-text').textContent = `پروندهٔ ${user.username || ''}`;
  $('prof-identity').textContent =
    `${user.role_label || '—'} · کد کاربر: ${user.code || '—'}`
    + ` · مجوزها: ${(user.permissions || []).length}`
    + ` · آخرین ورود: ${user.last_login_text || '—'}`
    + ` · عضو از: ${user.created_at_text || '—'}`
    + (period.label ? ` · بازه: ${period.label}` : '');
  renderUserProfileTables();
}

function closeUserProfile() {
  $('modal-profile').hidden = true;
}

$('btn-prof-close').addEventListener('click', closeUserProfile);
$('prof-search').addEventListener('input', renderUserProfileTables);
$('prof-from').addEventListener('input', renderUserProfileTables);
$('prof-to').addEventListener('input', renderUserProfileTables);
$('prof-result-filter').addEventListener('change', renderUserProfileTables);
$('btn-prof-csv').addEventListener('click', exportUserProfileCsv);
$('modal-profile').addEventListener('click', (event) => {
  if (event.target === $('modal-profile')) closeUserProfile();
});

/* ============================================================ کاربران */
function permissionSummary(user) {
  if (user.role === 'admin') return 'همه';
  const total = STATE.permCatalog.length || 10;
  return `${(user.permissions || []).length} از ${total}`;
}

function roleLabel(role) { return STATE.roleLabels[role] || role; }

function applyPayload(data, keepMessage) {
  if (!data) return;
  STATE.users = data.users || [];
  STATE.roles = data.roles || STATE.roles;
  STATE.roleLabels = data.role_labels || STATE.roleLabels;
  STATE.defaultsByRole = data.defaults_by_role || STATE.defaultsByRole;
  STATE.defaults = data.default_operator_permissions || STATE.defaults;
  STATE.permCatalog = data.permissions_catalog || STATE.permCatalog;
  STATE.dedupCatalog = data.dedup_catalog || STATE.dedupCatalog;
  STATE.dedupDefault = data.dedup_default || STATE.dedupDefault;
  STATE.current = data.current || STATE.current;
  STATE.actorIsAdmin = data.actor_is_admin !== false;
  STATE.actorPerms = Array.isArray(data.actor_permissions) ? data.actor_permissions : null;
  STATE.canChangeDedup = data.can_change_dedup !== false;
  STATE.visible = Array.isArray(data.visible) ? data.visible : null;
  STATE.query = typeof data.query === 'string' ? data.query : STATE.query;

  // فهرست‌های ثابت (نقش/مجوز/تکرار): اگر نقش‌های مجاز عوض شده باشد (ادمین/غیر ادمین)، بازسازی می‌شود
  if (STATE.roles.length && !$('f-role').options.length) buildRoleOptions();
  else if (STATE.roles.length && [...$('f-role').options].map((o) => o.value).join(',') !== STATE.roles.join(',')) buildRoleOptions();
  if (STATE.permCatalog.length && !$('perms').children.length) buildCheckboxes();

  if (data.session && data.session.authenticated) {
    SESSION = data.session;
    LAST_STATE = data.session;
    applyPermissions();
    renderMe();
  }

  renderRows();
  renderCounts();
  if (keepMessage && data.message) toast(data.message, data.ok ? 'ok' : 'err');
  say(data.message || 'آماده');
}

async function load(query) {
  const q = typeof query === 'string' ? query : STATE.query;
  STATE.query = q;
  const data = q ? await call('list_users', q) : await call('snapshot');
  applyPayload(data);
}

/* ------------------------------------------------------------ رندر */
function renderCounts() {
  const admins = STATE.users.filter((u) => u.role === 'admin').length;
  $('count').textContent = STATE.actorIsAdmin === false
    ? `${STATE.users.length} کاربر`
    : `${STATE.users.length} کاربر · ${admins} ادمین`;

  const shown = STATE.visible ? STATE.visible.length : STATE.users.length;
  const filtered = STATE.visible && STATE.visible.length !== STATE.users.length;
  $('search-count').textContent = filtered
    ? `${shown} از ${STATE.users.length} — فیلتر`
    : `${STATE.users.length} کاربر`;
  $('table-note').textContent = filtered ? 'نتیجهٔ جستجو' : 'همهٔ کاربران';
}

/* ساخت گره با متنِ امن: دادهٔ کاربر (نام کاربری/کد) هرگز به‌عنوان HTML تفسیر نمی‌شود. */
function renderRows() {
  const body = $('rows');
  body.textContent = '';
  const rows = STATE.visible
    ? STATE.users.filter((u) => STATE.visible.includes(u.username))
    : STATE.users;

  $('empty').hidden = rows.length > 0;

  rows.forEach((user) => {
    const tr = document.createElement('tr');
    if (STATE.selected === user.username) tr.classList.add('selected');
    tr.appendChild(el('td', '', user.username));
    const roleCell = el('td');
    roleCell.appendChild(el('span', 'role-tag', roleLabel(user.role)));
    tr.appendChild(roleCell);
    const codeCell = el('td');
    if (user.code) codeCell.appendChild(el('span', 'code-tag', user.code));
    else codeCell.textContent = '—';
    tr.appendChild(codeCell);
    /* ۱.۶۶.۳۸: سهمیهٔ چاپ تکراریِ روزانهٔ این کاربر (۰ یا خالی ← «—») */
    const quota = Number(user.dup_quota_daily || 0);
    tr.appendChild(el('td', 'muted', quota > 0 ? fa(quota) : '—'));
    tr.appendChild(el('td', 'muted', user.created_at_text || '—'));
    tr.appendChild(el('td', 'muted', user.last_login_text || '—'));
    tr.appendChild(el('td', 'muted', user.dedup_text || '—'));
    tr.appendChild(el('td', 'muted', permissionSummary(user)));
    tr.onclick = () => selectUser(user.username);
    body.appendChild(tr);
  });
}

function buildRoleOptions() {
  const select = $('f-role');
  select.textContent = '';
  STATE.roles.forEach((role) => {
    const opt = document.createElement('option');
    opt.value = role;
    opt.textContent = roleLabel(role);
    select.appendChild(opt);
  });
}

function buildPills(container, catalog) {
  container.textContent = '';
  catalog.forEach(({ key, label }) => {
    const wrap = el('label', 'pill');
    const box = el('input');
    box.type = 'checkbox';
    box.value = key;
    wrap.appendChild(box);
    wrap.appendChild(el('span', 'dot'));
    wrap.appendChild(el('span', '', label));
    box.addEventListener('change', () => wrap.classList.toggle('on', box.checked));
    container.appendChild(wrap);
  });
}

function buildCheckboxes() {
  buildPills($('perms'), STATE.permCatalog);
  buildPills($('dedup'), STATE.dedupCatalog);
}

function setPillsOnline(container, values) {
  const chosen = new Set(values || []);
  [...container.querySelectorAll('input')].forEach((box) => {
    box.checked = chosen.has(box.value);
    box.closest('.pill').classList.toggle('on', box.checked);
  });
}

function setPillsDisabled(container, disabled) {
  [...container.querySelectorAll('input')].forEach((box) => { box.disabled = disabled; });
}

function applyActorLimits(isAdminRole, isSelf) {
  const selfLocked = Boolean(isSelf && STATE.actorIsAdmin === false);
  const allowed = STATE.actorPerms ? new Set(STATE.actorPerms) : null;
  [...$('perms').querySelectorAll('input')].forEach((box) => {
    const beyond = STATE.actorIsAdmin === false && allowed && !allowed.has(box.value);
    box.disabled = Boolean(isAdminRole || selfLocked || beyond);
  });
  setPillsDisabled($('dedup'), Boolean(selfLocked || STATE.canChangeDedup === false));
  if ($('f-role')) $('f-role').disabled = selfLocked;
  if ($('f-code')) $('f-code').disabled = selfLocked;
  if ($('f-quota')) $('f-quota').disabled = selfLocked;
  if ($('btn-save')) $('btn-save').disabled = selfLocked;
  if ($('btn-delete')) $('btn-delete').disabled = selfLocked;
}

/* ------------------------------------------------------------ انتخاب */
function selectUser(username) {
  const user = STATE.users.find((u) => u.username === username);
  if (!user) return;
  const isSelf = Boolean(STATE.current
    && String(user.username || '').toLowerCase() === String(STATE.current).toLowerCase());
  STATE.selected = username;
  renderRows();
  $('form-title').textContent = 'ویرایش: ' + username;
  $('f-username').value = user.username;
  $('f-username').disabled = String(user.username || '').toLowerCase() === 'admin'
    || (isSelf && STATE.actorIsAdmin === false);
  $('f-role').value = user.role;
  $('f-code').value = user.code || '';
  $('f-quota').value = user.dup_quota_daily != null ? user.dup_quota_daily : 0;
  $('f-password').value = '';
  $('f-confirm').value = '';
  setPillsOnline($('perms'), user.role === 'admin' ? STATE.permCatalog.map((p) => p.key) : user.permissions);
  setPillsOnline($('dedup'), user.dedup_parts);
  applyActorLimits(user.role === 'admin', isSelf);
  say('کاربر «' + username + '» انتخاب شد.');
}

function clearForm() {
  STATE.selected = null;
  renderRows();
  $('form-title').textContent = 'اطلاعات کاربر';
  $('form').reset();
  $('f-username').disabled = false;
  $('f-role').value = STATE.roles[0] || 'operator';
  const defPerms = (STATE.actorIsAdmin === false && STATE.actorPerms)
    ? STATE.defaults.filter((k) => STATE.actorPerms.includes(k))
    : STATE.defaults;
  setPillsOnline($('perms'), defPerms);
  setPillsOnline($('dedup'), STATE.dedupDefault);
  applyActorLimits($('f-role').value === 'admin', false);
  say('فرم برای کاربر تازه آماده است.');
}

function checkedValues(container) {
  return [...container.querySelectorAll('input:checked')].map((box) => box.value);
}

/* ------------------------------------------------------------ عملیات */
async function saveUser() {
  const typedUsername = $('f-username').value.trim();
  if (!typedUsername) { toast('نام کاربری را بنویسید.', 'err'); return; }
  const editing = Boolean(STATE.selected);
  const data = {
    username: editing ? STATE.selected : typedUsername,
    new_username: editing ? typedUsername : undefined,
    password: $('f-password').value,
    confirm: $('f-confirm').value,
    role: $('f-role').value,
    code: $('f-code').value.trim(),
    // ۱.۶۶.۳۸: سهمیهٔ روزانهٔ چاپ تکراری (۰ یعنی بدون اجازه) — رشته هم قبول است
    dup_quota_daily: $('f-quota').value,
    permissions: checkedValues($('perms')),
    dedup_parts: checkedValues($('dedup')),
    current: STATE.current,
  };

  const result = await call(editing ? 'update_user' : 'create_user', data);
  if (!result) return;
  applyPayload(result, true);
  if (result.ok) {
    // ۱.۶۶.۱۱۸: رمز با همین «ذخیره» نوشته شد؛ کادرها خالی می‌شوند تا در
    // ذخیرهٔ بعدی دوباره فرستاده نشوند (و کاربر فکر نکند «مانده است»).
    $('f-password').value = '';
    $('f-confirm').value = '';
    STATE.selected = editing ? typedUsername : null;
    if (!editing) clearForm();
    else selectUser(typedUsername);
  }
}

async function deleteUser() {
  const username = $('f-username').value.trim();
  if (!username) { toast('اول یک کاربر را انتخاب کنید.', 'err'); return; }
  const ok = await askConfirm(`کاربر «${username}» حذف شود؟`,
    { title: 'حذف کاربر', okLabel: 'حذف کن', danger: true });
  if (!ok) return;
  const result = await call('delete_user', { username, current: STATE.current });
  if (!result) return;
  applyPayload(result, true);
  if (result.ok) clearForm();
}

/* ------------------------------------------------------------ تغییر رمز خودِ کاربر */
function openOwnPassword() {
  const user = SESSION.user || {};
  const manager = Boolean((SESSION.can || {}).manage_users);
  $('own-user').textContent = 'حساب: ' + (user.username || '');
  $('own-old-wrap').hidden = manager;
  $('own-old').value = '';
  $('own-new').value = '';
  $('own-confirm').value = '';
  setError('own-error', '');
  $('modal-password').hidden = false;
  (manager ? $('own-new') : $('own-old')).focus();
}

async function saveOwnPassword(event) {
  event.preventDefault();
  const data = await call('change_own_password', {
    old: $('own-old').value,
    new: $('own-new').value,
    confirm: $('own-confirm').value,
  });
  if (!data) return;
  if (!data.ok) { setError('own-error', data.message); return; }
  $('modal-password').hidden = true;
  toast(data.message, 'ok');
  say(data.message, 'ok');
}

/* ------------------------------------------------------------ رویدادها */
$('search').addEventListener('input', (event) => {
  const q = event.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => load(q), 150);
});
$('search').addEventListener('keydown', (event) => {
  if (event.key === 'Escape') { event.target.value = ''; load(''); }
});

$('f-role').addEventListener('change', async (event) => {
  const role = event.target.value;
  const api = API();
  const defaults = (api && api.role_defaults) ? await call('role_defaults', role) : null;
  const chosen = defaults ? defaults.permissions : (STATE.defaultsByRole[role] || []);
  setPillsOnline($('perms'), role === 'admin' ? STATE.permCatalog.map((p) => p.key) : chosen);
  setPillsDisabled($('perms'), role === 'admin');
});

$('btn-save').addEventListener('click', saveUser);
$('btn-delete').addEventListener('click', deleteUser);
$('btn-new').addEventListener('click', clearForm);
$('btn-clear').addEventListener('click', clearForm);
$('btn-refresh').addEventListener('click', () => load(STATE.query));
$('form').addEventListener('submit', (event) => { event.preventDefault(); saveUser(); });

$('btn-printers').addEventListener('click', async () => {
  showWait('در حال تازه‌سازی فهرست پرینترها — لطفاً منتظر بمانید…');
  const data = await call('refresh_printers');
  clearWait();
  if (data) applyPrint(data);
});
$('printer').addEventListener('change', async (event) => {
  const data = await call('choose_printer', event.target.value);
  if (data) { applyPrint(data); refreshWatch(); }
});
document.querySelectorAll('#dt-mode-seg .seg-btn').forEach((btn) => {
  btn.addEventListener('click', () => setDatetimeMode(btn.dataset.dt));
});
$('btn-folder').addEventListener('click', openFolderModal);
$('btn-folder-browse').addEventListener('click', browseFolder);
$('btn-folder-save').addEventListener('click', saveFolderModal);
$('btn-folder-cancel').addEventListener('click', closeFolderModal);
$('btn-folder-close').addEventListener('click', closeFolderModal);
$('folder-recursive').addEventListener('change', updateRecursiveNote);
$('modal-folder').addEventListener('click', (event) => {
  if (event.target === $('modal-folder')) closeFolderModal();
});
$('btn-open-folder').addEventListener('click', async () => {
  const data = await call('open_folder');
  if (data) applyPrint(data);
});
$('btn-print-log').addEventListener('click', async () => {
  const data = await call('open_print_log');
  if (data) { toast(data.message, data.ok ? 'ok' : 'err'); say(data.message, data.ok ? 'ok' : 'err'); }
});
$('btn-print-pass').addEventListener('click', () => printTest('pass'));
$('btn-print-fail').addEventListener('click', () => printTest('fail'));
$('btn-test-text').addEventListener('click', printTestText);
$('btn-set-test-print').addEventListener('click', printTestText);
$('btn-save-tpl').addEventListener('click', saveTemplates);

document.querySelectorAll('#tabs .tab').forEach((tab) => {
  /* ۱.۴۶.۰: showView پیش از رفتن، «ذخیره نشده» را می‌پرسد (async) */
  tab.addEventListener('click', async () => {
    if (tab.dataset.view === 'history') { HIST_BARCODE_QUERY = null; $('hist-barcode').value = ''; }
    await showView(tab.dataset.view);
  });
});
document.querySelectorAll('#set-tabs .subtab').forEach((tab) => {
  tab.addEventListener('click', () => showSub(tab.dataset.sub));
});
/* ۱.۴۵.۰: بخش‌های راهنما */
document.querySelectorAll('#guide-tabs .guide-tab').forEach((tab) => {
  tab.addEventListener('click', () => showGuide(tab.dataset.guide));
});

$('hist-from').addEventListener('input', () => renderHistory(HIST_DATA));
$('hist-to').addEventListener('input', () => renderHistory(HIST_DATA));
$('hist-search').addEventListener('input', () => {
  HIST_BARCODE_QUERY = null; $('hist-barcode').value = '';
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadHistory, 200);
});
$('hist-search').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); loadHistory(); }
  if (event.key === 'Escape') { event.target.value = ''; loadHistory(); }
});
let failReportPreviousFocus = null;
async function openFailReport(barcode) {
  /* ۱.۶۶.۶۰: گزارش خطا در خود برنامه و داخل مودال نمایش داده می‌شود؛
     پنجره یا تب جداگانه باز نمی‌کنیم. */
  const value = String(barcode || '').trim();
  if (!value) return;
  const modal = $('modal-fail-report');
  const title = $('fail-report-title');
  const status = $('fail-report-status');
  const wrap = $('fail-report-table-wrap');
  const head = $('fail-report-head');
  const body = $('fail-report-rows');
  failReportPreviousFocus = document.activeElement;
  title.textContent = 'گزارش خطاها — ' + value;
  status.textContent = 'در حال بارگذاری گزارش خطاها…';
  status.hidden = false;
  wrap.hidden = true;
  head.textContent = '';
  body.textContent = '';
  modal.hidden = false;
  $('fail-report-close').focus();

  const data = await call('history_fail_lines', value);
  if (modal.hidden) return;
  if (!data || !data.ok) {
    status.textContent = (data && data.message) || 'گزارش خطاها بارگذاری نشد.';
    return;
  }
  const lines = Array.isArray(data.rows) ? data.rows : [];
  const headers = ['مرحله', 'نوع', 'قطعه', 'ایده‌آل', 'CH+', 'CH-',
                   'STD', 'T+', 'T-', 'اندازه', 'خطا%'];
  const keys = ['step', 'type', 'device', 'ideal',
                'ch_p', 'ch_n', 'std', 't_p', 't_n', 'meas',
                'error_pct'];
  head.textContent = '';
  headers.forEach((label) => head.appendChild(el('th', '', label)));
  body.textContent = '';
  if (!lines.length) {
    const row = document.createElement('tr');
    const cell = el('td', 'fail-report-empty', 'برای این سریال خطایی ثبت نشده است.');
    cell.colSpan = headers.length;
    row.appendChild(cell);
    body.appendChild(row);
  } else {
    lines.forEach((line) => {
      const row = document.createElement('tr');
      keys.forEach((key) => {
        const value = line[key];
        const cell = el('td', '', value == null ? '' : String(value));
        if (key !== 'run_text') cell.dir = 'ltr';
        row.appendChild(cell);
      });
      body.appendChild(row);
    });
  }
  const latestRun = lines.reduce((latest, line) =>
    (!latest || Number(line.id || 0) > Number(latest.id || 0)) ? line : latest, null);
  status.textContent = lines.length
    ? `گزارش ${value} — ${fa(lines.length)} خطای یکتا — آخرین دور: ${latestRun.run_text || '—'}`
    : `گزارش ${value} — خطایی ثبت نشده است.`;
  wrap.hidden = false;
}

function closeFailReport() {
  $('modal-fail-report').hidden = true;
  if (failReportPreviousFocus && typeof failReportPreviousFocus.focus === 'function') {
    failReportPreviousFocus.focus();
  }
  failReportPreviousFocus = null;
}
$('btn-event-detail-close').addEventListener('click', closeEventDetail);
$('btn-event-detail-ok').addEventListener('click', closeEventDetail);
$('modal-event-detail').addEventListener('click', (event) => {
  if (event.target === $('modal-event-detail')) closeEventDetail();
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !$('modal-event-detail').hidden) {
    event.preventDefault();
    closeEventDetail();
  }
});

$('fail-report-close').addEventListener('click', closeFailReport);
$('modal-fail-report').addEventListener('click', (event) => {
  if (event.target === $('modal-fail-report')) closeFailReport();
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !$('modal-fail-report').hidden) {
    event.preventDefault();
    closeFailReport();
  }
});

function searchHistoryBarcode() {
  const value = $('hist-barcode').value.trim();
  if (!value) { $('hist-barcode').focus(); return; }
  clearTimeout(searchTimer);
  HIST_BARCODE_QUERY = value;
  $('hist-search').value = '';
  $('hist-from').value = ''; $('hist-to').value = '';
  loadHistory();
  openFailReport(value);
}
$('btn-hist-barcode').addEventListener('click', searchHistoryBarcode);
$('hist-barcode').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); searchHistoryBarcode(); }
});
$('btn-hist-show').addEventListener('click', loadHistory);
$('btn-hist-refresh').addEventListener('click', loadHistory);
$('btn-hist-clear').addEventListener('click', async () => {
  const ok = await askConfirm('کل تاریخچهٔ چاپ برای همیشه پاک شود؟', {
    title: 'پاک‌کردن تاریخچهٔ چاپ', okLabel: 'بله، پاک کن', cancelLabel: 'انصراف', danger: true,
  });
  if (!ok) return;
  const data = await call('history_clear');
  if (!data) return;
  say(data.message || '', data.ok ? 'ok' : 'err');
  toast(data.message || '', data.ok ? 'ok' : 'err');
  if (data.ok) loadHistory();
});
$('btn-hist-export').addEventListener('click', exportHistory);

/* آیکون‌های سبک متن در پنجرهٔ پیش‌نمایش. */
document.querySelectorAll('.style-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const prefix = btn.dataset.target;
    const flags = styleFlags(styleGet(prefix));
    flags[btn.dataset.style] = !flags[btn.dataset.style];
    styleSet(prefix, flags);
    say('سبک متن ' + stylePrefixName(prefix) + ': ' + styleLabel(styleGet(prefix)), 'ok');
  });
});

function stylePrefixName(prefix) {
  if (prefix === 'pass') return 'کادر PASS';
  if (prefix === 'fail') return 'کادر FAIL';
  if (prefix === 'witness') return 'برگهٔ شاهد';
  return 'همین کادر';
}

/* ---------- سه آیکون هدف: هر کادر پیش‌نمایش و جایگاه خودش را دارد (۱.۴۳.۰) ---------- */
$('btn-pos-pass').addEventListener('click', () => openPosition('pass'));
$('btn-pos-fail').addEventListener('click', () => openPosition('fail'));
$('btn-wit-preview').addEventListener('click', () => openPosition('witness'));

$('btn-pos-save').addEventListener('click', async () => {
  if (!validPositionCopies()) return;
  // «ثبت جایگاه»: ذخیره و بستن پیش‌نمایش (درخواست ۱.۴۲.۰) + ذخیرهٔ المان‌های مستقل (۱.۶۰.۰)
  if (POS.elementsEdited && POS.target && ['pass', 'fail', 'witness'].includes(POS.target.kind)) {
    const res = await call('position_save_elements', POS.target.kind, POS.elements || [], POS.selectedEl, POS.target.sampleId, POS.target.code);
    if (!res || !res.ok) {
      toast((res && res.message) || 'ذخیرهٔ المان‌ها ناموفق بود.', 'err');
      return;
    }
    if (res.message) toast(res.message, 'ok');
    POS.elementsEdited = false;
  }
  if (await commitPosition()) closePosition();
});
$('btn-pos-close').addEventListener('click', closePosition);
$('btn-pos-x').addEventListener('click', closePosition);
$('pos-copies').addEventListener('input', () => {
  rememberPositionEdit();
  POS.copies = $('pos-copies').value;
});
/* فونت همین کادر: عوض کن، همان لحظه در پیش‌نمایش ببین (بدون ذخیره تا «ثبت جایگاه») */
let posFontTimer = null;
$('pos-font').addEventListener('input', () => {
  if (!POS.data) return;
  const value = $('pos-font').value.trim();
  const num = Number(latinDigits(value));
  if (value && (!Number.isFinite(num) || num < 8 || num > 400)) return;
  rememberPositionEdit();
  const cur = !POS.groupMode && selectedElement();
  if (cur && cur.type !== 'text') return;
  if (cur && cur.type === 'text') {
    if (!value) return;
    cur.font_px = num;
    POS.elementsEdited = true;
    renderPosition(POS.data);
  } else {
    POS.labelFont = value;
    if (value && POS.elements && POS.elements.length) {
      POS.elements.forEach((item) => { if (item.type === 'text') item.font_px = num; });
      POS.elementsEdited = true;
      renderPosition(POS.data);
    }
    clearTimeout(posFontTimer);
    posFontTimer = setTimeout(() => queuePreview(POS.x, POS.y), 300);
  }
});
$('pos-font').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); $('pos-stage').focus(); }
});
$('modal-position').addEventListener('click', (event) => {
  if (event.target === $('modal-position')) closePosition();
});
$('btn-pos-zero').addEventListener('click', () => {
  rememberPositionEdit();
  POS.x = 0;
  POS.y = 0;
  updateReadout();
  queuePreview(0, 0);
});
$('btn-pos-print').addEventListener('click', printPositionCurrent);
$('pos-stage').addEventListener('pointerdown', (event) => {
  if (!POS.data) return;
  rememberPositionEdit();
  POS.drag = { px: event.clientX, py: event.clientY, x: POS.x, y: POS.y };
  try { $('pos-stage').setPointerCapture(event.pointerId); } catch (err) { /* مرورگر قدیمی */ }
  event.preventDefault();
});
$('pos-stage').addEventListener('pointermove', (event) => {
  if (!POS.drag) return;
  const dx = (event.clientX - POS.drag.px) / previewPointerScale();
  const dy = (event.clientY - POS.drag.py) / previewPointerScale();
  const snap = (v) => Math.max(-100, Math.min(100, Math.round(v * 2) / 2));   // اسنپ نیم‌میلی‌متری
  const next = [snap(POS.drag.x + dx), snap(POS.drag.y - dy)];                // بدون محدودساز جایی (مورد۲)
  if (next[0] === POS.x && next[1] === POS.y) return;
  POS.x = next[0];
  POS.y = next[1];
  updateReadout();
  queuePreview(POS.x, POS.y);
});
$('pos-stage').addEventListener('pointerup', endDrag);
$('pos-stage').addEventListener('pointercancel', endDrag);

let aboutPreviousFocus = null;
function closeHiddenAbout() {
  $('modal-about').hidden = true;
  if (aboutPreviousFocus && typeof aboutPreviousFocus.focus === 'function') aboutPreviousFocus.focus();
  aboutPreviousFocus = null;
}
function handleHiddenAboutKey(event) {
  if (event.key === 'Escape' && !$('modal-about').hidden) {
    event.preventDefault();
    $('modal-about').hidden = true;
    if (aboutPreviousFocus && typeof aboutPreviousFocus.focus === 'function') aboutPreviousFocus.focus();
    aboutPreviousFocus = null;
    return;
  }
  if (event.ctrlKey && event.shiftKey && event.altKey && !event.metaKey && !event.repeat && event.code === 'KeyA' && $('modal-about').hidden && !document.querySelector('.modal:not([hidden])')) {
    event.preventDefault();
    aboutPreviousFocus = document.activeElement;
    $('modal-about').hidden = false;
    $('about-close').focus();
  }
}
document.addEventListener('keydown', handleHiddenAboutKey);
$('about-close').addEventListener('click', closeHiddenAbout);
$('modal-about').addEventListener('click', (event) => {
  if (event.target === $('modal-about')) closeHiddenAbout();
});

document.addEventListener('keydown', async (event) => {
  if (event.key === 'Escape' && !$('modal-profile').hidden) { closeUserProfile(); return; }
  if (event.key === 'Escape' && !$('modal-folder').hidden) { closeFolderModal(); return; }
  if (event.key === 'Escape' && !$('modal-unsaved').hidden) { closeUnsaved('stay'); return; }
  if (event.key === 'Escape' && !$('modal-confirm').hidden) { closeConfirm(false); return; }
  if (event.key === 'Escape' && !$('modal-password').hidden) { $('modal-password').hidden = true; return; }
  if (event.key === 'Escape' && !$('modal-position').hidden) { closePosition(); return; }
  if ((event.ctrlKey || event.metaKey) && String(event.key || '').toLowerCase() === 's') {
    event.preventDefault();
    if (currentView === 'print') saveTemplates();
    else if (currentView === 'settings') saveSettings();
    else if (currentView === 'witness') saveWitness();
    else if (currentView === 'users') saveUser();
    return;
  }
  if (event.key === 'Enter' && event.ctrlKey && currentView === 'users') { event.preventDefault(); saveUser(); return; }
});

function nudgeElement(direction, fine) {
  if (POS.data && (POS.data.render_mode || 'text') !== 'text') return false;
  const els = (POS.elements && POS.elements.length) ? POS.elements : [];
  if (!els.length) return false;
  const targets = POS.groupMode ? els : (selectedElement() ? [selectedElement()] : []);
  if (!targets.length) return false;
  const step = fine ? 0.25 : 0.5;
  const dx = direction === 'left' ? -step : (direction === 'right' ? step : 0);
  const dy = direction === 'up' ? step : (direction === 'down' ? -step : 0);
  rememberPositionEdit();
  targets.forEach((el) => {
    el.x_mm = Math.round(((Number(el.x_mm) || 0) + dx) * 100) / 100;
    el.y_mm = Math.round(((Number(el.y_mm) || 0) + dy) * 100) / 100;
  });
  POS.elementsEdited = true;
  renderPosition(POS.data);
  return true;
}

/* ۱.۴۳.۱: کلیدهای مکان‌نما در فاز capture گرفته می‌شوند تا هیچ عنصری آن‌ها را
   نبلعد و «بین دکمه‌ها/صفحه» جابه‌جا نشوند؛ هدفِ فوکوس هم مهم نیست. */
window.addEventListener('keydown', (event) => {
  if ($('modal-position').hidden || !POS.data) return;
  const tag = (event.target && event.target.tagName) || '';
  /* ۱.۶۶.۱۰۴ (گزارش صاحب پروژه: «کلید چپ می‌زنم می‌ره پایین»): کلیدهای جهت‌دار
     حق منوها و کادرهای عددی را نمی‌خورند؛ قبلاً با فوکوس روی منوی «چرخش/نوع»،
     کلید چپ/راست مقدار منو را عوض می‌کرد و متن می‌چرخید — به‌نظر «جابه‌جایی
     اشتباه». حالا فقط کادرهای متنی (تایپ/کرسر) کلید را برای خودشان نگه می‌دارند. */
  const targetType = String((event.target && event.target.type) || '').toLowerCase();
  const keepsArrows = tag === 'TEXTAREA'
    || (tag === 'INPUT' && !['number', 'range', 'checkbox', 'radio'].includes(targetType));
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && String(event.key).toLowerCase() === 'z') {
    const textInput = tag === 'TEXTAREA' || (tag === 'INPUT' && !['number'].includes(event.target.type));
    if (!textInput && undoPositionEdit()) { event.preventDefault(); event.stopPropagation(); }
    return;
  }
  if (keepsArrows) return;
  const directions = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down' };
  const direction = directions[event.key];
  if (!direction) return;
  event.preventDefault();
  event.stopPropagation();
  if (nudgeElement(direction, event.ctrlKey)) return;
  nudgeLocal(direction, event.ctrlKey);
}, true);

$('wit-search').addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadWitness, 200);
});
$('wit-search').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); loadWitness(); }
  if (event.key === 'Escape') { event.target.value = ''; clearTimeout(searchTimer); loadWitness(); }
});
$('btn-wit-new').addEventListener('click', clearWitnessForm);
$('btn-wit-clear').addEventListener('click', clearWitnessForm);
$('btn-wit-refresh').addEventListener('click', loadWitness);
$('wit-form').addEventListener('submit', saveWitness);
$('btn-wit-print').addEventListener('click', () => printWitness());
$('btn-wit-delete').addEventListener('click', deleteWitness);
$('btn-wit-copy').addEventListener('click', () => copyWitness());

/* ---------- «بارکد قطعه»: بارکدخوان یا چسباندن (۱.۴۴.۰) ---------- */
$('wit-barcode').addEventListener('input', (event) => {
  /* بارکدخوان/چسباندن ممکن است Enter یا Tab ته مقدار بگذارد — همان لحظه پاک می‌شود */
  const node = event.target;
  const cleaned = node.value.replace(/[\r\n\t]/g, '');
  if (cleaned !== node.value) node.value = cleaned;
});
$('wit-barcode').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    lookupBarcode();
  }
  if (event.key === 'Escape') {
    event.target.value = '';
    resetBarcodeHint();
  }
});
$('btn-wit-scan').addEventListener('click', () => {
  const input = $('wit-barcode');
  input.value = '';
  try { input.focus({ preventScroll: true }); } catch (err) { input.focus(); }
  const hint = $('wit-barcode-hint');
  if (hint) hint.textContent = 'آمادهٔ خواندن بارکد — بارکدخوان را شلیک کنید یا بارکد را بچسبانید.';
  say('آمادهٔ خواندن بارکد لیبل — Enter همان کد شاهد را باز می‌کند.', 'ok');
});
['wit-font'].forEach((id) => {
  const node = $(id);
  if (node) node.addEventListener('input', updateWitnessSummary);
});
updateWitnessSummary();
/* ۱.۵۳.۰: تیک غیرفعال‌سازی تب نمونه‌های شاهد حذف شد؛ کنترل دسترسی از نقش کاربر است */
$('set-auto-backup').addEventListener('change', () => {
  $('set-auto-backup-interval').disabled = !$('set-auto-backup').checked;
  saveSettings();
});
$('set-auto-backup-interval').addEventListener('change', () => { saveSettings(); });

$('btn-drv-refresh').addEventListener('click', loadDriver);
$('btn-drv-prefs').addEventListener('click', () => driverAction('preferences'));
$('btn-drv-props').addEventListener('click', () => driverAction('properties'));
$('btn-drv-test').addEventListener('click', () => driverAction('test_page'));

$('btn-settings-save').addEventListener('click', saveSettings);
$('btn-font-plus').addEventListener('click', () => bumpFont(2));
$('btn-font-minus').addEventListener('click', () => bumpFont(-2));
['set-paper-w', 'set-paper-h', 'set-canvas-w', 'set-canvas-h'].forEach((id) => {
  $(id).addEventListener('input', refreshCanvasHint);
});
$('btn-backup-create').addEventListener('click', createBackup);
$('btn-backup-restore').addEventListener('click', restoreBackup);

$('log-search').addEventListener('input', () => {
  clearTimeout(logTimer);
  logTimer = setTimeout(loadLogs, 250);
});
$('log-action').addEventListener('change', loadLogs);
$('log-only-me').addEventListener('change', loadLogs);
$('btn-log-refresh').addEventListener('click', loadLogs);
$('btn-log-clear').addEventListener('click', async () => {
  const ok = await askConfirm('کل لاگ ورود و رویدادهای حساب برای همیشه پاک شود؟', {
    title: 'پاک‌کردن لاگ رویدادها', okLabel: 'بله، پاک کن', cancelLabel: 'انصراف', danger: true,
  });
  if (!ok) return;
  const data = await call('logs_clear');
  if (!data) return;
  say(data.message || '', data.ok ? 'ok' : 'err');
  toast(data.message || '', data.ok ? 'ok' : 'err');
  if (data.ok) loadLogs();
});

$('login-form').addEventListener('submit', submitLogin);
/* ۱.۶۶.۱۳۵: ورود با کد گوشی */
$('btn-token-login').addEventListener('click', startTokenLogin);
$('btn-token-new').addEventListener('click', startTokenLogin);
$('btn-token-ok').addEventListener('click', submitTokenLogin);
$('btn-token-cancel').addEventListener('click', closeTokenPanel);
$('token-code').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); submitTokenLogin(); }
});
$('login-show').addEventListener('change', (event) => {
  $('login-pass').type = event.target.checked ? 'text' : 'password';
  $('login-show-pill').classList.toggle('on', event.target.checked);
});
$('btn-recover').addEventListener('click', recoverAccess);
$('btn-logout').addEventListener('click', logout);
$('btn-own-password').addEventListener('click', openOwnPassword);
$('btn-own-cancel').addEventListener('click', () => { $('modal-password').hidden = true; });

/* پنجرهٔ تأیید (۱.۴۲.۳): دکمه‌ها، ✕، کلیک بیرون و Esc همه یک نتیجه می‌دهند */
$('btn-unsaved-save').addEventListener('click', () => closeUnsaved('save'));
$('btn-unsaved-discard').addEventListener('click', () => closeUnsaved('discard'));
$('btn-unsaved-stay').addEventListener('click', () => closeUnsaved('stay'));
$('btn-unsaved-x').addEventListener('click', () => closeUnsaved('stay'));
$('modal-unsaved').addEventListener('click', (event) => {
  if (event.target === $('modal-unsaved')) closeUnsaved('stay');
});
$('btn-confirm-ok').addEventListener('click', () => closeConfirm(true));
$('btn-confirm-cancel').addEventListener('click', () => closeConfirm(false));

/* ۱.۶۶.۳۸: سیم‌کشی پنجرهٔ «تأیید چاپ تکراری» */
document.addEventListener('keydown', handleDuplicateKeydown, true);
$('btn-dup-yes').addEventListener('click', () => {
  $('dup-step1').hidden = true;
  $('dup-step2').hidden = false;
  try { $('f-dup-user').focus(); } catch (err) { /* بی‌اهمیت */ }
});
$('btn-dup-no').addEventListener('click', () => {
  const ev = DUP.ev;
  closeDuplicate();
  markDuplicateDeclined(ev);   // نمایش «رد شده» + ثبت در لاگ
  toast('تکراری — رد شد؛ چاپی انجام نشد.', '');
});
$('btn-dup-x').addEventListener('click', () => closeDuplicate());
$('btn-dup-back').addEventListener('click', () => {
  $('dup-step2').hidden = true;
  $('dup-step1').hidden = false;
});
$('dup-step2').addEventListener('submit', confirmDuplicatePrint);
$('btn-confirm-x').addEventListener('click', () => closeConfirm(false));
$('modal-confirm').addEventListener('click', (event) => {
  if (event.target === $('modal-confirm')) closeConfirm(false);
});
$('own-form').addEventListener('submit', saveOwnPassword);

/* ------------------------------------------------------------ شروع */
function demoApi() {
  /* داده‌ی نمونه برای دیدن ظاهر بدون پل (مثلاً در مرورگر) — هیچ چیزی ذخیره نمی‌شود. */
  const perms = ['print', 'preview', 'printer', 'folder', 'templates', 'witness', 'settings',
                 'driver_settings', 'guide', 'history', 'export_csv', 'manage_users', 'view_codes'];
  const can = {};
  perms.forEach((key) => { can[key] = true; });
  const user = { username: 'admin', role: 'admin', role_label: 'ادمین', code: '00',
                 permissions: perms, last_login_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲' };
  const state = { ok: true, message: '', login_required: true, authenticated: false, user: null,
                  can: {}, remembered: 'admin', version: '1.66.138 — حالت طراحی', app_name: 'ICT Printer',
                  db_path: 'C:/Users/You/AppData/Roaming/ICTPrinter/ict_printer.db',
                  theme: 'analyzer', theme_css: {}, witness_enabled: true,
                  ui_zoom: 100, preview_zoom: 100, ui_lite: 'auto' };
  const print = { ok: true, message: '', printers: ['POSTEK C168 300s'], printer: 'POSTEK C168 300s',
                  folder: 'D:/ICT/ICT Analyzer Pro/test printer',
                  templates: { pass: 'QC PASSED\nSerial: {serial}\nDate: {date}\nUser: {user}',
                               fail: 'QC FAILED\nDate: {date}\nTime: {time}' },
                  fonts: { pass: '', fail: '' }, offsets: { pass: [0, 0], fail: [0, 0] },
                  styles: { pass: '', fail: '' },
                  style_labels: { pass: 'ساده', fail: 'ساده' },
                  recursive: false,
                  /* ۱.۴۸.۰: حالت تاریخ و ساعت (نمایشی) */
                  datetime_mode: 'as_is', datetime_modes: ['as_is', 'jalali'],
                  datetime_labels: { as_is: 'مثل حالا (میلادی)',
                                     jalali: 'شمسی و فارسی (Vazirmatn)' },
                  datetime_hints: {
                    as_is: 'تاریخ و ساعت همان‌طور که در گزارش است چاپ می‌شود: 01/05/26 · 07:28:43',
                    jalali: 'تاریخ شمسی با ارقام فارسی و فونت Vazirmatn: ۱۴۰۴/۱۰/۱۵ · ۰۷:۲۸:۴۳' },
                  variables: ['{serial}', '{date}', '{time}', '{status}', '{filename}', '{id}',
                              '{user}', '{user-code}', '{barcode}', 'QR{{serial}}', 'BARCODE{{serial}}',
                              'R{90}', '{serial,1,5}', '{date,short}', '{date,compact}', '{time,short}'], can, user };
  const events = [
    { id: 1, result: 'printed', result_label: 'چاپ PASS',
      result_hint: 'گزارش خوانده شد و متن کادر PASS روی لیبل چاپ شد.',
      filename: 'Board 1_260105_072843.txt',
      message: 'چاپ شد: Board 1_260105_072843.txt', ok: true, at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲' },
    { id: 2, result: 'duplicate', result_label: 'تکراری — چاپ نشد',
      result_hint: 'همین کد/شناسهٔ برگه قبلاً چاپ شده است؛ طبق قاعدهٔ ضدتکرار دوباره چاپ نشد.',
      filename: 'Board 1_260105_072843.txt',
      message: 'تکراری — چاپ نشد: Board 1_260105_072843.txt', ok: null, at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۴' },
  ];
  const stats = { printed: 128, pass_printed: 105, fail_printed: 23, witness: 6,
                  failed: 2, duplicates: 7, total: 143,
                  days: 1, period_label: '۱ روز — از نیمه‌شب امروز' };
  const history = [
    { created_at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲', result: 'printed', result_label: 'چاپ PASS',
      result_hint: 'گزارش خوانده شد و متن کادر PASS روی لیبل چاپ شد.',
      status: 'PASS', unique_id: '01/05/26 07:28:43', filename: 'Board 1_260105_072843.txt',
      detail: 'چاپ PASS با متن کادر PASS روی لیبل POSTEK C168 و بدون خطا انجام شد',
      printer: 'POSTEK C168 300s' },
    { created_at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۴', result: 'duplicate', result_label: 'تکراری — چاپ نشد',
      detail: 'همین شناسه قبلاً چاپ شده بود و طبق شرط ضدتکرار دوباره چاپ نشد',
      result_hint: 'همین کد/شناسهٔ برگه قبلاً چاپ شده است؛ طبق قاعدهٔ ضدتکرار دوباره چاپ نشد.',
      status: 'PASS', unique_id: '01/05/26 07:28:43', filename: 'Board 1_260105_072843.txt',
      printer: 'POSTEK C168 300s' },
    { created_at_text: '۱۴۰۵/۰۹/۱۷ — ۱۶:۴۰', result: 'failed', result_label: 'ناموفق — خطای پرینتر',
      detail: 'پرینتر خاموش بود؛ چاپ انجام نشد و با رسیدن فایل بعدی دوباره تلاش می‌شود',
      print_error: 'پرینتر «POSTEK C168 300s» آماده نیست — کابل و برق را بررسی کنید',
      result_hint: 'فایل سالم بود، ولی پرینتر خطا داد یا آماده نبود؛ چاپ انجام نشد. دلیلش در ستون «وضعیت چاپ» ثبت می‌شود — پرینتر را درست کنید و برد را دوباره بفرستید.',
      status: 'FAIL', unique_id: '02/05/26 10:00:00', filename: 'Board 2_260502_100000.txt', printer: 'POSTEK C168 300s' },
  ];
  const users = [
    { username: 'admin', role: 'admin', code: '00', permissions: perms,
      dedup_parts: ['serial', 'date', 'time'], created_at_text: '۱۴۰۵/۰۹/۱۸',
      last_login_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲', dedup_text: 'سریال + تاریخ + ساعت' },
    { username: 'tech1', role: 'maintenance', code: 'T-11', permissions: ['print', 'history'],
      dedup_parts: [], created_at_text: '۱۴۰۵/۰۹/۱۶', last_login_text: '—', dedup_text: 'خاموش' },
  ];
  const themes = [
    { name: 'analyzer', label: 'شب نئونی', swatches: ['#0b1120', '#1e293b', '#26385a', '#00f2ff', '#0072ff', '#ff7095'], css: {} },
    { name: 'teal', label: 'فیروزه‌ای', swatches: ['#0c0f13', '#1e242c', '#2b333d', '#2dd4bf', '#0f766e', '#f87171'], css: {} },
    { name: 'violet', label: 'بنفش', swatches: ['#0d0b12', '#272136', '#362f4a', '#a78bfa', '#6d28d9', '#f87171'], css: {} },
  ];
  const done = (message) => ({ ok: true, message });
  const usersPayload = () => ({ ok: true, message: '', users, current: 'admin',
    roles: ['admin', 'operator', 'maintenance', 'network', 'quality'],
    role_labels: { admin: 'ادمین', operator: 'اپراتور', maintenance: 'تعمیرات', network: 'نت', quality: 'کیفیت' },
    defaults_by_role: { admin: perms, operator: ['history', 'view_codes'], maintenance: [], network: [], quality: [] },
    default_operator_permissions: ['history', 'view_codes'],
    permissions_catalog: perms.map((key) => ({ key, label: key })),
    dedup_catalog: [{ key: 'serial', label: 'سریال' }, { key: 'date', label: 'تاریخ' }, { key: 'time', label: 'ساعت' }, { key: 'filename', label: 'نام فایل' }],
    dedup_default: ['serial', 'date', 'time'], session: Object.assign({}, state) });
  let demoUiZoom = 100, demoPreviewZoom = 100, demoUiLite = 'auto';
  /* ۱.۶۶.۱۴۱: برای دیدنِ نوار «لطفاً منتظر بمانید» در حالت طراحی:
     ICT_DEMO_PREPARING=1 — یا از کنسول: demoPreparing(true) */
  let demoPreparing = (typeof window !== 'undefined' && window.ICT_DEMO_PREPARING === '1');
  window.demoPreparing = (value) => { demoPreparing = value !== false; return demoPreparing; };
  let defaults = {pass:'QR{{user-code}\n\n18\n\n{date,short}\n\n{time,short}\n\n{serial}}\n\nQC\n\nPASS',
    fail:'QC FAILED\nDate: {date}\nTime: {time}', witness:'نمونهٔ شاهد ICT\nکد: {code}\n{title}\nتاریخ: {date}'};
  const settings = () => ({ ok: true, message: '', version: '1.66.138 — حالت طراحی', db_path: state.db_path,
    default_templates: Object.assign({}, defaults),
    ui_zoom: demoUiZoom, preview_zoom: demoPreviewZoom, ui_lite: demoUiLite,
    ui_lite_modes: [{ value: 'auto', label: 'خودکار' }, { value: 'on', label: 'روشن' },
                    { value: 'off', label: 'خاموش' }],
    printer: print.printer, font_px: 34, test_text: 'ICT Printer\nچاپ آزمایشی موفق بود',
    paper: { w: '40', h: '30', saved: true, detected: [40, 30] }, canvas: { w: '', h: '' },
    theme: 'analyzer', themes, witness_enabled: true, watch_limit: 15,
    watch_method: 'queue', watch_recovery: 'auto',
    backup: { default_name: 'ict_printer_backup_20261209_081200.db', dir: 'C:/Users/You/AppData/Roaming/ICTPrinter' } });
  const position = (kind, x, y, code, font) => {
    const ox = x === null || x === undefined ? 0 : x;
    const oy = y === null || y === undefined ? 0 : y;
    const sheet = kind === 'witness'
      ? { label: 'کد شاهد ' + (code || 'W-001'), sample_code: code || 'W-001', sample_id: 1 }
      : { label: kind === 'fail' ? 'کادر FAIL' : 'کادر PASS' };
    return Object.assign(sheet, { ok: true, kind, offset: [ox, oy], room: [-10, 10, -10, 10], paper_w_mm: 40, paper_h_mm: 30,
      canvas_w_mm: 60, canvas_h_mm: 50, page_w_mm: 40, page_h_mm: 30, dev_w: 320, dev_h: 240,
      using_driver_area: false, physical: null, off_page: false, font_mm: 3.2, line_step_mm: 4,
      font_px: Number(font) || 34, style: styleString(POS.style),
      lines: [{ x_mm: 4 + ox, y_mm: 8 - oy, w_mm: 24,
                text: kind === 'fail' ? 'QC FAILED' : (kind === 'witness' ? 'نمونهٔ شاهد ICT' : 'QC PASSED'), ok: true },
              { x_mm: 4 + ox, y_mm: 14 - oy, w_mm: 20, text: 'Date: 01/05/26', ok: true },
              { x_mm: 4 + ox, y_mm: 20 - oy, w_mm: 18, text: 'User: 00', ok: true }] });
  };
  const witnessRows = [
    { id: 1, code: 'W-001', title: 'نمونهٔ مرجع خط ۲', font_px: '26', style: 'bold',
      style_text: 'ضخیم',
      offset_x_mm: '1', offset_y_mm: '0', font_text: '26px', offset_text: 'X=1 · Y=0',
      updated_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۲۰',
      template: 'نمونهٔ شاهد ICT\nکد: {code}\n{title}\nتاریخ: {date}' },
    { id: 2, code: 'W-002', title: 'نمونهٔ مرجع خط ۵', font_px: '', style: '',
      style_text: 'ساده',
      offset_x_mm: '0', offset_y_mm: '2', font_text: 'خودکار', offset_text: 'X=0 · Y=2',
      updated_text: '۱۴۰۵/۰۹/۱۷ — ۱۶:۴۵',
      template: 'نمونهٔ شاهد ICT\nکد: {code}\n{title}' },
  ];
  const witnessPayload = () => ({ ok: true, message: '', enabled: true, printer: print.printer,
    rows: witnessRows, count: witnessRows.length, total: witnessRows.length, query: '',
    variables: ['{code}', '{title}', '{barcode}', '{date}', '{time}', '{USER}', '{USER-CODE}'],
    commands: [
      ['{code}', 'کد همین نمونهٔ شاهد'], ['{title}', 'عنوان همین نمونهٔ شاهد'],
      ['{barcode}', 'بارکد قطعهٔ ثبت‌شده برای همین شاهد'], ['{date}', 'تاریخ چاپ'],
      ['{time}', 'ساعت چاپ'], ['{USER}', 'نام کاربری اپراتور'], ['{USER-CODE}', 'کد کاربر اپراتور'],
      ['{barcode,2,10}', 'برش بارکد از نویسهٔ دوم تا دهم، شامل هر دو'],
      ['{date,short}', 'تاریخ کوتاه'], ['{date,compact}', 'تاریخ بدون جداکننده'],
      ['{time,short}', 'ساعت و دقیقه بدون ثانیه'], ['QR{{barcode}}', 'تولید QR از بارکد قطعه'],
      ['BARCODE{{barcode}}', 'بارکد خطی Code 128؛ فقط نویسه‌های ASCII'],
      ['R{90}', 'چرخش متن یا کد همان خط به اندازهٔ ۹۰ درجه'],
    ].map(([token, description]) => ({token, description})),
    default_template: defaults.witness,
    font_px: 34 });
  return {
    app_state: () => Object.assign({}, state),
    token_info: () => ({ ok: true, token: { mode: 'off', enabled: false, key_found: false,
                                             key_hint: '', challenge_seconds: 60 } }),
    token_challenge: () => ({ ok: true, challenge: '4802', seconds: 60 }),
    token_login: () => ({ ok: false, message: 'حالت نمایش طراحی — کد پذیرفته نمی‌شود.' }),
    login: (username) => {
      /* ۱.۶۶.۱۳۸: در حالت طراحی، «operator» نقشِ غیرادمین می‌گیرد تا پنهان‌شدنِ
         تبِ «ورود ادمین» هم قابل دیدن/آزمودن باشد. */
      const asOperator = /operator|supervisor|اپراتور|سرپرست/i.test(String(username || ''));
      const who = asOperator
        ? { username: String(username || 'operator'), role: 'operator', role_label: 'اپراتور',
            code: '10', permissions: perms.filter((key) => key !== 'manage_users'),
            last_login_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲' }
        : user;
      state.authenticated = true; state.user = who; state.can = can;
      return { ok: true, message: 'خوش آمدید ' + username, user: who,
               state: Object.assign({}, state, { user: who }) };
    },
    logout: () => {
      state.authenticated = false; state.user = null; state.can = {};
      return { ok: true, message: 'از حساب خارج شدید.', state: Object.assign({}, state) };
    },
    change_own_password: () => done('رمز عوض شد.'),
    recover_access: () => done('انجام شد — با admin / admin وارد شوید.'),
    print_state: () => Object.assign({}, print),
    refresh_printers: () => Object.assign({}, print, { message: 'فهرست پرینترها تازه شد.' }),
    choose_printer: (name) => { print.printer = name; return Object.assign({}, print, { message: 'پرینتر انتخاب شد: ' + name }); },
    pick_folder: () => Object.assign({}, print, { message: 'پوشهٔ گزارش‌ها ثبت شد.' }),
    set_folder: () => Object.assign({}, print, { message: 'پوشهٔ گزارش‌ها ثبت شد.' }),
    open_folder: () => Object.assign({}, print, { message: 'پوشه باز شد.' }),
    save_templates: (payload) => {
      if (payload.pass_template !== undefined) print.templates.pass = payload.pass_template;
      if (payload.fail_template !== undefined) print.templates.fail = payload.fail_template;
      return Object.assign({}, print, { message: 'قالب‌ها ذخیره شد.' });
    },
    set_datetime_mode: (mode) => {
      const chosen = mode === 'jalali' ? 'jalali' : 'as_is';
      return Object.assign({}, print, { datetime_mode: chosen,
        message: chosen === 'jalali'
          ? 'تاریخ و ساعت: شمسی و فارسی (Vazirmatn)'
          : 'تاریخ و ساعت: مثل حالا (میلادی)' });
    },
    watch_set_recursive: (on) => {
      print.recursive = Boolean(on);
      return Object.assign({}, print, {
        recursive: print.recursive,
        message: print.recursive
          ? 'از حالا زیرپوشه‌های این مسیر هم بررسی می‌شوند.'
          : 'از حالا فقط خودِ همین پوشه بررسی می‌شود.' });
    },
    print_test: (kind) => Object.assign({}, print, { message: 'چاپ تست ' + String(kind).toUpperCase() + ' ارسال شد' }),
    print_test_text: () => Object.assign({}, print, { message: 'چاپ آزمایشی ارسال شد' }),
    open_print_log: () => done('فایل لاگ باز شد.'),
    watch_events: (after) => ({ ok: true, message: 'در حال پایش خودکار پوشه: ' + print.folder, watching: true,
      folder: print.folder, printer: print.printer, stats, seq: 2,
      /* ۱.۶۶.۱۴۱: همان شکلِ سرور — نوار «لطفاً منتظر بمانید» در حالت طراحی */
      preparing: demoPreparing, limit: 15, latency_ms: 180,
      busy: demoPreparing
        ? { active: true, kind: 'preparing', pending: 0, running: 0,
            label: 'در حال آماده‌سازی پوشهٔ گزارش‌ها — لطفاً منتظر بمانید…' }
        : { active: false, kind: '', pending: 0, running: 0, label: '' },
      events: Number(after) > 0 ? [] : events }),
    history_list: (query) => ({ ok: true, rows: history.filter((r) => !query || r.filename.includes(query)),
      query, count: history.length, stats }),
    history_barcode: (query) => ({ ok: true, barcode_mode: true, query, rows: history.filter((r) => r.serial === query), stats }),
    history_stats: () => ({ ok: true, stats }),
    export_csv: () => done('تاریخچه در فایل print_history.csv ذخیره شد.'),
    settings_state: settings,
    default_templates_state: () => ({ok:true, templates:Object.assign({}, defaults)}),
    settings_save: (payload) => { demoUiZoom = Number(payload.ui_zoom) || 100; demoPreviewZoom = Number(payload.preview_zoom) || 100;
      if (payload.ui_lite) demoUiLite = payload.ui_lite;
      defaults = Object.assign({}, payload.default_templates || defaults);
      return Object.assign(settings(), { message: 'تنظیمات ذخیره شد.' }); },
    settings_canvas_hint: () => ({ ok: true, min_w: 60, min_h: 50, canvas_w: 60, canvas_h: 50, room_x: 10,
      message: 'حداقل 60 × 50 — فعلی 60 × 50 (حرکت 10 میلی‌متر هر طرف)' }),
    backup_create: () => ({ ok: true, message: 'پشتیبان ساخته شد.', path: 'D:/backups/ict_printer_backup.db',
      summary: '3 کاربر · 137 رکورد تاریخچه · 12 تنظیم · 96 کیلوبایت' }),
    backup_pick: () => ({ ok: true, path: 'D:/backups/ict_printer_backup.db',
      summary: '3 کاربر · 137 رکورد تاریخچه · 12 تنظیم · 96 کیلوبایت' }),
    backup_restore: () => { state.authenticated = false; state.user = null; state.can = {};
      return { ok: true, message: 'بازگردانی انجام شد.', state: Object.assign({}, state) }; },
    position_preview: (kind, x, y, template, sampleId, code, font) =>
      position(kind, x, y, code, font),
    position_commit: (kind, x, y, sampleId, code, font) =>
      Object.assign(position(kind, x, y, code, font), { message: 'جایگاه ثبت شد.' }),
    position_print: (kind, x, y, template, sampleId, code, font) => ({ ok: true, kind,
      message: `چاپ ${kind === 'witness' ? ('برگهٔ ' + (code || 'کد شاهد')) : String(kind).toUpperCase()}`
        + ' با جایگاه فعلی ارسال شد — چیزی ذخیره نشد.' }),
    witness_list: (query) => Object.assign(witnessPayload(), {
      query: query || '',
      rows: witnessRows.filter((row) => !query
        || row.code.includes(query) || row.title.includes(query)) }),
    witness_save: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ کدی ذخیره نمی‌شود.' }),
    witness_delete: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ کدی حذف نمی‌شود.' }),
    witness_print: () => done('برگهٔ شاهد به پرینتر ارسال شد (نمایش طراحی).'),
    witness_copy: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ نسخه‌ای کپی نمی‌شود.' }),
    witness_set_font: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ فونتی ذخیره نمی‌شود.' }),
    position_nudge: (kind, direction, fine, x, y, sampleId, code) => {
      const step = fine ? 0.25 : 0.5;
      const map = { left: [-step, 0], right: [step, 0], up: [0, step], down: [0, -step] };
      const delta = map[direction] || [0, 0];
      return position(kind, (x || 0) + delta[0], (y || 0) + delta[1], code);
    },
    driver_summary: () => ({ ok: true, printer: print.printer,
      rows: [{ label: 'فرم پیش‌فرض', value: 'User (40×30 میلی‌متر)' }, { label: 'کیفیت چاپ', value: '300 dpi' }],
      rows_error: '', forms: ['User — 40×30 میلی‌متر', 'A4 — 210×297 میلی‌متر'], forms_error: '',
      empty_hint: '', note: 'ابعاد لیبل (Paper size) از «تنظیمات ← چاپ و ابعاد» تنظیم می‌شود.' }),
    driver_action: () => done('پنجرهٔ ویندوز باز شد.'),
    log_user_profile: (name) => ({
      ok: true, message: '',
      user: { username: name || 'admin', role: 'admin', role_label: 'ادمین',
              code: 'A-1', permissions: ['print', 'history', 'settings'],
              created_at_text: '۱۴۰۴/۰۱/۰۲ ۰۸:۱۰', last_login_text: '۱۴۰۵/۰۹/۱۸ ۰۸:۱۲',
              exists: true },
      prints: { user: name || 'admin', tests: 4, pass_printed: 2, fail_printed: 2,
                witness: 1, failed: 1, duplicates: 1, errors: 0, skipped_empty: 0,
                printed: 4, total_events: 7, unique_ids: 6,
                first_at: '2026-12-03T08:00:00', last_at: '2026-12-09T09:00:00',
                printers: [{ printer: 'POSTEK', count: 7 }],
                recent_days: [{ date: '2026-12-03', count: 1 }, { date: '2026-12-04', count: 1 },
                              { date: '2026-12-05', count: 1 }, { date: '2026-12-06', count: 1 },
                              { date: '2026-12-07', count: 1 }, { date: '2026-12-08', count: 1 },
                              { date: '2026-12-09', count: 1 }],
                recent: [] },
      account: { actions: { login_ok: 2, login_fail: 1, logout: 1, password_change: 0 },
                 logins: 2, failed_logins: 1, logouts: 1, password_changes: 0, total: 4,
                 recent: [
                   { created_at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲', action: 'login_ok', action_label: 'ورود موفق', actor: '', detail: '' },
                   { created_at_text: '۱۴۰۵/۰۹/۱۷ — ۱۶:۴۰', action: 'logout', action_label: 'خروج', actor: '', detail: '' },
                   { created_at_text: '۱۴۰۵/۰۹/۱۵ — ۰۹:۱۰', action: 'login_fail', action_label: 'ورود ناموفق', actor: '', detail: 'wrong_password' },
                   { created_at_text: '۱۴۰۵/۰۹/۱۲ — ۰۸:۰۰', action: 'login_ok', action_label: 'ورود موفق', actor: '', detail: '' },
                 ] },
      prints_recent: [
        { created_at_text: '۱۴۰۵/۰۹/۱۸ — ۰۹:۰۲', result: 'printed', status: 'PASS', result_label: 'چاپ PASS', result_tone: 'ok', unique_id: 'SN-1007', filename: 'r7.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۷ — ۱۵:۴۵', result: 'printed', status: 'FAIL', result_label: 'چاپ FAIL', result_tone: 'ok', unique_id: 'SN-1006', filename: 'r6.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۶ — ۱۲:۲۰', result: 'witness', status: 'WITNESS', result_label: 'چاپ برگهٔ شاهد', result_tone: 'ok', unique_id: 'W-01', filename: 'w1.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۵ — ۱۰:۱۱', result: 'duplicate', status: 'PASS', result_label: 'تکراری — چاپ نشد', result_tone: 'warn', unique_id: 'SN-1001', filename: 'r5.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۴ — ۰۹:۳۰', result: 'failed', status: 'PASS', result_label: 'چاپ نشد — خطای پرینتر', result_tone: 'err', unique_id: 'SN-1004', filename: 'r4.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۳ — ۱۱:۰۰', result: 'printed', status: 'FAIL', result_label: 'چاپ FAIL', result_tone: 'ok', unique_id: 'SN-1002', filename: 'r2.txt', printer: 'POSTEK' },
        { created_at_text: '۱۴۰۵/۰۹/۱۲ — ۰۸:۰۵', result: 'printed', status: 'PASS', result_label: 'چاپ PASS', result_tone: 'ok', unique_id: 'SN-1001', filename: 'r1.txt', printer: 'POSTEK' },
      ],
      period: { days: 0, label: 'همهٔ تاریخچه (بدون صفر شدن)' },
    }),
    login_log: (search, action) => ({ ok: true, query: search, action, only_me: false,
      filters: [{ label: 'همهٔ رویدادها', value: '' }, { label: 'ورود موفق', value: 'login_ok' },
                { label: 'ورود ناموفق', value: 'login_fail' }, { label: 'خروج', value: 'logout' }],
      rows: [{ created_at_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲', username: 'admin', action: 'login_ok',
               action_label: 'ورود موفق', actor: '', detail: '' },
             { created_at_text: '۱۴۰۵/۰۹/۱۷ — ۱۶:۴۰', username: 'operator', action: 'login_fail',
               action_label: 'ورود ناموفق', actor: '', detail: 'wrong_password' }]
        .filter((r) => !action || r.action === action) }),
    snapshot: () => usersPayload(),
    list_users: (query) => Object.assign(usersPayload(), {
      visible: users.map((u) => u.username).filter((n) => !query || n.includes(query)),
      query, total: users.length }),
    role_defaults: (role) => ({ ok: true, role, permissions: role === 'admin' ? perms : ['history', 'view_codes'] }),
    create_user: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ کاربری ساخته نمی‌شود.' }),
    update_user: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ تغییری ذخیره نمی‌شود.' }),
    change_password: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ رمزی عوض نمی‌شود.' }),
    delete_user: () => ({ ok: false, message: 'حالت نمایش طراحی است؛ کاربری حذف نمی‌شود.' }),
  };
}

async function boot() {
  if (booted) return;
  booted = true;
  if (API()) {
    demoMode = false;
    const state = await call('app_state');
    if (!state) return;
    applyTheme(state.theme_css);
    applyDisplayZoom(state.ui_zoom, state.preview_zoom);
    applyLite(state.ui_lite);
    if (state.authenticated) await enterApp(state);
    else showLogin(state);
    return;
  }
  demoMode = true;
  DEMO = demoApi();
  showLogin(await call('app_state'));
  say('برای کار واقعی: python Printer\\Code\\ui_launcher.py — این‌جا هر نام کاربری و رمزی وارد کنید.', 'idle');
}

if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener('pywebviewready', boot);
setTimeout(boot, 400);

// بازچینی محلی پیش‌نمایش بدون ذخیره یا تغییر هندسهٔ چاپ.
let resizePreviewTimer = null;
window.addEventListener('resize', () => {
  clearTimeout(resizePreviewTimer);
  resizePreviewTimer = setTimeout(() => {
    if (POS.data && !$('modal-position').hidden && !POS.drag && !POS.elDrag)
      renderPosition(Object.assign({}, POS.data, { offset: [POS.x, POS.y] }));
  }, 100);
});
