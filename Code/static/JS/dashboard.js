// -------------------------------------------------------------------
// Module: Dashboard Analytics Logic (Robust & Neon Update)
// -------------------------------------------------------------------

// بررسی بارگذاری کتابخانه Chart.js
if (typeof Chart !== 'undefined') {
    // تنظیمات پیش‌فرض برای ظاهر شیشه‌ای/نئونی
    Chart.defaults.color = '#94a3b8';
    Chart.defaults.borderColor = 'rgba(255, 255, 255, 0.05)';
    Chart.defaults.font.family = '"Vazirmatn", sans-serif';
    
    // ثبت پلاگین DataLabels در صورت وجود
    if (typeof ChartDataLabels !== 'undefined') {
        Chart.register(ChartDataLabels);
    }
} else {
    console.error("Chart.js library is not loaded!");
}

let charts = {};

// پالت رنگی نئون
const NEON_PALETTE = {
    blue:   '#00f2ff', // Electric Blue
    pink:   '#ff0055', // Hot Pink
    yellow: '#ffcc00', // Neon Yellow
    green:  '#00ff99', // Bright Green
    purple: '#bf00ff', // Vivid Purple
    orange: '#ff9900'
};

async function loadCharts() {
    console.log("Initializing Dashboard Charts...");

    // بررسی دسترسی به تابع فیلتر (از main.js)
    let q = "";
    if (typeof getFilterQuery === 'function') {
        q = getFilterQuery();
    } else {
        console.warn("getFilterQuery function missing, loading without filters.");
    }

    // تابع واکشی امن: در صورت خطا، null برمی‌گرداند تا بقیه نمودارها خراب نشوند
    const safeFetch = async (url) => {
        try {
            const r = await fetch(url);
            if (!r.ok) throw new Error(`HTTP Error ${r.status}`);
            return await r.json();
        } catch (e) {
            console.error(`Failed to load chart data from ${url}:`, e);
            return null;
        }
    };
    
    // دریافت داده‌ها به صورت موازی (Parallel)
    const [topFail, byType, errDistData, dateFail, dailyTrend] = await Promise.all([
        safeFetch(`/api/charts/top-failures?${q}`),
        safeFetch(`/api/charts/by-type?${q}`),
        safeFetch(`/api/charts/error-dist?${q}`),
        safeFetch(`/api/charts/date-fails?${q}`),
        safeFetch(`/api/charts/daily-trend?${q}`)
    ]);

    // --- 1. نمودار تفکیک خرابی (Doughnut) ---
    if(byType && byType.length > 0) {
        initChart('chartByType', 'doughnut', byType.map(x=>x.type), byType.map(x=>x.count), 
            [NEON_PALETTE.blue, NEON_PALETTE.pink, NEON_PALETTE.yellow, NEON_PALETTE.green, NEON_PALETTE.purple], false, true);
    } else {
        clearChart('chartByType');
    }
    
    // --- 2. نمودار بیشترین خرابی قطعات (Bar) ---
    if(topFail && topFail.length > 0) {
        const counts = topFail.map(x => x.count);
        // ایجاد گرادینت هوشمند بر اساس مقدار
        const maxVal = Math.max(...counts) || 1;
        const minVal = Math.min(...counts) || 0;
        
        // تولید رنگ طیفی از آبی تیره به صورتی نئون
        const startColor = {r: 40, g: 10, b: 20}; 
        const endColor = {r: 255, g: 0, b: 85};
        
        const spectrumColors = counts.map(val => {
            let pct = (maxVal === minVal) ? 1 : (val - minVal) / (maxVal - minVal);
            pct = 0.15 + (0.85 * pct); 
            const r = Math.round(startColor.r + (endColor.r - startColor.r) * pct);
            const g = Math.round(startColor.g + (endColor.g - startColor.g) * pct);
            const b = Math.round(startColor.b + (endColor.b - startColor.b) * pct);
            return rgbToHex(r, g, b);
        });

        initChart('chartTopFail', 'bar', topFail.map(x=>x.device), topFail.map(x=>x.count), spectrumColors);
    } else {
        clearChart('chartTopFail');
    }
    
    // --- 3. نمودار توزیع خطا (Stacked) ---
    if(errDistData && errDistData.datasets && errDistData.datasets.length > 0) {
        initStackedErrorChart(errDistData);
    } else {
        clearChart('chartError');
    }
    
    // --- 4. نمودار خرابی در روزها (Line) ---
    const msgEl = document.getElementById('msgDateFail');
    if(dateFail && dateFail.length > 0) {
        if(msgEl) msgEl.style.display = 'none';
        initChart('chartDateFail', 'line', dateFail.map(x=>x.date), dateFail.map(x=>x.count), NEON_PALETTE.blue, true);
    } else {
        clearChart('chartDateFail');
        if(msgEl) msgEl.style.display = 'block';
    }

    // --- 5. روند روزانه (Daily Trend - Pass/Fail) ---
    if(dailyTrend && dailyTrend.length > 0) {
        initDailyTrendChart(dailyTrend);
    } else {
        clearChart('chartDailyTrend');
    }
}

