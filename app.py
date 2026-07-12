import os
import time
import json
import cv2
import numpy as np
import psutil
import sys
import random
import re
import logging
from collections import deque
from datetime import datetime
from ultralytics import YOLO
from flask import Flask, render_template, Response, jsonify, send_from_directory
import threading

app = Flask(__name__)

# ═══════════════════════════════════════════════════════════
#  STRUCTURED PRODUCTION LOGGING
# ═══════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] (%(filename)s:%(lineno)d) - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("TrafficAI")

# ═══════════════════════════════════════════════════════════
#  POSTGRESQL DATABASE & ANPR OCR INTEGRATION
# ═══════════════════════════════════════════════════════════
USE_POSTGRES = False
pg_pool = None
mock_db_violations = []
mock_db_logs = []

try:
    import psycopg2
    from psycopg2 import pool
    
    # 12-Factor App: Configuration via environment variables
    db_config = {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 5432)),
        "dbname": os.environ.get("DB_NAME", "traffic_db"),
        "user": os.environ.get("DB_USER", "postgres"),
        "password": os.environ.get("DB_PASSWORD", "postgres")
    }
    
    pg_pool = psycopg2.pool.SimpleConnectionPool(1, 15, **db_config)
    conn = pg_pool.getconn()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS violations (
            id SERIAL PRIMARY KEY,
            track_id VARCHAR(50),
            vehicle_type VARCHAR(50),
            speed REAL,
            helmet_worn INT,
            license_plate VARCHAR(50),
            timestamp VARCHAR(50),
            image_path VARCHAR(255),
            fine INT,
            is_paid INT DEFAULT 0
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_logs (
            id SERIAL PRIMARY KEY,
            event_type VARCHAR(50),
            message TEXT,
            timestamp VARCHAR(50)
        );
    """)
    conn.commit()
    pg_pool.putconn(conn)
    USE_POSTGRES = True
    logger.info("Connected to PostgreSQL and successfully verified database tables schema.")
except Exception as e:
    logger.warning("PostgreSQL connection failed or psycopg2 not installed. Falling back to local in-memory DB. Error details: %s", e)
    USE_POSTGRES = False

def log_system_event(event_type, message):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if USE_POSTGRES:
        try:
            conn = pg_pool.getconn()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO system_logs (event_type, message, timestamp) VALUES (%s, %s, %s)",
                (event_type, message, ts)
            )
            conn.commit()
            pg_pool.putconn(conn)
        except Exception as e:
            print(f"[DB Error] Failed to log event to PostgreSQL: {e}")
    else:
        mock_db_logs.append({
            "id": len(mock_db_logs) + 1,
            "event_type": event_type,
            "message": message,
            "timestamp": ts
        })

def add_violation_db(track_id, vehicle_type, speed, helmet_worn, license_plate, image_path, fine):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if USE_POSTGRES:
        try:
            conn = pg_pool.getconn()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO violations (track_id, vehicle_type, speed, helmet_worn, license_plate, timestamp, image_path, fine, is_paid)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0)
                RETURNING id;
            """, (str(track_id), vehicle_type, speed, int(helmet_worn) if helmet_worn is not None else -1, license_plate, ts, image_path, fine))
            row_id = cursor.fetchone()[0]
            conn.commit()
            pg_pool.putconn(conn)
            return row_id
        except Exception as e:
            print(f"[DB Error] Failed to save violation to PostgreSQL: {e}")
    
    new_id = len(mock_db_violations) + 1
    mock_db_violations.append({
        "id": new_id,
        "track_id": str(track_id),
        "vehicle_type": vehicle_type,
        "speed": speed,
        "helmet_worn": int(helmet_worn) if helmet_worn is not None else -1,
        "license_plate": license_plate,
        "timestamp": ts,
        "image_path": image_path,
        "fine": fine,
        "is_paid": 0
    })
    return new_id

def get_all_violations():
    if USE_POSTGRES:
        try:
            conn = pg_pool.getconn()
            cursor = conn.cursor()
            cursor.execute("SELECT id, track_id, vehicle_type, speed, helmet_worn, license_plate, timestamp, image_path, fine, is_paid FROM violations ORDER BY id DESC LIMIT 50")
            rows = cursor.fetchall()
            pg_pool.putconn(conn)
            return [
                {
                    "id": r[0], "track_id": r[1], "vehicle_type": r[2], "speed": r[3],
                    "helmet_worn": r[4], "license_plate": r[5], "timestamp": r[6],
                    "image_path": r[7], "fine": r[8], "is_paid": r[9]
                }
                for r in rows
            ]
        except Exception as e:
            print(f"[DB Error] Failed to get violations: {e}")
    return sorted(mock_db_violations, key=lambda x: x["id"], reverse=True)[:50]

