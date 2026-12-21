// -------------------------------------------------------------------
// Module: Main Application Logic
// -------------------------------------------------------------------

let gridRep, gridDet;

// --- UI Interactions ---
function toggleDbMenu() {
    document.getElementById('dbMenu').classList.toggle('open');
}

function showPath(path) {
    const el = document.getElementById('pathDisplay');
    el.innerText = path;
    el.classList.add('active');
}

// --- گزارش‌های ناقص (B4): بررسی دانه‌دانه + کلی در پایان اسکن ---
function escapeHtmlLocal(v) {
    return String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function _csrfToken() {
    return document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
}
let incompleteWizard = { index: 0, inserted: 0, discarded: 0, duplicates: 0 };

function openIncompleteWizard() {
    incompleteWizard = { index: 0, inserted: 0, discarded: 0, duplicates: 0 };
    showIncompleteStep();
}

function showIncompleteStep() {
    fetch('/api/scan/incomplete').then(r => r.json()).then(d => {
        const reports = d.reports || [];
        if (reports.length === 0) {
            closeModal();
            refreshData();
            showModal('پایان عملیات', `رسیدگی به گزارش‌های ناقص تمام شد.\nگزارش‌های ثبت‌شده: ${incompleteWizard.inserted} | تکراری (قبلاً ثبت شده): ${incompleteWizard.duplicates} | رد شده: ${incompleteWizard.discarded}`, 'alert');
            return;
        }
        if (incompleteWizard.index >= reports.length) incompleteWizard.index = reports.length - 1;
        if (incompleteWizard.index < 0) incompleteWizard.index = 0;
        const idx = incompleteWizard.index;
        fetch(`/api/scan/incomplete/${idx}`).then(r => r.json()).then(p => renderIncompleteStep(p, reports.length));
    }).catch(() => showModal('خطا', 'مشکل در دریافت گزارش‌های ناقص.', 'alert'));
}

function renderIncompleteStep(p, total) {
    const idx = p.index;
    let body = '<div style="direction:rtl;text-align:right">'
        + `<div style="margin-bottom:6px"><b>${escapeHtmlLocal(p.filename)}</b></div>`
        + `<div style="opacity:.75;font-size:12px;margin-bottom:10px">تاریخ: ${escapeHtmlLocal(p.date || '—')} | وضعیت: ${escapeHtmlLocal(p.status || '—')}</div>`;
    if (!(p.total_rows > 0)) {
        body += '<div style="color:#f59e0b;margin-bottom:8px">⚠️ این گزارش هیچ ردیفی ندارد؛ داده‌ای برای ثبت نیست.</div>';
    } else {
        body += `<div style="margin-bottom:8px">✅ ردیف سالم: <b>${p.ok_rows}</b> از ${p.total_rows} — ❌ کامل‌نشده: <b>${p.rejected_rows}</b></div>`;
    }
    if ((p.issues || []).length) {
        const rowsHtml = p.issues.map(it => `<tr>`
            + `<td style="padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)">${escapeHtmlLocal(it.step)}</td>`
            + `<td style="padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)">${escapeHtmlLocal(it.device)}</td>`
            + `<td style="padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)">${escapeHtmlLocal(it.field)}</td>`
            + `<td style="padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08);max-width:170px;direction:ltr;text-align:left;word-break:break-all">${escapeHtmlLocal(it.value)}</td>`
            + `<td style="padding:6px 8px;border-bottom:1px solid rgba(255,255,255,.08)">${escapeHtmlLocal(it.reason)}</td>`
            + `</tr>`).join('');
        body += `<div style="max-height:220px;overflow:auto;border:1px solid rgba(255,255,255,.12);border-radius:8px">
            <table style="width:100%;border-collapse:collapse;font-size:12px">
                <thead><tr>
                    <th style="padding:6px 8px;text-align:right">ردیف</th>
                    <th style="padding:6px 8px;text-align:right">دستگاه</th>
                    <th style="padding:6px 8px;text-align:right">فیلد</th>
                    <th style="padding:6px 8px;text-align:right">مقدار فایل</th>
                    <th style="padding:6px 8px;text-align:right">علت</th>
                </tr></thead>
                <tbody>${rowsHtml}</tbody>
            </table></div>`;
    }
    body += '</div>';

    document.getElementById('modalTitle').innerText = `بررسی گزارش ناقص ${idx + 1} از ${total}`;
    document.getElementById('modalBody').innerHTML = body;

    const footer = document.getElementById('modalFooter');
    footer.innerHTML = '';
    const mk = (cls, label, onClick) => { const b = document.createElement('button'); b.className = cls; b.innerText = label; b.onclick = onClick; footer.appendChild(b); };
    mk('btn btn-dark', 'رد این گزارش', () => actOnIncomplete('discard', idx));
    if (p.ok_rows > 0) {
        mk('btn btn-primary', 'ثبت این گزارش (فقط ردیف‌های سالم)', () => actOnIncomplete('confirm', idx));
    } else {
        const b = document.createElement('button');
        b.className = 'btn btn-primary';
        b.innerText = 'ردیف سالمی ندارد';
        b.disabled = true;
        b.style.opacity = '.5';
        footer.appendChild(b);
    }
    mk('btn btn-danger', 'رد همهٔ باقی‌مانده', () => actOnIncomplete('discard', null));
    mk('btn btn-primary', 'ثبت همهٔ باقی‌مانده', () => actOnIncomplete('confirm', null));
    document.getElementById('customModal').classList.add('active');
}

function actOnIncomplete(action, index) {
    const payload = (index === null || index === undefined) ? {} : { index };
    fetch(`/api/scan/${action}_incomplete`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': _csrfToken() },
        body: JSON.stringify(payload)
    }).then(r => r.json()).then(res => {
        if (res.error) { showModal('خطا', res.error, 'alert'); return; }
        if (action === 'confirm') { incompleteWizard.inserted += (res.inserted || 0); incompleteWizard.duplicates += (res.duplicates || 0); }
        else incompleteWizard.discarded += (res.discarded || 0);
        if (index === null || index === undefined) incompleteWizard.index = 0;
        showIncompleteStep();
    }).catch(() => showModal('خطا', 'مشکل در ارتباط با سرور.', 'alert'));
}