// --- توابع کمکی ---

function clearChart(id) {
    if(charts[id]) {
        charts[id].destroy();
        delete charts[id];
    }
}

// Helper: Convert RGB to Hex for Gradient Function
function componentToHex(c) {
    var hex = c.toString(16);
    return hex.length == 1 ? "0" + hex : hex;
}
function rgbToHex(r, g, b) {
    return "#" + componentToHex(r) + componentToHex(g) + componentToHex(b);
}

function createGradient(ctx, color) {
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, adjustColorOpacity(color, 0.9));  
    gradient.addColorStop(0.6, adjustColorOpacity(color, 0.5)); 
    gradient.addColorStop(1, adjustColorOpacity(color, 0.1));   
    return gradient;
}

function createLineGradient(ctx, color) {
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, adjustColorOpacity(color, 0.4)); 
    gradient.addColorStop(1, adjustColorOpacity(color, 0.0)); 
    return gradient;
}

// تابع اصلی ایجاد نمودار
function initChart(id, type, labels, data, colors, isFill=false, enablePercent=false) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d');
    clearChart(id);
    
    let bg, border;
    
    if (type === 'doughnut') {
        bg = colors;
        border = '#0b1120';
    } else {
        if (type === 'bar' && Array.isArray(colors) && colors.length > 1) {
            // آرایه رنگ‌ها برای هر ستون
            bg = colors.map(c => typeof c === 'string' && c.startsWith('rgb') ? c : createGradient(ctx, c));
            border = colors;
        } else {
            // تک رنگ
            const baseColor = Array.isArray(colors) ? colors[0] : colors;
            if (type === 'bar') {
                bg = createGradient(ctx, baseColor);
                border = baseColor;
            } else if (type === 'line') {
                bg = isFill ? createLineGradient(ctx, baseColor) : 'transparent';
                border = baseColor;
            }
        }
    }
    
    charts[id] = new Chart(ctx, {
        type: type,
        data: { 
            labels: labels, 
            datasets: [{ 
                data: data, 
                backgroundColor: bg, 
                borderColor: border, 
                borderWidth: type === 'doughnut' ? 0 : 2, 
                fill: isFill, 
                tension: 0.4, 
                borderRadius: type === 'bar' ? 6 : 0, 
                pointBackgroundColor: '#0f172a',
                pointBorderColor: Array.isArray(border) ? border[0] : border, 
                pointBorderWidth: 2,
                pointRadius: 4,
                pointHoverRadius: 7,
                hoverOffset: 10
            }] 
        },
        options: { 
            responsive: true, maintainAspectRatio: false,
            plugins: { 
                legend: { 
                    display: type==='doughnut', 
                    position:'right', 
                    labels: { color:'#cbd5e1', font:{size:11}, boxWidth: 12, padding: 15 } 
                },
                datalabels: {
                    display: enablePercent,
                    color: '#fff',
                    font: { weight: 'bold', size: 12 },
                    textShadowBlur: 4,
                    textShadowColor: 'black',
                    formatter: (value, ctx) => {
                        let sum = 0;
                        let dataArr = ctx.chart.data.datasets[0].data;
                        dataArr.map(data => { sum += data; });
                        if (sum === 0) return '0%';
                        let percentage = (value * 100 / sum).toFixed(1) + "%";
                        return (value * 100 / sum) > 4 ? percentage : '';
                    }
                }
            },
            scales: type!=='doughnut' ? { 
                y: { 
                    grid:{ color:'rgba(255,255,255,0.04)', drawBorder: false }, 
                    ticks:{ color:'#94a3b8', font:{size:10} },
                    beginAtZero: true
                }, 
                x: { 
                    grid:{ display:false }, 
                    ticks:{ color:'#94a3b8', font:{size:10} } 
                } 
            } : {}
        }
    });
}

