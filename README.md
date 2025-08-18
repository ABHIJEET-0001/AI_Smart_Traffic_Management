# AI_Smart_Traffic_Management

# 🚦 AI_Smart_Traffic_Management

An **AI**-powered real-time multitasking system using advanced **custom trained** machine learning model (**YOLOv11**) and **OpenCV**. **Raspberry Pi** and camera modules for edge computing, It detects and classifies vehicles such as (**bike, car, bus, truck**), monitors **helmet usage, measures speed**, automatic number plate recognition (**ANPR via OCR & Google Cloud Vision API**), detects **emergency vehicles like ambulance and fire brigade**. The system dynamically adjusts traffic signals based on real-time traffic density and **prioritize emergency vehicles** by green signal and speakers announcement. All captured data including vehicle images, license plate, speed, location, helmet status and red signal break are securely uploaded on **cloud** and **web platform** in real-time using **web socket** and **Rest API**. The web platform is specially designed for **government** use. It provides real-time analytics, detailed vehicle logs, automatic **challan generation** system with proof like detected vehicle image, speed, helmet status, license plate.

<!-- 🔗 Quick Links (Top-left) -->
<h4 align="left">🔗 Quick Links</h4>
<div align="center">

  [![Web Platform](https://img.shields.io/badge/Web%20Platform-%230F02FA?style=for-the-badge&logo=google-chrome&logoColor=white)](https://smart-traffic-management-coral.vercel.app/)
  [![Demo Video](https://img.shields.io/badge/Demo%20Video-%230F02FA?style=for-the-badge&logo=google-drive&logoColor=white)](https://drive.google.com/drive/folders/1DZk65OEfl7p-JjCCmI10vz38FJECrCuI)
  [![🤖 Prototype](https://img.shields.io/badge/🤖_Prototype-%230F02FA?style=for-the-badge)](https://drive.google.com/drive/folders/1DZk65OEfl7p-JjCCmI10vz38FJECrCuI?usp=sharing)

</div>  

---

## 📁 Directory Structure

```text
C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\
 ├── client/
 │   ├── public/
 │   │   ├── index.html
 │   │   └── manifest.json
 │   └── src/
 │       ├── App.js
 │       ├── components/
 │       │   ├── DashboardStats.js
 │       │   ├── DataLogs.js
 │       │   ├── Footer.js
 │       │   ├── Header.js
 │       │   ├── HelmetComplianceChart.js
 │       │   ├── ImageGallery.js
 │       │   ├── LicensePlateRegionChart.js
 │       │   ├── SpeedDistributionChart.js
 │       │   ├── SystemStatusBar.js
 │       │   ├── TrafficVolumeChart.js
 │       │   ├── UploadForm.js
 │       │   ├── VehicleDataDisplay.js
 │       │   └── VehicleTypeDistribution.js
 │       ├── index.css
 │       ├── index.js
 │       ├── reportWebVitals.js
 │       └── styles/
 │           ├── DarkMode.css
 │           ├── Dashboard.css
 │           ├── DashboardStats.css
 │           ├── Footer.css
 │           ├── Header.css
 │           ├── Navbar.css
 │           ├── SystemStatusBar.css
 │           ├── TrafficVolumeChart.css
 │           ├── VehicleDataDisplay.css
 │           └── VehicleTypeDistribution.css
 ├── server/
 │   ├── server.js
 │   └── vehicle_data_with_helmet/
 │       ├── all_license_plate_img/
 │       ├── all_vehicle_detected_img/
 │       ├── helmet_data.json
 │       ├── new_license_data.json
 │       ├── new_sort_license_plate_img/
 │       ├── speed_data.json
 │       └── vehicle_types.json
 ├── lcd/
 │   └── c1_watch_count2.py
 ├── AI_Smart_Traffic_Management/
 │   ├── simulation.py
 │   ├── simulation2.py
 │   ├── simulation3.py
 │   ├── traffic.json
 │   ├── traffic2.json
 │   ├── watch_signals.py
 │   ├── watch_signals2.py
 │   └── watch_signals3.py
 ├── custom_yolo11.pt
 ├── R1.py
 ├── R2.py
 ├── R3.py
 ├── R4.py
 ├── yolo_detect.py
 ├── detection_simulation.py
 ├── watchdog_simulation.py
 ├── watchdog_simulation2.py
 └── README.md
```

---

## 🚀 Run Instructions

### ⚙️ Prerequisites
- Node.js & npm
- Python 3.x
- Raspberry Pi, I2C LCD (for hardware-side setup)
- I2C LCD library (https://github.com/the-raspberry-pi-guy/lcd)
- Google Cloud credentials & API access (Vision API, GCP bucket)
- Google Cloud Service Account KEY
- Ultralytics

### 1. Backend Setup

```bash
cd server
npm install
npm start
```
### 2. Frontend Setup

```bash
cd client
npm install
npm start
```
### 3. Raspberry Pi & I2C LCD Setup

- Connect Raspberry Pi via SSH using IP address to RealVNC or VS Code
- Make sure you Enable I2C, SSH, VNC in `sudo raspi-config`.
- LED & I2C connections with Raspberry Pi using breadboard & jumper wires, refer GPIO pins `traffic_lights = [17, 27, 5, 6, 13, 19, 26, 18, 23, 24, 25, 9]  # R1,R2...Y4` (`/AI_Smart_Traffic_Management/watch_signals3.py` Line 27)
```bash
sudo apt update
git clone https://github.com/hariomphulre/Smart-Traffic-Control-and-Surveillance-System-v2.git
cd Smart-Traffic-Control-and-Surveillance-System-v2
```
- install I2C library in current directory
- move "watch_count_lcd.py" into "lcd" folder
```
cd traffic_signal_simulation
python3 -m venv traffic2
source traffic2/bin/activate
pip install watchdog
pip install opencv-python
pip install google.cloud.vision
pip install ultralytics
pip install lgpio
```

### 4. Run the System on Raspberry Pi

To run the full system, it requires 8 terminals running simultaneously.  
⚠️ **Warning!** Heating issue with Raspberry Pi, please use a cooling fan.

**Project Directory:**  
`C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management`

---

**# Terminal 1:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
python watch_signals3.py
```

**# Terminal 2:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
cd lcd
python watch_count_lcd.py
```

**# Terminal 3:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
python watchdog_simulation2.py
```

**# Terminal 4:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
python simulation3.py
```

> **Note:** Below terminals must run via RealVNC

**# Terminal 5:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
python R1.py --model=custom_yolo11.pt --source=video4.mp4 --resolution=480x480
```

**# Terminal 6:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
python R2.py --model=custom_yolo11.pt --source=video2.mp4 --resolution=480x480
```

**# Terminal 7:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
python R3.py --model=custom_yolo11.pt --source=video3.mp4 --resolution=480x480
```

**# Terminal 8:**
```
cd C:\Users\Abhijeet\Downloads\AI_Smart_Traffic_Management\traffic_signal_simulation
source traffic2/bin/activate
cd ..
python R4.py --model=custom_yolo11.pt --source=video9.mp4 --resolution=480x480
```
 92d61cca (Initial upload)