// --- Custom Modal Logic (Legacy/Alerts) ---
function showModal(title, msg, type='alert', callback=null) {
    const modal = document.getElementById('customModal');
    document.getElementById('modalTitle').innerText = title;
    document.getElementById('modalBody').innerHTML = escapeHtmlLocal(msg).replace(/\n/g, '<br>'); // escape اول، تبدیل \n بعد (ایمنی XSS)
    
    const footer = document.getElementById('modalFooter');
    footer.innerHTML = ''; 
    
    if(type === 'confirm') {
        const btnYes = document.createElement('button');
        btnYes.className = 'btn btn-danger';
        btnYes.innerText = 'بله، ادامه بده';
        btnYes.onclick = () => { closeModal(); if(callback) callback(); };
        
        const btnNo = document.createElement('button');
        btnNo.className = 'btn btn-dark';
        btnNo.innerText = 'انصراف';
        btnNo.onclick = closeModal;
        
        footer.appendChild(btnNo);
        footer.appendChild(btnYes);
    } else {
        const btnOk = document.createElement('button');
        btnOk.className = 'btn btn-primary';
        btnOk.innerText = 'متوجه شدم';
        btnOk.onclick = () => { closeModal(); if(callback) callback(); };
        footer.appendChild(btnOk);
    }
    modal.classList.add('active');
}

function closeModal() { document.getElementById('customModal').classList.remove('active'); }

// --- Side Panel (Drawer) Logic ---
function openSidePanel(title, htmlContent) {
    const panel = document.getElementById('sidePanel');
    const overlay = document.getElementById('sidePanelOverlay');
    const titleEl = document.getElementById('sidePanelTitle');
    const bodyEl = document.getElementById('sidePanelBody');

    titleEl.innerText = title;
    bodyEl.innerHTML = htmlContent;

    overlay.classList.add('active');
    panel.classList.add('open');
}

