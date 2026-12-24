// -------------------------------------------------------------------
// Module: Maintenance & Pin Analytics Logic (Fixed & Optimized)
// -------------------------------------------------------------------

async function loadMaintenanceCharts() {
    // حل مشکل خطای undefined با چک کردن وجود window.charts
    if (!window.charts) window.charts = {};

    const noDataEl = document.getElementById('maintenanceNoData');
    const q = typeof getFilterQuery === 'function' ? getFilterQuery() : "";
    
    try {
        const response = await fetch(`/api/charts/pin-stats?${q}`);
        if (!response.ok) throw new Error("Maintenance API error");
        
        const data = await response.json();

        if (data && data.length > 0) {
            if (noDataEl) noDataEl.style.display = 'none';
            const canvas = document.getElementById('chartPinStats');
            if (!canvas) return;
            const ctx = canvas.getContext('2d');
            
            // پاکسازی حتمی نمودار قبلی
            if (window.charts['chartPinStats']) {
                window.charts['chartPinStats'].destroy();
                window.charts['chartPinStats'] = null;
            }

            // محدود کردن به 20 مورد اول
            const topData = data.slice(0, 20);
            const labels = topData.map(x => "Pin " + x.pin);
            const counts = topData.map(x => x.count);

            const gradient = ctx.createLinearGradient(0, 0, 0, 400);
            gradient.addColorStop(0, 'rgba(0, 242, 255, 0.8)'); 
            gradient.addColorStop(1, 'rgba(0, 114, 255, 0.1)'); 

            window.charts['chartPinStats'] = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'تعداد بردهای دارای خطا',
                        data: counts,
                        backgroundColor: gradient,
                        borderColor: '#00f2ff',
                        borderWidth: 1,
                        borderRadius: 5
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    onClick: (e, elements) => {
                        if (elements.length > 0) {
                            const index = elements[0].index;
                            const pinRaw = topData[index].pin;
                            loadPinDailyTrend(pinRaw);
                        }
                    },
                    onHover: (e, elements) => {
                        e.native.target.style.cursor = elements.length > 0 ? 'pointer' : 'default';
                    },
                    plugins: {
                        legend: { display: false },
                        datalabels: { display: false }, // حذف عدد بالای میله‌ها
                        tooltip: {
                            callbacks: {
                                label: (context) => `تعداد فایل‌های خطا: ${context.raw}`
                            }
                        }
                    },
                    scales: {
                        y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' } },
                        x: { grid: { display: false }, ticks: { color: '#94a3b8', font: { size: 10 } } }
                    }
                }
            });
        } else {
            if (window.charts['chartPinStats']) window.charts['chartPinStats'].destroy();
            if (noDataEl) noDataEl.style.display = 'block';
        }
    } catch (error) {
        console.error("Failed to load maintenance statistics:", error);
    }
}

async function loadPinDailyTrend(pinName) {
    if (!window.charts) window.charts = {};

    const label = document.getElementById('selectedPinLabel');
    const placeholder = document.getElementById('pinTrendPlaceholder');
    const q = typeof getFilterQuery === 'function' ? getFilterQuery() : "";
    
    if (placeholder) placeholder.style.display = 'none';
    if (label) label.innerText = "Pin " + pinName;
    
    try {
        const response = await fetch(`/api/charts/pin-daily-trend?pin=${encodeURIComponent(pinName)}&${q}`);
        const data = await response.json();

        const canvas = document.getElementById('chartPinDailyTrend');
        if (!canvas) return;
        const ctx = canvas.getContext('2d');
        
        if (window.charts['chartPinDailyTrend']) {
            window.charts['chartPinDailyTrend'].destroy();
            window.charts['chartPinDailyTrend'] = null;
        }

        const lineGradient = ctx.createLinearGradient(0, 0, 0, 350);
        lineGradient.addColorStop(0, 'rgba(255, 0, 85, 0.3)'); 
        lineGradient.addColorStop(1, 'rgba(255, 0, 85, 0)');

        window.charts['chartPinDailyTrend'] = new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.map(x => x.date),
                datasets: [{
                    label: 'تعداد بردها در این روز',
                    data: data.map(x => x.count),
                    borderColor: '#ff0055',
                    backgroundColor: lineGradient,
                    fill: true,
                    tension: 0.4,
                    borderWidth: 3,
                    pointRadius: 4,
                    pointBackgroundColor: '#0b1120',
                    pointBorderColor: '#ff0055',
                    pointBorderWidth: 2
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { 
                    legend: { display: false },
                    datalabels: { display: false }
                },
                scales: {
                    y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' } },
                    x: { grid: { display: false }, ticks: { color: '#94a3b8' } }
                }
            }
        });
    } catch (error) {
        console.error("Failed to load pin daily trend:", error);
    }
}