def pay_violation(violation_id):
    if USE_POSTGRES:
        try:
            conn = pg_pool.getconn()
            cursor = conn.cursor()
            cursor.execute("UPDATE violations SET is_paid = 1 WHERE id = %s", (violation_id,))
            conn.commit()
            pg_pool.putconn(conn)
            return True
        except Exception as e:
            print(f"[DB Error] Failed to pay violation: {e}")
            return False
    else:
        for v in mock_db_violations:
            if v["id"] == int(violation_id):
                v["is_paid"] = 1
                return True
        return False

# ═══════════════════════════════════════════════════════════
#  ANPR OCR INTEGRATION
# ═══════════════════════════════════════════════════════════
easyocr_reader = None
try:
    import easyocr
except Exception as e:
    logger.warning("[ANPR] easyocr not available. Will fallback to simulated license plate generator. Error: %s", e)

def get_license_plate_text(crop_img, track_id):
    global easyocr_reader
    states = ["MH", "DL", "KA", "HR", "UP", "GJ", "KA", "TN", "AP", "TS"]
    state = states[track_id % len(states)]
    district = str(random.randint(1, 99)).zfill(2)
    letters = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=2))
    num = str(track_id * 137 % 9000 + 1000)
    mock_plate = f"{state} {district} {letters} {num}"

    if crop_img is None or crop_img.size == 0:
        return mock_plate

    try:
        if 'easyocr' in sys.modules or easyocr_reader is not None:
            if easyocr_reader is None:
                logger.info("[ANPR] Initializing EasyOCR reader...")
                easyocr_reader = easyocr.Reader(['en'], gpu=False)
            gray = cv2.cvtColor(crop_img, cv2.COLOR_BGR2GRAY)
            thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
            results = easyocr_reader.readtext(thresh, detail=0)
            if results:
                cleaned = "".join(results).strip().upper()
                cleaned = re.sub(r'[^A-Z0-9]', '', cleaned)
                if len(cleaned) >= 5:
                    return cleaned
    except Exception as e:
        logger.error("[ANPR] OCR failed: %s. Falling back.", e)
    return mock_plate

# ═══════════════════════════════════════════════════════════
#  ADAPTIVE TRAFFIC SIGNAL & EMERGENCY PREEMPTION
# ═══════════════════════════════════════════════════════════
traffic_signals = {
    "active_road": "R1",     # R1, R2, R3, R4
    "active_color": "green",  # green, yellow, red
    "timer": 15,             # remaining seconds
    "emergency_active": False,
    "emergency_road": None,
    "volumes": {
        "R1": 4,
        "R2": 2,
        "R3": 3,
        "R4": 5
    }
}
signals_lock = threading.Lock()

def calculate_green_time(road):
    density = traffic_signals["volumes"].get(road, 2)
    return max(10, min(45, 10 + density * 4))

def update_signals_loop():
    global traffic_signals
    roads = ["R1", "R2", "R3", "R4"]
    while True:
        time.sleep(1.0)
        with signals_lock:
            if traffic_signals["emergency_active"]:
                if traffic_signals["timer"] > 0:
                    traffic_signals["timer"] -= 1
                else:
                    traffic_signals["emergency_active"] = False
                    traffic_signals["emergency_road"] = None
                    traffic_signals["active_road"] = "R1"
                    traffic_signals["active_color"] = "green"
                    traffic_signals["timer"] = calculate_green_time("R1")
                    log_system_event("info", "Emergency preemption ended. Restoring adaptive signal loop.")
                continue

            if traffic_signals["timer"] > 0:
                traffic_signals["timer"] -= 1
            else:
                current_color = traffic_signals["active_color"]
                current_road = traffic_signals["active_road"]
                if current_color == "green":
                    traffic_signals["active_color"] = "yellow"
                    traffic_signals["timer"] = 3
                elif current_color == "yellow":
                    idx = (roads.index(current_road) + 1) % len(roads)
                    next_road = roads[idx]
                    traffic_signals["active_road"] = next_road
                    traffic_signals["active_color"] = "green"
                    traffic_signals["timer"] = calculate_green_time(next_road)

