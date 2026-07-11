// ═══════════════════ TAB NAVIGATION ═══════════════════
document.querySelectorAll('.nav-links li').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.nav-links li').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        const tabId = tab.dataset.tab;
        document.querySelectorAll('.tab-content').forEach(tc => tc.classList.remove('active'));
        document.getElementById('tab-' + tabId).classList.add('active');

        if (tabId === 'gallery') loadGallery();
    });
});

// ═══════════════════ CHART.JS SETUP ═══════════════════
const chartCtx = document.getElementById('volumeChart').getContext('2d');
const trafficChart = new Chart(chartCtx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [{
            label: 'Total Volume',
            data: [],
            borderColor: '#3b82f6',
            backgroundColor: 'rgba(59, 130, 246, 0.1)',
            fill: true,
            tension: 0.2,
            borderWidth: 2,
            pointRadius: 0
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 0 },
        scales: {
            x: { display: false },
            y: {
                beginAtZero: true,
                grid: { color: '#222' },
                ticks: { color: '#737373', font: { family: 'JetBrains Mono', size: 10 } },
            }
        },
        plugins: { legend: { display: false } }
    }
});

// ═══════════════════ FETCH METRICS ═══════════════════
let globalMaxSpeed = 0;

async function updateMetrics() {
    try {
        const res = await fetch('/api/metrics');
        const data = await res.json();
        const c = data.counts;

        const totalCrossed = (c.car||0) + (c.bike||0) + (c.bus||0) + (c.truck||0);
        document.getElementById('kpi-total').textContent = totalCrossed;
        
        document.getElementById('bd-car').textContent = c.car || 0;
        document.getElementById('bd-bike').textContent = c.bike || 0;
        document.getElementById('bd-bus').textContent = c.bus || 0;
        document.getElementById('bd-truck').textContent = c.truck || 0;

        document.getElementById('kpi-live').textContent = data.live_objects;
        document.getElementById('kpi-fps').textContent = data.fps;

    } catch (err) { }
}

// ═══════════════════ FETCH EVENTS & HEALTH ═══════════════════
async function updateEvents() {
    try {
        const res = await fetch('/api/recent-events');
        const data = await res.json();

        // Update Chart
        if (data.history && data.history.length > 0) {
            trafficChart.data.labels = data.history.map(h => h.time);
            trafficChart.data.datasets[0].data = data.history.map(h => h.count);
            trafficChart.update('none');
        }

        // Update Table
        if (data.events && data.events.length > 0) {
            const tbody = document.getElementById('event-table-body');
            tbody.innerHTML = data.events.map(e => `
                <tr>
                    <td class="font-mono text-muted">${e.time}</td>
                    <td><span class="td-type ${e.type}">${e.icon} ${e.message}</span></td>
                    <td class="font-mono">${e.track_id}</td>
                    <td class="font-mono">${e.speed}</td>
                    <td class="font-mono">${e.conf}</td>
                    <td class="text-secondary">Logged by AI</td>
                </tr>
            `).join('');

            // Extract max speed from events if possible, or just keep a rolling max
            data.events.forEach(e => {
                if (e.speed !== '-') {
                    const s = parseInt(e.speed);
                    if (s > globalMaxSpeed) {
                        globalMaxSpeed = s;
                        document.getElementById('kpi-speed').innerHTML = `${globalMaxSpeed}<span class="kpi-unit">km/h</span>`;
                    }
                }
            });
        }
    } catch (err) { }
}

async function updateSystemHealth() {
    try {
        const res = await fetch('/api/system-health');
        const data = await res.json();
        
        document.getElementById('cpu-val').textContent = data.cpu + '%';
        document.getElementById('cpu-bar').style.width = data.cpu + '%';
        
        document.getElementById('mem-val').textContent = data.memory + '%';
        document.getElementById('mem-bar').style.width = data.memory + '%';
        
        document.getElementById('inf-val').textContent = data.inference_ms + 'ms';
    } catch (err) {}
}

// ═══════════════════ GALLERY & MODALS ═══════════════════
let galleryData = [];

async function loadGallery() {
    try {
        const res = await fetch('/api/violation-images');
        galleryData = await res.json();
        const grid = document.getElementById('gallery-grid');

        if (galleryData.length === 0) {
            grid.innerHTML = '<div style="color:#737373">No detections yet.</div>';
            return;
        }

        grid.innerHTML = galleryData.map((img, i) => `
            <div class="gal-img-wrap" onclick="openModal(${i})">
                <img src="${img.url}" loading="lazy">
                <div class="gal-overlay">
                    <span>${img.type}</span>
                    <span class="font-mono">${img.time}</span>
                </div>
            </div>
        `).join('');
    } catch (err) { }
}

// Modal Logic
const modal = document.getElementById('image-modal');
document.getElementById('modal-close').onclick = () => modal.classList.remove('active');
modal.onclick = (e) => { if(e.target === modal) modal.classList.remove('active'); };

window.openModal = function(index) {
    const data = galleryData[index];
    if(!data) return;
    document.getElementById('modal-img').src = data.url;
    document.getElementById('modal-type').textContent = data.type;
    document.getElementById('modal-id').textContent = data.track_id;
    document.getElementById('modal-speed').textContent = data.speed;
    document.getElementById('modal-conf').textContent = data.conf;
    document.getElementById('modal-time').textContent = data.time;
    modal.classList.add('active');
}

// ═══════════════════ INIT ═══════════════════
setInterval(updateMetrics, 1000);
setInterval(updateEvents, 1000);
setInterval(updateSystemHealth, 2000);

updateMetrics();
updateEvents();
updateSystemHealth();
