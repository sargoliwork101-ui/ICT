/* -------------------------------------------------------------------
   ICT Printer — منطق رابط (فقط نمایش؛ هیچ منطق تجاری این‌جا بازنویسی نشده)
   داده‌ها از پل pywebview می‌آیند:  window.pywebview.api.<method>(...)
   بدون پل (حالت نمایش طراحی) با داده‌ی نمونه کار می‌کند تا ظاهر قابل بررسی باشد.
   ------------------------------------------------------------------- */
'use strict';

const $ = (id) => document.getElementById(id);
const API = () => (window.pywebview && window.pywebview.api) || null;

let STATE = {
  users: [],
  visible: null,
  roles: [], roleLabels: {}, defaultsByRole: {}, defaults: [],
  permCatalog: [], dedupCatalog: [], dedupDefault: [],
  current: '', selected: null, query: '',
};
let PRINT = { printers: [], printer: '', folder: '', templates: { pass: '', fail: '' },
              fonts: { pass: '', fail: '' }, offsets: { pass: [0, 0], fail: [0, 0] },
              variables: [], can: {}, user: {} };
let toastTimer = null;

/* ------------------------------------------------------------ کمکی */
function toast(text, kind) {
  const el = $('toast');
  el.textContent = text;
  el.className = 'toast ' + (kind || '');
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 3200);
}

function say(text) { $('status').textContent = text; }

function permissionSummary(user) {
  if (user.role === 'admin') return 'همه';
  const total = STATE.permCatalog.length || 9;
  return `${(user.permissions || []).length} از ${total}`;
}

function roleLabel(role) { return STATE.roleLabels[role] || role; }

/* ------------------------------------------------------------ داده */
async function call(method, arg) {
  const api = API();
  if (!api || typeof api[method] !== 'function') {
    say('پل pywebview در دسترس نیست — این فقط نمایش طراحی است.');
    return null;
  }
  try {
    return await api[method](arg);
  } catch (err) {
    toast('خطا: ' + (err && err.message ? err.message : err), 'err');
    return null;
  }
}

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
  STATE.visible = Array.isArray(data.visible) ? data.visible : null;
  STATE.query = typeof data.query === 'string' ? data.query : STATE.query;

  if (!STATE.roles.length) buildRoleOptions();
  if (!STATE.permCatalog.length) buildCheckboxes();

  $('me').textContent = STATE.current ? 'کاربر: ' + STATE.current : 'وضعیت: مهمان';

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
  $('count').textContent = `${STATE.users.length} کاربر · ${admins} ادمین`;

  const shown = STATE.visible ? STATE.visible.length : STATE.users.length;
  const filtered = STATE.visible && STATE.visible.length !== STATE.users.length;
  $('search-count').textContent = filtered
    ? `${shown} از ${STATE.users.length} — فیلتر`
    : `${STATE.users.length} کاربر`;
  $('table-note').textContent = filtered ? 'نتیجهٔ جستجو' : 'همهٔ کاربران';
}

/* ساخت گره با متنِ امن: دادهٔ کاربر (نام کاربری/کد) هرگز به‌عنوان HTML تفسیر نمی‌شود. */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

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

/* ------------------------------------------------------------ انتخاب */
function selectUser(username) {
  const user = STATE.users.find((u) => u.username === username);
  if (!user) return;
  STATE.selected = username;
  renderRows();
  $('form-title').textContent = 'ویرایش: ' + username;
  $('f-username').value = user.username;
  $('f-username').disabled = true;
  $('f-role').value = user.role;
  $('f-code').value = user.code || '';
  $('f-password').value = '';
  $('f-confirm').value = '';
  setPillsOnline($('perms'), user.role === 'admin' ? STATE.permCatalog.map((p) => p.key) : user.permissions);
  setPillsDisabled($('perms'), user.role === 'admin');
  setPillsOnline($('dedup'), user.dedup_parts);
  say('کاربر «' + username + '» انتخاب شد.');
}

function clearForm() {
  STATE.selected = null;
  renderRows();
  $('form-title').textContent = 'اطلاعات کاربر';
  $('form').reset();
  $('f-username').disabled = false;
  $('f-role').value = STATE.roles[0] || 'operator';
  setPillsOnline($('perms'), STATE.defaults);
  setPillsDisabled($('perms'), $('f-role').value === 'admin');
  setPillsOnline($('dedup'), STATE.dedupDefault);
  say('فرم برای کاربر تازه آماده است.');
}

function checkedValues(container) {
  return [...container.querySelectorAll('input:checked')].map((box) => box.value);
}