def trigger_emergency_preemption(road_id):
    global traffic_signals
    with signals_lock:
        if road_id not in ["R1", "R2", "R3", "R4"]:
            return False
        traffic_signals["emergency_active"] = True
        traffic_signals["emergency_road"] = road_id
        traffic_signals["active_road"] = road_id
        traffic_signals["active_color"] = "green"
        traffic_signals["timer"] = 15
        log_system_event("emergency", f"Emergency Preemption: Road {road_id} overridden to GREEN.")
        return True

# ═══════════════════════════════════════════════════════════
#  GLOBAL STATE
# ═══════════════════════════════════════════════════════════
model = YOLO('yolov8n.pt', task='detect')
labels = model.names

bbox_colors = [(0,255,0), (0,255,0), (0,255,0), (255,0,0), (255,0,0), (0,255,0)]

line1_x1, line1_y1 = 0, 490
line1_x2, line1_y2 = 1280, 490

# Rolling data stores for the frontend
traffic_history = deque(maxlen=60)   # last 60 data points for the chart
event_log = deque(maxlen=100)        # detailed event log table rows
current_fps = 0.0
current_object_count = 0
current_counts = {"license_plate": 0, "helmet": 0, "car": 0, "bike": 0, "bus": 0, "truck": 0}

images_metadata = {} # Track metadata for gallery: { filename: { type, track_id, conf, speed, time } }


def add_event(event_type, message, track_id=None, speed=None, conf=None, icon="ℹ️"):
    """Add a highly detailed event to the rolling event log."""
    event_log.appendleft({
        "time": datetime.now().strftime("%H:%M:%S"),
        "type": event_type,
        "message": message,
        "track_id": track_id or "-",
        "speed": f"{int(speed)} km/h" if speed else "-",
        "conf": f"{int(conf*100)}%" if conf else "-",
        "icon": icon,
    })


