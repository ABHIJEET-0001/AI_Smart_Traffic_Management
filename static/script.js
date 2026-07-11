async function updateMetrics() {
    try {
        const response = await fetch('/api/metrics');
        const data = await response.json();

        // Update Total Traffic
        if (data.traffic && data.traffic.T2 !== undefined) {
            // Note: Currently T2 is the total object count in the original script.
            // If you want to use the line-crossed total, we sum the counts.
            let totalCrossed = 0;
            if (data.traffic.counts) {
                totalCrossed = (data.traffic.counts.car || 0) + 
                               (data.traffic.counts.bike || 0) + 
                               (data.traffic.counts.bus || 0) + 
                               (data.traffic.counts.truck || 0);
            }
            // Use T2 or totalCrossed depending on what you prefer. Using totalCrossed for accuracy.
            document.getElementById('total-traffic').innerText = totalCrossed;

            // Update Breakdown
            if (data.traffic.counts) {
                document.getElementById('count-car').innerText = data.traffic.counts.car || 0;
                document.getElementById('count-bike').innerText = data.traffic.counts.bike || 0;
                document.getElementById('count-bus').innerText = data.traffic.counts.bus || 0;
                document.getElementById('count-truck').innerText = data.traffic.counts.truck || 0;
            }
        }

        // Update Speed (Find Max Speed)
        if (data.speed) {
            let maxSpeed = 0;
            for (const [id, speed] of Object.entries(data.speed)) {
                if (speed > maxSpeed) {
                    maxSpeed = speed;
                }
            }
            document.getElementById('max-speed').innerHTML = `${maxSpeed} <span class="unit">km/h</span>`;
        }

        // Update Helmet Violations (Count 'false' entries)
        if (data.helmet) {
            let violations = 0;
            for (const [id, hasHelmet] of Object.entries(data.helmet)) {
                if (hasHelmet === false) {
                    violations++;
                }
            }
            document.getElementById('helmet-violations').innerText = violations;
        }

    } catch (error) {
        console.error('Error fetching metrics:', error);
    }
}

// Fetch metrics every 1 second
setInterval(updateMetrics, 1000);
updateMetrics(); // Initial fetch
