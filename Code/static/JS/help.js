/* -------------------------------------------------------------------
   Project: ICT Analyzer Pro
   Module: In-App User Guide (Help)
   Version: 27.21
   Description: راهنمای کامل برنامه — بازشدن با F1 یا دکمهٔ «؟» نوار ابزار
   ------------------------------------------------------------------- */

const helpSections = [
    {
        id: 'quick-start', icon: 'fa-rocket', title: 'شروع سریع',
        html: `<p>برای دیدن اولین داده‌ها، سه قدم کافی است:</p>
<ol>
<li>روی دکمهٔ <b>Add Folder</b> کلیک کنید و پوشه‌ای که فایل‌های گزارش تست (<code>.txt</code>) در آن است انتخاب کنید.</li>
<li>روی <b>Sync DB</b> کلیک کنید تا اسکن شروع شود. نوار پیشرفت در پنجره‌ای نمایش داده می‌شود.</li>
<li>بعد از پایان اسکن، جدول <b>Reports List</b> و کارت‌های آماری بالای صفحه با دادهٔ شما پر می‌شوند.</li>
</ol>
<div class="help-note">هر بار که <b>Sync DB</b> را بزنید، فقط فایل‌های <u>جدید</u> اضافه می‌شوند؛ هیچ گزارشی دوبار ثبت نمی‌شود (کلید یکتا: نام فایل + تاریخ + ساعت).</div>`
    },
    {
        id: 'scan-sync', icon: 'fa-rotate', title: 'اسکن و همگام‌سازی (Sync DB)',
        html: `<p>اسکن، فایل‌های <code>.txt</code> پوشهٔ انتخابی را چندپردازشی می‌خواند و در دیتابیس ذخیره می‌کند (حدود ۷۰٪ توان CPU برای خواندن فایل و ۳۰٪ برای نوشتن).</p>
<ul>
<li><b>انکدینگ‌های پشتیبانی‌شده:</b> UTF-8، Latin-1، CP1252 — برنامه خودش تشخیص می‌دهد.</li>
<li><b>واحدهای مهندسی:</b> مقادیر مثل <code>10K</code>، <code>100n</code>، <code>4.7u</code> به‌صورت خودکار به عدد تبدیل می‌شوند.</li>
<li><b>تکراری ثبت نمی‌شود:</b> اگر فایلی قبلاً ثبت شده باشد (همان نام + تاریخ + ساعت)، نادیده گرفته می‌شود.</li>
</ul>
<p><b>گزارش‌های ناقص:</b> اگر فایلی یک یا چند ردیف ناخوانا داشته باشد (مثلاً عددی به‌جای مقدار خوانا نباشد)، ثبت نمی‌شود و <u>در پایان اسکن</u> یکی‌یکی به شما نشان داده می‌شود؛ همراه جدول ایرادها (ردیف، دستگاه، فیلد، مقدار واقعی فایل و علت). برای هر گزارش می‌توانید:</p>
<ul>
<li><b>«ثبت این گزارش»</b> — فقط ردیف‌های سالم ثبت می‌شوند، بقیه دور ریخته می‌شوند.</li>
<li><b>«رد این گزارش»</b> — اصلاً وارد دیتابیس نمی‌شود.</li>
<li><b>«ثبت/رد همهٔ باقی‌مانده»</b> — تصمیم کلی برای همهٔ گزارش‌های ناقص صف.</li>
</ul>
<div class="help-note">گزارشی که هیچ ردیف سالمی ندارد، قابل ثبت نیست و خود برنامه هم دکمهٔ ثبت را برایش غیرفعال می‌کند. هیچ‌وقت سربرگ خالی‌وگمشده در لیستتان نمی‌ماند.</div>`
    },
    {
        id: 'filters', icon: 'fa-filter', title: 'فیلترها و جستجو',
        html: `<p>نوار فیلتر بالای صفحه همهٔ نمودارها و جدول‌ها را با هم تغییر می‌دهد. دکمهٔ آبیِ <i class="fa-solid fa-search"></i> = اعمال فیلتر، دکمهٔ قرمزِ <i class="fa-solid fa-eraser"></i> = پاک‌کردن همهٔ فیلترها.</p>
<p><b>بازهٔ زمان:</b> تاریخ را به فرمت <code>YYYY-MM-DD</code> و ساعت را به فرمت <code>HH:MM:SS</code> بنویسید (مثال: <code>2025-12-01</code> و <code>08:30:00</code>). اگر ساعت ندهید، از ابتدا/انتهای آن روز در نظر گرفته می‌شود.</p>
<p><b>فیلتر متنی</b> (نام فایل، نوع، قطعه، نتیجه و…) شامل شدنِ عبارت است؛ یعنی نوشتن <code>R1</code> همهٔ گزارش‌هایی که R1 دارند را برمی‌گرداند. علاوه بر آن می‌توانید:</p>
<ul>
<li>چند عبارت را با <code>OR</code> و <code>AND</code> ترکیب کنید: <code>R1 OR R2</code> یا <code>FAIL AND R1</code></li>
<li>با <code>=</code> مقایسهٔ دقیق کنید: <code>=PASS</code></li>
<li>با عملگرهای عددی روی فیلدهای عددی (Err، Count و فیلدهای عددی) کار کنید: <code>&gt;=5</code>، <code>&lt;=2</code>، <code>&gt;1</code>، <code>&lt;1</code>، <code>=10</code> (برابری با تلورانس ±۲٪ در نظر گرفته می‌شود)</li>
</ul>
<p><b>فیلتر ستونی جدول‌ها:</b> علاوه بر نوار بالا، می‌توانید روی هدر ستون‌های جدول‌ها بزنید تا هر ستون را جدا فیلتر و مرتب کنید؛ دکمهٔ <i class="fa-solid fa-filter-circle-xmark"></i> آن فیلترها را پاک می‌کند.</p>`
    },
    {
        id: 'data-view', icon: 'fa-table-list', title: 'نمای داده (Reports & Details)',
        html: `<p>دو جدول کنار هم‌اند: سمت چپ <b>Reports List</b> (هر سطر یک گزارش تست) و سمت راست <b>Component Details</b> (ردیف‌های درون گزارش انتخاب‌شده).</p>
<ul>
<li><b>کلیک روی سطر گزارش</b> → ردیف‌های همان گزارش در جدول سمت راست نمایش داده می‌شوند.</li>
<li><b>دابل‌کلیک روی نام فایل</b> → فایل گزارش اصلی با برنامهٔ پیش‌فرض سیستم باز می‌شود.</li>
<li><b>مرتب‌سازی:</b> کلیک روی عنوان ستون؛ دایره‌ای برای صعودی/نزولی نمایش داده می‌شود.</li>
<li><b>صفحه‌بندی:</b> جدول گزارش‌ها به‌صورت هوشمند بارگذاری می‌شود؛ فایل‌های زیاد مشکلی ایجاد نمی‌کند.</li>
<li><b>خروجی CSV</b> با آیکون <i class="fa-solid fa-file-export"></i> در سمت چپ هر جدول — فایل را با Excel یا LibreOffice باز کنید.</li>
</ul>
<p>ستون‌های جدول جزئیات: Step، Board، Type، Device، Ideal، STD، LC، CH+/CH-، T+/T-، Meas، Error% و Result — ردیف‌های FAIL قرمز نمایش داده می‌شوند.</p>`
    },
    {
        id: 'charts', icon: 'fa-chart-pie', title: 'داشبورد تحلیلی (نمودارها)',
        html: `<p>همهٔ نمودارها همان فیلترهای بالای صفحه را رعایت می‌کنند.</p>
<ul>
<li><b>تفکیک خرابی‌ها (Type)</b> — سهم هر نوع قطعه (R/C/L…) از خرابی‌ها.</li>
<li><b>توزیع درصد خطا</b> — ستون‌های بازه‌های خطا (0 تا 2 / 2 تا 5 / … / بالای 50٪). <u>روی هر ستون کلیک کنید</u> تا پنل کناری باز شود و ببینید کدام Typeها و دستگاه‌ها در آن بازه خطا داده‌اند و چند بار.</li>
<li><b>روزهای دارای بیشترین خرابی</b> — ۱۰ روزی که بیشترین گزارش FAIL در آن‌ها ثبت شده.</li>
<li><b>قطعات با بیشترین خرابی</b> — ۲۰ دستگاهِ پربجاتر؛ کلیک روی ستون‌ها جزئیات را باز می‌کند.</li>
<li><b>روند روزانه تست‌ها</b> — تعداد PASS و FAIL در روز (کل بازهٔ انتخابی).</li>
</ul>
<div class="help-note">هر نمودار دکمهٔ چاپ <i class="fa-solid fa-print"></i> دارد؛ دکمهٔ «چاپ تمام نمودارها» بالای صفحه همه را یک‌جا چاپ می‌کند.</div>`
    },
    {
        id: 'maintenance', icon: 'fa-screwdriver-wrench', title: 'تب نگهداری (سلامت پوگوپین‌ها)',
        html: `<p>این تب برای واحد نگهداری تعمیر و نگهداری فیکسچر است:</p>
<ul>
<li><b>وضعیت سلامت پوگوپین‌ها:</b> پین‌هایی (Pin = شماره پینِ CH+/CH- در برد) که در بیشترین گزارش‌ها خطا داشته‌اند — نمودار میله‌ای Top 20.</li>
<li><b>کلیک روی میلهٔ هر پین</b> → نمودار «روند روزانه» همان پین باز می‌شود و می‌بینید در کدام روزها خرابی داشته است.</li>
</ul>
<div class="help-note">اگر پینی در روزهای مشخصی پشت‌سرهم خطا داشته باشد، احتمالاً فنر/سکوی آن پین فرسوده است — قبل از تعویض قطعه، فیxture را بررسی کنید.</div>`
    },
    {
        id: 'optimizer', icon: 'fa-microchip', title: 'بهینه‌ساز حد تست (Optimizer)',
        html: `<p>این تب از داده‌های <b>گزارش‌های PASS</b>، پیشنهاد می‌دهد حدود تست (T+/T-) برای هر قطعه چطور تنظیم شود تا هم کیفیت حفظ شود هم رد کردن بی‌مورد کمتر شود.</p>
<p><b>کنترل‌ها:</b></p>
<ul>
<li><b>Sampling</b> — روش انتخاب نمونه‌ها: <code>Newest</code> (هر نمونه آخرین‌ها)، <code>Random</code>، <code>Oldest</code></li>
<li><b>Target σ</b> — با چند سیگما حدود پیشنهاد شود (پیش‌فرض ۴σ)</li>
<li><b>IQR Low / High</b> — ضریب حذف داده‌های پرت (پیش‌فرض ۱.۵)؛ بزرگ‌تر = حذف کمتر</li>
<li><b>Max</b> — حداکثر تعداد نمونه در هر گروپ (پیش‌فرض ۱۰۰٬۰۰۰)</li>
</ul>
<p>بعد از <b>Run Analysis</b> جدول می‌سازد؛ مهم‌ترین ستون‌ها:</p>
<ul>
<li><b>Nominal</b> — مقدار نامینال (STD) قطعه؛ <b>Biweight</b> — میانگین مقاوم (Tukey) برای خنثی‌کردن پرت‌ها</li>
<li><b>Center</b> — مرکز پیشنهادی جدید؛ <b>New T+ / New T-</b> — حدود درصد پیشنهادی بالا و پایین</li>
<li><b>Health</b> — وضعیت پایداری: <code>Stable</code> (پایدار)، <code>Low Data</code> (نمونه کم، کمتر از ۵)، <code>High Var</code> (واریانس نسبی بالای ۱۰٪)، <code>Fixed</code> (واریانس صفر)</li>
</ul>
<div class="help-note">خروجی را با آیکون CSV کنار جدول «Optimization Results» می‌توانید برون‌بری کنید. این پیشنهادها جای «تصمیم مهندسی» را نمی‌گیرند — آن‌ها را با دیتا واقعی و تلرانس قطعه تطبیق دهید.</div>`
    },
    {
        id: 'compare', icon: 'fa-code-compare', title: 'مقایسهٔ پترن‌ها (Compare Patterns)',
        html: `<p>با دکمهٔ <b>Compare Patterns</b> روی نوار ابزار، صفحهٔ مقایسه در تب جدید باز می‌شود.</p>
<ol>
<li>فایل پترن <b>قدیمی</b> و فایل پترن <b>جدید</b> را انتخاب کنید (CSV خروجی نرم‌افزار ICT).</li>
<li>ستون‌هایی که نمی‌خواهید مقایسه شوند (مثل Meas) را از لیست تیک بردارید.</li>
<li>دکمهٔ <b>شروع تحلیل و مقایسه</b> را بزنید؛ جدول تفاوت‌ها می‌آید:</li>
</ol>
<ul>
<li><span class="help-badge add">ADDED</span> دستگاه جدید در فایل جدید</li>
<li><span class="help-badge rem">REMOVED</span> دستگاهی که در فایل جدید نیست</li>
<li><span class="help-badge mod">MODIFIED</span> دستگاه با مقادیر متفاوت (سلول‌های تغییرکرده هایلایت می‌شوند)</li>
</ul>`
    },
    {
        id: 'wipe-db', icon: 'fa-trash-can', title: 'پاک‌سازی دیتابیس (Wipe DB)',
        html: `<div class="help-warning"><b><i class="fa-solid fa-triangle-exclamation"></i> این عمل غیرقابل بازگشت است.</b></div>
<p>با دکمهٔ قرمز <b>Wipe DB</b> تمام گزارش‌ها و ردیف‌های تست از دیتابیس پاک می‌شوند. برنامه قبلش از شما تأیید می‌خواهد و فقط با توکن امنیتی خود صفحه انجام می‌شود.</p>
<p>اگر فقط می‌خواهید فیلترها را پاک کنید، نیازی به Wipe DB نیست؛ دکمهٔ قرمزِ کنار جستجو (<i class="fa-solid fa-eraser"></i>) کافی است.</p>
<div class="help-note">دیتابیس جدا از پوشهٔ برنامه نگه‌داری می‌شود (در مسیر دادهٔ کاربر)؛ پاک‌سازی دیتابیس فایل‌های گزارش اصلی روی دیسک شما را حذف نمی‌کند.</div>`
    },
    {
        id: 'shortcuts', icon: 'fa-keyboard', title: 'کلیدهای میانبر',
        html: `<table class="help-kbd-table">
<thead><tr><th>کلید</th><th>کار</th></tr></thead>
<tbody>
<tr><td><kbd>F1</kbd></td><td>باز/بسته کردن همین راهنما (از هرجای برنامه)</td></tr>
<tr><td><kbd>Esc</kbd></td><td>بستن راهنما یا پنجرهٔ باز</td></tr>
</tbody>
</table>
<p class="help-note">میانبرهای دیگری در نسخهٔ فعلی تعریف نشده‌اند؛ اگر میانبری لازم دارید، به تیم بگویید.</p>`
    },
    {
        id: 'faq', icon: 'fa-circle-question', title: 'سوالات رایج و رفع مشکل',
        html: `<p><b>اسکن می‌گوید «هیچ فایلی یافت نشد».</b><br>فقط فایل‌های <code>.txt</code> خوانده می‌شوند؛ مطمئن شوید پوشهٔ درست انتخاب شده و فایل‌ها پسوند دیگری ندارند.</p>
<p><b>گزارشی در جدول می‌بینم ولی با فیلتر تاریخ نمی‌آید.</b><br>یعنی تاریخ آن گزارش خوانا نبوده (فرمت ناشناخته) یا فایل با BOM بوده؛ نام فایل را چک کنید.</p>
<p><b>در بهینه‌ساز پیامی مثل «{'error': ...}» می‌بینم.</b><br>بدون پارامترهای درست اجرا شده؛ شرط‌های فیلتر را پاک کنید و دوباره Run Analysis بزنید.</p>
<p><b>دیتابیس کجاست؟</b><br>در پوشهٔ دادهٔ کاربر: <code>%APPDATA%\\ICTAnalyzerPro\\ict_data.db</code> (در لینوکس: <code>~/ICTAnalyzerPro/ict_data.db</code>). پاک‌کردن این فایل یعنی از دست دادن همهٔ داده‌ها — قبلش خروجی CSV بگیرید.</p>
<p><b>برنامه بعد از به‌روزرسانی، داده‌های قبلی را نشان می‌دهد؟</b><br>بله؛ دیتابیس داخل پوشهٔ دادهٔ کاربر است، نه داخل خود برنامه.</p>
<p><b>آیا برنامه به اینترنت نیاز دارد؟</b><br>خیر؛ همهٔ کتابخانه‌ها (AG Grid، Chart.js، فونت‌ها) داخل برنامه همراه‌اند و هیچ درخواست شبکه‌ای به بیرون ارسال نمی‌شود.</p>`
    },
    {
        id: 'about', icon: 'fa-circle-info', title: 'دربارهٔ برنامه',
        html: `<p><b>ICT Analyzer Pro</b> — سامانهٔ تحلیل گزارش‌های تست ICT</p>
<ul>
<li>اسکن و آرشیو خودکار گزارش‌های تست و آمار کیفیت (Yield)</li>
<li>داشبورد تحلیلی، بهینه‌ساز حد تست، سلامت پوگوپین‌ها و مقایسهٔ پترن</li>
<li>عملکرد کاملاً آفلاین؛ خروجی اجرایی ویندوز (<code>.exe</code>)</li>
<li>نسخهٔ فعلی برنامه: <b>%%ICT_APP_VERSION%%</b></li>
</ul>
<div class="help-note">تاریخچهٔ تغییرات و نسخهٔ برنامه در فایل <code>هیستوری.md</code> همین مخزن ثبت می‌شود.</div>`
    }
];