function initDailyTrendChart(data) {
    const canvas = document.getElementById('chartDailyTrend');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    
    clearChart('chartDailyTrend');

    const dates = data.map(d => d.date);
    const fails = data.map(d => d.fail);
    const passes = data.map(d => d.pass);

    const failGradient = createLineGradient(ctx, NEON_PALETTE.pink);
    const passGradient = ctx.createLinearGradient(0, 0, 0, 400);
    passGradient.addColorStop(0, 'rgba(16, 185, 129, 0.2)'); 
    passGradient.addColorStop(1, 'rgba(16, 185, 129, 0.0)'); 

    charts['chartDailyTrend'] = new Chart(ctx, {
        type: 'line',
        data: {
            labels: dates,
            datasets: [
                {
                    label: 'Failures',
                    data: fails,
                    borderColor: NEON_PALETTE.pink,
                    backgroundColor: failGradient,
                    fill: true,
                    tension: 0.4,
                    borderWidth: 3,
                    pointBackgroundColor: '#0f172a',
                    pointBorderColor: NEON_PALETTE.pink,
                    order: 1
                },
                {
                    label: 'Passed',
                    data: passes,
                    borderColor: 'rgba(16, 185, 129, 0.4)',
                    backgroundColor: passGradient,
                    fill: true,
                    tension: 0.4,
                    borderWidth: 1,
                    borderDash: [5, 5],
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    order: 2
                }
            ]
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    display: true, position: 'top', align: 'end',
                    labels: { color: '#94a3b8', font:{size:10}, boxWidth: 10 }
                },
                datalabels: { display: false }
            },
            scales: {
                y: {
                    grid: { color: 'rgba(255,255,255,0.04)', drawBorder: false },
                    ticks: { color: '#94a3b8' },
                    beginAtZero: true
                },
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });
}

// Stacked Chart Logic
const STACK_COLORS = [
    NEON_PALETTE.blue,
    NEON_PALETTE.pink,
    NEON_PALETTE.yellow,
    NEON_PALETTE.green,
    NEON_PALETTE.purple,
    NEON_PALETTE.orange
];

function initStackedErrorChart(dataObj) {
    const canvas = document.getElementById('chartError');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    
    clearChart('chartError');
    
    const datasets = dataObj.datasets.map((ds, idx) => {
        const color = ds.label === 'OTHER' ? '#64748b' : STACK_COLORS[idx % STACK_COLORS.length];
        return {
            ...ds,
            backgroundColor: createGradient(ctx, color),
            borderColor: color,
            borderWidth: 1,
            borderRadius: 4,
            stack: 'Stack 0',
            barPercentage: 0.7
        };
    });

    charts['chartError'] = new Chart(ctx, {
        type: 'bar',
        data: { 
            labels: dataObj.labels, 
            datasets: datasets 
        },
        options: { 
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            scales: { 
                x: { 
                    stacked: true, 
                    grid:{display:false}, 
                    ticks:{color:'#94a3b8'} 
                }, 
                y: { 
                    stacked: true, 
                    grid:{color:'rgba(255,255,255,0.04)', drawBorder: false}, 
                    ticks:{color:'#94a3b8'} 
                } 
            },
            plugins: {
                tooltip: { 
                    enabled: true,
                    backgroundColor: 'rgba(15, 23, 42, 0.95)',
                    titleColor: '#fff',
                    bodyColor: '#e2e8f0',
                    borderColor: 'rgba(56, 189, 248, 0.3)',
                    borderWidth: 1,
                    padding: 10,
                    callbacks: {
                        label: function(context) {
                             let label = context.dataset.label || '';
                             if (label) { label += ': '; }
                             if (context.parsed.y !== null) { label += context.parsed.y; }
                             return label;
                        }
                    }
                },
                legend: { 
                    display: true, position: 'top', align: 'end',
                    labels: { color: '#94a3b8', font:{size:10}, boxWidth: 10 } 
                },
                datalabels: { display: false } 
            },
            onClick: async (e, elements, chart) => {
                const points = chart.getElementsAtEventForMode(e, 'index', { intersect: false }, true);
                if (points.length > 0) {
                    const index = points[0].index;
                    const binLabel = dataObj.labels[index];
                    await showErrorDetails(binLabel);
                }
            },
            onHover: (e, elements) => {
                e.native.target.style.cursor = elements.length > 0 ? 'pointer' : 'default';
            }
        }
    });
}