function closeSidePanel() {
    document.getElementById('sidePanel').classList.remove('open');
    document.getElementById('sidePanelOverlay').classList.remove('active');
    document.querySelectorAll('.highlighted').forEach(el => el.classList.remove('highlighted'));
}

// --- Action Logic ---
function getCsrfToken() {
    return document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
}

function addFolder() { 
    fetch('/api/choose_folder_dialog', {
        method: 'POST',
        headers: {'X-CSRF-Token': getCsrfToken()}
    })
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then(d => {
            if (d.path) showPath(d.path);
        })
        .catch(() => showModal('خطا', 'خطا در انتخاب پوشه.', 'alert'));
}

function confirmDelete() {
    showModal('هشدار حذف اطلاعات', 'آیا مطمئن هستید که می‌خواهید کل دیتابیس را پاک کنید؟\nاین عملیات غیرقابل بازگشت است.', 'confirm', () => {
        const overlay = document.getElementById('blockingOverlay');
        if (overlay) {
            const titleEl = overlay.querySelector('.loading-text');
            const subEl = document.getElementById('blockingSub');
            const bar = document.getElementById('progressBar');
            if(titleEl) titleEl.innerText = 'در حال پاک‌سازی دیتابیس...';
            if(subEl) subEl.innerText = 'در حال انجام عملیات VACUUM (لطفاً صبر کنید)...';
            if(bar) bar.style.width = '100%';
            overlay.style.display = 'flex';
        }

        fetch('/api/delete_db', {method:'POST', headers: {'X-CSRF-Token': getCsrfToken()}})
            .then(async res => {
                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    throw new Error(err.error || ('HTTP ' + res.status));
                }
                refreshData();
                if(gridDet) gridDet.setGridOption('rowData', []);
                if (overlay) {
                    overlay.style.display = 'none';
                    const titleEl = overlay.querySelector('.loading-text');
                    const bar = document.getElementById('progressBar');
                    if(titleEl) titleEl.innerText = 'در حال بروزرسانی دیتابیس...'; 
                    if(bar) bar.style.width = '0%';
                }
                showModal('حذف موفق', 'دیتابیس با موفقیت پاک‌سازی شد.', 'alert');
            })
            .catch(err => {
                if (overlay) overlay.style.display = 'none';
                showModal('خطا', err.message || 'مشکل در ارتباط با سرور هنگام حذف.', 'alert');
            });
    });
}

async function confirmSync() {
    try {
        const res = await fetch('/api/scan/start', {
            method:'POST',
            headers: {'X-CSRF-Token': getCsrfToken()}
        });
        const data = await res.json().catch(() => ({}));
        
        if (!res.ok || data.error) {
            showModal('خطا', data.error === 'Busy' ? 'اسکن قبلی هنوز در حال اجراست.' : 'لطفاً ابتدا یک پوشه لاگ انتخاب کنید.', 'alert');
            return;
        }
        
        document.getElementById('blockingOverlay').style.display = 'flex';
        const progressBar = document.getElementById('progressBar');
        if(progressBar) progressBar.style.width = '0%';
        
        const i = setInterval(async()=>{
            const s = await fetch('/api/scan/status').then(r=>r.json());
            
            let displayMsg = s.message;
            if(displayMsg.includes('Update Complete')) displayMsg = `بروزرسانی کامل شد. ${s.new_files} فایل جدید اضافه شد.`;
            if(displayMsg.includes('All files were duplicates')) displayMsg = 'فایل جدیدی یافت نشد (همه فایل‌ها تکراری بودند).';
            if(displayMsg.includes('Finding files') || displayMsg.includes('Searching')) displayMsg = 'در حال جستجوی فایل‌ها...';
            if(displayMsg.includes('Analyzing') || displayMsg.includes('Processing')) displayMsg = `در حال پردازش: ${s.processed_files} از ${s.total_files}`;
            
            const pct = s.total_files>0 ? Math.round((s.processed_files/s.total_files)*100) : 0;
            document.getElementById('blockingSub').innerText = `${displayMsg} (${pct}%)`;
            if(progressBar) progressBar.style.width = `${pct}%`;
            
            if(!s.is_scanning) { 
                clearInterval(i); 
                setTimeout(()=>{
                    document.getElementById('blockingOverlay').style.display = 'none';
                    refreshData();
                    if ((s.incomplete_reports || []).length) {
                        openIncompleteWizard();
                    } else {
                        showModal('پایان عملیات', displayMsg, 'alert');
                    }
                }, 1000); 
            }
        }, 800);
    } catch(e) {
        showModal('خطا', 'مشکل در ارتباط با سرور.', 'alert');
    }
}