const HELP_OVERLAY_ID = 'helpOverlay';

function escapeHelpHtml(value) {
    return String(value ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
        .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escapeRegExp(value) {
    return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function highlightHelpHtml(html, query) {
    const q = (query || '').trim();
    if (!q) return html;
    const re = new RegExp('(' + escapeRegExp(q) + ')', 'gi');
    return String(html).split(/(<[^>]+>)/g).map((part, i) => (i % 2 === 1
        ? part
        : part.replace(re, '<mark class="help-mark">$1</mark>'))).join('');
}

function helpAppVersion() {
    return (typeof window !== 'undefined' && window.ICT_APP_VERSION) ? String(window.ICT_APP_VERSION) : 'نسخهٔ نامشخص';
}

function helpSectionMatches(section, query) {
    if (!query) return true;
    const haystack = (section.title + ' ' + section.html).toLowerCase();
    return haystack.includes(query);
}

function renderHelpSidebar(activeId, query) {
    const sidebar = document.getElementById('helpSidebar');
    if (!sidebar) return;
    const q = (query || '').trim().toLowerCase();
    const matches = helpSections.filter(s => helpSectionMatches(s, q));
    sidebar.innerHTML = matches.map(s => `
        <button class="help-side-item ${s.id === activeId ? 'active' : ''}" data-id="${escapeHelpHtml(s.id)}">
            <i class="fa-solid ${s.icon}"></i><span>${escapeHelpHtml(s.title)}</span>
        </button>`).join('');
    sidebar.querySelectorAll('.help-side-item').forEach(btn => {
        btn.addEventListener('click', () => {
            const target = document.querySelector(`.help-content [data-id="${btn.getAttribute('data-id')}"]`);
            if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
            sidebar.querySelectorAll('.help-side-item').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        });
    });
}

function renderHelpContent(query) {
    const content = document.getElementById('helpContent');
    const info = document.getElementById('helpSearchInfo');
    if (!content) return;
    const q = (query || '').trim().toLowerCase();
    const version = escapeHelpHtml(helpAppVersion());
    const matches = helpSections.filter(s => helpSectionMatches(s, q));
    if (matches.length === 0) {
        content.innerHTML = '<div class="help-empty"><i class="fa-solid fa-magnifying-glass"></i><p>نتیجه‌ای برای این جستجو یافت نشد.</p></div>';
    } else {
        content.innerHTML = matches.map(s => `
            <section class="help-section" data-id="${escapeHelpHtml(s.id)}">
                <h3><i class="fa-solid ${s.icon}"></i> ${highlightHelpHtml(escapeHelpHtml(s.title), q)}</h3>
                ${highlightHelpHtml(s.html.replaceAll('%%ICT_APP_VERSION%%', version), q)}
            </section>`).join('');
    }
    if (info) info.innerText = q ? `${matches.length} بخش یافت شد` : '';
    renderHelpSidebar(matches.length ? matches[0].id : null, q);
}

function activeHelpSectionId() {
    try {
        const path = (window.location && window.location.pathname) || '';
        if (path.indexOf('/compare') !== -1) return 'compare';
        const active = document.querySelector('.view.active');
        const id = active ? active.id : '';
        const map = {
            'view-data': 'data-view',
            'view-charts': 'charts',
            'view-optimizer': 'optimizer',
            'view-maintenance': 'maintenance'
        };
        return map[id] || 'quick-start';
    } catch (err) {
        return 'quick-start';
    }
}

function openHelp(sectionId) {
    const overlay = document.getElementById(HELP_OVERLAY_ID);
    if (!overlay) return;
    overlay.classList.add('active');
    document.body.classList.add('help-open');
    renderHelpContent('');
    const targetId = sectionId || activeHelpSectionId();
    const target = overlay.querySelector('.help-content [data-id="' + targetId + '"]');
    if (target) target.scrollIntoView({ block: 'start' });
    const sidebar = document.getElementById('helpSidebar');
    if (sidebar) {
        sidebar.querySelectorAll('.help-side-item').forEach(btn => {
            btn.classList.toggle('active', btn.getAttribute('data-id') === targetId);
        });
    }
    const search = document.getElementById('helpSearch');
    if (search) { search.value = ''; setTimeout(() => search.focus(), 60); }
}

function closeHelp() {
    const overlay = document.getElementById(HELP_OVERLAY_ID);
    if (overlay) overlay.classList.remove('active');
    document.body.classList.remove('help-open');
}

function toggleHelp() {
    const overlay = document.getElementById(HELP_OVERLAY_ID);
    if (!overlay) return;
    overlay.classList.contains('active') ? closeHelp() : openHelp();
}

document.addEventListener('DOMContentLoaded', () => {
    const overlay = document.getElementById(HELP_OVERLAY_ID);
    if (overlay) {
        overlay.addEventListener('click', (e) => { if (e.target === overlay) closeHelp(); });
    }
    const search = document.getElementById('helpSearch');
    if (search) search.addEventListener('input', (e) => renderHelpContent(e.target.value));
    try {
        if (!localStorage.getItem('ict-help-seen')) {
            localStorage.setItem('ict-help-seen', '1');
            openHelp('quick-start');
        }
    } catch (err) { /* ذخیره‌سازی مرورگر در دسترس نیست */ }
});

document.addEventListener('keydown', (e) => {
    if (e.key === 'F1') { e.preventDefault(); toggleHelp(); return; }
    if (e.key === 'Escape') {
        const overlay = document.getElementById(HELP_OVERLAY_ID);
        if (overlay && overlay.classList.contains('active')) { e.preventDefault(); closeHelp(); }
    }
});