// escape مقادیر آمده از فایل گزارش پیش از قرارگیری در HTML (ایمنی XSS — بازبینی ۲۰۲۶-۱۲-۱۳)
function escapeCell(v) {
    return String(v).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

async function showErrorDetails(binLabel) {
    let q = "";
    if (typeof getFilterQuery === 'function') q = getFilterQuery();
    
    // افکت هایلایت
    const chartCanvas = document.getElementById('chartError');
    if (chartCanvas) {
        const panel = chartCanvas.closest('.chart-panel');
        if (panel) panel.classList.add('highlighted');
    }

    if(typeof openSidePanel === 'function') {
        openSidePanel(`در حال بارگذاری...`, `<div style="text-align:center; padding:20px; color:#aaa;">لطفاً صبر کنید...</div>`);
    }
    
    try {
        const res = await fetch(`/api/charts/error-details?${q}&bin=${encodeURIComponent(binLabel)}`);
        if(!res.ok) throw new Error("API Error");
        const data = await res.json();
        
        // --- SCROLL FIX: Added a wrapper with specific height and overflow ---
        let htmlContent = `<div style="max-height: calc(100vh - 140px); overflow-y: auto; padding-left: 8px; scrollbar-width: thin;">`;
        
        if (!data || data.length === 0) {
            htmlContent += `<div style="text-align:center; color:#ccc; padding:20px;">اطلاعاتی برای این بازه یافت نشد.</div>`;
        } else {
            const total = data.reduce((acc, curr) => acc + curr.count, 0);
            htmlContent += `<div style="margin-bottom:15px; font-size:0.9em; color:#94a3b8;">مجموع خرابی‌ها در این بازه: <span style="color:#fff; font-weight:bold;">${total}</span> مورد</div>`;

            data.forEach((group, idx) => {
                const color = STACK_COLORS[idx % STACK_COLORS.length];
                htmlContent += `
                <div style="margin-bottom: 20px; background: rgba(255,255,255,0.03); border-radius: 8px; padding: 15px; border-left: 4px solid ${group.type === 'OTHER' ? '#64748b' : color};">
                    <h4 style="color: var(--text-main); margin: 0 0 10px 0; display:flex; justify-content:space-between; align-items:center;">
                        <span style="font-size:1.1em; font-weight:700;">${escapeCell(group.type)}</span>
                        <span style="font-size:0.85em; background:rgba(255,255,255,0.1); padding:2px 8px; border-radius:4px;">${group.count}</span>
                    </h4>
                    <table style="width:100%; font-size: 0.9em; color: var(--text-muted); border-collapse: collapse;">
                        ${group.top_devices.map(d => `
                            <tr>
                                <td style="padding: 4px 0; border-bottom:1px solid rgba(255,255,255,0.02);">${escapeCell(d.device)}</td>
                                <td style="padding: 4px 0; border-bottom:1px solid rgba(255,255,255,0.02); text-align:left; color:#f43f5e;">${d.count}</td>
                            </tr>
                        `).join('')}
                    </table>
                </div>`;
            });
        }
        
        htmlContent += `</div>`; // Close Wrapper
        
        if(typeof openSidePanel === 'function') {
            openSidePanel(`جزئیات خطای بازه ${binLabel}`, htmlContent);
        }
        
    } catch (e) {
        if(typeof openSidePanel === 'function') {
            openSidePanel('خطا', `<div style="color:var(--danger); padding:20px;">مشکل در دریافت اطلاعات جزئیات.</div>`);
        }
        console.error(e);
    }
}

function adjustColorOpacity(hex, alpha) {
    if (!hex) return `rgba(255,255,255,${alpha})`;
    if (hex.startsWith('rgb')) {
        return hex.replace('rgb', 'rgba').replace(')', `, ${alpha})`);
    }
    if (!/^#([A-Fa-f0-9]{3}){1,2}$/.test(hex)) return hex;
    let c = hex.substring(1).split('');
    if(c.length === 3) c = [c[0], c[0], c[1], c[1], c[2], c[2]];
    c = '0x'+c.join('');
    return 'rgba('+[(c>>16)&255, (c>>8)&255, c&255].join(',')+','+alpha+')';
}

function escapePrintHtml(text) {
    return String(text == null ? '' : text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// Print Functions
function printChart(canvasId) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    
    const panel = canvas.closest('.chart-panel');
    const titleText = escapePrintHtml(panel ? panel.querySelector('.header-title').innerText : 'نمودار');

    const win = window.open('', 'Print', 'height=600,width=800');
    if (!win) return;
    writePrintStyles(win);
    
    win.document.write('<body>');
    win.document.write('<div class="print-container">');
    win.document.write('<div class="report-header">');
    win.document.write(`<h1>${titleText}</h1>`);
    win.document.write('<div class="meta">ICT Analyzer Pro &bull; Single Chart Report</div>');
    win.document.write('</div>');
    win.document.write('<div class="chart-wrapper">');
    win.document.write('<img src="' + canvas.toDataURL() + '">');
    win.document.write('</div>');
    win.document.write('</div></body></html>');
    
    win.document.close();
    win.focus();
    setTimeout(() => { win.print(); win.close(); }, 800);
}

function printAllCharts() {
    const chartIds = ['chartByType', 'chartError', 'chartTopFail', 'chartDateFail', 'chartDailyTrend'];
    
    const dFrom = document.getElementById('date_from').value;
    const tFrom = document.getElementById('time_from').value;
    const dTo = document.getElementById('date_to').value;
    const tTo = document.getElementById('time_to').value;
    
    let dateRangeStr = "";
    if (!dFrom && !dTo) dateRangeStr = "کل اطلاعات موجود";
    else {
        dateRangeStr = `بازه زمانی: ${dFrom || '...'} ${tFrom} تا ${dTo || '...'} ${tTo}`;
    }

    const stats = [
        { title: 'Total Reports', val: document.getElementById('lbl-total').innerText, bg: '#f8fafc', color: '#0f172a', border: '#cbd5e1' },
        { title: 'Passed', val: document.getElementById('lbl-pass').innerText, bg: '#ecfdf5', color: '#047857', border: '#10b981' },
        { title: 'Failed', val: document.getElementById('lbl-fail').innerText, bg: '#fef2f2', color: '#b91c1c', border: '#ef4444' },
        { title: 'Yield', val: document.getElementById('lbl-yield').innerText, bg: '#fffbeb', color: '#b45309', border: '#f59e0b' }
    ];

    const win = window.open('', 'PrintAll', 'height=900,width=1000');
    if (!win) return;
    writePrintStyles(win);
    
    win.document.write('<body>');
    win.document.write('<div class="print-container">');
    
    win.document.write('<div class="report-header">');
    win.document.write('<div>');
    win.document.write('<h1 style="margin-bottom:5px;">گزارش جامع تحلیلی ICT</h1>');
    win.document.write('<div style="opacity:0.9; font-size:12px;">سیستم مدیریت کیفیت و تحلیل داده‌های تولید</div>');
    win.document.write('</div>');
    win.document.write('<div style="text-align:left;">');
    win.document.write(`<div style="font-weight:bold; font-size:16px;">تاریخ پرینت: ${escapePrintHtml(new Date().toLocaleDateString('fa-IR'))}</div>`);
    win.document.write(`<div style="font-size:12px; opacity:0.8; margin-top:5px;">${escapePrintHtml(dateRangeStr)}</div>`);
    win.document.write('</div>');
    win.document.write('</div>');

    win.document.write('<div class="stats-row">');
    stats.forEach(s => {
        win.document.write(`
            <div class="stat-box" style="background:${s.bg}; border-bottom: 3px solid ${s.border};">
                <div class="stat-title" style="color:${s.color}">${escapePrintHtml(s.title)}</div>
                <div class="stat-value" style="color:${s.color}">${escapePrintHtml(s.val)}</div>
            </div>
        `);
    });
    win.document.write('</div>');
    
    chartIds.forEach(id => {
        const canvas = document.getElementById(id);
        if (canvas) {
            const panel = canvas.closest('.chart-panel');
            const titleText = panel ? panel.querySelector('.header-title').innerText : id;
            const cleanTitle = escapePrintHtml(titleText.replace('چاپ تکی', '').trim());
            
            win.document.write('<div class="chart-wrapper">');
            win.document.write(`<div class="chart-title"><span>${cleanTitle}</span></div>`);
            try {
                win.document.write('<img src="' + canvas.toDataURL() + '">');
            } catch(e) {
                win.document.write('<p style="color:#aaa">نمودار در دسترس نیست</p>');
            }
            win.document.write('</div>');
        }
    });
    
    const ver = escapePrintHtml(window.ICT_APP_VERSION || '');
    win.document.write(`<div class="footer">Generated by ICT Analyzer Pro ${ver ? 'v' + ver : ''} &bull; محرمانه داخلی</div>`);
    win.document.write('</div></body></html>');
    
    win.document.close();
    win.focus();
    setTimeout(() => { win.print(); win.close(); }, 1000);
}

function writePrintStyles(win) {
    win.document.write('<html><head><title>گزارش تحلیل</title>');
    win.document.write(`<link href="${window.location.origin}/static/offline-assets/fonts/vazirmatn/vazirmatn.css" rel="stylesheet">`);
    win.document.write(`
        <style>
            @page { size: A4; margin: 0; }
            body { 
                font-family: "Vazirmatn", sans-serif; 
                margin: 0; padding: 20px; 
                direction: rtl; 
                background-color: #f8fafc; 
                color: #334155;
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }
            .print-container {
                max-width: 210mm;
                margin: 0 auto;
            }
            
            .report-header {
                background: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 100%) !important;
                color: white !important;
                padding: 30px;
                border-radius: 0 0 15px 15px;
                margin-bottom: 30px;
                display: flex;
                justify-content: space-between;
                align-items: center;
                box-shadow: 0 4px 15px rgba(59, 130, 246, 0.2);
            }
            .report-header h1 { margin: 0; font-size: 26px; font-weight: 800; }
            
            .stats-row { display: flex; gap: 15px; margin-bottom: 30px; padding: 0 10px; }
            .stat-box { 
                flex: 1; 
                border-radius: 10px; 
                padding: 15px; 
                text-align: center;
                box-shadow: 0 2px 5px rgba(0,0,0,0.05);
                border: 1px solid #e2e8f0;
            }
            .stat-title { font-size: 11px; text-transform: uppercase; font-weight:700; margin-bottom: 5px; opacity: 0.8; }
            .stat-value { font-size: 22px; font-weight: 900; font-family: 'Consolas', 'Vazirmatn'; }
            
            .chart-wrapper {
                background: #fff;
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 20px;
                margin-bottom: 25px;
                break-inside: avoid;
                position: relative;
                box-shadow: 0 2px 8px rgba(0,0,0,0.03);
            }
            .chart-title {
                font-size: 15px;
                font-weight: 800;
                color: #1e293b;
                margin-bottom: 15px;
                padding-bottom: 10px;
                border-bottom: 2px solid #f1f5f9;
                display: flex; align-items: center;
            }
            .chart-title span {
                background: #f1f5f9; padding: 5px 10px; border-radius: 6px;
            }
            img { display: block; margin: 0 auto; max-width: 100%; max-height: 300px; object-fit: contain; }

            .footer {
                text-align: center; margin-top: 40px; padding-top: 15px;
                border-top: 1px solid #cbd5e1; color: #94a3b8; font-size: 11px;
            }

            @media print {
                body { background-color: #fff; }
                .report-header { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
                .stat-box { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
            }
        </style>
    `);
    win.document.write('</head>');
}