/* ------------------------------------------------------------ عملیات */
async function saveUser() {
  const data = {
    username: $('f-username').value.trim(),
    password: $('f-password').value,
    confirm: $('f-confirm').value,
    role: $('f-role').value,
    code: $('f-code').value.trim(),
    permissions: checkedValues($('perms')),
    dedup_parts: checkedValues($('dedup')),
    current: STATE.current,
  };
  if (!data.username) { toast('نام کاربری را بنویسید.', 'err'); return; }

  const editing = STATE.selected === data.username;
  const result = await call(editing ? 'update_user' : 'create_user', data);
  if (!result) return;
  applyPayload(result, true);
  if (result.ok) {
    STATE.selected = editing ? data.username : null;
    if (!editing) clearForm();
    else selectUser(data.username);
  }
}

async function changePassword() {
  const username = $('f-username').value.trim();
  if (!username) { toast('اول یک کاربر را انتخاب کنید.', 'err'); return; }
  const result = await call('change_password', {
    username,
    password: $('f-password').value,
    confirm: $('f-confirm').value,
    current: STATE.current,
  });
  if (!result) return;
  applyPayload(result, true);
  if (result.ok) { $('f-password').value = ''; $('f-confirm').value = ''; }
}

async function deleteUser() {
  const username = $('f-username').value.trim();
  if (!username) { toast('اول یک کاربر را انتخاب کنید.', 'err'); return; }
  if (!window.confirm(`کاربر «${username}» حذف شود؟`)) return;
  const result = await call('delete_user', { username, current: STATE.current });
  if (!result) return;
  applyPayload(result, true);
  if (result.ok) clearForm();
}

/* ------------------------------------------------------------ رویدادها */
let searchTimer = null;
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
  const defaults = (api && api.role_defaults)
    ? await call('role_defaults', role)
    : null;
  const chosen = defaults ? defaults.permissions : (STATE.defaultsByRole[role] || []);
  setPillsOnline($('perms'), role === 'admin' ? STATE.permCatalog.map((p) => p.key) : chosen);
  setPillsDisabled($('perms'), role === 'admin');
});

$('btn-save').addEventListener('click', saveUser);
$('btn-password').addEventListener('click', changePassword);
$('btn-delete').addEventListener('click', deleteUser);
$('btn-new').addEventListener('click', clearForm);
$('btn-clear').addEventListener('click', clearForm);
$('btn-refresh').addEventListener('click', () => load(STATE.query));
$('form').addEventListener('submit', (event) => { event.preventDefault(); saveUser(); });
document.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && event.ctrlKey) { event.preventDefault(); saveUser(); }
});


/* ============================================================ نمای چاپ */
function applyPrint(data) {
  if (!data) return;
  PRINT = {
    printers: data.printers || PRINT.printers,
    printer: data.printer || '',
    folder: data.folder || '',
    templates: data.templates || PRINT.templates,
    fonts: data.fonts || PRINT.fonts,
    offsets: data.offsets || PRINT.offsets,
    variables: data.variables || PRINT.variables,
    can: data.can || {},
    user: data.user || {},
  };
  renderPrint();
  if (data.message) toast(data.message, data.ok ? 'ok' : 'err');
}

function renderPrint() {
  const sel = $('printer');
  sel.textContent = '';
  const names = PRINT.printers.length ? PRINT.printers : [PRINT.printer].filter(Boolean);
  names.forEach((name) => {
    const opt = document.createElement('option');
    opt.value = name;
    opt.textContent = name;
    if (name === PRINT.printer) opt.selected = true;
    sel.appendChild(opt);
  });
  $('folder').value = PRINT.folder || '';
  $('tpl-pass').value = PRINT.templates.pass || '';
  $('tpl-fail').value = PRINT.templates.fail || '';
  $('font-pass').value = PRINT.fonts.pass || '';
  $('font-fail').value = PRINT.fonts.fail || '';
  const p = PRINT.offsets.pass || [0, 0];
  const f = PRINT.offsets.fail || [0, 0];
  $('off-pass').textContent = `جایگاه: X=${p[0]}mm Y=${p[1]}mm`;
  $('off-fail').textContent = `جایگاه: X=${f[0]}mm Y=${f[1]}mm`;

  const vars = $('vars');
  vars.textContent = '';
  (PRINT.variables || []).forEach((name) => {
    const chip = document.createElement('span');
    chip.className = 'chip-var';
    chip.textContent = name;
    chip.title = 'کلیک = کپی';
    chip.onclick = () => {
      navigator.clipboard && navigator.clipboard.writeText(name);
      toast('کپی شد: ' + name, 'ok');
    };
    vars.appendChild(chip);
  });

  const can = PRINT.can || {};
  $('btn-print-pass').disabled = can.print === false;
  $('btn-print-fail').disabled = can.print === false;
  $('btn-folder').disabled = can.folder === false;
  const who = PRINT.user || {};
  $('me').textContent = who.username
    ? `کاربر: ${who.username}${who.code ? ' (' + who.code + ')' : ''}`
    : 'بدون ورود';
}

async function loadPrint() {
  const data = await call('print_state');
  if (data) applyPrint(data);
}

async function printTest(kind) {
  const data = await call('print_test', kind);
  if (data) applyPrint(data);
}

