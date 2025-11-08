
import argparse
import threading
import time
from datetime import datetime
from collections import deque
import sys
import os

import cv2
import requests

try:
    from ultralytics import YOLO
except Exception:
    YOLO = None

try:
    import tkinter as tk
    from tkinter import messagebox
except Exception:
    tk = None

try:
    import openpyxl
    from openpyxl import Workbook
except Exception:
    openpyxl = None

try:
    import easyocr
except Exception:
    easyocr = None



COCO_CLASSES = [
                                'person',        'bicycle',        'car',        'motorcycle',        'airplane',        'bus',        'train',        'truck',        'boat',
                                'traffic light',        'fire hydrant',        'stop sign',        'parking meter',        'bench',        'bird',        'cat',
                                'dog',        'horse',        'sheep',        'cow',        'elephant',        'bear',        'zebra',        'giraffe',        'backpack',
                                'umbrella',        'handbag',        'tie',        'suitcase',        'frisbee',        'skis',        'snowboard',        'sports ball',
                                'kite',        'baseball bat',        'baseball glove',        'skateboard',        'surfboard',        'tennis racket',
                                'bottle',        'wine glass',        'cup',        'fork',        'knife',        'spoon',        'bowl',        'banana',        'apple',
                                'sandwich',        'orange',        'broccoli',        'carrot',        'hot dog',        'pizza',        'donut',        'cake',        'chair',
                                'couch',        'potted plant',        'bed',        'dining table',        'toilet',        'tv',        'laptop',        'mouse',
                                'remote',        'keyboard',        'cell phone',        'microwave',        'oven',        'toaster',        'sink',        'refrigerator',
                                'book',        'clock',        'vase',        'scissors',        'teddy bear',        'hair drier',        'toothbrush'
]



VEHICLE_PRIORITY = {

                                'ambulance':        'HIGH',
                                'fire truck':        'HIGH',
                                'police':        'HIGH',


                                'bus':        'MEDIUM',
                                'truck':        'MEDIUM',


                                'car':        'LOW',
                                'motorcycle':        'LOW',
                                'bicycle':        'LOW',
                                'motorbike':        'LOW'
}


LED_COLORS = {
                                'HIGH':        'red',                                       
                                'MEDIUM':        'yellow',                                  
                                'LOW':        'green',                                      
                                'NONE':        'off'                            
}


