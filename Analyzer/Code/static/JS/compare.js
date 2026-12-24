// -------------------------------------------------------------------
// Module: Pattern Compare Frontend Logic (Preserve Order + Column Selection)
// -------------------------------------------------------------------

// خنثی‌سازی متنِ آمده از فایل (جلوگیری از XSS)
function escapeHtml(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

document.addEventListener('DOMContentLoaded', () => {
    setupFileInput('boxOld', 'fileOld', 'nameOld');
    setupFileInput('boxNew', 'fileNew', 'nameNew');
});

function setupFileInput(boxId, inputId, nameId) {
    const box = document.getElementById(boxId);
    const input = document.getElementById(inputId);
    const nameEl = document.getElementById(nameId);

    const updateUI = () => {
        if (input.files.length > 0) {
            nameEl.innerText = input.files[0].name;
            nameEl.style.display = 'block';
            box.querySelector('p').style.display = 'none';
            const icon = box.querySelector('i');
            icon.className = 'fa-solid fa-file-code'; 
            box.style.borderColor = 'var(--success)';
            box.style.background = 'rgba(30, 41, 59, 0.9)';
            
            if (inputId === 'fileOld') {
                extractHeaders(input.files[0]);
            }
        }
    };

    box.addEventListener('dragover', (e) => { e.preventDefault(); box.classList.add('dragover'); });
    box.addEventListener('dragleave', () => { box.classList.remove('dragover'); });
    box.addEventListener('drop', (e) => { 
        e.preventDefault(); 
        box.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            input.files = e.dataTransfer.files;
            updateUI();
        }
    });

    input.addEventListener('change', updateUI);
}

function extractHeaders(file) {
    const reader = new FileReader();
    reader.onload = function(e) {
        const text = e.target.result;
        const firstLine = text.split('\n')[0];
        if (firstLine) {
            const headers = firstLine.split(',').map(h => h.trim()).filter(h => h && h !== 'Device');
            generateColumnCheckboxes(headers);
        }
    };
    reader.readAsText(file);
}

function generateColumnCheckboxes(headers) {
    const container = document.getElementById('colCheckboxes');
    const selectorDiv = document.getElementById('colSelector');
    container.innerHTML = ''; 
    
    headers.forEach(header => {
        const isChecked = !header.toLowerCase().includes('meas'); 
        
        const label = document.createElement('label');
        label.className = `col-checkbox-label ${isChecked ? 'checked' : ''}`;
        
        label.innerHTML = `
            <input type="checkbox" value="${escapeHtml(header)}" ${isChecked ? 'checked' : ''} style="display:none">
            <i class="fa-regular ${isChecked ? 'fa-square-check' : 'fa-square'}"></i>
            <span>${escapeHtml(header)}</span>
        `;
        
        const input = label.querySelector('input');
        input.addEventListener('change', function() {
            const icon = label.querySelector('i');
            if (this.checked) {
                icon.classList.replace('fa-square', 'fa-square-check');
                label.classList.add('checked');
            } else {
                icon.classList.replace('fa-square-check', 'fa-square');
                label.classList.remove('checked');
            }
        });
        
        container.appendChild(label);
    });
    
    if (headers.length > 0) {
        selectorDiv.style.display = 'block';
    }
}

