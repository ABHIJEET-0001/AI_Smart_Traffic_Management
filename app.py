import os
import time
import json
import cv2
import numpy as np
from ultralytics import YOLO
from flask import Flask, render_template, Response, jsonify

app = Flask(__name__)

# Initialize YOLO Model
model = YOLO('yolov8n.pt', task='detect')
labels = model.names

# Bounding Box Colors
bbox_colors = [(0,255,0), (0,255,0), (0,255,0), (255,0,0), (255,0,0), (0,255,0)]

# Traffic Line Coordinates
line1_x1, line1_y1 = 0, 490
line1_x2, line1_y2 = 1280, 490

def get_video_stream():
    cap = cv2.VideoCapture("demo_src1.mp4")
    
    # State tracking
    crossed_ids = set()
    class_counts_1 = {"license_plate": 0, "helmet": 0, "car": 0, "bike": 0, "bus": 0, "truck": 0}
    time1 = {}
    track_speed = {}
    
    output_dir = "local_data/all_vehicle_detected_img"
    os.makedirs(output_dir, exist_ok=True)
    
    frame_rate_buffer = []
    
    while True:
        t_start = time.perf_counter()
        ret, frame = cap.read()
        
        if not ret:
            # Restart video if it finishes
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
            
        results = model.track(frame, persist=True, verbose=False)
        detections = results[0].boxes
        
        if detections.id is not None:
            track_ids = detections.id.int().cpu().tolist()
        else:
            track_ids = []
            
        object_count = 0
        
        # Load local data stores
        traffic_vol_dict = {}
        try:
            with open("traffic.json", "r") as f:
                traffic_vol_dict = json.load(f)
        except:
            pass

        speed_dict = {}
        try:
            with open("local_data/speed_data.json", "r") as f:
                speed_dict = json.load(f)
        except:
            pass

        # Process Detections
        for i in range(len(detections)):
            if i >= len(track_ids): break
            
            xyxy = detections[i].xyxy.cpu().numpy().squeeze().astype(int)
            if xyxy.ndim == 0 or len(xyxy) < 4: continue
            xmin, ymin, xmax, ymax = xyxy
            
            classidx = int(detections[i].cls.item())
            classname = labels[classidx]
            track_id = track_ids[i]
            conf = detections[i].conf.item()
            
            if conf > 0.5:
                color = bbox_colors[classidx % len(bbox_colors)]
                cv2.rectangle(frame, (xmin,ymin), (xmax,ymax), color, 1)
                
                label = f'ID: {track_id}, {classname}: {int(conf*100)}%'
                labelSize, baseLine = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                label_ymin = max(ymin, labelSize[1] + 10)
                cv2.rectangle(frame, (xmin, label_ymin-labelSize[1]-10), (xmin+labelSize[0], label_ymin+baseLine-10), color, cv2.FILLED)
                cv2.putText(frame, label, (xmin, label_ymin-7), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
                
                cirx = (xmax+xmin)//2
                ciry = (ymax+ymin)//2
                
                # Speed Calculation
                if cirx >= line1_x1 and cirx <= line1_x2 and ciry > 465 and ciry < line1_y1:
                    if track_id not in time1:
                        time1[track_id] = time.time()
                if track_id in time1 and ciry >= line1_y1:
                    timeDiff = time.time() - time1[track_id]
                    speed = (10/timeDiff) * 3.6 if timeDiff > 0 else 0
                    if track_id not in track_speed:
                        track_speed[track_id] = speed
                        speed_dict[str(track_id)] = int(speed)
                        os.makedirs("local_data", exist_ok=True)
                        with open("local_data/speed_data.json", "w") as f:
                            json.dump(speed_dict, f)
                            
                # Display Speed on Frame
                if track_id in track_speed:
                    s = track_speed[track_id]
                    scolor = (0,255,0) if s <= 40 else ((0,255,255) if s <= 80 else (0,0,255))
                    cv2.rectangle(frame, (xmin, label_ymin-labelSize[1]-30), (xmin+labelSize[0], label_ymin+baseLine-30), scolor, cv2.FILLED)
                    cv2.putText(frame, str(int(s))+' km/h', (xmin, label_ymin-28), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,0,0), 1)
                
                # Check Line Crossing
                if ciry > line1_y1 and cirx >= line1_x1 and cirx <= line1_x2 and track_id not in crossed_ids:
                    crossed_ids.add(track_id)
                    if classname in class_counts_1:
                        class_counts_1[classname] += 1
                        
                if classname in ["car", "bike", "truck", "bus"]:
                    object_count += 1

        # Update JSON files
        traffic_vol_dict["T2"] = object_count
        traffic_vol_dict["counts"] = class_counts_1
        with open("traffic.json", "w") as f:
            json.dump(traffic_vol_dict, f)
            
        # Draw detection line
        cv2.line(frame, (line1_x1, line1_y1), (line1_x2, line1_y2), (0,0,255), 3)
        
        # Calculate & display FPS
        t_stop = time.perf_counter()
        frame_rate_buffer.append(1/(t_stop-t_start))
        if len(frame_rate_buffer) > 30: frame_rate_buffer.pop(0)
        avg_fps = np.mean(frame_rate_buffer)
        cv2.putText(frame, f'FPS: {avg_fps:.2f}', (10,30), cv2.FONT_HERSHEY_SIMPLEX, 1, (255,255,255), 2)
        
        # Encode frame as JPEG for MJPEG stream
        ret, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/')
def index():
    """Renders the main dashboard UI."""
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    """Route that serves the MJPEG video stream."""
    return Response(get_video_stream(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/metrics')
def api_metrics():
    """API endpoint to fetch the latest JSON metrics."""
    traffic = {}
    try:
        with open("traffic.json", "r") as f: traffic = json.load(f)
    except: pass
    
    speed = {}
    try:
        with open("local_data/speed_data.json", "r") as f: speed = json.load(f)
    except: pass
    
    helmet = {}
    try:
        with open("local_data/helmet_data.json", "r") as f: helmet = json.load(f)
    except: pass
    
    return jsonify({
        "traffic": traffic,
        "speed": speed,
        "helmet": helmet
    })

if __name__ == '__main__':
    # Make sure templates and static directories exist
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    print("Starting Smart Traffic Server at http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)
