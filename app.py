import os
import time
import json
import cv2
import numpy as np
import psutil
from collections import deque
from datetime import datetime
from ultralytics import YOLO
from flask import Flask, render_template, Response, jsonify, send_from_directory
import threading

app = Flask(__name__)

# ═══════════════════════════════════════════════════════════
#  GLOBAL STATE (thread-safe via GIL for simple reads/writes)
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
def get_video_stream():
    global current_fps, current_object_count, current_counts, images_metadata

    cap = cv2.VideoCapture("demo_src1.mp4")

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
                    add_event("info", f"Vehicle Crossed", track_id, current_speed, conf, "🚗")

                # ── Save cropped images with metadata ──
                if classname in ["car", "bike", "truck", "bus"]:
                    object_count += 1
                    if track_id not in track_conf or conf > track_conf[track_id]:
                        track_conf[track_id] = conf
                        crop_img = frame[ymin:ymax, xmin:xmax].copy()
                        vehicle_file = f"{classname}_{track_id}.jpg"
                        cv2.imwrite(f"{output_dir}/{vehicle_file}", crop_img)
                        # Save detailed metadata for the frontend gallery/modals
                        images_metadata[vehicle_file] = {
                            "filename": vehicle_file,
                            "type": classname.capitalize(),
                            "track_id": track_id,
                            "conf": f"{int(conf*100)}%",
                            "speed": f"{int(current_speed)} km/h" if current_speed else "Tracking...",
                            "time": datetime.now().strftime("%H:%M:%S")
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
def video_feed():
    return Response(get_video_stream(), mimetype='multipart/x-mixed-replace; boundary=frame')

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
        # Sort by modification time to get newest first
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

if __name__ == '__main__':
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    os.makedirs('local_data', exist_ok=True)
    print("\n" + "="*60)
    print("  🚦 V3 SaaS AI Traffic Dashboard")
    print("  📡 Server running at: http://localhost:5001")
    print("="*60 + "\n")
    app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