async function startComparison() {
    const fileOld = document.getElementById('fileOld').files[0];
    const fileNew = document.getElementById('fileNew').files[0];
    const btn = document.getElementById('btnCompare');
    const msg = document.getElementById('statusMsg');
    const tableHead = document.querySelector('#diffTable thead tr');
    const tableBody = document.querySelector('#diffTable tbody');
    const summary = document.getElementById('summaryText');

    if (!fileOld || !fileNew) {
        alert('لطفاً هر دو فایل را انتخاب کنید.');
        return;
    }

    const ignoredColumns = [];
    document.querySelectorAll('#colCheckboxes input[type="checkbox"]').forEach(chk => {
        if (!chk.checked) {
            ignoredColumns.push(chk.value);
        }
    });
    
    if (ignoredColumns.length === 0 && document.getElementById('colCheckboxes').children.length === 0) {
         ignoredColumns.push('Meas', 'Meas.');
    }

    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> در حال تحلیل...';
    msg.innerText = 'در حال ارسال فایل‌ها و پردازش...';
    tableBody.innerHTML = '<tr><td colspan="100" style="text-align:center; padding:30px;">در حال بارگذاری...</td></tr>';
    tableHead.innerHTML = '';

    const formData = new FormData();
    formData.append('old_file', fileOld);
    formData.append('new_file', fileNew);
    formData.append('ignored_columns', ignoredColumns.join(','));

    try {
        const response = await fetch('/api/compare_files', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();

        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-magnifying-glass-chart"></i> شروع تحلیل و مقایسه';
        
        if (result.error) {
            msg.innerText = 'خطا: ' + result.error;
            tableBody.innerHTML = `<tr><td colspan="100" style="color:var(--danger); text-align:center;">${escapeHtml(result.error)}</td></tr>`;
            return;
        }

        msg.innerText = 'تحلیل با موفقیت انجام شد.';
        renderFullRowResults(result, tableHead, tableBody, summary);

    } catch (error) {
        console.error(error);
        btn.disabled = false;
        btn.innerHTML = 'تلاش مجدد';
        msg.innerText = 'خطا در ارتباط با سرور.';
    }
}

function renderFullRowResults(data, thead, tbody, summary) {
    summary.innerText = `تغییرات: ${data.summary.total_changes} مورد (قدیم: ${data.summary.old_count} | جدید: ${data.summary.new_count})`;
    
    if (data.diffs.length === 0) {
        tbody.innerHTML = '<tr><td colspan="100" style="text-align:center; padding:50px; color:var(--success);"><i class="fa-solid fa-check-circle" style="font-size:30px; display:block; margin-bottom:10px;"></i>هیچ تغییری یافت نشد. فایل‌ها یکسان هستند.</td></tr>';
        return;
    }

    // استفاده از هدرهایی که بک‌اند برگردانده تا ترتیب فایل حفظ شود
    let columns = [];
    if (data.headers && data.headers.length > 0) {
        // حذف Device چون جداگانه هندل می‌شود
        columns = data.headers.filter(k => k !== 'Device');
    } else {
        // فال‌بک (اگر هدر از بک‌اند نیامد)
        let sampleData = {};
        for (let item of data.diffs) {
            if (item.status === 'MODIFIED') { sampleData = item.full_new; break; }
            if (item.status === 'ADDED') { sampleData = item.details; break; }
            if (item.status === 'REMOVED') { sampleData = item.details; break; }
        }
        columns = Object.keys(sampleData).filter(k => k !== 'Device');
    }

    columns.unshift('Device'); 
    const displayColumns = ['Status', ...columns];

    let headHtml = '';
    displayColumns.forEach(col => {
        headHtml += `<th>${escapeHtml(col)}</th>`;
    });
    thead.innerHTML = headHtml;

    let bodyHtml = '';
    data.diffs.forEach(item => {
        let rowClass = '';
        let statusBadge = '';
        let rowData = {};

        if (item.status === 'MODIFIED') {
            rowClass = ''; 
            statusBadge = '<span class="status-badge st-modified">MODIFIED</span>';
            rowData = item.full_new;
        } else if (item.status === 'ADDED') {
            rowClass = 'row-added';
            statusBadge = '<span class="status-badge st-added">ADDED</span>';
            rowData = item.details;
        } else if (item.status === 'REMOVED') {
            rowClass = 'row-removed';
            statusBadge = '<span class="status-badge st-removed">REMOVED</span>';
            rowData = item.details;
        }

        bodyHtml += `<tr class="${rowClass}">`;
        
        displayColumns.forEach((col, index) => {
            if (col === 'Status') {
                bodyHtml += `<td>${statusBadge}</td>`;
            } else {
                let cellValue = rowData[col] || '-';
                let cellClass = '';
                
                if (item.status === 'MODIFIED' && item.changes && item.changes[col]) {
                    cellClass = 'cell-changed';
                    cellValue = item.changes[col]; 
                }
                if (col === 'Device') cellClass += ' cell-device';

                bodyHtml += `<td class="${cellClass}">${escapeHtml(cellValue)}</td>`;
            }
        });

        bodyHtml += '</tr>';
    });

    tbody.innerHTML = bodyHtml;
}