// --- Grid & Data Logic ---
document.addEventListener('DOMContentLoaded', () => {
    const dbMenu = document.getElementById('dbMenu');
    if(dbMenu) dbMenu.classList.add('open');

    // Status Widget
    let statusContainer = document.getElementById('statusContainer');
    if (!statusContainer) {
        statusContainer = document.createElement('div');
        statusContainer.id = 'statusContainer';
        statusContainer.className = 'status-widget';
        const statusText = document.createElement('span');
        statusText.id = 'statusText';
        statusText.className = 'status-text';
        statusText.innerText = 'بررسی...';
        const statusDot = document.createElement('div');
        statusDot.id = 'serverStatus';
        statusDot.className = 'status-indicator';
        statusContainer.appendChild(statusText);
        statusContainer.appendChild(statusDot);
        document.body.appendChild(statusContainer);
    }

    // Offline Overlay
    if (!document.getElementById('offlineOverlay')) {
        const offOverlay = document.createElement('div');
        offOverlay.id = 'offlineOverlay';
        offOverlay.innerHTML = `
            <i class="fa-solid fa-plug-circle-xmark" style="font-size: 60px; color: var(--danger); margin-bottom: 20px; animation: pulse-red 1s infinite;"></i>
            <div class="offline-msg-title">ارتباط با سرور قطع شد</div>
            <div class="offline-msg-sub">لطفاً اتصال برنامه را بررسی کنید. در حال تلاش برای اتصال مجدد...</div>
        `;
        document.body.appendChild(offOverlay);
    }

    const commonOpts = { 
        defaultColDef: { sortable: true, resizable: true, filter: true, flex: 1 },
        animateRows: true,
        enableRtl: false,
        overlayNoRowsTemplate: '<span style="color: var(--text-muted); font-size: 14px; padding: 20px;">موردی با این مشخصات پیدا نشد</span>',
        getRowStyle: params => {
            if (params.data && params.data.status === 'FAIL') return { background: 'rgba(244, 63, 94, 0.1)', color: '#f43f5e' };
            if (params.data && params.data.result === 'FAIL') return { background: 'rgba(244, 63, 94, 0.1)', color: '#f43f5e' };
            if (params.data && params.data.status === 'PASS') return { color: '#10b981' };
            return null;
        }
    };

    const repCols = [
        { 
            field: "filename", 
            headerName: "Filename", 
            flex: 2,
            filter: 'agTextColumnFilter', // فعال کردن فیلتر متنی
            cellStyle: { cursor: 'pointer', color: '#38bdf8', textDecoration: 'underline' } 
        },
        { 
            colId: "date_time",
            headerName: "Date & Time", 
            valueGetter: p => p.data ? (p.data.report_date + ' ' + p.data.report_time) : '', 
            flex: 1.5 
        },
        { field: "status", headerName: "Status", maxWidth: 90, filter: 'agTextColumnFilter' },
        { field: "count", headerName: "Errors", maxWidth: 90, filter: 'agNumberColumnFilter' }
    ];
    
    gridRep = agGrid.createGrid(document.getElementById('gridReports'), {
        theme: 'legacy',
        ...commonOpts, 
        columnDefs: repCols, 
        // FIX: rowSelection object instead of string
        rowSelection: { mode: 'singleRow' },
        rowModelType: 'infinite',
        cacheBlockSize: 100,
        maxBlocksInCache: 10,
        onRowSelected: onReportSelect, 
        onCellDoubleClicked: onReportDoubleClk, 
        onCellClicked: onReportClick 
    });

    const detCols = [
        { field: "step", headerName: "Step", maxWidth: 80 },
        { field: "type", headerName: "Type", maxWidth: 80 },
        { field: "device", headerName: "Device" },
        { field: "ideal", headerName: "Ideal" },
        { field: "ch_plus", headerName: "CH+", maxWidth: 90 },
        { field: "ch_minus", headerName: "CH-", maxWidth: 90 },
        { field: "t_plus", headerName: "T+", maxWidth: 90 },
        { field: "t_minus", headerName: "T-", maxWidth: 90 },
        { field: "meas", headerName: "Meas" },
        { field: "error_pct", headerName: "Err %" },
        { field: "result", headerName: "Result", maxWidth: 80 }
    ];
    gridDet = agGrid.createGrid(document.getElementById('gridDetails'), {
        theme: 'legacy',
        ...commonOpts, columnDefs: detCols
    });

    document.querySelectorAll('.filter-input').forEach(inp => {
        inp.addEventListener('keydown', (e) => { if(e.key === 'Enter') refreshData(); });
    });

    fetch('/api/get_active_path')
        .then(r => r.json())
        .then(data => {
            if(data.path) showPath(data.path);
        })
        .catch(err => console.log('Config load error', err));

    refreshData();
});