class ESP32CamDetector:
    def __init__(self, esp_ip=None, stream_path="/stream", video_path=None, process_scale=1.0, 
                 detect_pedestrians=False, general_mode=False):
        self.esp_ip = esp_ip
        self.video_path = video_path
        self.use_video = video_path is not None
        self.process_scale = process_scale
        self.detect_pedestrians = detect_pedestrians
        self.general_mode = general_mode

        if esp_ip and esp_ip.startswith("http"):
            self.stream_url = esp_ip
        elif esp_ip:
            self.stream_url =        f"http://{esp_ip}{stream_path}"
        else:
            self.stream_url = None

        self.cap = None
        self.model = None
        self.ocr_reader = None
        self.running = False
        self.log = deque()
        self.frame = None
        self.current_priority =        'NONE'
        self.plate_cache = {}
        self.plate_cache_timeout = 3
        self.last_annotated = None
        self.max_vehicles = 5
        self.pedestrian_count = 0
        self.object_counts = {}

    def load_model(self):
        if YOLO is None:
            raise RuntimeError("Ultralytics YOLO not available. Install with: pip install ultralytics")

        self.model = YOLO("yolov8n.pt")


        if easyocr is not None:
            print("Loading EasyOCR for license plate recognition (this may take a minute)...")
            try:
                self.ocr_reader = easyocr.Reader(['en'], gpu=False)
                print("EasyOCR loaded successfully!")
            except Exception as e:
                print(f"Warning: Could not load EasyOCR: {e}")
                print("License plate recognition will be disabled.")
                self.ocr_reader = None
        else:
            print("EasyOCR not installed. License plate recognition disabled.")
            print("Install with: pip install easyocr")

    def start_capture(self):
        if self.use_video:
            if not os.path.exists(self.video_path):
                raise RuntimeError(f"Video file not found: {self.video_path}")
            self.cap = cv2.VideoCapture(self.video_path)
            if not self.cap.isOpened():
                raise RuntimeError(f"Failed to open video file at {self.video_path}")
        else:
            if not self.stream_url:
                raise RuntimeError("No stream URL or video file provided")

            print(f"Connecting to stream: {self.stream_url}")


            self.cap = cv2.VideoCapture(self.stream_url)


            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not self.cap.isOpened():
                raise RuntimeError(f"Failed to open stream at {self.stream_url}")

            print("Successfully connected to IP camera stream!")

    def classify_vehicle_priority(self, label):

        label_lower = label.lower()


        if any(keyword in label_lower for keyword in ['ambulance',        'fire',        'police']):
            return        'HIGH'


        for vehicle_type, priority in VEHICLE_PRIORITY.items():
            if vehicle_type in label_lower:
                return priority


        return None

    def preprocess_plate_roi(self, plate_roi):

        try:

            gray = cv2.cvtColor(plate_roi, cv2.COLOR_BGR2GRAY)


            denoised = cv2.bilateralFilter(gray, 11, 17, 17)


            thresh = cv2.adaptiveThreshold(
                denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, 11, 2
            )


            height, width = thresh.shape
            if height < 50:
                scale = 50 / height
                new_width = int(width * scale)
                thresh = cv2.resize(thresh, (new_width, 50), interpolation=cv2.INTER_CUBIC)

            return thresh
        except Exception as e:
            return plate_roi

    def detect_license_plate(self, frame, x1, y1, x2, y2, vehicle_id):

        if self.ocr_reader is None:
            return None


        current_time = time.time()
        if vehicle_id in self.plate_cache:
            cached_plate, cached_time = self.plate_cache[vehicle_id]
            if current_time - cached_time < self.plate_cache_timeout:
                return cached_plate

        try:

            height, width = frame.shape[:2]
            pad = 10
            y1_pad = max(0, y1 - pad)
            y2_pad = min(height, y2 + pad)
            x1_pad = max(0, x1 - pad)
            x2_pad = min(width, x2 + pad)

            vehicle_roi = frame[y1_pad:y2_pad, x1_pad:x2_pad]

            if vehicle_roi.size == 0 or vehicle_roi.shape[0] < 20 or vehicle_roi.shape[1] < 20:
                return None


            roi_height = vehicle_roi.shape[0]
            lower_region = vehicle_roi[int(roi_height * 0.6):, :]

            if lower_region.size == 0:
                lower_region = vehicle_roi


            processed = self.preprocess_plate_roi(lower_region)


            results = self.ocr_reader.readtext(processed, detail=1, paragraph=False)

            if not results:
                return None


            best_plate = None
            best_confidence = 0

            for (bbox, text, confidence) in results:

                if confidence > 0.3:

                    cleaned_text =        ''.join(c for c in text if c.isalnum() or c ==        '-')


                    if 3 <= len(cleaned_text) <= 12:

                        has_letter = any(c.isalpha() for c in cleaned_text)
                        has_number = any(c.isdigit() for c in cleaned_text)


                        if (has_letter or has_number) and confidence > best_confidence:
                            best_plate = cleaned_text.upper()
                            best_confidence = confidence

                            print(f"🔍 Detected plate: {best_plate} (confidence: {confidence:.2f})")


            if best_plate:
                self.plate_cache[vehicle_id] = (best_plate, current_time)

            return best_plate

        except Exception as e:

            print(f"⚠️ OCR error: {e}")
            return None

    def clean_old_cache(self):

        current_time = time.time()
        expired_keys = [
            key for key, (_, timestamp) in self.plate_cache.items()
            if current_time - timestamp > self.plate_cache_timeout
        ]
        for key in expired_keys:
            del self.plate_cache[key]

    def send_led_command(self, priority):

        if self.use_video or not self.esp_ip:
            return

        try:
            color = LED_COLORS.get(priority,        'off')
            url =        f"http://{self.esp_ip}/led?color={color}"
            requests.get(url, timeout=1)
        except Exception as e:

            pass

    def run(self):
        self.running = True
        if self.model is None:
            self.load_model()
        if self.cap is None:
            self.start_capture()


        if self.general_mode:
            mode_str =        "GENERAL OBJECT DETECTION (80+ classes)"
        else:
            mode_str =        "VEHICLE DETECTION with priority classification"

        source_type =        "video file" if self.use_video else        "ESP32 stream"
        print(f"Starting {mode_str} from {source_type}.")
        print(f"Press 'q' in the video window to quit, 'e' to export data.")

        frame_count = 0
        detection_interval = 3
        ocr_interval = 15


        if self.use_video:
            fps = self.cap.get(cv2.CAP_PROP_FPS)
            if fps == 0 or fps > 120:
                fps = 30
            wait_time = int(1000 / fps)
        else:
            wait_time = 1

        print(f"Video FPS: {fps if self.use_video else 'N/A'}, Wait time: {wait_time}ms")
        print(f"Tracking max {self.max_vehicles} nearest vehicles for better performance")

        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                if self.use_video:

                    print("Video ended. Restarting...")
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                else:

                    time.sleep(0.1)
                    continue

            self.frame = frame
            frame_count += 1


            if self.process_scale < 1.0:
                process_frame = cv2.resize(frame, None, fx=self.process_scale, fy=self.process_scale, 
                                          interpolation=cv2.INTER_LINEAR)
                scale_factor = 1.0 / self.process_scale
            else:
                process_frame = frame
                scale_factor = 1.0


            if frame_count % detection_interval == 0:

                if frame_count % 30 == 0:
                    self.clean_old_cache()

                try:
                    results = self.model(process_frame)
                except Exception as e:
                    print("Detection error:", e)
                    time.sleep(0.5)
                    continue

                annotated = frame.copy()
                frame_priorities = []


                run_ocr = (frame_count % ocr_interval == 0)


                vehicle_detections = []
                pedestrian_detections = []
                general_detections = []


                for r in results:
                    boxes = r.boxes
                    if boxes is None:
                        continue
                    for idx, box in enumerate(boxes):
                        xyxy = box.xyxy[0].cpu().numpy() if hasattr(box.xyxy[0],        'cpu') else box.xyxy[0].numpy()

                        x1, y1, x2, y2 = map(int, xyxy[:4] * scale_factor)
                        conf = float(box.conf[0]) if hasattr(box,        'conf') and len(box.conf) else 0.0
                        cls = int(box.cls[0]) if hasattr(box,        'cls') and len(box.cls) else None
                        name = r.names[cls] if (cls is not None and r.names is not None and cls in r.names) else str(cls)


                        if self.general_mode:

                            frame_height = frame.shape[0]
                            distance = frame_height - y2

                            general_detections.append({
                                                                                                                                                                                                                                                                'bbox': (x1, y1, x2, y2),
                                                                                                                                                                                                                                                                'conf': conf,
                                                                                                                                                                                                                                                                'name': name,
                                                                                                                                                                                                                                                                'distance': distance,
                                                                                                                                                                                                                                                                'cls': cls
                            })
                            continue



                        if self.detect_pedestrians and name.lower() ==        'person':

                            frame_height = frame.shape[0]
                            distance = frame_height - y2

                            pedestrian_detections.append({
                                                                                                                                                                                                                                                                'bbox': (x1, y1, x2, y2),
                                                                                                                                                                                                                                                                'conf': conf,
                                                                                                                                                                                                                                                                'distance': distance
                            })


                        priority = self.classify_vehicle_priority(name)

                        if priority:

                            frame_height = frame.shape[0]
                            distance = frame_height - y2

                            vehicle_detections.append({
                                                                                                                                                                                                                                                                'bbox': (x1, y1, x2, y2),
                                                                                                                                                                                                                                                                'conf': conf,
                                                                                                                                                                                                                                                                'name': name,
                                                                                                                                                                                                                                                                'priority': priority,
                                                                                                                                                                                                                                                                'distance': distance
                            })


                vehicle_detections.sort(key=lambda v: v['distance'])
                nearest_vehicles = vehicle_detections[:self.max_vehicles]


                self.pedestrian_count = len(pedestrian_detections)


                if self.general_mode:

                    general_detections.sort(key=lambda d: d['conf'], reverse=True)


                    self.object_counts.clear()
                    for obj in general_detections:
                        obj_name = obj['name']
                        self.object_counts[obj_name] = self.object_counts.get(obj_name, 0) + 1


                    color_map = {}
                    import random
                    random.seed(42)

                    for obj in general_detections:
                        x1, y1, x2, y2 = obj['bbox']
                        conf = obj['conf']
                        name = obj['name']
                        cls = obj['cls']


                        if cls not in color_map:
                            color_map[cls] = (
                                random.randint(0, 255),
                                random.randint(0, 255),
                                random.randint(0, 255)
                            )
                        color = color_map[cls]


                        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)


                        label =        f"{name} {conf:.2f}"


                        (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                        cv2.rectangle(annotated, (x1, y1 - label_h - 12), (x1 + label_w + 10, y1), color, -1)
                        cv2.putText(annotated, label, (x1 + 5, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)


                        ts = datetime.now().isoformat(sep=' ', timespec='seconds')
                        self.log.append((ts, name,        "N/A",        "N/A", 0))


                    y_offset = 30
                    total_objects = len(general_detections)
                    status_text =        f"Total Objects: {total_objects} | Unique Classes: {len(self.object_counts)}"
                    cv2.putText(annotated, status_text, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                    cv2.putText(annotated, status_text, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 1)


                    y_offset += 35
                    sorted_counts = sorted(self.object_counts.items(), key=lambda x: x[1], reverse=True)[:5]
                    for obj_name, count in sorted_counts:
                        count_text =        f"{obj_name}: {count}"
                        cv2.putText(annotated, count_text, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                        cv2.putText(annotated, count_text, (10, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
                        y_offset += 30


                    self.last_annotated = annotated.copy()
                    cv2.imshow("General Object Detection (80+ Classes)", annotated)


                else:

                    if self.detect_pedestrians:
                        for ped in pedestrian_detections:
                            x1, y1, x2, y2 = ped['bbox']
                            conf = ped['conf']


                            color = (255, 255, 0)
                            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)


                            label =        f"Pedestrian {conf:.2f}"


                            (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                            cv2.rectangle(annotated, (x1, y1 - label_h - 12), (x1 + label_w + 10, y1), color, -1)
                            cv2.putText(annotated, label, (x1 + 5, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)


                    for vehicle in nearest_vehicles:
                        x1, y1, x2, y2 = vehicle['bbox']
                        conf = vehicle['conf']
                        name = vehicle['name']
                        priority = vehicle['priority']

                        frame_priorities.append(priority)


                        license_plate = None
                        if run_ocr:
                            vehicle_id =        f"{x1}_{y1}_{x2}_{y2}"
                            license_plate = self.detect_license_plate(frame, x1, y1, x2, y2, vehicle_id)


                            if license_plate:
                                print(f"✅ Vehicle: {name}, Plate: {license_plate}")


                        if priority ==        'HIGH':
                            color = (0, 0, 255)
                        elif priority ==        'MEDIUM':
                            color = (0, 165, 255)
                        else:
                            color = (0, 255, 0)


                        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)


                        if license_plate:
                            label =        f"{name} {conf:.2f} [{priority}] | Plate: {license_plate}"
                        else:
                            label =        f"{name} {conf:.2f} [{priority}]"


                        (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                        cv2.rectangle(annotated, (x1, y1 - label_h - 12), (x1 + label_w + 10, y1), color, -1)
                        cv2.putText(annotated, label, (x1 + 5, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)


                        ts = datetime.now().isoformat(sep=' ', timespec='seconds')
                        self.log.append((ts, name, priority, license_plate if license_plate else        "N/A", self.pedestrian_count if self.detect_pedestrians else 0))


                    if frame_priorities:
                        if        'HIGH' in frame_priorities:
                            new_priority =        'HIGH'
                        elif        'MEDIUM' in frame_priorities:
                            new_priority =        'MEDIUM'
                        else:
                            new_priority =        'LOW'


                        if new_priority != self.current_priority:
                            self.current_priority = new_priority
                            self.send_led_command(new_priority)
                    else:

                        if self.current_priority !=        'NONE':
                            self.current_priority =        'NONE'
                            self.send_led_command('NONE')


                    if self.detect_pedestrians:
                        status_text =        f"Priority: {self.current_priority} | Vehicles: {len(nearest_vehicles)}/{self.max_vehicles} | Pedestrians: {self.pedestrian_count}"
                    else:
                        status_text =        f"Current Priority: {self.current_priority} | Tracking: {len(nearest_vehicles)}/{self.max_vehicles} vehicles"
                    cv2.putText(annotated, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                    cv2.putText(annotated, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 1)


                    self.last_annotated = annotated.copy()
                    window_title =        "Vehicle & Pedestrian Detection" if self.detect_pedestrians else        "ESP32-CAM Vehicle Detection & Priority Classification"
                    cv2.imshow(window_title, annotated)
            else:

                window_title =        "Vehicle & Pedestrian Detection" if self.detect_pedestrians else        "ESP32-CAM Vehicle Detection & Priority Classification"
                if self.last_annotated is not None:
                    cv2.imshow(window_title, self.last_annotated)
                else:
                    cv2.imshow(window_title, frame)

            key = cv2.waitKey(wait_time) & 0xFF
            if key == ord('q'):
                self.stop()
                break
            elif key == ord('e'):

                try:
                    filename = self.export_excel()
                    print(f"✅ Excel exported: {filename}")
                except Exception as e:
                    print(f"❌ Export failed: {e}")

        self.cleanup()

    def stop(self):
        self.running = False

    def cleanup(self):
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
        cv2.destroyAllWindows()

    def export_excel(self, filename=None):
        if openpyxl is None:
            raise RuntimeError("openpyxl not installed. Install with: pip install openpyxl")
        if filename is None:
            now = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename =        f"vehicle_detections_{now}.xlsx"

        wb = Workbook()
        ws = wb.active
        ws.title =        "Vehicle Detections"


        if self.detect_pedestrians:
            ws.append(("Timestamp",        "Vehicle Type",        "Priority",        "License Plate",        "Pedestrians Nearby"))
            for ts, label, priority, plate, ped_count in list(self.log):
                ws.append((ts, label, priority, plate, ped_count))
        else:
            ws.append(("Timestamp",        "Vehicle Type",        "Priority",        "License Plate"))
            for entry in list(self.log):

                if len(entry) == 5:
                    ts, label, priority, plate, _ = entry
                else:
                    ts, label, priority, plate = entry
                ws.append((ts, label, priority, plate))

        wb.save(filename)
        return filename


def start_tkinter_ui(detector: ESP32CamDetector):
    if tk is None:
        print("Tkinter not available. Install or run without GUI to export manually.")
        return

    root = tk.Tk()
    root.title("ESP32-CAM Detection Controls")

    def on_generate():
        try:
            filename = detector.export_excel()
            messagebox.showinfo("Excel Generated",        f"Saved: {filename}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    btn = tk.Button(root, text="Generate Excel", command=on_generate, width=20, height=2)
    btn.pack(padx=10, pady=10)

    def on_close():
        detector.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(
        description="Multi-Mode Object Detection System: Vehicle Priority Classification OR General Object Detection (80+ classes)",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--ip", help="Camera IP address or full stream URL (supports ESP32-CAM, IP Webcam, DroidCam, RTSP, etc.)")
    parser.add_argument("--stream-path", default="/stream", help="Stream path for ESP32-CAM (default: /stream, not used for full URLs)")
    parser.add_argument("--video", help="Path to video file for offline processing (alternative to --ip)")
    parser.add_argument("--scale", type=float, default=0.75, help="Processing scale factor (0.5-1.0, lower=faster, default=0.75)")
    parser.add_argument("--pedestrians", action="store_true", help="Enable pedestrian detection (detects people in the frame)")
    parser.add_argument("--general-objects", action="store_true", help="Enable general object detection mode (detects 80+ COCO classes instead of vehicle-only)")
    args = parser.parse_args()


    if not args.ip and not args.video:
        print("Error: Must provide either --ip for camera stream or --video for video file")
        print("\n=== DETECTION MODES ===")
        print("  Vehicle Mode (default):     Detects cars, trucks, buses with priority")
        print("  General Objects Mode:       Detects 80+ objects (add --general-objects flag)")
        print("\n=== CAMERA SOURCES ===")
        print("  IP Webcam (Android):  http://YOUR_PHONE_IP:8080/video")
        print("  DroidCam:             http://YOUR_PHONE_IP:4747/video")
        print("  ESP32-CAM:            http://YOUR_ESP32_IP/stream")
        print("  Generic MJPEG:        http://YOUR_CAMERA_IP:PORT/stream")
        print("  RTSP Camera:          rtsp://YOUR_CAMERA_IP:554/stream")
        print("\n=== QUICK EXAMPLES ===")
        print("  Vehicle detection:           python new.py --video traffic.mp4")
        print("  General object detection:    python new.py --video scene.mp4 --general-objects")
        print("  With pedestrian tracking:    python new.py --video traffic.mp4 --pedestrians")
        print("\nRun 'python new.py --help' for more examples")
        parser.print_help()
        sys.exit(1)


    if args.scale <= 0 or args.scale > 1.0:
        print("Warning: Scale must be between 0.1 and 1.0. Using default 0.75")
        args.scale = 0.75

    detector = ESP32CamDetector(
        esp_ip=args.ip,
        stream_path=args.stream_path,
        video_path=args.video,
        process_scale=args.scale,
        detect_pedestrians=args.pedestrians,
        general_mode=args.general_objects
    )

    print(f"Processing at {args.scale*100:.0f}% resolution for better performance")


    if args.general_objects:
        print("🎯 GENERAL OBJECT DETECTION MODE - Detecting 80+ object classes from COCO dataset")
        print("   Objects: person, car, dog, cat, chair, laptop, phone, bottle, and 70+ more!")
    else:
        print("🚗 VEHICLE DETECTION MODE - Detecting vehicles with priority classification")
        print("   Add --general-objects flag for general object detection (80+ classes)")

    if args.pedestrians:
        print("🚶 Pedestrian detection ENABLED - Will highlight people in the frame")
    else:
        print("� Add --pedestrians flag to enable pedestrian tracking")


    ui_thread = threading.Thread(target=start_tkinter_ui, args=(detector,), daemon=True)
    ui_thread.start()

    try:
        detector.run()
    except Exception as e:
        print("Error:", e)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ ==        "__main__":
    main()
