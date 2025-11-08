







YOLO_MODEL =        "yolov8n.pt"




CONFIDENCE_THRESHOLD = 0.25




DETECTION_INTERVAL = 1








VEHICLE_PRIORITY = {

                                'ambulance':        'HIGH',
                                'fire truck':        'HIGH',
                                'police':        'HIGH',
                                'police car':        'HIGH',
                                'emergency':        'HIGH',


                                'bus':        'MEDIUM',
                                'truck':        'MEDIUM',
                                'semi':        'MEDIUM',
                                'lorry':        'MEDIUM',
                                'van':        'MEDIUM',


                                'car':        'LOW',
                                'motorcycle':        'LOW',
                                'bicycle':        'LOW',
                                'motorbike':        'LOW',
                                'scooter':        'LOW',
}






LED_COLORS = {
                                'HIGH':        'red',                                       
                                'MEDIUM':        'yellow',                                  
                                'LOW':        'green',                                      
                                'NONE':        'off'                            
}



LED_CONTROL_ENABLED = True


LED_REQUEST_TIMEOUT = 1






DEFAULT_STREAM_PATH =        "/stream"


STREAM_TIMEOUT = 5


STREAM_RETRY_ATTEMPTS = 3







VIDEO_LOOP_ENABLED = True



VIDEO_PLAYBACK_SPEED = 1.0






WINDOW_TITLE =        "ESP32-CAM Vehicle Detection & Priority Classification"



DISPLAY_RESOLUTION = None


BBOX_THICKNESS = 2


TEXT_FONT_SCALE = 0.6
TEXT_THICKNESS = 2


PRIORITY_COLORS = {
                                'HIGH': (0, 0, 255),                 
                                'MEDIUM': (0, 165, 255),                   
                                'LOW': (0, 255, 0),                     
}


SHOW_PRIORITY_STATUS = True


STATUS_TEXT_POSITION = (10, 30)







MAX_LOG_ENTRIES = 10000


CONSOLE_LOGGING_ENABLED = True


LOG_DETECTION_DETAILS = False






EXCEL_FILENAME_PREFIX =        "vehicle_detections"


EXCEL_SHEET_NAME =        "Vehicle Detections"


EXCEL_INCLUDE_HEADER = True



EXPORT_FORMAT =        "xlsx"







USE_GPU = False



WORKER_THREADS = 1


FRAME_BUFFER_SIZE = 1






DEBUG_MODE = False


SHOW_FPS = False


SAVE_DETECTION_IMAGES = False
DETECTION_IMAGES_DIR =        "detections"


AUDIO_ALERTS_ENABLED = False


HIGH_PRIORITY_SOUND =        "alert.wav"







CUSTOM_VEHICLE_KEYWORDS = {
                                'emergency':        'HIGH',
                                'patrol':        'HIGH',
                                'rescue':        'HIGH',
                                'delivery':        'MEDIUM',
                                'taxi':        'LOW',
                                'suv':        'LOW',
                                'sedan':        'LOW',
}







GPIO_LED_RED = 12
GPIO_LED_YELLOW = 13
GPIO_LED_GREEN = 15