function getFilterQuery() {
    const params = {};
    document.querySelectorAll('.filter-input').forEach(inp => {
        if(inp.value) params[inp.id.replace('f_', '')] = inp.value;
    });
    if(document.getElementById('date_from').value) params['date_from'] = document.getElementById('date_from').value;
    if(document.getElementById('time_from').value) params['time_from'] = document.getElementById('time_from').value;
    if(document.getElementById('date_to').value) params['date_to'] = document.getElementById('date_to').value;
    if(document.getElementById('time_to').value) params['time_to'] = document.getElementById('time_to').value;
    return new URLSearchParams(params).toString();
}

// --- ساخت Datasource برای Infinite Scrolling ---
function createDataSource(onDataLoaded = null) {
    return {
        getRows: (params) => {
            // FIX: Using setGridOption for loading overlay
            if (params.startRow === 0 && gridRep) {
                 gridRep.setGridOption('loading', true);
            }

            let q = getFilterQuery();
            let url = `/api/reports?${q}&start=${params.startRow}&end=${params.endRow}`;
            
            // 1. اضافه کردن پارامترهای سورت
            if (params.sortModel && params.sortModel.length > 0) {
                const sortModel = params.sortModel[0];
                url += `&sort=${sortModel.colId}&order=${sortModel.sort}`;
            }

            // 2. اضافه کردن فیلترهای هدر جدول به URL
            if (params.filterModel) {
                const getOperator = (type) => {
                    if (type === 'lessThan') return '<';
                    if (type === 'lessThanOrEqual') return '<=';
                    if (type === 'greaterThan') return '>';
                    if (type === 'greaterThanOrEqual') return '>=';
                    if (type === 'equals') return '=';
                    return ''; 
                };

                const getTextFilterValue = (model) => {
                    let val = model.filter;
                    if (!val) return '';
                    if (model.type === 'startsWith') return '^' + val; 
                    if (model.type === 'endsWith') return val + '$';   
                    if (model.type === 'equals') return '=' + val;     
                    return val; 
                };

                if (params.filterModel.filename) {
                    const val = getTextFilterValue(params.filterModel.filename);
                    url += `&filename=${encodeURIComponent(val)}`;
                }
                
                if (params.filterModel.status) {
                    const val = getTextFilterValue(params.filterModel.status);
                    url += `&status=${encodeURIComponent(val)}`;
                }
                
                if (params.filterModel.count) {
                    const model = params.filterModel.count;
                    if (model.type === 'inRange') {
                        url += `&count=>=${model.filter} AND <=${model.filterTo}`;
                    } else {
                        const op = getOperator(model.type);
                        const finalOp = op || (model.type === 'contains' ? '' : '='); 
                        url += `&count=${finalOp}${model.filter}`;
                    }
                }
            }
            
            fetch(url)
                .then(r => r.json())
                .then(data => {
                    params.successCallback(data.rows, data.total_count);
                    
                    // FIX: Using setGridOption for loading/noRows overlay
                    if (gridRep) {
                        gridRep.setGridOption('loading', false);
                        if (!data.rows || data.rows.length === 0) {
                            // gridRep.showNoRowsOverlay(); // Deprecated in v32, handled automatically by grid if configured, or keep for older versions
                        }
                    }

                    if (onDataLoaded) {
                        onDataLoaded();
                    }
                })
                .catch(err => {
                    console.error(err);
                    params.failCallback();
                    if (gridRep) gridRep.setGridOption('loading', false);
                    if (onDataLoaded) onDataLoaded();
            });
        }
    };
}

