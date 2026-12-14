/* -------------------------------------------------------------------
   Project: ICT Analyzer Pro
   Module: Pattern Optimizer Logic (Frontend)
   Version: 27.24
   Description: مدیریت جدول هوشمند، فیلترها و مودال‌های بخش بهینه‌ساز
   Last Updated: 2026-02-11
   ------------------------------------------------------------------- */

let gridOpt; // متغیر سراسری برای دسترسی به نمونه Ag-Grid

/**
 * فرمت‌دهی اعداد به سبک مهندسی (مانند 4.7k, 10u)
 */
function formatEngineering(params) {
    const num = params.value;
    if (num == null || isNaN(num)) return '';
    if (num === 0) return '0';
    
    const abs = Math.abs(num);
    if (abs < 1e-12) return '0'; 

    const suffixes = [
        { v: 1e12, s: 'T' }, { v: 1e9, s: 'G' }, { v: 1e6, s: 'M' },
        { v: 1e3, s: 'k' }, { v: 1, s: '' },
        { v: 1e-3, s: 'm' }, { v: 1e-6, s: 'u' }, { v: 1e-9, s: 'n' }, { v: 1e-12, s: 'p' }
    ];

    for (let s of suffixes) {
        if (abs >= s.v) return (num / s.v).toFixed(3).replace(/\.000$/, '') + s.s;
    }
    return num.toExponential(2);
}

/**
 * فرمت‌دهی اعداد درصدی با دو رقم اعشار
 */
function formatPercent(params) {
    const num = params.value;
    if (num == null || isNaN(num)) return '-';
    return num.toFixed(2) + '%';
}

/**
 * رندر کننده ستون وضعیت (Status) با رنگ‌بندی‌های مختلف
 */
function statusRenderer(params) {
    const val = params.value;
    if (val === 'Stable') return '<span class="status-badge status-stable">Stable</span>';
    if (val === 'High Var') return '<span class="status-badge status-high-var">High Var</span>';
    if (val === 'Low Data') return '<span class="status-badge status-low-data">Low Data</span>';
    return val;
}

// راه‌اندازی اولیه پس از لود شدن صفحه
document.addEventListener('DOMContentLoaded', () => {
    const gridDiv = document.getElementById('gridOptimizer');
    if (gridDiv) {
        initOptimizerGrid(gridDiv);
    }
});

/**
 * پیکربندی و ساخت جدول Ag-Grid
 */
function initOptimizerGrid(gridDiv) {
    const columnDefs = [
        // 1. گروه اطلاعات عمومی
        { 
            headerName: "General Info",
            children: [
                { 
                    field: "step", headerName: "Step", pinned: 'left', width: 80, 
                    headerTooltip: "شماره مرحله تست در برنامه"
                },
                { 
                    field: "device", headerName: "Device", pinned: 'left', width: 140, 
                    filter: 'agTextColumnFilter', cellStyle: {fontWeight:'bold', color:'white'},
                    headerTooltip: "نام قطعه تست شده (از فایل لاگ)"
                },
                { 
                    field: "status", headerName: "Health", width: 100, cellRenderer: statusRenderer,
                    headerTooltip: "وضعیت پایداری اندازه‌گیری‌ها"
                },
                { 
                    headerName: "Samples", width: 80,
                    valueGetter: p => p.data.clean_samples,
                    cellStyle: {color: '#94a3b8', fontStyle: 'italic'},
                    headerTooltip: "تعداد نمونه‌های معتبر"
                }
            ]
        },
        // 2. گروه Measurement
        {
            headerName: "Measurement", 
            headerClass: 'header-group-blue',
            children: [
                { 
                    field: "ref_std", headerName: "Nominal", cellClass: 'cell-blue', width: 100, valueFormatter: formatEngineering,
                    headerTooltip: "مقدار نامینال (استاندارد) قطعه"
                },
                { 
                    field: "avg", headerName: "Biweight", cellClass: 'cell-blue font-bold-num', width: 100, valueFormatter: formatEngineering,
                    headerTooltip: "میانگین مقاوم با روش Tukey's Biweight"
                }
            ]
        },
        // 3. Suggestion (Center)
        {
            headerName: "Suggestion",
            headerClass: 'header-group-pink',
            children: [
                { 
                    field: "cpk_std", headerName: "Center", cellClass: 'cell-pink font-bold-num', width: 110, valueFormatter: formatEngineering,
                    headerTooltip: "مرکز پیشنهادی جدید"
                }
            ]
        },
        // 4. Variation (Sigma)
        {
            headerName: "Variation", 
            headerClass: 'header-group-blue',
            children: [
                { 
                    field: "std", headerName: "Sigma (σ)", cellClass: 'cell-blue', width: 90, valueFormatter: formatEngineering,
                    headerTooltip: "انحراف معیار"
                }
            ]
        },
        // 5. Limits (Current)
        {
            headerName: "Limits",
            headerClass: 'header-group-green',
            children: [
                { 
                    headerName: "Range (%)", cellClass: 'cell-green', width: 120,
                    valueGetter: p => `+${p.data.ref_tp}% / -${p.data.ref_tm}%`,
                    headerTooltip: "حدود بالا و پایین فعلی"
                }
            ]
        },
        // 6. Lower Bound Analysis
        {
            headerName: "Lower Bound Analysis",
            headerClass: 'header-group-green',
            children: [
                { 
                    field: "min_err", headerName: "Min Err%", cellClass: 'cell-green', width: 90, valueFormatter: formatPercent,
                    headerTooltip: "کمترین درصد خطای مشاهده شده"
                },
                { 
                    field: "min", headerName: "Min", cellClass: 'cell-blue', width: 90, valueFormatter: formatEngineering,
                    headerTooltip: "کمترین مقدار اندازه‌گیری شده"
                },
                { 
                    field: "cpk_tm", headerName: "New T-", cellClass: 'cell-pink', width: 90, valueFormatter: formatPercent,
                    headerTooltip: "حد پایین پیشنهادی جدید (محاسبه نامتقارن)"
                }
            ]
        },
        // 7. Upper Bound Analysis
        {
            headerName: "Upper Bound Analysis",
            headerClass: 'header-group-green',
            children: [
                { 
                    field: "max_err", headerName: "Max Err%", cellClass: 'cell-green font-bold-num', width: 100, valueFormatter: formatPercent,
                    headerTooltip: "بیشترین درصد خطای مشاهده شده"
                },
                { 
                    field: "max", headerName: "Max", cellClass: 'cell-blue', width: 90, valueFormatter: formatEngineering,
                    headerTooltip: "بیشترین مقدار اندازه‌گیری شده"
                },
                { 
                    field: "cpk_tp", headerName: "New T+", cellClass: 'cell-pink', width: 90, valueFormatter: formatPercent,
                    headerTooltip: "حد بالای پیشنهادی جدید (محاسبه نامتقارن)"
                }
            ]
        }
    ];

    const gridOptions = {
        theme: "legacy",                     // فعال‌سازی تم قدیمی برای رفع خطای 239
        defaultColDef: { 
            sortable: true, 
            resizable: true, 
            filter: true 
        },
        columnDefs: columnDefs,
        rowData: [],
        animateRows: true,
        rowHeight: 42,
        headerHeight: 45,
        groupHeaderHeight: 30,
        // جایگزینی enableRangeSelection با cellSelection (اگر نیاز به انتخاب محدوده ندارید می‌توانید کاملاً حذف کنید)
        // cellSelection: false,           // غیرفعال کردن انتخاب سلول (اختیاری)
        rowSelection: {
            mode: 'multiRow',               // جایگزین 'multiple' برای انتخاب چند ردیف
            enableClickSelection: false,    // معادل suppressRowClickSelection = true
        },
        tooltipShowDelay: 0,
        overlayLoadingTemplate: '<span class="ag-overlay-loading-center">Processing...</span>',
        overlayNoRowsTemplate: '<span style="color:#64748b;">No data found</span>'
    };

    gridOpt = agGrid.createGrid(gridDiv, gridOptions);
}