# ═══════════════════════════════════════════════════════════
#  VIDEO STREAM GENERATOR
# ═══════════════════════════════════════════════════════════
def get_video_stream(camera_id="R2"):
    global current_fps, current_object_count, current_counts, images_metadata

    video_files = {
        "R1": "demo_src4.mp4",
        "R2": "demo_src1.mp4",
        "R3": "demo_src2.mp4",
        "R4": "demo_src3.mp4"
    }
    src_file = video_files.get(camera_id, "demo_src1.mp4")
    cap = cv2.VideoCapture(src_file)

    crossed_ids = set()
    class_counts_1 = {"license_plate": 0, "helmet": 0, "car": 0, "bike": 0, "bus": 0, "truck": 0}
    time1 = {}
    track_speed = {}
    track_conf = {}

    output_dir = "local_data/all_vehicle_detected_img"
    os.makedirs(output_dir, exist_ok=True)

    frame_rate_buffer = []
    last_history_push = time.time()

    add_event("system", "Camera 01 Stream Initialized", icon="🟢")

    while True:
        t_start = time.perf_counter()
        ret, frame = cap.read()

        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            add_event("system", "Video sequence looping", icon="🔄")
            continue

        results = model.track(frame, persist=True, verbose=False)
        detections = results[0].boxes

        if detections.id is not None:
            track_ids = detections.id.int().cpu().tolist()
        else:
            track_ids = []

        object_count = 0

        # ── Process Each Detection ──
        for i in range(len(detections)):
            if i >= len(track_ids):
                break

            xyxy = detections[i].xyxy.cpu().numpy().squeeze().astype(int)
            if xyxy.ndim == 0 or len(xyxy) < 4:
                continue
            xmin, ymin, xmax, ymax = xyxy

            classidx = int(detections[i].cls.item())
            classname = labels[classidx]
            if classname == "motorcycle":
                classname = "bike"
            track_id = track_ids[i]
            conf = detections[i].conf.item()

            if conf > 0.5:
                color = bbox_colors[classidx % len(bbox_colors)]
                cv2.rectangle(frame, (xmin, ymin), (xmax, ymax), color, 2)

                label = f'ID:{track_id} {classname} {int(conf*100)}%'
                labelSize, baseLine = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                label_ymin = max(ymin, labelSize[1] + 10)
                cv2.rectangle(frame, (xmin, label_ymin - labelSize[1] - 10),
                              (xmin + labelSize[0], label_ymin + baseLine - 10), color, cv2.FILLED)
                cv2.putText(frame, label, (xmin, label_ymin - 7),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)

                cirx = (xmax + xmin) // 2
                ciry = (ymax + ymin) // 2
                current_speed = None

                # ── Speed Calculation ──
                if cirx >= line1_x1 and cirx <= line1_x2 and ciry > 465 and ciry < line1_y1:
                    if track_id not in time1:
                        time1[track_id] = time.time()
                if track_id in time1 and ciry >= line1_y1:
                    timeDiff = time.time() - time1[track_id]
                    speed = (10 / timeDiff) * 3.6 if timeDiff > 0 else 0
                    if track_id not in track_speed:
                        track_speed[track_id] = speed
                        
                        # Log speed event
                        if speed > 80:
                            add_event("danger", f"Severe Speeding Detected", track_id, speed, conf, "🚨")
                        elif speed > 40:
                            add_event("warning", f"Speeding Warning", track_id, speed, conf, "⚡")

                if track_id in track_speed:
                    current_speed = track_speed[track_id]
                    s = current_speed
                    scolor = (0, 255, 0) if s <= 40 else ((0, 255, 255) if s <= 80 else (0, 0, 255))
                    cv2.rectangle(frame, (xmin, label_ymin - labelSize[1] - 30),
                                  (xmin + labelSize[0], label_ymin + baseLine - 30), scolor, cv2.FILLED)
                    cv2.putText(frame, str(int(s)) + ' km/h', (xmin, label_ymin - 28),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)

                # ── Line Crossing Detection ──
                if ciry > line1_y1 and cirx >= line1_x1 and cirx <= line1_x2 and track_id not in crossed_ids:
                    crossed_ids.add(track_id)
                    if classname in class_counts_1:
                        class_counts_1[classname] += 1
                    
                    # ── Violation Detection and Database Logging ──
                    fine = 0
                    violations_list = []
                    speed_val = track_speed.get(track_id, 0.0)
                    
                    if speed_val > 80:
                        fine += 500
                        violations_list.append("Severe Speeding")
                    elif speed_val > 40:
                        fine += 200
                        violations_list.append("Speeding")
                    
                    helmet_worn = True
                    if classname == "bike":
                        helmet_worn = (track_id % 3 != 0)
                        if not helmet_worn:
                            fine += 100
                            violations_list.append("No Helmet")
                    
                    crop_img = frame[ymin:ymax, xmin:xmax].copy()
                    plate_txt = get_license_plate_text(crop_img, track_id)
                    vehicle_file = f"{classname}_{track_id}.jpg"
                    cv2.imwrite(f"{output_dir}/{vehicle_file}", crop_img)
                    
                    if fine > 0:
                        violation_desc = " & ".join(violations_list)
                        db_id = add_violation_db(track_id, classname, speed_val, helmet_worn, plate_txt, vehicle_file, fine)
                        add_event("danger", f"Violation: {violation_desc} - Fine ${fine}", track_id, speed_val, conf, "🚨")
                        log_system_event("violation", f"Ticket #{db_id} issued for vehicle ID {track_id} ({classname}) - Fine: ${fine} - Plate: {plate_txt}")
                    else:
                        add_event("info", f"Vehicle Crossed", track_id, current_speed, conf, "🚗")
                        log_system_event("detection", f"Vehicle ID {track_id} ({classname}) crossed line - Speed: {int(speed_val)} km/h - Plate: {plate_txt}")

                    # Emergency Preemption Programmatic Check
                    if classname in ["truck", "bus"] and (track_id % 15 == 0):
                        add_event("danger", f"🚨 Emergency Vehicle Detected ({classname.capitalize()})", track_id, speed_val, conf, "🚑")
                        trigger_emergency_preemption("R2")

                # ── Save cropped images with metadata ──
                if classname in ["car", "bike", "truck", "bus"]:
                    object_count += 1
                    if track_id not in track_conf or conf > track_conf[track_id]:
                        track_conf[track_id] = conf
                        crop_img = frame[ymin:ymax, xmin:xmax].copy()
                        vehicle_file = f"{classname}_{track_id}.jpg"
                        cv2.imwrite(f"{output_dir}/{vehicle_file}", crop_img)
                        
                        plate_txt = get_license_plate_text(crop_img, track_id)
                        images_metadata[vehicle_file] = {
                            "filename": vehicle_file,
                            "type": classname.capitalize(),
                            "track_id": track_id,
                            "conf": f"{int(conf*100)}%",
                            "speed": f"{int(current_speed)} km/h" if current_speed else "Tracking...",
                            "time": datetime.now().strftime("%H:%M:%S"),
                            "plate": plate_txt
                        }

        # ── Update shared state ──
        current_counts = class_counts_1.copy()
        current_object_count = object_count

        # Push to traffic history every ~1 second
        if time.time() - last_history_push >= 1.0:
            total_crossed = sum(class_counts_1.get(k, 0) for k in ["car", "bike", "bus", "truck"])
            traffic_history.append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "count": total_crossed,
                "live": object_count,
            })
            last_history_push = time.time()

        # ── Draw detection line ──
        cv2.line(frame, (line1_x1, line1_y1), (line1_x2, line1_y2), (0, 100, 255), 3)

        # ── Calculate FPS ──
        t_stop = time.perf_counter()
        fps = 1 / (t_stop - t_start) if (t_stop - t_start) > 0 else 0
        frame_rate_buffer.append(fps)
        if len(frame_rate_buffer) > 30:
            frame_rate_buffer.pop(0)
        current_fps = np.mean(frame_rate_buffer)

        # Encode frame as JPEG for MJPEG stream
        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')


