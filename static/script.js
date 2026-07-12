// ═══════════════════ TAB NAVIGATION ═══════════════════
document.querySelectorAll('.nav-links li').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.nav-links li').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        const tabId = tab.dataset.tab;
        document.querySelectorAll('.tab-content').forEach(tc => tc.classList.remove('active'));
        document.getElementById('tab-' + tabId).classList.add('active');

        if (tabId === 'gallery') loadGallery();
        if (tabId === 'challans') loadChallans();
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
    document.getElementById('modal-plate').textContent = data.plate || '-';
    document.getElementById('modal-speed').textContent = data.speed;
    document.getElementById('modal-conf').textContent = data.conf;
    document.getElementById('modal-time').textContent = data.time;
    modal.classList.add('active');
}

// ═══════════════════ CHALLANS & TICKETS ═══════════════════
async function loadChallans() {
    try {
        const res = await fetch('/api/challans');
        const data = await res.json();
        const tbody = document.getElementById('challan-table-body');
        
        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;color:#737373">No challans registered.</td></tr>';
            return;
        }

        tbody.innerHTML = data.map(v => {
            const helmetText = v.helmet_worn === -1 ? 'N/A' : (v.helmet_worn ? '✅ Yes' : '❌ No');
            const statusClass = v.is_paid ? 'paid' : 'unpaid';
            const statusLabel = v.is_paid ? 'Paid' : 'Unpaid';
            const actionBtn = v.is_paid 
                ? `<button class="btn-table-action btn-receipt" onclick="printReceipt(${v.id}, '${v.license_plate}', ${v.fine})">Print Receipt</button>`
                : `<button class="btn-table-action btn-pay" onclick="payChallan(${v.id})">Pay Challan</button>`;
            
            return `
                <tr>
                    <td class="font-mono">#${v.id}</td>
                    <td><span style="font-weight:600">${v.vehicle_type.toUpperCase()}</span> (ID ${v.track_id})</td>
                    <td class="font-mono" style="background:#1a1c23;padding:4px 10px;border-radius:4px;border:1px solid #333;display:inline-block;margin-top:10px">${v.license_plate}</td>
                    <td class="font-mono">${v.speed ? Math.round(v.speed) + ' km/h' : '-'}</td>
                    <td>${helmetText}</td>
                    <td class="text-secondary">${v.timestamp}</td>
                    <td class="font-mono" style="font-weight:600;color:#ef4444">$${v.fine}</td>
                    <td><span class="challan-badge ${statusClass}">${statusLabel}</span></td>
                    <td>${actionBtn}</td>
                </tr>
            `;
        }).join('');
    } catch (err) {}
}

async function payChallan(challanId) {
    try {
        const res = await fetch(`/api/pay-challan/${challanId}`, { method: 'POST' });
        const resData = await res.json();
        if (resData.success) {
            loadChallans();
        }
    } catch (err) {}
}

window.printReceipt = function(id, plate, fine) {
    alert(`-----------------------------------------\n       OFFICIAL TRAFFIC VIOLATION RECEIPT\n-----------------------------------------\nTicket ID: #${id}\nLicense Plate: ${plate}\nTotal Penalty Paid: $${fine}\nStatus: TRANSACTION COMPLETED / SETTLED\n-----------------------------------------`);
}

// ═══════════════════ TRAFFIC LIGHTS & EMERGENCY ═══════════════════
async function updateTrafficSignals() {
    try {
        const res = await fetch('/api/traffic-signals');
        const data = await res.json();
        
        // Handle emergency warning banner
        const banner = document.getElementById('emergency-banner');
        const badge = document.getElementById('signal-badge');
        
        if (data.emergency_active) {
            banner.style.display = 'flex';
            document.getElementById('emergency-road-display').textContent = data.emergency_road;
            badge.textContent = '🚨 EMERGENCY PRIORITY';
            badge.style.background = '#ef4444';
            badge.style.color = '#ffffff';
        } else {
            banner.style.display = 'none';
            badge.textContent = 'Normal Loop';
            badge.style.background = 'var(--bg-elevated)';
            badge.style.color = 'var(--text-secondary)';
        }

        // Cycle lanes to update color active states and timers
        const roads = ["R1", "R2", "R3", "R4"];
        roads.forEach(road => {
            const laneEl = document.getElementById(`lane-${road}`);
            const timerEl = document.getElementById(`timer-${road}`);
            const volEl = document.getElementById(`vol-${road}`);
            
            // Set volumes
            volEl.textContent = `Vol: ${data.volumes[road]}`;
            
            // Remove previous active classes
            laneEl.classList.remove('active-lane');
            document.getElementById(`light-${road}-red`).classList.remove('active');
            document.getElementById(`light-${road}-yellow`).classList.remove('active');
            document.getElementById(`light-${road}-green`).classList.remove('active');
            
            if (data.active_road === road) {
                laneEl.classList.add('active-lane');
                timerEl.textContent = data.timer + 's';
                
                // Set color
                document.getElementById(`light-${road}-${data.active_color}`).classList.add('active');
            } else {
                timerEl.textContent = '-';
                document.getElementById(`light-${road}-red`).classList.add('active');
            }
        });
    } catch (err) {}
}

async function triggerEmergency(roadId) {
    try {
        await fetch('/api/trigger-emergency', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ road_id: roadId })
        });
        updateTrafficSignals();
    } catch (err) {}
}

// ═══════════════════ CAMERA SWITCHING ═══════════════════
window.switchCamera = function(cameraId) {
    const videoEl = document.querySelector('.live-video');
    videoEl.src = `/video_feed/${cameraId}`;
    
    const titleEl = document.getElementById('camera-feed-title');
    const roadNames = {
        "R1": "Camera 01 Feed (R1 - North)",
        "R2": "Camera 02 Feed (R2 - South - Active)",
        "R3": "Camera 03 Feed (R3 - East)",
        "R4": "Camera 04 Feed (R4 - West)"
    };
    titleEl.textContent = roadNames[cameraId] || `Camera Feed (${cameraId})`;
}

// ═══════════════════ INIT ═══════════════════
setInterval(updateMetrics, 1000);
setInterval(updateEvents, 1000);
setInterval(updateSystemHealth, 2000);
setInterval(updateTrafficSignals, 1000);

updateMetrics();
updateEvents();
updateSystemHealth();
updateTrafficSignals();