/**
 * جمع‌آوری فیلترهای فعال از نوار ابزار اصلی (Main Dashboard)
 */
function getActiveFilters() {
    const getVal = (selector) => {
        const el = document.querySelector(selector);
        return el ? el.value.trim() : "";
    };
    return {
        date_from: getVal('#date_from'),
        date_to: getVal('#date_to'),
        time_from: getVal('#time_from') || "00:00:00",
        time_to: getVal('#time_to') || "23:59:59",
        filename: getVal('input[placeholder*="Filename"]'),
        dev: getVal('input[placeholder="Dev"]'),
        stp: getVal('input[placeholder="Stp"]'),
        typ: getVal('input[placeholder="Typ"]'),
        sigma: document.getElementById('opt_sigma')?.value || 4,
        max_samples: document.getElementById('opt_max_samples')?.value || 100000,
        // دریافت پارامترهای جدید
        iqr_low: document.getElementById('opt_iqr_low')?.value || 1.5,
        iqr_high: document.getElementById('opt_iqr_high')?.value || 1.5,
        sampling_mode: document.getElementById('opt_sampling')?.value || 'newest'
    };
}

/**
 * اجرای آنالیز با فراخوانی API
 */
async function runOptimizerAnalysis() {
    const btn = document.getElementById('btnAnalyze');
    const f = getActiveFilters();
    
    // ساخت کوئری استرینگ
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(f)) {
        if (value) params.append(key, value);
    }

    // تغییر وضعیت دکمه به حالت لودینگ
    btn.disabled = true;
    const originalContent = btn.innerHTML;
    btn.innerHTML = '<i class="fa-solid fa-microchip fa-bounce"></i> Processing...';
    
    if(gridOpt) gridOpt.showLoadingOverlay();
    
    try {
        const response = await fetch(`/api/optimizer/analyze?${params.toString()}`);
        if (!response.ok) throw new Error("Server Error");
        
        const data = await response.json();
        
        if (Array.isArray(data)) {
            if (gridOpt) {
                gridOpt.setGridOption('rowData', data);
                if(data.length === 0) gridOpt.showNoRowsOverlay();
            }
        } else if (data.error) {
            alert("Analysis Failed: " + data.error);
        }
    } catch (err) {
        console.error("Optimizer Error:", err);
        alert("Connection Failed. Check console.");
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalContent;
        if(gridOpt) gridOpt.hideOverlay();
    }
}

// --- مدیریت مودال Trend (بستن پنجره) ---
function closeTrendModal() {
    const el = document.getElementById('trendModalOverlay');
    if (el) el.classList.remove('active');
}

// برای دسترسی عمومی در HTML (مثلاً دکمه ضربدر)
window.closeTrendModal = closeTrendModal;