async function saveTemplates() {
  const data = await call('save_templates', {
    pass_template: $('tpl-pass').value,
    fail_template: $('tpl-fail').value,
    pass_font_px: $('font-pass').value.trim(),
    fail_font_px: $('font-fail').value.trim(),
  });
  if (data) applyPrint(data);
}

/* ============================================================ تب‌ها */
function showView(name) {
  const isUsers = name === 'users';
  $('view-print').hidden = isUsers;
  $('view-users').hidden = !isUsers;
  $('toolbar-users').hidden = !isUsers;
  $('count').hidden = !isUsers;
  document.querySelectorAll('.tab').forEach((tab) => {
    tab.classList.toggle('active', tab.dataset.view === name);
  });
  if (isUsers && !STATE.users.length) load('');
}

/* ------------------------------------------------------------ شروع */
function demoData() {
  return {
    ok: true, message: '', current: '',
    users: [
      { username: 'admin', role: 'admin', code: '', permissions: new Array(9).fill('x'),
        dedup_parts: ['serial', 'date', 'time'], created_at_text: '۱۴۰۵/۰۹/۱۸',
        last_login_text: '۱۴۰۵/۰۹/۱۸ — ۰۸:۱۲', dedup_text: 'سریال + تاریخ + ساعت' },
      { username: 'tech1', role: 'maintenance', code: 'T-11', permissions: ['print', 'history'],
        dedup_parts: [], created_at_text: '۱۴۰۵/۰۹/۱۶',
        last_login_text: '—', dedup_text: 'خاموش' },
    ],
    roles: ['admin', 'operator', 'maintenance', 'network', 'quality'],
    role_labels: { admin: 'ادمین', operator: 'اپراتور', maintenance: 'تعمیرات',
                   network: 'نت', quality: 'کیفیت' },
    defaults_by_role: { admin: [], operator: ['print'], maintenance: [], network: [], quality: [] },
    default_operator_permissions: ['print'],
    permissions_catalog: [
      { key: 'print', label: 'چاپ' }, { key: 'printer', label: 'انتخاب پرینتر' },
      { key: 'folder', label: 'پوشه' }, { key: 'templates', label: 'قالب‌ها' },
      { key: 'settings', label: 'تنظیمات' }, { key: 'history', label: 'تاریخچه' },
      { key: 'export_csv', label: 'خروجی CSV' }, { key: 'manage_users', label: 'مدیریت کاربران' },
      { key: 'backup', label: 'پشتیبان' },
    ],
    dedup_catalog: [
      { key: 'serial', label: 'سریال' }, { key: 'date', label: 'تاریخ' },
      { key: 'time', label: 'ساعت' }, { key: 'filename', label: 'نام فایل' },
    ],
    dedup_default: ['serial', 'date', 'time'],
  };
}


$('btn-printers').addEventListener('click', async () => {
  const data = await call('refresh_printers');
  if (data) applyPrint(data);
});
$('printer').addEventListener('change', async (event) => {
  const data = await call('choose_printer', event.target.value);
  if (data) applyPrint(data);
});
$('btn-folder').addEventListener('click', async () => {
  const data = await call('pick_folder');
  if (data) applyPrint(data);
});
$('btn-open-folder').addEventListener('click', async () => {
  const data = await call('open_folder');
  if (data) applyPrint(data);
});
$('btn-print-pass').addEventListener('click', () => printTest('pass'));
$('btn-print-fail').addEventListener('click', () => printTest('fail'));
$('btn-save-tpl').addEventListener('click', saveTemplates);
document.querySelectorAll('.tab').forEach((tab) => {
  tab.addEventListener('click', () => showView(tab.dataset.view));
});

function boot() {
  const api = API();
  if (api) {
    $('mode').textContent = 'WebView2 — بدون سرور';
    loadPrint();
    showView('print');
  } else {
    $('mode').textContent = 'حالت نمایش طراحی (بدون پل)';
    applyPayload(demoData());
    applyPrint({ ok: true, message: '', printers: ['POSTEK C168 300s'], printer: 'POSTEK C168 300s',
      folder: 'D:/ICT/ICT Analyzer Pro/test printer', templates: {
        pass: 'QC PASSED\nSerial: {serial}\nDate: {date}\nUser: {user}',
        fail: 'QC FAILED\nDate: {date}\nTime: {time}' },
      fonts: { pass: '', fail: '' }, offsets: { pass: [0, 0], fail: [0, 0] },
      variables: ['{serial}', '{date}', '{time}', '{status}', '{filename}', '{id}', '{user}', '{username}'],
      can: { print: true, folder: true }, user: { username: 'admin', code: '00' } });
    showView('print');
    $('status').textContent = 'برای کار واقعی: python Printer\\Code\\ui_launcher.py';
  }
}

if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener('pywebviewready', boot);
setTimeout(() => { if (!STATE.users.length) boot(); }, 300);