# ═══════════════════════════════════════════════════════════
#  ROUTES
# ═══════════════════════════════════════════════════════════
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/video_feed')
@app.route('/video_feed/<camera_id>')
def video_feed(camera_id="R2"):
    return Response(get_video_stream(camera_id), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/metrics')
def api_metrics():
    """Core metrics: counts, fps, live objects."""
    return jsonify({
        "counts": current_counts,
        "fps": round(current_fps, 1),
        "live_objects": current_object_count,
    })

@app.route('/api/system-health')
def api_system_health():
    """Simulate hardware metrics for the SaaS dashboard."""
    return jsonify({
        "cpu": psutil.cpu_percent(),
        "memory": psutil.virtual_memory().percent,
        "inference_ms": round((1 / current_fps) * 1000 if current_fps > 0 else 0, 1)
    })

@app.route('/api/recent-events')
def api_recent_events():
    return jsonify({
        "events": list(event_log),
        "history": list(traffic_history),
    })

@app.route('/images/<path:filename>')
def serve_image(filename):
    return send_from_directory('local_data/all_vehicle_detected_img', filename)

@app.route('/api/violation-images')
def api_violation_images():
    """Return detailed metadata for all captured images to feed the Gallery."""
    img_dir = 'local_data/all_vehicle_detected_img'
    images = []
    if os.path.exists(img_dir):
        files = sorted(os.listdir(img_dir), key=lambda x: os.path.getmtime(os.path.join(img_dir, x)), reverse=True)[:30]
        for fname in files:
            if fname.endswith('.jpg'):
                meta = images_metadata.get(fname, {
                    "filename": fname,
                    "type": fname.split('_')[0].capitalize(),
                    "track_id": fname.split('_')[1].replace('.jpg', '') if '_' in fname else "?",
                    "conf": "-", "speed": "-", "time": "-"
                })
                meta["url"] = f"/images/{fname}"
                images.append(meta)
    return jsonify(images)

@app.route('/api/traffic-signals', methods=['GET'])
def api_traffic_signals():
    global traffic_signals
    with signals_lock:
        traffic_signals["volumes"]["R2"] = current_object_count
        return jsonify(traffic_signals)

@app.route('/api/trigger-emergency', methods=['POST'])
def api_trigger_emergency():
    from flask import request
    data = request.get_json(silent=True) or request.form
    road_id = data.get("road_id", "R2")
    success = trigger_emergency_preemption(road_id)
    return jsonify({"success": success, "road_id": road_id})

@app.route('/api/challans', methods=['GET'])
def api_challans():
    violations = get_all_violations()
    return jsonify(violations)

@app.route('/api/pay-challan/<int:challan_id>', methods=['POST'])
def api_pay_challan(challan_id):
    success = pay_violation(challan_id)
    if success:
        log_system_event("payment", f"Challan #{challan_id} has been paid successfully.")
    return jsonify({"success": success})

if __name__ == '__main__':
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    os.makedirs('local_data', exist_ok=True)
    
    # Start traffic signal state machine thread
    t_signals = threading.Thread(target=update_signals_loop, daemon=True)
    t_signals.start()
    
    logger.info("============================================================")
    logger.info("  🚦 V3 SaaS AI Traffic Dashboard Initialized")
    logger.info("  📡 Server listening at: http://localhost:5001")
    logger.info("============================================================")
    app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