async function refreshData() {
    // 0. Auto-fill Missing Times
    const dFrom = document.getElementById('date_from');
    const tFrom = document.getElementById('time_from');
    const dTo = document.getElementById('date_to');
    const tTo = document.getElementById('time_to');

    if (dFrom.value && !tFrom.value) tFrom.value = '00:00:00';
    if (dTo.value && !tTo.value) tTo.value = '23:59:59';

    // 1. نمایش لودینگ روی دکمه سرچ
    const btnSearch = document.getElementById('btnSearch');
    let originalIcon = null;
    if(btnSearch) {
        originalIcon = btnSearch.innerHTML; 
        btnSearch.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>'; 
        btnSearch.disabled = true;
    }

    // 2. نمایش لودینگ روی جدول
    if (gridRep) gridRep.setGridOption('loading', true);

    const q = getFilterQuery();
    const safeFetch = (url, def) => fetch(url).then(r => r.ok ? r.json() : def).catch(() => def);
    
    // دریافت آمار
    const s = await safeFetch(`/api/stats?${q}`, {total:0, passed:0, failed:0, yield:'0%', fail_rate:'0%'});
    
    document.getElementById('lbl-total').innerText = s.total;
    document.getElementById('lbl-pass').innerText = s.passed;
    document.getElementById('lbl-fail').innerText = s.failed;
    document.getElementById('lbl-yield').innerText = s.yield;
    document.getElementById('lbl-rate').innerText = s.fail_rate;

    // تنظیم دیتاسورس جدول
    if (gridRep) {
        const dataSource = createDataSource(() => {
            if(btnSearch && originalIcon) {
                btnSearch.innerHTML = originalIcon;
                btnSearch.disabled = false;
            }
        });
        gridRep.setGridOption('datasource', dataSource);
    } else {
        if(btnSearch && originalIcon) {
            btnSearch.innerHTML = originalIcon;
            btnSearch.disabled = false;
        }
    }
    
    // لود خودکار نمودارها بر اساس تب فعال
    if(document.getElementById('view-charts').classList.contains('active') && typeof loadCharts === 'function') {
        await loadCharts();
    }
    if(document.getElementById('view-maintenance').classList.contains('active') && typeof loadMaintenanceCharts === 'function') {
        loadMaintenanceCharts();
    }
    // آپدیت برای تب جدید Optimizer
    // در اینجا نیازی به فراخوانی خودکار آنالیز نیست چون دکمه Run Analysis دارد
}

function clearFilters() {
    document.querySelectorAll('.filter-input').forEach(inp => inp.value = '');
    refreshData();
}

function clearReportsGridFilters() {
    if (gridRep) {
        gridRep.setFilterModel(null);
        refreshData(); 
    }
}

function clearDetailsGridFilters() {
    if (gridDet) {
        gridDet.setFilterModel(null);
    }
}

async function onReportSelect(e) {
    if(!e.node.isSelected()) return;
    if (!e.data) return;

    // FIX: showLoadingOverlay replacement for details grid
    if(gridDet) gridDet.setGridOption('loading', true);
    
    const d = await fetch(`/api/details/${e.data.id}`).then(r=>r.json());
    gridDet.setGridOption('rowData', d);
    if(gridDet) gridDet.setGridOption('loading', false);
}

async function onReportClick(e) {
    if (e.column.colId === 'filename' && e.data && e.data.filepath) {
        // Optional logic
    }
}

async function onReportDoubleClk(e) {
    if(e.data && e.data.filepath) {
        fetch('/api/open_file', {
            method:'POST',
            headers:{'Content-Type':'application/json', 'X-CSRF-Token': getCsrfToken()},
            body:JSON.stringify({filepath: e.data.filepath})
        }).then(async res => {
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                showModal('خطا', err.error || 'باز کردن فایل ناموفق بود.', 'alert');
            }
        }).catch(() => showModal('خطا', 'خطا در ارتباط با سرور هنگام باز کردن فایل.', 'alert'));
    }
}

function setTab(t) {
    document.querySelectorAll('.view').forEach(e=>e.classList.remove('active'));
    document.querySelectorAll('.tab').forEach(e=>e.classList.remove('active'));
    document.getElementById('view-'+t).classList.add('active');
    
    if (event && event.target) {
        event.target.classList.add('active');
    }
    
    if(t === 'charts' && typeof loadCharts === 'function') loadCharts();
    if(t === 'maintenance' && typeof loadMaintenanceCharts === 'function') loadMaintenanceCharts();
    
    // پشتیبانی از تب Optimizer
    if(t === 'optimizer') {
        // اگر لازم باشد هنگام باز شدن تب، سایز ستون‌ها ریست شود
        // چون گرید مخفی بوده، گاهی اوقات رندر اولیه درست نیست
        setTimeout(() => {
            if (typeof gridOpt !== 'undefined' && gridOpt) {
                gridOpt.sizeColumnsToFit();
            }
        }, 100);
    }
}

function exportCSV() { window.location.href = `/api/export_csv?${getFilterQuery()}`; }

function exportReportsCSV() {
    exportCSV();
}

function exportDetailsCSV() {
    if (!gridDet) return;
    const rowCount = gridDet.getDisplayedRowCount();
    if (rowCount === 0) {
        showModal('توجه', 'جدول جزئیات خالی است. لطفاً ابتدا یک گزارش را انتخاب کنید.', 'alert');
        return;
    }
    gridDet.exportDataAsCsv({
        fileName: 'ICT_Report_Details.csv',
        allColumns: true
    });
}

function updateServerStatus(isOnline) {
    const el = document.getElementById('serverStatus');
    const textEl = document.getElementById('statusText');
    const offOverlay = document.getElementById('offlineOverlay'); 
    
    if(el) {
        if(isOnline) {
            el.classList.add('online');
            el.classList.remove('offline');
            if(textEl) {
                textEl.innerText = "متصل به سرور";
                textEl.style.color = "#10b981"; 
            }
            if(offOverlay) offOverlay.classList.remove('active'); 
        } else {
            el.classList.add('offline');
            el.classList.remove('online');
            if(textEl) {
                textEl.innerText = "عدم ارتباط";
                textEl.style.color = "#ef4444"; 
            }
            if(offOverlay) offOverlay.classList.add('active'); 
        }
    }
}

setInterval(() => {
    fetch('/api/heartbeat', {method:'POST'})
        .then(r => {
            if(r.ok) updateServerStatus(true);
            else updateServerStatus(false);
        })
        .catch(e => {
            console.log('Server disconnected');
            updateServerStatus(false);
        });
}, 5000);